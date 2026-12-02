'use strict';
const $=id=>document.getElementById(id);
const steps=[
 ['录音与参考','从房间声开始，按提示录下不同讲法。','检查底噪，再录讲解、聊天、讲故事等参考，录完可回放和重录。'],
 ['盲听选声音','让耳朵决定，哪种讲法更像你。','参考录完并通过检查后，使用同一篇新稿生成候选。隐藏名称、统一音量后盲听，亲自选出主力声音。'],
 ['文稿与配音','放入你的稿子，逐句生成。','使用盲听选定的参考，每句生成多个候选。先做短试听，确认音色、语气和节奏，再继续全文。'],
 ['回听与改稿','先念对，再听顺不顺。','逐句检查读音和声音衔接。只修改拗口的表达，修改后重新试听。整篇保持同一套声音参考。'],
 ['后期与导出','把每一句，连成完整表达。','按意思调整停顿，统一句子响度，保留音色。检查整条旁白后，导出 WAV 成品和检查报告。'],
 ['音效（可选）','按作品需要，添一点声音质感。','需要时再做回响或老录音机等效果，同时保留没有音效的干净旁白。']
];
let project=null,busy=false,currentStep=0,flowState=null,flowTimer=null;
async function api(url,data){const response=await fetch(url,data?{method:'POST',headers:{'Content-Type':'application/json','X-Kaikou':'1'},body:JSON.stringify(data)}:{});const result=await response.json();if(!response.ok)throw Error(result.error||'请求失败');return result;}
function elem(tag,text,cls){const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;return el;}
async function list(){const list=$('projects');try{const items=await api('/api/projects');list.replaceChildren();if(!items.length){list.append(elem('div','还没有声音项目。创建第一个项目，就可以开始录音。','empty'));return;}items.forEach(p=>{const row=elem('article','','glass project-row');row.append(elem('span','◉','icon'));const desc=elem('div','');desc.append(elem('strong',p.name),elem('small',new Date(p.created).toLocaleString('zh-CN')));const button=elem('button','继续制作','quiet');button.type='button';button.onclick=()=>openProject(p.id);row.append(desc,button);list.append(row);});}catch(e){list.textContent='项目读取失败：'+e.message;}}
function applyFlow(state){flowState=state;$('stepNav').querySelectorAll('button').forEach((b,i)=>{b.disabled=i>state.stage;b.querySelector('small').textContent=i<state.stage?'已检查通过':i===state.stage?'当前步骤':'未解锁';});}
async function flowRefresh(){if(!project)return;const id=project.id;const state=await api('/api/workflow/'+id);if(project?.id!==id)return;applyFlow(state);return state;}
function step(index){if(!project||!flowState)return;if(index>flowState.stage){$('gateIssues').replaceChildren(elem('li','请先完成当前步骤的检查'));return;}currentStep=Math.min(index,5);history.replaceState(null,'','/studio.html?project='+project.id+'&step='+currentStep);clearTimeout(flowTimer);$('gateIssues').replaceChildren();$('stepNav').querySelectorAll('button').forEach((b,i)=>{if(i===currentStep)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current');});$('stepIndex').textContent=`制作步骤 ${String(currentStep+1).padStart(2,'0')} / 06`;$('stepTitle').textContent=steps[currentStep][0];$('stepIntro').textContent=steps[currentStep][1];$('stepStatus').textContent=flowState.stage===6?'已完成':'当前步骤';$('recordPanel').hidden=currentStep!==0;$('auditionPanel').hidden=currentStep!==1;$('productionPanel').hidden=currentStep<2;$('futurePanel').hidden=true;
$('previousStep').hidden=currentStep===0;$('nextStep').hidden=flowState.stage===6&&currentStep===5;$('nextStep').textContent=currentStep===5?'检查并完成作品 ✓':'检查并进入下一步 ↗';$('gateNote').textContent=['房间声、三遍场景参考、六句对照和自由说都要通过；英文组可选。','请听完候选，亲自选定主力声音。','先确认声音小样，再完成全文配音和文字核对。','逐句确认读音、自然度与音色一致性，并检查多音字。','通过编码、响度和峰值检查后，还需要你试听整条成品。','音效可跳过；使用音效时需要重新试听确认。'][currentStep];$('gateTitle').textContent=flowState.stage===6&&currentStep===5?'作品已完成，可以导出':'按 Skill 要求检查本页结果';
if(currentStep===0){if(!busy)ensureRecorder();progress();}else if(currentStep===1)refreshBlind();else renderProduction();}
let recorderStarting=false;
async function ensureRecorder(){if(!project||recorderStarting)return;const frame=$('recorder');if(frame.getAttribute('src')&&frame.getAttribute('src')!=='about:blank')return;const id=project.id;recorderStarting=true;$('recorderLoading').hidden=false;$('recorderLoading').textContent='正在开启录音工具…';try{const session=await api('/api/recorder',{id});if(project?.id!==id)return;frame.src=session.url;frame.hidden=false;$('recorderLoading').hidden=true;}catch(e){if(project?.id===id)$('recorderLoading').textContent=e.message+'。切换项目后可再次尝试。';}finally{recorderStarting=false;}}
async function openProject(id){if(busy)return;busy=true;const requested=new URLSearchParams(location.search).get('step');const initialStep=requested==='audition'?1:Number(requested)||0;try{project=await api('/api/project/'+id);$('projectTitle').textContent=project.name;$('welcome').hidden=true;$('workspace').hidden=false;$('recorder').src='about:blank';$('recorder').hidden=true;await flowRefresh();step(Math.min(requested==null?flowState.stage:initialStep,flowState.stage,5));if(currentStep===0)await ensureRecorder();await progress();}catch(e){$('createError').textContent=e.message;}finally{busy=false;}}
async function progress(){if(!project)return;$('checkError').textContent='';try{const info=await api('/api/project/'+project.id);const entries=Object.entries(info.takes).filter(([k])=>!k.startsWith('S4_'));const warnings=entries.filter(([,v])=>v.warnings?.length);const mismatch=entries.filter(([,v])=>v.asr?.status==='done'&&v.asr.ratio<.98);const pending=entries.filter(([,v])=>['pending','loading'].includes(v.asr?.status));$('progress').textContent=`录音已保存 ${info.saved??entries.length} / ${info.required} 条`;
let text=entries.length?'已保存在本机，刷新或离开页面后仍可继续。':'先点击录音区的「开启麦克风」，从房间声开始。';
if(warnings.length)text+='\n需复查音量或噪声：'+warnings.map(([k])=>k).join('、');
if(mismatch.length)text+='\n文字核对有差异：'+mismatch.map(([k])=>k).join('、')+'（识别也可能听错，请回放确认）';
if(pending.length)text+='\n还有 '+pending.length+' 条正在核对文字。';
const checks=await flowRefresh();if(checks?.record.ok)text+='\n录音检查通过。点击「检查并进入下一步」，开始盲听选声音。';
$('quality').textContent=text;
}catch(e){$('checkError').textContent=e.message;}}
$('createForm').onsubmit=async event=>{event.preventDefault();$('createError').textContent='';$('createButton').disabled=true;try{const p=await api('/api/projects',{name:$('projectName').value});await openProject(p.id);}catch(e){$('createError').textContent=e.message;}finally{$('createButton').disabled=false;}};
steps.forEach(([name],i)=>{const b=elem('button','');b.type='button';b.append(elem('span',String(i+1).padStart(2,'0')),elem('strong',name),elem('small',i<2?'可操作':'查看流程'));b.onclick=()=>step(i);$('stepNav').append(b);});
$('checkRecordings').onclick=progress;$('backToRecording').onclick=()=>step(0);$('refreshProjects').onclick=list;
$('switchProject').onclick=()=>{if(busy)return;$('recorder').src='about:blank';$('auditionPlayer').src='about:blank';clearTimeout(blindTimer);blindToken=null;blindEditing=false;blindLocalError='';blindTextLoaded=null;blindRefreshing=false;clearTimeout(flowTimer);flowState=null;project=null;$('workspace').hidden=true;$('welcome').hidden=false;history.replaceState(null,'','/studio.html');list();};
list();const id=new URLSearchParams(location.search).get('project');if(id)openProject(id);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&project)progress();});

window.addEventListener('message',event=>{const frame=$('recorder');if(!frame.src||event.source!==frame.contentWindow)return;let origin;try{origin=new URL(frame.src).origin;}catch{return;}if(event.origin!==origin||event.data?.type!=='kaikou-recorder-height')return;const height=Number(event.data.height);if(Number.isFinite(height)&&height>100&&height<12000)frame.style.height=Math.ceil(height)+'px';});

let blindTimer=null,blindToken=null,blindRefreshing=false,blindSubmitting=false,blindEditing=false,blindLocalError="",blindTextLoaded=null;
function blindRows(state){
 $('roomReadiness').textContent=state.room_ok?'房间声检查通过。':'先回录音步骤录好房间声，底噪需低于 -42 dBFS。';
 const box=$('referenceReadiness');box.replaceChildren();state.rows.forEach(row=>{const line=elem('div','','reference-row'+(row.ok?' ready':''));line.append(elem('span','','reference-dot'));const text=elem('div','');text.append(elem('strong',row.label),elem('small',row.ok?row.slot+' · 可以使用':row.note));line.append(text);box.append(line);});
 $('startAudition').disabled=!state.can_generate||state.state==='running'||blindSubmitting;
}
async function refreshBlind(){
 if(!project||currentStep!==1||blindRefreshing)return;
 const id=project.id;blindRefreshing=true;clearTimeout(blindTimer);
 try{const state=await api('/api/audition/'+id);if(project?.id!==id||currentStep!==1)return;
 if(blindTextLoaded!==id&&state.text){$('auditionText').value=state.text;blindTextLoaded=id;}
 blindRows(state);$('stepStatus').textContent=state.state==='running'?'正在生成':state.state==='ready'?(state.selection?'已选择':'待你盲听'):(state.can_generate?'可以生成':'先完成录音');$('auditionError').textContent=state.state==='error'?state.message:blindLocalError;
 if(blindEditing&&state.state==='ready'){$('auditionPrep').hidden=false;$('auditionReady').hidden=true;return;}
 $('auditionTask').hidden=state.state!=='running';$('auditionPrep').hidden=state.state==='ready'||state.state==='running';$('auditionReady').hidden=state.state!=='ready';
 if(state.state==='running'){$('auditionMessage').textContent=state.message;$('auditionProgress').max=state.total||1;$('auditionProgress').value=state.completed||0;}
 if(state.state==='ready'){
 const note=state.stale?'参考录音已更新：这一轮是旧参考生成的。请重新生成后再用于配音。':'每个都听一遍。名字和顺序已隐藏，音量已统一。';$('auditionReadyNote').textContent=note;
 const token=id+'/'+state.run;
 if(blindToken!==token){$('auditionPlayerLoading').textContent='正在开启盲听播放器…';const player=await api('/api/audition/open',{id});if(project?.id!==id||currentStep!==1)return;$('auditionPlayer').src=player.url;$('auditionPlayer').hidden=false;blindToken=token;$('auditionPlayerLoading').textContent='';}
 $('auditionSelection').hidden=!state.selection;
 if(state.selection){$('auditionChoice').textContent='第 '+state.selection.number+' 版 · '+state.selection.label;$('auditionChoiceNote').textContent=state.stale?'录音已更新，这个选择需重新盲听确认。':'选择与声音参考已保存到本项目。后续整篇使用这套声音。点击页面底部「检查并进入下一步」，放入文稿并生成配音。';}
 }
 }catch(e){if(project?.id===id)$('auditionError').textContent=e.message;}
 finally{blindRefreshing=false;if(project?.id===id&&currentStep===1)blindTimer=setTimeout(refreshBlind,2500);}
}
$('refreshAudition').onclick=refreshBlind;
$('auditionForm').onsubmit=async event=>{event.preventDefault();if(!project||blindSubmitting)return;const id=project.id;blindSubmitting=true;blindLocalError='';$('startAudition').disabled=true;$('auditionError').textContent='';try{await api('/api/audition/start',{id,text:$('auditionText').value,fresh_text:$('freshAuditionText').checked});blindToken=null;blindEditing=false;$('auditionPlayer').src='about:blank';}catch(e){blindLocalError=e.message;$('auditionError').textContent=e.message;}finally{blindSubmitting=false;await refreshBlind();}};
$('newAudition').onclick=()=>{blindEditing=true;$('auditionPrep').hidden=false;$('freshAuditionText').checked=false;clearTimeout(blindTimer);$('auditionReady').hidden=true;$('auditionPlayer').src='about:blank';blindToken=null;$('auditionError').textContent='重新生成会保存为新一轮，之前的候选与选择仍留在项目里。';};
window.addEventListener('message',event=>{const frame=$('auditionPlayer');if(!frame.src||event.source!==frame.contentWindow)return;let origin;try{origin=new URL(frame.src).origin;}catch{return;}if(event.origin!==origin||event.data?.type!=='kaikou-audition-height')return;const height=Number(event.data.height);if(Number.isFinite(height)&&height>100&&height<20000)frame.style.height=Math.ceil(height)+'px';});

$('goToAudition').onclick=()=>$('nextStep').click();

$('previousStep').onclick=()=>step(currentStep-1);
$('nextStep').onclick=async()=>{if(!project)return;const button=$('nextStep');button.disabled=true;$('gateIssues').replaceChildren();try{const nextIndex=currentStep+1;const confirmed=currentStep===3?!!document.getElementById('reviewConsensus')?.checked:currentStep===4?!!document.getElementById('finalConsensus')?.checked:currentStep===5?!!document.getElementById('effectConsensus')?.checked:false;const state=await api('/api/advance',{id:project.id,step:currentStep,confirmed});applyFlow(state);step(Math.min(nextIndex,state.stage,5));}catch(e){const state=await flowRefresh();if(!(state?.stage===0&&currentStep===0))$('gateIssues').append(elem('li',e.message));if(state&&currentStep>state.stage){step(state.stage);$('gateIssues').append(elem('li',e.message));}if(state?.stage===0&&currentStep===0)state.record.issues.slice(0,24).forEach(x=>$('gateIssues').append(elem('li',x)));$('stepGate').scrollIntoView({behavior:'smooth',block:'start'});}finally{button.disabled=false;}};

function media(path){return '/api/media/'+project.id+'/'+path.split('/').map(encodeURIComponent).join('/');}
function card(title){const box=elem('section','','glass production-card');box.append(elem('h3',title));return box;}
function action(text,fn,disabled=false){const b=elem('button',text);b.type='button';b.disabled=disabled;b.onclick=async()=>{b.disabled=true;try{await fn();}catch(e){$('gateIssues').replaceChildren(elem('li',e.message));}finally{if(b.isConnected)b.disabled=false;}};return b;}
function sound(path,box){const audio=document.createElement('audio');audio.controls=true;audio.preload='metadata';audio.src=media(path);box.append(audio);audio.onerror=()=>{$('gateIssues').replaceChildren(elem('li','音频暂时无法播放，请刷新检查任务状态。'));};return audio;}
function listenCheck(audio,text,box,already=false){const label=elem('label','','check-label');const input=document.createElement('input');input.type='checkbox';input.disabled=!already;input.checked=already;label.append(input,document.createTextNode(text));box.append(label);const bins=new Set();audio.addEventListener('timeupdate',()=>{if(audio.duration&&audio.currentTime>0){bins.add(Math.floor(audio.currentTime*4));if(bins.size/Math.max(1,audio.duration*4)>=.85)input.disabled=false;}});return input;}
function jobNote(job,box){if(!job||job.state==='idle')return;box.append(elem('p',job.message||job.state,'job-note'+(job.state==='error'?' error':'')));}
async function perform(path,data){const id=project.id;const state=await api(path,{id,...data});if(project?.id!==id)return;applyFlow(state);step(Math.min(currentStep,state.stage,5));}
async function task(kind,data={}){return perform('/api/production',{kind,...data});}
function scheduleProduction(){clearTimeout(flowTimer);if(!project||currentStep<2)return;const running=Object.values(flowState.jobs).some(x=>x.state==='running')||(currentStep===3&&!flowState.speaker.complete&&!flowState.speaker.error);if(!running)return;const id=project.id;flowTimer=setTimeout(async()=>{try{const state=await flowRefresh();if(project?.id===id&&state){if(currentStep>state.stage)step(state.stage);else renderProduction();}}catch(e){$('gateIssues').replaceChildren(elem('li',e.message));}scheduleProduction();},3000);}
function renderProduction(){
 const state=flowState,root=$('productionPanel');root.replaceChildren();const working=Object.values(state.jobs).some(x=>x.state==='running');
 if(currentStep===2){
  const draft=card('先用一小段，确认你的声音。');draft.append(elem('p','保留你的原稿。每句生成四遍，先检查声音小样，再继续全文。'));const input=document.createElement('textarea');input.id='draftText';input.placeholder='在这里粘贴想配音的文稿，按意思换行…';input.value=state.draft;input.maxLength=6000;input.disabled=working;draft.append(input);draft.append(action('保存文稿并生成声音小样',()=>task('sample',{text:input.value}),working));jobNote(state.jobs.sample,draft);
  if(state.sample){const audio=sound(state.sample,draft);const check=listenCheck(audio,'我已听完小样，音色、语气和节奏合适',draft,state.sample_confirmed);draft.append(action(state.sample_confirmed?'声音小样已确认 ✓':'确认声音小样',()=>perform('/api/sample/confirm',{confirmed:check.checked}),state.sample_confirmed||working));}
  const actions=elem('div','','production-actions');actions.append(action('使用这套声音，继续生成全文',()=>task('full'),!state.sample_confirmed||working));draft.append(actions);jobNote(state.jobs.full,draft);if(state.jobs.full.state==='ready')draft.append(elem('p','全文已生成并通过文字核对。点击本页底部「检查并进入下一步」，逐句回听。'));root.append(draft);
 }else if(currentStep===3){
  const box=card('听清每一句，选好每一遍。');box.append(elem('p','先听读音，再判断像不像你、前后句是否协调。每句确认后才能继续；分数仅作辅助。'));
  if(state.speaker.complete){box.append(elem('p','独立声纹与音高辅助检查已完成，使用未进入参考的六条对照录音。','muted-note'));}else box.append(elem('p',state.speaker.error||'正在进行独立声纹与音高检查…','job-note'));
  if(state.script_check){const details=document.createElement('details');const report=elem('pre',state.script_check);report.style.whiteSpace='pre-wrap';details.append(elem('summary','查看文稿检查建议'),report);box.append(details);}const qc=new Map((state.speaker.lines||[]).map(x=>[x.i,x]));
  state.lines.forEach(line=>{const row=elem('article','','review-line');row.append(elem('h4',line.i+' · '+line.text),elem('small','文字吻合度 '+Math.round(line.ratio*100)+'% · 识别结果：'+line.heard));const score=qc.get(line.i);if(score)row.append(elem('small','独立声纹参考分 '+score.cosine+' · 相邻音高变化 '+(score.pitch_jump_semitones??'—')+' 半音（需人耳确认）'));
   const audio=sound(line.path,row);const check=listenCheck(audio,'这句读音正确，音色与上下句衔接自然',row,state.approved[String(line.i)]===line.hash);const buttons=elem('div','','production-actions');buttons.append(action(state.approved[String(line.i)]===line.hash?'这句已确认 ✓':'确认这一句',()=>perform('/api/review',{number:line.i,confirmed:check.checked}),state.approved[String(line.i)]===line.hash));
   if(line.alternatives.length){const select=document.createElement('select');select.setAttribute('aria-label','第 '+line.i+' 句候选');line.alternatives.forEach(alt=>{const option=elem('option','候选 '+(alt.take+1)+' · 核对 '+Math.round(alt.ratio*100)+'%');option.value=alt.take;option.selected=alt.take===line.take;select.append(option);});select.onchange=()=>{const alt=line.alternatives.find(x=>x.take===Number(select.value));audio.src=media(alt.path);check.checked=false;check.disabled=true;};buttons.append(select,action('使用这遍并重新核验',()=>perform('/api/review',{number:line.i,take:Number(select.value)})));}
   row.append(buttons);const details=document.createElement('details');details.append(elem('summary','这句拗口？修改这句文字'));const edit=document.createElement('textarea');edit.className='edit-line';edit.value=line.text;details.append(edit,action('保存修改，返回小样确认',()=>{const lines=state.lines.map(x=>x.i===line.i?edit.value:x.text);return task('sample',{text:lines.join('\n')});}));row.append(details);box.append(row);
  });const label=elem('label','','check-label');const consensus=document.createElement('input');consensus.type='checkbox';consensus.id='reviewConsensus';consensus.checked=state.stage>3;label.append(consensus,document.createTextNode('我已复核文案自然、多音字和整篇音色，没有需要重配的句子'));box.append(label);root.append(box);
 }else if(currentStep===4){
  const box=card('整理节奏，保留同一个你。');box.append(elem('p','只调整语速、停顿和响度。不会更换参考音色。'));const settings=state.settings||{};const speedLabel=elem('label','语速：'+(settings.tempo||1)+' 倍');const speed=document.createElement('input');speed.type='range';speed.min='.85';speed.max='1.25';speed.step='.01';speed.value=settings.tempo||1;speed.oninput=()=>speedLabel.textContent='语速：'+speed.value+' 倍';box.append(speedLabel,speed);const pauseLabel=elem('label','句间停顿：'+(settings.pause||1)+' 倍');const pause=document.createElement('input');pause.type='range';pause.min='.5';pause.max='1.3';pause.step='.05';pause.value=settings.pause||1;pause.oninput=()=>pauseLabel.textContent='句间停顿：'+pause.value+' 倍';box.append(pauseLabel,pause);box.append(action('处理后期并检查成品',()=>task('post',{tempo:Number(speed.value),pause:Number(pause.value)}),working));jobNote(state.jobs.post,box);
  if(state.final){const audio=sound(state.final,box);const check=listenCheck(audio,'我已听完整条，节奏、音量和句尾没有问题',box,state.stage>4);check.id='finalConsensus';const grid=elem('div','','qc-grid');[['时长',state.qc.duration+' 秒'],['响度',state.qc.lufs+' LUFS'],['真峰值',state.qc.true_peak+' dBTP'],['采样率',state.qc.sample_rate+' Hz'],['声道',state.qc.channels],['句间响度差',state.qc.line_loudness_range_lu+' LU']].forEach(([title,value])=>{const cell=elem('div','');cell.append(elem('strong',String(value)),elem('span',title));grid.append(cell);});box.append(grid,elem('p',state.qc.passed?'技术检查通过。还需要你亲耳确认整条。':'技术检查未通过，请重新处理。'));}root.append(box);
 }else if(currentStep===5){
  const box=card(state.stage===6?'你的声音作品，完成了。':'最后，决定是否需要音效。');box.append(elem('p','自然旁白建议保留干净版本。音效可跳过，原版始终保留。'));const select=document.createElement('select');select.setAttribute('aria-label','选择音效');[['none','不加音效 · 保留自然人声'],['tape','老录音机'],['canyon','空谷回响'],['water','水下声音']].forEach(([value,name])=>{const option=elem('option',name);option.value=value;option.selected=value===(state.effects.mode||'none');select.append(option);});box.append(select,action('应用选择',()=>task('fx',{mode:select.value}),working||state.stage===6));jobNote(state.jobs.fx,box);const effect=state.effects.mode&&state.effects.mode!=='none';const output=effect?state.final?.replace('final.wav','effect.wav'):state.final;
  if(output&&(!effect||state.jobs.fx.state==='ready')){const audio=sound(output,box);if(effect){const check=listenCheck(audio,'我已听完音效版，效果符合预期',box,state.stage>5);check.id='effectConsensus';}}
  if(state.stage===6){const link=elem('a','导出最终 WAV','download-link');link.href=media(output)+'?download=1';link.download='我的开口_最终旁白.wav';box.append(link);const dry=elem('a','导出干净原版','download-link');dry.href=media(state.final)+'?download=1';dry.download='我的开口_干净原版.wav';box.append(dry);if(state.report){const report=elem('a','保存检查报告','download-link');report.href=media(state.report)+'?download=1';report.download='我的开口_检查报告.md';box.append(report);}}
  root.append(box);
 }
 scheduleProduction();
}
