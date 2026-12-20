"""中文二元词 BM25；先检查范围和时间，再对可用证据排序。"""
import json
import math
import re
from collections import Counter
from datetime import date
from pathlib import Path

REQUIRED = {'id', 'title', 'url', 'kind', 'text', 'verified_at', 'topics'}
BACKGROUND = {'大一', '大二', '大三', '大四', '本科生', '新生', '低年级', '高年级', '学生', '经验', '老师', '学长'}


def tokens(text):
    result = re.findall(r'[a-z0-9_]+', text.lower())
    for part in re.findall(r'[\u4e00-\u9fff]+', text):
        result.extend(part[i:i+2] for i in range(len(part)-1))
    return result


def validate(doc):
    if REQUIRED - doc.keys():
        raise ValueError('资料缺少字段：' + ','.join(sorted(REQUIRED - doc.keys())))
    if doc['kind'] not in ('policy', 'experience'):
        raise ValueError('kind 必须为 policy 或 experience')
    if not all(isinstance(doc[k], str) and doc[k].strip() for k in REQUIRED - {'topics'}):
        raise ValueError('资料文本字段不得为空')
    if not doc['url'].startswith('https://'):
        raise ValueError('来源必须提供 https 原始链接')
    if not isinstance(doc['topics'], list) or not all(isinstance(x, str) for x in doc['topics']):
        raise ValueError('topics 必须为字符串列表')
    for field in ('colleges', 'cohorts', 'supersedes'):
        if field in doc and not isinstance(doc[field], list):
            raise ValueError(field + ' 必须为列表')
    for key in ('verified_at', 'published_at', 'valid_from', 'valid_until'):
        if doc.get(key):
            date.fromisoformat(doc[key])
    if doc.get('valid_from') and doc.get('valid_until') and doc['valid_from'] > doc['valid_until']:
        raise ValueError('有效期顺序错误')
    if doc['kind'] == 'experience' and not doc.get('permission_note'):
        raise ValueError('经验资料必须填写 permission_note，记录使用范围与授权依据')
    return doc


def semester_matches(doc, query):
    query = re.sub(r'\s+', '', query)
    if doc['id'].startswith('spring27-'):
        return not re.search(r'秋季|20\d\d年?秋|(?:20(?!27)\d\d)年?春', query)
    if doc['id'].startswith('final26-'):
        return not re.search(r'春季|20\d\d年?春|(?:20(?!26)\d\d)年?秋',query)
    return True


class Knowledge:
    def __init__(self, directory):
        self.documents = []
        for path in sorted(Path(directory).glob('*.jsonl')):
            for line in path.read_text(encoding='utf-8-sig').splitlines():
                if line.strip():
                    self.documents.append(validate(json.loads(line)))
        ids = [d['id'] for d in self.documents]
        if len(ids) != len(set(ids)):
            raise ValueError('知识库存在重复 id')

    @staticmethod
    def applicability(doc, profile, as_of):
        if as_of < max(doc.get('published_at') or '', doc.get('valid_from') or ''):
            return 'not_yet_effective'
        if doc.get('valid_until') and as_of > doc['valid_until']:
            return 'expired'
        for field, plural in (('college', 'colleges'), ('cohort', 'cohorts')):
            allowed = doc.get(plural, [])
            if allowed and not profile.get(field):
                return 'needs_' + field
            value = str(profile.get(field, '')).split('/')[0].strip()
            if allowed and value not in [str(x) for x in allowed]:
                return 'out_of_scope'
        return 'applicable'

    def search(self, query, profile, as_of=None, limit=6, kind=None, local=()):
        as_of = as_of or date.today().isoformat()
        date.fromisoformat(as_of)
        query = query.lower()
        query_terms = set(tokens(query))
        docs = [d for d in [*self.documents, *local] if not kind or d['kind'] == kind]
        counts = [Counter(tokens(d['title'] + ' ' + ' '.join(d['topics'] * 3) + ' ' + d['text'])) for d in docs]
        n = len(counts)
        average = sum(sum(c.values()) for c in counts) / max(n, 1)
        ranked = []
        for doc, terms in zip(docs, counts):
            if not semester_matches(doc, query):
                continue
            overlap = query_terms & terms.keys()
            if not overlap:
                continue
            score = 0
            for term in overlap:
                frequency = sum(term in c for c in counts)
                idf = math.log(1 + (n - frequency + .5) / (frequency + .5))
                tf = terms[term]
                score += idf * tf * 2.5 / (tf + 1.5 * (.25 + .75 * sum(terms.values()) / max(average, 1)))
            # 单个通用二元词不能成为规则判断的依据。
            topics = [t for t in doc['topics'] if t.lower() in query and t not in BACKGROUND]
            if doc['kind'] == 'experience' and not topics and not (overlap - BACKGROUND):
                continue
            if doc['kind'] == 'experience' and any(t in query and t in doc['title'].lower() for t in ('选课','缓考','实习','科研','高数','prp','面试','保研','考研','进组')):
                topics.append('经验')
            if not topics and (len(overlap) < 3 or doc['id'].startswith(('spring27-', 'final26-', 'prp-', 'defer-'))):
                continue
            score += 2 * max((len(t) for t in topics), default=0)
            ranked.append({**doc, 'score': round(score, 4), 'applicability': self.applicability(doc, profile, as_of)})
        # 只有已生效且适用于当前背景的版本可以淘汰旧版本。
        superseded = {old for d in docs if d['kind'] == 'policy' and self.applicability(d, profile, as_of) == 'applicable' for old in d.get('supersedes', [])}
        for d in ranked:
            if d['id'] in superseded:
                d['applicability'] = 'superseded'
        ranked.sort(key=lambda d: d['score'], reverse=True)
        usable = [d for d in ranked if d['applicability'] == 'applicable'][:limit]
        if kind == 'experience' and usable:
            # 具体问题的强匹配优先，排除只碰巧共享宽泛主题的低分结果。
            cutoff = usable[0]['score'] * .36
            usable = [d for d in usable if d['score'] >= cutoff]
        excluded = [d for d in ranked if d['applicability'] != 'applicable'][:limit]
        for i, doc in enumerate(usable, 1):
            doc['citation'] = f'S{i}'
        return usable, excluded

    def retrieve(self, query, profile, as_of, kind='policy', local=(), limit=4,
                 relevant=None, method='hybrid', hints=''):
        from .language import expand
        from .retrieval import rank
        docs = [d for d in [*self.documents,*local] if d['kind']==kind]
        probe = query if method=='baseline' else expand(query)[0]+' '+hints
        base, excluded = self.search(probe,profile,as_of,len(docs),kind,local)
        allowed = relevant or (lambda d: True)
        base = [d for d in base if allowed(d)]
        excluded = [d for d in excluded if allowed(d)][:3]
        if method=='baseline':
            return base[:limit],excluded,method
        active = [d for d in docs if self.applicability(d,profile,as_of)=='applicable']
        superseded = {old for d in active if kind=='policy' for old in d.get('supersedes',[])}
        candidates = [d for d in active if d['id'] not in superseded
                      and semester_matches(d,query) and allowed(d)]
        found, backend = rank(query,candidates,{d['id'] for d in base},method,limit)
        for i,d in enumerate(found,1):
            d['citation'] = ('S' if kind=='policy' else 'E')+str(i)
        return found,excluded,backend
