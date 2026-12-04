#!/usr/bin/env python3
import argparse,collections,csv,hashlib,io,json,sys,zipfile
from pathlib import Path
import numpy as np
from scipy.stats import rankdata
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/"floral_macro_stage132"))
from external_host_pool import load,digest,wcvp_regions,WCVP_SHA,direct_edges
sys.path.insert(0,str(BASE/"floral_macro_stage125"))
from global_portfolios import read,num,species
from exact_geographic_turnover import fixed_pairs
from pair_marginal_covariance import range_counts
from receiver_backup_core import pair,summarize,self_test
sys.path.insert(0,str(BASE/'floral_literature_macro_stage68'))
from nhm_original_text_trait_coverage import download,extract

def verify_original_nhm(archives):
    raw=download('combined.csv');rows,summary=extract(raw,'combined.csv')
    assert len(rows)==59369 and summary['duplicated_literal_taxon_labels']==0
    buf=io.StringIO(newline='');w=csv.DictWriter(buf,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    regenerated=buf.getvalue().encode('utf-8')
    archive=archives/'github-actions-artifact-14313209081.zip'
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=='efa944763aa5971f7642f063295436119c9cafae204325922e9979f3214d1d85'
    with zipfile.ZipFile(archive) as z:
        old=z.read('combined/original_NHM_text_traits_compact.csv')
    assert regenerated==old,'original compact extraction byte mismatch'
    return {'source':summary,'compact_sha256':hashlib.sha256(old).hexdigest(),'compact_exact_byte_replay':True,'dataset_doi':'10.5519/p3dm31kc','public_portal_license':'Creative Commons Attribution (version not specified in portal)','raw_data_exported':False}

def run(archive,wcvp,archives,out):
    prev=json.loads((BASE.parent/"results/20261203_regional_lineage_shock/geographic_turnover_verified_job_log.json").read_text())["result"]["panels"]["NHM_tube"]
    verified=json.loads((BASE.parent/"results/20261203_regional_lineage_shock/matched_geographic_backup_verified_job_log.json").read_text())["result"]
    e,t=load(archive);assert digest(wcvp)==WCVP_SHA
    native,audit=wcvp_regions(wcvp,set(t.plant));assert audit==verified["source_audit"]
    q=t[t.panel.eq("NHM_tube")];st=dict(zip(q.plant,q.state));ge={s:s.split()[0] for s in st}
    nhm=verify_original_nhm(archives)
    d=read(archives,14313209081);d["species"]=d.taxon.map(species);d=d.dropna(subset=["species"]).copy()
    assert not d.species.duplicated().any()
    d["lo"]=d["corolla tube min. length [cm]"].map(num);d["hi"]=d["corolla tube max. length [cm]"].map(num)
    d=d[d.lo.notna()&d.hi.notna()&d.lo.le(d.hi)].copy();assert len(d)==11252
    cuts=np.unique(np.quantile(d.hi,[.25,.5,.75]));assert len(cuts)==3
    d["state_label"]=np.digitize(d.hi,cuts).astype(str)
    q0=q.merge(d[["species","state_label","hi"]],left_on="plant",right_on="species",suffixes=("_prior","_original"),validate="1:1")
    assert len(q0)==len(q) and q0.state_label_prior.astype(str).eq(q0.state_label_original).all()
    tr=dict(zip(d.species,(rankdata(d.hi,method="average")-.5)/len(d)))
    pools={r:z&set(st) for r,z in native.items() if len(z&set(st))>=20};assert len(pools)==prev["native_regions"]
    counts=range_counts(native)
    ps,flow=fixed_pairs(pools);assert flow==prev["eligible_focal_donor_counts"]
    assert sum(map(len,ps.values()))==prev["primary_native"]["pairs"]
    selected={x:[y for y in ys if min(len(pools[x]-pools[y]),len(pools[y]-pools[x]))>=5] for x,ys in ps.items()}
    assert sum(map(len,selected.values()))==verified["primary_native"]["parent_pairs"]==3747
    direct=e[e.direct&e.source.ne("")][["region","bee","source","plant"]].drop_duplicates()
    all_visits=collections.defaultdict(lambda:collections.defaultdict(dict))
    visits=collections.defaultdict(lambda:collections.defaultdict(dict))
    for (r,bee,src),g in direct.groupby(["region","bee","source"],sort=True):
        p=set(g.plant);all_visits[r][bee][src]=p
        q=p&set(st)
        if q:visits[r][bee][src]=q
    result={"nhm_original_replay":nhm,"numeric_tube_species":len(d),"original_state_replay":len(q0),
        "source_audit":audit,"parent_pairs":3747,"direct_checkpoint_unique_source_links":len(direct),
        "panels":{},"no_effective_pollination_or_true_absence_claim":True}
    for mode in ("all_source_labels","disjoint_source_labels"):
        rows=[]
        for x,ys in selected.items():
            for y in ys:
                rows.append((x,y,pair(x,y,pools[x],pools[y],visits,all_visits,tr,ge,counts,mode)))
        result["panels"][mode]=summarize(rows)
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("AG_RECEIVER_LINK_BACKUP_RESULT",json.dumps(result,allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("archive","wcvp","archives","out"):p.add_argument("--"+k,type=Path)
    p.add_argument("--self-test",action="store_true");a=p.parse_args();self_test()
    if not a.self_test:run(a.archive,a.wcvp,a.archives,a.out)
