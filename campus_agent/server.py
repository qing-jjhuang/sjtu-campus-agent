"""只监听回环地址的本地开发服务，不用于公网部署。"""
import json
import os
import re
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from .agent import Agent
from . import forum
from .config import ROOT, load_env, model_config
from .knowledge import Knowledge
from .store import Store

WEB = ROOT / 'web'


def make_server(port=8765, db_path=None, knowledge_path=None):
    agent = Agent(Knowledge(knowledge_path or ROOT / 'data' / 'knowledge'), Store(db_path or ROOT / 'runtime' / 'agent.sqlite3'))
    csrf = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # 不将对话、凭据或访问参数写进访问日志。

        def reply(self, value, code=200):
            raw = json.dumps(value, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(raw)

        def valid_host(self):
            return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

        def session(self, body):
            sid = body.get('session_id', '')
            if not isinstance(sid, str) or not re.fullmatch(r'[a-f0-9]{32}', sid):
                raise ValueError('会话编号不合法')
            return sid

        def do_GET(self):
            if not self.valid_host():
                return self.reply({'error': '请求主机不合法'}, 403)
            path = urlparse(self.path).path
            if path == '/api/health':
                cfg = model_config()
                return self.reply({'app': 'campus-agent', 'ok': True, 'csrf': csrf, 'model': cfg['model'],
                                   'llm_ready': bool(cfg['enabled'] and cfg['key']),
                                   'documents': len(agent.knowledge.documents),
                                   'sources': [{k: d.get(k) for k in ('kind','url')} for d in agent.knowledge.documents if d['kind']=='policy']})
            assets = {'/': ('index.html', 'text/html; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'), '/style.css': ('style.css', 'text/css; charset=utf-8')}
            if path not in assets:
                return self.reply({'error': '未找到'}, 404)
            filename, mime = assets[path]
            raw = (WEB / filename).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            if not self.valid_host() or self.headers.get('X-Agent-Token') != csrf:
                return self.reply({'error': '请从本机页面发起请求'}, 403)
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= (750000 if self.path=='/api/catalog/import' else 20000):
                    raise ValueError('请求体大小不合法')
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('请求体应为对象')
                sid = self.session(body)
                if self.path == '/api/catalog/import':
                    added=forum.save_catalog(agent.store,body['entries'])
                    return self.reply({'added':added,'counts':forum.counts(agent.store)})
                if self.path == '/api/catalog':
                    return self.reply(dict(forum.browse(agent.store,body.get('query',''),body.get('section',''),
                                                       offset=body.get('offset',0)),counts=forum.counts(agent.store)))
                if self.path == '/api/experience':
                    if 'url' in body:
                        if not all(isinstance(v,str) for v in body.values()):
                            raise ValueError()
                        agent.store.save_experience(body)
                    notes = agent.store.experiences()
                    for note in notes:
                        note['section']=forum.section(note)
                    return self.reply({'count': len(notes), 'notes':notes})
                if self.path == '/api/chat':
                    offline = body.get('offline',False)
                    if not isinstance(offline,bool):
                        raise ValueError('本地模式参数无效')
                    return self.reply(agent.chat(sid, body.get('message'), body.get('profile'),offline=offline))
                if self.path == '/api/session':
                    return self.reply({'state': agent.store.get(sid), 'tasks': agent.store.tasks(sid)})
                if self.path == '/api/tasks':
                    if 'title' in body:
                        title = body['title']
                        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 300:
                            raise ValueError('任务标题长度须为 1～300 字')
                        agent.store.add_task(sid, title.strip())
                    elif 'id' in body and isinstance(body.get('done'), bool):
                        agent.store.set_task(sid, body['id'], body['done'])
                    return self.reply({'tasks': agent.store.tasks(sid)})
                return self.reply({'error': '未找到接口'}, 404)
            except (ValueError, TypeError, KeyError):
                self.reply({'error': '输入格式不正确，请检查问题、背景及请求大小'}, 400)
            except Exception:
                self.reply({'error': '处理失败，请重试或检查本机数据文件'}, 500)

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    return server


def main():
    load_env()
    port = int(os.getenv('AGENT_PORT', '8765'))
    url = f'http://127.0.0.1:{port}/'
    if '--open' in sys.argv:
        from urllib.request import build_opener, ProxyHandler
        try:
            with build_opener(ProxyHandler({})).open(url + 'api/health',timeout=2) as r:
                if json.load(r).get('app') == 'campus-agent':
                    webbrowser.open(url)
                    return
        except (OSError, ValueError):
            pass
    server = make_server(port)
    if '--open' in sys.argv:
        webbrowser.open(url)
    print(f'交我同行已启动：http://127.0.0.1:{server.server_port}  （Ctrl+C 停止）', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
