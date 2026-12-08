#!/usr/bin/env python3
"""Install a verified Chief Time release for a user. No provider login or activation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
MANAGED="# chief-time managed launcher\n"
NATIVE=("agents","claude","codex")
def digest(data):return hashlib.sha256(data).hexdigest()

def path_for(home,env,default):
    return Path(os.environ.get(env,str(home/default))).expanduser().resolve()

def check_manifest(root):
    p=root/"MANIFEST.json"
    if not p.is_file():raise ValueError("install from a built release, not a mutable checkout")
    m=json.loads(p.read_text())
    if m.get("product")!="chief-time" or m.get("format")!=1 or not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z.-]{0,63}",m.get("version","")):
        raise ValueError("unsupported release manifest")
    files=m.get("files")
    if not isinstance(files,dict):raise ValueError("invalid release files")
    for name,checksum in files.items():
        path=Path(name)
        if path.is_absolute() or ".." in path.parts or not re.fullmatch(r"[a-zA-Z0-9._/-]+",name):
            raise ValueError("invalid release filename")
        item=root/path
        if not item.is_file() or item.is_symlink() or digest(item.read_bytes())!=checksum:
            raise ValueError("release checksum mismatch: "+name)
    for required in ("VERSION","SKILL.md","scripts/chief.py","tools/hc-session","herdr/main.js","install.py"):
        if required not in files:raise ValueError("incomplete release: "+required)
    if (root/"VERSION").read_text().strip()!=m["version"]:raise ValueError("release version mismatch")
    if not isinstance(m.get('profile_schema'),int) or m['profile_schema']<1:raise ValueError('missing profile schema compatibility')
    return m

def replace_symlink(path,target,allowed):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.is_symlink():
        if path.resolve() not in allowed:raise ValueError("refusing to replace foreign skill: "+str(path))
    elif path.exists():raise ValueError("refusing to overwrite existing path: "+str(path))
    tmp=path.parent/("."+path.name+".chief-next-"+str(os.getpid()))
    try:tmp.symlink_to(target);os.replace(tmp,path)
    finally:
        if tmp.is_symlink():tmp.unlink()

def ensure_stopped(state,max_schema):
    if not state.exists():return
    for dbfile in state.glob("*/chief.db"):
        con=sqlite3.connect("file:"+str(dbfile)+"?mode=ro",uri=True)
        try:
            row=con.execute("SELECT mode FROM chief WHERE slot=1").fetchone()
            version=con.execute("PRAGMA user_version").fetchone()[0]
        finally:con.close()
        if version>max_schema:raise ValueError("release cannot read newer profile schema: "+str(dbfile.parent))
        if row and row[0]!="stopped":raise ValueError("stop the active profile before upgrading: "+str(dbfile.parent))
        # A stopped profile may still have an in-flight driver.
        import fcntl
        with (dbfile.parent/"driver.lock").open("a") as f:
            try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError("driver still running: "+str(dbfile.parent))

def write_atomic(path,body,mode):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name);f.write(body)
    try:os.chmod(temp,mode);os.replace(temp,path)
    finally:
        if temp.exists():temp.unlink()

def install(root=ROOT,home=None,data_dir=None,bin_dir=None,state_dir=None,replace_source=None,desktop=False,desktop_only=False,
            machine="",remote_script=None,profile_root=None,app_home=None):
    if sys.version_info<(3,10):raise ValueError("Python 3.10 or newer required")
    manifest=check_manifest(root)
    home=Path(home or Path.home()).expanduser().resolve()
    explicit_home=home!=Path.home().resolve()
    data=Path(data_dir).expanduser().resolve() if data_dir else (home/".local/share/chief-time" if explicit_home else path_for(home,"XDG_DATA_HOME",Path(".local/share"))/"chief-time")
    bins=Path(bin_dir).expanduser().resolve() if bin_dir else home/".local/bin"
    state=Path(state_dir).expanduser().resolve() if state_dir else (home/".local/state/chief" if explicit_home else path_for(home,"XDG_STATE_HOME",Path(".local/state"))/"chief")
    if not desktop_only:
        ensure_stopped(state,manifest['profile_schema'])
    code_id=digest((root/"MANIFEST.json").read_bytes())[:12]
    dest=data/"releases"/(manifest["version"]+"-"+code_id)
    current=data/"current"
    # Preflight all ownership before changing active install.
    old=current.resolve() if current.is_symlink() else None
    allowed={dest.resolve()}
    if old:allowed.add(old)
    if replace_source:allowed.add(Path(replace_source).expanduser().resolve())
    native=[home/("."+name)/"skills/chief-time" for name in NATIVE]
    if not desktop_only:
        if current.exists() and not current.is_symlink():raise ValueError("current is not a managed symlink")
        for p in native:
            if p.is_symlink() and p.resolve() in allowed:continue
            if p.exists() or p.is_symlink():raise ValueError("foreign native skill: "+str(p))
        launcher=bins/"chief-time"
        if launcher.exists() and (not launcher.is_file() or MANAGED.strip() not in launcher.read_text(errors="ignore")[:150]):
            raise ValueError("foreign chief-time executable")
    dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if dest.exists():
        check_manifest(dest)
        if (dest/"MANIFEST.json").read_bytes()!=(root/"MANIFEST.json").read_bytes():raise ValueError("release directory collision")
    else:
        with tempfile.TemporaryDirectory(dir=dest.parent,prefix=".release-") as d:
            tmp=Path(d)/"chief-time";tmp.mkdir()
            for name in manifest["files"]:
                target=tmp/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(root/name,target)
                if name=="tools/hc-session":target.chmod(0o755)
            shutil.copy2(root/"MANIFEST.json",tmp/"MANIFEST.json")
            check_manifest(tmp)
            tmp.rename(dest)
    replace_symlink(current,dest,allowed)
    # Stable user-facing launch path and native skill discovery. No modification
    # of a global runtime configuration, no copied credential or user state.
    if not desktop_only:
        import shlex
        script=current/"scripts/chief.py"
        body="#!/bin/sh\n"+MANAGED+'export PYTHONDONTWRITEBYTECODE=1\n'
        body+='export PATH='+shlex.quote(str(bins))+':"$PATH"\n'
        body+='if [ -z "${CHIEF_HOME:-}" ]; then CHIEF_HOME='+shlex.quote(str(state/"default"))+'; fi\nexport CHIEF_HOME\n'
        body+='exec '+shlex.quote(sys.executable)+' -B '+shlex.quote(str(script))+' "$@"\n'
        write_atomic(bins/"chief-time",body.encode(),0o755)
        for p in native:replace_symlink(p,current,allowed|{dest.resolve()})
    if desktop or desktop_only:
        # For a remote desktop, only deploy the presentation; all profile
        # state and provider settings remain on the selected Chief host.
        script=remote_script or str(current/"scripts/chief.py")
        if not Path(script).is_absolute():raise ValueError("remote script must be absolute on Chief host")
        host_profile=profile_root or (str(state/"default") if not machine else "~/.local/state/chief/default")
        app=Path(app_home or home/".config/herdr-app").expanduser().resolve()
        target=app/"mods/chief-time"
        if target.exists():
            # The previous explicitly installed mod is ours only if it has the
            # expected entry/manifest, not an unrelated folder.
            if not (target/"mod.json").is_file() or not (target/"main.js").is_file() or "Chief Time" not in (target/"main.js").read_text():
                raise ValueError("foreign Chief mod directory")
        target.mkdir(parents=True,exist_ok=True)
        for n in ("main.js","mod.json"):write_atomic(target/n,(current/"herdr"/n).read_bytes(),0o644)
        config="export default "+json.dumps({"machine":machine,"script":script,"root":host_profile},ensure_ascii=False)+";\n"
        write_atomic(target/"config.js",config.encode(),0o600)
    return {"version":manifest["version"],"release":str(dest),"current":str(current),
            "cli":None if desktop_only else str(bins/"chief-time"),"state_root":None if desktop_only else str(state),
            "desktop":desktop or desktop_only,"activated":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home");p.add_argument("--data-dir");p.add_argument("--bin-dir");p.add_argument("--state-dir")
    p.add_argument("--replace-source",help="explicitly authorized old development Skill path")
    p.add_argument("--desktop",action="store_true");p.add_argument("--desktop-only",action="store_true")
    p.add_argument("--machine",default="");p.add_argument("--remote-script");p.add_argument("--profile-root");p.add_argument("--app-home")
    a=p.parse_args()
    if a.machine and not a.remote_script:p.error("--machine requires --remote-script on the Chief host")
    try:print(json.dumps(install(**vars(a)),ensure_ascii=False,indent=2))
    except (ValueError,OSError,sqlite3.Error) as e:p.exit(2,"install: "+str(e)+"\n")
