"""Server-side step gates and production jobs for the personal desktop workflow."""
from pathlib import Path
import atexit,hashlib,json,os,re,shutil,signal,subprocess,sys,threading,uuid
from audition_flow import read_json,write_json,digest,alive

def record_check(folder):
    takes=read_json(folder/'ref/raw/takes.json',{});config=read_json(folder/'list.json',{})
    issues=[];required=[]
    for item in config.get('items',[]):
        if item['key']=='S4' or item.get('optional'):continue
        n=len(item.get('lines',item.get('prompts',[]))) or item.get('takes',1)
        for i in range(1,n+1):
            slot=f"{item['key']}_{i}";required.append(slot);meta=takes.get(slot);file=folder/'ref/raw'/f'{slot}.wav'
            if not meta or not file.exists():issues.append(slot+'：还未录音');continue
            if meta.get('warnings') or meta.get('clipped',0)>10:issues.append(slot+'：音量、爆音或噪声检查未通过')
            if meta.get('duration',0)<item.get('min_sec',1):issues.append(slot+'：录音时长不足')
            if item['type']=='room':
                if meta.get('floor_median_db',0)>-42:issues.append(slot+'：房间底噪过高')
            elif item['type']=='read':
                asr=meta.get('asr',{})
                if asr.get('status')!='done' or asr.get('ratio',0)<.98:issues.append(slot+'：文字核对尚未通过，请回放并重录')
    frees=[v.get('duration',0) for k,v in takes.items() if k in ('F_1','F_2')]
    if len(frees)==2 and sum(frees)<60:issues.append('自由说两条合计不足 60 秒，请补录')
    hashes={k:digest(folder/'ref/raw'/f'{k}.wav') for k in required if (folder/'ref/raw'/f'{k}.wav').exists()}
    token=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    return {'ok':bool(required) and not issues,'issues':issues,'required':len(required),'saved':sum(k in takes for k in required),'hash':token}

def make_lines(text):
    text=str(text).strip()
    if not 10<=len(text)<=6000:raise ValueError('请输入 10–6000 字的中文文稿')
    if re.search(r'[|\[\]@#]',text):raise ValueError('文稿中不要使用 |、方括号等制作标记')
    lines=[]
    for para in text.splitlines():
        for piece in re.split(r'(?<=[。！？；])',para.strip()):
            piece=piece.strip()
            if not piece:continue
            if len(piece)>45:
                parts=[x.strip() for x in re.split(r'(?<=[，、])',piece) if x.strip()]
                if any(len(x)>45 for x in parts):raise ValueError('有一句超过 45 字，请在自然停顿处换行或加标点')
                lines.extend(parts)
            else:lines.append(piece)
    if not lines:raise ValueError('文稿没有可朗读内容')
    return lines

class Workflow:
    def __init__(self,root,data,python,blind):
        self.root,self.data,self.python,self.blind=Path(root),Path(data),Path(python),blind;self.lock=threading.Lock();self.jobs=[];atexit.register(self.close)
    def folder(self,key):return self.blind.folder(key)
    def current(self,folder):
        key=read_json(folder/'production/current.json',{}).get('run','')
        return folder/'production'/key if re.fullmatch('p-[0-9a-f]{20}',key) else None
    def voice(self,key):
        folder=self.folder(key);b=self.blind.status(key);v=read_json(folder/'voice/selected.json',{})
        if not b.get('selection') or b.get('stale') or not v.get('path'):raise ValueError('请先完成盲听并选定声音')
        package=folder/v['path'];return package,hashlib.sha256((digest(package/'ref.wav')+digest(package/'ref.txt')).encode()).hexdigest()
    def job(self,run,kind):
        if not run:return {'state':'idle'}
        path=run/f'job-{kind}.json';j=read_json(path,{'state':'idle'})
        if j.get('state')=='running' and not alive(j.get('pid')):j={'state':'error','message':'任务中断，请重试；已完成的文件保留。'};write_json(path,j)
        return j
    def state(self,key):
        folder=self.folder(key);check=record_check(folder);g=read_json(folder/'workflow.json',{'stage':0});stage=g.get('stage',0);notice=''
        if stage>0 and (not check['ok'] or g.get('record_hash')!=check['hash']):stage=0;g={'stage':0};notice='录音尚未通过或已更新，请重新检查。'
        if stage>1:
            try:_,vhash=self.voice(key)
            except ValueError:vhash=None
            if vhash!=g.get('voice_hash'):stage=1;notice='选定声音已变化，请重新确认盲听。'
        run=self.current(folder);manifest=read_json(run/'manifest.json',{}) if run else {};vo=run/'vo' if run else None
        lines=[]
        if vo:
            for file in sorted((vo/'lines').glob('L*.json')):
                d=read_json(file,{});wav=file.with_suffix('.wav')
                if not wav.exists():continue
                n=d.get('i',int(file.stem[1:]));alts=[]
                for alt in sorted((vo/'takes').glob(f'L{n:03d}_t*.json')):
                    ad=read_json(alt,{});alts.append({'take':ad['take'],'ratio':ad['ratio'],'heard':ad['heard'],'path':str(alt.with_suffix('.wav').relative_to(folder))})
                lines.append({'i':n,'text':d.get('say',''),'heard':d.get('heard',''),'ratio':d.get('ratio',0),'take':d.get('take'),'hash':digest(wav),'path':str(wav.relative_to(folder)),'alternatives':alts})
        sample=run/'sample.wav' if run else None;final=run/'final.wav' if run else None
        sample_hash=digest(sample) if sample and sample.exists() else None
        final_hash=digest(final) if final and final.exists() else None
        review=read_json(run/'review.json',{}) if run else {}
        full=self.job(run,'full');samplejob=self.job(run,'sample');post=self.job(run,'post');fx=self.job(run,'fx')
        if stage>2 and (full.get('state')!='ready' or g.get('sample_hash')!=sample_hash or manifest.get('voice_hash')!=g.get('voice_hash')):stage=2;notice='配音或试听确认需要更新。'
        approved=all(review.get(str(x['i']))==x['hash'] for x in lines) and bool(lines)
        if stage>3 and not approved:stage=3;notice='有句子尚未试听确认，或选中的候选已变化。'
        if stage>4 and (post.get('state')!='ready' or g.get('final_hash')!=final_hash):stage=4;notice='最终旁白尚未通过检查和试听。'
        if stage!=g.get('stage',0):g['stage']=stage;write_json(folder/'workflow.json',g)
        qc=read_json(run/'qc.json',{}) if run else {};speaker=read_json(run/'speaker.json',{}) if run else {}
        if speaker.get('complete') and any(not (folder/'ref/raw'/name).exists() or digest(folder/'ref/raw'/name)!=value for name,value in speaker.get('heldout_hashes',{}).items()):speaker={'complete':False,'error':'对照录音已变化，请在配音页重新运行全文核验。'}
        refs={read_json(x,{}).get('voice',{}).get('ref') for x in (vo/'lines').glob('L*.json')} if vo else set()
        script_check=(run/'script-check.txt').read_text() if run and (run/'script-check.txt').exists() else ''
        consistent_voice=len(refs)==1 and None not in refs
        return {'script_check':script_check,'consistent_voice':consistent_voice,'stage':stage,'notice':notice,'record':check,'draft':manifest.get('text',''),'lines':lines,'approved':review,'jobs':{'sample':samplejob,'full':full,'post':post,'fx':fx},'sample':str(sample.relative_to(folder)) if sample_hash else None,'sample_confirmed':g.get('sample_hash')==sample_hash and bool(sample_hash),'final':str(final.relative_to(folder)) if final_hash else None,'qc':qc,'speaker':speaker,'settings':manifest.get('settings',{}),'effects':read_json(run/'effect.json',{}) if run else {},'report':str((run/'report.md').relative_to(folder)) if run and (run/'report.md').exists() else None}
    def require(self,key,stage):
        state=self.state(key)
        if state['stage']<stage:raise ValueError('前一步尚未检查通过，请先完成当前步骤')
        return state
    def advance(self,key,index,confirmed=False):
        with self.lock:
            state=self.state(key);folder=self.folder(key);g=read_json(folder/'workflow.json',{'stage':0})
            if index>state['stage']:raise ValueError('请按顺序完成当前步骤')
            if index<state['stage']:return state
            if index==0:
                if not state['record']['ok']:raise ValueError('录音检查未通过：'+'；'.join(state['record']['issues'][:8]))
                g['record_hash']=state['record']['hash']
            elif index==1:
                _,g['voice_hash']=self.voice(key)
            elif index==2:
                if not state['sample_confirmed'] or state['jobs']['full'].get('state')!='ready' or not state['lines'] or not state['consistent_voice'] or not state['speaker'].get('complete') or any(x['ratio']<.98 for x in state['lines']):raise ValueError('请先确认声音小样，并完成全文配音和文字核对')
            elif index==3:
                if not all(state['approved'].get(str(x['i']))==x['hash'] for x in state['lines']):raise ValueError('请逐句听完并确认读音、自然度和音色一致性')
                if not state['speaker'].get('complete') or any(next((v.get('hash') for v in state['speaker'].get('lines',[]) if v['i']==x['i']),None)!=x['hash'] for x in state['lines']):raise ValueError('独立声纹和语调辅助检查尚未完成')
                if confirmed is not True:raise ValueError('请确认文案自然、整篇声音一致且多音字已复核')
            elif index==4:
                if state['jobs']['post'].get('state')!='ready' or not state['qc'].get('passed') or confirmed is not True:raise ValueError('请先完成后期检查，并听完最终旁白后确认')
                g['final_hash']=digest(self.current(folder)/'final.wav')
            elif index==5:
                if state['effects'].get('mode','none')!='none' and (state['jobs']['fx'].get('state')!='ready' or confirmed is not True):raise ValueError('请先试听并确认音效版，或选择跳过音效')
            g['stage']=index+1;write_json(folder/'workflow.json',g)
            return self.state(key)
    def busy(self):
        for path in self.data.glob('*/audition/*/job.json'):
            j=read_json(path,{})
            if j.get('state')=='running' and alive(j.get('pid')):return True
        for path in self.data.glob('*/production/*/job-*.json'):
            j=read_json(path,{})
            if j.get('state')=='running' and alive(j.get('pid')):return True
        return False
    def launch(self,key,kind,body):
        with self.lock:
            state=self.require(key,2 if kind in ('sample','full') else 4 if kind=='post' else 5);folder=self.folder(key)
            if self.busy():raise ValueError('已有音频任务在运行，请等待完成')
            if kind=='sample':
                package,vhash=self.voice(key);text=str(body.get('text','')).strip();sentences=make_lines(text)
                fingerprint=hashlib.sha256((vhash+'\n'+text).encode()).hexdigest()[:20];run=folder/'production'/('p-'+fingerprint);run.mkdir(parents=True,exist_ok=True)
                old=self.current(folder);out=run/'vo';out.mkdir(exist_ok=True)
                if old and old!=run and read_json(old/'manifest.json',{}).get('voice_hash')==vhash and (old/'vo/cache').exists():shutil.copytree(old/'vo/cache',out/'cache',dirs_exist_ok=True)
                snapshot=run/'voice';snapshot.mkdir(exist_ok=True)
                for name in ('ref.wav','ref.txt','voice.json'):shutil.copyfile(package/name,snapshot/name)
                manifest={'text':text,'sentences':sentences,'voice':str(snapshot),'voice_hash':vhash,'settings':{}}
                write_json(run/'manifest.json',manifest);write_json(folder/'production/current.json',{'run':run.name})
                g=read_json(folder/'workflow.json',{});g.update(stage=2);g.pop('sample_hash',None);write_json(folder/'workflow.json',g)
                (run/'script.txt').write_text('\n'.join(x+('|0.60' if i==len(sentences)-1 else '|0.43') for i,x in enumerate(sentences))+'\n')
            else:
                run=self.current(folder)
                if not run:raise ValueError('请先生成声音小样')
                manifest=read_json(run/'manifest.json',{})
                if kind=='full' and not state['sample_confirmed']:raise ValueError('请先试听并确认声音小样')
                if kind=='post':
                    tempo=float(body.get('tempo',1));pause=float(body.get('pause',1))
                    if not .85<=tempo<=1.25 or not .5<=pause<=1.3:raise ValueError('语速或停顿参数超出允许范围')
                    manifest['settings']={'tempo':tempo,'pause':pause};write_json(run/'manifest.json',manifest)
                    g=read_json(folder/'workflow.json',{});g['stage']=4;g.pop('final_hash',None);write_json(folder/'workflow.json',g)
                if kind=='fx':
                    mode=body.get('mode','none')
                    if mode not in ('none','tape','water','canyon'):raise ValueError('不支持的音效')
                    g=read_json(folder/'workflow.json',{});g['stage']=5;write_json(folder/'workflow.json',g)
                    write_json(run/'effect.json',{'mode':mode})
                    if mode=='none':return self.state(key)
            job=run/f'job-{kind}.json';write_json(job,{'state':'running','message':'任务准备中…','pid':os.getpid()})
            with (run/f'{kind}.log').open('ab') as log:
                proc=subprocess.Popen([str(self.python),str(self.root/'workflow.py'),'--run',str(run),str(self.root),kind],cwd=self.root,stdout=log,stderr=log,start_new_session=True)
            self.jobs.append(proc)
            return self.state(key)
    def confirm_sample(self,key,confirmed):
        state=self.require(key,2);run=self.current(self.folder(key))
        if not confirmed or state['jobs']['sample'].get('state')!='ready':raise ValueError('请先听完小样并确认音色、语气和节奏')
        g=read_json(self.folder(key)/'workflow.json',{});g['sample_hash']=digest(run/'sample.wav');write_json(self.folder(key)/'workflow.json',g);return self.state(key)
    def approve(self,key,number,confirmed):
        state=self.require(key,3);line=next((x for x in state['lines'] if x['i']==number),None)
        if not confirmed or not line or line['ratio']<.98:raise ValueError('这句尚未通过文字核对或未确认试听')
        run=self.current(self.folder(key));reviews=read_json(run/'review.json',{});reviews[str(number)]=line['hash'];write_json(run/'review.json',reviews);return self.state(key)
    def choose(self,key,number,take):
        state=self.require(key,3);run=self.current(self.folder(key));line=next((x for x in state['lines'] if x['i']==number),None)
        if any(p.poll() is None for p in self.jobs):raise ValueError('音频检查仍在运行，请稍候')
        option=next((x for x in (line or {}).get('alternatives',[]) if x['take']==take),None)
        if not option or option['ratio']<.98:raise ValueError('这个候选未通过文字核对')
        source=self.folder(key)/option['path'];target=run/f'vo/lines/L{number:03d}.wav';meta=read_json(source.with_suffix('.json'));old=read_json(target.with_suffix('.json'))
        shutil.copyfile(source,target);write_json(target.with_suffix('.json'),{**old,**meta});write_json(run/'speaker.json',{})
        # Independent check must be rerun for the changed selection before advancing.
        with (run/'speaker.log').open('ab') as log:
            proc=subprocess.Popen([str(self.python),str(self.root/'speaker_qc.py'),str(run),str(self.folder(key))],stdout=log,stderr=log,start_new_session=True);self.jobs.append(proc)
        return self.state(key)
    def close(self):
        for p in self.jobs:
            if p.poll() is None:
                try:os.killpg(p.pid,signal.SIGTERM)
                except ProcessLookupError:pass

def run_job(run,root,kind):
    run,root=Path(run),Path(root);manifest=read_json(run/'manifest.json');folder=run.parent.parent;job=run/f'job-{kind}.json'
    def status(text,state='running'):write_json(job,{'state':state,'message':text,'pid':os.getpid()})
    def execute(args):subprocess.run([sys.executable,*map(str,args)],cwd=root,check=True,timeout=7200)
    try:
        status('正在检查任务与声音参考…')
        if kind in ('sample','full'):
            sentences=manifest['sentences'];count=0;chars=0
            for sentence in sentences:
                count+=1;chars+=len(sentence)
                if chars>=150:break
            args=[root/'skill/tools/voice.py',run/'script.txt',run/'vo','--voice',manifest['voice'],'--takes','4','--lang','zh']
            if kind=='sample':args+=['--only',','.join(map(str,range(1,count+1)))];status('正在生成 30–60 秒声音小样；短稿使用整篇…')
            else:status('正在用同一声音逐句生成全文…')
            execute(args)
            import numpy as np,soundfile as sf
            metas=sorted((run/'vo/lines').glob('L*.json'))
            if not metas or any(read_json(x).get('ratio',0)<.98 for x in metas):raise ValueError('有句子文字核对未通过，请重新生成小样或调整该句表达')
            for i,file in enumerate(metas):
                d=read_json(file);say=manifest['sentences'][d['i']-1]
                if d.get('say')!=say:raise ValueError('配音与当前文稿不一致，请重新生成')
            parts=[];sr0=None
            for file in metas:
                y,sr=sf.read(file.with_suffix('.wav'));sr0=sr;parts.extend([y,np.zeros(int(sr*.43))])
            sf.write(run/('sample.wav' if kind=='sample' else 'full.wav'),np.concatenate(parts),sr0,subtype='PCM_24')
            lint=subprocess.run([sys.executable,str(root/'skill/tools/lint_script.py'),str(run/'script.txt')],capture_output=True,text=True)
            (run/'script-check.txt').write_text(lint.stdout+lint.stderr)
            if kind=='full':
                if len(metas)!=len(sentences):raise ValueError('配音句数不足')
                status('正在运行独立声纹与语调辅助检查，首次需要下载模型…')
                execute([root/'speaker_qc.py',run,folder])
        elif kind=='post':
            status('正在变速并对齐每个字…');settings=manifest['settings']
            execute([root/'skill/tools/tempo.py',run/'vo',run/'fast','--tempo',settings['tempo']])
            execute([root/'skill/tools/timeline.py',run/'script.txt',run/'fast',run/'fast/tl.json','--speech-gap'])
            status('正在整理停顿与句尾，统一每句响度…')
            execute([root/'skill/tools/pace.py',run/'fast',run/'paced','--report',run/'pace-report.tsv'])
            import soundfile as sf,numpy as np,pyloudnorm as pyln
            levels=[]
            for file in sorted((run/'paced/lines').glob('L*.wav')):
                y,sr=sf.read(file);meter=pyln.Meter(sr);value=meter.integrated_loudness(y);y=pyln.normalize.loudness(y,value,-23.5);sf.write(file,y,sr,subtype='FLOAT');levels.append(float(meter.integrated_loudness(y)))
            if max(levels)-min(levels)>.5:raise ValueError('句间响度差超过 0.5 LU')
            execute([root/'skill/tools/timeline.py',run/'script.txt',run/'paced',run/'timeline.json','--wav',run/'assembled.wav','--speech-gap','--pause-scale',settings['pause']])
            status('正在制作成品并测量响度与真峰值…')
            master(run/'assembled.wav',run/'final.wav');qc=measure(run/'final.wav');qc['line_loudness_range_lu']=round(max(levels)-min(levels),3)
            write_json(run/'qc.json',qc)
            if not qc['passed']:raise ValueError('成品响度或峰值尚未通过检查')
            report=['# 我的开口 · 成品检查报告','',f"时长：{qc['duration']:.2f} 秒",f"采样率：{qc['sample_rate']} Hz",f"声道：{qc['channels']}",f"响度：{qc['lufs']} LUFS",f"真峰值：{qc['true_peak']} dBTP",f"句间响度差：{qc['line_loudness_range_lu']} LU",'', '全部句子使用盲听选中的同一套参考。独立声纹分数仅作辅助，不保证相似度；由本人试听确认。','没有添加背景音乐与混响。未进行平台上传实测。']
            (run/'report.md').write_text('\n'.join(report)+'\n')
        elif kind=='fx':
            mode=read_json(run/'effect.json')['mode'];status('正在制作可选音效，保留干净原版…')
            execute([root/'skill/tools/fx.py',mode,run/'final.wav',run/'effect-raw.wav']);master(run/'effect-raw.wav',run/'effect.wav');qc=measure(run/'effect.wav');write_json(run/'effect-qc.json',qc)
            if not qc['passed']:raise ValueError('音效版响度或峰值未通过检查')
            with (run/'report.md').open('a') as report:report.write('\n音效候选：'+mode+'；响度 '+str(qc['lufs'])+' LUFS；真峰值 '+str(qc['true_peak'])+' dBTP。干净原版保留。\n')
        status('检查通过，可以试听并继续。','ready')
    except Exception as e:
        status(str(e) if isinstance(e,ValueError) else '处理未完成。模型、网络或音频工具可能出现错误，请重试；日志已保存在项目中。','error');print(repr(e),file=sys.stderr);raise

def ffmpeg(args):return subprocess.run(['ffmpeg','-hide_banner','-nostats',*map(str,args)],capture_output=True,text=True,check=True,timeout=900)
def master(src,dst):
    first=ffmpeg(['-i',src,'-af','loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json','-f','null','-'])
    values=json.loads(first.stderr[first.stderr.rfind('{'):first.stderr.rfind('}')+1])
    filt='loudnorm=I=-14:TP=-1.5:LRA=11:measured_I='+values['input_i']+':measured_TP='+values['input_tp']+':measured_LRA='+values['input_lra']+':measured_thresh='+values['input_thresh']+':offset='+values['target_offset']+':linear=true'
    ffmpeg(['-y','-i',src,'-af',filt,'-ar','24000','-ac','1','-c:a','pcm_s24le',dst])
    # Short/effected clips can miss the loudnorm target. Correct using measured headroom, then remeasure.
    checked=measure(dst)
    if abs(checked['lufs']+14)>.3:
        gain=min(-14-checked['lufs'],-1.6-checked['true_peak'])
        adjusted=Path(dst).with_name(Path(dst).stem+'-levelled.wav')
        ffmpeg(['-y','-i',dst,'-af',f'volume={gain:.4f}dB','-ar','24000','-ac','1','-c:a','pcm_s24le',adjusted])
        adjusted.replace(dst)
def measure(src):
    probe=json.loads(subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(src)],capture_output=True,text=True,check=True).stdout)
    data=ffmpeg(['-i',src,'-af','loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json','-f','null','-']).stderr;q=json.loads(data[data.rfind('{'):data.rfind('}')+1]);stream=probe['streams'][0]
    lufs=float(q['input_i']);peak=float(q['input_tp']);duration=float(probe['format']['duration'])
    return {'duration':duration,'sample_rate':int(stream['sample_rate']),'channels':stream['channels'],'codec':stream['codec_name'],'lufs':lufs,'true_peak':peak,'passed':abs(lufs+14)<=1 and peak<=-1.4 and duration>0 and stream['codec_name']=='pcm_s24le'}

if __name__=='__main__' and len(sys.argv)==5 and sys.argv[1]=='--run':run_job(*sys.argv[2:])
