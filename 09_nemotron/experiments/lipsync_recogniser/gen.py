import sys, json, pickle, numpy as np
from pathlib import Path as _P; sys.path.insert(0, str(_P(__file__).resolve().parents[2])); sys.path.insert(0, str(_P(__file__).resolve().parent))
import voices as V, lipsync_timing as lt
nemo=V.Engine('nemo'); sp={s['name']:s['styles'][0]['id'] for s in nemo.request('/speakers')}
T=json.load(open(_P(__file__).resolve().parents[2]/'stimuli'/'source'/'texts.json',encoding='utf-8'))
texts=[v['text'] for v in T['stories'].values() if v and v.get('text')]+list(T['scripts'].values())+["ほかに覚えていることはありますか？どんなことでも大丈夫ですよ？","今日はいい天気ですね。散歩に行きましょうか。","むかしむかし、ある村に、やさしいおばあさんが住んでいました。"]
data=[]
for name,sid in sp.items():
    for ti,txt in enumerate(texts):
        for speed in (0.9,1.1):
            q=nemo.request('/audio_query',{'speaker':sid,'text':txt},post=True); q['speedScale']=speed
            x,r=V.decode_wav(nemo.request('/synthesis',{'speaker':sid},body=q,post=True)); x,_=V.normalise(V.resample(x,r))
            data.append(dict(voice=name,text=ti,speed=speed,x=x.astype(np.float32),q=q))
    print(name,len(data),flush=True)
pickle.dump(data,open('nemo_data.pkl','wb'))
