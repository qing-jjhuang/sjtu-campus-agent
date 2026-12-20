"""Offline development set, without any session access or calls to the language model."""
import argparse
import csv
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from sklearn.metrics import accuracy_score, f1_score
from campus_agent.knowledge import Knowledge
from campus_agent.language import normalize, predict
from campus_agent.agent import Agent
from campus_agent.store import Store

DAY = '2026-12-17'
PROFILE = {'cohort':'2025'}
METHODS = {'baseline':'原双字检索','bm25':'分词与双字 BM25 + 扩展','dense':'BGE 余弦',
           'rrf':'双路 RRF','hybrid':'RRF + 重排、去冗余与拒答','agent':'网页同款路由 + 完整检索'}


def evaluate(work,holdout=False):
    kb = Knowledge(ROOT/'data'/'knowledge')
    agent = Agent(kb, Store(Path(work)/'eval.sqlite3'),lambda:datetime.fromisoformat(DAY+'T12:00:00+08:00'))
    dataset = 'nlp_holdout.tsv' if holdout else 'nlp_dev.tsv'
    with (ROOT/'data'/dataset).open(encoding='utf-8') as f:
        rows = list(csv.DictReader(f,delimiter='\t'))
    examples = json.loads((ROOT/'data'/'intents.json').read_text(encoding='utf-8'))
    seeds = {normalize(q) for qs in examples.values() for q in qs}
    seen = set()
    if holdout:
        with (ROOT/'data'/'nlp_dev.tsv').open(encoding='utf-8') as f:
            seen.update(normalize(r['问题']) for r in csv.DictReader(f,delimiter='\t'))
    targets, svm, routed, records = [], [], [], []
    active = {d['id'] for d in kb.documents if kb.applicability(d,PROFILE,DAY)=='applicable'}
    for row in rows:
        label, ids, question = row['意图'],row['证据'],row['问题']
        q = normalize(question)
        gold = set(ids.split(',')) if ids!='-' else set()
        if q in seen or q in seeds or not gold<=active or label not in examples:
            raise ValueError(question)
        seen.add(q)
        pred = predict(q)
        targets.append(label)
        svm.append(pred[0]['label'])
        reply = agent.chat(str(len(seen)),question,PROFILE,offline=True)
        routed.append(next(iter(reply['nlp']['topics']),'其他'))
        results = {}
        for method in METHODS:
            if method=='agent':
                docs = reply['sources']
            else:
                docs,_,backend = kb.retrieve(q,PROFILE,DAY,method=method)
                if backend!=method:
                    raise RuntimeError(f'{method} unavailable ({backend})')
            top = [d['id'] for d in docs[:3]]
            results[method] = (top, next((r for r,i in enumerate(top,1) if i in gold),0))
        records.append((question,ids,results))
        print('.',end='',flush=True)
    pos = [r for _,ids,r in records if ids!='-']
    neg = [r for _,ids,r in records if ids=='-']
    title = '留出集' if holdout else '开发集'
    report = [f'# 校园问答 NLP {title}实验','',
        f'以 {DAY} 为适用日期，统一设为 2025 级，使用本机校方摘要。{len(pos)} 道有依据问题，{len(neg)} 道缺少适用依据的问题。'
        '题目根据资料编写，已排除与意图训练句完全相同的问法。没有读取水源、用户记录或调用在线服务。',
        '留出题在本版算法确定后编写，已排除与开发集完全重复的问题。由同一开发者设计，存在相似问法，未经过真实学生独立标注。' if holdout else '开发题用于调试，不能作为独立测试结果。','',
        '## 检索消融','',
        '前五行单独测检索器，跳过意图过滤。最后一行逐题新建临时会话，使用网页相同的离线路由。前三项仅计有依据的问题，命中任一标注即得分，MRR@3 取首个正确名次的倒数均值。最后一列统计无依据题中没有返回任何校方片段的比例。纯排序方法没有拒答阈值。未评估生成回答的正确性。','',
        '| 方法 | Hit@1 | Hit@3 | MRR@3 | 无依据时拒答 |','|---|---:|---:|---:|---:|']
    for key,name in METHODS.items():
        ranks = [r[key][1] for r in pos]
        report.append(f'| {name} | {mean(x==1 for x in ranks):.1%} | {mean(x>0 for x in ranks):.1%} | '
                      f'{mean(1/x if x else 0 for x in ranks):.3f} | {mean(not r[key][0] for r in neg):.1%} |')
    report += ['','## 单轮主意图','',f'{len(seeds)} 条训练句，{len(examples)} 类。规则优先，未命中时根据分类间隔补充，未判定按其他类计。','',
               '| 方法 | 准确率 | 宏平均 F1 |','|---|---:|---:|']
    for name, labels in [('字符 TF-IDF + LinearSVC',svm), ('规则与分类器',routed)]:
        report.append(f'| {name} | {accuracy_score(targets,labels):.1%} | {f1_score(targets,labels,average="macro"):.3f} |')
    print('\n'+'\n'.join(report))
    report += ['','## 逐题核查','',
               '下表给出路由前后的前三条，空白项以短横线表示。开发时已根据错例调整规则，最终性能需另用未参与开发的学生问题验证。','',
               '| 问题 | 标注意图 / 路由 | 标注片段 | 未加路由 | 加入路由 |','|---|---|---|---|---|']
    for (q,ids,r),label,route in zip(records,targets,routed):
        top = r['hybrid'][0]
        report.append(f'| {q} | {label} / {route} | {ids} | {", ".join(top) or "-"} | {", ".join(r["agent"][0]) or "-"} |')
    dest = ROOT/'output'/('nlp-holdout.md' if holdout else 'nlp-evaluation.md')
    dest.parent.mkdir(exist_ok=True)
    dest.write_text('\n'.join(report)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--holdout',action='store_true')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        evaluate(work,args.holdout)
