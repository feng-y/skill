"""Prepare a private Pages Direct Upload bundle, without credentials or network."""

import hashlib
from html import escape
import io
import json
import os
from pathlib import Path
import re
import stat
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from catalog import PagesError
from publication_review import require_review, review_inputs

LIMIT = 64 * 1024 * 1024
ENTRY = re.compile(r"reports/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*")
ASSET = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*")
EXTENSIONS = {".html", ".htm", ".css", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".txt", ".json", ".pdf"}
ROUTE = {"version": 1, "include": ["/*"], "exclude": []}


def safe_name(name):
    return ASSET.fullmatch(name) and all(part not in (".", "..") for part in name.split("/"))


def load_approved_bundle(path, digest):
    with path.open("rb") as f:
        blob = f.read(LIMIT + 1)
    if len(blob) > LIMIT or hashlib.sha256(blob).hexdigest() != digest:
        raise PagesError("Base must match the SHA-256 of your last successfully deployed private bundle")
    try:
        with ZipFile(io.BytesIO(blob)) as z:
            entries = z.infolist()
            names = [item.filename for item in entries]
            if (len(names) != len(set(names)) or sum(e.file_size for e in entries) > LIMIT
                or any(not safe_name(e.filename) or stat.S_ISLNK(e.external_attr >> 16) for e in entries)):
                raise PagesError("Base archive contains unsafe entries or exceeds size limit")
            data = {name: z.read(name) for name in names}
        if not data["_worker.js"] or json.loads(data["_routes.json"]) != ROUTE:
            raise PagesError("Base does not contain the approved all-path authentication Worker")
        reports = json.loads(data["reports/catalog.json"])["reports"]
        if not isinstance(reports, list) or any(
            not isinstance(row, dict) or type(row.get("path")) is not str or
            not row["path"].endswith("/index.html") or row["path"] not in data or
            not ENTRY.fullmatch(row["path"][:-len("/index.html")]) for row in reports
        ):
            raise PagesError("Base catalogue must point to report entries in the archive")
        return data, reports
    except (BadZipFile, KeyError, TypeError, ValueError, RuntimeError) as exc:
        if isinstance(exc, PagesError):
            raise
        raise PagesError("Cannot read the private base archive and catalogue") from exc


def prepare_bundle(*, base, digest, files, destination, output, reviewed_assets=None):
    if not ENTRY.fullmatch(destination):
        raise PagesError("Use a new reports/<slug> path containing only letters, digits, hyphens and underscores")
    if any(not safe_name(name) or Path(name).name.lower() == "_routes.json"
           or Path(name).suffix.lower() not in EXTENSIONS
           for name in files):
        raise PagesError("Unsupported report asset name or type; no scripts or Cloudflare control files")
    if "index.html" not in files:
        raise PagesError("Report is missing index.html")
    require_review(review_inputs(files, (destination,)), reviewed_assets)
    assets, reports = load_approved_bundle(base, digest)
    prefix = destination + "/"
    if any(n.lower() == destination.lower() or n.lower().startswith(prefix.lower())
           or destination.lower().startswith(n.lower() + "/") for n in assets):
        raise PagesError("Report path already exists or overlaps another report")
    if any(destination.startswith(row["path"][:-len("index.html")]) for row in reports):
        raise PagesError("Report path overlaps an existing report")
    assets.update({prefix + name: body for name, body in files.items()})
    reports.append({"path": prefix + "index.html"})
    assets["reports/catalog.json"] = (json.dumps({"reports": reports}, ensure_ascii=False) + "\n").encode()
    links = "\n".join(f'<li><a href="/{escape(row["path"][:-10], quote=True)}">{escape(row["path"][8:-11])}</a></li>'
                      for row in reports)
    # Pages falls back to the homepage on unknown paths without a 404 page.
    assets.setdefault("404.html", b"<!doctype html><meta charset=utf-8><title>Not found</title>")
    assets["index.html"] = ('<!doctype html><meta charset="utf-8"><title>报告</title>'
                            '<meta name="viewport" content="width=device-width,initial-scale=1">'
                            f'<h1>报告</h1><ul>{links}</ul>\n').encode()
    if sum(map(len, assets.values())) > LIMIT:
        raise PagesError("Publish bundle exceeds the size limit")
    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
        for name, data in sorted(assets.items()):
            z.writestr(name, data)
    archive = buf.getvalue()
    # A new file only. Never overwrite the retained deployment snapshot.
    with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(archive)
    return {"status": "bundle_prepared_not_deployed", "sha256": hashlib.sha256(archive).hexdigest(),
            "entry": prefix + "index.html", "reports": len(reports)}
