import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from catalog import PagesError
from direct_bundle import prepare_bundle, ROUTE


class DirectBundleTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        self.base = root / "base.zip"
        self.out = root / "next.zip"
        self.assets = {
            "_worker.js": "test-approved-worker",
            "_routes.json": json.dumps(ROUTE),
            "index.html": "previous homepage",
            "reports/catalog.json": '{"reports":[{"path":"reports/original/index.html"}]}',
            "reports/original/index.html": "<h1>Original</h1>",
        }
        self.build_base()
        self.files = {"index.html": b"<h1>New report</h1>", "receipt.txt": b"Synthetic receipt"}
        self.destination = "reports/new"

    def build_base(self):
        with ZipFile(self.base, "w") as z:
            for p, b in self.assets.items():
                z.writestr(p, b)
        self.digest = hashlib.sha256(self.base.read_bytes()).hexdigest()

    def make(self, **kwargs):
        options = dict(base=self.base, digest=self.digest, files=self.files,
                       destination=self.destination, output=self.out)
        return prepare_bundle(**(options | kwargs))

    def test_preserve_worker_routes_and_old_report_and_add_catalogue_entry(self):
        result = self.make()
        self.assertEqual(result["status"], "bundle_prepared_not_deployed")
        self.assertEqual(result["reports"], 2)
        self.assertEqual(result["sha256"], hashlib.sha256(self.out.read_bytes()).hexdigest())
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)
        with ZipFile(self.out) as z:
            for p in ("_worker.js", "_routes.json", "reports/original/index.html"):
                self.assertEqual(z.read(p), self.assets[p].encode())
            self.assertIn("404.html", z.namelist())
            self.assertEqual(z.read("reports/new/receipt.txt"), b"Synthetic receipt")
            self.assertIn(b'href="/reports/new/"', z.read("index.html"))
            self.assertEqual(json.loads(z.read("reports/catalog.json"))["reports"][-1]["path"],
                             "reports/new/index.html")
        with self.assertRaises(FileExistsError):
            self.make()

    def test_rejects_wrong_digest_or_missing_gate(self):
        with self.assertRaises(PagesError):
            self.make(digest="0" * 64)
        self.assets["_routes.json"] = '{"version":1,"include":["/*"],"exclude":["/reports/*"]}'
        self.build_base()
        with self.assertRaises(PagesError):
            self.make()
        self.assertFalse(self.out.exists())

    def test_rejects_overlap_case_collisions_traversal_and_reserved_assets(self):
        for path in ("reports/original", "reports/Original", "reports/original/child", "../report"):
            with self.subTest(path=path), self.assertRaises(PagesError):
                self.make(destination=path)
        for file in ("../outside.html", "_worker.js", "_routes.json", ".env"):
            with self.subTest(file=file), self.assertRaises(PagesError):
                self.make(files={**self.files, file: b"denied"})
        self.assertFalse(self.out.exists())

    def test_new_report_must_pass_privacy_scan_and_asset_review(self):
        for name, body in [("index.html", b"username: internal-user-42"), ("photo.png", b"manual review")]:
            with self.subTest(name=name), self.assertRaises(PagesError):
                self.make(files={**self.files, name: body})
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
