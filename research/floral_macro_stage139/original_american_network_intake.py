#!/usr/bin/env python3
"""Original-source recovery for two publicly released North American data sets.

Source schema and count audits, not an ecological test. Roswell overlaps Schwarz
WinfreeYYd. Guzman contains several methods; pan traps cannot become floral links.
No automatic inference of study independence or expansion of abbreviated names.
"""
import argparse,hashlib,io,json,re,zipfile,collections
from pathlib import Path
from urllib.parse import quote
import numpy as np
import pandas as pd
from schwarz_temporal_source_intake import get,meta,sha,API,plant_names,csv_table,norm,literal_names,table_schema
from reciprocal_covariance_core import doi_set,BASE,SOURCES,download
from tempfile import TemporaryDirectory
SPECS={
 "roswell":{"doi":"10.5061/dryad.c3rr6q1","date":"2020-07-21","files":{"Roswell_etal_2019_PLoSOne_Data.zip"}},
 "guzman":{"doi":"10.5061/dryad.ffbg79cwn","date":"2022-07-12","files":{"main_pollinator_plant.csv","README.txt"}}}
MAX=45_000_000
def unzip(raw):
    out={};total=0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for m in z.infolist():
            if m.is_dir():continue
            k=Path(m.filename).name
            if k in out or m.file_size>MAX:raise ValueError("duplicate/oversized member")
            total+=m.file_size
            if total>2*MAX:raise ValueError("expanded archive exceeds bound")
            out[k]=z.read(m)
    return out
def source(spec):
    url=API+"datasets/"+quote("doi:"+spec["doi"],safe="")
    j,h=meta(url);assert j["identifier"].casefold()=="doi:"+spec["doi"]
    vs,vh=meta(url+"/versions")
    vv=vs["_embedded"]["stash:versions"]
    inventory=[{"version":x.get("versionNumber"),"date":x.get("publicationDate"),"self":x.get("_links",{}).get("self",{}).get("href")} for x in vv]
    candidates=[x for x in vv if str(x.get("publicationDate","")).startswith(spec["date"])]
    current=j.get("_links",{}).get("stash:version",{}).get("href")
    if len(candidates)!=1:
        candidates=[x for x in candidates if x.get("_links",{}).get("self",{}).get("href")==current]
    if len(candidates)!=1:
        return None,{"status":"version_unresolved","inventory":inventory,"current":current,"date":spec["date"]}
    v=candidates[0];href=v["_links"]["self"]["href"];assert re.fullmatch(r"/api/v2/versions/[0-9]+",href)
    vid=href.rsplit("/",1)[1];fl,fh=meta(API+"versions/"+vid+"/files?per_page=100")
    files=[{k:f.get(k) for k in ("path","size","digest","digestType","status")} for f in fl["_embedded"]["stash:files"]]
    if len(files)!=len(spec["files"]) or {Path(f["path"]).name for f in files}!=spec["files"]:
        return None,{"status":"file_inventory_unresolved","version_id":vid,"files":files}
    raw=get(API+"versions/"+vid+"/download",MAX)
    d=unzip(raw);assert set(d)==spec["files"]
    pins={}
    for f in files:
        k=Path(f["path"]).name;v0=d[k];kind=str(f["digestType"]).casefold().replace("-","")
        assert kind in {"md5","sha1","sha256","sha512"}
        assert len(v0)==int(f["size"]) and hashlib.new(kind,v0).hexdigest()==str(f["digest"]).casefold()
        pins[k]=sha(v0)
    return d,{"status":"publisher_files_verified","doi":spec["doi"],"title":j.get("title"),"license":j.get("license"),
       "version_id":vid,"version_date":v.get("publicationDate"),"version_inventory":inventory,
       "metadata_sha256":h,"versions_metadata_sha256":vh,"files_metadata_sha256":fh,
       "archive_sha256":sha(raw),"publisher_member_sha256":pins,"files":files}
def txt(b):
    try:return b.decode("utf-8-sig")
    except UnicodeDecodeError:return b.decode("cp1252",errors="strict")
def doc_lines(s):
    # Retain variable definitions and protocols, not arbitrary specimen
    # rows, email addresses or personal metadata. Bounded to short lines.
    return [x.strip()[:250] for x in s.splitlines() if "@" not in x and re.search(r"\b(date|site|study|round|sampling|plant|bee|species|genus|family|method|trap|netting|transect|code|flower|taxon)\b",x,re.I)][:100]
def pick(q,aliases):
    a=[x for x in q if norm(x) in aliases]
    return a[0] if len(a)==1 else None
def inventory(q,tubes):
    # Source-identity screening only. Look at all candidate name columns,
    # never pick the field based on maximal coverage or ecological result.
    names={}
    for c in q.columns:
        k=norm(c)
        if any(x in k for x in ("plant","flower","bee","pollinator","insect","species","taxon","scientificname")):
            if any(x in k for x in ("count","number","abundance","frequency","sex","lat","long","notes","remark","length","width","mass","size","family","order")):continue
            z=literal_names(q[c].astype(str))
            names[c]={"literal_binomial_rows":int(z.notna().sum()),"unique_literal_names":int(z.nunique()),
                      "NHM_tube_matched_rows":int(z.isin(tubes).sum()),"NHM_tube_matched_names":int(z[z.isin(tubes)].nunique())}
    fields={}
    for c in q.columns:
        k=norm(c)
        if k in {"study","studyid","project","projectid","dataset","datasetid","year","samplingmethod","method","methodtype","collectionmethod","samptype","samplingtype","surveytype","traptype","nettingmethod","pollinatorfamily","insectfamily","family","order","pollinatororder","insectorder","sampleround","samplinground","round","site","siteid","locality","sitecode","date","collectiondate","samplingdate","eventdate","day","month"}:
            v=q[c].astype(str).str.strip()
            item={"unique":int(v.nunique()),"nonempty":int(v.ne("").sum())}
            if k in {"year","samplingmethod","method","methodtype","collectionmethod","samptype","samplingtype","surveytype","traptype","nettingmethod","pollinatorfamily","insectfamily","family","order","pollinatororder","insectorder"} and v.nunique()<=140:
                item["category_counts"]={str(a)[:100]:int(b) for a,b in v.value_counts().items()}
            if "date" in k:
                dt=pd.to_datetime(v,format="mixed",errors="coerce")
                item["parseable_dates"]=int(dt.notna().sum())
            fields[c]=item
    return {"name_column_candidates":names,"sampling_field_inventory":fields}
def run_one(label,spec,tubes,parent_dois):
    try:
        d,source_info=source(spec)
        if d is None:return {"source":source_info,"status":"source_unresolved"}
        if label=="roswell":
            d=unzip(d["Roswell_etal_2019_PLoSOne_Data.zip"])
        docs=[];tables={}
        for k,b in sorted(d.items()):
            if k.casefold().startswith("readme") and k.lower().endswith((".txt",".md",".csv")):
                docs.append({"file":k,"sha256":sha(b),"documented_fields":doc_lines(txt(b))})
            if not k.lower().endswith(".csv"):continue
            if label=="roswell" and k!="2016_male_bee_dataset.csv":continue
            q,enc=csv_table(b)
            tables[k]={"sha256":sha(b),"encoding":enc,"schema":table_schema(q),"inventory":inventory(q,tubes)}
        return {"status":"source_audited","source":source_info,
          "inner_file_inventory":[{"file":k,"bytes":len(b),"sha256":sha(b)} for k,b in sorted(d.items())],
          "documentation":docs,"tables":tables,"parent_DOI_exact_overlap":spec["doi"] in parent_dois,
          "known_Schwarz_overlap":label=="roswell",
          "no_independent_source_or_effect_claim":True}
    except Exception as e:
        return {"status":"source_or_schema_failure","error_type":type(e).__name__,"detail":str(e)[:300]}
def self_test():
    q=pd.DataFrame({"Plant_species":["Campanula punctata","C. punctata","sp1"],"Sampling_method":["net","trap","net"],"Year":["2020","2020","2021"]})
    z=inventory(q,{"campanula punctata"})
    assert z["name_column_candidates"]["Plant_species"]["NHM_tube_matched_rows"]==1
    assert z["sampling_field_inventory"]["Sampling_method"]["category_counts"]=={"net":2,"trap":1}
    print("AG_ORIGINAL_AMERICAN_INTAKE_SELF_TEST_PASS",flush=True)
def run(archives,out):
    tubes=plant_names(archives)
    with TemporaryDirectory() as t:
        p=Path(t)/"Metadata.csv";h,b=SOURCES[p.name];pin=download(BASE+p.name,p,h,5_000_000,b)
        parent=doi_set(pd.read_csv(p,dtype=str).DOI)
    ans={"scope":"source identity, original table schema, literal trait-name coverage only",
       "numeric_tube_species":len(tubes),"parent_metadata_pin":pin,"sources":{},"raw_rows_exported":False}
    for k,v in SPECS.items():
        ans["sources"][k]=run_one(k,v,tubes,parent)
        print("AMERICAN_SOURCE_STATUS",k,ans["sources"][k]["status"],flush=True)
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(ans,indent=2,allow_nan=False)+"\n")
    print("AG_ORIGINAL_AMERICAN_NETWORK_INTAKE_RESULT",json.dumps(ans,allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--archives",type=Path);p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args();self_test()
    if not a.self_test:run(a.archives,a.out)
