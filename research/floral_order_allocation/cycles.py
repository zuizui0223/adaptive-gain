#!/usr/bin/env python3
"""All simple alternating cycles within observed target support; exact fixed spectrum."""
import argparse,collections,hashlib,itertools,json,zipfile
from pathlib import Path
import numpy as np,pandas as pd
from diversity import score,SHA,EPS
def cycles(hs,ts,z,m):
    for hh in itertools.combinations(hs,m):
      for tail in itertools.permutations(hh[1:]):
        h=(hh[0],)+tail
        for t in itertools.permutations(ts,m):
          if t[0]>t[-1]:continue
          keys=tuple(k for i in range(m) for k in ((h[i],t[i]),(h[(i+1)%m],t[i])))
          if all(k in z for k in keys):yield keys
def run(source,out):
    assert hashlib.sha256(source.read_bytes()).hexdigest()==SHA
    with zipfile.ZipFile(source) as z:d=pd.read_csv(z.open('stage153_genus_predictions.csv'))
    assert len(d)==1225 and d.region.nunique()==81 and d.n_target.sum()==5110
    rows=[];audit=[]
    for r,g in d.groupby('region',sort=True):
        n=int(g.N_c.iloc[0]);vtotal=int(g.n_target.sum());nt=len(g)
        z={(int(x.hue),int(x.tube)):(int(x.joint_count_c),int(x.hue_count_c),int(x.tube_count_c),int(x.n_target)) for x in g.itertuples()}
        for x in g.itertuples():assert np.allclose(score(n,int(x.hue_count_c),int(x.tube_count_c),int(x.joint_count_c)),[abs(x.hue_first_c-x.tube_first_c)/2,x.oracle_fixed_order_c,x.all_two_c,x.structural_ceiling_c],atol=EPS,rtol=0)
        for m in (2,3,4):
            cnt=0;valid=0;strictcnt=0;sign=np.tile([1,-1],m)
            for keys in cycles(sorted(g.hue.unique()),sorted(g.tube.unique()),z,m):
                cnt+=1;j,a,b,v=np.array([z[k] for k in keys],int).T
                dot=int(sign@j)
                if dot==0 or dot%m:continue
                shift=-dot//m;jj=j+shift*sign
                if sorted(jj)!=sorted(j):continue
                assert np.all(jj>=np.maximum(0,a+b-n)) and np.all(jj<=np.minimum(a,b))
                for axis in (0,1):
                    sums=collections.Counter()
                    for k,delta in zip(keys,jj-j):sums[k[axis]]+=int(delta)
                    assert all(t==0 for t in sums.values())
                strict=all(v[j==u].sum()==v[jj==u].sum() for u in set(j))
                dd=np.stack([score(n,int(A),int(B),int(J2))-score(n,int(A),int(B),int(J1)) for A,B,J1,J2 in zip(a,b,j,jj)])
                c=dd.sum(0)/nt;s=v@dd/vtotal
                assert max(abs(c[2:]))<EPS
                if strict:assert max(abs(s[2:]))<EPS
                valid+=1;strictcnt+=strict
                row=dict(region=r,block=g.block.iloc[0],cycle_length=2*m,keys=';'.join(f'{a},{b}' for a,b in keys),shift=shift,before='|'.join(map(str,j)),after='|'.join(map(str,jj)),strict_species_weighted_spectrum=bool(strict))
                for mode,val in [('class',c),('species',s)]:
                    for k,x in zip(['headroom','oracle','always_both','ceiling'],val):row[mode+'_'+k]=float(x)
                rows.append(row)
            audit.append(dict(region=r,cycle_length=2*m,cycles=cnt,valid=valid,strict=strictcnt))
    m=pd.DataFrame(rows);a=pd.DataFrame(audit)
    def summarize(x):
        z={'moves':len(x),'regions':int(x.region.nunique()),'blocks':int(x.block.nunique())}
        for mode in ['class','species']:
            k=mode+'_headroom';v=x[k].abs();g=x.assign(ab=v).groupby('region').ab.mean()
            z[mode]={'nonzero':int((v>EPS).sum()),'regions_nonzero':int((g>EPS).sum()),'mean_absolute_eligible_region':float(g.mean()) if len(g) else None,'max_absolute':float(v.max()) if len(v) else None,'max_absolute_always_both':float(x[mode+'_always_both'].abs().max()) if len(x) else None}
        return z
    r={'source_sha256':SHA,'cycle_counts':{str(k):int(v) for k,v in a.groupby('cycle_length').cycles.sum().items()},'results':{}}
    for name,x in [('4',m[m.cycle_length.eq(4)]),('6',m[m.cycle_length.eq(6)]),('8',m[m.cycle_length.eq(8)]),('all',m),('longer',m[m.cycle_length.gt(4)])]:
        r['results'][name]={'all':summarize(x),'strict':summarize(x[x.strict_species_weighted_spectrum])}
    assert r['results']['4']['all']['moves']==114 and r['results']['4']['strict']['moves']==6
    assert r['results']['4']['all']['class']['nonzero']==77
    r.update(complete_for_single_simple_cycles_on_observed_target_cells=True,no_uniform_null_or_independent_replicates=True,no_empirical_cognition_claim=True)
    out.mkdir(parents=True,exist_ok=True);m.to_csv(out/'cycles.csv',index=False);a.to_csv(out/'coverage.csv',index=False);(out/'results.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n');return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path);a=p.parse_args();print(json.dumps(run(a.source,a.out),indent=2,allow_nan=False))
