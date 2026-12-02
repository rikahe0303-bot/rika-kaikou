"""Local project service and recorder launcher for 我的开口."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import atexit, datetime, json, os, socket, subprocess, sys, threading, time, uuid, urllib.request

from audition_flow import BlindFlow
from workflow import Workflow
from urllib.parse import unquote,quote,urlsplit

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('KAIKOU_DATA', str(ROOT / 'projects'))).resolve()
DATA.mkdir(exist_ok=True)
PYTHON = Path(os.environ.get('KAIKOU_PYTHON', str(Path.home()/'Library/Application Support/我的开口/venv/bin/python')))
WORKERS = {}
LOCK = threading.Lock()
PORT = int(os.environ.get('KAIKOU_PORT', '8770'))
BLIND = BlindFlow(ROOT, DATA, PYTHON)
FLOW = Workflow(ROOT, DATA, PYTHON, BLIND)

def read_project(key):
    if len(key) != 32 or any(c not in '0123456789abcdef' for c in key):
        raise ValueError('项目不存在')
    return json.loads((DATA / key / 'project.json').read_text())

def start_recorder(key):
    with LOCK:
        old = WORKERS.get(key)
        if old and old[0].poll() is None:
            return old[1]
        if not PYTHON.exists():
            raise ValueError('音频运行环境不可用，请检查本机 Python 环境')
        for proc, _ in WORKERS.values():
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=3)
                except subprocess.TimeoutExpired: proc.kill()
        WORKERS.clear()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        folder = DATA / key
        config=json.loads((folder/'list.json').read_text())
        config['intro']='先录 5 秒房间声，再录四种中文讲法（每种 3 遍）、6 句对照句和两段自由说，共 21 条必录。英文组可选。\n点「开始录音」，念完停 1 秒再结束。黄色提示需要重录；检查通过后，点页面底部的「检查并进入下一步」。'
        config['done']='必录音频已保存。请点击页面底部的「检查并进入下一步」，检查通过后开始盲听。'
        for item in config['items']:
            if item['key']=='S4':item['optional']=True
        (folder/'list.json').write_text(json.dumps(config,ensure_ascii=False,indent=2))
        with (folder / 'recorder.log').open('ab') as log:
            proc = subprocess.Popen([str(PYTHON), str(ROOT/'skill/tools/recorder/server.py'), '--list', str(folder/'list.json'), '--out', str(folder/'ref/raw'), '--port', str(port)], cwd=ROOT, stdout=log, stderr=log)
        WORKERS[key] = (proc, port)
        for _ in range(80):
            if proc.poll() is not None:
                raise ValueError('录音工具启动失败，已将信息保存到项目日志')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/state', timeout=.5):
                    return port
            except (OSError, TimeoutError): time.sleep(.1)
        proc.terminate()
        raise ValueError('录音工具启动超时，请重试')

@atexit.register
def stop_workers():
    for proc, _ in WORKERS.values():
        if proc.poll() is None: proc.terminate()

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def trusted(self):
        return self.headers.get('Host') in (f'127.0.0.1:{PORT}', f'localhost:{PORT}')
    def reply(self, obj, code=200):
        body=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if not self.trusted(): return self.reply({'error':'访问地址不正确'},403)
        path=self.path.split('?')[0]
        if path=='/api/health':return self.reply({'app':'rika-kaikou','version':4,'root':str(ROOT)})
        if path.startswith('/api/workflow/'):
            try:return self.reply(FLOW.state(path.rsplit('/',1)[1]))
            except (ValueError,OSError) as e:return self.reply({'error':str(e)},400)
        if path.startswith('/api/media/'):
            try:
                parts=path.split('/',4);key=parts[3];folder=BLIND.folder(key);file=(folder/unquote(parts[4])).resolve();file.relative_to(folder.resolve())
                if file.suffix not in ('.wav','.md','.txt') or not file.is_file():raise ValueError('文件不存在')
                download='download=1' in self.path
                if download and FLOW.state(key)['stage']<6:raise ValueError('请先完成检查和最终试听，再导出成品')
                data=file.read_bytes();self.send_response(200);self.send_header('Content-Type','audio/wav' if file.suffix=='.wav' else 'text/plain; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
                if download:self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(file.name))
                self.end_headers();self.wfile.write(data);return
            except (ValueError,OSError,IndexError) as e:return self.reply({'error':str(e)},400)
        if path=='/api/projects':
            items=[json.loads(p.read_text()) for p in DATA.glob('*/project.json')]
            return self.reply(sorted(items,key=lambda x:x['created'],reverse=True))
        if path.startswith('/api/audition/'):
            try:return self.reply(BLIND.status(path.rsplit('/',1)[1]))
            except (ValueError,OSError) as e:return self.reply({'error':str(e)},400)
        if path.startswith('/api/project/'):
            try:
                key=path.rsplit('/',1)[1];info=read_project(key)
                raw=DATA/key/'ref/raw/takes.json'
                info['takes']=json.loads(raw.read_text()) if raw.exists() else {}
                checks=FLOW.state(key)['record'];info['required']=checks['required'];info['saved']=checks['saved']
                return self.reply(info)
            except (ValueError,OSError): return self.reply({'error':'项目不存在'},404)
        files={'/':'index.html','/index.html':'index.html','/studio.html':'studio.html','/studio.css':'studio.css','/studio.js':'studio.js'}
        if path not in files:return self.reply({'error':'页面不存在'},404)
        file=ROOT/files[path]
        if not file.exists():return self.reply({'error':'文件不存在'},404)
        body=file.read_bytes();self.send_response(200);self.send_header('Content-Type',{'html':'text/html; charset=utf-8','css':'text/css','js':'application/javascript'}[file.suffix[1:]]);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        if not self.trusted() or self.headers.get('X-Kaikou')!='1':return self.reply({'error':'请求未授权'},403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<10000:raise ValueError('请求内容过长')
            data=json.loads(self.rfile.read(n))
            if self.path=='/api/projects':
                name=str(data.get('name','')).strip()
                if not name or len(name)>60:raise ValueError('请输入 1–60 字的项目名称')
                key=uuid.uuid4().hex;folder=DATA/key;folder.mkdir()
                info={'id':key,'name':name,'created':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat()}
                config=json.loads((ROOT/'skill/tools/recorder/list_zh.json').read_text())
                config['title']='我的开口 · 参考录音'
                for item in config['items']:
                    if item['key']=='S4': item['optional']=True; item['hint']='读音提示：Final Cut 费奈尔 卡特；Premiere 普瑞米尔；Excel 艾克赛尔；Python 派森；G 吉；4K 四开。不需要英文的项目可以跳过这一组。'
                (folder/'list.json').write_text(json.dumps(config,ensure_ascii=False,indent=2))
                (folder/'project.json').write_text(json.dumps(info,ensure_ascii=False,indent=2))
                return self.reply(info,201)
            if self.path=='/api/recorder':
                key=str(data.get('id',''));read_project(key);port=start_recorder(key)
                return self.reply({'url':f'http://127.0.0.1:{port}/'})
            if self.path=='/api/advance':return self.reply(FLOW.advance(str(data.get('id','')),int(data.get('step',-1)),data.get('confirmed')))
            if self.path=='/api/production':
                kind=data.get('kind')
                if kind not in ('sample','full','post','fx'):raise ValueError('任务类型不正确')
                return self.reply(FLOW.launch(str(data.get('id','')),kind,data),202)
            if self.path=='/api/sample/confirm':return self.reply(FLOW.confirm_sample(str(data.get('id','')),data.get('confirmed')))
            if self.path=='/api/review':
                if 'take' in data:return self.reply(FLOW.choose(str(data.get('id','')),int(data['number']),int(data['take'])))
                return self.reply(FLOW.approve(str(data.get('id','')),int(data['number']),data.get('confirmed')))
            if self.path=='/api/audition/start':
                FLOW.require(str(data.get('id','')),1)
                if FLOW.busy():raise ValueError('已有音频任务正在运行，请等待完成')
                return self.reply(BLIND.start(str(data.get('id','')),data.get('text',''),data.get('fresh_text')),202)
            if self.path=='/api/audition/open':
                FLOW.require(str(data.get('id','')),1)
                return self.reply(BLIND.player(str(data.get('id',''))))
            return self.reply({'error':'接口不存在'},404)
        except (ValueError,OSError) as e:return self.reply({'error':str(e)},400)

if __name__=='__main__':
    print(f'我的开口：http://127.0.0.1:{PORT}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
