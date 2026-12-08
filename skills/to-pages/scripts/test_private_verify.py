#!/usr/bin/env python3
import base64
import io
import hashlib
import time
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import to_pages as p
from catalog import PagesError


class PrivateVerifyTests(unittest.TestCase):
    def setUp(self):
        self.config = {"base_url": "https://owner.example", "private_password": "synthetic-test-password"}

    def test_authorization_exact_owner_origin(self):
        req = p.private_verification_request(self.config, "https://owner.example/reports/a/index.html")
        self.assertEqual(req.unredirected_hdrs["Authorization"], "Basic " + base64.b64encode(b"lemon:synthetic-test-password").decode())
        self.assertNotIn("Authorization", req.headers)
        for url in ["http://owner.example/a", "https://other.example/a", "https://owner.example:8443/a",
                    "https://owner.example/a?next=x", "https://owner.example/a#x"]:
            with self.subTest(url=url), self.assertRaises(PagesError):
                p.private_verification_request(self.config, url)

    def test_byte_verification_and_no_redirect_handler(self):
        class Opener:
            def open(self, req, timeout):
                self_test.assertIn("Authorization", req.unredirected_hdrs)
                return io.BytesIO(b"exact source")
        self_test = self
        with patch.object(p, "build_opener", return_value=Opener()) as build:
            result = p.verify(self.config, "reports/a", {"index.html": b"exact source"}, 1)
        self.assertEqual(result["access"], "private-owner")
        self.assertIsInstance(build.call_args.args[0], p.NoPrivateRedirect)
        self.assertIsNone(p.NoPrivateRedirect().redirect_request(None, None, 302, "", {}, "https://elsewhere.example/"))

    def test_missing_password_returns_original_url_without_network(self):
        cfg = {"base_url": "https://owner.example", "private_site": True, "private_password": None}
        with patch.object(p, "urlopen") as public, patch.object(p, "build_opener") as private:
            result = p.verify(cfg, "reports/a", {"index.html": b"private"}, 1)
        self.assertEqual(result, {"status": "unverified", "reason": "private_owner_password_unavailable",
                                  "access": "private-owner", "url": "https://owner.example/reports/a/",
                                  "files_verified": 0})
        public.assert_not_called()
        private.assert_not_called()

    def test_publish_share_verifies_exact_version_and_never_forwards_password(self):
        source = b"owner report bytes"
        body = b"static share body"
        link = "https://share.example/s/" + "a"*32 + "." + "b"*64 + "/"
        receipt = {"url": link, "expires_at": int(time.time()*1000)+86400000,
                   "source_sha256": hashlib.sha256(source).hexdigest(),
                   "content_sha256": hashlib.sha256(body).hexdigest(), "content_bytes": len(body)}
        calls = []
        class Response(io.BytesIO):
            def __init__(self, data, status):
                super().__init__(data)
                self.status = status
        class Opener:
            def open(self, req, timeout):
                calls.append(req)
                if len(calls) == 1:
                    return Response(json.dumps(receipt).encode(), 201)
                return Response(body, 200)
        with patch.object(p, "build_opener", return_value=Opener()) as build:
            result = p.publish_share(self.config, "reports/a", source, 3)
        self.assertEqual(result["share_url"], link)
        self.assertEqual(result["share_status"], "verified")
        self.assertEqual(result["share_ttl_hours"], 24)
        self.assertEqual(calls[0].get_method(), "POST")
        self.assertEqual(calls[0].full_url, "https://owner.example/__lp/publish-share")
        self.assertIn("Authorization", calls[0].unredirected_hdrs)
        self.assertIn(hashlib.sha256(source).hexdigest().encode(), calls[0].data)
        self.assertEqual(calls[1].full_url, link)
        self.assertEqual(calls[1].get_method(), "GET")
        self.assertNotIn("Authorization", calls[1].unredirected_hdrs)
        self.assertNotIn("Authorization", calls[1].headers)
        self.assertTrue(all(isinstance(call.args[0], p.NoPrivateRedirect) for call in build.call_args_list))

    def test_fast_share_binds_commit_and_verifies_anonymous_body_without_polling(self):
        source, body = b"source", b"snapshot"
        commit = "c"*40
        link = "https://share.example/s/" + "a"*32 + "." + "b"*64 + "/"
        receipt = {"url": link, "expires_at": int(time.time()*1000)+86400000,
                   "source_sha256": hashlib.sha256(source).hexdigest(),
                   "content_sha256": hashlib.sha256(body).hexdigest(), "content_bytes": len(body),
                   "kind": "commit-snapshot", "commit": commit}
        calls = []
        class Response(io.BytesIO):
            def __init__(self, data, status):
                super().__init__(data)
                self.status = status
        class Opener:
            def open(self, req, timeout):
                calls.append(req)
                if req.get_method() == "POST":
                    return Response(json.dumps(receipt).encode(), 201)
                return Response(body, 200)
        with patch.object(p, "build_opener", return_value=Opener()), \
             patch.object(p.time, "sleep", side_effect=AssertionError("must not poll")):
            result = p.publish_share(self.config, "reports/a", source, 3, commit=commit)
        self.assertEqual(result["share_status"], "verified")
        self.assertEqual(calls[0].full_url, "https://owner.example/__lp/publish-commit-share")
        self.assertIn(("commit="+commit).encode(), calls[0].data)
        self.assertNotIn("Authorization", calls[1].unredirected_hdrs)
        receipt["commit"] = "d"*40
        with patch.object(p, "build_opener", return_value=Opener()):
            self.assertEqual(p.publish_share(self.config, "reports/a", source, 3, commit=commit)["share_reason"],
                             "invalid_share_receipt")
        for reason in (b"Commit snapshot unavailable or unsupported", b"Published version differs"):
            with patch.object(p, "build_opener") as build, \
                 patch.object(p.time, "sleep", side_effect=AssertionError("must not retry")):
                build.return_value.open.side_effect = HTTPError(calls[0].full_url, 409, "error", {}, io.BytesIO(reason))
                result = p.publish_share(self.config, "reports/a", source, 3, commit=commit)
                self.assertEqual(result["share_status"], "unverified")
                self.assertEqual(build.return_value.open.call_count, 1)
                self.assertEqual(result.get("share_created"), False if reason.startswith(b"Commit snapshot") else None)

    def test_interactive_share_checks_shell_and_exact_anonymous_frame(self):
        source, shell = b"<html><script>void 0</script></html>", b"<iframe sandbox='allow-scripts'></iframe>"
        link = "https://share.example/s/" + "a"*32 + "." + "b"*64 + "/"
        receipt = {"url": link, "expires_at": int(time.time()*1000)+86400000,
                   "source_sha256": hashlib.sha256(source).hexdigest(),
                   "content_sha256": hashlib.sha256(shell).hexdigest(),
                   "content_bytes": len(shell), "mode": "interactive"}
        class Response(io.BytesIO):
            def __init__(self, data, status):
                super().__init__(data)
                self.status = status
        calls = []
        frame_body = source
        class Opener:
            def open(self, req, timeout):
                calls.append(req)
                if req.get_method() == "POST":
                    return Response(json.dumps(receipt).encode(), 201)
                return Response(frame_body if req.full_url.endswith("interactive.html") else shell, 200)
        with patch.object(p, "build_opener", return_value=Opener()) as build:
            result = p.publish_share(self.config, "reports/a", source, 3, interactive=True)
        self.assertEqual(result["share_status"], "verified")
        self.assertTrue(result["interactive_source_verified"])
        self.assertEqual(result["share_kind"], "interactive")
        self.assertEqual([r.full_url for r in calls],
                         ["https://owner.example/__lp/publish-interactive-share", link, link+"interactive.html"])
        for req in calls[1:]:
            self.assertNotIn("Authorization", req.unredirected_hdrs)
            self.assertNotIn("Authorization", req.headers)
            self.assertNotIn("Cookie", req.headers)
        self.assertTrue(all(isinstance(c.args[0], p.NoPrivateRedirect) for c in build.call_args_list))
        frame_body = source + b"unexpected"
        with patch.object(p, "build_opener", return_value=Opener()):
            result = p.publish_share(self.config, "reports/a", source, 3, interactive=True)
        self.assertEqual(result["share_status"], "unverified")
        self.assertEqual(result["share_reason"], "interactive_source_differs")
        self.assertEqual(result["share_url"], link)
        receipt.pop("mode")
        with patch.object(p, "build_opener", return_value=Opener()):
            result = p.publish_share(self.config, "reports/a", source, 3, interactive=True)
        self.assertEqual(result["share_reason"], "invalid_share_receipt")

    def test_automatic_share_uses_actual_mode_and_verifies_frame_without_resigning(self):
        source = b"<html>report<script>void 0</script></html>"
        link = "https://share.example/s/" + "a"*32 + "." + "b"*64 + "/"
        class Response(io.BytesIO):
            def __init__(self, data, status):
                super().__init__(data)
                self.status = status
        for mode in ("interactive", "fallback"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                body = b"<iframe sandbox='allow-scripts'></iframe>" if mode == "interactive" else b"<html>degraded static report</html>"
                receipt = {"url": link, "expires_at": int(time.time()*1000)+86400000,
                           "source_sha256": hashlib.sha256(source).hexdigest(),
                           "content_sha256": hashlib.sha256(body).hexdigest(), "content_bytes": len(body),
                           "mode": mode, "auto_fallback": True}
                calls = []
                class Opener:
                    def open(self, req, timeout):
                        calls.append(req)
                        if req.get_method() == "POST":
                            return Response(json.dumps(receipt).encode(), 201)
                        return Response(source if req.full_url.endswith("interactive.html") else body, 200)
                with patch.object(p, "build_opener", return_value=Opener()):
                    result = p.publish_share(self.config, "reports/a", source, 3, readback=Path(directory))
                self.assertEqual(result["share_status"], "verified")
                self.assertEqual(result["share_kind"], mode)
                self.assertTrue(result["share_auto_fallback"])
                self.assertEqual([r.full_url for r in calls],
                    ["https://owner.example/__lp/publish-share", link] + ([link+"interactive.html"] if mode == "interactive" else []))
                self.assertEqual(Path(result["readback_path"]).read_bytes(), source if mode == "interactive" else body)
                self.assertEqual(result.get("interactive_source_verified", False), mode == "interactive")
                for req in calls[1:]:
                    self.assertNotIn("Authorization", req.unredirected_hdrs)
                    self.assertNotIn("Authorization", req.headers)
                    self.assertNotIn("Cookie", req.headers)

    def test_interactive_share_never_falls_back_on_old_endpoint(self):
        with patch.object(p, "build_opener") as build, \
             patch.object(p.time, "sleep", side_effect=AssertionError("must not retry")):
            build.return_value.open.side_effect = HTTPError("https://owner.example/__lp/publish-interactive-share",
                                                            403, "error", {}, io.BytesIO(b"Forbidden"))
            result = p.publish_share(self.config, "reports/a", b"source", 3, interactive=True)
            self.assertEqual(result["share_status"], "unverified")
            self.assertEqual(build.return_value.open.call_count, 1)
        with self.assertRaises(PagesError):
            p.publish_share(self.config, "reports/a", b"source", 3, interactive=True, commit="c"*40)

    def test_publish_share_failure_is_not_a_verified_link(self):
        with patch.object(p, "build_opener") as build:
            build.return_value.open.side_effect = HTTPError("https://owner.example/__lp/publish-share", 409, "error", {}, None)
            result = p.publish_share(self.config, "reports/a", b"content", 3)
            self.assertEqual(result, {"share_status": "unverified", "share_reason": "share_creation_http_409"})
            self.assertEqual(build.return_value.open.call_count, 1)
        with patch.object(p, "build_opener") as build:
            result = p.publish_share({**self.config, "private_password": None}, "reports/a", b"content", 3)
            self.assertEqual(result["share_reason"], "private_owner_password_unavailable")
            build.assert_not_called()

    def test_password_source_is_optional_and_not_exposed(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"GITHUB_TOKEN": "fake-token", "LEMON_PASSWORD": "synthetic-test-password"}):
            f = Path(d) / "config.json"
            value = {"github":{"repo":"example/example"}, "cloudflare":{"base_url":"https://owner.example"}}
            f.write_text(json.dumps(value))
            self.assertIsNone(p.load_config(f)["private_password"])
            value["cloudflare"]["private_password_env"] = "LEMON_PASSWORD"
            f.write_text(json.dumps(value))
            self.assertEqual(p.load_config(f)["private_password"], "synthetic-test-password")
            value["cloudflare"]["private_password_env"] = "ABSENT_PRIVATE_TEST_PASSWORD"
            with patch.dict(os.environ, {"ABSENT_PRIVATE_TEST_PASSWORD": ""}):
                f.write_text(json.dumps(value))
                cfg = p.load_config(f)
                self.assertTrue(cfg["private_site"])
                self.assertIsNone(cfg["private_password"])
            value["cloudflare"]["private_password"] = "not-allowed"
            f.write_text(json.dumps(value))
            with self.assertRaises(PagesError):
                p.load_config(f)


if __name__ == "__main__":
    unittest.main()
