#!/usr/bin/env python3
import base64
import io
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
