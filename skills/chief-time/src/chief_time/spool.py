"""Remote Worker spool: one JSON record per message on the Worker's own machine.

Stdlib only and import-free of the package: the Chief runs this file's source
on the Worker's machine as `hc exec --on M -- python3 -B -c SOURCE PROFILE MEMBER`.
"""
import json
import os
from pathlib import Path
import re
import sys

SAFE = re.compile(r"[A-Za-z0-9_-]{1,80}")
# shortcut: the reader returns only the newest records and never prunes files; add pruning if a spool grows large.
NEWEST = 200


def directory(profile):
    if not SAFE.fullmatch(profile or ""):
        raise ValueError("invalid profile id")
    return Path.home() / ".local/state/chief/spool" / profile


def write(profile, record):
    d = directory(profile)
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(d, 0o700)
    path = d / (record["message_id"] + ".json")
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        same = ("body", "kind", "reply_to", "terminal")
        if any(old.get(k) != record.get(k) for k in same):
            raise ValueError("message id belongs to different content")
        return old
    tmp = d / ("." + record["message_id"] + ".tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return record


def read(profile, member):
    d = directory(profile)
    records = []
    for path in sorted(d.glob("*.json")) if d.is_dir() else ():
        try:
            r = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(r, dict) and isinstance(r.get("terminal"), dict) and r["terminal"].get("member") == member:
            records.append(r)
    records.sort(key=lambda r: (r["created"] if isinstance(r.get("created"), (int, float)) else 0, str(r.get("message_id"))))
    return records[-NEWEST:]


if __name__ == "__main__":
    print(json.dumps(read(sys.argv[1], sys.argv[2]), ensure_ascii=False))
