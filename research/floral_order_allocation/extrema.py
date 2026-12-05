#!/usr/bin/env python3
"""Fixed full spectrum and target-weighted spectrum: optimize all observed target cells."""
import argparse,hashlib,json,zipfile
from pathlib import Path
import numpy as np,pandas as pd
from scipy.optimize import milp,Bounds,LinearConstraint
from diversity import score,SHA,EPS
def solve(g,mode,strict):
    n=int(g.N_c.iloc[0]);h=g.hue.to_numpy(int);t=g.tube.to_numpy(int);j=g.joint_count_c.to_numpy(int);a=g.hue_count_c.to_numpy(int);b=g.tube_count_c.to_numpy(int);w=g.n_target.to_numpy(int);v=w/w.sum() if mode=='species' else np.ones(len(g))/len(g)
    vals=sorted(set(j));idx=[(i,int(k)) for i in range(len(j)) for k in vals if max(0,a[i]+b[i]-n)<=k<=min(a[i],b[i])]
    constraints=[];rhs=[]
    def add(coeff,r):constraints.append(coeff);rhs.append(r)
    for i in range(len(j)):add([int(i==q) for q,k in idx],1)
    for x in set(h):add([k*int(h[q]==x) for q,k in idx],j[h==x].sum())
    for x in set(t):add([k*int(t[q]==x) for q,k in idx],j[t==x].sum())
    for k in vals:
        add([int(x==k) for q,x in idx],int((j==k).sum()))
        if strict:add([int(x==k)*w[q] for q,x in idx],w[j==k].sum())
    A=np.asarray(constraints,float);rhs=np.array(rhs,float);c=np.array([v[i]*score(n,int(a[i]),int(b[i]),k)[0] for i,k in idx]);orig=np.array([int(j[i]==k) for i,k in idx]);assert np.array_equal(A@orig,rhs)
    base=float(c@orig);res={}
    for label,sign in [('min',1),('max',-1)]:
        z=milp(sign*c*1e5,integrality=np.ones(len(idx)),bounds=Bounds(0,1),constraints=LinearConstraint(A,rhs,rhs),options={'time_limit':1.5,'mip_rel_gap':0.0})
        val=base;assignment=j.copy();feasible=False
        if z.x is not None:
            x=np.rint(z.x).astype(int)
            if np.all((x>=0)&(x<=1)) and np.array_equal(A@x,rhs):
                feasible=True;new=np.array([k for (i,k),q in zip(idx,x) if q]);assert len(new)==len(j)
                zscore=float(c@x)
                if sign*(zscore-base)<0:val=zscore;assignment=new
        assert sorted(j)==sorted(assignment)
        assert all(j[h==x].sum()==assignment[h==x].sum() for x in set(h)) and all(j[t==x].sum()==assignment[t==x].sum() for x in set(t))
        if strict:assert all(w[j==k].sum()==w[assignment==k].sum() for k in vals)
        old=np.stack([score(n,int(A),int(B),int(J)) for A,B,J in zip(a,b,j)]);new=np.stack([score(n,int(A),int(B),int(J)) for A,B,J in zip(a,b,assignment)])
        delta=v@(new-old);assert abs(delta[0]-(val-base))<EPS
        if strict or mode=='class':assert max(abs(delta[2:]))<EPS
        bound=getattr(z,'mip_dual_bound',None);bound=float(sign*bound/1e5) if bound is not None and np.isfinite(bound) else None
        res[label]=dict(value=val,delta=float(val-base),status=int(z.status),optimal=bool(z.status==0 and feasible),dual_bound=bound,changed_cells=int((j!=assignment).sum()),oracle_delta=float(delta[1]),always_both_delta=float(delta[2]),ceiling_delta=float(delta[3]),assignment='|'.join(map(str,assignment)))
    return dict(base=base,min=res['min'],max=res['max'],width=res['max']['value']-res['min']['value'],variables=len(idx))
def run(src,out):
    assert hashlib.sha256(src.read_bytes()).hexdigest()==SHA
    with zipfile.ZipFile(src) as z:d=pd.read_csv(z.open('stage153_genus_predictions.csv'))
    assert len(d)==1225 and d.region.nunique()==81 and d.n_target.sum()==5110
    rows=[]
    for region,g in d.groupby('region',sort=True):
        for x in g.itertuples():assert np.allclose(score(int(x.N_c),int(x.hue_count_c),int(x.tube_count_c),int(x.joint_count_c)),[abs(x.hue_first_c-x.tube_first_c)/2,x.oracle_fixed_order_c,x.all_two_c,x.structural_ceiling_c],atol=EPS,rtol=0)
        for mode,strict in [('species',True),('class',False)]:
            r=solve(g,mode,strict);q=dict(region=region,block=g.block.iloc[0],mode=mode,strict=strict,base=r['base'],width=r['width'],variables=r['variables']);q.update({f'{k}_{a}':b for k in ['min','max'] for a,b in r[k].items()});rows.append(q)
    x=pd.DataFrame(rows);res={}
    for k,g in x.groupby('mode'):
        opt=g.min_optimal&g.max_optimal;mov=g.width>EPS
        res[k]=dict(regions=len(g),both_optimal=int(opt.sum()),regions_nonzero=int(mov.sum()),nonzero_blocks=int(g.loc[mov,'block'].nunique()),mean_min=float(g.min_value.mean()),mean_base=float(g.base.mean()),mean_max=float(g.max_value.mean()),mean_width=float(g.width.mean()),mean_width_movable=float(g.loc[mov,'width'].mean()) if mov.any() else 0.,max_width=float(g.width.max()),max_abs_always_both_change=float(g[['min_always_both_delta','max_always_both_delta']].abs().max().max()),max_abs_ceiling_change=float(g[['min_ceiling_delta','max_ceiling_delta']].abs().max().max()),movable_regions=g.loc[mov,'region'].tolist(),min_status_counts={str(a):int(b) for a,b in g.min_status.value_counts().items()},max_status_counts={str(a):int(b) for a,b in g.max_status.value_counts().items()})
    out.mkdir(parents=True,exist_ok=True);x.to_csv(out/'extrema.csv',index=False);r={'source_sha256':SHA,'results':res,'only_observed_target_cells_movable':True,'feasible_witnesses_integer_checked':True,'solver_optimality_numerical_not_symbolic':True,'no_actual_ecological_or_cognitive_claim':True};(out/'extrema.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n');return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path);a=p.parse_args();print(json.dumps(run(a.source,a.out),indent=2,allow_nan=False))
