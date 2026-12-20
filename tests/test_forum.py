import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from campus_agent.agent import Agent
from campus_agent.knowledge import Knowledge
from campus_agent.store import Store
from campus_agent.forum import browse, save_catalog, counts, suitable

TODAY='2026-12-18'


class ForumTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Store(Path(tmp.name)/'forum.sqlite3')
        self.agent=Agent(Knowledge(tmp.name),self.store,lambda:datetime.fromisoformat(TODAY+'T12:00:00+08:00'))
        self.entry=['100','2025-02-01','考试','模拟电路课程复习','模电 复习']
        self.post=dict(url='https://shuiyuan.sjtu.edu.cn/t/topic/123',title='模拟电路与模电考试',
                       text='示例甲\n可尝试的下一步（整理建议）｜重做作业。',keywords='模电 复习',
                       permission_note='测试笔记',section='考试')

    def test_directory_is_not_evidence(self):
        self.assertEqual(save_catalog(self.store,[self.entry,self.entry]),1)
        self.assertEqual(counts(self.store),{'考试':1})
        with patch('campus_agent.llm.generate') as gen:
            result=self.agent.chat('s','水源模电怎么复习')
            gen.assert_not_called()
        self.assertEqual(result['status'],'insufficient')
        self.assertFalse(result['experiences'])
        self.assertFalse(result['sources'])
        self.assertEqual(result['directory'][0]['title'],self.entry[3])
        self.assertNotIn(self.entry[3],result['answer'])

    def test_validate_all_before_insert(self):
        for bad in ['私信 abc@abc.cn','内推码 AB1234','群号 1234567','https://example.org']:
            with self.assertRaises(ValueError):
                save_catalog(self.store,[self.entry,['999','2025-02-03','求职',bad,'']])
        self.assertEqual(counts(self.store),{})

    def test_hiring_filters(self):
        job=dict(section='招聘',title='上海研发内推',keywords='上海 校招 多模态',published_at='2026-12-12')
        self.assertFalse(suitable('上海多模态实习内推',job,TODAY))
        self.assertFalse(suitable('杭州多模态内推',job,TODAY))
        self.assertTrue(suitable('上海多模态内推',job,TODAY))
        self.assertFalse(suitable('上海芯片内推',job,TODAY))
        self.assertFalse(suitable('上海多模态内推',job,'2027-03-30'))
        self.assertTrue(suitable('上海历史多模态内推',job,'2027-03-30'))

    def test_scope_and_archive(self):
        save_catalog(self.store,[self.entry,['201','2025-02-10','招聘','上海招聘算法实习','算法 实习']])
        self.assertEqual(browse(self.store,'模电','考试',TODAY)['total'],1)
        self.assertEqual(browse(self.store,'招聘','招聘',TODAY)['total'],0)
        self.assertEqual(browse(self.store,'','招聘',TODAY)['items'][0]['status'],'历史线索')
        self.assertEqual(browse(self.store,'模电','学习',TODAY)['total'],0)

    def test_evidence_focus_and_completed_task(self):
        self.store.save_experience(self.post)
        self.store.save_experience(dict(self.post,url='https://shuiyuan.sjtu.edu.cn/t/555',
           title='英语复习',keywords='英语 复习',text='大英资料'))
        self.store.add_task('a','重做作业')
        self.store.set_task('a',self.store.tasks('a')[0]['id'],True)
        result=self.agent.chat('a','水源模电如何复习？')
        self.assertEqual([n['title'] for n in result['experiences']],[self.post['title']])
        self.assertEqual(result['suggestions'],[])
        self.store.save_experience(dict(self.post,text=self.post['text']+'\n新增内容'))
        follow=self.agent.chat('a','展开E1')
        self.assertIn('已经完成',follow['answer'])
        self.assertIn('新增内容',follow['answer'])

    def test_common_question_phrases_do_not_match(self):
        save_catalog(self.store,[['234','2025-02-10','考试','有关托福的帖子','托福 备考']])
        self.assertEqual(browse(self.store,'水源上有没有关于食堂的帖子？',today=TODAY)['total'],0)

    def test_job_change_city_keeps_local(self):
        for i,city in enumerate(('上海','杭州')):
            self.store.save_experience(dict(self.post,url='https://shuiyuan.sjtu.edu.cn/t/'+str(i+11),
                section='招聘',title=city+'算法实习内推',keywords='算法 实习 内推',published_at='2026-12-09'))
        with patch('campus_agent.agent.model_config',return_value={'enabled':True,'key':'mock'}),patch('campus_agent.llm.generate') as gen:
            a=self.agent.chat('j','上海算法实习内推')
            b=self.agent.chat('j','那杭州的呢')
            gen.assert_not_called()
        self.assertEqual([n['title'][:2] for n in a['experiences']],['上海'])
        self.assertEqual([n['title'][:2] for n in b['experiences']],['杭州'])
