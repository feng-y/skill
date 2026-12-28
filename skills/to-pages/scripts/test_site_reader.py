import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from catalog import PagesError
from site_reader import reader_config, report_path

TOKEN = "A" * 32


class SiteReaderTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / "reader.json"
        self.cli = Path(__file__).resolve().with_name("to_pages.py")
        self.base = {"base_url": "https://reader-example.pages.dev", "token_env": "TEST_READER_TOKEN"}
        self.write_config(self.base)
        self.env = {**os.environ, "TEST_READER_TOKEN": TOKEN,
                    "PATH": f"{self.home}:{os.environ['PATH']}"}
        curl = self.home / "curl"
        curl.write_text(f"""#!{sys.executable}
import json, os, sys
with open(os.environ['REQUEST_CAPTURE'], 'w') as f:
    json.dump(sys.argv[1:], f)
assert sys.stdin.read() == 'header = "Authorization: Bearer ' + os.environ['TEST_READER_TOKEN'] + '"\\n'
status = os.environ.get('TEST_STATUS', '200')
ctype = os.environ.get('TEST_TYPE', 'application/json')
body = os.environ.get('TEST_BODY', '{{"reports":[{{"path":"reports/example/"}}]}}')
sys.stdout.write(body + '\\n' + status + '\\n' + ctype)
sys.exit(int(os.environ.get('TEST_EXIT', '0')))
""", encoding="utf-8")
        curl.chmod(0o700)
        self.capture = self.home / "request.json"
        self.env["REQUEST_CAPTURE"] = str(self.capture)

    def write_config(self, reader):
        self.config.write_text(json.dumps({"reader": reader}), encoding="utf-8")

    def run_read(self, *args, **env):
        return subprocess.run([sys.executable, str(self.cli), "--config", str(self.config),
                               "read", *args], env={**self.env, **env},
                              capture_output=True, text=True, check=False)

    def test_read_verifies_exact_reviewed_bytes_without_printing_them(self):
        for path, mime, body in [
            ("reports/example/", "text/html", "<article>已审核</article>\n"),
            ("reports/example/assets/chart.png", "image/png", "fixture-image"),
        ]:
            with self.subTest(path=path):
                digest = hashlib.sha256(body.encode()).hexdigest()
                result = self.run_read(path, "--expect-sha256", digest, TEST_TYPE=mime, TEST_BODY=body)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), {
                    "status": "verified", "path": path, "sha256": digest,
                    "bytes": len(body.encode()), "verification_scope": "reader-response",
                })
                self.assertNotIn(TOKEN, self.capture.read_text())

    def test_expected_catalog_digest_does_not_override_transport_checks(self):
        body = '{"reports":[]}'
        digest = hashlib.sha256(body.encode()).hexdigest().upper()
        result = self.run_read("--expect-sha256", digest, TEST_BODY=body)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["path"], "reports/catalog.json")
        for status in ("302", "401", "403", "404"):
            with self.subTest(status=status):
                result = self.run_read("--expect-sha256", digest, TEST_BODY=body, TEST_STATUS=status)
                self.assertEqual(result.returncode, 1)
                self.assertNotIn(body, result.stdout + result.stderr)

    def test_stale_or_login_html_cannot_pass_readback(self):
        digest = hashlib.sha256(b"reviewed").hexdigest()
        for body in ("reviewed\n", "<html>login</html>"):
            with self.subTest(body=body):
                result = self.run_read("reports/example/", "--expect-sha256", digest,
                                       TEST_TYPE="text/html", TEST_BODY=body)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(json.loads(result.stdout)["status"], "error")
                self.assertIn("content differs", result.stdout)
                self.assertNotIn(body.strip(), result.stdout + result.stderr)

    def test_invalid_expected_digest_stops_before_read(self):
        for digest in ("", "f" * 63, "g" * 64, "a" * 65):
            with self.subTest(digest=digest):
                result = self.run_read("reports/example/", "--expect-sha256", digest)
                self.assertEqual(result.returncode, 1)
                self.assertFalse(self.capture.exists())

    def test_live_catalog_does_not_load_publish_config_or_pass_token_in_argv(self):
        result = self.run_read()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)["reports"][0]["path"], "reports/example/")
        args = json.loads(self.capture.read_text())
        self.assertEqual(args[0], "-q")
        self.assertIn("-", args)
        self.assertNotIn("--location", args)
        self.assertNotIn(TOKEN, str(args))
        self.assertEqual(args[-1], "https://reader-example.pages.dev/api/read/reports/catalog.json")

    def test_read_defaults_to_reader_profile_and_honors_reader_override(self):
        default = self.home / ".config" / "to-pages" / "reader.json"
        default.parent.mkdir(parents=True)
        default.write_text(self.config.read_text())
        env = {k: v for k, v in self.env.items() if k != "TO_PAGES_READER_CONFIG"}
        env.update(HOME=str(self.home), TO_PAGES_CONFIG=str(self.home / "not-a-reader.json"))
        for override in [None, self.config]:
            with self.subTest(override=override):
                if override:
                    env["TO_PAGES_READER_CONFIG"] = str(override)
                    default.unlink()
                r = subprocess.run([sys.executable, str(self.cli), "read"],
                                   env=env, capture_output=True, check=False)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertIn(b"reports/example/", r.stdout)

    def test_reads_html_and_attachment_without_executing_or_wrapping_the_bytes(self):
        for path, mime, body in [
            ("reports/example/", "text/html; charset=utf-8", "<article>fixture</article>\n"),
            ("reports/example/evidence.txt", "text/plain", "fixture attachment\n")
        ]:
            with self.subTest(path=path):
                out = self.run_read(path, TEST_TYPE=mime, TEST_BODY=body)
                self.assertEqual(out.returncode, 0, out.stdout)
                self.assertEqual(out.stdout, body)
                self.assertTrue(json.loads(self.capture.read_text())[-1].endswith("/api/read/" + path))

    def test_denials_redirects_and_invalid_bodies_never_echo_response_or_secret(self):
        for status, mime, body in [
            ("302", "text/html", TOKEN), ("401", "text/plain", TOKEN),
            ("404", "text/html", TOKEN), ("200", "text/html", TOKEN),
            ("200", "application/json", '{"wrong": 42}')
        ]:
            with self.subTest(status=status, mime=mime):
                out = self.run_read(TEST_STATUS=status, TEST_TYPE=mime, TEST_BODY=body)
                self.assertEqual(out.returncode, 1)
                self.assertNotIn(body, out.stdout)
                self.assertNotIn(TOKEN, out.stdout + out.stderr)

    def test_rejects_non_report_paths_before_invoking_curl(self):
        for p in ["/reports/a", "reports/a/../b", "reports/a//b", "reports/%2F",
                  "reports/a?token=b", "https://other.example/reports/a", "api/read/reports/a",
                  "reports/a\\b", "reports/a#anchor", "reports/"]:
            with self.subTest(p=p), self.assertRaises(PagesError):
                report_path(p)
        self.assertFalse(self.capture.exists())

    def test_rejects_untrusted_config_shapes_before_network(self):
        for cfg in [
            {**self.base, "base_url": "http://reader-example.pages.dev"},
            {**self.base, "base_url": "https://a.test@b.test"},
            {**self.base, "base_url": "https://a.test/path"},
            {**self.base, "base_url": "https://a.test:443"},
            {**self.base, "token": TOKEN},
            {**self.base, "token_file": "anything"},
        ]:
            with self.subTest(cfg={k: v for k,v in cfg.items() if k!="token"}):
                self.write_config(cfg)
                self.assertEqual(self.run_read().returncode, 1)
        self.assertFalse(self.capture.exists())

    def test_missing_and_malformed_tokens_stop_before_network(self):
        for value in ["", "A" * 31, TOKEN + "\nX"]:
            with self.subTest(value_length=len(value)):
                self.assertEqual(self.run_read(TEST_READER_TOKEN=value).returncode, 1)
        self.assertFalse(self.capture.exists())

    def test_token_file_must_be_private_regular_and_not_a_link(self):
        path = self.home / "token"
        path.write_text(TOKEN + "\n")
        path.chmod(0o600)
        self.write_config({"base_url": self.base["base_url"], "token_file": "token"})
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(reader_config(self.config), (self.base["base_url"], TOKEN))
        path.chmod(0o644)
        with self.assertRaises(PagesError):
            reader_config(self.config)
        path.chmod(0o600)
        (self.home / "link").symlink_to(path)
        self.write_config({"base_url": self.base["base_url"], "token_file": "link"})
        with self.assertRaises(PagesError):
            reader_config(self.config)

    def test_size_and_transport_failure_show_no_body(self):
        for code in ("63", "7"):
            with self.subTest(code=code):
                out = self.run_read(TEST_EXIT=code, TEST_BODY=TOKEN)
                self.assertEqual(out.returncode, 1)
                self.assertNotIn(TOKEN, out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
