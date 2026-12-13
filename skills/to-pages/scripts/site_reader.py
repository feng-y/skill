"""Read protected report bytes from one configured Pages origin."""

import json
import os
from pathlib import Path
import re
import stat
import subprocess

from catalog import PagesError

MAX_BYTES = 25 * 1024 * 1024
CATALOG = "reports/catalog.json"
SEGMENT = r"[A-Za-z0-9_-][A-Za-z0-9_.-]*"
HOST_LABEL = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
ORIGIN = re.compile(rf"https://(?:{HOST_LABEL}\.)+{HOST_LABEL}/?")


def reader_config(path):
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))["reader"]
        origin = cfg["base_url"]
        if not isinstance(origin, str) or not ORIGIN.fullmatch(origin):
            raise PagesError("reader.base_url must be the authorized HTTPS origin without a path or port")
        keys = {"token_env", "token_file"}.intersection(cfg)
        if len(keys) != 1 or cfg.keys() - keys - {"base_url"}:
            raise PagesError("reader requires one token_env or token_file and no plaintext token")
        if "token_env" in keys:
            name = cfg["token_env"]
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                raise PagesError("Invalid reader.token_env")
            token = os.environ.get(name, "")
        else:
            token_path = path.parent / Path(cfg["token_file"]).expanduser()
            # Validate the opened file, not a path checked before opening it.
            with os.fdopen(os.open(token_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK),
                           encoding="ascii") as f:
                info = os.fstat(f.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                    raise PagesError("Reader token file must be owned by this user and chmod 600")
                token = f.read(131).rstrip("\r\n")
    except (KeyError, AttributeError, TypeError, ValueError, OSError) as exc:
        raise PagesError("Cannot load reader configuration or token file") from exc
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise PagesError("Reader token missing or malformed")
    return origin.rstrip("/"), token


def report_path(path):
    if path is None:
        return CATALOG
    if not re.fullmatch(rf"reports/(?:{SEGMENT}/)*{SEGMENT}/?", path):
        raise PagesError("Expected a relative reports/ path; full URLs, queries and traversal are not allowed")
    return path


def fetch_report(config, path=None):
    path = report_path(path)
    origin, token = reader_config(config)
    # curl's own HTTP transport is also supported by the deployed site. Ignore
    # local curlrc and never follow a redirect or put a secret in argv.
    args = ["curl", "-q", "--silent", "--globoff", "--proto", "=https",
            "--max-time", "30", "--max-redirs", "0", "--max-filesize", str(MAX_BYTES),
            "--write-out", "\n%{http_code}\n%{content_type}", "--config", "-",
            origin + "/api/read/" + path]
    child_env = {k: v for k, v in os.environ.items() if k != "SSLKEYLOGFILE"}
    try:
        with subprocess.Popen(args, env=child_env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as curl:
            curl.stdin.write(f'header = "Authorization: Bearer {token}"\n'.encode("ascii"))
            curl.stdin.close()
            response = curl.stdout.read(MAX_BYTES + 1025)
            if len(response) >= MAX_BYTES + 1025:
                curl.kill()
                raise PagesError("Site response exceeded the size limit")
            code = curl.wait()
    except FileNotFoundError as exc:
        raise PagesError("Site reading requires curl") from exc
    except OSError as exc:
        raise PagesError("Site request could not run") from exc

    if code == 63:
        raise PagesError("Site response exceeded the size limit")
    if code:
        raise PagesError("Site connection failed")
    fields = response.rsplit(b"\n", 2)
    if len(fields) != 3 or not re.fullmatch(rb"[0-9]{3}", fields[1]):
        raise PagesError("Invalid site response")
    body, status, content_type = fields
    if status != b"200":
        raise PagesError(f"Site read failed: HTTP {status.decode('ascii')}")
    if len(body) > MAX_BYTES:
        raise PagesError("Site response exceeded the size limit")
    media = content_type.split(b";", 1)[0].strip().lower()
    if path == CATALOG:
        try:
            result = json.loads(body) if media == b"application/json" else None
            if not isinstance(result, dict) or not isinstance(result.get("reports"), list):
                raise ValueError
        except ValueError as exc:
            raise PagesError("Site did not return a valid report catalogue") from exc
    elif (path.endswith(("/", ".html")) or "." not in path.rsplit("/", 1)[-1]) and media != b"text/html":
        raise PagesError("Site did not return HTML for the report path")
    return body
