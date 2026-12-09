"""Native filesystem operations on the device, executed off the event loop."""

from __future__ import annotations

import codecs
import hashlib
import json
import os
import stat
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from typing import Any

from .fs_helper import SNIFF_BYTES, _atomic_write, _path, op_info, op_mkdir, op_move, op_resolve
from .protocol import OperationError

MAX_READ_BYTES = 1 << 20
MAX_WRITE_BYTES = 8 << 20
MAX_BATCH_PATHS = 50
FS_CONCURRENCY = 4
_CHUNK = 128 << 10

MUTATIONS = frozenset({"mkdir", "move", "edit", "write"})


def _integer(args: dict[str, Any], key: str, default: int, minimum: int | None = None) -> int:
    value = args.get(key, default)
    if type(value) is not int or (minimum is not None and value < minimum):
        raise OperationError("invalid", f"{key} must be an integer" + (f" >= {minimum}" if minimum is not None else ""))
    return value


def _cancelled(stop: threading.Event) -> None:
    if stop.is_set():
        raise OperationError("cancelled", "filesystem request cancelled")


@contextmanager
def regular_file(path: str):
    # O_NONBLOCK prevents a named pipe (including one swapped in before open)
    # from occupying a filesystem worker while it waits for a writer.
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise OperationError("invalid", "expected a regular file")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as src:
        if not stat.S_ISREG(os.fstat(src.fileno()).st_mode):
            raise OperationError("invalid", "expected a regular file")
        yield src


def _revision(st: os.stat_result) -> str:
    return f"{st.st_dev}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}"


def _seek_line(src, line: int, stop: threading.Event) -> None:
    src.seek(0)
    while line:
        _cancelled(stop)
        block = src.read(_CHUNK)
        if not block:
            break
        count = block.count(b"\n")
        if count >= line:
            prefix = block.split(b"\n", line)
            src.seek(len(prefix[-1]) * -1, os.SEEK_CUR)
            break
        line -= count


def _line_count(src, stop: threading.Event) -> int:
    src.seek(0)
    total, last = 0, b""
    while block := src.read(_CHUNK):
        _cancelled(stop)
        total += block.count(b"\n")
        last = block[-1:]
    return total + int(last not in (b"", b"\n"))


def _read(args: dict[str, Any], stop: threading.Event) -> dict[str, Any]:
    path = _path(args["path"])
    offset = _integer(args, "offset", 0)
    length = args.get("length")
    if length is not None:
        length = _integer(args, "length", 0, 0)
    budget = min(_integer(args, "max_bytes", MAX_READ_BYTES, 4), MAX_READ_BYTES)
    cursor = args.get("cursor")
    if cursor is not None:
        cursor = _integer(args, "cursor", 0, 0)
        if offset:
            raise OperationError("invalid", "cursor and offset are mutually exclusive")

    with regular_file(path) as src:
        st = os.fstat(src.fileno())
        revision = _revision(st)
        if args.get("revision") not in (None, revision):
            raise OperationError("conflict", "file changed since the previous read")
        common = {"path": path, "size": st.st_size, "revision": revision}
        if b"\0" in src.read(SNIFF_BYTES):
            return {**common, "binary": True, "encoding": None, "truncated": False, "next_cursor": None}

        total = _line_count(src, stop) if offset < 0 or st.st_size <= _CHUNK else None
        start_line = None if cursor is not None else max(0, (total if offset < 0 else 0) + offset)
        if cursor is None:
            _seek_line(src, min(start_line, total) if total is not None else start_line, stop)
        else:
            if cursor > st.st_size:
                raise OperationError("invalid_cursor", "cursor exceeds file size")
            src.seek(cursor)
        start = src.tell()
        raw = src.read(budget + 1)
        end = min(budget, len(raw))
        if length == 0:
            end = 0
        elif length is not None and raw[:end].count(b"\n") >= length:
            end -= len(raw[:end].split(b"\n", length)[-1])
        truncated = end == budget and len(raw) > budget and (
            length is None or raw[:end].count(b"\n") < length
        )
        if truncated:
            # Decode the prefix incrementally so a UTF-8 character split by the
            # budget is returned whole on the next page. At EOF decode all bytes.
            decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
            decoder.decode(raw[:end], final=False)
            end -= len(decoder.getstate()[0])
        data = raw[:end]
        try:
            value, invalid = data.decode("utf-8"), False
        except UnicodeDecodeError:
            value, invalid = data.decode("utf-8", "replace"), True
        if _revision(os.fstat(src.fileno())) != revision:
            raise OperationError("conflict", "file changed during read")
        next_cursor = start + end
        return {
            **common, "binary": False, "encoding": "utf-8", "text": value,
            "start_line": start_line, "total_lines": total, "start_cursor": start,
            "next_cursor": next_cursor if next_cursor < st.st_size and end else None,
            "truncated": truncated, "clipped_at_bytes": budget if truncated else None,
            "replaced_invalid_utf8": invalid, "bytes": end,
        }


def _read_many(args: dict[str, Any], stop: threading.Event) -> dict[str, Any]:
    paths = args.get("paths")
    if not isinstance(paths, list) or len(paths) > MAX_BATCH_PATHS:
        raise OperationError("invalid", f"paths must be a list of at most {MAX_BATCH_PATHS} paths")
    budget = min(_integer(args, "max_bytes", MAX_READ_BYTES, 4), MAX_READ_BYTES)
    if budget < 4 * len(paths):
        raise OperationError("invalid", "batch max_bytes must allow at least four bytes per file")
    files = []
    for index, path in enumerate(paths):
        _cancelled(stop)
        try:
            file = _read({"path": _checked_path(path), "max_bytes": budget // (len(paths) - index)}, stop)
        except (OSError, OperationError, ValueError) as exc:
            code = file_error(exc).code
            file = {"path": path, "error": str(exc), "code": code}
        budget -= file.get("bytes", 0)
        files.append(file)
    return {"files": files, "truncated": any(file.get("truncated", False) for file in files)}


def _list(args: dict[str, Any], stop: threading.Event) -> dict[str, Any]:
    root = _path(args["path"])
    depth = min(_integer(args, "depth", 2, 1), 32)
    limit = min(_integer(args, "max_entries", 1000, 1), 1000)
    cursor = _integer(args, "cursor", 0, 0)
    entries: list[dict[str, Any]] = []
    remaining = MAX_READ_BYTES

    def walk(directory: str, level: int) -> Iterator[dict[str, Any]]:
        with os.scandir(directory) as scan:
            for entry in scan:
                _cancelled(stop)
                rel = os.path.relpath(entry.path, root)
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError as exc:
                    yield {"path": rel, "error": str(exc), "code": file_error(exc).code}
                    continue
                is_dir = stat.S_ISDIR(st.st_mode)
                # Windows junctions are reparse points even on Python 3.10.
                recurse = is_dir and not getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                yield {"path": rel, "type": "dir" if is_dir else "file", "size": None if is_dir else st.st_size}
                if recurse and level < depth:
                    try:
                        yield from walk(entry.path, level + 1)
                    except OSError as exc:
                        yield {"path": rel, "error": str(exc), "code": file_error(exc).code}

    with closing(walk(root, 1)) as iterator:  # generator.close closes any open scandir handles
        for index, entry in enumerate(iterator):
            if index < cursor:
                continue
            size = len(json.dumps(entry, ensure_ascii=True, separators=(",", ":"))) + 1
            if len(entries) == limit or size > remaining:
                return {"path": root, "entries": entries, "truncated": True, "next_cursor": index}
            remaining -= size
            entries.append(entry)
    return {"path": root, "entries": entries, "truncated": False, "next_cursor": None}


def _edit(args: dict[str, Any], stop: threading.Event) -> dict[str, Any]:
    path = _path(args["path"])
    old, new = args.get("old"), args.get("new")
    if not isinstance(old, str) or not old or not isinstance(new, str):
        raise OperationError("invalid", "edit requires nonempty old text and string new text")
    expected = _integer(args, "expected", 1, 1)
    with regular_file(path) as src:
        revision = _revision(os.fstat(src.fileno()))
        raw = src.read(MAX_WRITE_BYTES + 1)
    if len(raw) > MAX_WRITE_BYTES:
        raise OperationError("limit", "file exceeds the native edit size limit")
    value = raw.decode("utf-8")
    count = value.count(old)
    if count != expected:
        raise OperationError("conflict", f"expected {expected} occurrence(s) of old_string, found {count}; nothing changed")
    if len(raw) + count * (len(new.encode("utf-8")) - len(old.encode("utf-8"))) > MAX_WRITE_BYTES:
        raise OperationError("limit", "edited file exceeds the native edit size limit")

    def before_replace():
        _cancelled(stop)
        if _revision(os.stat(path)) != revision:
            raise OperationError("conflict", "file changed during edit")

    _atomic_write(path, [value.replace(old, new).encode("utf-8")], before_replace)
    return {"path": path, "replacements": count}


def _write(args: dict[str, Any], data: bytes, stop: threading.Event) -> dict[str, Any]:
    path = _path(args["path"])
    mode = args.get("mode", "rewrite")
    if mode not in ("rewrite", "append"):
        raise OperationError("invalid", "mode must be rewrite or append")
    if len(data) > MAX_WRITE_BYTES:
        raise OperationError("limit", "inline write exceeds 8 MiB; use file transfer for large uploads")
    if type(args.get("size")) is not int or args["size"] != len(data):
        raise OperationError("integrity", "write size mismatch")
    if hashlib.sha256(data).hexdigest() != args.get("sha256"):
        raise OperationError("integrity", "write checksum mismatch")

    target = os.path.realpath(path) if mode == "append" else path
    revision = None

    def chunks():
        nonlocal revision
        if mode == "append" and os.path.lexists(target):
            with regular_file(target) as src:
                revision = _revision(os.fstat(src.fileno()))
                while block := src.read(_CHUNK):
                    _cancelled(stop)
                    yield block
        yield data

    def before_replace():
        _cancelled(stop)
        if mode == "append":
            current = _revision(os.stat(target)) if os.path.exists(target) else None
            if revision != current:
                raise OperationError("conflict", "file changed during append")

    _atomic_write(target, chunks(), before_replace)
    return {"path": path, "bytes_written": len(data), "mode": mode}


def _checked_path(value: Any) -> str:
    if not isinstance(value, str) or not value or "\0" in value or len(os.fsencode(value)) > 32768:
        raise OperationError("invalid", "expected a nonempty path of at most 32768 bytes")
    return value


def file_error(exc: Exception) -> OperationError:
    if isinstance(exc, OperationError):
        return exc
    if isinstance(exc, FileNotFoundError):
        return OperationError("not_found", str(exc))
    if isinstance(exc, FileExistsError):
        return OperationError("conflict", str(exc))
    if isinstance(exc, PermissionError):
        return OperationError("denied", str(exc))
    if isinstance(exc, (ValueError, IsADirectoryError, NotADirectoryError)):
        return OperationError("invalid", str(exc))
    return OperationError("io", str(exc))


def dispatch_fs(op: str, args: dict[str, Any], data: bytes, stop: threading.Event) -> bytes:
    _cancelled(stop)
    try:
        if op == "read_many":
            result = _read_many(args, stop)
        else:
            for key in (("source", "destination") if op == "move" else ("path",)):
                _checked_path(args.get(key))
            if op == "write":
                result = _write(args, data, stop)
            elif op in ("read", "list", "edit"):
                result = {"read": _read, "list": _list, "edit": _edit}[op](args, stop)
            else:
                result = {"stat": op_info, "mkdir": op_mkdir, "move": op_move, "resolve": op_resolve}[op](args)
    except (OSError, ValueError, OperationError) as exc:
        error = file_error(exc)
        if error is exc:
            raise
        raise error from exc
    return json.dumps(result, ensure_ascii=True, separators=(",", ":")).encode("ascii")
