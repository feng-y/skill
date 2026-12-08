#!/usr/bin/env python3
"""Build a deterministic, credential-free Chief Time source release."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile

ROOT=Path(__file__).resolve().parent
DIRECTORIES=("agents","references","scripts","herdr","tools")
FILES=("VERSION","SKILL.md","README.md","install.py","release.py")
def payload(root=ROOT):
    paths=[root/p for p in FILES]
    for folder in DIRECTORIES:
        paths.extend(p for p in (root/folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc"))
    paths=sorted(set(paths))
    if any(p.is_symlink() for p in paths):raise ValueError("release payload cannot contain symlinks")
    return {str(p.relative_to(root)):p.read_bytes() for p in paths}

def build(output):
    data=payload()
    version=data["VERSION"].decode().strip()
    manifest={"product":"chief-time","version":version,"format":1,"python":">=3.10","profile_schema":5,
              "files":{k:hashlib.sha256(v).hexdigest() for k,v in data.items()}}
    data["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True,indent=2)+"\n").encode()
    output=Path(output).expanduser().resolve();output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("xb") as f,gzip.GzipFile(filename="",mode="wb",fileobj=f,mtime=0) as g,tarfile.open(fileobj=g,mode="w",format=tarfile.PAX_FORMAT) as t:
        for name,body in sorted(data.items()):
            info=tarfile.TarInfo("chief-time/"+name)
            info.size=len(body);info.mode=0o755 if name.endswith(".py") or name=="tools/hc-session" else 0o644
            info.uid=info.gid=0;info.uname=info.gname="";info.mtime=0
            t.addfile(info,io.BytesIO(body))
    return {"archive":str(output),"version":version,"sha256":hashlib.sha256(output.read_bytes()).hexdigest(),"files":len(data)}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output");a=p.parse_args()
    print(json.dumps(build(a.output),indent=2))
