#!/usr/bin/env python3
"""Exercise publication with a real local Git remote and anonymous HTTP server."""

from contextlib import redirect_stdout
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import hashlib
import time
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit, parse_qs

import to_pages as pages
from catalog import CATALOG_PATH, content_digest, load_catalog, parse_timestamp
from navigation import prepare_html, render_homepage


def run_git(*args):
    return subprocess.run(["git", *map(str, args)], check=True, capture_output=True, text=True).stdout.strip()


class HTMLTags(HTMLParser):
    def __init__(self, data):
        super().__init__()
        self.tags = []
        self.feed(data.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def archive_data(homepage):
    start = b'<script id="archive-data" type="application/json">'
    return json.loads(homepage.split(start, 1)[1].split(b"</script>", 1)[0])


class DependencyReadinessTests(unittest.TestCase):
    def test_missing_dependencies_are_reported_without_installation(self):
        import check_dependencies
        with patch("render_markdown.dependencies", side_effect=ValueError("missing markdown")), \
             patch.dict(sys.modules, {"playwright": None, "playwright.sync_api": None}), \
             patch.object(subprocess, "run", side_effect=AssertionError("must not install")):
            result = check_dependencies.check(markdown=True, browser=True)
        self.assertEqual(result["status"], "dependencies_missing")
        self.assertEqual(result["missing"], ["markdown_render_dependencies", "playwright"])
        self.assertTrue(result["requires_user_approval"])
        self.assertEqual(result["next_action"], "request_install_approval")
        self.assertIn("是否同意", result["approval_prompt"])
        self.assertIn("full_browser_visual_verification", result["affected_capabilities"])
        self.assertEqual(len(result["install_commands"]), 3)
        self.assertTrue(all(command[0] == sys.executable for command in result["install_commands"]))

    def test_markdown_only_does_not_require_browser(self):
        import check_dependencies
        with patch("render_markdown.dependencies", return_value=()), \
             patch.dict(sys.modules, {"playwright": None, "playwright.sync_api": None}):
            result = check_dependencies.check(markdown=True)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["install_commands"], [])
        self.assertFalse(result["requires_user_approval"])
        self.assertEqual(result["next_action"], "continue")



class RepoPrepareTests(unittest.TestCase):
    def setUp(self):
        import repo_prepare as direct
        self.direct = direct
        self.catalog = {"schema": 2, "output_dir": "public", "topics": []}
        self.head = "a" * 40
        self.root = "b" * 40
        self.commit = {"sha": self.head, "tree": {"sha": self.root}}
        self.html = b'<!doctype html><html><head><title>Public report</title></head><body>Public evidence</body></html>'
        self.metadata = {"title": "Public report", "project": "Project", "collection": "Work", "category": "技术方案"}

    def snapshot(self, catalog=None, extra=None):
        data = (json.dumps(self.catalog if catalog is None else catalog, ensure_ascii=False,
                           sort_keys=True, indent=2) + "\n").encode()
        entries = {}
        def add(path, mode, kind, sha):
            for parent in self.direct.parents(path):
                entries.setdefault(parent, {"path": parent, "mode": "040000", "type": "tree", "sha": "c" * 40})
            entries[path] = {"path": path, "mode": mode, "type": kind, "sha": sha}
        add(".to-pages/catalog.json", "100644", "blob", self.direct.blob_oid(data))
        for path, blob in (extra or {}).items():
            add(path, "100644", "blob", self.direct.blob_oid(blob))
        return data, {"sha": self.root, "truncated": False, "tree": list(entries.values())}

    def plan(self, data, tree, files=None, **kwargs):
        return self.direct.prepare(self.commit, tree, data, files or {"index.html": self.html},
                                   base_url="https://pages.example", destination="reports/sample",
                                   metadata=self.metadata, **kwargs)

    def test_repo_plan_uses_exact_catalog_and_canonical_preparation(self):
        data, tree = self.snapshot()
        with patch.object(pages, "load_config", side_effect=AssertionError("no config")), \
             patch.object(pages, "checkout", side_effect=AssertionError("no checkout")):
            plan = self.plan(data, tree)
        entries = {e["path"]: e["content"].encode() for e in plan["tree_elements"]}
        prepared = prepare_html(self.html, "https://pages.example")
        self.assertEqual(entries["public/reports/sample/index.html"], prepared)
        registered = json.loads(entries[".to-pages/catalog.json"])
        version = registered["topics"][0]["versions"][0]
        self.assertEqual(version["digest"], content_digest({"index.html": prepared}))
        self.assertEqual(plan["base_commit"], self.head)
        self.assertEqual(plan["base_tree"], self.root)
        self.assertEqual(plan["deployment"], "not_started")
        self.assertEqual(plan["share"], "not_requested")
        self.assertEqual(plan["homepage"], "live_catalog_on_deploy")
        next_data, next_tree = self.snapshot(registered, {"public/reports/sample/index.html": prepared})
        unchanged = self.plan(next_data, next_tree)
        self.assertEqual(unchanged["status"], "unchanged")
        self.assertEqual(unchanged["tree_elements"], [])
        with self.assertRaisesRegex(pages.PagesError, "already exists"):
            self.plan(next_data, next_tree, {"index.html": self.html.replace(b"evidence", b"updated")})
        changed = self.plan(next_data, next_tree, {"index.html": self.html.replace(b"evidence", b"updated")}, replace=True)
        updated = json.loads(next(e["content"] for e in changed["tree_elements"] if e["path"] == ".to-pages/catalog.json"))
        self.assertEqual(updated["topics"][0]["versions"][0]["published_at"], version["published_at"])
        self.assertEqual(len(updated["topics"][0]["versions"]), 1)

    def test_repo_plan_does_not_change_a_separate_folio_catalog_or_audit(self):
        audit = b'{"schema": 1, "versions": []}'
        files = {
            "folio/build.py": b"# build",
            ".to-pages/folio-audit.json": audit,
            ".to-pages/folio-catalog.json": b"{}",
        }
        data, tree = self.snapshot(extra=files)
        plan = self.plan(data, tree)
        self.assertCountEqual([entry["path"] for entry in plan["tree_elements"]], [
            "public/reports/sample/index.html", ".to-pages/catalog.json",
        ])
        with self.assertRaisesRegex(pages.PagesError, "folio-catalog.json"):
            self.direct.prepare(self.commit, tree, data, {"index.html": self.html},
                                base_url="https://folio-4q7k.pages.dev", destination="reports/sample",
                                metadata=self.metadata)

        del files[".to-pages/folio-catalog.json"]
        data, tree = self.snapshot(extra=files)
        legacy = self.plan(data, tree, folio_audit_bytes=audit)
        changed_audit = next(entry for entry in legacy["tree_elements"]
                             if entry["path"] == ".to-pages/folio-audit.json")
        self.assertEqual(json.loads(changed_audit["content"])["versions"][0]["path"], "reports/sample/index.html")

    def test_repo_plan_rejects_wrong_snapshot_and_unregistered_path(self):
        data, tree = self.snapshot()
        with self.assertRaisesRegex(pages.PagesError, "pinned Git tree"):
            self.plan(data + b"\n", tree)
        with self.assertRaisesRegex(pages.PagesError, "complete"):
            self.plan(data, {**tree, "truncated": True})
        data, tree = self.snapshot(extra={"public/reports/sample/index.html": self.html})
        with self.assertRaisesRegex(pages.PagesError, "Unregistered"):
            self.plan(data, tree, replace=True)

    def test_repo_plan_keeps_existing_preflight_and_assets(self):
        data, tree = self.snapshot()
        with self.assertRaisesRegex(pages.PagesError, "internal hostname"):
            self.plan(data, tree, {"index.html": b"<p>service.internal</p>"})
        with self.assertRaisesRegex(pages.PagesError, "identifier in report content"):
            self.plan(data, tree, {"index.html": b"<code>SELECT id FROM warehouse.monthly_activity</code>"})
        self.metadata["category"] = "开发报告"
        with self.assertRaisesRegex(pages.PagesError, "development tracking information"):
            self.plan(data, tree, {"index.html": b"<p>MR #42</p>"})
        self.metadata["category"] = "测试报告"
        image = b"\x89PNG\x00\xff"
        files = {"index.html": self.html, "evidence.png": image}
        with self.assertRaisesRegex(pages.PagesError, "assets require review"):
            self.plan(data, tree, files)
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "review.json"
            manifest.write_text(json.dumps({"reviewed_assets": {"evidence.png": hashlib.sha256(image).hexdigest()}}))
            plan = self.plan(data, tree, files, reviewed_assets=manifest)
        self.assertEqual(plan["blobs"][0]["sha"], self.direct.blob_oid(image))
        self.assertEqual(plan["blobs"][0]["encoding"], "base64")
        self.assertTrue(any(e.get("sha") == self.direct.blob_oid(image) for e in plan["tree_elements"]))


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.remote = self.root / "remote.git"
        run_git("init", "--bare", self.remote)
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps({"github": {"repo": "test/reports", "branch": "main"},
                                         "cloudflare": {"base_url": "https://reports.example/collection", "output_dir": "public", "homepage_refresh_hours": 0}}))
        self.source = self.root / "report.html"
        self.source.write_text("<!doctype html><title>Version one</title>")
        self.stale_paths = set()
        self.requested_paths = []
        test = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requested_path = unquote(urlsplit(self.path).path)
                test.requested_paths.append(requested_path)
                path = requested_path.removeprefix("/collection/")
                if not path or path.endswith("/"):
                    path += "index.html"
                result = subprocess.run(["git", "--git-dir", str(test.remote), "show", "main:public/" + path], capture_output=True)
                self.send_response(200 if result.returncode == 0 else 404)
                self.end_headers()
                self.wfile.write(b"stale" if requested_path in test.stale_paths else result.stdout)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        original_git = pages.git
        original_public_url = pages.public_url

        def local_git(config, directory, env, *args):
            if args[:3] == ("remote", "add", "origin"):
                args = (*args[:3], str(test.remote))
            return original_git(config, directory, env, *args)

        def local_url(config, path):
            url = original_public_url(config, path)
            return f"http://127.0.0.1:{test.server.server_port}" + urlsplit(url).path if url else None

        for context in (patch.object(pages, "git", local_git), patch.object(pages, "public_url", local_url),
                        patch.dict(os.environ, {"GITHUB_TOKEN": "unit-test-placeholder"})):
            context.start()
            self.addCleanup(context.stop)

    def command(self, name, *extra, source=None, destination="reports/example"):
        args = ["to_pages.py", "--config", str(self.config), name]
        if name == "preflight":
            args.append(str(source))
        if name in ("plan", "push", "publish", "verify", "share"):
            args.extend((str(source or self.source), "--path", destination))
        args.extend(extra)
        output = io.StringIO()
        with patch.object(sys, "argv", args), redirect_stdout(output):
            pages.main()
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def reviewed(self, source):
        manifest = self.root / "reviewed.json"
        manifest.write_text(json.dumps(self.command("preflight", source=source)[0]))
        return "--reviewed-assets", str(manifest)

    def published(self, path):
        return subprocess.run(["git", "--git-dir", str(self.remote), "show", f"main:{path}"],
                              check=True, capture_output=True).stdout

    def commit_checkout(self, checkout):
        run_git("-C", checkout, "add", ".")
        run_git("-C", checkout, "-c", "user.name=Test", "-c", "user.email=test@example.org",
                "commit", "-m", "Site update")
        run_git("-C", checkout, "push", "origin", "main")

    def require_case_insensitive_checkout(self):
        if not self.source.with_name(self.source.name.upper()).exists():
            self.skipTest("Temporary checkout filesystem is case-sensitive")

    def test_publish_uses_only_the_standard_catalog_after_folio_split(self):
        self.command("push")
        site = self.root / "split-site"
        run_git("clone", "--branch", "main", self.remote, site)
        folio_catalog = site / pages.FOLIO_CATALOG_PATH
        folio_catalog.write_text('{"topics": []}')
        folio_audit = site / pages.FOLIO_AUDIT_PATH
        audit = b'{"schema": 1, "versions": []}'
        folio_audit.write_bytes(audit)
        build = site / "folio" / "build.py"
        (build.parent / "base").mkdir(parents=True)
        (build.parent / "base" / "index.html").write_text("<title>Folio</title>")
        build.write_text("import json\n"
                         "from pathlib import Path\n"
                         "audit = json.loads(Path('.to-pages/folio-audit.json').read_text())\n"
                         "assert audit['versions'] == []\n")
        self.commit_checkout(site)

        result = self.command("publish", "--timeout", "3", destination="reports/lemon-new")
        self.assertEqual(result[-1]["status"], "verified")
        self.assertEqual(self.published(str(pages.FOLIO_CATALOG_PATH)), b'{"topics": []}')
        self.assertEqual(self.published(str(pages.FOLIO_AUDIT_PATH)), audit)
        paths = {version["path"] for topic in json.loads(self.published(str(CATALOG_PATH)))["topics"]
                 for version in topic["versions"]}
        self.assertIn("reports/lemon-new", paths)

    def test_generic_cli_rejects_folio_origin_before_checkout(self):
        config = json.loads(self.config.read_text())
        config["cloudflare"]["base_url"] = "https://folio-4q7k.pages.dev/"
        self.config.write_text(json.dumps(config))
        with patch.object(pages, "checkout", side_effect=AssertionError("no checkout")):
            with self.assertRaisesRegex(pages.PagesError, "folio-catalog.json"):
                self.command("publish")

    def test_plan_is_read_only_and_publish_verifies_prepared_files_and_homepage(self):
        static = self.root / "static"
        static.mkdir()
        html = b'<img src="image.png">'
        image = b"\x89PNG\x00\xff\x01"
        (static / "index.html").write_bytes(html)
        (static / "image.png").write_bytes(image)
        (static / "details.htm").write_bytes(b"<h1>Details</h1>")
        plan = self.command("plan", "--project", "Rook", "--collection", "Chat", *self.reviewed(static), source=static)
        self.assertEqual(plan[0]["status"], "planned")
        self.assertEqual(plan[0]["publication"]["action"], "new_topic")
        self.assertEqual(plan[0]["publication"]["project"], "Rook")
        self.assertEqual(plan[0]["publication"]["collection"], "Chat")
        self.assertCountEqual(plan[0]["changed_files"], [
            "public/index.html", "public/reports/example/index.html",
            "public/reports/example/details.htm", "public/reports/example/image.png", str(CATALOG_PATH),
        ])
        self.assertFalse((self.remote / "refs/heads/main").exists())
        result = self.command("publish", "--timeout", "3", *self.reviewed(static), source=static)
        self.assertEqual(result[-1]["status"], "verified")
        self.assertEqual(result[-1]["files_verified"], 4)
        self.assertIn("/collection/", self.requested_paths)
        report = self.published("public/reports/example/index.html")
        self.assertTrue(report.startswith(b'<meta charset="utf-8"><img src="image.png">'))
        self.assertIn(b'href="/collection/"', report)
        self.assertIn(b'href="/collection/"', self.published("public/reports/example/details.htm"))
        self.assertEqual(self.published("public/reports/example/image.png"), image)
        self.assertEqual((static / "index.html").read_bytes(), html)

    def test_verification_auth_denial_fails_without_retry(self):
        for private in (False, True):
            for status in (401, 403):
                with self.subTest(private=private, status=status):
                    config = {"base_url": "https://owner.example", "private_site": private,
                              "private_password": "synthetic-owner-password" if private else None}
                    denied = pages.HTTPError("https://owner.example/reports/example/index.html",
                                             status, "denied", {}, None)
                    with patch.object(pages, "public_url", side_effect=lambda cfg, p: cfg["base_url"]+"/"+p), \
                         patch.object(pages, "urlopen", side_effect=denied) as public_open, \
                         patch.object(pages, "build_opener") as build, \
                         patch.object(pages.time, "sleep", side_effect=AssertionError("must not retry")):
                        private_open = build.return_value.open
                        private_open.side_effect = denied
                        with self.assertRaisesRegex(pages.PagesError, f"verification denied: .* HTTP {status}"):
                            pages.verify(config, "reports/example", {"index.html": b"report"}, 300,
                                         homepage=b"homepage")
                        self.assertEqual(private_open.call_count if private else public_open.call_count, 1)
                        self.assertEqual(public_open.call_count if private else private_open.call_count, 0)

    def test_private_publish_missing_credential_stops_before_checkout(self):
        self.config.write_text(json.dumps({"github": {"repo": "test/reports", "branch": "main"},
            "cloudflare": {"base_url": "https://owner.example", "output_dir": "public",
                           "private": True, "private_password_env": "TEST_PRIVATE_PASSWORD"}}))
        with patch.dict(os.environ, {"TEST_PRIVATE_PASSWORD": ""}), \
             patch.object(pages, "checkout", side_effect=AssertionError("no checkout")), \
             patch.object(pages, "github_read", side_effect=AssertionError("no network")):
            for entry, options in (("publish", ()), ("publish", ("--no-share",)),
                                   ("index", ("publish",)), ("share", ()),
                                   ("doctor", ("--publish-ready",))):
                with self.subTest(entry=entry, options=options):
                    with self.assertRaisesRegex(pages.PagesError, "private_owner_password_unavailable"):
                        self.command(entry, *options)
        self.assertFalse((self.remote / "refs/heads/main").exists())

    def test_private_publish_cli_emits_two_verified_links_and_only_explicit_share_creates_share(self):
        # Run the actual CLI entry point, real local Git push, catalog generation,
        # and byte verification. Isolate the HTTPS transport with a synthetic
        # owner/share server contract; never use production credentials or URLs.
        self.config.write_text(json.dumps({"github": {"repo": "test/reports", "branch": "main"},
            "cloudflare": {"base_url": "https://owner.example", "output_dir": "public",
                           "private": True, "private_password_env": "TEST_PRIVATE_PASSWORD"}}))
        source = self.source.read_bytes()
        body = b"<!doctype html><title>Static share of synthetic report</title>"
        link = "https://share.example/s/" + "a"*32 + "." + "b"*64 + "/"
        owner = "https://owner.example"
        created = []
        anonymous = []
        owner_gets = []
        rejected = [(403, b"Only an individually registered report version may be shared"),
                    (409, b"Published version differs")]
        test = self

        class Response(io.BytesIO):
            def __init__(self, data, status=200):
                super().__init__(data)
                self.status = status

        class Opener:
            def open(self, req, timeout):
                target = urlsplit(req.full_url)
                if target.hostname == "share.example":
                    test.assertEqual(req.full_url, link)
                    test.assertEqual(req.get_method(), "GET")
                    test.assertNotIn("Authorization", req.unredirected_hdrs)
                    test.assertNotIn("Authorization", req.headers)
                    anonymous.append(req.full_url)
                    return Response(body)
                test.assertEqual(target.hostname, "owner.example")
                test.assertIn("Authorization", req.unredirected_hdrs)
                if target.path == "/__lp/publish-share":
                    test.assertEqual(req.get_method(), "POST")
                    test.assertEqual(req.get_header("X-to-pages-publish"), "1")
                    form = parse_qs(req.data.decode("ascii"))
                    test.assertEqual(form["path"], ["reports/example"])
                    raw = test.published("public/reports/example/index.html")
                    expected = hashlib.sha256(raw).hexdigest()
                    test.assertEqual(form["source_sha256"], [expected])
                    if rejected:
                        code, reason = rejected.pop(0)
                        raise pages.HTTPError(req.full_url, code, "not deployed", {}, io.BytesIO(reason))
                    created.append(form)
                    receipt = {"url": link, "expires_at": int(time.time()*1000)+86400000,
                               "source_sha256": expected, "content_sha256": hashlib.sha256(body).hexdigest(),
                               "content_bytes": len(body)}
                    return Response(json.dumps(receipt).encode(), 201)
                test.assertEqual(req.get_method(), "GET")
                owner_gets.append(target.path)
                name = target.path.lstrip("/") or "index.html"
                if name.endswith("/"):
                    name += "index.html"
                return Response(test.published("public/" + name))

        # Restore canonical HTTPS URLs instead of the public-test HTTP bridge.
        with patch.object(pages, "public_url", side_effect=lambda cfg, p: owner+"/"+p), \
             patch.object(pages, "build_opener", return_value=Opener()), \
             patch.dict(os.environ, {"TEST_PRIVATE_PASSWORD": "synthetic-owner-password"}):
            plan = self.command("plan")
            self.assertEqual(plan[0]["status"], "planned")
            self.assertEqual(created, [])
            # Simulate both explicit pre-creation deployment rejections.
            # The delivery must not depend on an owner GET, even if unavailable.
            with patch.object(pages.time, "sleep") as wait, \
                 patch.object(pages, "verify", side_effect=AssertionError("owner verify must not run")):
                result = self.command("publish", "--share", "--timeout", "3")
                self.assertEqual(wait.call_count, 2)
            self.assertEqual(rejected, [])
            self.assertEqual(owner_gets, [])
            self.assertEqual(result[0]["status"], "pushed")
            delivery = result[-1]
            self.assertEqual(delivery["status"], "verified")
            self.assertEqual(delivery["access"], "anonymous-share")
            self.assertEqual(delivery["verification_scope"], "share-body")
            self.assertEqual(delivery["owner_verification"], "not_performed")
            self.assertNotIn("files_verified", delivery)
            self.assertEqual(delivery["url"], owner+"/reports/example/")
            self.assertEqual(delivery["share_status"], "verified")
            self.assertEqual(delivery["share_url"], link)
            self.assertEqual(delivery["share_ttl_hours"], 24)
            self.assertTrue(delivery["share_expires_at"])
            self.assertEqual(len(created), 1)
            self.assertEqual(len(anonymous), 1)
            # Emit the actual CLI receipt, not a manually assembled example.
            # All URLs, credentials and report bytes in this test are synthetic.
            print("SYNTHETIC_PRIVATE_PUBLISH_RECEIPT " + json.dumps(delivery, ensure_ascii=False))
            verified = self.command("verify", "--timeout", "3")
            self.assertEqual(verified[-1]["status"], "verified")
            self.assertNotIn("share_url", verified[-1])
            for options in ((), ("--no-share",)):
                private_only = self.command("publish", *options, "--timeout", "3")
                self.assertEqual(private_only[-1]["status"], "verified")
                self.assertEqual(private_only[-1]["access"], "private-owner")
                self.assertNotIn("share_url", private_only[-1])
                self.assertEqual(len(created), 1)
            self.assertTrue(owner_gets)
            readback = self.root / "unexpected-readback"
            readback.mkdir(mode=0o700)
            with self.assertRaisesRegex(pages.PagesError, "requires explicit sharing"):
                self.command("publish", "--share-readback-dir", str(readback))
            self.assertEqual(len(created), 1)
            rebuilt = self.command("index", "publish", "--timeout", "3")
            self.assertEqual(rebuilt[-1]["status"], "verified")
            self.assertNotIn("share_url", rebuilt[-1])
            self.assertEqual(len(created), 1)
            self.assertEqual(len(anonymous), 1)
            head = run_git("--git-dir", self.remote, "rev-parse", "main")
            with patch.object(pages, "checkout", side_effect=AssertionError("recovery must not checkout")), \
                 patch.object(pages, "github_read", side_effect=AssertionError("no GitHub access")):
                ready = self.command("doctor", "--publish-ready")
                self.assertEqual(ready[0]["status"], "publish_configuration_ready")
                recovered = self.command("share", "--timeout", "3")
                self.assertEqual(len(recovered), 1)
                self.assertEqual(recovered[0]["share_status"], "verified")
                self.assertEqual(recovered[0]["share_url"], link)
            self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), head)
            self.assertEqual(len(created), 2)
            self.assertEqual(len(anonymous), 2)
        self.assertEqual(self.source.read_bytes(), source)

    def test_fast_share_uses_exact_pushed_commit_without_deployment_poll(self):
        self.config.write_text(json.dumps({"github": {"repo":"feng-y/lemon-pages","branch":"main"},
            "cloudflare":{"base_url":"https://pages.lemonyhn.top","output_dir":"public",
                          "private":True,"private_password_env":"TEST_PRIVATE_PASSWORD"}}))
        test=self
        body=b"static rich report snapshot"
        link="https://share.lemonyhn.top/s/"+"a"*32+"."+"b"*64+"/"
        calls=[]
        class Response(io.BytesIO):
            def __init__(self,data,status):
                super().__init__(data)
                self.status=status
        class Opener:
            def open(self,req,timeout):
                calls.append(req)
                if req.get_method()=="POST":
                    test.assertEqual(req.full_url,"https://pages.lemonyhn.top/__lp/publish-commit-share")
                    form=parse_qs(req.data.decode("ascii"))
                    commit=run_git("--git-dir",test.remote,"rev-parse","main")
                    source=test.published("public/reports/example/index.html")
                    expected=hashlib.sha256(source).hexdigest()
                    test.assertEqual(form,{"path":["reports/example"],"source_sha256":[expected],"commit":[commit]})
                    receipt={"url":link,"expires_at":int(time.time()*1000)+86400000,
                             "source_sha256":expected,"content_sha256":hashlib.sha256(body).hexdigest(),
                             "content_bytes":len(body),"kind":"commit-snapshot","commit":commit}
                    return Response(json.dumps(receipt).encode(),201)
                test.assertEqual(req.full_url,link)
                test.assertNotIn("Authorization",req.unredirected_hdrs)
                return Response(body,200)
        with patch.object(pages,"public_url",side_effect=lambda cfg,p:"https://pages.lemonyhn.top/"+p), \
             patch.object(pages,"build_opener",return_value=Opener()), \
             patch.object(pages,"verify",side_effect=AssertionError("must not verify owner assets")), \
             patch.object(pages.time,"sleep",side_effect=AssertionError("must not poll")), \
             patch.dict(os.environ,{"TEST_PRIVATE_PASSWORD":"synthetic-owner-password"}):
            result=self.command("publish","--fast-share","--timeout","3")
        self.assertEqual(result[0]["status"],"pushed")
        delivery=result[-1]
        self.assertEqual(delivery["share_status"],"verified")
        self.assertEqual(delivery["share_kind"],"commit-snapshot")
        self.assertEqual(delivery["commit"],result[0]["commit"])
        self.assertEqual(delivery["owner_deployment"],"not_verified")
        self.assertEqual(len(calls),2)

    def test_auto_fast_share_negotiates_and_reuses_verified_get(self):
        self.config.write_text(json.dumps({"github":{"repo":"feng-y/lemon-pages","branch":"main"},
            "cloudflare":{"base_url":"https://pages.lemonyhn.top","output_dir":"public",
                          "private":True,"private_password_env":"TEST_PRIVATE_PASSWORD"}}))
        body=b"<!doctype html><h1>Actual anonymous response</h1>"
        link="https://share.lemonyhn.top/s/"+"a"*32+"."+"b"*64+"/"
        test=self
        calls=[]
        mode="supported"
        class Response(io.BytesIO):
            def __init__(self,data,status):
                super().__init__(data)
                self.status=status
        class Opener:
            def open(self,req,timeout):
                target=urlsplit(req.full_url)
                calls.append((req.get_method(),target.path))
                if req.get_method()=="GET" and target.hostname=="pages.lemonyhn.top":
                    test.assertIn("Authorization",req.unredirected_hdrs)
                    test.assertEqual(req.get_header("X-to-pages-publish"),"1")
                    if mode=="old":
                        raise pages.HTTPError(req.full_url,403,"legacy",{},io.BytesIO(b"Forbidden"))
                    if mode=="denied":
                        raise pages.HTTPError(req.full_url,401,"denied",{},io.BytesIO(b"Unauthorized"))
                    return Response(b'{"protocol":"commit-snapshot-v1","max_source_bytes":524288}',200)
                if req.get_method()=="POST":
                    form=parse_qs(req.data.decode())
                    source=test.published("public/reports/example/index.html")
                    expected=hashlib.sha256(source).hexdigest()
                    test.assertEqual(form["source_sha256"],[expected])
                    receipt={"url":link,"expires_at":int(time.time()*1000)+86400000,
                        "source_sha256":expected,"content_sha256":hashlib.sha256(body).hexdigest(),"content_bytes":len(body)}
                    if target.path.endswith("publish-commit-share"):
                        if mode=="unsupported":
                            raise pages.HTTPError(req.full_url,409,"unsupported",{},io.BytesIO(b"Commit snapshot unavailable or unsupported"))
                        if mode=="ambiguous":
                            raise TimeoutError("lost write response")
                        commit=run_git("--git-dir",test.remote,"rev-parse","main")
                        test.assertEqual(form["commit"],[commit])
                        receipt.update(kind="commit-snapshot",commit=commit)
                    else:
                        test.assertEqual(target.path,"/__lp/publish-share")
                        test.assertNotIn("commit",form)
                    return Response(json.dumps(receipt).encode(),201)
                test.assertEqual(req.full_url,link)
                test.assertNotIn("Authorization",req.unredirected_hdrs)
                test.assertNotIn("Authorization",req.headers)
                return Response(body,200)
        endpoint="/__lp/publish-commit-share"
        with patch.object(pages,"public_url",side_effect=lambda cfg,p:"https://pages.lemonyhn.top/"+p), \
             patch.object(pages,"build_opener",return_value=Opener()), \
             patch.object(pages.time,"sleep",side_effect=AssertionError("must not poll")), \
             patch.dict(os.environ,{"TEST_PRIVATE_PASSWORD":"synthetic-owner-password"}):
            for mode in ("supported","old","unsupported"):
                calls.clear()
                readback=self.root/("readback-"+mode)
                readback.mkdir(mode=0o700)
                delivery=self.command("publish","--share","--timeout","3","--share-readback-dir",str(readback))[-1]
                self.assertEqual(delivery["status"],"verified")
                self.assertEqual(delivery["share_mode"],"auto")
                self.assertEqual(delivery["readback_status"],"verified_anonymous_response")
                actual=Path(delivery["readback_path"])
                self.assertEqual(actual.read_bytes(),body)
                self.assertEqual(actual.stat().st_mode & 0o777,0o600)
                self.assertEqual(delivery["readback_sha256"],hashlib.sha256(body).hexdigest())
                expected=[("GET",endpoint)]
                if mode!="old":expected.append(("POST",endpoint))
                if mode!="supported":expected.append(("POST","/__lp/publish-share"))
                expected.append(("GET",urlsplit(link).path))
                self.assertEqual(calls,expected)
            for mode in ("denied","ambiguous"):
                calls.clear()
                with self.assertRaises(SystemExit):
                    self.command("publish","--share","--timeout","3")
                self.assertEqual(calls,[("GET",endpoint)]+([("POST",endpoint)] if mode=="ambiguous" else []))
            calls.clear()
            mode="supported"
            delivery=self.command("publish","--deployed-share","--timeout","3")[-1]
            self.assertEqual(delivery["status"],"verified")
            self.assertEqual(calls,[("POST","/__lp/publish-share"),("GET",urlsplit(link).path)])

    def test_share_creation_does_not_retry_ambiguous_or_auth_failures(self):
        config = {"base_url": "https://owner.example", "private_site": True,
                  "private_password": "synthetic-owner-password"}
        url = config["base_url"] + "/__lp/publish-share"
        failures = [
            pages.HTTPError(url, 401, "denied", {}, io.BytesIO(b"Unauthorized")),
            pages.HTTPError(url, 403, "denied", {}, io.BytesIO(b"Forbidden")),
            pages.HTTPError(url, 409, "ambiguous", {}, io.BytesIO(b"Cannot create static share")),
            TimeoutError("response lost"),
        ]
        for error in failures:
            with self.subTest(error=type(error).__name__, code=getattr(error, "code", None)):
                with patch.object(pages, "build_opener") as build, \
                     patch.object(pages.time, "sleep", side_effect=AssertionError("must not retry")):
                    build.return_value.open.side_effect = error
                    result = pages.publish_share(config, "reports/example", b"report", 300)
                    self.assertEqual(result["share_status"], "unverified")
                    self.assertNotIn("share_url", result)
                    self.assertEqual(build.return_value.open.call_count, 1)
        with patch.object(pages, "build_opener", side_effect=AssertionError("no credential")):
            result = pages.publish_share({**config, "private_password": None}, "reports/example", b"report", 300)
            self.assertEqual(result["share_reason"], "private_owner_password_unavailable")

    def test_raw_screenshot_blocks_both_write_entrypoints_before_checkout(self):
        static = self.root / "static"
        static.mkdir()
        (static / "index.html").write_text("<title>Public report</title>")
        image = static / "unreferenced.png"
        image.write_bytes(b"test screenshot")
        with patch.object(pages, "checkout", side_effect=AssertionError("checkout must not run")):
            for entry in ("plan", "push", "publish"):
                with self.assertRaisesRegex(pages.PagesError, "assets require review"):
                    self.command(entry, source=static)
            receipt = self.reviewed(static)
            image.write_bytes(b"new screenshot")
            with self.assertRaisesRegex(pages.PagesError, "do not match"):
                self.command("push", *receipt, source=static)
        self.assertFalse((self.remote / "refs/heads/main").exists())

    def test_text_and_metadata_block_without_exposing_matched_content(self):
        self.source.write_text("<!-- user&#64;example-enterprise.invalidcorp -->")
        with patch.object(pages, "checkout", side_effect=AssertionError("checkout must not run")):
            with self.assertRaisesRegex(pages.PagesError, "^Public preflight blocked: non-example email in index.html$"):
                self.command("push")
            self.source.write_text("<!-- " + "ghp_" + "a" * 32 + " -->")
            with self.assertRaisesRegex(pages.PagesError, "^Public preflight blocked: credential-like content in index.html$"):
                self.command("push")
            self.source.write_text("<title>Public</title>")
            with self.assertRaisesRegex(pages.PagesError, "internal hostname in publication metadata"):
                self.command("publish", "--summary", "https://service.internal")
            self.source.write_text('<script>{"embedded":"data:image/png;base64,ZmFrZQ=="}</script>')
            with self.assertRaisesRegex(pages.PagesError, "assets require review"):
                self.command("push")

    def test_publication_blocks_internal_identifiers_without_echoing_them(self):
        samples = (
            "<code>SELECT account_id FROM inventory.monthly_activity</code>",
            '<code class="language-sql">UPDATE monthly_activity SET x = 1</code>',
            "<p>读取 <code>monthly_activity</code> CK 表。</p>",
            "<p>用户名：示范甲</p>",
            "<script>{\"username\":\"synthetic-operator-37\"}</script>",
            "<p><code>u_operator37_database</code></p>",
            "<p>表名&#58; archive.monthly_activity</p>",
        )
        with patch.object(pages, "checkout", side_effect=AssertionError("must not reach Git")):
            for sample in samples:
                self.source.write_text("<title>Report</title>" + sample)
                for entry in ("preflight", "plan", "push", "publish"):
                    with self.subTest(entry=entry, sample=sample):
                        with self.assertRaisesRegex(pages.PagesError, r"^Public preflight blocked: real .* identifier in report content$"):
                            self.command(entry, source=self.source)
            self.source.write_text("<title>Report</title>")
            with self.assertRaisesRegex(pages.PagesError, "publication metadata$"):
                self.command("push", "--title", "username: synthetic-operator-37")
            static = self.root / "account-asset"
            static.mkdir()
            (static / "index.html").write_text("<title>Report</title>")
            (static / "u_operator37_database.svg").write_text("<svg></svg>")
            with self.assertRaisesRegex(pages.PagesError, "asset filename$"):
                self.command("preflight", source=static)
        self.assertFalse((self.remote / "refs/heads/main").exists())

    def test_publication_allows_examples_and_ordinary_prose(self):
        self.source.write_text(
            '<title>Report</title><p>GitHub documentation from docs.example.com</p>'
            '<p>用户名：example_user；账号：[账号]</p>'
            '<code>SELECT count(*) FROM example_schema.example_table</code>'
            '<p><code>example_table</code> CK 表</p><code>u_example_connector</code>'
        )
        self.assertEqual(self.command("preflight", source=self.source), [{"reviewed_assets": {}}])

    def test_development_report_preflight_and_write_block_tracking_information(self):
        bad_contents = [
            '<title>Report</title><p>MR #42</p>',
            '<title>Report</title><p><span>PR</span> &#35;42</p>',
            '<title>Report</title><!-- https://git.example.org/project/-/merge_requests/42 -->',
            '<title>Report</title><meta name="mr_title" content="Synthetic tracking title">',
            '<title>Report</title><script>{"pr_url":"https://example.org/pull/42"}</script>',
            '<title>Report</title><svg><title>commit abcdef0</title></svg>',
            '<title>Report</title><a href="notes/commit-abcdef0.txt">notes</a>',
            '<title>Report</title><a href="https://example.org/%70ull%2F42">link</a>',
            '<title>Report</title><p>' + "abcdef0123" * 4 + '</p>',
        ]
        with patch.object(pages, "checkout", side_effect=AssertionError("checkout must not run")):
            for content in bad_contents:
                self.source.write_text(content)
                # Other report types retain their existing publication rules.
                self.command("preflight", source=self.source)
                for entry in ("preflight", "plan", "push", "publish"):
                    with self.subTest(entry=entry, content=content):
                        with self.assertRaisesRegex(pages.PagesError, "development tracking information"):
                            self.command(entry, "--category", "开发报告", source=self.source)
            self.source.write_text('<title>Report</title><p>分支：feat/feedback-list</p>')
            for option, value in (("--title", "MR 标题：Synthetic"), ("--summary", "PR #42"),
                                  ("--topic", "review-pr-42"), ("--collection", "MR !42")):
                with self.subTest(option=option):
                    with self.assertRaisesRegex(pages.PagesError, "publication metadata"):
                        self.command("push", "--category", "开发报告", option, value)
            with self.assertRaisesRegex(pages.PagesError, "publication metadata"):
                self.command("push", "--category", "开发报告", destination="reports/mr-42")
            static = self.root / "tracking-asset"
            static.mkdir()
            (static / "index.html").write_text("<title>Development report</title>")
            (static / "commit-abcdef0.txt").write_text("Synthetic notes")
            with self.assertRaisesRegex(pages.PagesError, "asset filename"):
                self.command("preflight", "--category", "开发报告", source=static)
        self.assertFalse((self.remote / "refs/heads/main").exists())

    def test_development_report_embedded_base64_preserves_asset_review(self):
        payload = "AA/mr4DSSDg3/MR7+OCD"
        fragments = (
            f'<img src="data:image/png;base64,{payload}">',
            f'<style>@font-face {{src: url(data:font/woff2;base64,{payload});}}</style>',
            f'<style>.image {{background: url("data:image/png;base64,{payload}");}}</style>',
            '<script type="application/json">{"image":"data:image/png;base64,AA%2Fmr4DSSDg3%2FMR7%2BOCD%3D"}</script>',
            '<img src="data:image/png;base64,AA%2F%6Dr4DSSDg3%2F%4DR7%2BOCD">',
        )
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                self.source.write_text("<title>Report</title>" + fragment)
                expected = {"reviewed_assets": {"index.html": hashlib.sha256(self.source.read_bytes()).hexdigest()}}
                self.assertEqual(self.command("preflight", "--category", "开发报告", source=self.source), [expected])
        self.source.write_text("<title>Report</title>" + "".join(fragments))
        with self.assertRaisesRegex(pages.PagesError, "assets require review"):
            self.command("push", "--category", "开发报告")
        self.command("push", "--category", "开发报告", *self.reviewed(self.source))
        self.assertIn(payload.encode(), self.published("public/reports/example/index.html"))

    def test_development_report_base64_does_not_hide_tracking_or_credentials(self):
        uri = "data:image/png;base64,AA/mr4DSSDg3/MR7+OCD"
        for fragment in (
            '<p>MR #42</p>',
            '<p><span>PR</span> #42</p>',
            '<script>{"commit":"abcdef0"}</script>',
            '<style>/* PR #42 */</style>',
            '<script>{"notes":"MR7"}</script>',
            '<a href="data:text/plain,MR7">notes</a>',
            '<img src="data:image/png;name=MR7;base64,AAAA">',
            '<img src="data:image/png;base64,AAAA%22%20MR7">',
        ):
            with self.subTest(fragment=fragment):
                self.source.write_text(f'<title>Report</title><img src="{uri}">' + fragment)
                with self.assertRaisesRegex(pages.PagesError, "development tracking information"):
                    self.command("preflight", "--category", "开发报告", source=self.source)
        self.source.write_text(f'<title>Report</title><img src="{uri}"><!-- ghp_' + "a" * 32 + ' -->')
        with self.assertRaisesRegex(pages.PagesError, "credential-like content"):
            self.command("preflight", "--category", "开发报告", source=self.source)
        self.source.write_text(f'<title>Report</title><img src="{uri}">')
        with self.assertRaisesRegex(pages.PagesError, "publication metadata"):
            self.command("push", "--category", "开发报告", "--summary", "PR #42")

    def test_development_report_update_inherits_preflight_and_keeps_topic(self):
        self.source.write_text('<title>Development report</title><p>分支：feat/feedback-list</p>')
        self.assertEqual(self.command("preflight", "--category", "开发报告", source=self.source),
                         [{"reviewed_assets": {}}])
        initial = self.command("push", "--category", "开发报告", "--topic", "feedback-development")[0]
        self.assertEqual(initial["publication"]["category"], "开发报告")
        self.source.write_text('<title>Development report</title><p>PR #42</p>')
        for destination, extra in (("reports/example", ("--replace",)),
                                   ("reports/example-v2", ("--topic", "feedback-development"))):
            with self.subTest(destination=destination):
                with self.assertRaisesRegex(pages.PagesError, "development tracking information"):
                    self.command("push", *extra, destination=destination)
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), initial["commit"])
        self.source.write_text('<title>Development report</title><p>分支：feat/feedback-list；已实现，待验证</p>')
        updated = self.command("push", "--replace")[0]["publication"]
        self.assertEqual(updated["topic"], "feedback-development")
        self.assertEqual(updated["category"], "开发报告")
        self.assertEqual(updated["action"], "replace")

    def test_development_report_replacement_cannot_keep_omitted_text_asset(self):
        static = self.root / "development"
        static.mkdir()
        (static / "index.html").write_text("<title>Development report</title>")
        asset = static / "notes.txt"
        asset.write_text("Synthetic safe notes")
        previous = self.command("push", "--category", "开发报告", source=static)[0]["commit"]
        asset.unlink()
        with self.assertRaisesRegex(pages.PagesError, "omitted asset"):
            self.command("push", "--replace", source=static)
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), previous)

    def test_replace_does_not_silently_keep_omitted_images(self):
        static = self.root / "static"
        static.mkdir()
        (static / "index.html").write_text("<title>Public report</title>")
        image = static / "old.png"
        image.write_bytes(b"test screenshot")
        old = self.command("push", *self.reviewed(static), source=static)[0]["commit"]
        image.unlink()
        with self.assertRaisesRegex(pages.PagesError, "omitted reviewable asset"):
            self.command("push", "--replace", source=static)
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), old)

    def test_homepage_refresh_is_deferred_without_deferring_catalog_or_report(self):
        cfg=json.loads(self.config.read_text())
        del cfg["cloudflare"]["homepage_refresh_hours"]
        self.config.write_text(json.dumps(cfg))
        epoch=1800000000
        with patch.object(pages.time,"time",return_value=epoch):
            first=self.command("push",destination="reports/first")[0]
        self.assertEqual(first["homepage"]["status"],"refreshed")
        home=self.published("public/index.html")
        marker=self.published(str(pages.HOMEPAGE_REFRESH_PATH))
        self.source.write_text("<title>Second</title><p>New search term</p>")
        with patch.object(pages.time,"time",return_value=epoch+21599), \
             patch.object(pages,"render_homepage",side_effect=AssertionError("must not render homepage")):
            second=self.command("publish","--timeout","3",destination="reports/second")
        self.assertEqual(second[0]["homepage"]["status"],"deferred")
        self.assertEqual(second[0]["index_stats"],{})
        self.assertEqual(second[-1]["files_verified"],1)
        self.assertEqual(self.published("public/index.html"),home)
        self.assertEqual(self.published(str(pages.HOMEPAGE_REFRESH_PATH)),marker)
        self.assertIn(b"reports/second",self.published(str(CATALOG_PATH)))
        self.assertIn(b"New search term",self.published("public/reports/second/index.html"))
        self.source.write_text("<title>Third</title>")
        with patch.object(pages.time,"time",return_value=epoch+21600):
            third=self.command("push",destination="reports/third")[0]
        self.assertEqual(third["homepage"]["status"],"refreshed")
        self.assertIn(b"New search term",self.published("public/index.html"))
        self.assertIn(b"reports/third",self.published("public/index.html"))
        self.source.write_text("<title>Fourth</title>")
        with patch.object(pages.time,"time",return_value=epoch+21601):
            self.assertEqual(self.command("push",destination="reports/fourth")[0]["homepage"]["status"],"deferred")
            old_head=run_git("--git-dir",self.remote,"rev-parse","main")
            planned=self.command("index","plan")[0]
            self.assertEqual(planned["homepage"]["status"],"refreshed")
            self.assertEqual(run_git("--git-dir",self.remote,"rev-parse","main"),old_head)
            refreshed=self.command("index","publish","--timeout","3")
        self.assertEqual(refreshed[0]["homepage"]["status"],"refreshed")
        self.assertIn(b"reports/fourth",self.published("public/index.html"))
        self.assertEqual(refreshed[-1]["files_verified"],1)

    def test_missing_or_invalid_homepage_receipt_forces_refresh_and_preserves_custom_page(self):
        cfg=json.loads(self.config.read_text())
        cfg["cloudflare"]["homepage_refresh_hours"]=6
        self.config.write_text(json.dumps(cfg))
        self.command("push",destination="reports/first")
        checkout=self.root/"receipt-edit"
        run_git("clone","--branch","main",self.remote,checkout)
        (checkout/pages.HOMEPAGE_REFRESH_PATH).write_text('{"refreshed_at":9999999999,"sha256":"invalid"}')
        self.commit_checkout(checkout)
        repaired=self.command("push",destination="reports/second")[0]
        self.assertEqual(repaired["homepage"]["status"],"refreshed")
        run_git("-C",checkout,"pull","--ff-only")
        (checkout/"public/index.html").write_text("<title>Custom home</title>")
        self.commit_checkout(checkout)
        with patch.object(pages,"render_homepage",side_effect=AssertionError("must not overwrite custom home")):
            custom=self.command("push",destination="reports/third")[0]
        self.assertEqual(custom["homepage"]["status"],"custom_or_unmanaged")
        self.assertEqual(self.published("public/index.html"),b"<title>Custom home</title>")

    def test_warm_publish_reuses_objects_and_search_without_changing_output(self):
        self.command("push", destination="reports/first")
        # First nonempty checkout populates the Git object store.
        self.source.write_text("<title>Second</title><h1>Second</h1><p>old text</p>")
        first = self.command("push", destination="reports/second")[0]
        self.assertEqual(first["index_stats"]["parsed_documents"], 1)
        self.assertEqual(first["index_stats"]["cache_hits"], 1)
        self.source.write_text("<title>Third</title><h1>Third</h1><p>new text</p>")
        original_git = pages.git
        calls = []
        def observed_git(config, directory, env, *args):
            calls.append(args[0])
            return original_git(config, directory, env, *args)
        with patch.object(pages, "git", observed_git):
            third = self.command("push", destination="reports/third")[0]
        self.assertNotIn("fetch", calls)
        self.assertIn("ls-remote", calls)
        self.assertEqual(third["index_stats"]["parsed_documents"], 1)
        self.assertEqual(third["index_stats"]["cache_hits"], 2)
        # Compare the complete HTML, not just the search results, against a
        # forced cold reconstruction on the exact same remote commit.
        with patch.dict(os.environ, {"TO_PAGES_NO_CACHE": "1"}):
            cold = self.command("index", "push")[0]
        self.assertEqual(cold["status"], "unchanged")
        self.assertEqual(cold["commit"], third["commit"])
        self.assertEqual(cold["index_stats"]["parsed_documents"], 3)
        self.source.write_text("<title>Second</title><h1>Second</h1><p>changed text</p>")
        revised = self.command("push", "--replace", destination="reports/second")[0]
        self.assertEqual(revised["index_stats"]["parsed_documents"], 1)
        self.assertEqual(revised["index_stats"]["cache_hits"], 2)
        self.assertIn(b"changed text", self.published("public/index.html"))
        self.assertNotIn(b"old text", self.published("public/index.html"))

    def test_replace_preserves_other_paths_and_identical_publish_has_no_commit(self):
        first = self.command("publish", "--timeout", "3")
        prepared_source = self.root / "prepared.html"
        prepared_source.write_bytes(self.published("public/reports/example/index.html"))
        unchanged = self.command("publish", "--timeout", "3", source=prepared_source)
        self.assertEqual(first[0]["commit"], unchanged[0]["commit"])
        self.assertEqual(unchanged[0]["status"], "unchanged")
        extra = self.root / "other"
        run_git("clone", "--branch", "main", self.remote, extra)
        (extra / "unrelated.txt").write_text("keep me")
        self.commit_checkout(extra)
        self.source.write_text("<title>Version two</title>")
        with self.assertRaisesRegex(pages.PagesError, "already exists"):
            self.command("publish", "--timeout", "3")
        self.command("publish", "--replace", "--timeout", "3")
        self.assertEqual(run_git("--git-dir", self.remote, "show", "main:unrelated.txt"), "keep me")

    def test_stale_homepage_fails_publish_but_verify_checks_the_selected_source(self):
        self.stale_paths.add("/collection/")
        with self.assertRaisesRegex(pages.PagesError, "index.html content differs"):
            self.command("publish", "--timeout", "1")
        home = self.published("public/index.html")
        self.assertIn(b'href="./reports/example/"', home)
        self.assertIn("/collection/reports/example/index.html", self.requested_paths)
        self.assertIn("/collection/", self.requested_paths)
        result = self.command("verify", "--timeout", "3")
        self.assertEqual(result[0]["status"], "verified")
        self.assertEqual(result[0]["files_verified"], 1)

    def test_stale_report_fails_publish(self):
        self.stale_paths.add("/collection/reports/example/index.html")
        with self.assertRaisesRegex(pages.PagesError, "reports/example/index.html content differs"):
            self.command("publish", "--timeout", "1")
        self.assertIn(b"<title>Version one</title>", self.published("public/reports/example/index.html"))

    def test_equal_titles_and_version_suffixes_remain_separate_topics(self):
        self.source.write_text(
            '<title>Rook &lt;iframe&gt; &amp; 工作台</title><h1>适用 <em>版本一</em></h1><h1>多余正文标题</h1>',
            encoding="utf-8",
        )
        self.command("push", destination="reports/rook-v1")
        first_report = self.published("public/reports/rook-v1/index.html")
        self.source.write_text(
            '<title>Rook &lt;iframe&gt; &amp; 工作台</title>'
            '<meta name="description" content="说明 &lt;script&gt; &amp; &quot;版本二&quot;">',
            encoding="utf-8",
        )
        self.command("publish", "--timeout", "3", destination="reports/rook-v2 & notes")
        homepage = self.published("public/index.html").decode("utf-8")
        self.assertIn("2 个专题", homepage)
        self.assertEqual(homepage.count('class="static-doc-title"'), 2)
        self.assertEqual(homepage.count(">Rook &lt;iframe&gt; &amp; 工作台</a>"), 2)
        self.assertIn('href="./reports/rook-v1/"', homepage)
        self.assertIn('href="./reports/rook-v2%20%26%20notes/"', homepage)
        self.assertIn("reports/rook-v2 &amp; notes/", homepage)
        self.assertIn("适用 版本一", homepage)
        # A secondary heading is searchable, never promoted to a document.
        self.assertNotIn("多余正文标题", str(archive_data(homepage.encode("utf-8"))))
        search_data = json.loads(homepage.split('<script id="search-data" type="application/json">', 1)[1].split("</script>", 1)[0])
        self.assertIn("多余正文标题", str(search_data))
        self.assertIn("说明 &lt;script&gt; &amp; &quot;版本二&quot;", homepage)
        self.assertEqual(first_report, self.published("public/reports/rook-v1/index.html"))

    def test_topic_browsing_counts_collections_without_merging_documents_or_versions(self):
        self.command("push", "--topic", "design", "--project", "Rook", "--collection", "恢复",
                     destination="reports/design-v1")
        self.command("push", "--topic", "design", destination="reports/design-v2")
        self.command("push", "--project", "Rook", "--collection", "恢复", destination="reports/review")
        self.command("push", "--project", "Other", "--collection", "恢复", destination="reports/other")
        self.command("push", "--project", "Rook", destination="reports/unfiled-a")
        self.command("push", "--project", "Rook", destination="reports/unfiled-b")

        homepage = self.published("public/index.html")
        html = homepage.decode("utf-8")
        topics = archive_data(homepage)
        self.assertEqual(len(topics), 5)
        self.assertEqual(sum(len(topic["versions"]) for topic in topics), 6)
        self.assertIn("<p>4 个专题</p>", html)
        self.assertIn("Rook</span><span>3 个专题</span>", html)
        self.assertIn("Other</span><span>1 个专题</span>", html)
        self.assertEqual(html.count('class="static-collection"'), 4)
        self.assertEqual(html.count('class="static-doc-title"'), 5)
        self.assertEqual(html.count('class="static-history"'), 1)
        self.assertIn('href="./reports/design-v2/"', html)
        self.assertIn('href="./reports/design-v1/"', html)
        self.assertIn('href="./reports/unfiled-a/"', html)
        self.assertIn('href="./reports/unfiled-b/"', html)

    def test_explicit_topic_preserves_versions_and_replaces_only_the_selected_path(self):
        first_path = "reports/rook-v1"
        second_path = "reports/rook-v2"
        started = datetime.now(timezone.utc)
        self.command("push", "--topic", "rook", "--title", "Rook", "--category", "技术方案",
                     "--project", "发布", "--collection", "工作台", "--summary", "首版", destination=first_path)
        self.source.write_text("<title>Version two</title>")
        appended = self.command("push", "--topic", "rook", "--summary", "新增搜索", destination=second_path)[0]
        self.assertEqual(appended["publication"]["action"], "new_version")
        self.assertEqual(appended["publication"]["collection"], "工作台")
        old_report = self.published(f"public/{second_path}/index.html")
        baseline = self.command("catalog")[0]
        first, second = baseline["topics"][0]["versions"]
        self.assertEqual(baseline["topics"][0]["id"], "rook")
        self.assertEqual(baseline["topics"][0]["category"], "技术方案")
        self.assertEqual(baseline["topics"][0]["project"], "发布")
        self.assertEqual(baseline["topics"][0]["collection"], "工作台")
        self.assertEqual([(v["label"], v["path"]) for v in (first, second)],
                         [("v1", first_path), ("v2", second_path)])
        self.assertEqual(first["summary"], "首版")
        self.assertEqual(second["summary"], "新增搜索")
        self.assertEqual(second["digest"], content_digest({"index.html": old_report}))
        published = parse_timestamp(first["published_at"])
        self.assertLessEqual(started, published)
        self.assertLessEqual(published, datetime.now(timezone.utc))
        self.assertEqual(first["published_at"], first["updated_at"])
        archive = archive_data(self.published("public/index.html"))
        self.assertEqual([v["label"] for v in archive[0]["versions"]], ["v2", "v1"])

        self.source.write_text("<title>Amended first version</title>")
        replaced = self.command("push", "--replace", "--summary", "修订首版", destination=first_path)[0]
        self.assertEqual(replaced["publication"]["action"], "replace")
        self.assertEqual(replaced["publication"]["collection"], "工作台")
        recorded = self.command("catalog")[0]
        edited, kept = recorded["topics"][0]["versions"]
        self.assertEqual(kept, second)
        self.assertEqual(edited["published_at"], first["published_at"])
        self.assertGreater(parse_timestamp(edited["updated_at"]), published)
        self.assertNotEqual(edited["digest"], first["digest"])
        self.assertEqual(edited["summary"], "修订首版")
        self.assertEqual(self.published(f"public/{second_path}/index.html"), old_report)

        repeated = self.command("push", destination=first_path)[0]
        self.assertEqual(repeated["status"], "unchanged")
        self.assertEqual(repeated["publication"]["action"], "unchanged")
        self.assertEqual(repeated["commit"], replaced["commit"])
        self.assertEqual(self.command("catalog")[0], recorded)
        archive = archive_data(self.published("public/index.html"))
        self.assertEqual([v["label"] for v in archive[0]["versions"]], ["v2", "v1"])
        self.assertEqual(archive[0]["updated"], edited["updated_at"])
        self.assertEqual([v["date"] for v in archive[0]["versions"]],
                         [second["published_at"], first["published_at"]])

    def test_metadata_only_edit_keeps_report_time_and_content_digest(self):
        self.command("push")
        original = self.command("catalog")[0]["topics"][0]["versions"][0]
        old_body = self.published("public/reports/example/index.html")
        before = run_git("--git-dir", self.remote, "rev-parse", "main")
        planned = self.command("plan", "--collection", "会话恢复")[0]
        self.assertEqual(planned["publication"]["action"], "update_metadata")
        self.assertEqual(planned["publication"]["collection"], "会话恢复")
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), before)
        updated = self.command("push", "--title", "New title", "--category", "使用文档",
                               "--collection", "会话恢复", "--summary", "New summary")[0]
        self.assertEqual(updated["publication"]["action"], "update_metadata")
        topic = self.command("catalog")[0]["topics"][0]
        self.assertEqual(topic["title"], "New title")
        self.assertEqual(topic["category"], "使用文档")
        self.assertEqual(topic["collection"], "会话恢复")
        self.assertEqual(topic["versions"], [{**original, "summary": "New summary"}])
        self.assertEqual(self.published("public/reports/example/index.html"), old_body)
        cleared = self.command("push", "--collection", "")[0]
        self.assertEqual(cleared["publication"]["action"], "update_metadata")
        cleared_topic = self.command("catalog")[0]["topics"][0]
        self.assertEqual(cleared_topic["collection"], "")
        self.assertEqual(cleared_topic["versions"], topic["versions"])

    def test_new_documents_reuse_project_and_collection_spelling(self):
        first = self.command("push", "--project", " Rook ", "--collection", " Session ")[0]
        second = self.command("push", "--project", "rook", "--collection", "session",
                              destination="reports/another")[0]
        self.assertEqual(first["publication"]["action"], "new_topic")
        self.assertEqual(second["publication"]["action"], "new_topic")
        topics = self.command("catalog")[0]["topics"]
        self.assertEqual([topic["project"] for topic in topics], ["Rook", "Rook"])
        self.assertEqual([topic["collection"] for topic in topics], ["Session", "Session"])
        self.command("push", "--project", " DaVinci ", "--collection", "SESSION", destination="reports/third")
        third = self.command("catalog")[0]["topics"][2]
        self.assertEqual(third["project"], "DaVinci")
        self.assertEqual(third["collection"], "SESSION")
        moved = self.command("push", "--project", "davinci")[0]["publication"]
        self.assertEqual((moved["project"], moved["collection"]), ("DaVinci", "SESSION"))
        self.assertEqual(moved["action"], "update_metadata")

    def test_legacy_schema_migration_is_read_only_until_written(self):
        self.command("push", "--topic", "session", "--project", "Rook", "--summary", "Original")
        self.source.write_text("<title>Session second version</title>")
        self.command("push", "--topic", "session", destination="reports/session-v2")
        self.command("push", "--project", "Rook", destination="reports/another")
        checkout = self.root / "legacy-catalog"
        run_git("clone", "--branch", "main", self.remote, checkout)
        path = checkout / CATALOG_PATH
        legacy = json.loads(path.read_bytes())
        legacy["schema"] = 1
        for topic in legacy["topics"]:
            topic.pop("collection")
        legacy["topics"][0]["project"] = " Rook "
        legacy["topics"][1]["project"] = "rook"
        path.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
        self.commit_checkout(checkout)
        before = run_git("--git-dir", self.remote, "rev-parse", "main")
        body = self.published(CATALOG_PATH)
        original_versions = [topic["versions"] for topic in legacy["topics"]]

        migrated = self.command("catalog")[0]
        self.assertEqual(migrated["schema"], 2)
        self.assertEqual([topic["project"] for topic in migrated["topics"]], ["Rook", "Rook"])
        self.assertEqual([topic["collection"] for topic in migrated["topics"]], ["", ""])
        self.assertEqual([topic["versions"] for topic in migrated["topics"]], original_versions)
        for old, new in zip(legacy["topics"], migrated["topics"]):
            for field in ("id", "title", "description", "category"):
                self.assertEqual(old[field], new[field])
        self.assertEqual(self.published(CATALOG_PATH), body)
        plan = self.command("index", "plan")[0]
        self.assertIn(str(CATALOG_PATH), plan["changed_files"])
        self.assertNotIn("publication", plan)
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), before)

        self.command("index", "push")
        self.assertEqual(json.loads(self.published(CATALOG_PATH)), migrated)
        repeated = self.command("index", "push")[0]
        self.assertEqual(repeated["status"], "unchanged")

    def test_schema_two_requires_a_text_collection(self):
        self.command("push")
        checkout = self.root / "invalid-collection"
        run_git("clone", "--branch", "main", self.remote, checkout)
        path = checkout / CATALOG_PATH
        baseline = json.loads(path.read_bytes())
        self.assertEqual(baseline["schema"], 2)
        for collection in (None, [], {}):
            invalid = json.loads(json.dumps(baseline))
            invalid["topics"][0]["collection"] = collection
            path.write_text(json.dumps(invalid))
            with self.subTest(collection=collection), self.assertRaisesRegex(pages.PagesError, "Invalid catalog collection"):
                load_catalog(checkout, "public")
        invalid = json.loads(json.dumps(baseline))
        invalid["topics"][0].pop("collection")
        path.write_text(json.dumps(invalid))
        with self.assertRaisesRegex(pages.PagesError, "Invalid catalog topic fields"):
            load_catalog(checkout, "public")

    def test_conflicting_topic_or_label_does_not_mutate_remote(self):
        initial = self.command("push", "--topic", "rook", "--version", "draft")[0]["commit"]
        for options, destination in (
            (("--topic", "other"), "reports/example"),
            (("--version", "stable"), "reports/example"),
            (("--topic", "rook", "--version", "draft"), "reports/other"),
        ):
            with self.subTest(options=options), self.assertRaisesRegex(pages.PagesError, "already belongs"):
                self.command("push", *options, destination=destination)
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), initial)

    def test_report_path_alias_preserves_published_tree_and_catalog(self):
        self.require_case_insensitive_checkout()
        original_path = "reports/Case"
        result = self.command("publish", "--topic", "original", "--timeout", "3", destination=original_path)
        self.assertEqual(result[-1]["status"], "verified")
        tree = run_git("--git-dir", self.remote, "ls-tree", "-r", "main")
        catalog = self.published(CATALOG_PATH)
        report_path = f"public/{original_path}/index.html"
        report = self.published(report_path)
        edited = self.root / "edited.html"
        edited.write_text("<title>Edited report</title>")

        for destination, source, replace in (
            ("reports/case", self.source, False),
            ("reports/case", self.source, True),
            ("reports/case", edited, False),
            ("reports/case", edited, True),
            ("Reports/Case", edited, True),
        ):
            options = ("--replace",) if replace else ()
            with self.subTest(destination=destination, source=source.name, replace=replace):
                with self.assertRaisesRegex(pages.PagesError, "Path spelling conflicts"):
                    self.command("publish", "--topic", "other", "--timeout", "1", *options,
                                 destination=destination, source=source)

        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), result[0]["commit"])
        self.assertEqual(run_git("--git-dir", self.remote, "ls-tree", "-r", "main"), tree)
        self.assertEqual(self.published(CATALOG_PATH), catalog)
        self.assertEqual(self.published(report_path), report)

    def test_asset_filename_alias_does_not_replace_published_file(self):
        self.require_case_insensitive_checkout()
        static = self.root / "static"
        static.mkdir()
        (static / "index.html").write_bytes(self.source.read_bytes())
        asset = static / "Image.png"
        asset.write_bytes(b"original image")
        initial = self.command("push", *self.reviewed(static), source=static)[0]["commit"]
        asset.rename(static / "image.png").write_bytes(b"edited image")

        with self.assertRaisesRegex(pages.PagesError, "Path spelling conflicts"):
            self.command("push", "--replace", *self.reviewed(static), source=static)
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), initial)
        self.assertEqual(self.published("public/reports/example/Image.png"), b"original image")

    def test_source_asset_aliases_are_rejected_before_git_staging(self):
        self.require_case_insensitive_checkout()
        config = pages.load_config(self.config)
        with pages.checkout(config) as (repo, env):
            files = {"index.html": b"report", "Asset.png": b"first", "asset.png": b"second"}
            with self.assertRaisesRegex(pages.PagesError, "Path spelling conflicts"):
                pages.stage(config, repo, env, "reports/example", files, False)
            self.assertEqual(run_git("-C", repo, "ls-files"), "")

    def test_catalog_and_homepage_reject_aliased_entry_names(self):
        self.require_case_insensitive_checkout()
        self.command("push")
        repo = self.root / "site"
        run_git("clone", "--branch", "main", self.remote, repo)
        site = repo / "public"

        for path in (CATALOG_PATH.parent, CATALOG_PATH, Path("public/reports/example/index.html"),
                     Path("public/index.html")):
            with self.subTest(path=path):
                entry = repo / path
                alias = entry.rename(entry.with_name(entry.name.upper()))
                try:
                    with self.assertRaisesRegex(pages.PagesError, "Path spelling conflicts"):
                        if path == Path("public/index.html"):
                            render_homepage(site)
                        else:
                            load_catalog(repo, "public")
                finally:
                    alias.rename(entry)

    def test_replace_cannot_write_another_version_inside_the_report_directory(self):
        self.command("push", "--topic", "rook", destination="reports/rook")
        second_path = "reports/rook/detail"
        second = self.command("push", "--topic", "rook", destination=second_path)[0]["commit"]
        static = self.root / "replacement"
        (static / "detail").mkdir(parents=True)
        (static / "index.html").write_text("<title>Edited first version</title>")
        (static / "detail" / "index.html").write_text("<title>Do not replace the second version</title>")
        with self.assertRaisesRegex(pages.PagesError, "overlap another catalog version"):
            self.command("push", "--replace", source=static, destination="reports/rook")
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), second)

    def test_index_bootstrap_preserves_separate_legacy_reports_with_unknown_dates(self):
        checkout = self.root / "legacy-site"
        run_git("clone", self.remote, checkout)
        run_git("-C", checkout, "checkout", "--orphan", "main")
        legacy_body = b"<title>Same legacy title</title>"
        for path in ("reports/legacy", "reports/legacy-v2"):
            entry = checkout / "public" / path / "index.html"
            entry.parent.mkdir(parents=True)
            entry.write_bytes(legacy_body)
        self.commit_checkout(checkout)

        before = run_git("--git-dir", self.remote, "rev-parse", "main")
        self.assertEqual(self.command("catalog"), [{"schema": 2, "output_dir": "public", "topics": []}])
        plan = self.command("index", "plan")[0]
        self.assertCountEqual(plan["changed_files"], ["public/index.html", str(CATALOG_PATH)])
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), before)
        result = self.command("index", "publish", "--timeout", "3")
        self.assertEqual(result[-1]["files_verified"], 1)
        self.assertEqual(self.requested_paths, ["/collection/"])
        self.assertEqual(self.published("public/reports/legacy/index.html"), legacy_body)
        self.assertEqual(json.loads(self.published(CATALOG_PATH))["topics"], [])
        legacy = archive_data(self.published("public/index.html"))
        self.assertEqual(len(legacy), 2)
        self.assertEqual({topic["category"] for topic in legacy}, {"未分类"})
        self.assertEqual({topic["updated"] for topic in legacy}, {None})
        self.assertEqual({topic["versions"][0]["href"] for topic in legacy},
                         {"./reports/legacy/", "./reports/legacy-v2/"})

        self.command("push", "--topic", "reports/legacy", destination="reports/new")
        archive = archive_data(self.published("public/index.html"))
        self.assertEqual(len({topic["id"] for topic in archive}), 3)
        self.assertEqual(self.published("public/reports/legacy-v2/index.html"), legacy_body)

    def test_root_output_directory_still_generates_homepage_and_catalog(self):
        config = json.loads(self.config.read_text())
        config["cloudflare"]["output_dir"] = "."
        self.config.write_text(json.dumps(config))
        self.command("push")
        record = self.command("catalog")[0]
        self.assertEqual(record["output_dir"], ".")
        self.assertEqual(json.loads(self.published(CATALOG_PATH)), record)
        self.assertIn(b'href="./reports/example/"', self.published("index.html"))
        self.assertIn(b"<title>Version one</title>", self.published("reports/example/index.html"))

    def test_catalog_corruption_stops_the_publish_before_remote_changes(self):
        self.command("push")
        checkout = self.root / "corrupt-catalog"
        run_git("clone", "--branch", "main", self.remote, checkout)
        catalog_file = checkout / CATALOG_PATH
        catalog = json.loads(catalog_file.read_bytes())
        catalog["topics"][0]["versions"][0]["updated_at"] = "2026-02-30T12:00:00Z"
        catalog_file.write_text(json.dumps(catalog))
        self.commit_checkout(checkout)

        before = run_git("--git-dir", self.remote, "rev-parse", "main")
        with self.assertRaisesRegex(pages.PagesError, "ISO UTC timestamps"):
            self.command("push", destination="reports/new")
        self.assertEqual(run_git("--git-dir", self.remote, "rev-parse", "main"), before)

    def test_generated_archive_escapes_metadata_and_encodes_relative_links(self):
        title = '</script><img src=x onerror="example()">'
        self.command("push", "--title", title, "--category", "<category>",
                     "--summary", title, destination="reports/javascript:report#notes?")
        homepage = self.published("public/index.html")
        self.assertNotIn(title.encode(), homepage)
        self.assertIn(b'&lt;/script&gt;&lt;img src=x onerror=&quot;example()&quot;&gt;', homepage)
        self.assertIn(b'href="./reports/javascript%3Areport%23notes%3F/"', homepage)
        self.assertFalse(any(tag == "img" for tag, attrs in HTMLTags(homepage).tags))
        data = archive_data(homepage)[0]
        self.assertEqual(data["title"], title)
        self.assertEqual(data["category"], "<category>")
        self.assertEqual(data["versions"][0]["summary"], title)

    def test_existing_custom_homepage_is_preserved_during_report_publish(self):
        checkout = self.root / "custom-site"
        run_git("clone", self.remote, checkout)
        run_git("-C", checkout, "checkout", "--orphan", "main")
        site = checkout / "public"
        site.mkdir()
        custom_home = b'<title>My custom homepage</title><!-- mentions to-pages:managed-index -->'
        (site / "index.html").write_bytes(custom_home)
        self.commit_checkout(checkout)
        result = self.command("publish", "--timeout", "3")
        self.assertEqual(result[-1]["files_verified"], 1)
        self.assertEqual(self.published("public/index.html"), custom_home)
        self.assertNotIn("/collection/", self.requested_paths)
        self.assertIn(b'href="/collection/"', self.published("public/reports/example/index.html"))

    def test_missing_url_refuses_before_push(self):
        config = json.loads(self.config.read_text())
        config["cloudflare"]["base_url"] = ""
        self.config.write_text(json.dumps(config))
        with self.assertRaisesRegex(pages.PagesError, "actual production URL"):
            self.command("publish")
        self.assertFalse((self.remote / "refs/heads/main").exists())

    def test_explicit_push_without_cloudflare_url_only_updates_git(self):
        config = json.loads(self.config.read_text())
        config["cloudflare"]["base_url"] = ""
        self.config.write_text(json.dumps(config))
        result = self.command("push")
        self.assertEqual([item["status"] for item in result], ["pushed"])
        self.assertIn(b'href="/"', self.published("public/reports/example/index.html"))
        self.assertIn(b'href="./reports/example/"', self.published("public/index.html"))
        self.assertEqual(self.requested_paths, [])

    def test_push_requires_a_site_url_when_the_report_has_a_base_href(self):
        config = json.loads(self.config.read_text())
        config["cloudflare"]["base_url"] = ""
        self.config.write_text(json.dumps(config))
        self.source.write_text('<base href="https://cdn.example/assets/">')

        with self.assertRaisesRegex(pages.PagesError, r"index\.html.*cloudflare\.base_url"):
            self.command("push")
        self.assertFalse((self.remote / "refs/heads/main").exists())

    def test_path_traversal_hidden_files_and_symlinks_are_rejected(self):
        for path in ("../outside", "/absolute", "reports/../outside", ".git/hooks", "reports//topic"):
            with self.assertRaises(pages.PagesError):
                pages.relative_path(path)
        directory = self.root / "source"
        directory.mkdir()
        (directory / "index.html").write_text("hi")
        link = directory / "link"
        link.symlink_to(self.source)
        with self.assertRaisesRegex(pages.PagesError, "symlink"):
            pages.source_files(directory)
        link.unlink()
        (directory / ".env").write_text("secret")
        with self.assertRaisesRegex(pages.PagesError, "hidden"):
            pages.source_files(directory)

    def test_plaintext_token_requires_private_config(self):
        config = json.loads(self.config.read_text())
        config["github"]["token"] = "unit-test-inline"
        self.config.write_text(json.dumps(config))
        self.config.chmod(0o644)
        with self.assertRaisesRegex(pages.PagesError, "chmod 600"):
            pages.load_config(self.config)
        self.config.chmod(0o600)
        self.assertEqual(pages.load_config(self.config)["token"], "unit-test-inline")

    def test_concurrent_push_is_rejected_without_losing_other_commit(self):
        self.command("publish", "--timeout", "3")
        other = self.root / "concurrent"
        run_git("clone", "--branch", "main", self.remote, other)
        config = pages.load_config(self.config)
        with pages.checkout(config) as (repo, env):
            (other / "concurrent.txt").write_text("new remote content")
            run_git("-C", other, "add", ".")
            run_git("-C", other, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-m", "Concurrent update")
            run_git("-C", other, "push", "origin", "main")
            pages.stage(config, repo, env, "reports/another", {"index.html": b"second report"}, False)
            pages.git(config, repo, env, "-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-m", "Report")
            with self.assertRaisesRegex(pages.PagesError, "rejected"):
                pages.git(config, repo, env, "push", "origin", "HEAD:refs/heads/main")
        self.assertEqual(run_git("--git-dir", self.remote, "show", "main:concurrent.txt"), "new remote content")


class NavigationTests(unittest.TestCase):
    def test_report_with_base_and_csp_has_an_absolute_static_fallback(self):
        source = (
            b'<!doctype html><head><meta http-equiv="Content-Security-Policy" content="script-src \'none\'">'
            b'<base href="https://cdn.example/assets/" target="_blank"></head>'
            b'<body><img src="report.png"></body>'
        )
        base_url = "https://reports.example/sub%20folder&copy;/"
        prepared = prepare_html(source, base_url)
        repeated = prepare_html(prepared, base_url)
        tags = HTMLTags(repeated).tags
        links = [attrs for tag, attrs in tags if tag == "a"]
        policies = [attrs.get("content") for tag, attrs in tags
                    if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy"]

        self.assertEqual(repeated, prepared)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["href"], "https://reports.example/sub%20folder&copy;/")
        self.assertEqual(links[0]["data-site-path"], "/sub%20folder&copy;/")
        self.assertEqual(links[0]["target"], "_self")
        self.assertEqual([attrs for tag, attrs in tags if tag == "base"], [
            {"href": "https://cdn.example/assets/", "target": "_blank"},
        ])
        self.assertEqual(policies, ["script-src 'none'"])
        self.assertIn(("img", {"src": "report.png"}), tags)

    def test_site_path_preserves_reserved_url_characters(self):
        prepared = prepare_html(b"<title>Report</title>", "https://reports.example/collection;v1/a@b+c/")
        links = [attrs for tag, attrs in HTMLTags(prepared).tags if tag == "a"]
        self.assertEqual(links[0]["href"], "/collection;v1/a@b+c/")
        self.assertEqual(links[0]["data-site-path"], "/collection;v1/a@b+c/")

    def test_static_fallback_stays_on_the_preview_without_an_active_base_href(self):
        for source in (b"<title>Report</title>", b'<base target="_blank">',
                       b'<template><base href="https://cdn.example/assets/"></template>'):
            with self.subTest(source=source):
                prepared = prepare_html(source, "https://reports.example/collection")
                links = [attrs for tag, attrs in HTMLTags(prepared).tags if tag == "a"]
                self.assertEqual(len(links), 1)
                self.assertEqual(links[0]["href"], "/collection/")
                self.assertEqual(links[0]["data-site-path"], "/collection/")
                self.assertEqual(links[0]["target"], "_self")

    def test_preparation_preserves_markup_and_ignores_fake_tags_inside_raw_text(self):
        first = b'<!DOCTYPE html>\r\n<html lang="zh"><head>'
        body = (
            b'<title>A title &amp; text</title>'
            b'<script>const tag = "</body><head><meta charset=ascii>";'
            b'const marker = "<!-- to-pages:back-link:start -->fake<!-- to-pages:back-link:end -->";</script>'
            b'</head><body><textarea><head><meta charset=ascii></textarea>'
            b'<img src="images/as-is.svg"><script src="./scripts/report.js"></script>\r\n'
        )
        end = b"</body></html>\r\n"
        source = first + body + end
        prepared = prepare_html(source, "https://reports.example/sub%20folder")
        before, marker, rest = prepared.rpartition(b"<!-- to-pages:back-link:start -->")
        self.assertEqual(before, first + b'<meta charset="utf-8">' + body)
        self.assertTrue(marker)
        self.assertTrue(rest.endswith(b"<!-- to-pages:back-link:end -->" + end))
        self.assertIn(b'href="/sub%20folder/"', rest)
        self.assertNotIn(b"reports.example", rest)
        self.assertEqual(prepare_html(prepared, "https://preview.example/sub%20folder/"), prepared)
        moved = prepare_html(prepared, "https://preview.example/new-root")
        self.assertIn(b'href="/new-root/"', moved)
        self.assertNotIn(b'href="/sub%20folder/"', moved)
        self.assertEqual(moved.count("返回导航".encode("utf-8")), 1)

    def test_utf8_declaration_precedes_report_content_and_can_retain_existing_meta(self):
        fragment = '<title>你好</title><p>验证</p>'.encode("utf-8")
        prepared = prepare_html(fragment, "")
        self.assertTrue(prepared.startswith(b'<meta charset="utf-8">' + fragment))
        correct = b'<!doctype html><head><meta CHARSET="UTF-8"><title>test</title></head>'
        self.assertTrue(prepare_html(correct, "").startswith(correct))
        legacy = b'<!doctype html><head><meta http-equiv="Content-Type" content="text/html; charset=latin1"></head>'
        updated = prepare_html(legacy, "")
        self.assertTrue(updated.startswith(b'<!doctype html><head><meta charset="utf-8"></head>'))
        self.assertNotIn(b"latin1", updated)
        self.assertEqual(prepare_html(updated, ""), updated)

    def test_back_link_precedes_unclosed_comment_or_template(self):
        doctype = b"<!doctype html>"
        body = b"<title>Report</title><h1>Visible</h1>"
        for extra, tail in (
            (b"", b"<!-- build metadata"),
            (b"", b"<template><div>Saved content"),
            (b'<script>const metadata = "<!--";</script>', b"<!-- build metadata </body>"),
        ):
            with self.subTest(tail=tail):
                prepared = prepare_html(doctype + body + extra + tail, "")
                before, _, after = prepared.partition(b"<!-- to-pages:back-link:start -->")
                self.assertEqual(before, doctype + b'<meta charset="utf-8">' + body + extra)
                self.assertTrue(after.endswith(b"<!-- to-pages:back-link:end -->" + tail))
                self.assertEqual(prepare_html(prepared, ""), prepared)

    def test_replacing_a_back_link_also_replaces_encoding_metadata_inside_it(self):
        prefix = b"<!doctype html><head>"
        suffix = b"</head><body><h1>Report</h1></body>"
        start = b"<!-- to-pages:back-link:start -->"
        end = b"<!-- to-pages:back-link:end -->"
        for encoding in (b"latin1", b"utf-8"):
            with self.subTest(encoding=encoding):
                source = prefix + start + b'<meta charset="' + encoding + b'">Stale link' + end + suffix
                prepared = prepare_html(source, "")
                self.assertTrue(prepared.startswith(prefix + b'<meta charset="utf-8">' + start))
                self.assertTrue(prepared.endswith(end + suffix))
                self.assertEqual(prepared.count(end), 1)
                self.assertNotIn(b"Stale link", prepared)
                self.assertEqual(prepare_html(prepared, ""), prepared)

    def test_catalog_rejects_symlink_to_metadata_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / CATALOG_PATH
            file.parent.mkdir()
            file.symlink_to(root / "external.json")
            with self.assertRaisesRegex(pages.PagesError, "without symlinks"):
                load_catalog(root, "public")

    def test_catalog_refreshes_a_homepage_with_crlf_ownership_marker(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "index.html").write_bytes(
                b"<!doctype html>\r\n<!-- to-pages:managed-index -->\r\n<title>Old catalog</title>"
            )
            report = root / "new-report"
            report.mkdir()
            (report / "index.html").write_bytes(b"<title>New report</title>")

            homepage = render_homepage(root)

            self.assertIsNotNone(homepage)
            self.assertIn(b'<a href="./new-report/">New report</a>', homepage)
            self.assertNotIn(b"Old catalog", homepage)

    def test_catalog_ignores_hidden_and_linked_entries_and_can_adopt_a_custom_home(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "public"
            hidden = root / ".hidden"
            visible = root / "visible"
            linked_index = root / "linked-index"
            outside = Path(temporary) / "outside"
            for directory in (hidden, visible, linked_index, outside):
                directory.mkdir(parents=True, exist_ok=True)
            (hidden / "index.html").write_text("<title>Hidden</title>")
            (visible / "index.html").write_text("<h1>Visible</h1>")
            (outside / "index.html").write_text("<title>Outside</title>")
            (linked_index / "index.html").symlink_to(outside / "index.html")
            (root / "linked-dir").symlink_to(outside, target_is_directory=True)
            index = root / "index.html"
            index.write_bytes(b"<!doctype html><title>Custom home</title>")

            self.assertIsNone(render_homepage(root))
            adopted = render_homepage(root, adopt=True)
            self.assertIn(b'href="./visible/"', adopted)
            self.assertIn(b'>Visible</a>', adopted)
            self.assertNotIn(b"Hidden", adopted)
            self.assertNotIn(b"Outside", adopted)
            self.assertNotIn(b"Custom home", adopted)
            self.assertEqual(adopted.count(b'class="static-doc-title"'), 1)
            self.assertEqual(index.read_bytes(), b"<!doctype html><title>Custom home</title>")
            index.write_bytes(adopted)
            self.assertEqual(render_homepage(root), adopted)


if __name__ == "__main__":
    unittest.main()
