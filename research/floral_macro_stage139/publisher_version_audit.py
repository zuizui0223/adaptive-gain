"""Read publisher metadata and compare exact version bytes; no biological analyses or raw export."""
import argparse,hashlib,io,json,time,urllib.request,urllib.error,zipfile
from pathlib import Path
WCVP="d32ea2b3a85e489b14e83bcc9eae7274532e1d113753f7be290d4b2dfde573fa"
URLS={"kew_v16":"https://kew.iro.bl.uk/bitstreams/1ca7f4eb-3ae6-41b7-98ae-af55457af489/download",
 "kew_sftp":"https://sftp.kew.org/pub/data-repositories/WCVP/wcvp.zip",
 "eu_poll_trait":"https://zenodo.org/api/records/18032357",
 "globi_curated":"https://zenodo.org/api/records/18303036",
 "dryad_version":"https://datadryad.org/api/v2/versions/229629"}
def fetch(url,limit):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Research provenance verification"}),timeout=120) as r:
                b=r.read(limit+1)
                if len(b)>limit:raise ValueError("response exceeds bound")
                return b
        except (urllib.error.URLError,TimeoutError) as e:
            if k==2:raise
            time.sleep(4*(k+1))
def sha(b):return hashlib.sha256(b).hexdigest()
def archive(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        members={}
        for info in z.infolist():
            if info.is_dir():continue
            name=Path(info.filename).name
            if name in members or info.file_size>1_000_000_000:raise ValueError("ambiguous or oversized member")
            h=hashlib.sha256()
            with z.open(info) as f:
                for chunk in iter(lambda:f.read(2**20),b""):h.update(chunk)
            members[name]={"bytes":info.file_size,"sha256":h.hexdigest()}
        return {"sha256":sha(b),"bytes":len(b),"members":members,"exact_used_archive_match":sha(b)==WCVP}
def audit():
    out={"expected_WCVP_SHA256":WCVP,"public_records":{},"raw_data_exported":False}
    for key,url in URLS.items():
        try:
            raw=fetch(url,120_000_000 if key.startswith("kew") else 8_000_000)
            if key.startswith("kew"):
                row=archive(raw)
            else:
                x=json.loads(raw);m=x.get("metadata",x)
                row={"record_id":x.get("id"),"doi":x.get("doi",m.get("doi",m.get("identifier"))),
                     "title":m.get("title"),"version":m.get("version",x.get("versionNumber")),
                     "publication_date":m.get("publication_date",x.get("publicationDate")),
                     "license":m.get("license",x.get("license")),"rights":m.get("rights"),
                     "files":[{"key":f.get("key"),"checksum":f.get("checksum"),"size":f.get("size")} for f in x.get("files",[])],
                     "metadata_sha256":sha(raw)}
            row["status"]="retrieved";row["url"]=url;out["public_records"][key]=row
        except Exception as e:
            out["public_records"][key]={"url":url,"status":"unresolved","error_type":type(e).__name__,"detail":str(e)[:500]}
    a=out["public_records"]["kew_v16"];b=out["public_records"]["kew_sftp"]
    out["catalogue_archive_exact_used_match"]=bool(a.get("exact_used_archive_match"))
    out["sftp_archive_exact_used_match"]=bool(b.get("exact_used_archive_match"))
    out["catalogue_sftp_member_match"]=a.get("members")==b.get("members") if a.get("status")==b.get("status")=="retrieved" else None
    out["catalogue_v16_member_equivalence_to_used"]=bool(a.get("exact_used_archive_match") or (b.get("exact_used_archive_match") and out["catalogue_sftp_member_match"]))
    return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    x=audit();a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(x,indent=2,allow_nan=False)+"\n")
    print("PUBLISHER_VERSION_AUDIT_RESULT",json.dumps(x,allow_nan=False),flush=True)
