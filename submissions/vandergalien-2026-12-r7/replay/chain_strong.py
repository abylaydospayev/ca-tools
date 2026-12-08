"""Puncture a submitted or public source, then repair only the obligations of removed rows."""
from pathlib import Path
import concurrent.futures,ctypes,gzip,hashlib,io,json,math,subprocess,sys
import numpy as np
P=ctypes.c_void_p;I=ctypes.c_int;B=Path.cwd()
def prune(a,t,v):
    n,k=a.shape;keep=np.empty(n,np.uint8);essential=I()
    f=ctypes.CDLL(str(Path('deletion.so').resolve())).prune;f.argtypes=[P,I,I,I,I,P,ctypes.POINTER(I)]
    count=f(a.ctypes.data,n,k,t,v,keep.ctypes.data,ctypes.byref(essential))
    if count<0:return a,0
    return a[keep!=0],essential.value
def jobs(arg):
    o,rep=arg;p=o['parent'];q=p['v'];t,k,v,lev,cap=[o[s]for s in ('t','k','v','level','cap')];seed=int(p['sha'][:7],16)+k*371+v*529+lev*907+rep*18337;rng=np.random.default_rng(seed)
    raw=gzip.decompress((Path('parents')/(p['sha']+'.gz')).read_bytes());assert hashlib.sha256(raw).hexdigest()==p['sha'];a=np.loadtxt(io.BytesIO(raw),dtype=np.uint8,ndmin=2)
    fixed=[];vals=[];available=np.arange(a.shape[1])
    if lev:
        opts=[]
        for c in rng.choice(a.shape[1],min(40,a.shape[1]),replace=False):
            cnt=np.bincount(a[:,c],minlength=q);s=int(np.argmin(cnt));opts.append((int(cnt[s]),int(c),s))
        _,c,s=min(opts);fixed=[c];vals=[s];a=a[a[:,c]==s];available=available[available!=c]
    cols=(available[:k] if rep==0 else np.sort(rng.choice(available,k,replace=False))).tolist()
    a=np.ascontiguousarray(a[:,cols]);n=len(a);j=q-v
    if n>cap*1.18+12:return
    anchors=rng.choice(n,min(n,1+j*(1+rep%3)),replace=False);mp=np.full((k,q),255,np.uint8);std=np.empty((k,q),np.uint8)
    for c in range(k):
        vals0=a[anchors,c];weight=np.bincount(vals0,minlength=q)+rng.random(q)*.25
        erased=np.argsort(-weight)[:j];retain=np.setdiff1d(np.arange(q),erased);mp[c,retain]=np.arange(v)
        std[c]=mp[c];std[c,erased]=rng.choice(v,j,replace=j>v)
    base=mp[np.arange(k)[None,:],a];partial=np.ascontiguousarray(base);keep=np.empty(n,np.uint8);stats=np.zeros(2,np.int32)
    tries=max(3,min(1200,int(360000000/(max(n*k,1)+math.comb(k,t)*min(2**t,64)))))
    f=ctypes.CDLL(str(Path('obligations.so').resolve())).obligations;f.argtypes=[P,I,I,I,I,I,I,I,I,P,P]
    left=f(partial.ctypes.data,n,k,t,v,1,seed,tries,tries,keep.ctypes.data,stats.ctypes.data)
    if left<0:return
    final=np.ascontiguousarray(partial[keep!=0]);holes=final==255;final[holes]=rng.integers(v,size=int(holes.sum()),dtype=np.uint8)
    final,_=prune(final,t,v);size=len(final);folder=Path('logs');folder.mkdir(exist_ok=True)
    log=dict(t=t,k=k,v=v,cap=cap,n=size,initial=n,removed= n-left,assignments=int(stats[1]),parent=p['sha'])
    if size<cap:
        control=np.ascontiguousarray(std[np.arange(k)[None,:],a]);control,essential=prune(control,t,v);log.update(control_pruned=len(control),control_essential=essential)
        if size<essential and int(stats[1])>0:
            rowtype=np.dtype((np.void,k));original=std[np.arange(k)[None,:],a];synth=int((~np.isin(final.view(rowtype).ravel(),np.unique(original.view(rowtype).ravel()))).sum());log['new_rows']=synth
            if synth:
                raw=subprocess.check_output([str(B/'format'),str(k)],input=final.tobytes())
                if len(raw)<50*2**20:record(Path('results'),raw,dict(t=t,k=k,v=v,n=size,seed=seed,rep=rep,parent=p,q=q,method='nonuniform symbol erasure and tuple reassignment on an ingredient',columns=cols,fixed=fixed,symbols=vals,deleted_symbols=[np.flatnonzero(x==255).tolist() for x in mp],uniform_symbol_map=std.tolist(),control_essential=essential,control_pruned=len(control),new_rows=synth,patched=int(stats[1]),source_rows=n))
    (folder/f'{t}-{k}-{v}-{seed}.json').write_text(json.dumps(log))
