"""Independent speaker and pitch checks. Scores support, never replace, listening."""
from pathlib import Path
import json,sys
import numpy as np,soundfile as sf,librosa,torch
from transformers import AutoFeatureExtractor,WavLMForXVector
from audition_flow import read_json,write_json,digest
run,folder=map(Path,sys.argv[1:3]);target=run/'speaker.json'
try:
    refs=[folder/'ref/raw'/f'V_{i}.wav' for i in range(1,7)]
    if not all(p.exists() for p in refs):raise ValueError('独立声纹检查需要 6 条未进入参考的对照句')
    torch.set_num_threads(2)
    name='microsoft/wavlm-base-plus-sv';extractor=AutoFeatureExtractor.from_pretrained(name);model=WavLMForXVector.from_pretrained(name);model.eval()
    def audio(p):
        y,sr=sf.read(p,dtype='float32',always_2d=True);y=y.mean(axis=1)
        return librosa.resample(y,orig_sr=sr,target_sr=16000) if sr!=16000 else y
    def embed(y):
        inputs=extractor(y,sampling_rate=16000,return_tensors='pt',padding=True)
        with torch.inference_mode():v=model(**inputs).embeddings
        return torch.nn.functional.normalize(v,dim=-1).cpu().numpy()[0]
    reference=np.mean([embed(audio(p)) for p in refs],axis=0);reference/=np.linalg.norm(reference)
    rows=[]
    for file in sorted((run/'vo/lines').glob('L*.wav')):
        y=audio(file);value=float(np.dot(reference,embed(y)))
        f0,_,_=librosa.pyin(y,fmin=60,fmax=420,sr=16000,frame_length=1024,hop_length=160)
        f=f0[np.isfinite(f0)];median=float(np.median(f)) if len(f) else None
        rows.append({'i':int(file.stem[1:]),'hash':digest(file),'cosine':round(value,4),'pitch_hz':round(median,1) if median else None})
    for n,row in enumerate(rows):
        prev=rows[n-1]['pitch_hz'] if n else None;cur=row['pitch_hz'];row['pitch_jump_semitones']=round(abs(12*np.log2(cur/prev)),2) if prev and cur else None
    write_json(target,{'complete':True,'model':name,'heldout_hashes':{x.name:digest(x) for x in refs},'reference':'held-out V_1–V_6 recordings','lines':rows,'note':'分数只作辅助；没有跨人通用的合格阈值，需本人试听确认。'})
except Exception as e:
    write_json(target,{'complete':False,'error':'独立声纹检查未完成：'+str(e)[:300]});raise
