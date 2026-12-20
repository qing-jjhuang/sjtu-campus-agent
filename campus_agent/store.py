import json
import sqlite3
import uuid
import re
from datetime import date
from contextlib import contextmanager, closing
from pathlib import Path


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        with self.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, state TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, session_id TEXT, title TEXT, done INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS experience(url TEXT PRIMARY KEY, document TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS forum_topics(uid TEXT PRIMARY KEY,day TEXT NOT NULL,section TEXT NOT NULL,title TEXT NOT NULL,tags TEXT NOT NULL);
            ''')

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            with db:
                yield db

    def get(self, session_id):
        with self.connection() as db:
            row = db.execute('SELECT state FROM sessions WHERE id=?', (session_id,)).fetchone()
        return json.loads(row['state']) if row else {'profile': {}, 'pending': ''}

    def save(self, session_id, state, question, answer):
        with self.connection() as db:
            db.execute('INSERT OR REPLACE INTO sessions VALUES(?,?)', (session_id, json.dumps(state, ensure_ascii=False)))
            db.executemany('INSERT INTO messages(session_id,role,content) VALUES(?,?,?)', [(session_id, 'user', question), (session_id, 'assistant', answer)])

    def tasks(self, session_id):
        with self.connection() as db:
            return [dict(r) for r in db.execute('SELECT id,title,done FROM tasks WHERE session_id=? ORDER BY rowid', (session_id,))]

    def add_task(self, session_id, title):
        with self.connection() as db:
            db.execute('INSERT INTO tasks(id,session_id,title) SELECT ?,?,? WHERE NOT EXISTS (SELECT 1 FROM tasks WHERE session_id=? AND title=? AND done=0)', (uuid.uuid4().hex, session_id, title, session_id, title))

    def experiences(self):
        with self.connection() as db:
            return [json.loads(r[0]) for r in db.execute('SELECT document FROM experience ORDER BY rowid DESC')]

    def save_experience(self, data, *, insert_only=False):
        from .knowledge import validate
        from .forum import section,SECTIONS
        url = data['url'].strip().split('?')[0].split('#')[0].rstrip('/')
        if not re.fullmatch(r'https://shuiyuan\.sjtu\.edu\.cn/t/(?:[^/?#]+/)?\d+(?:/\d+)?', url):
            raise ValueError('请填写水源话题链接')
        fields = {k:data.get(k,'').strip() for k in ('title','text','college','cohort','published_at','permission_note','keywords','case_type')}
        if len(fields['text']) > 1800 or any(len(v)>120 for k,v in fields.items() if k!='text'):
            raise ValueError('内容过长')
        if fields['cohort'] and not re.fullmatch('20[0-9]{2}', fields['cohort']):
            raise ValueError('年级格式错误')
        if re.search(r'1[3-9]\d{9}|[\w.+-]+@[\w.-]+|sk-[\w-]{16,}|(?:微信|QQ|内推码|手机号|群号)\s*[:：]\s*\w+', ' '.join(fields.values()),re.I):
            raise ValueError('请先去除联系方式或密钥')
        tags = [t for t in re.split(r'[\s、,，]+',fields['keywords']) if t]
        doc = validate(dict(id=uuid.uuid4().hex, url=url, kind='experience',
                            title=fields['title'], text=fields['text'],
                            topics=tags or re.findall(r'[\w]+',fields['title']), verified_at=date.today().isoformat(),
                            keywords=fields['keywords'], case_type=fields['case_type'],
                            published_at=fields['published_at'], permission_note=fields['permission_note'],
                            colleges=[fields['college']] if fields['college'] else [],
                            cohorts=[fields['cohort']] if fields['cohort'] else []))
        with self.connection() as db:
            prev=db.execute('SELECT document FROM experience WHERE url=?',(url,)).fetchone()
            old=json.loads(prev[0]) if prev else {}
            doc['id']=old.get('id',doc['id'])
            doc['section']=data.get('section') or old.get('section') or section(doc)
            if doc['section'] not in SECTIONS:
                raise ValueError('未知主题')
            sql = 'INSERT OR IGNORE INTO experience VALUES(?,?)' if insert_only else 'INSERT OR REPLACE INTO experience VALUES(?,?)'
            return db.execute(sql, (url,json.dumps(doc,ensure_ascii=False))).rowcount

    def set_task(self, session_id, task_id, done):
        with self.connection() as db:
            db.execute('UPDATE tasks SET done=? WHERE id=? AND session_id=?', (int(done), task_id, session_id))
