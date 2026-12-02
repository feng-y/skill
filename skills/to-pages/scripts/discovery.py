"""Derived navigation views and searchable text from published reports.

The catalog remains the owner of document, project, collection and version IDs.
Curated workstreams and knowledge links never move or duplicate a document.
"""
from html import escape
from html.parser import HTMLParser
import json
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile

from catalog import PagesError, directory_path, exact_entry, check_text, unique_json_fields
from publication_review import scan_text

KNOWLEDGE_FILE = ".to-pages/knowledge.json"
EMPTY = {"projects": [], "knowledge": [], "aliases": {}}
VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
SKIP = frozenset("head title script style template noscript svg canvas iframe object".split())
HEADINGS = frozenset("h1 h2 h3 h4 h5 h6".split())
BLOCKS = frozenset("p li dt dd tr td th div section article pre blockquote br hr main aside header footer".split())


def compact(text):
    return " ".join(text.split())


class Sections(HTMLParser):
    """Extract human-readable text, with existing heading/section anchors only.

    This is a static parser, not a browser CSS engine. Skip explicitly hidden
    elements, scripts, embedded datasets, decorative SVG, and generated back link.
    Unanchored matches still link to the document; never invent a fragment.
    """
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.heading = None
        self.anchor = ""
        self.title = ""
        self.parts = []
        self.sections = []

    def flush(self):
        text = compact("".join(self.parts))
        if text or self.title:
            self.sections.append([self.title, self.anchor, text])
        self.parts = []

    def hidden(self):
        return bool(self.stack and self.stack[-1][2])

    def start(self, tag, attrs, push):
        a = dict(attrs)
        style = a.get("style") or ""
        hide = (self.hidden() or tag in SKIP or "hidden" in a or
                a.get("aria-hidden") == "true" or a.get("id") == "to-pages-back-link" or
                bool(re.search(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b", style, re.I)))
        anchor = a.get("id") or ""
        # Only id anchors on the heading or a containing section/article.
        if tag in HEADINGS and not hide:
            self.flush()
            self.title = ""
            self.anchor = anchor or next((x[1] for x in reversed(self.stack)
                                         if x[0] in ("section", "article") and x[1]), "")
            self.heading = tag
        if not hide and tag in BLOCKS:
            self.parts.append(" ")
        if push:
            self.stack.append((tag, anchor, hide))

    def handle_starttag(self, tag, attrs):
        self.start(tag, attrs, tag not in VOID)

    def handle_startendtag(self, tag, attrs):
        self.start(tag, attrs, False)
        if self.heading == tag:
            self.heading = None

    def handle_endtag(self, tag):
        if self.heading == tag:
            self.title = compact(self.title)
            self.heading = None
        if not self.hidden() and tag in BLOCKS:
            self.parts.append(" ")
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.hidden():
            return
        if self.heading:
            self.title += data
        else:
            self.parts.append(data)

    def finish(self):
        self.close()
        self.flush()
        return self.sections


def search_index(site_root, topics, *, cache_dir=None, stats=None):
    # Cache keys depend on exact source bytes and extractor code, never on
    # a title, mtime, catalog digest, or an unverified remote index.
    out = {}
    parsed = hits = source_bytes = 0
    cache = None
    if cache_dir is not None:
        revision = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        cache = cache_dir / ("sections-" + revision)
        cache.mkdir(mode=0o700, exist_ok=True)
        info = cache.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PagesError("Search cache must be a private directory")
    for topic in topics:
        path = topic["versions"][0]["path"]
        entry = exact_entry(directory_path(site_root, path) / "index.html")
        if entry.is_symlink() or not entry.is_file():
            raise PagesError("Search source must be a published index.html without symlinks")
        # Preserve read_text's universal-newline semantics on misses.
        data = entry.read_bytes()
        source_bytes += len(data)
        key = cache / (hashlib.sha256(data).hexdigest() + ".json") if cache is not None else None
        sections = None
        if key is not None:
            try:
                info = key.lstat()
                if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077:
                    candidate = json.loads(key.read_text(encoding="utf-8"))
                    if isinstance(candidate, list) and all(
                            isinstance(s, list) and len(s) == 3 and all(isinstance(v, str) for v in s)
                            for s in candidate):
                        sections = candidate
            except (OSError, ValueError, RecursionError):
                pass
        if sections is None:
            parser = Sections()
            parser.feed(data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n"))
            sections = parser.finish()
            parsed += 1
            if key is not None:
                # Atomic replacement prevents incomplete cache entries from
                # becoming visible after an interrupted publication.
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache, delete=False) as temp:
                    temp_path = Path(temp.name)
                    try:
                        json.dump(sections, temp, ensure_ascii=False, separators=(",", ":"))
                        temp.flush()
                        os.replace(temp_path, key)
                    finally:
                        temp_path.unlink(missing_ok=True)
        else:
            hits += 1
        out[topic["id"]] = sections
    if stats is not None:
        stats.update({"parsed_documents": parsed, "cache_hits": hits, "source_bytes": source_bytes})
    return out


def fields(value, expected):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise PagesError("Invalid knowledge configuration fields")


def array(value, label):
    if not isinstance(value, list):
        raise PagesError("Knowledge " + label + " must be a list")
    return value


def string(value, label):
    check_text(value, label, required=True)
    # These are newly authored public metadata, not private source material.
    scan_text(value, "knowledge metadata")
    return value


def identifiers(value, allowed, label):
    result = array(value, label)
    for v in result:
        if not isinstance(v, str) or v not in allowed:
            raise PagesError("Unknown knowledge " + label)
    if len(set(result)) != len(result):
        raise PagesError("Duplicate knowledge " + label)
    return result


def validate_knowledge(config, topics):
    fields(config, ("projects", "knowledge", "aliases"))
    by_id = {t["id"]: t for t in topics}
    by_project = {}
    for t in topics:
        by_project.setdefault(t["project"], []).append(t)
    names = set()
    for project in array(config["projects"], "projects"):
        fields(project, ("name", "kind", "summary", "streams"))
        name = string(project["name"], "project")
        if not name or name not in by_project or name in names:
            raise PagesError("Unknown or duplicate knowledge project")
        names.add(name)
        if project["kind"] not in ("engineering", "knowledge", "personal"):
            raise PagesError("Invalid knowledge project kind")
        string(project["summary"], "summary")
        allowed = {t["id"] for t in by_project[name]}
        collections = {t["collection"] for t in by_project[name] if t["collection"]}
        stream_ids = set()
        for stream in array(project["streams"], "streams"):
            fields(stream, ("id", "title", "summary", "collections", "topics", "featured"))
            ident = string(stream["id"], "stream id")
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", ident) or ident in stream_ids:
                raise PagesError("Invalid or duplicate workstream id")
            stream_ids.add(ident)
            string(stream["title"], "title")
            string(stream["summary"], "summary")
            identifiers(stream["collections"], collections, "collection")
            identifiers(stream["topics"], allowed, "topic")
            members = {t["id"] for t in by_project[name]
                       if t["id"] in stream["topics"] or t["collection"] in stream["collections"]}
            featured = set()
            for item in array(stream["featured"], "featured"):
                fields(item, ("topic", "role"))
                topic = item["topic"]
                if not isinstance(topic, str) or topic not in members or topic in featured:
                    raise PagesError("Featured evidence must be a distinct member of its workstream")
                featured.add(topic)
                string(item["role"], "role")
    knowledge_ids = set()
    for domain in array(config["knowledge"], "knowledge"):
        fields(domain, ("id", "title", "summary", "topics"))
        ident = string(domain["id"], "knowledge id")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", ident) or ident in knowledge_ids:
            raise PagesError("Invalid or duplicate knowledge domain")
        knowledge_ids.add(ident)
        string(domain["title"], "title")
        string(domain["summary"], "summary")
        identifiers(domain["topics"], by_id, "topic")
    if not isinstance(config["aliases"], dict):
        raise PagesError("Knowledge aliases must be an object")
    for ident, aliases in config["aliases"].items():
        if ident not in by_id:
            raise PagesError("Unknown alias topic")
        for alias in array(aliases, "aliases"):
            string(alias, "alias")
    return config


def load_knowledge(site_root, catalog, topics):
    if catalog is None:
        return EMPTY
    # The existing catalog already records the configured static output root.
    repo = site_root
    for _ in Path(catalog["output_dir"]).parts:
        repo = repo.parent
    parent = directory_path(repo, ".to-pages")
    path = exact_entry(parent / "knowledge.json")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise PagesError("Knowledge configuration must be a regular file")
    if not path.exists():
        return EMPTY
    try:
        config = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_json_fields)
    except (ValueError, RecursionError) as exc:
        raise PagesError("Knowledge configuration is not valid UTF-8 JSON") from exc
    return validate_knowledge(config, topics)


def safe_json(value):
    # HTML raw-text script protection, preserve CJK size and deterministic bytes.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).replace("<", r"\u003c")


def static_knowledge(config, topics):
    """Stable evidence links remain usable with JavaScript disabled."""
    by_id = {t["id"]: t for t in topics}
    out = []
    for p in config["projects"]:
        out.append(f'<section class="static-memory"><h2>{escape(p["name"])}</h2><p>{escape(p["summary"])}</p>')
        for s in p["streams"]:
            out.append(f'<details><summary>{escape(s["title"])}</summary><p>{escape(s["summary"])}</p>')
            members = [t for t in topics if t["project"] == p["name"] and
                       (t["id"] in s["topics"] or t["collection"] in s["collections"])]
            roles = {x["topic"]: x["role"] for x in s["featured"]}
            out.append("<ul>")
            for t in sorted(members, key=lambda t: (t["id"] not in roles,)):
                out.append(f'<li><a href="{escape(t["versions"][0]["href"])}">{escape(t["title"])}</a>'
                           + (f' · {escape(roles[t["id"]])}' if t["id"] in roles else "") + "</li>")
            out.append("</ul></details>")
        out.append("</section>")
    if config["knowledge"]:
        out.append('<section class="static-memory"><h2>技术知识</h2>')
        for domain in config["knowledge"]:
            out.append(f'<details><summary>{escape(domain["title"])}</summary><p>{escape(domain["summary"])}</p><ul>')
            for ident in domain["topics"]:
                t = by_id[ident]
                out.append(f'<li><a href="{escape(t["versions"][0]["href"])}">{escape(t["title"])}</a></li>')
            out.append("</ul></details>")
        out.append("</section>")
    return "\n".join(out)
