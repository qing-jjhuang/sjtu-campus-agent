import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from campus_agent.agent import Agent
from campus_agent.config import ROOT
from campus_agent.knowledge import Knowledge
from campus_agent.language import annotation, normalize, expand, predict
from campus_agent.retrieval import MODELS, RERANKER, ENCODER
from campus_agent.store import Store

DAY = '2026-12-17'
HAS_MODELS = all((MODELS / m / 'model_quantized.onnx').exists() for m in (ENCODER,RERANKER))


class NLPTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.k = Knowledge(ROOT/'data'/'knowledge')
        self.agent = Agent(self.k, Store(Path(tmp.name)/'t.db'), lambda: datetime.fromisoformat(DAY+'T10:00:00+08:00'))

    def ask(self, text, sid='a'):
        with patch('campus_agent.agent.model_config', return_value={'enabled':True,'key':'mock'}), \
             patch('campus_agent.llm.generate') as gen:
            reply = self.agent.chat(sid,text,offline=True)
            gen.assert_not_called()
        return reply

    def test_normalization_and_slots(self):
        q = normalize('我是２５级数院的学生，每周两个半小时，想做ｐｒｐ。')
        self.assertIn('2.5小时',q)
        self.assertIn('PRP',q)
        self.assertIn('2025级',q)
        self.assertEqual(normalize('迟到二十五分钟'), '迟到25分钟')
        self.assertEqual(normalize('大二和第三轮'), '大二和第三轮')
        self.assertIn('缓考',expand('延考需要哪些材料')[1])
        self.assertIn('数学科学学院',[x['value'] for x in annotation(q)])
        p = self.ask(q)['profile']
        self.assertEqual((p['cohort'],p['college'],p['weekly_hours']),('2025','数学科学学院','2.5'))

    def test_negative_evidence_span(self):
        r = self.ask('我不是通选课，是期末考试，因病想缓考，明天考')
        self.assertEqual(r['profile']['course_type'],'期末考试')
        self.assertTrue(next(x for x in r['nlp']['entities'] if x['value']=='通选课')['negated'])

    def test_explicitly_wrong_semester(self):
        for q in ['2028 年春季选课，通核上限是多少','2026秋季选课可以退课吗']:
            raw = self.k.retrieve(q,{},DAY)[0]
            self.assertFalse(any(d['id'].startswith('spring27-') for d in raw))
            self.assertFalse(self.ask(q,q)['sources'])

    def test_restricted_does_not_reenter_dense_candidates(self):
        for profile in [{},{'cohort':'2023'}]:
            hits,excluded,_ = self.k.retrieve('刷绩点的重修额度',profile,DAY)
            self.assertNotIn('spring27-retake',[d['id'] for d in hits])
            self.assertIn('spring27-retake',[d['id'] for d in excluded])
        self.assertTrue(any('入学年份' in q for q in self.ask('我想刷绩点，重修额度还有多少？')['questions']))

    def test_lexical_fallback(self):
        with patch('campus_agent.retrieval.index',side_effect=ImportError):
            hits,_,backend = self.k.retrieve('通核能选几门',{},DAY)
        self.assertEqual(backend,'fallback')
        self.assertEqual(hits[0]['id'],'spring27-core')
        self.assertIsNone(hits[0]['match']['cosine'])

    def test_multi_intent_diversity_and_citations(self):
        r=self.ask('海选是不是先到先得？另外开卷考试可以使用电脑吗？')
        self.assertEqual(set(r['nlp']['topics']),{'考场','选课'})
        self.assertEqual({x['id'] for x in r['sources'][:2]}, {'spring27-pre','exam-device-2021'})
        self.assertEqual([x['citation'] for x in r['sources'][:2]],['S1','S2'])

    def test_unrelated(self):
        self.assertFalse(self.ask('校园卡丢了怎么补办')['sources'])
        self.assertFalse(self.ask('今天去哪个食堂吃饭')['sources'])

    @unittest.skipUnless(HAS_MODELS,'需要下载 ONNX 权重')
    def test_semantic_and_sentence(self):
        r=self.ask('教室跑错了，还能进吗')
        self.assertEqual(r['nlp']['policy'],'hybrid')
        self.assertTrue(r['answer'].startswith('先联系'))
        d=r['sources'][0]
        self.assertEqual(d['id'],'exam-entry-2021')
        self.assertIn(d['match']['sentence'],d['text'])
        self.assertIsNotNone(d['match']['logit'])
        self.assertGreater(d['match']['cosine'],0)

    def test_classifier(self):
        candidates = predict('暑假想找份实习')
        if not candidates:
            self.skipTest('需要 scikit-learn')
        self.assertEqual(candidates[0]['label'],'实习')
        self.assertGreater(candidates[0]['margin'],candidates[1]['margin'])
