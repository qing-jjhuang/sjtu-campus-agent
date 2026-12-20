import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from campus_agent.config import ROOT
from campus_agent.server import make_server


class HTTPTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.server = make_server(0, Path(self.temp.name) / 'http.sqlite3')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        with urlopen(self.base + '/api/health') as response:
            self.health = json.load(response)

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.temp.cleanup()

    def post(self, path, data, authorized=True):
        headers = {'Content-Type': 'application/json'}
        if authorized:
            headers['X-Agent-Token'] = self.health['csrf']
        request = Request(self.base + path, data=json.dumps(data).encode(), headers=headers)
        with urlopen(request) as response:
            return json.load(response)

    def test_chat_evidence_persisted_and_task_roundtrip(self):
        sid = 'a' * 32
        with patch('campus_agent.agent.model_config', return_value={'enabled': False, 'key': ''}):
            result = self.post('/api/chat', {'session_id': sid, 'message': '介绍缓考申请流程'})
        self.assertIn('[S1]', result['answer'])
        session = self.post('/api/session', {'session_id': sid})
        self.assertEqual(session['state']['last_evidence']['sources'], result['sources'])
        tasks = self.post('/api/tasks', {'session_id': sid, 'title': '核实课程类型'})['tasks']
        tasks = self.post('/api/tasks', {'session_id': sid, 'id': tasks[0]['id'], 'done': True})['tasks']
        self.assertTrue(tasks[0]['done'])

    def test_cross_site_post_rejected(self):
        with self.assertRaises(HTTPError) as error:
            self.post('/api/chat', {'session_id': 'a' * 32, 'message': 'test'}, authorized=False)
        self.assertEqual(error.exception.code, 403)

    def test_local_note_edit_query_and_privacy(self):
        sid = 'b' * 32
        note = dict(session_id=sid, title='保研经验', url='https://shuiyuan.sjtu.edu.cn/t/987654?u=private',
                    text='旧笔记', permission_note='测试数据',cohort='2024')
        self.post('/api/experience', note)
        updated = self.post('/api/experience',dict(note,text='LOCAL_NOTE'))
        self.assertEqual(updated['count'],1)
        self.assertNotIn('private',updated['notes'][0]['url'])
        with patch('campus_agent.agent.model_config',return_value={'enabled':True,'key':'test'}), patch('campus_agent.llm.generate',return_value=('请核对公开政策。',{})) as gen:
            q = dict(session_id=sid,message='水源上有哪些保研经验？')
            missing = self.post('/api/chat',q)
            self.assertIn('入学年份',missing['answer'])
            self.assertNotIn('LOCAL_NOTE',str(missing))
            result = self.post('/api/chat',dict(q,profile={'cohort':'2024'}))
            self.assertIn('LOCAL_NOTE',result['answer'])
            self.assertEqual(result['community'][0]['title'],'保研')
            self.assertTrue(all(x['url'].startswith('https://shuiyuan.sjtu.edu.cn/') and '?' not in x['url'] for x in result['community']))
            self.assertEqual(result['experiences'][0]['citation'],'E1')
            gen.assert_not_called()
            self.post('/api/chat',dict(session_id=sid,message='帮我安排实习计划，每周6小时'))
            gen.assert_called_once()
            self.assertNotIn('LOCAL_NOTE',str(gen.call_args))
            self.assertNotIn('水源上',str(gen.call_args))

    def test_invalid_input_and_static_allowlist(self):
        with self.assertRaises(HTTPError) as error:
            self.post('/api/chat', {'session_id': '../other', 'message': 'test'})
        self.assertEqual(error.exception.code, 400)
        with self.assertRaises(HTTPError) as error:
            urlopen(self.base + '/.env')
        self.assertEqual(error.exception.code, 404)
        with urlopen(self.base) as response:
            self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])


if __name__ == '__main__':
    unittest.main()
