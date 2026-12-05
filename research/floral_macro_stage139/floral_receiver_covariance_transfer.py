#!/usr/bin/env python3
"""Plant-side counterpart of FD's macro host covariance model."""
import argparse,json,sys,collections
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np,pandas as pd
from scipy.stats import rankdata
BASE_DIR=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE_DIR/"floral_macro_stage132"))
from external_host_pool import load,digest,wcvp_regions,WCVP_SHA
sys.path.insert(0,str(BASE_DIR/"floral_macro_stage125"))
from global_portfolios import read,num,species
from reciprocal_covariance_core import (BASE,SOURCES,download,scope,components,prepare_network,build,panel,self_test)
def run(archive,wcvp,archives,out):
    r=BASE_DIR.parent/"results/20261203_regional_lineage_shock"
    verified=json.loads((r/"matched_geographic_backup_verified_job_log.json").read_text())["result"]
    prev=json.loads((r/"geographic_turnover_verified_job_log.json").read_text())["result"]["panels"]["NHM_tube"]
    e,t=load(archive);assert digest(wcvp)==WCVP_SHA
    native,audit=wcvp_regions(wcvp,set(t.plant));assert audit==verified["source_audit"]
    q=t.loc[t.panel.eq("NHM_tube")].copy()
    assert len(q)==10685 and q.plant.is_unique
    d=read(archives,14313209081);d["species"]=d.taxon.map(species);d=d.dropna(subset=["species"]).copy()
    assert not d.species.duplicated().any()
    d["lo"]=d["corolla tube min. length [cm]"].map(num)
    d["hi"]=d["corolla tube max. length [cm]"].map(num)
    d=d[d.lo.notna()&d.hi.notna()&d.lo.le(d.hi)].copy();assert len(d)==11252
    cuts=np.unique(np.quantile(d.hi,[.25,.5,.75]));assert len(cuts)==3
    d["state_label"]=np.digitize(d.hi,cuts).astype(str)
    j=q.merge(d[["species","state_label","hi"]],left_on="plant",right_on="species",suffixes=("_prior","_original"),validate="1:1")
    assert len(j)==len(q) and j.state_label_prior.astype(str).eq(j.state_label_original).all()
    trait=dict(zip(d.species.str.casefold(),(rankdata(d.hi,method="average")-.5)/len(d)))
    assert len(trait)==11252
    st=set(q.plant);pools={r:z&st for r,z in native.items() if len(z&st)>=20}
    assert len(pools)==prev["native_regions"]==318
    carrier=sorted(set().union(*pools.values()))
    assert len({s.casefold() for s in carrier})==len(carrier)
    names=[s.casefold() for s in carrier]
    fm=dict(zip(q.plant,q.family))
    mat=np.array([[s in z for s in carrier] for r,z in sorted(pools.items())],bool)
    geo=(names,np.array([trait[s] for s in names]),np.array([s.split()[0] for s in names]),np.array([str(fm[s]).casefold() for s in carrier]),mat)
    with TemporaryDirectory() as tdir:
        w=Path(tdir);pins={f:download(BASE+f,w/f,h,5_000_000,b) for f,(h,b) in SOURCES.items()}
        raw=pd.read_csv(w/"Interaction_data.csv.gz",dtype=str,encoding_errors="replace",low_memory=False)
        md=pd.read_csv(w/"Metadata.csv",dtype=str)
    assert len(raw)==623476
    keys,sa=scope(md);mp,ma=components(md)
    val,va=prepare_network(raw,md,eligible_study_year=keys);dis,da=prepare_network(raw,md)
    assert set(val.Study_id).isdisjoint(set(dis.Study_id))
    disc={mp[s] for s in sa["discovery_study_ids"]}
    result={"source_audit":audit,"numeric_tubes":len(d),"original_state_replay":len(j),
        "native_regions":len(pools),"native_carrier_species":len(names),
        "network_source_pins":pins,"original_network_rows":len(raw),
        "same_network_source_as_FD":True,"same_comparison_units_or_independent_replication":False,
        "source_scope":{"validation_studies":int(val.Study_id.nunique()),"discovery_studies":int(dis.Study_id.nunique()),"provenance_components":ma["components"]},
        "panels":{},"no_actual_flowering_availability_or_effective_pollination_claim":True,"raw_rows_exported":False}
    for label,net,allowed in [("validation",val,None),("validation_excluding_discovery_linked",val,{s for s in set(val.Study_id) if mp[s] not in disc}),("discovery",dis,None)]:
        c0,f0,s0=build(net,trait,geo,mp,allowed,False);c1,f1,s1=build(net,trait,geo,mp,allowed,True)
        assert s1["cells"]<=s0["cells"] and s1["pair_rows"]<=s0["pair_rows"]
        result["panels"][label]={"broad_frame":panel(c0,f0,s0,False),"common_background_frame":panel(c1,f1,s1,True)}
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("AG_FLORAL_RECEIVER_COVARIANCE_RESULT",json.dumps(result,allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("archive","wcvp","archives","out"):p.add_argument("--"+k,type=Path)
    p.add_argument("--self-test",action="store_true");a=p.parse_args();self_test()
    if not a.self_test:run(a.archive,a.wcvp,a.archives,a.out)
