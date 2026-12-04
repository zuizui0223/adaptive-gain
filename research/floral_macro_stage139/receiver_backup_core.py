"""Receiver-specific, morphology-matched recorded host backup support.

Distinct estimand from native geographic backup. Direct recorded links are not
effort-corrected availability, preference, pollination effectiveness or fitness.
"""
import collections,hashlib
import numpy as np
MAX_TARGET_LINKS=32
MIN_UNITS=5
MIN_DONORS=5
MIN_FOCALS=30
MIN_SOURCE_LABELS=10
KEYS=("native_same","native_other","link_same","link_other",
      "native_gain","link_gain","rank_gap_same","rank_gap_other","matched_strata")
def unit(target,bee,hosts_a,hosts_b,native_a,native_b,trait,genus,breadth):
    # Candidate choice uses recorded host use in A, not candidate links in B.
    # Target outside B's documented native range, receiver recorded in both.
    assert target in hosts_a and target in native_a and target not in native_b
    strata=collections.defaultdict(lambda:[[],[]])
    for s in sorted(hosts_a & native_a):
        if s==target or s not in trait:continue
        gap=abs(trait[s]-trait[target])
        if gap>.10+1e-12:continue
        k=(breadth[s],min(int(np.floor(gap/.025+1e-10)),3))
        strata[k][int(genus[s]!=genus[target])].append(s)
    rows=[]
    for same,other in strata.values():
        if not same or not other:continue
        p=[np.mean([s in native_b for s in z]) for z in (same,other)]
        q=[np.mean([s in hosts_b for s in z]) for z in (same,other)]
        assert all(x<=y+1e-12 for x,y in zip(q,p))
        gaps=[np.mean([abs(trait[s]-trait[target]) for s in z]) for z in (same,other)]
        rows.append(np.r_[p,q,p[1]-p[0],q[1]-q[0],gaps])
    return np.r_[np.mean(rows,axis=0),len(rows)] if rows else None
def pair(a,b,na,nb,visits,all_visits,trait,genus,counts,mode):
    # all_visits maps region->bee->source-label->plant set (all direct
    # checkpoint panels). visits is tube-trait-covered subset.
    va=visits.get(a,{}); vb=visits.get(b,{})
    all_a=all_visits.get(a,{}); all_b=all_visits.get(b,{})
    breadth={s:counts[s]-1-int(s in nb) for s in na}
    assert min(breadth.values(),default=0)>=0
    target_rows=[]
    for bee,sa in va.items():
        allowed=set(all_b.get(bee,{}))
        if mode=="disjoint_source_labels":
            allowed-=set(all_a.get(bee,{}))
        if not allowed:continue
        ha=set().union(*sa.values())
        hb=set().union(*(vb.get(bee,{}).get(k,set()) for k in allowed))
        assert ha<=na and hb<=nb
        for p in sorted(ha-nb):
            target_rows.append((p,bee,ha,hb,allowed))
    target_rows.sort(key=lambda z:hashlib.sha256(f"20261204:receiver:{a}:{b}:{z[0]}:{z[1]}".encode()).digest())
    vals=[];sources=set();bees=set();targets=set()
    for p,bee,ha,hb,allowed in target_rows[:MAX_TARGET_LINKS]:
        v=unit(p,bee,ha,hb,na,nb,trait,genus,breadth)
        if v is not None:
            vals.append(v);sources.update(allowed);bees.add(bee);targets.add(p)
    return {"target_link_candidates":len(target_rows),"sampled":min(len(target_rows),MAX_TARGET_LINKS),
        "matched":len(vals),"v":np.mean(vals,axis=0) if len(vals)>=MIN_UNITS else None,
        "sources":sources,"bees":bees,"targets":targets}
def summarize(rows):
    f=collections.defaultdict(list)
    for a,b,z in rows:
        if z["v"] is not None:f[a].append((b,z))
    keep={a:r for a,r in f.items() if len(r)>=MIN_DONORS}
    kept=[z for r in keep.values() for _,z in r]
    sources=set().union(*(z["sources"] for z in kept));bees=set().union(*(z["bees"] for z in kept));targets=set().union(*(z["targets"] for z in kept))
    out={"parent_pairs":len(rows),"eligible_target_links":sum(z["target_link_candidates"] for _,_,z in rows),
        "sampled_target_links":sum(z["sampled"] for _,_,z in rows),"matched_target_links":sum(z["matched"] for _,_,z in rows),
        "pairs_with_min_units":sum(z["v"] is not None for _,_,z in rows),
        "focal_units":len(keep),"retained_pairs":len(kept),"retained_target_link_rows":sum(z["matched"] for z in kept),
        "distinct_focal_plants":len(targets),"distinct_receivers":len(bees),"distinct_donor_source_labels":len(sources),
        "status":"insufficient_support","source_labels_not_independent_studies":True}
    if len(keep)<MIN_FOCALS or len(sources)<MIN_SOURCE_LABELS:return out
    x=np.array([np.mean([z["v"] for _,z in r],axis=0) for a,r in sorted(keep.items())]);v=x.mean(0)
    out.update(status="descriptive",means=dict(zip(KEYS,map(float,v))))
    for i,k in [(4,"native_gain"),(5,"link_gain")]:
        z=x[:,i];loo=(z.sum()-z)/(len(z)-1)
        out[k+"_positive_focals"]=int((z>1e-12).sum())
        out[k+"_leave_focal_range"]=[float(loo.min()),float(loo.max())]
    return out
def self_test():
    a={"Target a","Target b","Other c"};b={"Target b","Other c"}
    t=dict.fromkeys(a,.5);g={s:s.split()[0] for s in a};k=dict.fromkeys(a,1)
    x=unit("Target a","Bee",a,{"Other c"},a,b,t,g,k)
    assert np.allclose(x[:6],[1,1,0,1,0,1])
    y=unit("Target a","Bee",a,{"Target b"},a,b,t,g,k)
    assert np.allclose(y[:6],[1,1,1,0,0,-1])
    assert unit("Target a","Bee",{"Target a","Other c"},set(),a,b,t,g,k) is None
    allv={"A":{"Bee":{"src":a}},"B":{"Bee":{"src":b}}};v=allv
    z=pair("A","B",a,b,v,allv,t,g,{s:2+int(s in b) for s in a},"disjoint_source_labels")
    assert z["sampled"]==0
    print("RECEIVER_LINK_BACKUP_SELF_TEST_PASS",flush=True)
