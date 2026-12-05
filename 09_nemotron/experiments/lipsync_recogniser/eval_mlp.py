import sys, pickle, time, json, numpy as np
from fa import *
import fa, mlp
fa.logpost=mlp.logpost_mlp
logpost=mlp.logpost_mlp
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
held=['女声2','女声6','男声1']
for hv in held:
    tr=[d for d in data if d['voice']!=hv]; te=[d for d in data if d['voice']==hv]
    X=[];Y=[]
    for d in tr:
        F=feats(d['x']); tl=lt.timeline(d['q']); X.append(F); Y.append(labels(tl,len(F)))
    X=np.concatenate(X); Y=np.concatenate(Y); t0=time.time(); model=mlp.train_mlp(X,Y,epochs=40); 
    acc=[]
    res={'fa':[],'ref':[],'err_fa':[],'err_ref':[],'ms':[]}
    nemo=V.Engine('nemo')
    for d in te[::3]:
        x,q=d['x'],d['q']; dur=len(x)/48000; tl=lt.timeline(q); truth=shapes(tracks(lt.events(tl)),dur)
        F=feats(x); acc.append((logpost(model,F).argmax(1)==labels(tl,len(F))).mean())
        a=time.time(); fl=align(model,x,tl); res['ms'].append((time.time()-a)*1000)
        res['fa'].append(agree(shapes(tracks(lt.events(fl)),dur),truth))
        refs=V.nemo_references(hide(q),nemo); rl=lt.median_timeline([lt.carry(r['moras'],r['x48'],x) for r in refs])
        res['ref'].append(agree(shapes(tracks(lt.events(rl)),dur),truth))
        vo=[i for i,m in enumerate(tl) if m['vowel'] in lt.VOWEL]
        res['err_fa'].append(np.median([abs(fl[i]['tv']-tl[i]['tv']) for i in vo])*1000)
        res['err_ref'].append(np.median([abs(rl[i]['tv']-tl[i]['tv']) for i in vo])*1000)
    print(hv,'frame acc',round(float(np.mean(acc)),3),'| agree fa',round(float(np.median(res['fa'])),3),'ref',round(float(np.median(res['ref'])),3),
          '| onset err ms fa',round(float(np.median(res['err_fa']))),'ref',round(float(np.median(res['err_ref']))),'| align ms',round(float(np.median(res['ms']))), flush=True)
    pickle.dump(model,open(f'model_wo_{hv}.pkl','wb'))
