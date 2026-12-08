#!/usr/bin/env python3
"""Install only the Chief Time Herdr mod; leave layouts, shortcuts and other mods alone."""
import argparse
import json
import shutil
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--machine",default="")
    p.add_argument("--script",required=True)
    p.add_argument("--root",default="~/.local/state/chief/default")
    p.add_argument("--app-home",default="~/.config/herdr-app")
    p.add_argument("--update",action="store_true")
    a=p.parse_args()
    src=Path(__file__).resolve().parents[1]/"herdr"
    dst=Path(a.app_home).expanduser()/"mods/chief-time"
    if not Path(a.script).is_absolute():p.error("--script must be an absolute path on the Chief host")
    if dst.exists() and not a.update:p.error("Chief mod already exists; use --update explicitly")
    dst.mkdir(parents=True,exist_ok=True)
    for name in ("main.js","mod.json"):
        shutil.copy2(src/name,dst/name)
    (dst/"config.js").write_text("export default "+json.dumps({"machine":a.machine,"script":a.script,"root":a.root},ensure_ascii=False)+";\n")
    print(dst)
if __name__=="__main__":main()
