#!/usr/bin/env python3
"""Publish static reports through GitHub to a Git-connected Cloudflare site."""

import argparse
import base64
import hashlib
import fcntl
from datetime import datetime, timezone
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit, urlencode
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler

from catalog import (
    CATALOG_PATH, PagesError, directory_path, exact_entry, load_catalog, relative_path, update_catalog, write_catalog,
)
from navigation import MissingBaseURL, HOME_PREFIX, HOME_PREFIX_CRLF, prepare_html, render_homepage, report_details
from publication_review import (DEVELOPMENT_CATEGORY, require_review, review_inputs,
                                scan_development_report, scan_text)


MAX_FILE_BYTES = 25 * 1024 * 1024
HOMEPAGE_REFRESH_PATH = Path(".to-pages/homepage-refresh.json")
FOLIO_CATALOG_PATH = Path(".to-pages/folio-catalog.json")
FOLIO_AUDIT_PATH = Path(".to-pages/folio-audit.json")
DEFAULT_HOMEPAGE_REFRESH_HOURS = 6
METADATA_OPTIONS = {
    "topic": "Stable topic id",
    "title": "Topic title",
    "category": "Topic category",
    "project": "Topic project",
    "collection": "Collection within the project; omitted values inherit the recorded collection",
    "version": "Version label",
    "summary": "Version change summary",
}


def private_file(path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PagesError("Credential files must be owned by this user and chmod 600")


def load_config(path):
    try:
        config = json.loads(path.read_text())
        github = config["github"]
        cloudflare = config["cloudflare"]
        repo = github["repo"]
        if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo):
            raise PagesError("github.repo must be owner/name")
        branch = github.get("branch", "main")
        if not isinstance(branch, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", branch):
            raise PagesError("Invalid github.branch")
        result = subprocess.run(["git", "check-ref-format", "--branch", branch], capture_output=True)
        if result.returncode:
            raise PagesError("Invalid github.branch")
        sources = [key for key in ("token", "token_file", "token_env") if key in github]
        if len(sources) > 1:
            raise PagesError("Choose one of github.token, token_file, or token_env")
        if "token" in github:
            private_file(path)
            token = github["token"]
        elif "token_file" in github:
            token_path = Path(github["token_file"]).expanduser()
            if not token_path.is_absolute():
                token_path = path.parent / token_path
            private_file(token_path)
            token = token_path.read_text().strip()
        else:
            env_name = github.get("token_env", "GITHUB_TOKEN")
            token = os.environ.get(env_name, "")
        if not isinstance(token, str) or not token.strip() or any(c.isspace() for c in token):
            raise PagesError("GitHub token missing or malformed; load its configured environment or file")
        base_url = cloudflare.get("base_url", "").rstrip("/")
        url = urlsplit(base_url)
        if base_url and (url.scheme != "https" or not url.hostname or url.username
                         or url.password or url.query or url.fragment or url.port not in (None, 443)):
            raise PagesError("cloudflare.base_url must be an HTTPS site URL without credentials or query")
        private_site = cloudflare.get("private", False)
        if not isinstance(private_site, bool):
            raise PagesError("cloudflare.private must be a boolean")
        password_sources = [k for k in ("private_password_env", "private_password_file") if k in cloudflare]
        if len(password_sources) > 1 or "private_password" in cloudflare:
            raise PagesError("Choose one private_password_env or private_password_file; no plaintext configuration")
        private_password = None
        if password_sources:
            if not base_url or url.path not in ("", "/"):
                raise PagesError("Private Worker verification requires the HTTPS owner origin as base_url")
            if "private_password_env" in cloudflare:
                name = cloudflare["private_password_env"]
                if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                    raise PagesError("Invalid private password environment variable name")
                private_password = os.environ.get(name) or None
            else:
                password_path = Path(cloudflare["private_password_file"]).expanduser()
                if not password_path.is_absolute():
                    password_path = path.parent / password_path
                if password_path.exists():
                    private_file(password_path)
                    private_password = password_path.read_text(encoding="utf-8").rstrip("\r\n") or None
            if private_password is not None and (not isinstance(private_password, str) or not 16 <= len(private_password) <= 512):
                raise PagesError("Private site password missing or malformed")
        refresh_hours = cloudflare.get("homepage_refresh_hours", DEFAULT_HOMEPAGE_REFRESH_HOURS)
        if type(refresh_hours) is not int or not 0 <= refresh_hours <= 168:
            raise PagesError("cloudflare.homepage_refresh_hours must be an integer from 0 to 168")
        return {"repo": repo, "branch": branch, "token": token,
                "homepage_refresh_hours": refresh_hours,
                "private_site": private_site or bool(password_sources),
                "private_password": private_password, "base_url": base_url,
                "cache_dir": None if os.environ.get("TO_PAGES_NO_CACHE") == "1" else
                    path.resolve().parent / "cache" / hashlib.sha256((repo + "\0" + branch).encode()).hexdigest(),
                "output_dir": relative_path(cloudflare.get("output_dir", "public"), allow_root=True)}
    except (KeyError, TypeError, ValueError, AttributeError, OSError) as exc:
        raise PagesError("Cannot read configuration; check JSON fields and credential file access") from exc


def markdown_bytes(data, assets=()):
    try:
        from render_markdown import render_document
        text = data.decode("utf-8")
        # The syntax highlighter can split tokens across spans. Scan the original
        # Markdown as well as the generated publication bytes.
        scan_text(text, "Markdown source")
        return render_document(text, assets=assets).encode("utf-8")
    except (UnicodeError, ValueError) as exc:
        raise PagesError(str(exc)) from exc


def source_files(source):
    if source.is_symlink():
        raise PagesError("Source symlinks are not supported")
    if source.is_file():
        if source.suffix.lower() == ".md":
            files = {"index.html": markdown_bytes(source.read_bytes())}
        elif source.suffix.lower() in (".html", ".htm"):
            files = {"index.html": source.read_bytes()}
        else:
            raise PagesError("Single-file source must be HTML or Markdown")
    elif source.is_dir():
        files = {}
        for item in sorted(source.rglob("*")):
            if item.is_symlink():
                raise PagesError("Source directory contains a symlink")
            if item.is_file():
                name = relative_path(item.relative_to(source).as_posix())
                if item.suffix.lower() in (".pem", ".key", ".p12", ".pfx"):
                    raise PagesError("Source directory contains a credential-like file")
                files[name] = item.read_bytes()
        if "index.html" not in files:
            if "index.md" not in files:
                raise PagesError("Static directory must contain index.html or index.md")
            markdown = files.pop("index.md")
            files["index.html"] = markdown_bytes(markdown, assets=files)
    else:
        raise PagesError("Source does not exist")
    if any(len(data) > MAX_FILE_BYTES for data in files.values()):
        raise PagesError("Cloudflare Pages assets must not exceed 25 MiB per file")
    return files


def github_read(config, endpoint):
    request = Request("https://api.github.com/" + endpoint, headers={
        "Authorization": "Bearer " + config["token"],
        "Accept": "application/vnd.github+json", "User-Agent": "to-pages"})
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        raise PagesError("GitHub read returned HTTP %s; check target repository and token access" % exc.code) from exc
    except (URLError, TimeoutError) as exc:
        raise PagesError("GitHub read failed; check network connectivity") from exc


def git(config, directory, env, *args):
    result = subprocess.run(["git", "--literal-pathspecs", "-c", "http.version=HTTP/1.1",
                             "-c", "credential.helper=", "-c", "core.hooksPath=/dev/null",
                             "-C", str(directory), *args], env=env, capture_output=True, text=True)
    if result.returncode:
        detail = result.stderr.replace(config["token"], "[REDACTED]").strip()
        raise PagesError("git %s failed: %s" % (args[0], detail))
    return result.stdout.strip()


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PagesError("to-pages cache directories must be private and owned by this user")


@contextmanager
def cache_lock(cache):
    private_directory(cache.parent)
    private_directory(cache)
    fd = os.open(cache / "lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PagesError("to-pages cache lock must be private and owned by this user")
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


@contextmanager
def cached_checkout(config, root, env):
    """Keep a private Git object store; isolate each publication worktree."""
    cache = config["cache_dir"]
    with cache_lock(cache):
        objects = cache / "git"
        private_directory(objects)
        if not (objects / "HEAD").is_file():
            git(config, objects, env, "init", "--bare", "--quiet")
        origin = "https://github.com/" + config["repo"] + ".git"
        if not git(config, objects, env, "remote"):
            git(config, objects, env, "remote", "add", "origin", origin)
        # Every invocation still checks remote access and its current ref.
        expected = "refs/heads/" + config["branch"]
        refs = git(config, objects, env, "ls-remote", "origin")
        remote_sha = next((line.split("\t")[0] for line in refs.splitlines()
                           if line.split("\t")[-1] == expected), None)
        repo = root / "repo"
        if not remote_sha:
            if refs:
                raise PagesError("Configured branch is absent in a nonempty repository; check github.branch")
            repo.mkdir()
            git(config, repo, env, "init", "--quiet")
            git(config, repo, env, "remote", "add", "origin", origin)
            git(config, repo, env, "checkout", "--orphan", config["branch"])
            yield repo, env
            return
        # Reuse both fetched commits and exact commits created by previous
        # successful pushes. Ref discovery is not a substitute for Git push CAS.
        try:
            git(config, objects, env, "cat-file", "-e", remote_sha + "^{commit}")
        except PagesError:
            git(config, objects, env, "fetch", "--depth=1", "origin", expected)
            remote_sha = git(config, objects, env, "rev-parse", "FETCH_HEAD")
        git(config, objects, env, "update-ref", "refs/to-pages/fetched", remote_sha)
        git(config, objects, env, "worktree", "add", "--detach", "--quiet", str(repo), remote_sha)
        try:
            yield repo, env
        finally:
            git(config, objects, env, "worktree", "remove", "--force", str(repo))


@contextmanager
def checkout(config):
    with tempfile.TemporaryDirectory(prefix="to-pages-") as temporary:
        root = Path(temporary)
        askpass = root / "askpass"
        askpass.write_text("#!/usr/bin/env python3\nimport os,sys\n"
                           "print('x-access-token' if 'username' in sys.argv[1].lower() "
                           "else os.environ['TO_PAGES_GIT_TOKEN'])\n")
        askpass.chmod(0o700)
        env = dict(os.environ, GIT_ASKPASS=str(askpass), GIT_TERMINAL_PROMPT="0",
                   TO_PAGES_GIT_TOKEN=config["token"])
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CONFIG_COUNT",
                    "GIT_CONFIG_PARAMETERS", "GIT_TRACE", "GIT_TRACE_CURL", "GIT_CURL_VERBOSE"):
            env.pop(key, None)
        if config.get("cache_dir") is not None:
            with cached_checkout(config, root, env) as result:
                yield result
            return
        repo = root / "repo"
        repo.mkdir()
        git(config, repo, env, "init", "--quiet")
        git(config, repo, env, "remote", "add", "origin", "https://github.com/" + config["repo"] + ".git")
        refs = git(config, repo, env, "ls-remote", "origin")
        expected = "refs/heads/" + config["branch"]
        found = any(line.split("\t")[-1] == expected for line in refs.splitlines())
        if found:
            git(config, repo, env, "fetch", "--depth=1", "origin", expected)
            git(config, repo, env, "checkout", "-b", config["branch"], "FETCH_HEAD")
        elif refs:
            raise PagesError("Configured branch is absent in a nonempty repository; check github.branch")
        else:
            git(config, repo, env, "checkout", "--orphan", config["branch"])
        yield repo, env


def stage(config, repo, env, destination, files, replace, *, catalog=None, development_report=False):
    target = directory_path(repo, (Path(config["output_dir"]) / destination).as_posix())
    protected = not replace and target.exists() and any(target.iterdir())
    prefix = destination + "/"
    nested_reports = [
        version["path"][len(prefix):] + "/"
        for topic in (catalog["topics"] if catalog is not None else [])
        for version in topic["versions"]
        if version["path"].startswith(prefix)
    ]
    if (replace or development_report) and target.is_dir():
        # Resolve spelling conflicts before comparing exact names for omissions.
        for name in files:
            resource = Path(name)
            parent = directory_path(target, resource.parent.as_posix())
            exact_entry(parent / resource.name)
        for path in target.rglob("*"):
            name = path.relative_to(target).as_posix()
            if any(name.startswith(report) for report in nested_reports) or name in files:
                continue
            if path.is_symlink():
                raise PagesError("Report contains an omitted symlink; remove it before replacing the report")
            if development_report and path.is_file():
                raise PagesError("Development report contains an omitted asset; provide the complete report or choose a new version")
            if path.is_file() and review_inputs({name: path.read_bytes()}, ()):
                raise PagesError("Report contains an omitted reviewable asset; include and review it or remove it before replacing")
    changes = []
    for name, data in files.items():
        resource = Path(name)
        parent = directory_path(target, resource.parent.as_posix())
        out = exact_entry(parent / resource.name)
        if out.is_symlink():
            raise PagesError("Destination contains a symlink")
        if out.exists():
            if not out.is_file():
                raise PagesError("Destination file collides with a directory")
            if out.read_bytes() == data:
                continue
        if any(name.startswith(report) for report in nested_reports):
            raise PagesError("Report resources overlap another catalog version")
        if protected:
            raise PagesError("Report path already exists; choose another --path or authorize its update with --replace")
        parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        changes.append(out.relative_to(repo).as_posix())
    # Bound the argument list while avoiding a Git process per asset.
    for start in range(0, len(changes), 128):
        git(config, repo, env, "add", "--", *changes[start:start + 128])
    return changes


def refresh_homepage(config, repo, env, catalog, *, force=False):
    """Homepage is a derived view, not the canonical report registration.
    
    Use a repository-wide timestamp and exact homepage digest because checkout
    is shallow, filesystem mtimes are transient, and multiple publishers may
    use different machines. Missing or damaged metadata triggers refresh.
    """
    site_root = directory_path(repo, config["output_dir"])
    index = exact_entry(site_root / "index.html")
    interval = config.get("homepage_refresh_hours", DEFAULT_HOMEPAGE_REFRESH_HOURS) * 3600
    marker_parent = directory_path(repo, HOMEPAGE_REFRESH_PATH.parent.as_posix())
    marker = exact_entry(marker_parent / HOMEPAGE_REFRESH_PATH.name)
    if marker.is_symlink() or (marker.exists() and not marker.is_file()):
        raise PagesError("Homepage refresh metadata must be a regular file")
    now = int(time.time())
    existing = None
    if index.is_symlink() or (index.exists() and not index.is_file()):
        return None, [], {}, {"status": "custom_or_unmanaged"}
    if index.is_file():
        with index.open("rb") as handle:
            if not handle.read(len(HOME_PREFIX_CRLF)).startswith((HOME_PREFIX, HOME_PREFIX_CRLF)):
                return None, [], {}, {"status": "custom_or_unmanaged"}
        existing = index.read_bytes()
    if interval and not force and existing is not None and marker.is_file():
        try:
            if marker.stat().st_size > 4096:
                raise ValueError("oversized marker")
            record = json.loads(marker.read_text(encoding="utf-8"))
            refreshed = record["refreshed_at"]
            if (record.get("output_dir") == config["output_dir"]
                    and record.get("sha256") == hashlib.sha256(existing).hexdigest()
                    and type(refreshed) is int and 0 <= now - refreshed < interval):
                return None, [], {}, {"status":"deferred", "last_refresh":refreshed,
                                      "next_refresh_after":refreshed+interval,
                                      "interval_hours":interval//3600}
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass
    stats = {}
    homepage = render_homepage(site_root, catalog=catalog,
                               index_cache=config.get("cache_dir"), index_stats=stats)
    if homepage is None:
        return None, [], stats, {"status":"custom_or_unmanaged"}
    if len(homepage) > MAX_FILE_BYTES:
        raise PagesError("Generated index.html exceeds 25 MiB")
    changes = []
    if existing != homepage:
        site_root.mkdir(parents=True, exist_ok=True)
        index.write_bytes(homepage)
        changes.append(index.relative_to(repo).as_posix())
    # Do not touch the visible HTML when only the refresh receipt changes.
    # 0 retains the old always-refresh behavior and no extra receipt writes.
    if interval:
        marker.parent.mkdir(parents=True, exist_ok=True)
        data = (json.dumps({"output_dir":config["output_dir"], "refreshed_at":now,
                            "sha256":hashlib.sha256(homepage).hexdigest()},
                           sort_keys=True, separators=(",", ":"))+"\n").encode()
        if not marker.exists() or marker.read_bytes()!=data:
            marker.write_bytes(data)
            changes.append(HOMEPAGE_REFRESH_PATH.as_posix())
    if changes:
        git(config, repo, env, "add", "--", *changes)
    return homepage, changes, stats, {"status":"refreshed", "last_refresh":now,
                                      "interval_hours":interval//3600}



def update_folio_audit(repo, destination, files, config, env):
    """Keep the audit in sync for legacy repositories with a shared catalog."""
    if (repo / FOLIO_CATALOG_PATH).exists():
        return False
    build = repo / "folio" / "build.py"
    audit_path = repo / FOLIO_AUDIT_PATH
    if not build.is_file() or not audit_path.is_file() or "index.html" not in files:
        return False
    try:
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        entries = audit["versions"]
        if audit.get("schema") != 1 or not isinstance(entries, list):
            raise ValueError("invalid Folio audit")
        path = destination + "/index.html"
        matches = [entry for entry in entries if entry.get("path") == path]
        if len(matches) > 1:
            raise ValueError("duplicate Folio audit path")
        digest = hashlib.sha256(files["index.html"]).hexdigest()
        if matches:
            if matches[0].get("sha256") != digest:
                matches[0]["sha256"] = digest
        else:
            entries.append({"action": "new-publication", "path": path, "sha256": digest})
        data = json.dumps(audit, ensure_ascii=False, indent=2) + "\n"
        changed = audit_path.read_text(encoding="utf-8") != data
        if changed:
            audit_path.write_text(data, encoding="utf-8")
            git(config, repo, env, "add", "--", FOLIO_AUDIT_PATH.as_posix())
        return changed
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise PagesError("Cannot update Folio audit") from exc


def validate_folio_build(repo, config, env):
    """Reject a candidate before push when the connected Folio build rejects it."""
    build = repo / "folio" / "build.py"
    if not build.is_file() or not (repo / "folio" / "base").is_dir():
        return
    result = subprocess.run([sys.executable, str(build)], cwd=repo,
                            capture_output=True, text=True)
    if result.returncode:
        detail = (result.stdout + result.stderr).strip().splitlines()
        raise PagesError("Folio build compatibility check failed"
                         + (": " + detail[-1] if detail else ""))

def public_url(config, path):
    if not config["base_url"]:
        return None
    return config["base_url"] + "/" + quote(path, safe="/")


class NoPrivateRedirect(HTTPRedirectHandler):
    """Never send a site credential through a redirect, including same-origin hops."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def private_verification_request(config, url):
    base, target = urlsplit(config["base_url"]), urlsplit(url)
    if (target.scheme != "https" or target.hostname != base.hostname
            or target.port not in (None, 443) or target.username or target.password
            or target.query or target.fragment):
        raise PagesError("Private verification target must be the configured HTTPS owner origin")
    credential = base64.b64encode(("lemon:" + config["private_password"]).encode("utf-8")).decode("ascii")
    req = Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "to-pages-verify"})
    req.add_unredirected_header("Authorization", "Basic " + credential)
    return req


def verify(config, destination, files, timeout, *, homepage=None):
    checks = {destination + "/" + name: data for name, data in files.items()}
    url_path = destination + "/" if destination else ""
    if homepage is not None:
        checks["index.html"] = homepage
    if config.get("private_site") and not config.get("private_password"):
        return {"status": "unverified", "reason": "private_owner_password_unavailable",
                "access": "private-owner", "url": public_url(config, url_path),
                "files_verified": 0}
    deadline = time.monotonic() + timeout
    private = bool(config.get("private_password"))
    opener = build_opener(NoPrivateRedirect()) if private else None
    failures = ["verification deadline reached"]
    while time.monotonic() < deadline:
        failures = []
        for name, data in checks.items():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                failures.append("verification deadline reached")
                break
            url = public_url(config, "" if name == "index.html" else name)
            try:
                if private:
                    request = private_verification_request(config, url)
                    open_url = opener.open
                else:
                    request = Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "to-pages-verify"})
                    open_url = urlopen
                with open_url(request, timeout=min(20, remaining)) as response:
                    actual = response.read(len(data) + 1)
                if actual != data:
                    failures.append(name + " content differs")
            except (URLError, TimeoutError, OSError) as exc:
                # Authentication/authorization errors cannot be fixed by waiting
                # for deployment. Keep 404, stale bytes and transient errors retryable.
                if isinstance(exc, HTTPError) and exc.code in (401, 403):
                    access = "Private owner" if private else "Public"
                    hint = ("check the configured owner credential and origin access policy"
                            if private else "run doctor; for a private site configure cloudflare.private "
                            "and private_password_env or private_password_file")
                    raise PagesError(f"{access} verification denied: {name} HTTP {exc.code}; {hint}; "
                                     "do not retry until access is corrected") from None
                failures.append(name + " unavailable" + (" HTTP " + str(exc.code) if isinstance(exc, HTTPError) else ""))
        if not failures:
            return {"status": "verified", "url": public_url(config, url_path), "files_verified": len(checks),
                    **({"access": "private-owner"} if private else {})}
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(5, remaining))
    raise PagesError(("Private content not verified: " if private else "Public content not verified: ") + "; ".join(failures[:5]))


def fast_share_site(config):
    return (config["private_site"] and config["repo"].lower() == "feng-y/lemon-pages"
            and config["branch"] == "main" and config["output_dir"] == "public"
            and config["base_url"] == "https://pages.lemonyhn.top")


def discover_fast_share(config, source_size, timeout):
    """Only a read-only, authenticated capability response enables auto fast-share."""
    request = private_verification_request(config, config["base_url"]+"/__lp/publish-commit-share")
    request.add_header("X-To-Pages-Publish", "1")
    try:
        with build_opener(NoPrivateRedirect()).open(request, timeout=min(5,timeout)) as response:
            if response.status != 200:
                return "error", "share_capability_unconfirmed"
            value = json.loads(response.read(4096))
            if (not isinstance(value,dict) or value.get("protocol") != "commit-snapshot-v1"
                    or type(value.get("max_source_bytes")) is not int
                    or value["max_source_bytes"] <= 0):
                return "error", "share_capability_unconfirmed"
            if source_size > min(512*1024,value["max_source_bytes"]):
                return "unsupported", "snapshot_source_too_large"
            return "supported", "commit_snapshot_v1"
    except HTTPError as exc:
        try:
            with exc:
                reason=exc.read(256) if exc.fp is not None else b""
        except (OSError,TimeoutError):
            reason=b""
        # Older Worker explicitly rejects this GET before entering any write path.
        if (exc.code,reason)==(403,b"Forbidden"):
            return "unsupported","legacy_worker_no_capability"
        return "error","share_capability_http_"+str(exc.code)
    except (URLError,TimeoutError,OSError,ValueError,UnicodeError):
        return "error","share_capability_unconfirmed"


def readback_directory(path, source):
    """Use only a caller-owned private directory outside the published bundle."""
    if path is None:
        return None
    path=path.expanduser().absolute()
    info=path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise PagesError("--share-readback-dir must be an existing private directory (mode 0700)")
    if source.is_dir() and path.resolve().is_relative_to(source.resolve()):
        raise PagesError("Keep the share readback outside the published source directory")
    if (path/"share.html").exists() or (path/"share.html").is_symlink():
        raise PagesError("Choose a new share readback directory")
    return path


def write_share_readback(directory, body):
    """Write exactly the verified anonymous response; never overwrite or follow a link."""
    dfd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    created=False
    try:
        info=os.fstat(dfd)
        if info.st_uid!=os.getuid() or info.st_mode & 0o077:
            raise OSError("not a private readback directory")
        fd=os.open("share.html",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=dfd)
        created=True
        with os.fdopen(fd,"wb") as output:
            output.write(body)
        return str(directory/"share.html")
    except OSError:
        if created:
            try: os.unlink("share.html",dir_fd=dfd)
            except OSError: pass
        raise
    finally:
        os.close(dfd)


def publish_share(config, destination, source, timeout, *, commit=None, readback=None, interactive=False):
    """Create exactly one 24h capability, then verify its unauthenticated bytes."""
    if not config.get("private_password"):
        return {"share_status": "unverified", "share_reason": "private_owner_password_unavailable"}
    expected = hashlib.sha256(source).hexdigest()
    owner = config["base_url"]
    if interactive and commit is not None:
        raise PagesError("Interactive sharing is deployment-bound")
    endpoint = ("/__lp/publish-interactive-share" if interactive else
                "/__lp/publish-commit-share" if commit is not None else "/__lp/publish-share")
    request = private_verification_request(config, owner + endpoint)
    fields = {"path": destination, "source_sha256": expected}
    if commit is not None:
        fields["commit"] = commit
    request.data = urlencode(fields).encode("ascii")
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    request.add_header("X-To-Pages-Publish", "1")
    opener = build_opener(NoPrivateRedirect())
    # Wait for deployment only on explicit Worker rejections that occur
    # before createShare(). Never repeat an ambiguous write or a denial of
    # credentials, even if the response was lost or the registry failed.
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {"share_status": "unverified", "share_reason": "share_source_not_deployed"}
        try:
            with opener.open(request, timeout=min(20, remaining)) as response:
                if response.status != 201:
                    return {"share_status": "unverified", "share_reason": "share_creation_unconfirmed"}
                result = json.loads(response.read(65536))
            break
        except HTTPError as exc:
            # These exact responses are produced before any share is inserted.
            # Other 403/409 responses, or unknown response bodies, are terminal.
            try:
                with exc:
                    reason = exc.read(256) if exc.fp is not None else b""
            except (OSError, TimeoutError):
                reason = b""
            if commit is not None and (exc.code, reason) == (409, b"Commit snapshot unavailable or unsupported"):
                return {"share_status": "unverified", "share_reason": "commit_snapshot_unavailable_or_unsupported",
                        "share_created": False}
            if commit is not None or (exc.code, reason) not in (
                    (403, b"Only an individually registered report version may be shared"),
                    (409, b"Published version differs")):
                return {"share_status": "unverified", "share_reason": "share_creation_http_" + str(exc.code)}
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(5, remaining))
        except (URLError, TimeoutError, OSError, ValueError, UnicodeError):
            return {"share_status": "unverified", "share_reason": "share_creation_unconfirmed"}
    try:
        link = result["url"]
        target = urlsplit(link)
        expires = result["expires_at"]
        size = result["content_bytes"]
        digest = result["content_sha256"]
        actual_mode = result.get("mode", "static")
        if (actual_mode not in ("static", "interactive", "fallback")
                or (commit is not None and actual_mode != "static")
                or (interactive and actual_mode != "interactive")
                or (actual_mode == "fallback" and result.get("auto_fallback") is not True)):
            raise ValueError("invalid share mode")
        if (target.scheme != "https" or not target.hostname
                or target.hostname == urlsplit(owner).hostname
                or target.port not in (None, 443) or target.username or target.password
                or target.query or target.fragment
                or not re.fullmatch(r"/s/[0-9a-f]{32}\.[0-9a-f]{64}/", target.path)
                or result["source_sha256"] != expected
                or (interactive and result.get("mode") != "interactive")
                or (commit is not None and (result.get("kind") != "commit-snapshot" or result.get("commit") != commit))
                or type(expires) is not int
                or not 86280 <= expires / 1000 - time.time() <= 86520
                or type(size) is not int or not 0 < size <= MAX_FILE_BYTES
                or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("invalid share receipt")
        expires_iso = datetime.fromtimestamp(expires / 1000, timezone.utc).isoformat()
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError, OSError):
        return {"share_status": "unverified", "share_reason": "invalid_share_receipt"}
    # The capability is intentionally the output. No owner authentication
    # or cookies are sent to this distinct origin, nor are redirects followed.
    output = {"share_status": "unverified", "share_url": link,
              "share_expires_at": expires_iso, "share_ttl_hours": 24}
    if actual_mode != "static":
        output["share_kind"] = actual_mode
    if result.get("auto_fallback") is True:
        output["share_auto_fallback"] = True
    try:
        with build_opener(NoPrivateRedirect()).open(
            Request(link, headers={"Cache-Control": "no-cache", "User-Agent": "to-pages-verify"}),
            timeout=20,
        ) as response:
            body = response.read(size + 1)
            if response.status == 200 and len(body) == size and hashlib.sha256(body).hexdigest() == digest:
                if actual_mode == "interactive":
                    # The outer shell alone does not prove the frame is accessible.
                    # Read back the exact anonymous source without owner credentials.
                    output["share_kind"] = "interactive"
                    with build_opener(NoPrivateRedirect()).open(
                        Request(link + "interactive.html", headers={"Cache-Control": "no-cache", "User-Agent": "to-pages-verify"}),
                        timeout=20,
                    ) as frame:
                        body = frame.read(len(source) + 1)
                        if frame.status != 200 or body != source:
                            output["share_reason"] = "interactive_source_differs"
                            return output
                    digest = expected
                    output["interactive_source_verified"] = True
                output["share_status"] = "verified"
                if readback is not None:
                    try:
                        output.update({"readback_path":write_share_readback(readback,body),
                                       "readback_sha256":digest,"readback_bytes":len(body),
                                       "readback_status":"verified_anonymous_response"})
                    except OSError:
                        # Share exists and was verified; do not sign another grant.
                        output["readback_status"]="unavailable"
            else:
                output["share_reason"] = "share_content_differs"
    except (URLError, TimeoutError, OSError):
        output["share_reason"] = "share_access_unverified"
    return output


def require_publish_ready(config, *, share_only=False):
    """Check locally determinable blockers before any checkout or upload."""
    if not config["base_url"]:
        raise PagesError("Set cloudflare.base_url to the actual production URL")
    if share_only and not config["private_site"]:
        raise PagesError("share requires a configured private site")
    if config["private_site"] and not config["private_password"]:
        raise PagesError("Private publish blocked before upload: private_owner_password_unavailable; "
                         "configure cloudflare.private_password_env or private_password_file; "
                         "use push only if an unverified GitHub delivery is explicitly intended")


def deliver_share(config, destination, files, timeout, *, commit=None, auto=False, readback=None, interactive=False):
    if interactive and (commit is not None or auto):
        raise PagesError("Interactive sharing is deployment-bound")
    start = time.monotonic()
    result = None
    attempted_fast = commit is not None
    reason = None
    if auto:
        capability,reason=discover_fast_share(config,len(files["index.html"]),timeout)
        attempted_fast=capability=="supported"
        if capability=="error":
            result={"share_status":"unverified","share_reason":reason}
    if result is None and attempted_fast:
        remaining=timeout-(time.monotonic()-start)
        if remaining<=0:
            result={"share_status":"unverified","share_reason":"share_timeout_before_creation"}
        else:
            result=publish_share(config,destination,files["index.html"],remaining,commit=commit,readback=readback)
        # The only write-path fallback is the exact rejection guaranteed by
        # the Worker to occur before inserting a snapshot. No ambiguous retry.
        if auto and result.get("share_created") is False and result.get("share_reason")=="commit_snapshot_unavailable_or_unsupported":
            reason=result["share_reason"]
            result=None
            attempted_fast=False
        else:
            result.update({"share_kind":"commit-snapshot","commit":commit,"owner_deployment":"not_verified"})
    if result is None:
        remaining=timeout-(time.monotonic()-start)
        if remaining<=0:
            result={"share_status":"unverified","share_reason":"share_timeout_before_creation"}
        else:
            result=publish_share(config,destination,files["index.html"],remaining,readback=readback,
                                 **({"interactive": True} if interactive else {}))
    if auto:
        result["share_mode"]="auto"
        result["fast_share_reason"]=reason
    result.update({"status": result["share_status"], "url": public_url(config, destination + "/"),
                   "access": "anonymous-share", "verification_scope": "share-body-and-interactive-source" if result.get("share_kind") == "interactive" else "share-body",
                   "owner_verification": "not_performed",
                   "share_elapsed_ms": round((time.monotonic() - start) * 1000)})
    emit(result)
    if result["share_status"] != "verified":
        sys.exit(1)


def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def require_standard_target(base_url):
    if urlsplit(base_url).hostname == "folio-4q7k.pages.dev":
        raise PagesError("Use the target repository's folio/README.md workflow and .to-pages/folio-catalog.json for Folio")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Override the command's default configuration file")
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor", help="Read authentication and repository metadata without writing")
    doctor.add_argument("--publish-ready", action="store_true",
                        help="Check local publish configuration only; no network or upload")
    commands.add_parser("catalog", help="Read the recorded topic and version metadata")
    read = commands.add_parser("read", help="Read the private site catalogue or an exact report or attachment")
    read.add_argument("path", nargs="?", help="Relative reports/ path; omit to read the live catalogue")
    read.add_argument("--expect-sha256", help="Verify exact response bytes and return a receipt instead of the body")
    bundle = commands.add_parser("direct-bundle", help="Prepare a private Cloudflare Direct Upload ZIP; no network")
    bundle.add_argument("source", type=Path)
    bundle.add_argument("--path", required=True, help="New reports/<slug> path")
    bundle.add_argument("--base", required=True, type=Path, help="Last successfully deployed bundle")
    bundle.add_argument("--base-sha256", required=True, help="Verified SHA-256 of the deployed base")
    bundle.add_argument("--out", required=True, type=Path)
    bundle.add_argument("--reviewed-assets", type=Path, help="Local approval manifest from preflight")
    preflight = commands.add_parser("preflight", help="Scan source and list assets requiring review; no Git/network")
    preflight.add_argument("source", type=Path)
    preflight.add_argument("--category", help="Report category; development reports receive additional tracking checks")
    index = commands.add_parser("index", help="Rebuild the catalog and managed homepage without publishing a report")
    index.add_argument("mode", choices=("plan", "push", "publish"))
    index.add_argument("--timeout", type=int, default=300)
    for command in ("plan", "push", "publish", "verify", "share"):
        sub = commands.add_parser(command)
        sub.add_argument("source", type=Path)
        sub.add_argument("--path", required=True, help="Report directory relative to the site root")
        if command in ("plan", "push", "publish"):
            sub.add_argument("--replace", action="store_true")
            sub.add_argument("--reviewed-assets", type=Path, help="Local review manifest matching preflight output")
            for option, help_text in METADATA_OPTIONS.items():
                sub.add_argument("--" + option, help=help_text)
        if command in ("publish", "verify", "share"):
            sub.add_argument("--timeout", type=int, default=300)
        if command in ("publish","share"):
            sub.add_argument("--share-readback-dir",type=Path,
                             help="Existing private scratch directory; retain the first verified anonymous response")
        if command == "publish":
            mode = sub.add_mutually_exclusive_group()
            mode.add_argument("--share", action="store_true", help="Explicitly create and verify a limited share link after publishing")
            mode.add_argument("--deployed-share",action="store_true",help="Explicitly use deployment-bound sharing")
            mode.add_argument("--no-share", action="store_true", help="Publish without creating a share link (the default)")
            mode.add_argument("--fast-share", action="store_true",
                              help="Create an explicit 24-hour commit snapshot without waiting for asset deployment (supported site only)")
            mode.add_argument("--interactive-share", action="store_true",
                              help="Explicitly share reviewed offline HTML with JavaScript in a sandbox")
        if command == "share":
            sub.add_argument("--interactive-share", action="store_true",
                             help="Share an already deployed reviewed offline HTML prototype interactively")
    args = parser.parse_args()
    if args.command == "preflight":
        emit({"reviewed_assets": review_inputs(source_files(args.source.expanduser()), (),
                                              development_report=args.category == DEVELOPMENT_CATEGORY)})
        return
    if args.command == "direct-bundle":
        from direct_bundle import prepare_bundle
        emit(prepare_bundle(base=args.base.expanduser(), digest=args.base_sha256,
                            files=source_files(args.source.expanduser()), destination=args.path,
                            output=args.out.expanduser(), reviewed_assets=args.reviewed_assets))
        return
    if args.command == "read":
        from site_reader import CATALOG, fetch_report
        path = args.config or Path(os.environ.get(
            "TO_PAGES_READER_CONFIG", "~/.config/to-pages/reader.json"))
        expected = args.expect_sha256
        if expected is not None and not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
            raise PagesError("--expect-sha256 requires a 64-digit hexadecimal SHA-256")
        body = fetch_report(path.expanduser(), args.path)
        if expected is None:
            sys.stdout.buffer.write(body)
            return
        digest = hashlib.sha256(body).hexdigest()
        if digest != expected.lower():
            raise PagesError("Reader response content differs from the expected SHA-256")
        emit({"status": "verified", "path": args.path or CATALOG, "sha256": digest,
              "bytes": len(body), "verification_scope": "reader-response"})
        return
    path = args.config or Path(os.environ.get("TO_PAGES_CONFIG", "~/.config/to-pages/config.json"))
    config = load_config(path.expanduser())
    if args.command in ("catalog", "index", "plan", "push", "publish") or (
        args.command == "doctor" and args.publish_ready
    ):
        require_standard_target(config["base_url"])
    if args.command == "doctor":
        if args.publish_ready:
            require_publish_ready(config)
            emit({"status": "publish_configuration_ready", "repo": config["repo"],
                  "branch": config["branch"], "base_url": config["base_url"],
                  "private_site": config["private_site"],
                  "private_verification_configured": bool(config["private_password"]),
                  "remote_authentication": "not_checked"})
            return
        user = github_read(config, "user")
        repo = github_read(config, "repos/" + config["repo"])
        emit({"status": "repository_read_ok", "login": user["login"], "repo": repo["full_name"],
              "private": repo["private"], "repository_role_push": repo.get("permissions", {}).get("push"),
              "token_write_verified": False, "branch": config["branch"],
              "base_url": config["base_url"] or None, "output_dir": config["output_dir"],
              "private_site": config["private_site"], "private_verification_configured": bool(config["private_password"])})
        return
    if args.command == "catalog":
        with checkout(config) as (repo, _):
            emit(load_catalog(repo, config["output_dir"]))
        return

    index_only = args.command == "index"
    action = args.mode if index_only else args.command
    destination = "" if index_only else relative_path(args.path)
    url_path = destination + "/" if destination else ""
    if action in ("publish", "share"):
        require_publish_ready(config, share_only=action == "share")
    if action in ("publish", "verify", "share"):
        if not config["base_url"]:
            raise PagesError("Set cloudflare.base_url to the actual production URL before publishing or verifying")
        if args.timeout < 1 or args.timeout > 3600:
            raise PagesError("--timeout must be between 1 and 3600 seconds")
    interactive_share = getattr(args, "interactive_share", False)
    share_requested = args.command == "share" or (
        args.command == "publish" and (args.share or args.fast_share or args.deployed_share or interactive_share))
    if share_requested and not config["private_site"]:
        raise PagesError("Explicit sharing requires a configured private site")
    fast_share = args.command == "publish" and args.fast_share
    if fast_share and not fast_share_site(config):
        raise PagesError("--fast-share is only supported for the configured Lemon Pages private main/public site")
    readback=None
    if args.command in ("publish","share") and args.share_readback_dir is not None:
        if not share_requested:
            raise PagesError("--share-readback-dir requires explicit sharing (--share or share command)")
        readback=readback_directory(args.share_readback_dir,args.source.expanduser())
    files = {} if index_only else source_files(args.source.expanduser())
    if interactive_share and set(files) != {"index.html"}:
        raise PagesError("--interactive-share requires a self-contained single HTML file")
    if fast_share and set(files) != {"index.html"}:
        raise PagesError("--fast-share requires a self-contained HTML report; use ordinary publish for assets")
    metadata = {} if index_only or action in ("verify", "share") else {
        option: getattr(args, option) for option in METADATA_OPTIONS
    }
    if not index_only and action not in ("verify", "share"):
        manifest = args.reviewed_assets
        if manifest and args.source.is_dir() and manifest.resolve().is_relative_to(args.source.resolve()):
            raise PagesError("Keep --reviewed-assets outside the published source directory")
        require_review(review_inputs(files, [destination, *metadata.values()],
                                     development_report=metadata["category"] == DEVELOPMENT_CATEGORY), manifest)
    for name, data in files.items():
        if Path(name).suffix.lower() in (".html", ".htm"):
            try:
                files[name] = prepare_html(data, config["base_url"])
            except UnicodeDecodeError as exc:
                raise PagesError(name + " must use UTF-8 encoding") from exc
            except MissingBaseURL as exc:
                raise PagesError(f"{name} {exc}") from exc
            if len(files[name]) > MAX_FILE_BYTES:
                raise PagesError(name + " exceeds 25 MiB after preparing the HTML")
    if interactive_share and (not destination.startswith("reports/") or len(files["index.html"]) > 512 * 1024):
        raise PagesError("--interactive-share requires a reports/ path and prepared HTML at most 512 KiB")
    if fast_share and (not destination.startswith("reports/") or len(files["index.html"]) > 512 * 1024):
        raise PagesError("--fast-share requires a reports/ path and prepared HTML at most 512 KiB")
    if action == "verify":
        emit(verify(config, destination, files, args.timeout))
        return
    if action == "share":
        # Explicit recovery of an already deployed version; the Worker checks
        # the exact prepared entry digest. No Git checkout, push or rebuild.
        deliver_share(config, destination, files, args.timeout, readback=readback,
                      **({"interactive": True} if interactive_share else {}))
        return

    timings = {}
    checkout_started = time.monotonic()
    with checkout(config) as (repo, env):
        timings["checkout_ms"] = round((time.monotonic() - checkout_started) * 1000)
        catalog = load_catalog(repo, config["output_dir"])
        changes = []
        publication = None
        if not index_only:
            title, description = report_details(files["index.html"], destination)
            scan_text(title, "report title")
            scan_text(description, "report description")
            development_report = metadata["category"] == DEVELOPMENT_CATEGORY or any(
                topic["category"] == DEVELOPMENT_CATEGORY and (
                    topic["id"] == metadata["topic"] or
                    any(version["path"] == destination for version in topic["versions"]))
                for topic in catalog["topics"]
            )
            if development_report:
                scan_development_report(files, [destination, title, description, *metadata.values()])
            changes = stage(config, repo, env, destination, files, args.replace, catalog=catalog,
                            development_report=development_report)
            publication = update_catalog(catalog, destination, files, changed=bool(changes), title=title,
                                         description=description, metadata=metadata)
            if development_report:
                # Check effective metadata, including fields inherited from
                # the topic, without treating generated content digests as
                # engineering tracking identifiers.
                topic = next(topic for topic in catalog["topics"] if topic["id"] == publication["topic"])
                values = [topic[field] for field in ("id", "title", "description", "project", "collection")]
                values.extend(version[field] for version in topic["versions"]
                              for field in ("path", "label", "summary"))
                scan_development_report({}, values)
        if write_catalog(repo, catalog):
            git(config, repo, env, "add", "--", CATALOG_PATH.as_posix())
            changes.append(CATALOG_PATH.as_posix())
        if not index_only and update_folio_audit(repo, destination, files, config, env):
            changes.append(FOLIO_AUDIT_PATH.as_posix())
        homepage_started = time.monotonic()
        homepage, home_changes, index_stats, home_status = refresh_homepage(
            config, repo, env, catalog, force=index_only)
        changes.extend(home_changes)
        timings["homepage_ms"] = round((time.monotonic() - homepage_started) * 1000)
        validate_folio_build(repo, config, env)
        if action == "plan":
            emit({"status": "planned", "repo": config["repo"], "branch": config["branch"],
                  "changed_files": changes, "url": public_url(config, url_path),
                  "timings_ms": timings, "index_stats": index_stats, "homepage": home_status,
                  **({"publication": publication} if publication is not None else {})})
            return
        push_started = time.monotonic()
        if changes:
            git(config, repo, env, "-c", "user.name=to-pages", "-c", "user.email=to-pages@users.noreply.github.com",
                "commit", "-m", "Rebuild report index" if index_only else "Publish " + destination)
            sha = git(config, repo, env, "rev-parse", "HEAD")
            git(config, repo, env, "push", "origin", "HEAD:refs/heads/" + config["branch"])
        else:
            sha = git(config, repo, env, "rev-parse", "HEAD")
        timings["commit_push_ms"] = round((time.monotonic() - push_started) * 1000)
        emit({"status": "pushed" if changes else "unchanged", "commit": sha,
              "timings_ms": timings, "index_stats": index_stats, "homepage": home_status,
              "commit_url": "https://github.com/" + config["repo"] + "/commit/" + sha,
              "url": public_url(config, url_path),
              **({"publication": publication} if publication is not None else {})})
    if action == "publish" and (files or homepage is not None):
        if not index_only and share_requested:
            # The Worker checks the deployed report digest before issuing
            # the capability. The deliverable is the anonymous share body,
            # not the owner homepage or an owner-authenticated GET.
            auto_fast=(not fast_share and not interactive_share and not args.deployed_share and fast_share_site(config)
                       and set(files)=={"index.html"} and destination.startswith("reports/")
                       and len(files["index.html"])<=512*1024)
            if fast_share or auto_fast:
                deliver_share(config, destination, files, args.timeout, commit=sha,auto=auto_fast,readback=readback)
            else:
                deliver_share(config, destination, files, args.timeout,readback=readback,
                              **({"interactive": True} if interactive_share else {}))
        else:
            emit(verify(config, destination, files, args.timeout, homepage=homepage))


if __name__ == "__main__":
    try:
        main()
    except (PagesError, OSError) as exc:
        emit({"status": "error", "message": str(exc) if isinstance(exc, PagesError) else "Local file or process access failed"})
        sys.exit(1)
