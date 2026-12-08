"""Rebuild one witness using its recorded construction and public ingredient bytes."""
import argparse
import base64
import gzip
import hashlib
import importlib
import itertools
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zlib

import numpy as np

HERE = Path(__file__).resolve().parent

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def ingredient(directory, name, sha):
    name = name.removesuffix('.gz')
    for path in (directory/name, directory/(name+'.gz')):
        if path.exists():
            raw = path.read_bytes()
            if path.suffix=='.gz':
                raw = gzip.decompress(raw)
            if digest(raw)!=sha:
                raise ValueError(f'Incorrect SHA-256 for {path}')
            return raw
    raise FileNotFoundError(name)

def matrix(raw):
    return np.loadtxt(io.BytesIO(raw),dtype=np.int16,ndmin=2)

def render(a):
    buf = io.BytesIO()
    np.savetxt(buf,a,fmt='%d')
    return buf.getvalue()

def prune(a,t,k,v):
    Path('before.txt').write_bytes(render(a))
    result=subprocess.check_output([HERE/'prune','before.txt',str(len(a)),str(t),str(k),str(v)])
    return np.delete(a,json.loads(result)['deleted_indices'],axis=0)

def round_seven(r,parents):
    t,k,v = (r[x] for x in ('t','k','v'))
    if 'generators' in r:
        co=np.array(list(itertools.product(range(v),repeat=t)),np.int32)
        return np.unique(np.vstack([co@np.array(g,np.int32)%v for g in r['generators']]),axis=0)
    name=f"CA_{r['parent_n']}_{t}_{r['parent_k']}_{r['parent_v']}.txt"
    a=matrix(ingredient(parents,name,r['parent_sha256']))
    def decode(key):
        return np.frombuffer(zlib.decompress(base64.b64decode(r[key])),np.uint8)
    keep=np.unpackbits(decode('keep_bits'),bitorder='little')[:len(a)].astype(bool)
    a=a[keep][:,r['columns']]
    a=np.array(r['symbol_maps'],np.uint8)[np.arange(k),a]
    a[a==255]=decode('fillings')
    return a

def roux(r,parents):
    ingredients=[matrix(ingredient(parents,i['file'],i['sha256'])) for i in r['ingredients']]
    wide=ingredients[0]
    k,v=r['k'],r['v']
    h=k//2
    op,p=r['operation'],r['parent']
    if r['mode']=='masked_roux':
        pair=ingredients[1]
        b=pair[:,p['pair_columns']] if p.get('pair_columns') is not None else pair[:,:h]
        if p.get('pair_deleted'):
            b=np.delete(b,p['pair_deleted'],axis=0)
        core=np.delete(wide,op['core_anchor_rows'],axis=0)
        parts=[np.column_stack((core,core))]
        for s,m in enumerate(op['symbol_maps'],1):
            u=np.array(m,dtype=np.int16)[np.arange(h)[None,:],b]
            parts.append(np.column_stack((u,(u+s)%v)))
        a=np.delete(np.vstack(parts),op['pruned'],axis=0)
    else:
        old=wide[:,p['kept_columns']]
        ids=p['selected_rows']
        b=old[ids]
        core=np.unique(np.delete(old,ids,axis=0),axis=0)
        mask=np.array(op['mask_values']) if 'mask_values' in op else ingredients[1][:,:h][op['binary_rows']]
        parts=[np.column_stack((core,core))]
        for i,bits in enumerate(mask,1):
            parts.append(np.column_stack(((b-i*bits)%v,(b+i*(1-bits))%v)))
        anchors=op.get('retained_slice_rows',[])
        if anchors:
            parts.append(np.column_stack((b[anchors],b[anchors])))
        extra=op.get('patch_rows') or op.get('extra_rows')
        if extra:
            parts.append(np.array(extra,dtype=np.int16))
        a=np.vstack(parts)
    return prune(a,3,k,v)

def fusion(r,parents):
    j,op=r['parent'],r['operation']
    sha=j['sha256']
    raw=ingredient(parents,r['parent_file'],sha)
    Path('parents').mkdir()
    Path('parents',sha+'.gz').write_bytes(gzip.compress(raw))
    for f in ('deletion.so','obligations.so','format'):
        Path(f).symlink_to(HERE/f)
    mod=importlib.import_module('chain_strong' if op['rep']>=11 else 'chain_base')
    def capture(dest,body,metadata):
        assert metadata['seed']==op['seed']
        Path('raw.txt').write_bytes(body)
    mod.record=capture
    parent=dict(j,kind='explicit',sha=sha)
    t,k,v=(r[x] for x in ('t','k','v'))
    mod.jobs((dict(t=t,k=k,v=v,level=0,cap=j['n']+10,parent=parent),op['rep']))
    return prune(matrix(Path('raw.txt').read_bytes()),t,k,v)

def geometry(r):
    co=np.array(list(itertools.product(range(11),repeat=4)),dtype=np.int32)
    for idx,edge in enumerate(r['edges']):
        op=edge['operation']
        seed=op.get('seed',op.get('supplement_seed'))
        if idx==0:
            b=np.unique(np.vstack([co@np.column_stack((g,c))%11 for g,c in zip(op['generators'],op['columns'])]),axis=0)
            cols=np.array(op['singular_columns'][:3])
            dims=np.array([121,11,1])
            codes=b[:,cols]@dims
            holes=np.setdiff1d(np.arange(14641),codes*11+b[:,-1])
            order=np.argsort(codes,kind='stable')
            edges=np.searchsorted(codes[order],np.arange(1332))
            rng=np.random.default_rng(seed)
            if seed%3:
                extra=b[[order[rng.integers(edges[x//11],edges[x//11+1])] for x in holes]].copy()
            else:
                extra=rng.integers(11,size=(len(holes),27),dtype=np.int32)
            extra[:,cols]=((holes//11)[:,None]//dims)%11
            extra[:,-1]=holes%11
            a=np.vstack((b,extra))
        Path('input.txt').write_bytes(render(a))
        args=['input.txt',len(a),27,4,11,480,seed,op['steps'] if idx else 400,len(a) if idx else 41371,'out.txt']
        subprocess.run([HERE/'repeat',*map(str,args)],check=True,env={**os.environ,'CA_REPLAY_ACCEPTED':str(op['result']['accepted'])})
        a=prune(matrix(Path('out.txt').read_bytes()),4,27,11)
        assert digest(render(a))==edge['sha256']
    return a

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('witness','parents','output'):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    r=json.loads((HERE/'recipes'/(args.witness.stem+'.json')).read_text())
    parents=args.parents.resolve()
    output=args.output.resolve()
    with tempfile.TemporaryDirectory() as td:
        os.chdir(td)
        mode=r.get('mode')
        if mode=='fusion':
            a=fusion(r,parents)
        elif mode=='geometry':
            a=geometry(r)
        elif mode in ('coupled_roux','masked_roux'):
            a=roux(r,parents)
        else:
            a=round_seven(r,parents)
        raw=render(a)
        if digest(raw)!=r['sha256']:
            raise ValueError('Rebuilt witness hash differs')
        output.write_bytes(raw)
