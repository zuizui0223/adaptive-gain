#!/usr/bin/env python3
"""Original Schwarz dated interactions and provenance intake, before effects.

No inferred species-code mapping, no guessed taxonomy, no independent-source
claim from DOI disjointness. Counts are readiness only; no covariance fitting.
"""
import argparse,collections,hashlib,io,json,re,sys,zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen,Request
from urllib.parse import quote
import numpy as np
import pandas as pd
from reciprocal_covariance_core import BASE,SOURCES,download,doi_set,name,binomial,MIN_WINDOWS,MIN_CARRIERS,MIN_GROUPS,MIN_PLANTS,MIN_GENERA,MIN_CELLS,MIN_PAIRS
API="https://datadryad.org/api/v2/"
DOI="10.5061/dryad.qz612jmbp"
DATE="2021-05-09"
MAX=45_000_000
FILES={"OIK-07303_betalinkr.R","OIK-07303_database.csv","OIK-07303_functions.R",
 "OIK-07303_network_aggregation.R","OIK-07303_original_studies.xlsx","OIK-07303_results.csv","README.pdf"}
BASE_DIR=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE_DIR/"floral_macro_stage125"))
from global_portfolios import read,num,species
def sha(b):return hashlib.sha256(b).hexdigest()
def get(url,limit=MAX):
    with urlopen(Request(url,headers={"User-Agent":"AG publisher source audit"}),timeout=90) as f:b=f.read(limit+1)
    if len(b)>limit:raise ValueError("source exceeds intake bound")
    return b
def meta(url):
    b=get(url);return json.loads(b),sha(b)
def source():
    url=API+"datasets/"+quote("doi:"+DOI,safe="")
    j,h=meta(url);assert j["identifier"].casefold()=="doi:"+DOI
    vs,vh=meta(url+"/versions")
    versions=vs["_embedded"]["stash:versions"]
    summary=[{"version_number":x.get("versionNumber"),"publication_date":x.get("publicationDate"),
       "self":x.get("_links",{}).get("self",{}).get("href")} for x in versions]
    current=j.get("_links",{}).get("stash:version",{}).get("href")
    print("AG_SCHWARZ_VERSION_SCHEMA",json.dumps({"publisher_page_date":DATE,
          "dataset_publication_date":j.get("publicationDate"),"current_link":current,"versions":summary}),flush=True)
    c=[x for x in versions if str(x.get("publicationDate","")).startswith(DATE)]
    if len(c)==1:
        v=c[0];selection="unique_publisher_page_date"
    else:
        # Date alone failed in the first intake, before any source values.
        # Use only the repository's explicitly linked canonical version.
        # Do not choose from arbitrary neighboring dates or fabricate ID.
        assert isinstance(current,str) and re.fullmatch(r"/api/v2/versions/[0-9]+",current)
        cand=[x for x in versions if x.get("_links",{}).get("self",{}).get("href")==current]
        assert len(cand)==1
        v=cand[0];selection="canonical_dataset_version_when_page_date_ambiguous"
    href=v["_links"]["self"]["href"];assert re.fullmatch(r"/api/v2/versions/[0-9]+",href)
    vid=href.rsplit("/",1)[-1];fl,fh=meta(API+"versions/"+vid+"/files?per_page=100")
    files=[{k:f.get(k) for k in ("path","size","digest","digestType","status")} for f in fl["_embedded"]["stash:files"]]
    assert len(files)==len(FILES) and {Path(x["path"]).name for x in files}==FILES
    assert vid=="76211","source version changed since verified intake"
    raw=get(API+"versions/"+vid+"/download")
    d={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for x in z.infolist():
            if x.is_dir():continue
            n=Path(x.filename).name
            if n in d or x.file_size>MAX:raise ValueError("duplicate or oversized archive member")
            d[n]=z.read(x)
    assert set(d)==FILES
    checks={}
    for f in files:
        n=Path(f["path"]).name;b=d[n];kind=str(f["digestType"]).casefold().replace("-","")
        assert kind in {"md5","sha1","sha256","sha512"} and len(b)==int(f["size"])
        assert hashlib.new(kind,b).hexdigest()==str(f["digest"]).casefold()
        checks[n]=sha(b)
    pinned=json.loads((BASE_DIR.parent/"results/20261203_regional_lineage_shock/schwarz_source_intake_verified_job_log.json").read_text())["result"]["source"]
    assert checks==pinned["member_sha256"],"verified member pins changed"
    return d,{"doi":DOI,"publisher_page_date":DATE,"version_publication_date":v.get("publicationDate"),"version_selection":selection,"version_inventory":summary,"title":j.get("title"),"license":j.get("license"),
       "version_id":vid,"version":v.get("versionNumber"),"metadata_sha256":h,
       "versions_metadata_sha256":vh,"files_metadata_sha256":fh,"files":files,
       "archive_sha256":sha(raw),"member_sha256":checks}
def csv_table(b):
    # No replacement decoding; record any legacy decoder.
    try:s=b.decode("utf-8-sig");enc="utf-8-sig"
    except UnicodeDecodeError:s=b.decode("cp1252",errors="strict");enc="cp1252"
    return pd.read_csv(io.StringIO(s),sep=None,engine="python",dtype=str,keep_default_na=False),enc
def norm(s):return re.sub("[^a-z0-9]","",str(s).casefold())
def resolve(q,aliases):
    hits=[c for c in q if norm(c) in aliases]
    return hits[0] if len(hits)==1 else None
def header_map(q):
    # Explicit source roles: lower is plant, higher is visitor, per Dryad.
    aliases={"study":{"study","studyid","studyname","dataset","datasetid"},
       "site":{"site","siteid","sitename","locality","ssite"},
       "date":{"date","samplingdate","observationdate","cdate"},
       "country":{"country","countryname"},
       "plant":{"lower"},"visitor":{"higher"}}
    return {k:resolve(q,v) for k,v in aliases.items()}
def table_schema(q):
    return {"rows":len(q),"headers":list(q.columns),
       "nonempty":{str(c):int(q[c].astype(str).str.strip().ne("").sum()) for c in q}}
def study_audit(b,study_labels,parent):
    book=pd.ExcelFile(io.BytesIO(b),engine="openpyxl")
    inventory=[];per=collections.defaultdict(set);row_counts=collections.Counter();public_counts=collections.Counter()
    # Only exact literal study-label keys; no attribution by row order.
    for s in book.sheet_names:
        q=book.parse(s,header=None,dtype=str,keep_default_na=False)
        # Inspect cell values only in memory. Export public DOI strings
        # and study label matched counts, not author/contact metadata.
        hitrows=0
        for row in q.to_numpy():
            vals=[str(x).strip() for x in row]
            ids=set(vals)&study_labels
            if len(ids)!=1:continue
            study=next(iter(ids));hitrows+=1;row_counts[study]+=1
            ds=doi_set(vals);per[study].update(ds)
            public_counts[study]+=int(bool(ds))
        # Excel column labels and arbitrary first cells can contain personal
        # contact strings; only emit likely header terms from first 5 rows.
        allowed={"study","studyid","studyname","dataset","data","publication","reference",
                 "article","doi","url","title","country","source","citation","author","year",
                 "datapublication","articlepublication","datadoi","articledoi","articleurl","dataurl"}
        fields=sorted({str(x)[:100] for x in q.iloc[:5].to_numpy().ravel() if norm(x) in allowed})
        inventory.append({"sheet":s,"rows":len(q),"columns":q.shape[1],"header_terms":fields,"exact_study_label_rows":hitrows})
    overlaps={k:sorted(ds&parent) for k,ds in per.items() if ds&parent}
    return {"sheets":inventory,"study_labels_with_exact_workbook_row":len(row_counts),
       "study_labels_with_doi":sum(bool(v) for v in per.values()),"study_dois":{k:sorted(v) for k,v in sorted(per.items())},
       "exact_euppollnet_doi_overlaps":overlaps,
       "study_labels_without_exact_workbook_row":sorted(study_labels-set(row_counts)),
       "study_labels_without_doi":sorted(study_labels-{k for k,v in per.items() if v}),
       "doi_disjoint_not_independence":True}
def plant_names(archives):
    d=read(archives,14313209081);d["species"]=d.taxon.map(species)
    d=d.dropna(subset=["species"]).copy();assert d.species.is_unique
    lo=d["corolla tube min. length [cm]"].map(num);hi=d["corolla tube max. length [cm]"].map(num)
    d=d[lo.notna()&hi.notna()&lo.le(hi)]
    assert len(d)==11252
    return set(d.species.str.casefold())
def literal_names(x):
    # Underscores, capitalization and whitespace only, no expansion of
    # abbreviated species, no coded-species or morphospecies dictionary.
    z=x.astype(str).str.replace("_"," ",regex=False).str.strip().str.replace(r"\s+"," ",regex=True)
    v=z.map(binomial)
    # The original parser admits exact binomials; additionally exclude
    # obvious placeholder epithets that are not scientific names.
    return v.where(~v.fillna("").str.split().str[-1].isin({"sp","spp","cf","aff","indet","unknown","unidentified","morphospecies"}))
def screen(q,m,tube,overlap,unresolved):
    # Only a necessary count screen BEFORE family/bee, WCVP and original
    # method validation. Do not use lower support as a final analysis
    # failure because source taxon-code crosswalks may yet be documented.
    x=pd.DataFrame({k:q[v].astype(str).str.strip() for k,v in m.items() if v is not None})
    assert set(["study","site","date","plant","visitor"])<=set(x)
    # Original shifted dates: no conversion back or assumed true year.
    dt=pd.to_datetime(x.date,format="%Y-%m-%d",errors="coerce")
    # Original frequency must be finite and positive. Count records and
    # frequencies separately; never equate table rows with individual visits.
    x["freq"]=pd.to_numeric(q["freq"],errors="coerce")
    positive=np.isfinite(x["freq"])&x["freq"].gt(0)
    x["grain"]=q["sgrain"].str.strip()
    x["largestgrain"]=q["largestgrain"].str.strip()
    x["grain_id"]=q["sgrainID"].str.strip()
    x["allSites"]=q["allSites"].str.strip()
    x["year"]=dt.dt.year
    x["p"]=literal_names(x.plant);x["b"]=literal_names(x.visitor)
    # Quarantine collisions within original study label. Exact distinct
    # original binomials only; no cross-study taxon harmonization.
    for k,raw in (("p","plant"),("b","visitor")):
        collisions=x.dropna(subset=[k]).groupby(["study",k])[raw].nunique()
        bad=set(collisions[collisions>1].index)
        if bad:x.loc[[ (s,n) in bad for s,n in zip(x.study,x[k]) ],k]=None
    valid=positive&x.study.ne("")&x.site.ne("")&x.year.notna()&x.p.notna()&x.b.notna()
    count={"original_rows":len(x),"parseable_iso_dates":int(dt.notna().sum()),
       "positive_frequency_rows":int(positive.sum()),"positive_frequency_sum":float(x.loc[positive,"freq"].sum()),
       "published_grain_counts":{str(k):int(v) for k,v in x.grain.value_counts().items()},
       "published_largestgrain_counts":{str(k):int(v) for k,v in x.largestgrain.value_counts().items()},
       "literal_plant_binomial_rows":int(x.p.notna().sum()),"literal_visitor_binomial_rows":int(x.b.notna().sum()),
       "site_date_and_both_literal_name_rows":int(valid.sum()),
       "tube_join_rows":int((valid&x.p.isin(tube)).sum())}
    x=x.loc[valid&x.p.isin(tube)].copy()
    def count_support(q,temporal):
        # Optimistic all-visitor geometry; same five-by-five sites and
        # variable carrier requirements as AG. Not an eligible fitted cohort.
        w=collections.defaultdict(dict);bgs={}
        q=q.copy()
        if temporal:
            q["bin"]=((dt.loc[q.index].dt.dayofyear-1)//14).astype(int)
            key=["study","site","year","bin"]
        else:key=["study","site","year"]
        sites=0
        for keys,g in q.groupby(key,sort=True):
            e=g[["p","b"]].drop_duplicates()
            if e.p.nunique()<5 or e.b.nunique()<5:continue
            if temporal and g.date.nunique()<2:continue
            # Keep the original optimistic geometry, with a distinct
            # strict effort screen below. Grain and effort not certified.
            sites+=1
            # Temporal frame keeps the same site and year; never treats
            # fourteen-day bins as distinct independent geographic sites.
            cell=keys[:3] if temporal else (keys[0],)
            window=keys[3:] if temporal else keys[1:]
            bgs[(cell,window)]=e.groupby("p").b.agg(frozenset).to_dict()
            for b,a in e.groupby("b",sort=True):
                w[(cell,b)][window]=set(a.p)
        out={}
        for bg in (False,True):
            cells=[];carriers=set();pairs=set();receivers=set();studies=set()
            for (cell,b),wins in sorted(w.items()):
                n=len(wins)
                if n<MIN_WINDOWS:continue
                counts=collections.Counter(p for ps in wins.values() for p in ps)
                keep=sorted(p for p,k in counts.items() if 2<=k<n)
                if bg:
                    keep=[p for p in keep if 0<sum(bool(bgs[(cell,k)].get(p,frozenset())-{b}) for k in wins)<n]
                if len(keep)<MIN_CARRIERS:continue
                cells.append((cell,b));receivers.add(b);studies.add(cell[0]);carriers.update(keep)
                import itertools
                pairs.update(itertools.combinations(keep,2))
            out["common_background" if bg else "broad"]={"cells":len(cells),"study_labels":len(studies),
              "visitor_labels_not_verified_bees":len(receivers),"plant_species":len(carriers),
              "plant_genera":len({p.split()[0] for p in carriers}),"distinct_pairs":len(pairs)}
        return {"eligible_windows":sites,"panels":out}
    out={"counts":count,"all_literal_labels_site_year":count_support(x,False),
         "exclude_exact_doi_overlaps_site_year":count_support(x.loc[~x.study.isin(overlap)],False),
         "separate_temporal_site_year_fortnight_diagnostic":count_support(x,True),
         "temporal_scope_exclude_exact_doi_overlaps":count_support(x.loc[~x.study.isin(overlap)],True),
         "doi_resolved_nonoverlap_site_year":count_support(x.loc[~x.study.isin(set(overlap)|set(unresolved))],False),
         "doi_resolved_nonoverlap_fortnight":count_support(x.loc[~x.study.isin(set(overlap)|set(unresolved))],True),
         "tube_join_rows_by_study":{str(k):int(v) for k,v in x.study.value_counts().items()},
         "not_certified_bee_taxonomy_or_provenance_groups":True,
         "no_effect_or_source_admission":True}
    return out
def self_test():
    q=pd.DataFrame({"study":["a"],"site":["b"],"date":["2020-01-01"],"lower":["Campanula punctata"],"higher":["Bombus sp1"]})
    assert header_map(q)["plant"]=="lower" and header_map(q)["visitor"]=="higher"
    assert header_map(q.rename(columns={"site":"sSite","date":"cdate"}))["site"]=="sSite"
    assert header_map(q.rename(columns={"site":"sSite","date":"cdate"}))["date"]=="cdate"
    assert literal_names(pd.Series(["Bombus terrestris","Bombus sp","A. b","001"])).notna().tolist()==[True,False,False,False]
    print("AG_SCHWARZ_SOURCE_INTAKE_SELF_TEST_PASS",flush=True)
def run(archives,out):
    d,receipt=source()
    q,enc=csv_table(d["OIK-07303_database.csv"])
    m=header_map(q)
    with TemporaryDirectory() as t:
        p=Path(t)/"Metadata.csv";h,b=SOURCES[p.name];pin=download(BASE+p.name,p,h,5_000_000,b)
        parent=doi_set(pd.read_csv(p,dtype=str).DOI)
    tubes=plant_names(archives)
    ans={"source":receipt,"database_schema":table_schema(q),"encoding":enc,"resolved_columns":m,
         "original_network_rows_in_publication":124708,"parent_metadata_pin":pin,"parent_doi_count":len(parent),
         "numeric_tube_source_species":len(tubes),"scope":"source/schema/provenance and necessary counts only","raw_rows_exported":False}
    if m["study"] is not None:
        labs=set(q[m["study"]].str.strip())-{""}
        ans["study_label_counts"]={str(k):int(v) for k,v in q[m["study"]].value_counts().items()}
        audit=study_audit(d["OIK-07303_original_studies.xlsx"],labs,parent)
        ans["provenance"]=audit
        if m["country"] is not None:ans["country_label_counts"]={str(k):int(v) for k,v in q[m["country"]].value_counts().items()}
        if all(m[k] is not None for k in ("study","site","date","plant","visitor")):
            try:ans["support_screen"]=screen(q,m,tubes,set(audit["exact_euppollnet_doi_overlaps"]),set(audit["study_labels_without_doi"]))
            except Exception as e:ans["support_screen"]={"status":"schema_or_count_failure","error_type":type(e).__name__,"detail":str(e)[:200]}
        else:ans["support_screen"]={"status":"required_source_keys_unresolved"}
    else:ans["support_screen"]={"status":"required_study_key_unresolved"}
    # Publisher aggregation code's identifiers only. No execution or
    # exporting individual interaction rows or source contact fields.
    r=d["OIK-07303_network_aggregation.R"].decode("utf-8-sig",errors="replace")
    # Source script lines documenting the site/date/frequency/grain fields;
    # do not execute the original result code or export interaction rows.
    ans["aggregation_key_code_lines"]=[l.strip()[:300] for l in r.splitlines() if re.search(r"\\b(cdate|sSite|allSites|sgrain|sgrainID|largestgrain|freq)\\b",l)][:80]
    ans["aggregation_code_identifiers"]=sorted({s for s in re.findall(r"\$([A-Za-z][A-Za-z0-9_.]*)",r)})[:120]
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(ans,indent=2,allow_nan=False)+"\n")
    print("AG_SCHWARZ_SOURCE_INTAKE_RESULT",json.dumps(ans,allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--archives",type=Path);p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args();self_test()
    if not a.self_test:run(a.archives,a.out)
