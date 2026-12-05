#!/usr/bin/env python3
"""Pinned original North American sources: exact direct-link geometry, not an effect fit.

Published-study labels are not independent provenance groups. No fitted effects,
date imputation, taxonomic guess, or post-result support relaxation.
"""
import argparse,collections,itertools,json,re,calendar
from pathlib import Path
import numpy as np
import pandas as pd
from original_american_network_intake import SPECS,source,unzip,txt
from schwarz_temporal_source_intake import sha,csv_table,plant_names,literal_names,BASE_DIR
from reciprocal_covariance_core import BEE,MIN_WINDOWS,MIN_CARRIERS,MIN_GROUPS,MIN_PLANTS,MIN_GENERA,MIN_CELLS,MIN_PAIRS
ROOT=BASE_DIR.parent
RECEIPT=ROOT/"results/20261203_regional_lineage_shock/original_american_network_intake_verified_job_log.json"
PLACEHOLDER={"na","nan","none","null","unknown","unidentified","not identified","sp","spp","cf","aff","indet","morphospecies","species","mixed","other","nr","missing"}
def clean(v):
    a=str(v).strip()
    return "" if a.casefold() in PLACEHOLDER else a
def scientific(gen,sp):
    # Join explicitly supplied genus and one epithet, or retain a full
    # literal binomial only if its genus agrees. Never expand codes.
    g=clean(gen).casefold();s=clean(sp).casefold()
    if not re.fullmatch("[a-z][a-z-]+",g):return None
    s=" ".join(s.replace("_"," ").split())
    if re.fullmatch("[a-z][a-z-]+",s):s=g+" "+s
    m=re.fullmatch(r"([a-z][a-z-]+) ([a-z][a-z-]+)",s)
    if not m or m[1]!=g or m[2] in PLACEHOLDER:return None
    return s
def joined(g,s):
    return pd.Series([scientific(x,y) for x,y in zip(g,s)],index=g.index,dtype=object)
def unique_id(s):
    v=s.map(clean);return v.ne("")&~v.duplicated(keep=False)
def counts(s):
    return {str(k):int(v) for k,v in s.value_counts(dropna=False).items()}
def family_filter(q):
    fam=q.family.str.casefold().str.strip()
    good=q.b.notna()&fam.isin(BEE)
    n=q.loc[good,["b","family"]].copy()
    # Flag any contradictory reported family for retained species across
    # ALL family entries, including non-bee entries.
    f=q.loc[q.b.notna()&q.family.map(clean).ne(""),["b","family"]].copy()
    f["family"]=f.family.str.strip().str.casefold()
    bad=set(f.groupby("b").family.nunique().loc[lambda v:v>1].index)
    return good&~q.b.isin(bad),len(bad)
def source_pinned(label,pin):
    d,rec=source(SPECS[label])
    assert d is not None and rec["version_id"]==pin["source"]["version_id"]
    assert rec["publisher_member_sha256"]==pin["source"]["publisher_member_sha256"]
    if label=="roswell":d=unzip(d["Roswell_etal_2019_PLoSOne_Data.zip"])
    assert {k:sha(v) for k,v in d.items()}=={z["file"]:z["sha256"] for z in pin["inner_file_inventory"]}
    return d,{"version_id":rec["version_id"],"publisher_member_sha256":rec["publisher_member_sha256"],"original_members_replayed":True}
def readiness(x,cell_cols,window_cols,min_days=None):
    """Fixed role-transposed support, before WCVP and methods admission.

    x has one verified literal plant/bee link per admitted specimen.
    Counts are scoped to observed focal-receiver windows, not true absence.
    """
    rosters=collections.defaultdict(dict);backgrounds={};eligible=0
    k0=cell_cols+window_cols
    for keys,q in x.groupby(k0,sort=True,dropna=False):
        if not isinstance(keys,tuple):keys=(keys,)
        if min_days is not None and q["date"].nunique()<min_days:continue
        e=q[["p","b"]].drop_duplicates()
        if e.p.nunique()<5 or e.b.nunique()<5:continue
        cell=keys[:len(cell_cols)];win=keys[len(cell_cols):]
        eligible+=1
        backgrounds[(cell,win)]=e.groupby("p").b.agg(frozenset).to_dict()
        for b,g in e.groupby("b",sort=True):
            rosters[(cell,b)][win]=set(g.p)
    panels={}
    for use_bg in (False,True):
        cells=0;plants=set();bees=set();studies=set();pairs=set();by=collections.defaultdict(lambda:{"cells":0,"bees":set(),"plants":set(),"pairs":set()})
        for (cell,b),wins in sorted(rosters.items()):
            n=len(wins)
            if n<MIN_WINDOWS:continue
            count=collections.Counter(p for a in wins.values() for p in a)
            keep=sorted(p for p,k in count.items() if 2<=k<n)
            if use_bg:
                keep=[p for p in keep if 0<sum(bool(backgrounds[(cell,k)].get(p,frozenset())-{b}) for k in wins)<n]
            if len(keep)<MIN_CARRIERS:continue
            cells+=1;plants.update(keep);bees.add(b);studies.add(cell[0])
            ps=set(itertools.combinations(keep,2));pairs.update(ps)
            z=by[cell[0]];z["cells"]+=1;z["bees"].add(b);z["plants"].update(keep);z["pairs"].update(ps)
        out={"cells":cells,"study_labels":len(studies),"bee_species":len(bees),"plant_species":len(plants),
          "plant_genera":len({p.split()[0] for p in plants}),"distinct_pairs":len(pairs),
          "support_by_study":{s:{k:(v if isinstance(v,int) else len(v)) for k,v in z.items()} for s,z in sorted(by.items())}}
        out["necessary_count_gate"]=bool(out["study_labels"]>=MIN_GROUPS and out["bee_species"]>=MIN_PLANTS and out["plant_genera"]>=MIN_GENERA and out["cells"]>=MIN_CELLS and out["distinct_pairs"]>=MIN_PAIRS)
        panels["common_background" if use_bg else "broad"]=out
    return {"eligible_windows":eligible,"panels":panels,
       "study_labels_not_certified_independent_components":True}
def common_counts(x,valid,tubes):
    family_ok,conflicts=family_filter(x)
    good=valid&family_ok&x.p.notna()
    keep=good&x.p.isin(tubes)
    z=x.loc[keep].copy()
    out={"literal_plant_rows":int(x.p.notna().sum()),"literal_bee_rows":int(x.b.notna().sum()),
         "exact_family_bee_rows":int(family_ok.sum()),"conflicting_species_family_labels":conflicts,
         "valid_direct_name_and_key_rows":int(good.sum()),"tube_join_rows":len(z),
         "tube_plant_species":int(z.p.nunique()),"bee_species":int(z.b.nunique())}
    return z,out
def roswell(d,tubes):
    q,enc=csv_table(d["2016_male_bee_dataset.csv"])
    assert len(q)==20441
    # Source paper explicitly defines a directly captured forager and
    # six meadows/five sampling rounds. We inventory the released flags,
    # not silently identify the exact 18,698 original specimens.
    x=pd.DataFrame(index=q.index)
    x["study"]="Roswell2019";x["site"]=q.site.map(clean)
    x["round"]=pd.to_numeric(q.sampling_round,errors="coerce")
    x["day"]=q.sday.map(clean);x["date"]=x.day
    x["p"]=joined(q.plant_genus,q.plant_species)
    x["b"]=joined(q.bee_genus,q.bee_species)
    full=literal_names(q.bee)
    gen_agrees=full.str.split().str[0].eq(q.bee_genus.str.casefold().str.strip())
    # Do not choose name field by trait or effect. Complete scientific
    # bee column is primary; split columns audit conflicts only.
    conflict=full.notna()&x.b.notna()&full.ne(x.b)
    x["b"]=full.where(gen_agrees&~conflict)
    x["family"]=q.bee_family
    uid=unique_id(q.uniqueID)
    valid=uid&x.site.ne("")&x["round"].notna()&x.day.ne("")
    z,flow=common_counts(x,valid,tubes)
    flow.update(original_rows=len(q),unique_nonempty_specimen_ID_rows=int(uid.sum()),full_split_bee_name_conflicts=int(conflict.sum()),
       literal_site_round_keys=int(x[["site","round"]].drop_duplicates().shape[0]),
       keep_flag_counts=counts(q.keep),det_flag_category_count=int(q.det.nunique()))
    readme=txt(d["Roswell_etal_2019_PLoSOne_README.txt"])
    defs=[l.strip()[:300] for l in readme.splitlines() if "@" not in l and re.search(r"\b(keep|det|uniqueID|plant_species|plant_genus|sampling_round|sday|site|bee_species|bee_genus|plant_code)\b",l,re.I)][:80]
    rlines=[]
    for k in ("GLMM_sex.R","MH_null.R","MH_null-2.R"):
        lines=[l.strip()[:300] for l in txt(d[k]).splitlines() if re.search(r"\b(keep|det|sampling_round|uniqueID)\b",l)][:40]
        rlines.append({"source":k,"admission_code_lines":lines})
    # Three predeclared candidate geometries; no raw labels/coordinates.
    # The broad all-literal counts need not reproduce the published cohort.
    # A label-based round screen is not a new inferential test.
    # Exact original GLMM admission expression, applied BEFORE the
    # strict taxonomy and specimen screen. This is source-code replay,
    # not an invented exclusion to hit an article total.
    paper_mask=q.bee_sex.isin(["M","F"])&q.keep.eq("Y")&q.site.ne("Featherbed")&q.bee_species.ne("sp")&q.plant_code.ne("NECTARY")
    original=q.loc[paper_mask]
    flow["original_GLMM_filter_rows"]=len(original)
    flow["original_GLMM_filter_sites"]=int(original.site.nunique())
    flow["original_GLMM_filter_rounds"]=int(original.sampling_round.nunique())
    flow["original_GLMM_filter_bee_labels"]=int(original.bee.nunique())
    flow["original_GLMM_filter_plant_codes"]=int(original.plant_code.nunique())
    flow["matches_reported_18698_and_six_sites_five_rounds"]=bool(len(original)==18698 and original.site.nunique()==6 and original.sampling_round.nunique()==5)
    paper=z.loc[paper_mask.loc[z.index]].copy()
    paper_dates=pd.to_datetime(q.sday,format="%Y-%m-%d",errors="coerce")
    paper=paper.loc[paper_dates.loc[paper.index].notna()&paper["round"].between(1,5)]
    positive_flag=q.keep.str.strip().str.casefold().isin({"true","t","1","yes","y"})
    original_candidate=z.loc[positive_flag.loc[z.index]&z["round"].between(1,5)].copy()
    return {"encoding":enc,"flow":flow,"documentation":defs,"original_code_excerpt":rlines,
      "all_literal_unique_specimens":{"spatial":readiness(z,["study"],["site","round"]),
          "temporal":readiness(z,["study","site"],["round"])},
      "positive_keep_flag_round1to5_candidate":{"rows":len(original_candidate),"sites":int(original_candidate.site.nunique()),
          "spatial":readiness(original_candidate,["study"],["site","round"]),
          "temporal":readiness(original_candidate,["study","site"],["round"])},
      "original_GLMM_filter_strict_link_candidate":{"rows":len(paper),"sites":int(paper.site.nunique()),
          "site_round_frame":readiness(paper,["study"],["site","round"]),
          "temporal":readiness(paper,["study","site"],["round"])},
      "spatial_frame_is_site_round_not_annual_site":True,
      "single_study_not_macro_replication":True,"original_18698_specimen_cohort_not_yet_certified":True}
def guzman(d,tubes):
    q,enc=csv_table(d["main_pollinator_plant.csv"])
    assert len(q)==67954
    x=pd.DataFrame(index=q.index)
    x["study"]=q.study.map(clean);x["site"]=q.location_name.map(clean)
    # Decode only literal numeric or standard English calendar month
    # names/abbreviations. Never infer a missing day or year.
    y=pd.to_numeric(q.year_collected,errors="coerce")
    m0=pd.to_numeric(q.month_collected,errors="coerce")
    monmap={v.casefold():i for i in range(1,13) for v in (calendar.month_name[i],calendar.month_abbr[i])}
    m=m0.fillna(q.month_collected.str.strip().str.casefold().map(monmap))
    day=pd.to_numeric(q.day_collected,errors="coerce")
    # Require integer components in the published year interval.
    yok=y.between(2005,2017)&y.mod(1).eq(0)
    mok=m.between(1,12)&m.mod(1).eq(0)
    dok=day.between(1,31)&day.mod(1).eq(0)
    x["date"]=pd.to_datetime(pd.DataFrame({"year":y.where(yok),"month":m.where(mok),"day":day.where(dok)}),errors="coerce")
    date_audit={"integer_year_in_published_interval":int(yok.sum()),"numeric_month_rows":int(m0.notna().sum()),
       "standard_month_names_resolved":int((m0.isna()&m.notna()).sum()),"valid_month_rows":int(mok.sum()),
       "integer_day_rows":int(dok.sum()),"month_field_categories":counts(q.month_collected) if q.month_collected.nunique()<=30 else None,
       "all_components_valid_before_calendar_check":int((yok&mok&dok).sum())}
    x["year"]=x.date.dt.year;x["fortnight"]=((x.date.dt.dayofyear-1)//14)
    x["p"]=literal_names(q.plant_species);x["b"]=joined(q.pollinator_genus,q.pollinator_species)
    x["family"]=q.pollinator_family
    net=q.collection_method.str.strip().str.casefold().eq("net")
    uid=unique_id(q.catalog_number)
    # Site name is explicitly described as unique; quarantine contradictory
    # location coordinates within a study/site across all records.
    coord=pd.DataFrame({"study":x.study,"site":x.site,"lat":pd.to_numeric(q.latitude,errors="coerce"),"lon":pd.to_numeric(q.longitude,errors="coerce")})
    finite=coord.lat.between(-90,90)&coord.lon.between(-180,180)
    nc=coord.loc[finite].drop_duplicates().groupby(["study","site"]).size()
    bad=set(nc[nc>1].index)
    site_ok=pd.Series([(s,t) not in bad for s,t in zip(x.study,x.site)],index=x.index)
    valid=net&uid&x.study.ne("")&x.site.ne("")&x.date.notna()&finite&site_ok
    z,flow=common_counts(x,valid,tubes)
    flow.update(original_rows=len(q),net_rows=int(net.sum()),non_net_rows=int((~net).sum()),
        unique_nonempty_catalog_rows=int(uid.sum()),valid_dates=int(x.date.notna().sum()),
        conflicted_site_coordinate_keys=len(bad),direct_valid_key_rows=int(valid.sum()),date_field_audit=date_audit)
    # Count the method and study scope; not a certified protocol map.
    # Published direct-netting studies include noncomparable designs;
    # no mixed-method interpretation or pooling into an effect model.
    per={}
    for s,g in x.loc[net&x.study.ne("")].groupby("study",sort=True):
        v=z.loc[z.study.eq(s)]
        per[s]={"net_rows":len(g),"sites":int(g.site.nunique()),"literal_plant_names":int(g.p.nunique()),
            "tube_join_rows":len(v),"tube_plants":int(v.p.nunique()),"tube_bees":int(v.b.nunique())}
    return {"encoding":enc,"flow":flow,"by_study":per,
       "annual_site_year":readiness(z,["study"],["site","year"]),
       "within_site_year_fortnight":readiness(z,["study","site","year"],["fortnight"],min_days=2),
       "original_method_mapping_not_certified":True,"no_flower_availability_or_effort_claim":True}
def self_test():
    assert scientific("Bombus","terrestris")=="bombus terrestris"
    assert scientific("Bombus","Bombus terrestris")=="bombus terrestris"
    assert scientific("Bombus","Apis mellifera") is None
    assert scientific("Bombus","sp") is None and scientific("Bombus","cf terrestris") is None
    a=pd.Series(["NA","x","x","y"]);assert unique_id(a).tolist()==[False,False,False,True]
    mm={v.casefold():i for i in range(1,13) for v in (calendar.month_name[i],calendar.month_abbr[i])}
    assert mm["june"]==6 and mm["jun"]==6 and "unknown" not in mm
    print("AG_AMERICAN_DIRECT_LINK_SUPPORT_SELF_TEST_PASS",flush=True)
def run(archives,out):
    pin=json.loads(RECEIPT.read_text())["result"]["sources"]
    tubes=plant_names(archives);assert len(tubes)==11252
    ans={"scope":"source-pinned direct-link support counts, no fitted effect",
       "numeric_tube_species":len(tubes),"sources":{},"raw_rows_exported":False}
    for label,fn in (("roswell",roswell),("guzman",guzman)):
        try:
            d,source=source_pinned(label,pin[label])
            ans["sources"][label]={"source":source,"status":"counted","support":fn(d,tubes)}
        except Exception as e:
            ans["sources"][label]={"status":"source_or_schema_failure","error_type":type(e).__name__,"detail":str(e)[:300]}
        print("DIRECT_LINK_SOURCE_STATUS",label,ans["sources"][label]["status"],flush=True)
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(ans,indent=2,allow_nan=False)+"\n")
    print("AG_AMERICAN_DIRECT_LINK_SUPPORT_RESULT",json.dumps(ans,allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--archives",type=Path);p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args();self_test()
    if not a.self_test:run(a.archives,a.out)
