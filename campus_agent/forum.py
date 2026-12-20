"""Local topic discovery. Directory results are never used as factual evidence."""
from collections import Counter
from datetime import date
from functools import lru_cache
import math
import re
from .knowledge import tokens
from .language import normalize, expand

SECTIONS = ('学习','考试','职业规划','求职','招聘')
LINK = 'https://shuiyuan.sjtu.edu.cn/t/topic/'
PRIVATE = re.compile(r'@|://|[0-9]{6,}|sk-[a-zA-Z0-9-]{10,}|微信|联系方式|加群|内推码|群号|手机号码|[\x00-\x1f<>]|\b(?:QQ|vx)\b',re.I)
JOBS = re.compile(r'内推|在招|招人|招聘|找岗位|招实习|投递链接|有哪些.{0,10}岗位|实习机会|实习岗位')
HISTORY = re.compile('历史|过往|往年|以前|归档|旧帖')
CITIES = ('上海','北京','深圳','杭州','南京','苏州','广州','成都','武汉','西安')
NOISE = set('水源 源上 学长 学姐 同学 哪些 经验 怎么 如何 目前 最近 今年 分享 请问 找到 一下 有没 没有 相关 关于 推荐 还有 什么 帖子 原帖 信息 想找 能不 不能 可以 案例 有关 的帖 方面 个人 大家 说说 求助 一些 建议 介绍 感觉 需要 讨论 了解 这个 具体 一点 上有 想问'.split())
COURSES = ('模电|模拟电路|模拟电子','数电|数字电路','大物|大学物理','线代|线性代数',
           '高数|高等数学','概统|概率统计','大学英语|大英|综合英语','数据结构','托福|TOEFL',
           '雅思|IELTS','电工学','编译原理','操作系统','计算机网络','数理方法','工程力学',
           '四级|四六级','六级|四六级','人工智能基础','考研数学|数学一|数一')
SPECIALTIES = ('多模态|VLM','强化学习|RL','搜推|搜广推|推荐系统','算法','机器人|机械臂|具身',
               '量子','游戏','芯片|集成电路|NPU','智能体|Agent','大模型|LLM|VLM',
               '前端','后端','视觉|视频理解','数据分析','产品经理','传感器','投资')
EMPLOYERS = '华为 腾讯 美团 小米 阿里 淘天 蚂蚁 比亚迪 字节 宁德时代 游族 清微智能 新凯来 Sharpa'.split()


def matches_focus(query,text,groups):
    wanted=[g for g in groups if re.search(g,query,re.I)]
    return not wanted or any(re.search(g,text,re.I) for g in wanted)


def section(doc):
    if doc.get('section') in SECTIONS:
        return doc['section']
    name=doc['title']
    if JOBS.search(name):
        return '招聘'
    if re.search('保研|读研|读博|职业|转行',name):
        return '职业规划'
    if re.search('实习|求职|面试|简历|就业|秋招',name):
        return '求职'
    if re.search('考试|复习|备考|缓考|考研',name):
        return '考试'
    return '学习'


def check_entry(row):
    if not isinstance(row,list) or len(row)!=5 or not all(isinstance(s,str) for s in row):
        raise ValueError('目录记录格式错误')
    uid,day,category,title,tags=row
    if not re.fullmatch(r'[1-9][0-9]{0,9}',uid) or category not in SECTIONS:
        raise ValueError('话题或分类错误')
    if date.fromisoformat(day).isoformat()!=day or day>date.today().isoformat():
        raise ValueError('日期无效')
    if not 3<=len(title.strip())<=90 or len(tags)>200 or PRIVATE.search(title+' '+tags):
        raise ValueError('标题或标签需脱敏')
    return uid, day, category, title.strip(), tags.strip()


def save_catalog(store, entries):
    if not isinstance(entries,list) or not 0<len(entries)<=2000:
        raise ValueError('请按批次导入')
    rows=[check_entry(row) for row in entries]
    with store.connection() as db:
        before=db.total_changes
        db.executemany('INSERT OR IGNORE INTO forum_topics VALUES(?,?,?,?,?)',rows)
        return db.total_changes-before


def counts(store):
    with store.connection() as db:
        return dict(db.execute('SELECT section,count(*) FROM forum_topics GROUP BY section'))


def job_status(day,today):
    if not day or (date.fromisoformat(today)-date.fromisoformat(day)).days>45:
        return '历史线索'
    return '在招状态未核实'


def suitable(query,doc,today):
    """Filter job leads *before* they enter the neural shortlist."""
    hiring = section(doc)=='招聘'
    if JOBS.search(query):
        if not hiring:
            return False
    heading=doc['title']+' '+doc.get('keywords','')
    text=heading+' '+doc.get('text','').split('可尝试的下一步')[0]
    if not hiring:
        return matches_focus(query,text,COURSES)
    if not (JOBS.search(query) or re.search('哪里投|找.{0,9}实习|实习.{0,5}机会',query)):
        return False
    if job_status(doc.get('published_at'),today)=='历史线索' and not HISTORY.search(query):
        return False
    if not matches_focus(query,heading,EMPLOYERS) or not matches_focus(query,heading,SPECIALTIES):
        return False
    cities=[c for c in CITIES if c in query]
    if cities and not any(c in text for c in cities):
        return False
    if ('实习' in query and '实习' not in heading) or ('校招' in query and '校招' not in heading):
        return False
    if '内推' in query and '内推' not in heading:
        return False
    if re.search('本科|大[一二三四]',query) and re.search('硕士及以上|研究生及以上|限硕士',text):
        return False
    return True


@lru_cache(maxsize=4096)
def features(title,tags):
    return Counter(tokens(title+' '+title+' '+tags))


def browse(store,query='',category='',today=None,limit=10,offset=0,omit=(),suggest=False):
    if category not in ('',*SECTIONS) or not isinstance(query,str) or len(query)>4000:
        raise ValueError('检索条件错误')
    if type(offset)!=int or not 0<=offset<=100000:
        raise ValueError('页码错误')
    today=today or date.today().isoformat()
    q=normalize(query[:500])
    if (JOBS.search(q) or (any(c in q for c in CITIES) and '实习' in q)) and not category:
        category='招聘'
    with store.connection() as db:
        rows=db.execute("SELECT * FROM forum_topics WHERE day<=? AND (?='' OR section=?) ORDER BY day DESC,uid DESC",
                        (today,category,category)).fetchall()
    words=set(tokens(expand(q)[0]))-NOISE
    words={w for w in words if not w.isdigit() or len(w)>=3}
    df=Counter()
    candidates=[]
    for uid,day,group,title,tags in rows:
        if uid in omit:
            continue
        if suggest and group=='招聘' and q and category!='招聘':
            continue
        if group!='招聘' and q and not matches_focus(q,title+' '+tags,COURSES):
            continue
        if group=='招聘' and q and not suitable(q if JOBS.search(q) else '招聘 '+q,
                dict(title=title,keywords=tags,published_at=day,section=group),today):
            continue
        freq=features(title,tags)
        overlap=words & freq.keys()
        if words and not overlap and not (category=='招聘' and re.fullmatch('(?:水源上?)?(?:有哪些|最近)?招聘[?]?',q)):
            continue
        df.update(overlap)
        candidates.append((uid,day,group,title,tags,overlap,freq))
    hits=[]
    common=Counter()
    for uid,day,group,title,tags,overlap,freq in candidates:
        score=sum(math.log((len(rows)+1)/(df[w]+.5))*freq[w]/(freq[w]+1.2) for w in sorted(overlap))
        if q and q.lower() in title.lower():
            score+=8
        common.update(set(tags.split())-words-NOISE)
        hits.append((score,dict(url=LINK+uid,title=title,published_at=day,section=group,
                               keywords=tags,status=job_status(day,today) if group=='招聘' else '仅索引')))
    hits.sort(key=lambda item:item[0],reverse=True)
    popular=sorted(((k,v) for k,v in common.items() if v>=2),key=lambda p:(-p[1],p[0]))[:6]
    return dict(total=len(hits),items=[h for _,h in hits[offset:offset+limit]],tags=popular)


def related(store,query,today,experiences):
    skip={d['url'].split('/t/')[-1].split('topic/')[-1].split('/')[0] for d in experiences}
    if not (set(tokens(query))-NOISE) and not JOBS.search(query):
        return []
    return browse(store,query,today=today,limit=5,omit=skip,suggest=True)['items']
