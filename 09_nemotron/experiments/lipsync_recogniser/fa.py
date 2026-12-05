import sys, pickle, time, numpy as np
from pathlib import Path as _P; sys.path.insert(0, str(_P(__file__).resolve().parents[2])); sys.path.insert(0, str(_P(__file__).resolve().parent))
import voices as V, lipsync_timing as lt
from jp_lipsync import tracks, VISEMES
HOP=0.01; CTX=3
VC={'a':3,'i':4,'u':5,'e':6,'o':7}
def feats(x):
    f=lt.features(x)
    n=len(f); hop=480; xp=np.r_[x,np.zeros(hop*(n+1))]; e=np.log((xp[:n*hop].reshape(n,hop)**2).mean(1)+1e-10)
    e=(e-e.max())/10.0
    f=np.c_[f,e]
    pad=np.r_[np.repeat(f[:1],CTX,0),f,np.repeat(f[-1:],CTX,0)]
    return np.concatenate([pad[k:k+n] for k in range(2*CTX+1)],1)
def mclass(m):
    v=m['vowel']
    if v in ('pau','cl'): return [ (None,0) ] if v=='pau' else [(None,0)]
    if v=='N': return [(None,2)]
    out=[]
    if m.get('consonant'): out.append(('c',1))
    out.append(('v', VC.get(v,1)))   # devoiced capitals -> consonant-like
    return out
def labels(tl, n):
    y=np.zeros(n,int)
    for m in tl:
        v=m['vowel']
        a,b,c=int(round(m['t0']/HOP)),int(round(m['tv']/HOP)),int(round(m['t1']/HOP))
        if v in ('pau','cl'): y[a:c]=0; continue
        if v=='N': y[a:c]=2; continue
        y[a:b]=1; y[b:c]=VC.get(v,1)
    return y
def train(X,Y,K=8,epochs=300,lr=0.05,l2=1e-4):
    mu,sd=X.mean(0),X.std(0)+1e-6; Xn=(X-mu)/sd
    W=np.zeros((X.shape[1],K)); b=np.zeros(K); m1=np.zeros_like(W); v1=np.zeros_like(W); mb=np.zeros(K); vb=np.zeros(K)
    Yo=np.eye(K)[Y]
    for t in range(1,epochs+1):
        Z=Xn@W+b; Z-=Z.max(1,keepdims=True); P=np.exp(Z); P/=P.sum(1,keepdims=True)
        G=(P-Yo)/len(X); gW=Xn.T@G+l2*W; gb=G.sum(0)
        m1=0.9*m1+0.1*gW; v1=0.999*v1+0.001*gW**2; W-=lr*(m1/(1-0.9**t))/(np.sqrt(v1/(1-0.999**t))+1e-8)
        mb=0.9*mb+0.1*gb; vb=0.999*vb+0.001*gb**2; b-=lr*(mb/(1-0.9**t))/(np.sqrt(vb/(1-0.999**t))+1e-8)
    return dict(mu=mu,sd=sd,W=W,b=b)
def logpost(model,F):
    Z=((F-model['mu'])/model['sd'])@model['W']+model['b']; Z-=Z.max(1,keepdims=True); return Z-np.log(np.exp(Z).sum(1,keepdims=True))
def align(model, x, moras_q):
    """moras_q: timeline-like list (times ignored). Returns timeline with times."""
    F=feats(x); L=logpost(model,F); T=len(L)
    states=[(None,0,True,-1)]  # (kind, class, optional, mora index)
    for k,m in enumerate(moras_q):
        for kind,c in mclass(m):
            states.append((kind,c,m['vowel']=='pau',k))
    states.append((None,0,True,-1))
    S=len(states); cls=np.array([s[1] for s in states]); opt=np.array([s[2] for s in states])
    NEG=-1e18; D=np.full(S,NEG); D[0]=L[0,cls[0]]; 
    if opt[0]: D[1]=L[0,cls[1]]
    back=np.zeros((T,S),np.int32)
    stay=np.log(0.8); move=np.log(0.2)
    for t in range(1,T):
        c0=D+stay; c1=np.r_[NEG,D[:-1]+move]; c2=np.r_[NEG,NEG,D[:-2]+move]
        c2[2:]=np.where(opt[1:-1],c2[2:],NEG)   # skip an optional state s-1
        best=np.argmax(np.stack([c0,c1,c2]),0); D=np.choose(best,[c0,c1,c2])+L[t,cls]; back[t]=best
    s=S-1 if D[S-1]>=D[S-2] or not opt[S-1] else S-2
    path=np.zeros(T,int)
    for t in range(T-1,-1,-1):
        path[t]=s; s-=back[t,s]
    # state start/end frames
    start={},
    st={}; en={}
    for t,s_ in enumerate(path): st.setdefault(s_,t); en[s_]=t+1
    out=[]
    for k,m in enumerate(moras_q):
        ss=[i for i,s_ in enumerate(states) if s_[3]==k]
        vis=[i for i in ss if i in st]
        if not vis:   # skipped (optional pause)
            prev=out[-1]['t1'] if out else 0.0; out.append({**m,'t0':prev,'tv':prev,'t1':prev}); continue
        t0=st[vis[0]]*HOP; t1=en[vis[-1]]*HOP
        vi=[i for i in vis if states[i][0]!='c']; tv=st[vi[0]]*HOP if vi else t0
        out.append({**m,'t0':t0,'tv':tv,'t1':t1})
    return out
