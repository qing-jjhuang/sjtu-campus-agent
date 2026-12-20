"""校园中文预处理、规则槽位识别及轻量监督意图分类。"""
import json
import logging
import re
import unicodedata
from functools import lru_cache
from .config import ROOT

ALIASES = {
    '通核':'通识核心课', '课满了':'名额已满', '满员':'名额已满', '加名额':'扩容',
    '二专':'辅修', '刷绩点':'刷分', '延考':'缓考', '晚点考':'缓考', '推迟考试':'缓考',
    '延期考试':'缓考', '考试延期':'缓考', '跑错':'走错', '晚到':'迟到', '校卡':'校园卡',
    '考试地点':'考场', '考室':'考场', '换专业':'转专业', '转系':'转专业',
    '课题组':'实验室', '进实验室':'进组', '找工':'求职', '推免':'保研',
    '本科生研究计划':'PRP', '期末周':'考试周',
    '提高绩点':'刷分', '考过的课':'重修额度', '学费':'缴费', '没交钱':'欠费',
    '退选':'退课', '加课':'扩容', '名额已满':'课满', '提前交卷':'考试',
    '病假证明':'病假单', '生病去不了':'因病缺考', '电子词典':'电子设备',
    '及格的课':'重修额度', '已经通过的课':'重修额度', '再修一遍':'重修额度',
    '一刻钟':'15分钟', '考试教室':'考场', '进场':'入场', '记错考场':'走错考场',
}
COLLEGES = {'数院':'数学科学学院', '机动学院':'机械与动力工程学院', '安泰':'安泰经济与管理学院',
            '电院':'电子信息与电气工程学院','软院':'软件学院','计院':'计算机学院'}
WORDS = set(ALIASES) | set(ALIASES.values()) | set(COLLEGES.values()) | set(
    '通选课 重修免修考 预推免 交我办 选课 试选 海选 抢选 退课 课程替代 跨保 学积分 考试周 '
    '非学位 病假单 教学秘书 培养计划 培养方案 学分认定 先修课 课程代码 重修额度 通识核心课程'.split())
STOP = set('的 了 怎么 如何 能否 是否 需要 哪些 一下 请问 什么 可以 为什么 怎么办 我 我是 水源 有 上 也 还 这 是 与 和 那 想 这个 吗 个 在 该 要 有哪些 经验 同学 学生'.split())
DIGITS = dict(zip('零一二三四五六七八九两', '01234567892'))


def _number(m):
    s = m[0]
    if '十' in s:
        a,b = s.split('十',1)
        return DIGITS.get(a,'1') + DIGITS.get(b,'0')
    return ''.join(DIGITS[c] for c in s)


def normalize(text):
    text = unicodedata.normalize('NFKC', text).strip()
    text = re.sub(r'([Pp])\s*[Rr]\s*[Pp](?![a-zA-Z])','PRP', text)
    text = re.sub(r'(\d)\s+(?=级|小时|分钟|年|门|学分)',r'\1',text)
    text = re.sub(r'(?<!\d)([2-3]\d)级',r'20\1级',text)
    text = re.sub(r'[一二三四五六七八九两]?十[一二三四五六七八九]?|[零一二三四五六七八九两]+',
                  lambda m: _number(m) if re.match(r'\s*(?:个?半?小时|分钟|门|学分|周时间|[hH]\b)',text[m.end():]) else m[0],text)
    text = re.sub(r'(\d+)\s*个?半小时',lambda m: m[1]+'.5小时',text)
    text = re.sub(r'(?<=\d)\s+(?=级|小时|分钟|年|门|学分)','',text)
    return text


def expand(text):
    extra = list(dict.fromkeys(v for k,v in ALIASES.items() if k in text and v not in text))
    return ' '.join([text,*extra]), extra


@lru_cache(maxsize=1)
def segmenter():
    try:
        import jieba
        import jieba.posseg as pos
    except ImportError:
        return None
    jieba.setLogLevel(logging.ERROR)
    tokenizer = jieba.Tokenizer()
    tokenizer.initialize()
    for w in sorted(WORDS):
        tokenizer.add_word(w, freq=100000, tag='campus')
    return pos.POSTokenizer(tokenizer)


@lru_cache(maxsize=1024)
def segment(text):
    seg = segmenter()
    if not seg:
        return tuple((s,'ngram') for s in re.findall(r'[a-zA-Z0-9]+|[\u4e00-\u9fff]{1,2}',text))
    return tuple((x.word.lower(),x.flag) for x in seg.cut(text,HMM=True) if x.word.strip() and x.flag!='x')


def terms(text):
    return [w for w,_ in segment(text) if w not in STOP and len(w)>1]


@lru_cache(maxsize=1)
def classifier():
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.svm import LinearSVC
        from sklearn.pipeline import make_pipeline
    except ImportError:
        return None
    samples = json.loads((ROOT/'data'/'intents.json').read_text(encoding='utf-8'))
    x,y=zip(*[(q,label) for label,questions in samples.items() for q in questions])
    return make_pipeline(TfidfVectorizer(analyzer='char',ngram_range=(1,3),sublinear_tf=True),
                         LinearSVC(C=1.5,class_weight='balanced',random_state=42,dual=True)).fit(x,y)


def predict(text):
    model=classifier()
    if model is None:
        return []
    scores=model.decision_function([text[:600]])[0]
    return [{'label':str(model.classes_[i]),'margin':round(float(scores[i]),3)}
            for i in scores.argsort()[::-1][:3]]


def annotation(text):
    """Return evidence spans without interpreting a mentioned cohort as the speaker's."""
    patterns={'入学年级':r'20\d{2}级', '课程代码':r'\b[A-Z]{2,6}\d{3,5}[A-Z]?\b|(?<![A-Za-z])[A-Z]{2,6}\d{3,5}(?!\d)',
              '时间预算':r'\d+(?:\.\d+)?\s*(?:个?小时|[hH]\b)', '迟到时长':r'(?:迟到|晚到|晚了)\s*(?:了)?\s*\d+\s*分钟',
              '学期':r'(?:(?:20\d{2}[-—])?20\d{2}\s*年?(?:学年)?)?\s*[春秋]季(?:学期)?',
              '时刻':r'(?:\d{1,2}月\d{1,2}日\s*)?\d{1,2}:\d{2}', '数量':r'\d+(?:门|学分)',
              '学院':r'|'.join(map(re.escape,sorted(set(COLLEGES)|set(COLLEGES.values()),key=len,reverse=True))),
              '考试类型':r'通选课|重修免修考|过程性考试|期末考试|期中考试'}
    result=[]
    for label,pattern in patterns.items():
        for m in re.finditer(pattern,text):
            name=m[0].strip()
            negated=bool(re.search(r'并非|不是|不属于|不算', text[max(0,m.start()-3):m.start()]))
            result.append({'type':label,'value':COLLEGES.get(name,name),'negated':negated,'start':m.start()})
    for m in re.finditer(r'(?:我是|我在|我来自|就读于|本人)(?:20\d\d级)?([\u4e00-\u9fff]{2,14}?学院)',text):
        if not any(e['type']=='学院' and e['start']==m.start(1) for e in result):
            result.append({'type':'学院','value':m[1],'negated':False,'start':m.start(1)})
    return sorted(result,key=lambda x:x['start'])[:18]


def profile_text(text):
    text = re.sub(r'(?<=我是)(20\d\d级)?('+'|'.join(COLLEGES)+r')(?=[，,。的学生\d]|$)',
                  lambda m:(m[1] or '')+COLLEGES[m[2]],text)
    return text


def analyze(text):
    parts = segment(text[:600])
    return {'tokens':[{'word':w,'pos':p} for w,p in parts[:40]],
            'keywords':list(dict.fromkeys(terms(text[:600])))[:12],
            'entities':annotation(text), 'expansions':expand(text)[1],
            'predictions':predict(text), 'segmenter':'Jieba' if segmenter() else 'ngram'}
