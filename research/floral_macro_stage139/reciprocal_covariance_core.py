"""Reciprocal plant-carrier analysis; explicit shared FD model definitions.
Source of numerical and provenance helpers: FD commit 06f027613f398713e081936a5fbf28833a9e07fb.
Copied to preserve exact estimand without a cross-repository runtime dependency.
Only public EuPPollNet records and AG's pinned external floral sources.
"""
import collections,itertools,re,hashlib,urllib.request
import numpy as np
import pandas as pd
BASE="https://raw.githubusercontent.com/joseblanuza/EuPPollNet/v1.3.0/Data/3_Final_data/"
SOURCES={
 "Interaction_data.csv.gz":("cde17692dc66946002e19026433d9db429357d28873a369d884941f71131db61","6e639d4af81feee76eefa6804622f8b901c39feb"),
 "Metadata.csv":("adb396f31e7e7e3257425872b92d56c1051ca05849c6228a39675a71364d4833","f9708e2f2b142ab2437a8be9d16e33aaefdef0ed")}
BEE={"andrenidae","apidae","colletidae","halictidae","megachilidae","melittidae","stenotritidae"}
ORDERS=("hymenoptera","diptera","lepidoptera","coleoptera")
CHANNELS=set(ORDERS)
BEE_F=BEE
SITE=["Latitude","Longitude"]
PLANT="Plant_accepted_name";VISITOR="Pollinator_accepted_name"
REQ=["Study_id","Network_id","Latitude","Longitude","Date","Interaction",PLANT,VISITOR,"Plant_rank","Pollinator_rank","Pollinator_order","Pollinator_family"]
DOI=re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+",re.I)
ORCID=re.compile(r"(?<!\d)\d{4}-\d{4}-\d{4}-\d{3}[\dXx](?!\d)")
ALLOWED={
    "bees","bees, syrphids, conopids, tachinid flies and butterflies",
    "bees and syrphids","hymenoptera, syrphids, bombylids and coleoptera",
    "hymenoptera","bees, syrphids and butterflies",
    "hymenoptera, diptera and lepidoptera","hymenoptera and lpidoptera"
}

def doi_set(values):
    return {m.group(0).casefold().rstrip(".,;") for x in values for m in DOI.finditer(str(x))}

def valid_orcid(x):
    # ISO 7064 MOD 11-2 check digit.
    s=x.replace("-","").upper()
    t=0
    for c in s[:-1]:t=(t+int(c))*2
    v=(12-t%11)%11
    return s[-1]==("X" if v==10 else str(v))

def components(meta):
    # Public provenance identifiers used in-memory, never printed/exported.
    # Connect all publisher studies, including excluded scope studies, to
    # conservatively account for transitive DOI/ORCID links.
    ids=sorted(meta.Study_id.unique());parent={s:s for s in ids};tokens={}
    def root(s):
        while parent[s]!=s:
            parent[s]=parent[parent[s]];s=parent[s]
        return s
    def union(a,b):
        a,b=root(a),root(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    invalid=0;no_orcid=0;no_doi=0;none=0
    for s,g in meta.groupby("Study_id",sort=True):
        ds=doi_set(g.DOI)
        allids={x.upper() for v in g.Orcids.fillna("") for x in ORCID.findall(v)}
        os={x for x in allids if valid_orcid(x)}
        invalid+=len(allids-os)
        no_orcid+=not bool(os);no_doi+=not bool(ds);none+=not (os or ds)
        for tok in sorted({("doi",x) for x in ds}|{("orcid",x) for x in os}):
            if tok in tokens:union(s,tokens[tok])
            else:tokens[tok]=s
    mp={s:root(s) for s in ids}
    # No raw contributor IDs, names, or emails in result.
    sizes=collections.Counter(mp.values())
    return mp,{"all_studies":len(ids),"components":len(sizes),"component_sizes":sorted(sizes.values(),reverse=True),
              "studies_without_valid_orcid":int(no_orcid),"studies_without_doi":int(no_doi),
              "studies_without_either":int(none),"invalid_orcid_study_token_count":invalid}

def scope(meta):
    m=meta.copy()
    m["year"]=pd.to_numeric(m.Year,errors="coerce")
    m["label"]=m.Taxa_recorded.fillna("").str.strip().str.casefold()
    m["broad"]=m.label.map(lambda x:all(k in x for k in ORDERS))
    m["allowed"]=m.label.isin(ALLOWED)
    # Exclude whole study if any metadata row qualified for discovery.
    discovery=set(m.loc[m.broad,"Study_id"])
    do=doi_set(m.loc[m.Study_id.isin(discovery),"DOI"])
    overlap=set()
    for study,g in m.groupby("Study_id"):
        if study not in discovery and doi_set(g.DOI)&do:overlap.add(study)
    # Reject inconsistent or missing metadata in each study-year.
    keys=m.groupby(["Study_id","year"],as_index=False).allowed.all()
    keys=keys.loc[keys.allowed&~keys.Study_id.isin(discovery|overlap),["Study_id","year"]]
    assert not set(keys.Study_id)&(discovery|overlap)
    a=m.merge(keys,on=["Study_id","year"],how="inner")
    # A citation DOI overlap is checked exactly; same projects or source
    # observations may still appear under other DOIs or missing references.
    suffix={s.split("_",1)[-1].casefold() for s in discovery}
    same_suffix={s for s in keys.Study_id.unique() if s.split("_",1)[-1].casefold() in suffix}
    # Same-study-name suffix is a conservative coarse grouping, not authorship.
    audit={"discovery_metadata_studies":len(discovery),"discovery_study_ids":sorted(discovery),
       "exact_doi_overlap_excluded_study_ids":sorted(overlap),
       "validation_candidate_studies":int(keys.Study_id.nunique()),"validation_study_years":len(keys),
       "validation_study_ids":sorted(keys.Study_id.unique()),
       "validation_labels":{str(k):int(v) for k,v in a.label.value_counts().items()},
       "shared_discovery_study_suffix_ids":sorted(same_suffix),
       "excluded_scope_labels":sorted(set(m.loc[~m.broad&~m.allowed,"label"])),
       "limitations":"Study ID/DOI disjointness, not certified independent field observations; scope labels document intended taxa, not complete detection."}
    return keys,audit

def download(url,path,sha,limit,blob=None):
    h=hashlib.sha256(); n=0
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"FD source verification"}),timeout=120) as r,path.open("wb") as f:
        for b in iter(lambda:r.read(1024*1024),b""):
            n+=len(b)
            if n>limit:raise ValueError("source exceeds declared size limit")
            h.update(b);f.write(b)
    if not sha and not blob:raise ValueError("source identity pin missing")
    if sha and h.hexdigest()!=sha:raise ValueError("source SHA256 mismatch: "+path.name)
    if blob:
        raw=path.read_bytes()
        if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=blob:
            raise ValueError("publisher git blob mismatch")
    return {"sha256":h.hexdigest(),"expected_sha256":sha,"bytes":n,"git_blob":blob}

def valid(s):
    return isinstance(s,str) and s.strip().casefold() not in {"","na","nan","none","null","unknown","not recorded"}

def name(s):
    # Exact two-token scientific names only; do not truncate authors,
    # hybrids, infra-specific names, or unidentified taxa into species.
    if not valid(s):return None
    s=" ".join(s.strip().split())
    return s.casefold() if re.fullmatch(r"[A-Z][a-z-]+ [a-z][a-z-]+",s) else None

def binomial(s):
    if not valid(s):return None
    x=" ".join(str(s).replace("_"," ").strip().split())
    return name(x[0].upper()+x[1:]) if x else None

def channel(order,family):
    if order=="hymenoptera":
        return "bee" if family in BEE_F else "other_hymenoptera"
    return order if order in CHANNELS else "other_orders"

def prepare(d,meta,eligible_study_year=None):
    assert set(REQ).issubset(d)
    bad=d[REQ].fillna("").apply(lambda x:x.str.contains("\ufffd",regex=False)).any(axis=1)
    assert bad.mean()<=.01
    d=d.loc[~bad,REQ].copy()
    d["year"]=pd.to_numeric(d.Date.str.extract(r"^(\d{4})-",expand=False),errors="coerce")
    meta=meta.copy()
    meta["year"]=pd.to_numeric(meta.Year,errors="coerce")
    meta["broad"]=meta.Taxa_recorded.fillna("").str.lower().map(lambda v:all(k in v for k in ORDERS))
    ok=meta.groupby(["Study_id","year"]).broad.all().reset_index()
    eligible=ok.loc[ok.broad,["Study_id","year"]] if eligible_study_year is None else eligible_study_year[["Study_id","year"]].drop_duplicates()
    d=d.merge(eligible,on=["Study_id","year"],validate="many_to_one")
    for k in SITE:d[k]=pd.to_numeric(d[k],errors="coerce")
    for k in ["Plant_rank","Pollinator_rank","Pollinator_order","Pollinator_family"]:
        d[k]=d[k].str.strip().str.casefold()
    d=d.loc[d.Latitude.between(-90,90)&d.Longitude.between(-180,180)&
       d.Plant_rank.eq("species")&d.Pollinator_rank.eq("species")&
       d[PLANT].notna()&d[VISITOR].notna()&d.Pollinator_order.notna()&d.Pollinator_family.notna()&
       d.Pollinator_order.ne("")&d.Pollinator_family.ne("")&
       pd.to_numeric(d.Interaction,errors="coerce").gt(0)&d.Network_id.notna()].copy()
    d["channel"]=[channel(a,b) for a,b in zip(d.Pollinator_order,d.Pollinator_family)]
    d["family"]=[a+":"+b for a,b in zip(d.Pollinator_order,d.Pollinator_family)]
    return d

def prepare_network(raw,meta,eligible_study_year=None):
    d=prepare(raw,meta,eligible_study_year=eligible_study_year)
    d["name"]=d[VISITOR].map(binomial)
    # Network and trait-source group/family must agree; no synonym guessing.
    d["family"]=d.Pollinator_family.str.strip().str.casefold()
    d["group"]=np.where(d.family.isin(BEE)&d.Pollinator_order.eq("hymenoptera"),"bee",
                       np.where(d.family.eq("syrphidae")&d.Pollinator_order.eq("diptera"),"hoverfly","other"))
    d=d.loc[d.name.notna()&d.group.ne("other")].copy()
    # Quarantine normalized name collisions across source visitor labels.
    bad=set(d.groupby("name")[VISITOR].nunique().loc[lambda x:x>1].index)
    conflicts=set(d.groupby("name").family.nunique().loc[lambda x:x>1].index)
    return d.loc[~d.name.isin(bad|conflicts)],{"name_collisions":len(bad),"family_conflicts":len(conflicts)}

PRED=("rank_gap","rank_mid","rank_gap_sq","rank_mid_sq","same_genus","same_family",
      "visit_q_min","visit_q_max","visit_q_min_sq","visit_q_max_sq","visit_q_product",
      "geo_q_min","geo_q_max","geo_q_min_sq","geo_q_max_sq","geo_q_product",
      "geo_complementarity")
BASE_PRED=PRED
PRED=BASE_PRED+("bg_q_min","bg_q_max","bg_q_min_sq","bg_q_max_sq","bg_q_product","bg_complementarity")
MIN_GROUPS=10
MIN_PLANTS=50
MIN_GENERA=20
MIN_CELLS=60
MIN_PAIRS=100
MIN_WINDOWS=4
MIN_CARRIERS=3
EPS=1e-12
def complementarity(a):
    # Input columns are observed occurrence or observed host visit record.
    # Pearson correlation of nonrecording equals correlation of recording.
    # Positive complementarity = negative covariance standardized by
    # marginal standard deviations; never compute for constant columns.
    a=np.asarray(a,float);q=1-a.mean(0);s=np.sqrt(q*(1-q))
    assert np.all(s>EPS)
    c=a-a.mean(0);cov=c.T@c/len(a)
    phi=-cov/(s[:,None]*s[None,:])
    assert np.max(np.abs(phi))<=1+1e-10
    return q,cov,phi

def predictors(i,j,t,g,f,qv,qg,phi):
    gap=abs(t[i]-t[j]);mid=(t[i]+t[j])/2
    a,b=sorted([qv[i],qv[j]]);c,d=sorted([qg[i],qg[j]])
    return [gap,mid,gap*gap,mid*mid,float(g[i]==g[j]),float(f[i]==f[j]),
            a,b,a*a,b*b,a*b,c,d,c*c,d*d,c*d,phi[i,j]]

def probabilities(f,strata):
    # Uniform fixed-count allocation independently within each category.
    # Return exact expected focal record and fraction of movable windows.
    f=np.asarray(f,float);strata=np.asarray(strata)
    out=np.zeros(len(f));mov=0
    for z in np.unique(strata):
        take=strata==z;k=f[take].sum();n=take.sum()
        out[take]=k/n
        if 0<k<n:mov+=n
    assert abs(out.mean()-f.mean())<1e-12
    return out,mov/len(f)

def conditional_pair(fi,fj,bi,bj,richness=None):
    # Independently randomize each focal-record vector within its own
    # observed background status (and shared richness class, if supplied).
    # Different species have independent random allocations; fixed margins.
    si=np.asarray(bi,int);sj=np.asarray(bj,int)
    if richness is not None:
        hi=np.asarray(richness)>np.median(richness)
        si=2*si+hi.astype(int);sj=2*sj+hi.astype(int)
    pi,mi=probabilities(fi,si);pj,mj=probabilities(fj,sj)
    ai,aj=float(np.mean(fi)),float(np.mean(fj))
    den=np.sqrt(ai*(1-ai)*aj*(1-aj));assert den>EPS
    c=float(np.mean(pi*pj)-ai*aj)
    e=-c/den
    # E[P(at least one recorded)] = E[Fi]+E[Fj]-E[Fi Fj].
    coverage=float(ai+aj-np.mean(pi*pj))
    return e,coverage,mi,mj

def weights(cells):
    # Equal provenance components, studies in component, plants in study,
    # and pair rows within plant-study. Same pair may recur; not IID rows.
    by=collections.defaultdict(collections.Counter)
    for r in cells:by[r["group"]][r["study"]]+=1
    return np.array([1/(len(by)*len(by[r["group"]])*by[r["group"]][r["study"]]) for r in cells])

def rowweights(cells,repeat_downweight=False):
    counts=collections.Counter(k for r in cells for k in r["pair_ids"]) if repeat_downweight else {}
    ans=[]
    for r in cells:
        w=np.array([1/counts[k] for k in r["pair_ids"]],float) if repeat_downweight else np.ones(r["pairs"])
        ans.append(w/w.sum())
    return ans

def design(cells,columns,repeat_downweight=False):
    ww=weights(cells);rr=rowweights(cells,repeat_downweight)
    xx=[];yy=[]
    for r,w,v in zip(cells,ww,rr):
        x=r["X"][:,columns];y=r["Y"];a=np.sqrt(w*v)
        xx.append((x-v@x)*a[:,None]);yy.append((y-v@y)*a)
    return np.concatenate(xx),np.concatenate(yy)

def fit(cells,columns,repeat_downweight=False):
    if not cells:return None
    X,y=design(cells,columns,repeat_downweight)
    scale=np.sqrt((X*X).sum(0));active=scale>1e-10
    # Do not drop a requested complementarity predictor as uninformative.
    if any(not active[j] and PRED[k].endswith("complementarity") for j,k in enumerate(columns)):return None
    xx=X[:,active]/scale[active]
    if not xx.shape[1]:return None
    b,_,rank,sv=np.linalg.lstsq(xx,y,rcond=1e-10)
    if rank!=int(active.sum()) or sv[-1]/sv[0]<1e-8:return None
    coef=np.zeros(len(columns));coef[active]=b/scale[active]
    return coef,float(np.sum((y-X@coef)**2)),[PRED[k] for j,k in enumerate(columns) if not active[j]]

def error(cells,columns,b,repeat_downweight=False):
    X,y=design(cells,columns,repeat_downweight)
    return float(np.sum((y-X@b)**2))

def gate(s):
    return (s["groups"]>=MIN_GROUPS and s["receivers"]>=MIN_PLANTS and s["carrier_genera"]>=MIN_GENERA
          and s["cells"]>=MIN_CELLS and s["unique_pairs"]>=MIN_PAIRS)

def run_models(cells,sup,background,repeat_downweight):
    out={"status":"insufficient_support","inverse_pair_recurrence_within_cell":repeat_downweight}
    if not gate(sup):return out
    geo=BASE_PRED.index("geo_complementarity")
    if background:
        bg=PRED.index("bg_complementarity")
        full=list(range(len(PRED)))
        specs={"base":[k for k in full if k not in (geo,bg)],
               "geo":[k for k in full if k!=bg],"background":[k for k in full if k!=geo],"full":full}
    else:
        specs={"base":list(range(geo)),"full":list(range(len(BASE_PRED)))}
    fitted={k:fit(cells,v,repeat_downweight) for k,v in specs.items()}
    if any(z is None for z in fitted.values()):return out|{"status":"model_rank_failure"}
    out["models"]={k:{"coefficients":{PRED[i]:float(x) for i,x in zip(specs[k],z[0])},"mse":z[1],"inactive":z[2]} for k,z in fitted.items()}
    f=out["models"]["full"]["mse"]
    assert all(z["mse"]>=f-1e-10 for z in out["models"].values())
    groups=sorted({r["group"] for r in cells});rows=[];errors=[]
    for g in groups:
        tr=[r for r in cells if r["group"]!=g];te=[r for r in cells if r["group"]==g]
        a={k:fit(tr,v,repeat_downweight) for k,v in specs.items()}
        if any(z is None for z in a.values()):continue
        rows.append([a["full"][0][specs["full"].index(j)] for j in (geo,bg) if background or j==geo] if background else [a["full"][0][specs["full"].index(geo)]])
        errors.append([error(te,specs[k],a[k][0],repeat_downweight) for k in specs])
    out.update(status="descriptive",leave_group_valid=len(rows),leave_group_total=len(groups))
    if len(rows)==len(groups):
        v=np.array(rows);out["leave_group_slope_range"]={k:[float(z.min()),float(z.max())] for k,z in zip(["geo_complementarity","bg_complementarity"] if background else ["geo_complementarity"],v.T)}
        e=np.array(errors);m=e.mean(0)
        out["heldout_centered_mse"]=dict(zip(specs,map(float,m)))
        out["heldout_positive_groups_full_vs_base"]=int((e[:,0]>e[:,-1]).sum())
        if background:
            out["heldout_positive_groups_full_vs_geo"]=int((e[:,1]>e[:,-1]).sum())
            out["heldout_positive_groups_full_vs_background"]=int((e[:,2]>e[:,-1]).sum())
    return out

def decompose(cells,repeat_downweight,mode):
    cols=list(range(len(PRED)));off=0 if mode=="background_only" else 4
    a=fit(cells,cols,repeat_downweight)
    expected=[r|{"Y":r["conditional"][:,off]} for r in cells]
    residual=[r|{"Y":r["Y"]-r["conditional"][:,off]} for r in cells]
    b=fit(expected,cols,repeat_downweight);c=fit(residual,cols,repeat_downweight)
    if any(x is None for x in (a,b,c)):return None
    assert a[2]==b[2]==c[2] and np.max(np.abs(a[0]-b[0]-c[0]))<1e-9
    return np.stack([a[0],b[0],c[0]])

def mode_panel(cells,repeat_downweight,mode,parent):
    z=decompose(cells,repeat_downweight,mode)
    if z is None:return {"status":"model_rank_failure"}
    names=("observed","conditional_expectation","residual")
    co={k:{n:float(x) for n,x in zip(PRED,r)} for k,r in zip(names,z)}
    for n in PRED:
        assert abs(co["observed"][n]-parent["models"]["full"]["coefficients"][n])<1e-9
    group=sorted({r["group"] for r in cells});loo=[]
    for g in group:
        a=decompose([r for r in cells if r["group"]!=g],repeat_downweight,mode)
        if a is not None:loo.append(a)
    off=0 if mode=="background_only" else 4
    ww=weights(cells);rr=rowweights(cells,repeat_downweight);v=[]
    count=collections.Counter()
    for r,w,q in zip(cells,ww,rr):
        a=r["conditional"];x=a[:,off:off+4]
        # Per-row exact coverage expectation and residual; mobility is
        # based on fixed-count allocation support, not effect direction.
        mov=(x[:,2]>0)|(x[:,3]>0);both=(x[:,2]>0)&(x[:,3]>0)
        count["pair_rows"]=count.get("pair_rows",0)+len(x)
        count["at_least_one_movable_rows"]+=int(mov.sum())
        count["both_movable_rows"]+=int(both.sum())
        v.append(w*(q@np.column_stack([a[:,8],x[:,1],a[:,8]-x[:,1],
          a[:,9],x[:,0],a[:,9]-x[:,0],mov,both,(x[:,2]+x[:,3])/2])))
    vals=np.sum(v,axis=0);assert abs(vals[0]-vals[1]-vals[2])<1e-12 and abs(vals[3]-vals[4]-vals[5])<1e-12
    out={"status":"descriptive","coefficients":co,"raw_pair_support":dict(count),
        "weighted_means":dict(zip(["observed_coverage","conditional_expected_coverage","coverage_residual",
          "observed_complementarity","conditional_expected_complementarity","complementarity_residual",
          "at_least_one_movable_weight","both_movable_weight","mean_movable_window_fraction"],map(float,vals))),
        "leave_group_valid":len(loo),"leave_group_total":len(group)}
    if len(loo)==len(group):
        a=np.stack(loo)
        out["leave_group_ranges"]={k:{n:[float(a[:,i,j].min()),float(a[:,i,j].max())] for j,n in enumerate(PRED) if n.endswith("complementarity")} for i,k in enumerate(names)}
    return out

def build(net,trait,geo,mp,allowed_studies=None,background=False):
    # All exact accepted bee receivers; initial carrier frame is the original
    # 11,252 numeric NHM tube species, before WCVP geographic admission.
    q=net.loc[net.group.eq("bee")].copy()
    flow=collections.Counter(bee_event_rows=len(q),bee_receivers=int(q.name.nunique()))
    if allowed_studies is not None:q=q.loc[q.Study_id.isin(allowed_studies)].copy()
    q["carrier"]=q[PLANT].map(name)
    bad=set(q.dropna(subset=["carrier"]).groupby("carrier")[PLANT].nunique().loc[lambda x:x>1].index)
    q=q.loc[q.carrier.notna()&~q.carrier.isin(bad)].copy()
    flow["plant_name_collisions"]=len(bad)
    q=q.loc[q.carrier.isin(trait)].copy()
    flow["tube_covered_event_rows"]=len(q)
    flow["tube_covered_plant_species"]=int(q.carrier.nunique())
    names,rank,G,F,mat=geo
    # Exact restriction of a pairwise matrix to carriers appearing in the
    # original admitted network. Margins still use all 318 regions. This
    # avoids materializing several ~10k x 10k dense matrices for species
    # that cannot enter any network pair; no selection by covariance.
    present=set(q.carrier)
    ix=np.array([i for i,s in enumerate(names) if s in present],dtype=int)
    names=[names[i] for i in ix];rank=rank[ix];G=G[ix];F=F[ix];mat=mat[:,ix]
    index={s:i for i,s in enumerate(names)}
    qg=1-mat.mean(0);variable=(qg>EPS)&(qg<1-EPS)
    vix=np.flatnonzero(variable);_,_,gphi=complementarity(mat[:,vix])
    fullphi=np.full((len(names),len(names)),np.nan);fullphi[np.ix_(vix,vix)]=gphi
    rosters=collections.defaultdict(dict);other=collections.defaultdict(dict)
    for (study,year,lat,lon),h in q.groupby(["Study_id","year","Latitude","Longitude"],sort=True):
        e=h[["name","carrier"]].drop_duplicates()
        if e.name.nunique()<5 or e.carrier.nunique()<5:continue
        flow["eligible_sites_tube_scope"]+=1
        k=(int(year),float(lat),float(lon))
        if background:other[(study,*k)]=e.groupby("carrier").name.agg(frozenset).to_dict()
        for bee,z in e.groupby("name",sort=True):
            rosters[(study,bee)][k]=set(z.carrier)
    flow["receiver_study_cells"]=len(rosters)
    cells=[];sp=set();pairs=set();windows=set();receivers=set()
    for (study,bee),rs in sorted(rosters.items()):
        n=len(rs)
        if n<MIN_WINDOWS:flow["fewer_than_four_windows"]+=1;continue
        roster=set().union(*rs.values());covered=roster&set(index)
        if len(covered)/len(roster)<.8:flow["below_80pct_geo_coverage"]+=1;continue
        counts=collections.Counter(s for a in rs.values() for s in a)
        ns=sorted(s for s in covered if 2<=counts[s]<n and variable[index[s]])
        if len(ns)<MIN_CARRIERS:flow["fewer_than_three_variable_carriers"]+=1;continue
        if background:
            ba=np.array([[bool(other[(study,*k)].get(s,frozenset())-{bee}) for s in ns] for k in rs],bool)
            variable_bg=(ba.sum(0)>0)&(ba.sum(0)<n)
            ns=[s for s,keep in zip(ns,variable_bg) if keep]
            if len(ns)<MIN_CARRIERS:flow["fewer_than_three_variable_background_carriers"]+=1;continue
            ba=ba[:,variable_bg];qb,_,bphi=complementarity(ba)
            bg_counts=np.array([sum(bool(a-{bee}) for a in other[(study,*k)].values()) for k in rs],int)
        arr=np.array([[s in a for s in ns] for a in rs.values()],float)
        qv,vcov,vphi=complementarity(arr)
        ids=np.array([index[s] for s in ns],int);tt=rank[ids];gg=G[ids];ff=F[ids];qgeo=qg[ids];gph=fullphi[np.ix_(ids,ids)]
        X=[];Y=[];raw=[];pair_ids=[];conditional=[]
        for i,j in itertools.combinations(range(len(ns)),2):
            X.append(predictors(i,j,tt,gg,ff,qv,qgeo,gph))
            if background:
                c,d=sorted([qb[i],qb[j]])
                X[-1].extend([c,d,c*c,d*d,c*d,bphi[i,j]])
            Y.append(vphi[i,j])
            coverage=1-qv[i]*qv[j]-vcov[i,j]
            raw.append([coverage,1-qv[i]*qv[j],-vcov[i,j],gph[i,j],vphi[i,j]])
            if background:
                raw[-1].append(bphi[i,j])
                a0=conditional_pair(arr[:,i],arr[:,j],ba[:,i],ba[:,j])
                richness=bg_counts-ba[:,i].astype(int)-ba[:,j].astype(int)
                assert np.all(richness>=0)
                a1=conditional_pair(arr[:,i],arr[:,j],ba[:,i],ba[:,j],richness)
                conditional.append([*a0,*a1,coverage,vphi[i,j]])
            pair_ids.append((ns[i],ns[j]));pairs.add(pair_ids[-1])
        X=np.array(X,float);Y=np.array(Y,float);raw=np.array(raw,float)
        assert np.isfinite(X).all() and np.isfinite(Y).all()
        assert np.allclose(raw[:,0]-raw[:,1],raw[:,2],atol=1e-12)
        cells.append({"study":study,"group":mp[study],"receiver":bee,"X":X,"Y":Y,
          "raw":raw.mean(0),"pairs":len(Y),"pair_ids":pair_ids,
          "conditional":np.array(conditional,float) if background else None,
          "same_genus":int(X[:,4].sum()),"same_family":int(X[:,5].sum())})
        sp.update(ns);receivers.add(bee);windows.update((study,*k) for k in rs)
    support={"cells":len(cells),"studies":len({r["study"] for r in cells}),
       "groups":len({r["group"] for r in cells}),"receivers":len(receivers),
       "receiver_genera":len({s.split()[0] for s in receivers}),"carrier_species":len(sp),
       "carrier_genera":len({s.split()[0] for s in sp}),"unique_pairs":len(pairs),
       "pair_rows":sum(r["pairs"] for r in cells),"same_genus_pair_rows":sum(r["same_genus"] for r in cells),
       "same_family_pair_rows":sum(r["same_family"] for r in cells),"site_year_windows":len(windows)}
    return cells,dict(flow),support
def panel(cells,flow,sup,background):
    out={"support":sup,"flow":flow,"status":"insufficient_support","models":{}}
    if not gate(sup):return out
    out["status"]="estimated_on_supported_frame"
    for key,repeat in (("equal_cell_pair_weights",False),("inverse_pair_recurrence_sensitivity",True)):
        z=run_models(cells,sup,background,repeat)
        out["models"][key]=z
        if background and z["status"]=="descriptive":
            z["conditional_accounting"]={mode:mode_panel(cells,repeat,mode,z)
                 for mode in ("background_only","background_and_other_plant_richness")}
    return out
def self_test():
    assert name("Campanula punctata")=="campanula punctata"
    assert name("Campanula sp. 1") is None
    f=np.array([[1,1,0],[1,1,0],[0,0,1],[0,0,1]])
    q,c,p=complementarity(f);assert np.isclose(p[0,1],-1) and np.isclose(p[0,2],1)
    # Exclude the focal receiver, not a focal plant.
    a={"p":{"target"},"q":{"target","other"}}
    assert not(a["p"]-{"target"}) and a["q"]-{"target"}=={"other"}
    fi=np.array([1,0,1,0]);fj=np.array([1,0,0,1])
    bi=np.array([1,1,0,0]);bj=np.array([1,0,1,0])
    for rich in (None,np.array([0,0,1,1])):
        e,c,mi,mj=conditional_pair(fi,fj,bi,bj,rich)
        def states(f,b):
            s=b if rich is None else 2*b+(rich>np.median(rich))
            return [np.array(x) for x in itertools.product((0,1),repeat=len(f))
                if all(np.array(x)[s==k].sum()==f[s==k].sum() for k in np.unique(s))]
        ref=[(-np.corrcoef(x,y)[0,1],np.mean((x+y)>0)) for x in states(fi,bi) for y in states(fj,bj)]
        assert np.allclose(np.mean(ref,axis=0),[e,c])
    rng=np.random.default_rng(51);cells=[]
    for i in range(4):
        X=rng.normal(size=(60,len(PRED)));y=2*X[:,-1]+.2*X[:,0]+i
        cells.append({"X":X,"Y":y,"pairs":len(y),"study":str(i),"group":str(i),"pair_ids":[("a",str(j)) for j in range(len(y))]})
    for repeat in (False,True):
        b,e,d=fit(cells,list(range(len(PRED))),repeat)
        assert np.isclose(b[-1],2) and e<1e-20
    print("AG_RECIPROCAL_COVARIANCE_SELF_TEST_PASS",flush=True)
