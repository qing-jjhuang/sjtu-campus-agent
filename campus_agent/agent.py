import re
import time
from datetime import datetime, timezone, timedelta
from . import llm, forum
from .community import destinations, local_summary, selected_cases, resolve_cases, note_tasks
from .config import model_config
from .language import normalize, analyze, expand, profile_text

PROFILE_KEYS = {'college', 'cohort', 'goal', 'weekly_hours', 'course_type', 'reason', 'exam_phase'}
EXAM_KEYS = ('course_type', 'reason', 'exam_phase')
TOPICS = {
    '缓考': '缓考|病假单|因病缺考',
    '考场': '走错|迟到|考场|考室|开卷|考试周|期末周|考试安排|考试时间|期末考试|监考|交卷|准考证|电子设备|开考时间|入场|期末.{0,10}(?:带|在哪|地点|时间)',
    '升学': '保研|跨保|推免|直博|考研|读研',
    '科研': '科研|研究计划|进组|实验室|导师|论文|prp|大创',
    '实习': '实习|求职|简历|面试|找工作',
    '转专业': '转专业|非学位|双学位|课程替代',
    '选课': '选课|退课|抢选|试选|海选|第三轮|通核|通识|辅修|重修|刷分|扩容|英语学分|综合英语|个性化英语|评教|课满|缴费|欠费|名额',
    '培养': '排课|毕业|先修|培养|学分|课表|课程规划|下学期课程',
    '规划': '规划|学习计划|复习|时间安排|学习建议|备考',
}


def classify(text):
    return next((name for name, pattern in TOPICS.items() if re.search(pattern, text, re.I)), '')


def update_profile(profile, supplied, message, topic, continuation):
    if not isinstance(supplied, dict) or set(supplied) - PROFILE_KEYS:
        raise ValueError('背景字段不合法')
    for key, value in supplied.items():
        if not isinstance(value, (str, int)) or len(str(value)) > 200:
            raise ValueError('背景字段过长或类型错误')
        if str(value).strip():
            profile[key] = str(value).strip()
        else:
            profile.pop(key, None)
    prefix = r'(?:我是|我在|我来自|我就读于|本人)' if not continuation else r'(?:^|我是|我在|本人|[，, ])'
    college = re.search(prefix + r'(?:20\d\d级)?([\u4e00-\u9fff]{2,14}?学院)', message)
    cohort = re.search(prefix + r'(?:[\u4e00-\u9fff]{2,14}学院的?)?(20\d\d)(?:级|年入学|$)', message)
    hours = re.search(r'(?:每周|一周|改成|改为|只有|只剩|能投入|^)\D{0,9}(\d{1,3}(?:\.\d+)?)\s*(?:个?小时|h)', message, re.I)
    for field, match in [('college',college), ('cohort',cohort), ('weekly_hours',hours)]:
        if match:
            profile[field] = match[1]
    if 'cohort' in profile:
        profile['cohort'] = profile['cohort'].removesuffix('级')
        if not re.fullmatch(r'20\d\d', profile['cohort']):
            raise ValueError('请填写四位入学年份')
    if 'weekly_hours' in profile and not 0 <= float(profile['weekly_hours']) <= 168:
        raise ValueError('每周时间应在 0 至 168 小时之间')
    if topic == '缓考':
        for field, pattern in [
            ('course_type', '通选课|过程性考试|重修免修考|必修课期末|专业课期末|期末考试|期末考'),
            ('reason', '突发疾病|生病|发烧|发热|因病|竞赛|不可抗力|考研备考|走错|睡过头'),
            ('exam_phase', '尚未开始|还没开始|没开考|考试前|明天考|明天的|下周考|考试结束|已经结束|考完了|正在考试|已经开考|进行中')]:
            for match in re.finditer(pattern, message):
                if message[:match.start()].endswith(('不是','并非','不属于')):
                    if profile.get(field)==match[0]:
                        profile.pop(field)
                    continue
                profile[field] = match[0]
                break


def followup(state, message, predictions=()):
    old = state.get('topic', '')
    new = classify(expand(message)[0])
    if re.search('水源|本机笔记|本地笔记',message) and not new:
        new = '保研' if re.search('保研|推免|跨保',message) else '水源'
    reset = re.match(r'换个问题|新问题|另外问|换个话题', message)
    short = re.match(r'那|如果|还有|然后|怎么改|改成|改为|只有|继续|上面|这个|第二|第一|已完成|我完成|能不能再|具体|再具体|需要什么|要什么|什么时候|每周|只剩|我每周|能详细|帮我调整|下一步|还需要|我只有|已经完成', message)
    same_exam = old == '缓考' and new == '考场' and state.get('pending')
    carry = bool(old and not reset and (same_exam or (not new and (short or state.get('pending'))) or (new == old and short)))
    if not carry and not new and predictions and not re.search('补办|挂失|报修|充值',message):
        best = predictions[0]
        if best['label']!='其他' and best['margin']>-.32 and best['margin']-predictions[1]['margin']>.22:
            new = best['label']
    topic = old if carry else new
    prior = state.get('context', '') if carry else ''
    return topic, carry, (prior[:1200] + '\n补充：' + message if prior else message)


def draft(answer):
    lines, tasks = [], []
    for line in answer.splitlines():
        match = re.fullmatch(r'[\s*•-]*待办[｜|：:]\s*(.{1,250})', line)
        if match:
            tasks.append(match[1].strip())
        else:
            lines.append(line)
    return '\n'.join(lines).strip(), list(dict.fromkeys(tasks))[:3]


class Agent:
    def __init__(self, knowledge, store, clock=None):
        self.knowledge, self.store = knowledge, store
        self.clock = clock or (lambda: datetime.now(timezone(timedelta(hours=8))))

    def chat(self, session_id, message, profile=None, offline=False):
        start = time.monotonic()
        if not isinstance(message, str) or not 1 <= len(message.strip()) <= 4000:
            raise ValueError('问题长度须为 1～4000 字')
        message = message.strip()
        if re.search(r'sk-[\w-]{16,}',message):
            raise ValueError('请勿输入密钥')
        original = message
        message = normalize(message)
        if re.search(r'sk-[\w-]{16,}',message,re.I):
            raise ValueError('请勿输入密钥')
        state = self.store.get(session_id)
        current = state['profile']
        labels = selected_cases(message, state)
        nlp = analyze(message)
        topic, carry, query = followup(state, message, nlp['predictions'])
        if labels:
            topic, carry, query = state.get('topic','水源'), True, message
        if not carry:
            for k in EXAM_KEYS:
                if k not in (profile or {}) or str(profile[k]) == current.get(k):
                    current.pop(k, None)
                    if profile and k in profile:
                        profile = {key:v for key,v in profile.items() if key != k}
        local_only = bool(labels or forum.JOBS.search(query) or re.search(r'水源|shuiyuan\.sjtu\.edu\.cn|本地笔记|本机笔记|学长学姐|原帖|源友|论坛上',query,re.I)) or bool(carry and state.get('local_only'))
        if not labels and state.get('job_query') and re.match(r'^(那|只看|改成|换成|还有|有没有|限|换到)',message) and (
                any(c in message for c in forum.CITIES) or re.search('实习|校招|本科|硕士|博士|历史|往年|内推',message)):
            old_job=state['job_query']
            if any(c in message for c in forum.CITIES):
                old_job=re.sub('|'.join(forum.CITIES),'',old_job)
            if re.search('实习|校招',message):
                old_job=re.sub('实习|校招','',old_job)
            query=old_job[:300]+' '+message
            local_only,carry,topic=True,True,'实习'
        elif local_only and carry and not classify(message) and '水源' not in message:
            query = state.get('local_topic','') + ' ' + message
        if not labels:
            state['job_query']=query[:450] if local_only and forum.JOBS.search(query) else ''
        update_profile(current, profile or {}, '' if local_only else profile_text(message), topic, carry)
        now = self.clock()
        today = now.date().isoformat()
        expanded = expand(query)[0]
        clauses = {}
        for part in re.split(r'[?。!;]|另外|以及|还想问', message):
            intent = classify(expand(part)[0])
            if intent and intent not in clauses:
                clauses[intent] = part.strip(' ,')
        topics = list(dict.fromkeys(t for t in [topic,*clauses] if t))
        nlp.update(topics=topics, continuation=carry, normalized=message[:250])
        search = ''
        if topic == '缓考':
            search += ' 缓考'
            if re.search('因病|生病|发烧|病假|证明|材料',query):
                search += ' 证明材料'
        if topic == '科研' and re.search('科研入门|本科生研究计划|prp|进组', query, re.I):
            search += ' PRP'
        if topic == '选课' and re.search('选课|第[一二三]轮|什么时候|时间', query):
            search += ' 选课时间'
        if topic == '考场' and re.search('什么时候|几号|哪天|安排', query):
            search += ' 考试安排'
        def relevant(d, active=topics):
            if d['id'].startswith('defer-'):
                return '缓考' in active
            if d['id'].startswith(('exam-', 'final26-')):
                return '考场' in active or ('缓考' in active and bool(re.search('迟到|走错|考场', expanded)))
            if d['id'].startswith(('spring27-', 'select-')):
                return '选课' in active or ('培养' in active and d['id'].startswith('select-'))
            if d['id'].startswith(('transfer-', 'nondegree-')):
                return '转专业' in active
            if d['id'].startswith('prp-'):
                return '科研' in active
            return True
        links = destinations(query)
        notes = self.store.experiences()
        directory = []
        if labels:
            nlp.update(policy='empty',experience='reference')
            sources, excluded, blocked = [], [], []
            experiences, missing = resolve_cases(labels, state.get('case_refs',{}),
                [*self.knowledge.documents,*notes],current,today,self.knowledge.applicability)
            links = destinations(' '.join(n['title'] for n in experiences))
        else:
            if len(clauses)>1 and not carry:
                # Each question gets its own retrieval pass and a chance at the first page.
                groups, excluded, engines = [], [], []
                for intent,part in list(clauses.items())[:3]:
                    hits, skipped, backend = self.knowledge.retrieve(
                        part,current,today,relevant=lambda d: relevant(d,[intent]))
                    groups.append(hits)
                    excluded.extend(skipped)
                    engines.append(backend)
                pooled = [group[i] for i in range(4) for group in groups if i<len(group)]
                sources = list({d['id']:d for d in pooled}.values())[:4]
                excluded = list({d['id']:d for d in excluded}.values())[:3]
                for i,d in enumerate(sources,1):
                    d['citation'] = f'S{i}'
                nlp['policy'] = next((s for s in engines if s!='empty'),'empty')
            else:
                sources, excluded, nlp['policy'] = self.knowledge.retrieve(
                    query,current,today,relevant=relevant,hints=search)
            experiences, blocked, nlp['experience'] = self.knowledge.retrieve(
                query,current,today,kind='experience',local=notes,limit=3,
                relevant=lambda d:forum.suitable(query,d,today))
            if local_only or experiences:
                directory=forum.related(self.store,query,today,experiences)
            state['case_refs'] = {n['citation']:n['id'] for n in experiences}
        state['focused_cases'] = [n['citation'] for n in experiences]
        questions, actions, warnings, suggestions = [], [], [], []
        emergency = ('缓考' in topics or '考场' in topics) and re.search('走错|迟到|来不及|正在考试', expanded)
        if emergency:
            actions.append('先联系监考或任课教师，说明课程、所在位置和已迟到的分钟数，立刻核对正确考场。不要自行认定能缓考或补考。')
        if topic == '缓考' and re.search('我|能不能|可以吗|怎么办', query) and current.get('course_type') not in ('通选课','重修免修考','过程性考试'):
            for field, q in [('course_type','是什么课程和考试类型？'), ('reason','因为什么原因无法参加？'), ('exam_phase','还没开考、正在考试，还是已经结束？')]:
                if not current.get(field):
                    questions.append(q)
        if topic == '培养' or re.search('毕业学分|培养方案|先修|排课表', query):
            if not current.get('college'):
                questions.append('你所在的学院和专业是什么？')
            if not current.get('cohort'):
                questions.append('你是哪一年入学的？')
            warnings.append('尚未接入各学院完整培养方案，无法核定个人毕业学分或正式课表。')
        for field, q in [('college','请补充所在学院。'), ('cohort','请补充入学年份。')]:
            if any(d['applicability'] == 'needs_' + field for d in excluded) and not any(('学院' if field=='college' else '入学') in x for x in questions):
                questions.append(q)
        planning = topic in ('科研','实习','规划','培养') and not re.search('毕业需要多少|毕业要多少|几学分|多少学分|资格|截止|能否报名|能报名吗', query)
        if planning and re.search('计划|规划|安排|入门|怎么准备', query) and not current.get('weekly_hours'):
            questions.append('每周大约能投入几小时？')
        if excluded and not sources:
            warnings.append('命中的部分资料已过期或适用范围不符，可展开来源查看。')
        status = 'clarify' if questions else ('answered' if sources or planning else 'insufficient')
        config, mode, usage, error = model_config(), 'retrieval', {}, None
        answer = ''
        if not sources:
            answer = '当前没有足够的适用校方依据。涉及资格或截止时间，请查当期通知或向学院教学秘书核实。'
        tasks = self.store.tasks(session_id)
        context = {'北京时间':now.isoformat(timespec='minutes'), '待确认':questions, '限制':warnings,
                   '规划':planning, '行动清单进度':{'总数':len(tasks),'已完成':sum(t['done'] for t in tasks)}}
        if carry and not state.get('local_only') and not local_only:
            context['上轮模型给出的计划'] = state.get('suggestions', [])
            context['已确认的计划进度'] = [{'任务':t['title'],'完成':bool(t['done'])} for t in tasks if t['title'] in state.get('suggestions', [])]
        if local_only:
            status = 'answered' if experiences else 'insufficient'
            questions, warnings = [], []
            done={t['title'] for t in tasks if t['done']}
            suggestions = [t for t in note_tasks(experiences) if t not in done]
            if labels:
                actions = []
                parts = []
                for n in experiences:
                    tasks_for_note = note_tasks([n])
                    focus = f"[{n['citation']}] {n['title']}"
                    if tasks_for_note and tasks_for_note[0] in done:
                        focus += '\n这条笔记的建议任务已经完成。'
                    elif tasks_for_note:
                        focus += '\n建议先做这一步：' + tasks_for_note[0] + '。'
                    background='\n'.join(line for line in n['text'].splitlines()
                                         if not line.startswith('可尝试的下一步（整理建议）｜'))
                    focus += '\n案例背景：' + background.strip()
                    parts.append(focus)
                if missing:
                    parts.append('当前结果没有可用的 ' + '、'.join(missing) + '。请核对上轮编号和适用背景，或重新查询水源笔记。')
                answer = '\n\n'.join(parts)
            else:
                answer = local_summary(experiences, blocked, links)
            if not experiences and sources:
                answer += '\n\n另有相关校方资料，可在「依据与经验」中核对。'
            if directory:
                answer+='\n\n输入框下方有 '+str(len(directory))+' 条相关原帖线索，标题和标签仅供查找。'
            if any(forum.section(d)=='招聘' for d in experiences) or any(d['section']=='招聘' for d in directory):
                answer+='\n\n招聘信息仅反映发帖时的情况，是否仍可投递请打开原帖核实。'
        if not offline and config['enabled'] and config['key'] and not local_only and (sources or planning or (not topic and not excluded)):
            try:
                generated, usage = llm.generate(config, query, current, sources, context)
                answer, suggestions = draft(generated)
                if not answer or (sources and not re.search(r'\[S\d+\]', answer)):
                    raise RuntimeError('模型未返回有效正文或引用')
                mode = 'llm'
            except (RuntimeError, ValueError) as exc:
                error = str(exc)
                answer, suggestions = '', []
        if not answer:
            answer = '\n\n'.join(f"[{d['citation']}] {d['text']}" for d in sources[:3]) or '没有足够的适用依据，请查当期通知或咨询学院教学秘书。'
        if questions:
            answer += '\n\n还需确认\n' + '\n'.join('• ' + q for q in questions)
        answer = '\n\n'.join(actions + [answer] + warnings)
        trace = ['检索与范围核对', '模型回答' if mode == 'llm' else '本地查证', '等待补充' if questions else '已完成']
        state.update(topic=topic, local_only=local_only, local_topic=topic if local_only else '',
                     context=query[:3000] if not local_only else '', pending=query[:3000] if questions and not local_only else '',
                     suggestions=suggestions, last_evidence={'sources':sources,'excluded_sources':excluded,'experiences':experiences,'trace':trace,'community':links,'local':local_only,'nlp':nlp,'directory':directory})
        refs = sources + [{'url':d['url'],'citation':d['citation'],'title':d['title']} for d in experiences]
        history = state.get('history', []) + [{'role':'user','content':original}, {'role':'assistant','content':answer,'sources':refs,'mode':mode,'community':links}]
        state['history'] = history[-10:]
        self.store.save(session_id, state, original, answer)
        return dict(answer=answer,status=status,mode=mode,profile=current,questions=questions,warnings=warnings,
                    suggestions=suggestions,model_error=error,usage=usage,elapsed_ms=round((time.monotonic()-start)*1000),**state['last_evidence'])
