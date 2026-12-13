"""Local publication preflight. Review manifests bind exact bytes, not identity."""

import hashlib
from html import unescape
import json
from pathlib import Path
import re
from urllib.parse import unquote

from catalog import PagesError

TEXT = {".html", ".htm", ".css", ".js", ".mjs", ".json", ".txt", ".md", ".mmd",
        ".xml", ".csv", ".tsv", ".yaml", ".yml", ".svg"}
EMAIL = re.compile(r"(?i)[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
PRIVATE_HOST = re.compile(r"(?i)\b(?:[a-z0-9-]+\.)+(?:internal|corp|local|bilibili\.co)(?![a-z0-9.-])")
CREDENTIAL = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|\b(?:github_pat_[A-Za-z0-9_]{20,}|"
    r"gh[pousr]_[A-Za-z0-9]{24,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16})\b"
    r"|(?i:\b(?:authorization\s*[:=]\s*[\x22\x27]?bearer\s+[A-Za-z0-9._~-]{12,}))"
)
OPAQUE = re.compile(r"(?i)\bdata\s*:|<\s*(?:iframe|embed|object|canvas|video|audio)\b")


# Syntactic signals only: bare names and unlabelled business values still
# need human review. Keep placeholders explicit rather than exempting a report.
DETAIL_VALUE = r"(?:[`\x22]?[a-z0-9_][a-z0-9_-]*[`\x22]?)(?:\s*\.\s*[`\x22]?[a-z0-9_][a-z0-9_-]*[`\x22]?){0,2}"
LABELLED_DETAIL = re.compile(
    r"(?i)(?<![\w-])(?:table[ _-]?name|dataset[ _-]?name|database[ _-]?name|user[ _-]?name|"
    r"login[ _-]?name|account[ _-]?(?:name|id)|connector[ _-]?id|host[ _-]?name|"
    r"表名|库名|数据集名|用户名|登录名|账号(?:名|ID)?|账户(?:名|ID)?|连接器\s*ID|主机名)"
    r"(?:[`\x22\x27])?\s*[:：=]\s*[`\x22\x27]?(?P<value>" + DETAIL_VALUE.replace("[a-z0-9_][a-z0-9_-]*", r"[\w][\w-]*") + r")"
)
ACCOUNT_HANDLE = re.compile(r"(?i)(?<![\w-])u_[a-z][a-z0-9]*_[a-z0-9][a-z0-9_]*(?![\w-])")
SQL_QUALIFIED = re.compile(
    r"(?i)\b(?:from|join|into|update|(?:create|alter|drop|truncate)\s+table)\s+"
    r"(?P<value>" + DETAIL_VALUE + r")"
)
SQL_QUERY = re.compile(
    r"(?is)\bselect\s+(?:distinct\s+)?"
    r"(?:\*|[a-z_][a-z0-9_]*\s*\([^;]{0,300}?\)|"
    r"[a-z_][a-z0-9_.]*(?:\s*,\s*[a-z_][a-z0-9_.]*)*)"
    r"\s+from\s+(?P<value>" + DETAIL_VALUE + r")"
)
SQL_WRITE = re.compile(
    r"(?i)\b(?:insert\s+into|create\s+table|alter\s+table|drop\s+table|truncate\s+table|delete\s+from)\s+"
    r"(?P<value>" + DETAIL_VALUE + r")"
)
TABLE_REFERENCE = re.compile(
    r"(?i)(?:`|<code\b[^>]*>)\s*(?P<value>" + DETAIL_VALUE + r")\s*(?:`|</code>)"
    r"\s*(?:(?:CK|ClickHouse|SQL|Hive|MySQL)\s*)?表"
)
SQL_BLOCK = re.compile(
    r"(?is)(?P<fence>`{3,}|~{3,})[ \t]*(?:sql|clickhouse|postgresql|mysql|sqlite|bigquery)\b[^\n]*\n"
    r"(?P<markdown>.*?)(?P=fence)|<code\b[^>]*\blanguage-sql\b[^>]*>(?P<html>.*?)</code>"
)
EXAMPLE_PART = re.compile(r"(?i)(?:example|sample|demo|placeholder)(?:_[a-z0-9]+)*|(?:db|schema|table|user|username|account|connector|dataset|host)_placeholder|已脱密|已隐藏|不展示|不显示|无")



DEVELOPMENT_CATEGORY = "开发报告"
# Match only base64 data URI payloads, including percent-encoded alphabet bytes.
# Preserve the header and delimiters; other text remains subject to tracking checks.
DATA_URI = re.compile(
    r"(?ai)(\bdata:[^\"'\s()<>,]*?;base64,)"
    r"(?:[a-z0-9+/=_-]+|%(?:2[bdf]|3[0-9d]|4[1-9a-f]|5[0-9af]|6[1-9a-f]|7[0-9a]))+"
)
# Match identifiable tracking records, not generic discussion of code review.
DEVELOPMENT_TRACKING = re.compile(
    r"(?i)(?:"
    r"/(?:-/)?(?:merge_requests|pulls?|issues)/[0-9]+"
    r"|/(?:commits?|changeset)/[0-9a-f]{7,64}(?![0-9a-f])"
    r"|(?<![a-z0-9])(?:mr|pr|merge[ _-]?request|pull[ _-]?request)"
    r"\s*[-_#＃!！:：]?\s*[0-9]+(?![0-9])"
    r"|(?<![a-z0-9])(?:mr|pr|merge[ _-]?request|pull[ _-]?request)"
    r"(?:[ _-]?(?:id|number|title|url|link|编号|标题|链接|地址|评审记录|合入状态))"
    r"(?=\s|[\"'=:：]|$)"
    r"|(?<![a-z0-9])(?:mr|pr|merge[ _-]?request|pull[ _-]?request)[\"']?\s*[:：=]"
    r"|(?<![a-z0-9_.-])[a-z0-9_.-]+/[a-z0-9_.-]+[!#][0-9]+"
    r"|(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])"
    r"|(?<![a-z0-9])(?:commit(?:[ _-]?(?:sha|id|hash))?|sha(?:-?1)?|提交(?:哈希|号|ID|SHA)?)"
    r"[\"']?\s*[-_:：=]?\s*[\"']?[0-9a-f]{7,64}(?![0-9a-f])"
    r")"
)


def scan_development_text(text, location, *, mask_data_uri_payloads=False):
    # Include attributes, comments, JSON and decoded text; the visible-text
    # variant also catches a tracking marker split across adjacent HTML tags.
    decoded = {text, unquote(unescape(text)), unescape(unquote(text))}
    if mask_data_uri_payloads:
        decoded = {DATA_URI.sub(r"\g<1>MASKED", value) for value in decoded}
    variants = decoded | {re.sub(r"<[^<>]*>", "", value) for value in decoded}
    variants |= {re.sub(r"<[^<>]*>", " ", value) for value in decoded}
    if any(DEVELOPMENT_TRACKING.search(value) for value in variants):
        raise PagesError(f"Development report preflight blocked: development tracking information in {location}")


def scan_development_report(files, metadata):
    """Additional narrow gate for development reports; not a semantic redactor."""
    for value in metadata:
        if value:
            scan_development_text(value, "publication metadata")
    for name, data in files.items():
        scan_development_text(name, "an asset filename")
        if Path(name).suffix.lower() in TEXT:
            try:
                value = data.decode("utf-8")
            except UnicodeDecodeError:
                continue  # The existing opaque-asset review still applies.
            scan_development_text(value, "report content", mask_data_uri_payloads=True)



def scan_details(text, location):
    def non_example(raw):
        parts = [part.strip(' `"').lower() for part in raw.split(".")]
        return not all(EXAMPLE_PART.fullmatch(part) for part in parts)

    def guarded(matches):
        return any(non_example(match["value"]) for match in matches)

    # Labelled attributes/comments/JSON and semantically visible text both matter.
    # The opaque-media review separately covers encoded media bytes.
    for decoded in {text, unquote(unescape(text)), unescape(unquote(text))}:
        decoded = DATA_URI.sub(r"\g<1>MASKED", decoded)
        if any(not EXAMPLE_PART.fullmatch(m.group()[2:]) for m in ACCOUNT_HANDLE.finditer(decoded)):
            raise PagesError(f"Public preflight blocked: real account or connector identifier in {location}")
        variants = {decoded, *(re.sub(r"<[^<>]*>", replacement, decoded) for replacement in ("", " "))}
        for value in variants:
            if (guarded(LABELLED_DETAIL.finditer(value)) or guarded(SQL_QUERY.finditer(value))
                    or guarded(SQL_WRITE.finditer(value)) or guarded(TABLE_REFERENCE.finditer(value))):
                raise PagesError(f"Public preflight blocked: real table, account or infrastructure identifier in {location}")
            # A SQL fence permits narrower FROM/JOIN forms without flagging
            # ordinary prose, imports or links outside the fence.
            for body in SQL_BLOCK.finditer(value):
                if guarded(SQL_QUALIFIED.finditer(body["markdown"] or body["html"] or "")):
                    raise PagesError(f"Public preflight blocked: real table identifier in {location}")


def scan_text(text, location, *, details_location=None):
    for value in {text, unquote(unescape(text))}:
        if CREDENTIAL.search(value):
            raise PagesError(f"Public preflight blocked: credential-like content in {location}")
        if PRIVATE_HOST.search(value):
            raise PagesError(f"Public preflight blocked: internal hostname in {location}")
        for match in EMAIL.finditer(value):
            domain = match.group().rsplit("@", 1)[1].lower()
            if domain not in {"example.com", "example.net", "example.org"} and not domain.endswith((".example", ".invalid", ".test")):
                raise PagesError(f"Public preflight blocked: non-example email in {location}")
    scan_details(text, details_location or location)


def review_inputs(files, metadata, *, development_report=False):
    """Return only assets requiring visual/manual review. Never log raw matches."""
    if development_report:
        scan_development_report(files, metadata)
    for value in metadata:
        if value:
            scan_text(value, "publication metadata")
    review = {}
    for name, data in files.items():
        scan_text(name, "an asset filename")
        ext = Path(name).suffix.lower()
        try:
            decoded = data.decode("utf-8") if ext in TEXT else None
        except UnicodeDecodeError:
            decoded = None
        text = decoded if decoded is not None and "\x00" not in decoded else None
        if text is not None:
            scan_text(text, name, details_location="report content")
        if text is None or ext == ".svg" or OPAQUE.search(text):
            review[name] = hashlib.sha256(data).hexdigest()
    return review


def require_review(expected, manifest):
    if manifest is not None:
        try:
            result = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PagesError("Cannot read --reviewed-assets manifest") from exc
        if not isinstance(result, dict) or result != {"reviewed_assets": expected}:
            raise PagesError("Reviewed assets do not match current files; regenerate and review the new snapshot")
    elif expected:
        raise PagesError("Public preflight blocked: assets require review; run preflight, then pass --reviewed-assets")
