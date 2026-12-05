import pickle, json, numpy as np
from fa import *
import fa, mlp
fa.logpost=mlp.logpost_mlp
data=pickle.load(open('nemo_data.pkl','rb'))
def shapes(tr,dur):
    t=np.arange(0,dur,0.01); m=np.stack([np.interp(t,*np.asarray(tr[v]).T) for v in VISEMES]); return np.where(m.max(0)>0.3,m.argmax(0),-1)
def agree(a,b):
    e=(a>=0)|(b>=0); return float((a[e]==b[e]).mean())
def hide(q):
    q=json.loads(json.dumps(q))
    for p in q['accent_phrases']:
        for m in p['moras']: m['vowel_length']=0.0; m['consonant_length']=0.0 if m.get('consonant') else None
        if p.get('pause_mora'): p['pause_mora']['vowel_length']=0.0
    return q
nemo=V.Engine('nemo')
for hv in ['女声2','女声6','男声1']:
    model=pickle.load(open(f'model_wo_{hv}.pkl','rb')); R={'ref':[],'ens':[],'fa':[]}
    for d in [d for d in data if d['voice']==hv][1::4]:
        x,q=d['x'],d['q']; dur=len(x)/48000; tl=lt.timeline(q); truth=shapes(tracks(lt.events(tl)),dur)
        refs=V.nemo_references(hide(q),nemo); rls=[lt.carry(r['moras'],r['x48'],x) for r in refs]; fl=align(model,x,tl)
        R['ref'].append(agree(shapes(tracks(lt.events(lt.median_timeline(rls))),dur),truth))
        R['fa'].append(agree(shapes(tracks(lt.events(fl)),dur),truth))
        R['ens'].append(agree(shapes(tracks(lt.events(lt.median_timeline(rls+[fl]))),dur),truth))
    print(hv,{k:round(float(np.median(v)),3) for k,v in R.items()},flush=True)
