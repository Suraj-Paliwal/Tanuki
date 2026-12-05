import numpy as np
def train_mlp(X,Y,K=8,H=128,epochs=400,lr=0.003,l2=1e-5,seed=0,batch=8192):
    rng=np.random.default_rng(seed)
    mu,sd=X.mean(0),X.std(0)+1e-6; Xn=((X-mu)/sd).astype(np.float32)
    W1=(rng.normal(size=(X.shape[1],H))*np.sqrt(2/X.shape[1])).astype(np.float32); b1=np.zeros(H,np.float32)
    W2=(rng.normal(size=(H,K))*np.sqrt(1/H)).astype(np.float32); b2=np.zeros(K,np.float32)
    P=[W1,b1,W2,b2]; M=[np.zeros_like(p) for p in P]; Vv=[np.zeros_like(p) for p in P]; t=0
    Yo=np.eye(K,dtype=np.float32)[Y]; n=len(X)
    for ep in range(epochs):
        idx=rng.permutation(n)
        for s in range(0,n,batch):
            j=idx[s:s+batch]; x=Xn[j]; yo=Yo[j]
            h=np.maximum(x@W1+b1,0); z=h@W2+b2; z-=z.max(1,keepdims=True); p=np.exp(z); p/=p.sum(1,keepdims=True)
            g=(p-yo)/len(j); gW2=h.T@g+l2*W2; gb2=g.sum(0); gh=(g@W2.T)*(h>0); gW1=x.T@gh+l2*W1; gb1=gh.sum(0)
            t+=1
            for k,(p_,g_) in enumerate(zip(P,[gW1,gb1,gW2,gb2])):
                M[k]=0.9*M[k]+0.1*g_; Vv[k]=0.999*Vv[k]+0.001*g_*g_; p_-=lr*(M[k]/(1-0.9**t))/(np.sqrt(Vv[k]/(1-0.999**t))+1e-8)
    return dict(mu=mu,sd=sd,W1=W1,b1=b1,W2=W2,b2=b2)
def logpost_mlp(m,F):
    h=np.maximum(((F-m['mu'])/m['sd'])@m['W1']+m['b1'],0); z=h@m['W2']+m['b2']; z-=z.max(1,keepdims=True); return z-np.log(np.exp(z).sum(1,keepdims=True))
