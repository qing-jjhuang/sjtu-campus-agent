"""水源导航只生成固定的站内链接，不请求论坛或传递学生问题。"""
import re

BASE = 'https://shuiyuan.sjtu.edu.cn'
PATHS = {
    '选课': '/tag/146-tag/146',
    '保研': '/tag/331-tag/331',
    '课业学习': '/c/sjtu-study/academic-study/61',
    '学习进阶': '/c/life-experience/study-experience/89',
    '科研科创': '/c/sjtu-study/research-innovation/85',
    '职场生涯': '/c/life-experience/workplace-experience/92',
    '经验分享': '/tag/9-tag/9',
}
ROUTES = (
    ('选课|抢课|抢选|选修|通识|退课|通核|选老师|课表', ('选课','课业学习')),
    ('保研|推免|夏令营|预推免|直博', ('保研','学习进阶')),
    ('科研|实验室|进组|导师|prp|大创|论文', ('科研科创','学习进阶')),
    ('实习|面试|求职|简历|秋招|春招|找工作', ('职场生涯','经验分享')),
    ('考试|缓考|高数|复习|补考|重修|期末|学分', ('课业学习','经验分享')),
    ('转专业|考研|出国|留学|读研', ('学习进阶','经验分享')),
)


def destinations(query):
    names = []
    for pattern, categories in ROUTES:
        if re.search(pattern, query, re.I):
            names.extend(categories)
    if not names and '水源' in query:
        names = ['经验分享','课业学习','学习进阶','科研科创','职场生涯']
    return [{'title': name, 'url': BASE + PATHS[name]} for name in dict.fromkeys(names)][:5]


def selected_cases(message, state):
    """识别上一组本地笔记的引用。选课轮次和“第一份实习”不是编号。"""
    if re.match(r'换个问题|新问题|另外问|换个话题', message):
        return []
    labels = []
    for m in re.finditer(r'(?<![a-z0-9])E\s*(\d{1,3})(?![a-z0-9])|第\s*([一二三四五六七八九\d])\s*(?:个案例|个例子|个帖子|条笔记|条经验|篇帖子|个(?=怎么|具体|呢|吧|[？?。，]|$)|条(?=怎么|具体|呢|[？?。，]|$))', message, re.I):
        number = m[1] or m[2]
        if not m[1] and not state.get('case_refs'):
            continue
        label = 'E' + (str(int(number)) if number.isdecimal() else str('一二三四五六七八九'.index(number)+1))
        if label not in labels:
            labels.append(label)
    if not labels and state.get('local_only') and re.match(r'^(?:那|再)?(?:具体怎么做|下一步|怎么落实|给我步骤|详细说说|展开说说|怎么操作|这条|这个案例)', message):
        labels = state.get('focused_cases', [])
    return labels


def note_tasks(notes):
    """只取笔记中明确标出的行动建议，避免把原帖的陈述转成任务。"""
    result = []
    for n in notes:
        for line in n['text'].splitlines():
            if line.startswith('可尝试的下一步（整理建议）｜'):
                task = line.split('｜',1)[1].split('。',1)[0].strip()
                if 0 < len(task) <= 250 and task not in result:
                    result.append(task)
    return result[:3]


def resolve_cases(labels, refs, documents, profile, today, applicability):
    by_id = {n['id']: n for n in documents if n['kind']=='experience'}
    result, missing = [], []
    for label in labels:
        doc = by_id.get(refs.get(label))
        if not doc or applicability(doc,profile,today) != 'applicable':
            missing.append(label)
        else:
            result.append(dict(doc,citation=label,applicability='applicable'))
    return result, missing


def local_summary(notes, blocked, links):
    if notes:
        jobs=any(n.get('section')=='招聘' for n in notes)
        parts = ['以下是本机收录的招聘线索。只列出帖子明确提及的内容。' if jobs else '以下是个人经验。涉及资格和时间，请核对校方通知。']
        for note in notes:
            info = ' · '.join(x for x in (note.get('case_type'), note.get('published_at')) if x)
            parts.append(f"[{note['citation']}] {note['title']}\n" + (info + '\n' if info else '') + note['text'])
    else:
        parts = ['本机暂时没有匹配的水源笔记。']
    missing = {n['applicability'] for n in blocked}
    if missing.intersection({'needs_college','needs_cohort'}):
        parts.append('有笔记限定了适用范围，请在「我的背景」补充学院和入学年份再查。')
    if links:
        parts.append('可以点击编号查看原帖，或追问“第二个案例怎么做？”' if len(notes)>1 else '以下入口可查看水源讨论。本次只检索了本机笔记。')
    return '\n\n'.join(parts)
