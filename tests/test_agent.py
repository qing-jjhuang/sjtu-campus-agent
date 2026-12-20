import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from campus_agent.agent import Agent
from campus_agent.config import ROOT
from campus_agent.knowledge import Knowledge, validate
from campus_agent.store import Store
from campus_agent.llm import generate


def doc(**overrides):
    return {'id': 'test', 'title': '测试选课规定', 'url': 'https://example.edu/rule', 'kind': 'policy', 'text': '选课规定与选课条件必须依照培养计划。', 'topics': ['选课'], 'verified_at': '2026-11-27', **overrides}


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.addCleanup(self.temp.cleanup)

    def knowledge(self, docs):
        Path(self.temp.name, 'test.jsonl').write_text('\n'.join(json.dumps(d, ensure_ascii=False) for d in docs), encoding='utf-8')
        return Knowledge(self.temp.name)

    def test_scope_and_unknown_are_not_evidence(self):
        k = self.knowledge([doc(colleges=['数学科学学院'], cohorts=['2023'])])
        for profile in ({}, {'college': '计算机学院', 'cohort': '2023'}, {'college': '数学科学学院', 'cohort': '2024'}):
            self.assertFalse(k.search('选课', profile, '2026-11-27')[0])
        self.assertEqual(len(k.search('选课', {'college': '数学科学学院', 'cohort': '2023'}, '2026-11-27')[0]), 1)

    def test_effective_date_and_expiration(self):
        k = self.knowledge([doc(valid_from='2026-09-01', valid_until='2026-09-22')])
        self.assertEqual(k.search('选课', {}, '2026-08-31')[1][0]['applicability'], 'not_yet_effective')
        self.assertEqual(len(k.search('选课', {}, '2026-09-01')[0]), 1)
        self.assertEqual(k.search('选课', {}, '2026-09-23')[1][0]['applicability'], 'expired')

    def test_new_version_only_supersedes_when_applicable(self):
        k = self.knowledge([doc(id='old'), doc(id='new', valid_from='2026-12-01', supersedes=['old'])])
        self.assertEqual(k.search('选课', {}, '2026-11-27')[0][0]['id'], 'old')
        good, excluded = k.search('选课', {}, '2026-12-02')
        self.assertEqual([d['id'] for d in good], ['new'])
        self.assertEqual(excluded[0]['applicability'], 'superseded')

    def test_irrelevant_question_is_not_answered_from_policy(self):
        k = self.knowledge([doc()])
        self.assertFalse(k.search('中午吃什么饭', {})[0])

    def test_experience_requires_permission_record(self):
        with self.assertRaises(ValueError):
            validate(doc(kind='experience'))

    def test_duplicate_ids_fail(self):
        with self.assertRaises(ValueError):
            self.knowledge([doc(), doc()])


class AgentTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / 'test.sqlite3')
        self.agent = Agent(Knowledge(ROOT / 'data' / 'knowledge'), self.store)
        self.env = patch('campus_agent.agent.model_config', return_value={'enabled': False, 'key': '', 'model': 'test'})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_emergency_actions_precede_any_question(self):
        r = self.agent.chat('test', '我考试走错教室来不及了，能申请缓考吗？')
        self.assertTrue(r['answer'].startswith('先联系'))
        self.assertEqual(r['status'], 'clarify')
        self.assertTrue(any('考试类型' in q for q in r['questions']))

    def test_followup_retains_question_and_resolves_slots(self):
        self.agent.chat('test', '我能申请缓考吗？')
        r = self.agent.chat('test', '我明白了', {'course_type': '期末考试', 'reason': '突发疾病', 'exam_phase': '尚未开始'})
        self.assertFalse(r['questions'])
        self.assertTrue(any(d['id'].startswith('defer') for d in r['sources']))
        self.assertEqual(self.store.get('test')['pending'], '')

    def test_missing_curriculum_no_fabricated_graduation_result(self):
        r = self.agent.chat('test', '我毕业需要多少学分？', {'college': '数学科学学院', 'cohort': '2023'})
        self.assertEqual(r['status'], 'insufficient')
        self.assertIn('尚未接入', r['answer'])

    def test_expired_selection_not_used_as_current_rule(self):
        r = self.agent.chat('test', '2026年秋季第三轮选课现在还能退课吗？')
        self.assertFalse(r['sources'])
        self.assertTrue(r['excluded_sources'])
        self.assertTrue(all(d['applicability'] == 'expired' for d in r['excluded_sources']))

    def test_spring_notice_is_distinct_from_autumn(self):
        good, excluded = self.agent.knowledge.search('第三轮选课退课', {}, '2026-12-14')
        self.assertTrue(any(d['id']=='spring27-time' and '暂定' in d['text'] for d in good))
        self.assertTrue(any(d['id']=='select-2026-autumn-window' for d in excluded))

    def test_conversation_uses_short_followups_not_previous_topic(self):
        self.agent.chat('test', '我是数学科学学院2024级，我能申请缓考吗？')
        result = self.agent.chat('test', '期末考试，因病，还没开始')
        self.assertFalse(result['questions'])
        self.assertEqual(result['profile']['cohort'],'2024')
        self.assertIn('defer-docs',[d['id'] for d in result['sources']])
        r = self.agent.chat('test', '现在我想找实习，每周6小时')
        self.assertFalse(r['sources'])
        self.assertNotIn('reason',r['profile'])
        self.assertEqual(r['profile']['weekly_hours'],'6')

    def test_experience_is_local_even_on_followup(self):
        self.store.save_experience(dict(url='https://shuiyuan.sjtu.edu.cn/t/1234?u=abc', title='缓考经验',
                                        text='LOCAL_ONLY_TEST',permission_note='模拟案例'))
        with patch('campus_agent.agent.model_config',return_value={'enabled':True,'key':'mock'}), patch('campus_agent.llm.generate',return_value=('参考 [S1]\n待办｜查阅通知',{})) as mock:
            result = self.agent.chat('test','请介绍缓考申请流程')
            self.assertEqual(result['experiences'][0]['text'],'LOCAL_ONLY_TEST')
            self.assertEqual(result['suggestions'],['查阅通知'])
            self.agent.chat('test','那要什么证明？')
            self.assertEqual(mock.call_count,2)
            self.assertNotIn('LOCAL_ONLY_TEST',str(mock.call_args_list))
            self.assertNotIn('shuiyuan.sjtu',str(mock.call_args_list))

    def test_unverified_links_rejected(self):
        with self.assertRaises(ValueError):
            self.store.save_experience(dict(url='https://example.com/t/123', title='实习',text='x',permission_note='test'))

    def test_note_scope_and_import_preserve_manual_edits(self):
        item = dict(url='https://shuiyuan.sjtu.edu.cn/t/topic/101/2',title='选课安排',text='原稿',
                    keywords='大一 选课',case_type='讨论建议',permission_note='测试数据')
        self.store.save_experience(item)
        self.store.save_experience(dict(item,text='edited'))
        self.assertEqual(self.store.save_experience(item,insert_only=True),0)
        self.assertFalse(self.agent.chat('x','水源大一怎么进组？')['experiences'])
        hit = self.agent.chat('y','水源上有哪些选课经验？')
        self.assertIn('edited',hit['answer'])
        self.assertIn('讨论建议',hit['answer'])

    def test_local_followup_and_switch(self):
        with patch('campus_agent.agent.model_config',return_value={'enabled':True,'key':'mock'}), patch('campus_agent.llm.generate',return_value=('建议',{})) as gen:
            self.agent.chat('local','水源上有哪些保研经验？')
            self.agent.chat('local','那具体怎么做？')
            gen.assert_not_called()
            self.agent.chat('local','换个问题，帮我规划实习')
            gen.assert_called_once()
            self.assertNotIn('水源上',str(gen.call_args))

    def test_new_topic_clears_pending_context(self):
        self.agent.chat('test', '我能申请缓考吗？')
        r = self.agent.chat('test', '换个问题，中午吃什么？')
        self.assertEqual(r['status'], 'insufficient')
        self.assertFalse(r['questions'])

    def test_numbered_local_drilldown_and_task_isolation(self):
        for i in range(2):
            self.store.save_experience(dict(url=f'https://shuiyuan.sjtu.edu.cn/t/topic/20{i}',
                title=f'实习经验{i}',text=f'背景{i}\n可尝试的下一步（整理建议）｜任务{i}。注意限制。',
                keywords='实习', permission_note='模拟案例'))
        with patch('campus_agent.agent.model_config',return_value={'enabled':True,'key':'mock'}), patch('campus_agent.llm.generate',return_value=('参考 [S1]',{})) as gen:
            original = self.agent.chat('s','水源上第一份实习怎么找？')
            self.assertEqual(len(original['experiences']),2)
            target = original['experiences'][1]
            for question in ('那第二个案例具体怎么做？','展开 E2','下一步呢？'):
                r = self.agent.chat('s',question)
                self.assertEqual([d['id'] for d in r['experiences']],[target['id']])
                self.assertIn('[E2]',r['answer'])
                self.assertNotIn('[E1]',r['answer'])
                self.assertEqual(r['suggestions'],[original['suggestions'][1]])
            self.assertFalse(self.store.tasks('s'))
            self.store.add_task('s',r['suggestions'][0])
            self.assertEqual(self.agent.chat('s','E1 怎么做？')['experiences'][0]['id'],original['experiences'][0]['id'])
            missing = self.agent.chat('s','第三个案例呢？')
            self.assertIn('没有可用的 E3', missing['answer'])
            self.assertFalse(missing['suggestions'])
            gen.assert_not_called()
            self.agent.chat('s','第二轮选课是什么时候？')
            gen.assert_called_once()
            self.assertNotIn('任务0',str(gen.call_args))
            self.assertNotIn('任务1',str(gen.call_args))
            self.assertNotIn('shuiyuan',str(gen.call_args))

    def test_case_rechecks_profile_and_session(self):
        self.store.save_experience(dict(url='https://shuiyuan.sjtu.edu.cn/t/topic/123',
            title='科研经验',text='限定学院笔记',college='甲学院',permission_note='模拟案例'))
        self.agent.chat('s','水源科研经验',{'college':'甲学院'})
        self.assertIn('限定学院笔记',self.agent.chat('s','E1')['answer'])
        for sid in ['other','s']:
            result=self.agent.chat(sid,'E1怎么做？',{'college':'乙学院'})
            self.assertFalse(result['experiences'])
            self.assertNotIn('限定学院笔记',result['answer'])

    def test_tasks_are_session_scoped_and_persist(self):
        self.store.add_task('a', '联系教学秘书')
        task = self.store.tasks('a')[0]
        self.store.set_task('b', task['id'], True)
        self.assertFalse(self.store.tasks('a')[0]['done'])
        self.store.set_task('a', task['id'], True)
        self.assertTrue(self.store.tasks('a')[0]['done'])
        self.assertFalse(self.store.tasks('b'))

    def test_llm_failure_falls_back(self):
        with patch('campus_agent.agent.model_config', return_value={'enabled': True, 'key': 'test', 'model': 'test'}), patch('campus_agent.llm.generate', side_effect=RuntimeError('模型不可用')):
            r = self.agent.chat('test', '请介绍缓考申请流程')
        self.assertEqual(r['mode'], 'retrieval')
        self.assertIn('[S', r['answer'])
        self.assertEqual(r['model_error'], '模型不可用')

    def test_only_explicit_self_description_updates_profile(self):
        r = self.agent.chat('test', '2023级的同学需要多少学分？')
        self.assertNotIn('cohort', r['profile'])
        r = self.agent.chat('other', '我是2023级，毕业需要多少学分？')
        self.assertEqual(r['profile']['cohort'], '2023')


class ModelTests(unittest.TestCase):
    def test_hospital_condition_not_weakened_in_tasks(self):
        from io import BytesIO
        payload = json.dumps({'choices':[{'message':{'content':'校医院或二级甲等以上医院 [S1]\n待办｜去二级以上医院开证明'}}]}).encode()
        opener = unittest.mock.Mock()
        opener.open.return_value = BytesIO(payload)
        with patch('urllib.request.build_opener',return_value=opener):
            with self.assertRaisesRegex(RuntimeError,'医院等级'):
                generate({'base':'https://example.edu/v1','model':'test','key':'test'},'证明',{},[{'citation':'S1','text':'二级甲等及以上医院'}],{})

    def test_undefined_citation_is_rejected(self):
        from io import BytesIO
        payload = json.dumps({'choices': [{'message': {'content': '规则为 X [S99]'}}]}).encode()
        opener = unittest.mock.Mock()
        opener.open.return_value = BytesIO(payload)
        with patch('urllib.request.build_opener', return_value=opener):
            with self.assertRaisesRegex(RuntimeError, '引用编号'):
                generate({'base': 'https://example.edu/v1', 'model': 'test', 'key': 'test'}, '问题', {}, [{'citation': 'S1'}], {})


if __name__ == '__main__':
    unittest.main()
