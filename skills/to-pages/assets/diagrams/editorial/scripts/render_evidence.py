"""Explicit local reuse of complete, previously captured rendering evidence.

This does not certify a fresh browser run. Cache misses always fall back to
the original checker, and failed/unverified results are never reused.
"""
import hashlib
from importlib.metadata import version
import inspect
import json
import os
from pathlib import Path
import platform
import stat
import subprocess
import sys
import tempfile
import time
import zipfile

LIMIT = 64 * 1024 * 1024
TOTAL = 128 * 1024 * 1024
MAX_BUNDLES = 8


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity(path):
    p = Path(path).resolve(strict=True)
    s = p.stat()
    return [str(p), s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def tree(root):
    return [identity(p) for p in sorted(root.rglob("*")) if p.is_file()]


def local_environment(chromium):
    # Resolve via the installed Playwright rather than guessing browser paths.
    # No Chromium process is launched on this path.
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        exe = Path(chromium or p.chromium.executable_path).resolve(strict=True)
    if not exe.is_file() or not os.access(exe, os.X_OK):
        raise ValueError("browser executable unavailable")
    browsers = [identity(exe)]
    if chromium is None:
        # Playwright normally launches its separate headless shell. Include
        # that actual installation as well as the full Chromium distribution.
        installation = next((p for p in exe.parents if p.name.startswith("chromium-")), None)
        if installation is None:
            raise ValueError("unknown Chromium installation")
        shell = installation.with_name(installation.name.replace("chromium-", "chromium_headless_shell-", 1))
        if not shell.is_dir():
            raise ValueError("headless Chromium unavailable")
        browsers.extend(tree(installation))
        shell_files = tree(shell)
        if not shell_files:
            raise ValueError("empty headless Chromium installation")
        browsers.extend(shell_files)
    else:
        # Custom executables can depend on neighboring libraries and resources.
        # A complete package directory cannot generally be inferred.
        raise ValueError("custom Chromium requires a fresh check")
    system = platform.system()
    if system == "Linux":
        files = subprocess.check_output(["fc-list", "--format", "%{file}\\n"],
                                        text=True, timeout=5).splitlines()
        if not files:
            raise ValueError("font inventory unavailable")
        fonts = [identity(p) for p in sorted(set(files))]
        for root in (Path("/etc/fonts"), Path.home()/".config/fontconfig"):
            if root.is_dir():
                fonts.extend(tree(root))
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    elif system == "Darwin":
        roots = (Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home()/"Library/Fonts")
        fonts = [item for root in roots if root.is_dir() for item in tree(root)]
        if not fonts:
            raise ValueError("font inventory unavailable")
        boot = subprocess.check_output(["sysctl", "-n", "kern.boottime"], text=True, timeout=5).strip()
    else:
        raise ValueError("unsupported evidence environment")
    env = {k:v for k,v in os.environ.items() if k in ("LANG","PATH","HOME","TZ","DISPLAY","WAYLAND_DISPLAY")
           or k.startswith(("LC_","FONTCONFIG","LD_","DYLD_","PLAYWRIGHT_","XDG_"))}
    return [platform.platform(), sys.version, version("playwright"), boot, browsers, fonts, env]


class EvidenceCache:
    def __init__(self, source, chromium, min_font, theme_attribute, viewports,
                 report_probe, source_probe, checker, *, enabled=False):
        self.source = source
        self.enabled = enabled
        self.key = None
        self.file = None
        self.expected = [f"{width}-{theme}.png" for width in viewports for theme in ("light","dark")]
        if not enabled or os.environ.get("TO_PAGES_NO_CACHE") == "1":
            return
        try:
            root = Path(os.environ.get("XDG_CACHE_HOME", "")).expanduser()
            if not root.is_absolute():
                root = Path.home()/".cache"
            root = root/"to-pages"/"render-evidence"
            root.mkdir(parents=True, mode=0o700, exist_ok=True)
            info = root.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                return
            probe_path = inspect.getsourcefile(source_probe) if source_probe else None
            self.source_sha = sha(source.read_bytes())
            key = [self.source_sha, sha(checker.read_bytes()), sha(Path(__file__).read_bytes()),
                   report_probe, sha(Path(probe_path).read_bytes()) if probe_path else None,
                   min_font, theme_attribute, list(viewports), local_environment(chromium)]
            self.key = sha(json.dumps(key, sort_keys=True, separators=(",",":")).encode())
            self.file = root/(self.key+".zip")
        except Exception:
            # Unknown or incomplete environment means no reuse, never pass.
            self.key = self.file = None

    def restore(self, output):
        if self.file is None:
            return None
        try:
            info = self.file.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_size > LIMIT:
                return None
            with zipfile.ZipFile(self.file) as archive:
                entries = archive.infolist()
                expected = set(self.expected + ["manifest.json", "render.json"])
                if len(entries) != len(expected) or {e.filename for e in entries} != expected:
                    return None
                if sum(e.file_size for e in entries) > LIMIT:
                    return None
                manifest = json.loads(archive.read("manifest.json"))
                if manifest["key"] != self.key:
                    return None
                data = {name:archive.read(name) for name in expected-{"manifest.json"}}
                if {name:sha(body) for name,body in data.items()} != manifest["hashes"]:
                    return None
            result = json.loads(data.pop("render.json"))
            if result["sha256"] != self.source_sha or result["status"] not in ("pass","review"):
                return None
            if [run["screenshot"] for run in result["runs"]] != self.expected:
                return None
            if any(not body.startswith(b"\x89PNG\r\n\x1a\n") for body in data.values()):
                return None
            output.mkdir(parents=True, exist_ok=True)
            for name,body in data.items():
                (output/name).write_bytes(body)
            result["source"] = str(self.source)
            result["evidence"] = {"mode":"reused", "captured_at":manifest["captured_at"],
                                  "environment_key":self.key}
            (output/"render.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n", encoding="utf-8")
            return result
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, RuntimeError):
            return None

    def store(self, result, output):
        if not self.enabled:
            return
        captured = int(time.time())
        result["evidence"] = {"mode":"fresh","captured_at":captured,"environment_key":self.key}
        (output/"render.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n", encoding="utf-8")
        if self.file is None or result["status"] not in ("pass","review") or result["sha256"] != self.source_sha:
            return
        try:
            if sha(self.source.read_bytes()) != self.source_sha:
                return
            names = self.expected + ["render.json"]
            if [run["screenshot"] for run in result["runs"]] != self.expected:
                return
            if sum((output/name).stat().st_size for name in names) > LIMIT-65536:
                return
            data = {name:(output/name).read_bytes() for name in names}
            manifest = {"key":self.key,"captured_at":captured,
                        "hashes":{name:sha(body) for name,body in data.items()}}
            with tempfile.TemporaryDirectory(prefix="capture-",dir=self.file.parent) as tmp:
                path = Path(tmp)/"bundle.zip"
                fd = os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                with os.fdopen(fd,"wb") as raw, zipfile.ZipFile(raw,"w",compression=zipfile.ZIP_STORED) as archive:
                    archive.writestr("manifest.json",json.dumps(manifest))
                    for name,body in data.items():
                        archive.writestr(name,body)
                if path.stat().st_size > LIMIT:
                    return
                os.replace(path,self.file)
            entries = []
            for p in self.file.parent.glob("*.zip"):
                try:
                    info = p.lstat()
                    if stat.S_ISREG(info.st_mode):
                        entries.append((info.st_mtime_ns,info.st_size,p))
                except OSError:
                    pass
            entries.sort()
            size = sum(e[1] for e in entries)
            while len(entries)>MAX_BUNDLES or size>TOTAL:
                _,n,p = entries.pop(0)
                p.unlink(missing_ok=True)
                size -= n
        except (OSError,ValueError,KeyError,TypeError,RuntimeError):
            # Evidence capture is already complete; cache storage is optional.
            pass
