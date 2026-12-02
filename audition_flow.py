"""Audition orchestration. ML tasks execute in the configured audio Python."""
from pathlib import Path
import atexit, datetime, hashlib, json, os, re, shutil, signal, socket, subprocess, sys, threading, time, urllib.request, uuid

MODEL='mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16'
GROUPS={'S1':'讲解','S2':'聊天','S3':'讲故事','S5':'有劲的开场'}

def read_json(path,default=None):
    try:return json.loads(Path(path).read_text())
    except (OSError,ValueError):return default

def write_json(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2));tmp.replace(path)

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def alive(pid):
    try:os.kill(int(pid),0);return True
    except (OSError,ValueError,TypeError):return False

def inspect(folder):
    takes=read_json(folder/'ref/raw/takes.json',{})
    room=takes.get('R1_1',{})
    room_ok=bool((folder/'ref/raw/R1_1.wav').exists() and room and room.get('floor_median_db',0)<=-42 and not room.get('warnings'))
    rows=[];selected=[]
    for key,label in GROUPS.items():
        good=[];notes=[]
        for slot,meta in takes.items():
            if meta.get('item')!=key:continue
            source=folder/'ref/raw'/f'{slot}.wav'
            reason=[];asr=meta.get('asr',{})
            if meta.get('warnings'):reason.append('音量或噪声需复查')
            if meta.get('clipped',0)>10:reason.append('有削波')
            if asr.get('status')!='done':reason.append('文字核对未完成')
            elif asr.get('ratio',0)<.98:reason.append('朗读核对有差异')
            if not source.exists():reason.append('录音文件缺失')
            if not reason:
                good.append({'slot':slot,'group':key,'label':label,'hash':digest(source),'text':meta['ref_text'],'ratio':asr['ratio'],'snr':meta.get('snr_db',0),'source':str(source)})
            else:notes.append(slot+'：'+'、'.join(reason))
        good.sort(key=lambda x:(-x['ratio'],-x['snr'],x['slot']))
        if good:selected.append(good[0])
        rows.append({'label':label,'ok':bool(good),'slot':good[0]['slot'] if good else None,'note':'可以使用' if good else ('；'.join(notes) or '还没有这组录音')})
    return {'room_ok':room_ok,'rows':rows,'selected':selected,'can_generate':room_ok and len(selected)>=2}

class BlindFlow:
    def __init__(self,root,data,python):
        self.root,self.data,self.python=Path(root),Path(data),Path(python)
        self.lock=threading.Lock();self.jobs={};self.players={}
        atexit.register(self.close)
    def folder(self,key):
        if not re.fullmatch('[0-9a-f]{32}',key) or not (self.data/key/'project.json').exists():raise ValueError('项目不存在')
        return self.data/key
    def current(self,folder):
        pointer=read_json(folder/'audition/current.json',{})
        rid=pointer.get('run','')
        return folder/'audition'/rid if re.fullmatch('run-[0-9a-f]{32}',rid) else None
    def status(self,key):
        folder=self.folder(key);inputs=inspect(folder);run=self.current(folder)
        out={k:v for k,v in inputs.items() if k!='selected'}
        out.update({'state':'idle','message':'录音通过后，生成同稿盲听候选。','can_generate':inputs['can_generate']})
        if not run:return out
        job=read_json(run/'job.json',{'state':'error','message':'任务信息损坏，请重新生成'})
        if job.get('state')=='running' and not alive(job.get('pid')):
            job.update(state='error',message='上次生成已中断，已保留文件，可以重新生成。');write_json(run/'job.json',job)
        out.update({k:job[k] for k in ['state','message','completed','total'] if k in job})
        out['run']=run.name
        manifest=read_json(run/'manifest.json',{})
        out['text']=manifest.get('text','')
        stale=False
        for item in manifest.get('inputs',[]):
            source=folder/'ref/raw'/f"{item['slot']}.wav"
            if not source.exists() or digest(source)!=item['hash']:stale=True
        out['stale']=stale
        picks=read_json(run/'round/picks.json',{})
        seed=read_json(run/'round/seed.json',{}).get('seed')
        chosen=picks.get('chosen')
        if out['state']=='ready' and chosen in manifest.get('candidates',{}) and picks.get('seed')==seed:
            entry=manifest['candidates'][chosen]
            out['selection']={'number':picks['chosen_number'],'label':entry['label'],'stale':stale}
            # Persist exactly the chosen reference and the settings for later production.
            package=folder/'voice'/run.name
            if not stale and (not (package/'voice.json').exists() or read_json(package/'choice.json',{}).get('chosen')!=chosen):
                package.mkdir(parents=True,exist_ok=True);ref=run/entry['ref']
                shutil.copyfile(ref,package/'ref.wav');shutil.copyfile(ref.with_suffix('.txt'),package/'ref.txt')
                write_json(package/'voice.json',{'lang':'zh','takes':4,'model':MODEL,'ref_tempo_applied':1.0,'voiceprint_only':False,'temperature':None,'chunk_words':0,'fit_rate':False,'rate':0})
                write_json(package/'choice.json',{'chosen':chosen,'run':run.name,'source_hash':entry['hash']})
            if not stale:write_json(folder/'voice/selected.json',{'run':run.name,'chosen':chosen,'path':str(package.relative_to(folder))})
        if out['state']=='ready' and ('selection' not in out or stale):
            write_json(folder/'voice/selected.json',{'run':run.name,'chosen':None,'path':None,'stale':stale})
        return out
    def start(self,key,text,fresh):
        folder=self.folder(key)
        if fresh is not True:raise ValueError('请确认这段试听稿没有录过')
        text=str(text).strip()
        if not 40<=len(text)<=180 or any(c in text for c in '|[]@#') or re.search('[A-Za-z]',text):raise ValueError('请输入 40–180 字中文试听稿，可带标点，不使用英文和特殊标记')
        with self.lock:
            for proc in self.jobs.values():
                if proc.poll() is None:raise ValueError('已有候选正在生成，请等待当前任务完成')
            for pointer in self.data.glob('*/audition/current.json'):
                running=self.current(pointer.parent.parent)
                job=read_json(running/'job.json',{}) if running else {}
                if job.get('state')=='running' and alive(job.get('pid')):raise ValueError('已有候选正在生成，请等待当前任务完成')
            inputs=inspect(folder)
            if not inputs['can_generate']:raise ValueError('请先录合格的房间声，并准备至少两种讲法的合格参考')
            norm=lambda s:re.sub(r'[^\u4e00-\u9fff0-9]','',s)
            for item in inputs['selected']:
                a,b=norm(text),norm(item['text'])
                if a in b or b in a:raise ValueError('试听稿与参考稿重复，请换一篇没录过的新稿')
            # Do not start ML while the recorder still has an unfinished ASR job.
            takes=read_json(folder/'ref/raw/takes.json',{})
            if any(v.get('asr',{}).get('status') in ('pending','loading') for v in takes.values()):raise ValueError('录音文字仍在核对，请稍候再生成')
            run=folder/'audition'/('run-'+uuid.uuid4().hex);run.mkdir(parents=True)
            snapshots=[]
            for item in inputs['selected']:
                target=run/'inputs'/f"{item['slot']}.wav";target.parent.mkdir(exist_ok=True);shutil.copyfile(item['source'],target)
                snapshots.append({**item,'source':str(target.relative_to(run))})
            write_json(run/'manifest.json',{'inputs':snapshots,'text':text,'candidates':{}})
            write_json(run/'job.json',{'state':'running','message':'正在准备参考录音…','completed':0,'total':len(snapshots)*2+1,'pid':os.getpid()})
            write_json(folder/'audition/current.json',{'run':run.name})
            write_json(folder/'voice/selected.json',{'run':run.name,'chosen':None,'path':None})
            try:
                with (run/'task.log').open('ab') as log:
                    proc=subprocess.Popen([str(self.python),str(self.root/'audition_flow.py'),'--run',str(run),str(self.root)],stdout=log,stderr=log,cwd=self.root,start_new_session=True)
            except OSError:
                write_json(run/'job.json',{'state':'error','message':'音频运行环境启动失败，请检查 Python 环境'})
                raise ValueError('音频运行环境启动失败，请检查 Python 环境')
            self.jobs[key]=proc
            return self.status(key)
    def player(self,key):
        folder=self.folder(key);status=self.status(key)
        if status['state']!='ready':raise ValueError('候选尚未生成完成')
        run=self.current(folder);token=(key,run.name)
        with self.lock:
            old=self.players.get(token)
            if old and old[0].poll() is None:return {'url':f'http://127.0.0.1:{old[1]}/'}
            # Only one audition player needs to be alive at a time.
            for proc,_ in self.players.values():
                if proc.poll() is None:proc.terminate()
            self.players.clear()
            with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            with (run/'player.log').open('ab') as log:proc=subprocess.Popen([str(self.python),str(self.root/'skill/tools/audition/server.py'),str(run/'round'),'--port',str(port)],stdout=log,stderr=log)
            self.players[token]=(proc,port)
            for _ in range(150):
                if proc.poll() is not None:raise ValueError('盲听播放器启动失败，请重试')
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/round',timeout=.5):return {'url':f'http://127.0.0.1:{port}/'}
                except (OSError,TimeoutError):time.sleep(.1)
            proc.terminate();raise ValueError('盲听播放器启动超时')
    def close(self):
        for proc in self.jobs.values():
            if proc.poll() is None:
                try:
                    if os.getpgid(proc.pid)==proc.pid:os.killpg(proc.pid,signal.SIGTERM)
                    else:proc.terminate()
                except ProcessLookupError:pass
        for proc,_ in self.players.values():
            if proc.poll() is None:proc.terminate()

def generate(run,root):
    run,root=Path(run),Path(root);manifest=read_json(run/'manifest.json');total=len(manifest['inputs'])*2+1;completed=0
    def status(message,state='running'):
        write_json(run/'job.json',{'state':state,'message':message,'completed':completed,'total':total,'pid':os.getpid()})
    def execute(args):
        subprocess.run([sys.executable,*map(str,args)],cwd=root,check=True,timeout=2400)
    try:
        status('正在准备参考录音…')
        # Keep sentences short so the speech model cannot truncate a long paragraph.
        chunks=[]
        for piece in re.split(r'[，。！？；、\n]+',manifest['text']):
            piece=piece.strip()
            while piece:
                chunks.append(piece[:24]);piece=piece[24:]
        (run/'script.txt').write_text('\n'.join(x+'|0.25' for x in chunks)+'\n')
        (run/'display.txt').write_text(manifest['text'])
        entries=[]
        for i,item in enumerate(manifest['inputs'],1):
            status(f'正在清理第 {i} / {len(manifest["inputs"])} 段参考…')
            script=run/'inputs'/f"{item['slot']}.txt"
            script.write_text('\n'.join(x for x in re.split(r'(?<=[。！？])',item['text']) if x.strip())+'\n')
            clean=run/'clean'/item['group']
            execute([root/'skill/tools/ref_prep.py',run/item['source'],'--script',script,'--out',clean,'--lang','zh','--top','1'])
            meta=read_json(clean/'ref.json',{})
            if meta.get('asr',0)<.98:raise ValueError('清理后的参考文字核对未通过，请复查参考录音后重试')
            completed+=1;status(f'正在生成第 {i} / {len(manifest["inputs"])} 组同稿候选…')
            out=run/'generated'/item['group']
            execute([root/'skill/tools/voice.py',run/'script.txt',out,'--ref',clean/'ref.wav','--takes','1','--lang','zh'])
            bad=[p.stem[1:] for p in sorted((out/'lines').glob('L*.json')) if read_json(p,{}).get('ratio',0)<.98]
            if bad:
                retry=run/'retry'/item['group']
                execute([root/'skill/tools/voice.py',run/'script.txt',retry,'--ref',clean/'ref.wav','--takes','4','--only',','.join(str(int(v)) for v in bad),'--lang','zh'])
                for value in bad:
                    for suffix in ('.wav','.json'):shutil.copyfile(retry/'lines'/f'L{int(value):03d}{suffix}',out/'lines'/f'L{int(value):03d}{suffix}')
            metas=sorted((out/'lines').glob('L*.json'))
            if len(metas)!=len(chunks) or any(read_json(p,{}).get('ratio',0)<.98 for p in metas):raise ValueError('有候选没有完整念对试听稿，请换一篇试听稿重试')
            label=item['label'];entries.append(label+'='+str(out));manifest['candidates'][label]={'label':label,'group':item['group'],'ref':str((clean/'ref.wav').relative_to(run)),'hash':item['hash'],'slot':item['slot']}
            completed+=1
        status('正在统一音量、打乱顺序，准备盲听…')
        execute([root/'skill/tools/audition/make_round.py',run/'round','--text',run/'display.txt',*entries])
        write_json(run/'manifest.json',manifest);completed=total;status('候选已准备好。请逐个听完，再选择最像你的声音。','ready')
    except Exception as e:
        status(str(e) if isinstance(e,ValueError) else '候选生成未完成，可能是模型加载、网络或音频处理失败。已保留当前文件，请重试。','error')
        print(repr(e),file=sys.stderr);raise

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--run':generate(sys.argv[2],sys.argv[3])
