#!/usr/bin/env python3
"""Prepare an atomic Git Data publication without config, credentials or checkout.

The caller supplies a pinned Git commit, complete recursive tree and exact
catalog bytes, then uses its existing authorized repository transport.
Only catalog-live/index-on-build sites can use this lightweight plan.
"""

import argparse
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import quote, urlsplit

from catalog import (CATALOG_PATH, PagesError, normalize_catalog,
                     relative_path, unique_json_fields, update_catalog, validate_catalog)
from navigation import MissingBaseURL, prepare_html, report_details
from publication_review import (DEVELOPMENT_CATEGORY, require_review, review_inputs,
                                scan_development_report, scan_text)
from to_pages import (FOLIO_AUDIT_PATH, FOLIO_CATALOG_PATH, MAX_FILE_BYTES, METADATA_OPTIONS,
                      require_standard_target, source_files)


OID = re.compile(r"[0-9a-f]{40}")
SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
REGULAR = {"100644", "100755"}


def blob_oid(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def pinned_entries(commit, tree):
    if not isinstance(commit, dict) or not isinstance(tree, dict):
        raise PagesError("Expected pinned commit and recursive tree objects")
    head = commit.get("sha")
    root = commit.get("tree")
    if not isinstance(root, dict):
        raise PagesError("Pinned commit must include its tree")
    base_tree = root.get("sha")
    if (not isinstance(head, str) or not OID.fullmatch(head)
            or not isinstance(base_tree, str) or not OID.fullmatch(base_tree)
            or tree.get("sha") != base_tree or tree.get("truncated") is not False
            or not isinstance(tree.get("tree"), list)):
        raise PagesError("Recursive tree must be complete and match the pinned commit")
    entries = {}
    for entry in tree["tree"]:
        if not isinstance(entry, dict):
            raise PagesError("Invalid Git tree entry")
        path, mode, kind, sha = (entry.get(key) for key in ("path", "mode", "type", "sha"))
        if (not isinstance(path, str) or not path or path in entries
                or any(part in ("", ".", "..") for part in path.split("/"))
                or (mode, kind) not in {("040000", "tree"), ("100644", "blob"),
                                        ("100755", "blob"), ("120000", "blob"), ("160000", "commit")}
                or not isinstance(sha, str) or not OID.fullmatch(sha)):
            raise PagesError("Invalid or duplicate Git tree entry")
        entries[path] = entry
    return head, base_tree, entries


def parents(path):
    parts = path.split("/")
    return ("/".join(parts[:i]) for i in range(1, len(parts)))


def regular_entry(entries, path):
    entry = entries.get(path)
    return (entry is not None and entry["mode"] in REGULAR
            and all(entries.get(p, {}).get("mode") == "040000" for p in parents(path)))


def check_destination(entries, path):
    for p in parents(path):
        if p in entries and entries[p]["mode"] != "040000":
            raise PagesError("Destination has a linked or non-directory ancestor")
    if path in entries and not regular_entry(entries, path):
        raise PagesError("Destination is not a regular file")


def site_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment or parsed.port not in (None, 443)):
        raise PagesError("Use the confirmed HTTPS site base URL")
    return value.rstrip("/")


def prepare(commit, tree, catalog_bytes, files, *, base_url, destination,
            metadata, replace=False, reviewed_assets=None, folio_audit_bytes=None):
    base_url = site_url(base_url)
    require_standard_target(base_url)
    head, base_tree, entries = pinned_entries(commit, tree)
    audit_path = FOLIO_AUDIT_PATH.as_posix()
    shared_folio_catalog = (FOLIO_CATALOG_PATH.as_posix() not in entries
                            and "folio/build.py" in entries and audit_path in entries)
    if shared_folio_catalog:
        audit_entry = entries[audit_path]
        if (folio_audit_bytes is None or not regular_entry(entries, audit_path)
                or audit_entry["sha"] != blob_oid(folio_audit_bytes)):
            raise PagesError("Folio publication requires the pinned .to-pages/folio-audit.json bytes")
    catalog_path = CATALOG_PATH.as_posix()
    if (not regular_entry(entries, catalog_path)
            or entries[catalog_path]["sha"] != blob_oid(catalog_bytes)):
        raise PagesError("Catalog bytes must match the pinned Git tree")
    try:
        original = json.loads(catalog_bytes.decode("utf-8"), object_pairs_hook=unique_json_fields)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise PagesError("Catalog snapshot must be valid UTF-8 JSON") from exc
    if not isinstance(original, dict) or not isinstance(original.get("output_dir"), str):
        raise PagesError("Invalid catalog snapshot")
    output_dir = relative_path(original["output_dir"], allow_root=True)
    def full(path):
        return (PurePosixPath(output_dir) / path).as_posix()
    validate_catalog(original, has_entry=lambda p: regular_entry(entries, full(p + "/index.html")))
    catalog = normalize_catalog(json.loads(catalog_bytes))
    destination = relative_path(destination)
    if not destination.startswith("reports/") or not all(
            SEGMENT.fullmatch(part) for part in destination.split("/")):
        raise PagesError("Repository publication requires a safe reports/ path")
    metadata = {key: metadata.get(key) for key in METADATA_OPTIONS}
    versions = [(topic, version) for topic in catalog["topics"] for version in topic["versions"]]
    if any(v["path"] != destination and (v["path"].startswith(destination + "/")
                                        or destination.startswith(v["path"] + "/"))
           for _, v in versions):
        raise PagesError("Report path overlaps another catalog version")
    existing = next((v for _, v in versions if v["path"] == destination), None)
    development = metadata["category"] == DEVELOPMENT_CATEGORY or any(
        topic["category"] == DEVELOPMENT_CATEGORY and
        (topic["id"] == metadata["topic"] or version["path"] == destination)
        for topic, version in versions)
    if "index.html" not in files:
        raise PagesError("Repository publication requires existing HTML")
    for name, data in files.items():
        relative_path(name)
        if not all(SEGMENT.fullmatch(part) for part in name.split("/")):
            raise PagesError("Unsafe report resource path")
        if any(part in files for part in parents(name)):
            raise PagesError("Report resource conflicts with another file")
        if len(data) > MAX_FILE_BYTES:
            raise PagesError("Report asset exceeds 25 MiB")
    require_review(review_inputs(files, [destination, *metadata.values()],
                                 development_report=development), reviewed_assets)
    prepared = {}
    for name, data in files.items():
        if Path(name).suffix.lower() in (".html", ".htm"):
            try:
                data = prepare_html(data, base_url)
            except (UnicodeDecodeError, MissingBaseURL) as exc:
                raise PagesError("Cannot prepare report HTML") from exc
        if len(data) > MAX_FILE_BYTES:
            raise PagesError("Prepared report asset exceeds 25 MiB")
        prepared[name] = data

    prefix = full(destination) + "/"
    present = {path[len(prefix):] for path, entry in entries.items()
               if path.startswith(prefix) and entry["type"] != "tree"}
    if present and existing is None:
        raise PagesError("Unregistered destination already exists; choose a new report path")
    if present - set(prepared):
        raise PagesError("Report contains omitted existing resources; supply complete resources or choose a new version")
    changes = {}
    for name, data in prepared.items():
        path = prefix + name
        check_destination(entries, path)
        if entries.get(path, {}).get("sha") != blob_oid(data):
            changes[path] = data
    if existing is not None and changes and not replace:
        raise PagesError("Report already exists; use --replace or a new version path")

    title, description = report_details(prepared["index.html"], destination)
    scan_text(title, "report title")
    scan_text(description, "report description")
    if development:
        scan_development_report(prepared, [destination, title, description, *metadata.values()])
    publication = update_catalog(catalog, destination, prepared, changed=bool(changes),
                                 title=title, description=description, metadata=metadata)
    if shared_folio_catalog:
        try:
            audit = json.loads(folio_audit_bytes.decode("utf-8"))
            audit_entries = audit["versions"]
            if audit.get("schema") != 1 or not isinstance(audit_entries, list):
                raise ValueError("invalid Folio audit")
            report_path = destination + "/index.html"
            matches = [entry for entry in audit_entries if entry.get("path") == report_path]
            if len(matches) > 1:
                raise ValueError("duplicate Folio audit path")
            digest = hashlib.sha256(prepared["index.html"]).hexdigest()
            if matches:
                matches[0]["sha256"] = digest
            else:
                audit_entries.append({"action": "new-publication", "path": report_path, "sha256": digest})
            audit_data = (json.dumps(audit, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            if audit_data != folio_audit_bytes:
                changes[audit_path] = audit_data
        except (UnicodeDecodeError, KeyError, TypeError, ValueError) as exc:
            raise PagesError("Cannot update Folio audit") from exc
    if development:
        topic = next(t for t in catalog["topics"] if t["id"] == publication["topic"])
        values = [topic[field] for field in ("id", "title", "description", "project", "collection")]
        values.extend(v[field] for v in topic["versions"] for field in ("path", "label", "summary"))
        scan_development_report({}, values)

    normalize_catalog(catalog)
    validate_catalog(catalog, has_entry=lambda p: (
        full(p + "/index.html") in changes or regular_entry(entries, full(p + "/index.html"))))
    if original != catalog:
        changes[catalog_path] = (json.dumps(catalog, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    elements, blobs = [], []
    for path, data in sorted(changes.items()):
        entry = {"path": path, "mode": "100644", "type": "blob"}
        try:
            content = data.decode("utf-8")
            if "\x00" in content:
                raise UnicodeError("binary resource")
            entry["content"] = content
        except UnicodeError:
            sha = blob_oid(data)
            blobs.append({"sha": sha, "encoding": "base64",
                          "content": base64.b64encode(data).decode("ascii")})
            entry["sha"] = sha
        elements.append(entry)
    return {"status": "planned" if elements else "unchanged", "base_commit": head,
            "base_tree": base_tree, "tree_elements": elements, "blobs": blobs,
            "publication": publication, "url": base_url + "/" + quote(destination, safe="/") + "/",
            "homepage": "live_catalog_on_deploy", "deployment": "not_started", "share": "not_requested"}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    for arg in ("commit-json", "tree-json", "catalog-json"):
        ap.add_argument("--" + arg, type=Path, required=True)
    ap.add_argument("--folio-audit-json", type=Path)
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--path", required=True)
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--reviewed-assets", type=Path)
    ap.add_argument("--out", type=Path)
    for option, help_text in METADATA_OPTIONS.items():
        ap.add_argument("--" + option, help=help_text)
    args = ap.parse_args()
    source = args.source.expanduser()
    if not ((source.is_file() and source.suffix.lower() in (".html", ".htm"))
            or (source.is_dir() and (source / "index.html").is_file())):
        raise PagesError("Use an existing HTML file or static directory with index.html")
    if args.out and (args.out.resolve() == source.resolve()
                     or (source.is_dir() and args.out.resolve().is_relative_to(source.resolve()))):
        raise PagesError("Keep plan output outside the source report")
    if args.reviewed_assets and source.is_dir() and args.reviewed_assets.resolve().is_relative_to(source.resolve()):
        raise PagesError("Keep review manifest outside the source report")
    plan = prepare(json.loads(args.commit_json.read_text(encoding="utf-8")),
                   json.loads(args.tree_json.read_text(encoding="utf-8")),
                   args.catalog_json.read_bytes(), source_files(source),
                   base_url=args.base_url, destination=args.path,
                   metadata={key: getattr(args, key) for key in METADATA_OPTIONS},
                   replace=args.replace, reviewed_assets=args.reviewed_assets,
                   folio_audit_bytes=(args.folio_audit_json.read_bytes() if args.folio_audit_json else None))
    output = json.dumps(plan, ensure_ascii=False) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf-8") as handle:
            handle.write(output)
        print(json.dumps({"status": plan["status"], "plan_path": str(args.out),
                          "publication": plan["publication"]}, ensure_ascii=False))
    else:
        print(output, end="")


if __name__ == "__main__":
    try:
        main()
    except (PagesError, OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc) if isinstance(exc, PagesError)
                          else "Cannot read or write publication snapshot"}, ensure_ascii=False))
        sys.exit(1)
