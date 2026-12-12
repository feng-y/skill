"""MCP tool surface over the RDR runtime.

One tool set serves both the stdio adapter (``rdr-mcp``) and the remote
gateway (``rdr-gateway``). Tools hold no execution state of their own: every
process, terminal and file operation goes to the device's RDR runtime, and
records are rediscovered from it. The only local state is observability
(call counts, latencies, bytes; never tokens or file contents) and the epoch
each execution id was seen under, so stale ids fail instead of acting on a
reused id after a runtime restart.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import posixpath
import shlex
import tempfile
import time
import uuid
from collections import Counter, deque
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal, Protocol

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__, fs_helper
from .client import RDRClient, RDRClientError
from .filesystem import MAX_READ_BYTES

logger = logging.getLogger("rdr.mcp")

HELPER_SOURCE = Path(fs_helper.__file__).read_text(encoding="utf-8")
_HELPER_TIMEOUT = 60.0
_MAX_ENV_ARG = 100_000  # Linux caps one env string at 128 KiB.
_SEARCH_PREFIX = "search-"
_SEARCH_PAGE_BYTES = 256 * 1024
_MAX_EPOCHS = 10_000

_READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
_DESTRUCTIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False)
_EXECUTE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True)
_CHANGE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)

# Tool hints are deliberately conservative: an arbitrary command or PTY input is
# open-ended and destructive; read tools make no remote change.
TOOL_ANNOTATIONS = {
    "list_devices": _READ_ONLY,
    "doctor": _READ_ONLY,
    "get_config": _READ_ONLY,
    "get_usage_stats": _READ_ONLY,
    "get_recent_tool_calls": _READ_ONLY,
    "start_process": _EXECUTE,
    "read_process_output": _READ_ONLY,
    "interact_with_process": _EXECUTE,
    "close_process_stdin": _CHANGE,
    "get_process": _READ_ONLY,
    "list_processes": _READ_ONLY,
    "force_terminate": _DESTRUCTIVE,
    "list_system_processes": _READ_ONLY,
    "terminate_system_process": _DESTRUCTIVE,
    "list_terminals": _READ_ONLY,
    "create_terminal": _EXECUTE,
    "get_terminal": _READ_ONLY,
    "read_terminal_output": _READ_ONLY,
    "write_terminal": _EXECUTE,
    "resize_terminal": _CHANGE,
    "signal_terminal": _DESTRUCTIVE,
    "close_terminal": _DESTRUCTIVE,
    "read_file": _READ_ONLY,
    "get_file_info": _READ_ONLY,
    "list_directory": _READ_ONLY,
    "create_directory": _CHANGE,
    "move_file": _DESTRUCTIVE,
    "edit_block": _DESTRUCTIVE,
    "read_multiple_files": _READ_ONLY,
    "write_file": _DESTRUCTIVE,
    "start_search": _READ_ONLY,
    "get_more_search_results": _READ_ONLY,
    "stop_search": _CHANGE,
    "list_searches": _READ_ONLY,
}


class DeviceOffline(RuntimeError):
    pass


class HelperExit(RuntimeError):
    pass


class Devices(Protocol):
    """Where tools find device runtimes: direct TCP or a relay gateway."""

    def names(self) -> list[str]: ...

    async def client(self, name: str) -> RDRClient: ...

    async def status(self, name: str) -> dict[str, Any]: ...

    def drop(self, name: str, client: RDRClient) -> None: ...


class Usage:
    """In-memory call observability. Records names, sizes and timings only."""

    def __init__(self, recent: int = 100, *, scoped: bool = False) -> None:
        self.started_at = time.time()
        self.scoped = scoped
        self.calls: Counter[tuple[str | None, str]] = Counter()
        self.failures: Counter[tuple[str | None, str]] = Counter()
        self.reconnects: Counter[str] = Counter()
        self.recent: deque[dict[str, Any]] = deque(maxlen=recent)

    def record(self, entry: dict[str, Any]) -> None:
        logger.info("rdr.mcp.call %s", json.dumps(entry, sort_keys=True))
        device = entry["device"] if self.scoped else None
        if self.scoped and (device is None or entry["error"] == "denied"):
            return
        self.calls[device, entry["tool"]] += 1
        if not entry["ok"]:
            self.failures[device, f"{entry['tool']}:{entry['error']}"] += 1
        self.recent.append(entry)

    def stats(self, allowed: Callable[[str], bool]) -> dict[str, Any]:
        def counts(counter: Counter[tuple[str | None, str]]) -> dict[str, int]:
            total: Counter[str] = Counter()
            for (device, name), count in counter.items():
                if device is None or allowed(device):
                    total[name] += count
            return dict(total)

        return {
            "since": self.started_at,
            "calls": counts(self.calls),
            "failures": counts(self.failures),
            "reconnects": {device: n for device, n in self.reconnects.items() if allowed(device)},
        }


def classify(exc: BaseException) -> tuple[str, str]:
    """Map a failure onto the categories MCP callers branch on."""
    # PermissionError and (since 3.11) TimeoutError are OSError subclasses.
    if isinstance(exc, PermissionError):
        return "denied", str(exc)
    if isinstance(exc, asyncio.TimeoutError):
        return "timeout", "operation timed out"
    if isinstance(exc, (DeviceOffline, ConnectionError, OSError)):
        return "offline", str(exc) or type(exc).__name__
    if isinstance(exc, HelperExit):
        return "exit", str(exc)
    if isinstance(exc, RDRClientError):
        code = exc.code or "error"
        return {
            "connection_closed": "offline",
            "epoch_mismatch": "stale",
            "invalid_cursor": "invalid",
            "invalid_state": "invalid",
        }.get(code, code), str(exc)
    return "internal", f"{type(exc).__name__}: {exc}"


def _partial_tail(data: bytes) -> int:
    """Bytes of a UTF-8 character cut off at the end of ``data`` (0 if none)."""
    for i in range(1, min(4, len(data)) + 1):
        lead = data[-i]
        if lead & 0xC0 != 0x80:  # not a continuation byte
            need = 2 if lead >> 5 == 0b110 else 3 if lead >> 4 == 0b1110 else 4 if lead >> 3 == 0b11110 else 1
            return i if need > i else 0
    return 0


def _text(meta: dict[str, Any], data: bytes) -> dict[str, Any]:
    """Decode one page; a character split by the page end is left for the next read."""
    cut = 0 if meta.get("eof") else _partial_tail(data)
    if cut == len(data) and data:
        # The whole page is one unfinished character: return nothing rather than replacements.
        return {**meta, "text": "", "replaced_invalid_utf8": False, "next": meta["start"]}
    if cut:
        data, meta = data[:-cut], {**meta, "next": meta["next"] - cut}
    text = data.decode("utf-8", "replace")
    return {**meta, "text": text, "replaced_invalid_utf8": "�" in text}


class RDRTools:
    def __init__(
        self,
        devices: Devices,
        *,
        authorize: Callable[[str], None] | None = None,
        usage: Usage | None = None,
    ) -> None:
        self.devices = devices
        self.authorize = authorize or (lambda device: None)
        self.usage = usage or Usage()
        # Compatibility for old callers that omit epoch after observing a record.
        self.epochs: dict[tuple[str, str], str] = {}

    # -- plumbing -----------------------------------------------------------

    async def call(
        self,
        tool: str,
        device: str | None,
        work: Callable[[RDRClient | None], Awaitable[dict[str, Any]]],
    ) -> dict[str, Any]:
        started = time.monotonic()
        entry: dict[str, Any] = {"tool": tool, "device": device, "at": time.time()}
        client: RDRClient | None = None
        try:
            if device is not None:
                self.authorize(device)
                if device not in self.devices.names():
                    raise RDRClientError(f"unknown device: {device}", "not_found")
                client = await self.devices.client(device)
            result = await work(client)
            entry.update(ok=True, error=None)
            entry["bytes"] = result.pop("_bytes", 0)
            if "_first_output_ms" in result:
                entry["first_output_ms"] = result.pop("_first_output_ms")
            return result
        except BaseException as exc:
            if isinstance(exc, asyncio.CancelledError):
                entry.update(ok=False, error="cancelled")
                raise
            category, message = classify(exc)
            if category == "offline" and client is not None and device is not None:
                self.devices.drop(device, client)
            entry.update(ok=False, error=category)
            raise ToolError(f"[{category}] {message}") from exc
        finally:
            entry["elapsed_ms"] = int((time.monotonic() - started) * 1000)
            self.usage.record(entry)

    def allowed(self, device: str) -> bool:
        try:
            self.authorize(device)
        except PermissionError:
            return False
        return True

    def remember(self, device: str, record: dict[str, Any]) -> dict[str, Any]:
        if record.get("epoch") and record.get("execution_id"):
            key = (device, record["execution_id"])
            if key not in self.epochs:
                self.epochs[key] = record["epoch"]
            if len(self.epochs) > _MAX_EPOCHS:
                del self.epochs[next(iter(self.epochs))]
        return record

    def epoch_for(
        self, device: str, execution_id: str, epoch: str | None, *, required: bool = False,
    ) -> str | None:
        bound = epoch or self.epochs.get((device, execution_id))
        if required and not bound:
            raise RDRClientError("epoch required; discover the record and pass its epoch", "invalid")
        return bound

    @staticmethod
    def require_legacy_fs(client: RDRClient) -> None:
        platform = (client.identity or {}).get("platform", "").lower()
        if platform.startswith(("win", "nt")):
            raise RDRClientError("legacy file tools require a POSIX server; upgrade to fs.v1", "unsupported")

    async def helper(self, client: RDRClient, op: str, **args: Any) -> dict[str, Any]:
        self.require_legacy_fs(client)
        payload = json.dumps({"op": op, **args})
        if len(payload) > _MAX_ENV_ARG:
            raise RDRClientError(
                "arguments too large for the file helper; use write_file for big content",
                "invalid",
            )
        python = (client.identity or {}).get("executable") or "python3"
        result = await asyncio.wait_for(
            client.exec(
                f'exec {shlex.quote(python)} -c "$RDR_FS_HELPER"',
                env={"RDR_FS_HELPER": HELPER_SOURCE, "RDR_FS_ARGS": payload},
            ),
            _HELPER_TIMEOUT,
        )
        lines = [line for line in result["stdout"].splitlines() if line.strip()]
        try:
            parsed = json.loads(lines[-1]) if lines else {}
        except json.JSONDecodeError:
            parsed = {}
        if result["exit_code"] != 0 or "error" in parsed:
            detail = parsed.get("error") or result["stderr"].decode("utf-8", "replace")[-500:]
            raise HelperExit(f"{op} failed (exit {result['exit_code']}): {detail}")
        return parsed

    async def resolve(self, client: RDRClient, path: str) -> str:
        if path.startswith("/"):
            return posixpath.normpath(path)
        return (await self.helper(client, "resolve", path=path))["path"]

    # -- tool bodies ----------------------------------------------------------

    async def list_devices(self) -> dict[str, Any]:
        async def work(_: Any) -> dict[str, Any]:
            names = [name for name in self.devices.names() if self.allowed(name)]
            # Concurrently: each offline device can take a full connect timeout.
            statuses = await asyncio.gather(*(self.devices.status(name) for name in names))
            return {"devices": [{"device": name, **status} for name, status in zip(names, statuses)]}

        return await self.call("list_devices", None, work)

    async def doctor(self, device: str) -> dict[str, Any]:
        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            started = time.monotonic()
            identity = await client.get_identity()
            return {
                "device": device,
                "round_trip_ms": int((time.monotonic() - started) * 1000),
                "identity": identity,
                "epoch": client.epoch,
                "capabilities": sorted(client.capabilities),
                "limits": client.limits,
                "process_api": "process.v1" in client.capabilities,
                "file_helper_python": identity.get("executable") or "python3 (old server: from PATH)",
            }

        return await self.call("doctor", device, work)


def build_server(
    tools: RDRTools,
    *,
    name: str = "rdr",
    security_schemes: list[dict[str, Any]] | None = None,
    list_tools_hook: Callable[[int], None] | None = None,
    **settings: Any,
) -> FastMCP:
    class Server(FastMCP):
        async def list_tools(self) -> list[Any]:
            listed = await super().list_tools()
            if list_tools_hook is not None:
                try:
                    list_tools_hook(len(listed))
                except Exception:
                    pass  # observability must never change the tool list
            return listed

    mcp = Server(
        name,
        instructions=(
            "Remote diagnostic runtime. Every tool takes a `device` from list_devices. "
            "Processes are owned by the device runtime: start_process returns an "
            "execution_id; read output by byte cursor with read_process_output, which "
            "is resumable from any later session. Errors carry a category tag: "
            "[offline], [timeout], [exit], [unsupported], [stale], [not_found], "
            "[conflict], [invalid], [limit], [busy], [denied]."
        ),
        **settings,
    )
    meta = {"securitySchemes": security_schemes} if security_schemes else None

    def tool():
        def register(fn: Callable[..., Any]) -> Callable[..., Any]:
            return mcp.tool(annotations=TOOL_ANNOTATIONS.get(fn.__name__), meta=meta)(fn)

        return register

    @tool()
    async def list_devices() -> dict[str, Any]:
        """List devices with identity, presence (reachable) and readiness (runtime answering)."""
        return await tools.list_devices()

    @tool()
    async def doctor(device: str) -> dict[str, Any]:
        """Check one device: round trip, identity, runtime epoch, capabilities and limits."""
        return await tools.doctor(device)

    @tool()
    async def get_config() -> dict[str, Any]:
        """Show the adapter's device list and tool limits (no secrets)."""
        return {
            "devices": [name for name in tools.devices.names() if tools.allowed(name)],
            "rdr_version": __version__,
            "rdr_package": str(Path(fs_helper.__file__).resolve().parent),
            "helper_timeout_seconds": _HELPER_TIMEOUT,
            "max_inline_argument_bytes": _MAX_ENV_ARG,
        }

    @tool()
    async def get_usage_stats() -> dict[str, Any]:
        """Call counts, failures by category and reconnects since the adapter started."""
        return tools.usage.stats(tools.allowed)

    @tool()
    async def get_recent_tool_calls(limit: int = 20) -> dict[str, Any]:
        """Recent calls: tool, device, ok/error category, elapsed_ms, bytes, first_output_ms."""
        calls = [c for c in tools.usage.recent if c["device"] is None or tools.allowed(c["device"])]
        return {"calls": calls[-max(1, min(limit, 100)) :]}

    # -- processes -----------------------------------------------------------

    @tool()
    async def start_process(
        device: str,
        command: str,
        cwd: str | None = None,
        timeout_seconds: float | None = None,
        execution_id: str | None = None,
        stdin: bool = False,
        wait_seconds: float = 2.0,
        epoch: str | None = None,
    ) -> dict[str, Any]:
        """Start a shell command owned by the device runtime and return early output.

        The process keeps running after this call and after this session ends.
        If the reply is lost, discover the record before retrying. An identical
        start returns the same retained record when the epoch and id match.
        """
        execution_id = execution_id or uuid.uuid4().hex

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            started = time.monotonic()
            bound = tools.epoch_for(device, execution_id, epoch) or client.epoch
            try:
                record = await client.start_process(
                    command, execution_id=execution_id, cwd=cwd, timeout=timeout_seconds,
                    stdin=stdin, epoch=bound,
                )
            except RDRClientError as exc:
                if exc.code == "connection_closed":
                    raise RDRClientError(
                        f"{exc}; the start may have happened. Query get_process with "
                        f"execution_id={execution_id} and epoch={bound}; "
                        "retry only with the same id and epoch while the record is retained",
                        exc.code,
                    ) from exc
                raise
            tools.remember(device, record)
            meta, data = await client.read_process(
                execution_id, cursor=0, wait=max(0.0, min(wait_seconds, 30.0)), epoch=record["epoch"]
            )
            result: dict[str, Any] = {"process": record, "stdout": _text(meta, data)}
            err_meta, err = await client.read_process(execution_id, stream="stderr", epoch=record["epoch"])
            result["stderr"] = _text(err_meta, err)
            if data or err:
                result["_first_output_ms"] = int((time.monotonic() - started) * 1000)
            result["_bytes"] = len(data) + len(err)
            return result

        return await tools.call("start_process", device, work)

    @tool()
    async def read_process_output(
        device: str,
        execution_id: str,
        stream: Literal["stdout", "stderr"] = "stdout",
        cursor: int = 0,
        max_bytes: int = 65536,
        wait_seconds: float = 0.0,
        epoch: str | None = None,
    ) -> dict[str, Any]:
        """Read output from a byte cursor. Continue from the returned `next`.

        `truncated` means bytes before `start` were evicted. `eof` with a final
        `state` means the process ended and all output was read.
        """

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            meta, data = await client.read_process(
                execution_id,
                stream=stream,
                cursor=cursor,
                max_bytes=max_bytes,
                wait=max(0.0, min(wait_seconds, 30.0)),
                epoch=tools.epoch_for(device, execution_id, epoch),
            )
            return {**_text(meta, data), "_bytes": len(data)}

        return await tools.call("read_process_output", device, work)

    @tool()
    async def interact_with_process(
        device: str,
        execution_id: str,
        input: str,
        cursor: int,
        wait_seconds: float = 2.0,
        epoch: str | None = None,
    ) -> dict[str, Any]:
        """Send input to a process started with stdin=true, then read stdout from `cursor`.

        The wait is a hint, not prompt detection: read again from `next` for more.
        """

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            bound = tools.epoch_for(device, execution_id, epoch, required=True)
            await client.write_process(execution_id, input.encode("utf-8"), epoch=bound)
            meta, data = await client.read_process(
                execution_id, cursor=cursor, wait=max(0.0, min(wait_seconds, 30.0)), epoch=bound
            )
            return {**_text(meta, data), "_bytes": len(data)}

        return await tools.call("interact_with_process", device, work)

    @tool()
    async def close_process_stdin(device: str, execution_id: str, epoch: str | None = None) -> dict[str, Any]:
        """Send EOF to a process's stdin."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            await client.write_process(
                execution_id, b"", eof=True, epoch=tools.epoch_for(device, execution_id, epoch, required=True)
            )
            return {"execution_id": execution_id, "stdin": "closed"}

        return await tools.call("close_process_stdin", device, work)

    @tool()
    async def get_process(device: str, execution_id: str, epoch: str | None = None) -> dict[str, Any]:
        """Get one process record: state, exit_code, signal, stream bounds."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            record = await client.get_process(execution_id, epoch=epoch)
            return {"process": tools.remember(device, record)}

        return await tools.call("get_process", device, work)

    @tool()
    async def list_processes(device: str) -> dict[str, Any]:
        """List process records retained by the device runtime (running and finished)."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            records = [tools.remember(device, record) for record in await client.list_processes()]
            return {"epoch": client.epoch, "processes": records}

        return await tools.call("list_processes", device, work)

    @tool()
    async def force_terminate(device: str, execution_id: str, epoch: str | None = None) -> dict[str, Any]:
        """Terminate the process group (TERM, then KILL) and return the final record."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            record = await client.cancel_process(execution_id, epoch=tools.epoch_for(device, execution_id, epoch, required=True))
            return {"process": record}

        return await tools.call("force_terminate", device, work)

    @tool()
    async def list_system_processes(device: str, after_pid: int = 0, limit: int = 100) -> dict[str, Any]:
        """List OS processes visible to the runtime. Pass next_cursor as after_pid for more."""
        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            return await client.list_system_processes(after_pid=after_pid, limit=limit)

        return await tools.call("list_system_processes", device, work)

    @tool()
    async def terminate_system_process(
        device: str, pid: int, started_at: float, epoch: str, force: bool = False,
    ) -> dict[str, Any]:
        """Signal one observed OS process. Use force_terminate for a managed process group."""
        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            return await client.terminate_system_process(pid, started_at=started_at, epoch=epoch, force=force)

        return await tools.call("terminate_system_process", device, work)

    # -- terminals -------------------------------------------------------------

    @tool()
    async def list_terminals(device: str) -> dict[str, Any]:
        """List PTY terminals owned by the device runtime, running and finished."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            return {"epoch": client.epoch, "terminals": await client.list_terminals()}

        return await tools.call("list_terminals", device, work)

    @tool()
    async def create_terminal(
        device: str, terminal_id: str | None = None, command: str | None = None, cwd: str | None = None,
        rows: int = 24, cols: int = 80, epoch: str | None = None,
    ) -> dict[str, Any]:
        """Create a detached PTY. Supply a terminal_id so you can find it if the reply is lost."""
        terminal_id = terminal_id or uuid.uuid4().hex

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            try:
                record = await client.create_terminal(
                    terminal_id, command=command, cwd=cwd, rows=rows, cols=cols, epoch=epoch,
                )
            except RDRClientError as exc:
                if exc.code == "connection_closed":
                    raise RDRClientError(
                        f"{exc}; discover terminal_id={terminal_id} at epoch={epoch or client.epoch} before retrying",
                        exc.code,
                    ) from exc
                raise
            return {"terminal": record}

        return await tools.call("create_terminal", device, work)

    @tool()
    async def get_terminal(
        device: str, terminal_id: str, epoch: str | None = None, instance: str | None = None,
    ) -> dict[str, Any]:
        """Look up the PTY identity, state, output bounds, exit code and signal."""
        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            return {"terminal": await client.get_terminal(terminal_id, epoch=epoch, instance=instance)}

        return await tools.call("get_terminal", device, work)

    @tool()
    async def read_terminal_output(
        device: str, terminal_id: str, cursor: int = 0, max_bytes: int = 65536, wait_seconds: float = 0.0,
        epoch: str | None = None, instance: str | None = None,
    ) -> dict[str, Any]:
        """Read one PTY output page. The cursor can be resumed by any authorized client."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            meta, data = await client.read_terminal(
                terminal_id, cursor=cursor, max_bytes=max_bytes, wait=max(0.0, min(wait_seconds, 30.0)),
                epoch=epoch, instance=instance,
            )
            return {**_text(meta, data), "_bytes": len(data)}

        return await tools.call("read_terminal_output", device, work)

    async def terminal_control(
        device: str, terminal_id: str, epoch: str, instance: str, action: str, **args: Any,
    ) -> dict[str, Any]:
        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            return await client.control_terminal(terminal_id, epoch=epoch, instance=instance, action=action, **args)

        return await tools.call(f"{action}_terminal", device, work)

    @tool()
    async def write_terminal(device: str, terminal_id: str, epoch: str, instance: str, input: str) -> dict[str, Any]:
        """Send UTF-8 input once to a PTY. Inspect output before retrying a lost reply."""
        return await terminal_control(device, terminal_id, epoch, instance, "write", data=input.encode("utf-8"))

    @tool()
    async def resize_terminal(
        device: str, terminal_id: str, epoch: str, instance: str, rows: int, cols: int,
    ) -> dict[str, Any]:
        """Resize the identified PTY."""
        return await terminal_control(device, terminal_id, epoch, instance, "resize", rows=rows, cols=cols)

    @tool()
    async def signal_terminal(
        device: str, terminal_id: str, epoch: str, instance: str, signal: str | int,
    ) -> dict[str, Any]:
        """Send a supported signal to the identified PTY."""
        return await terminal_control(device, terminal_id, epoch, instance, "signal", signal=signal)

    @tool()
    async def close_terminal(device: str, terminal_id: str, epoch: str, instance: str) -> dict[str, Any]:
        """Close the identified PTY and return its record. Output remains readable until eviction."""
        return await terminal_control(device, terminal_id, epoch, instance, "close")

    # -- files -------------------------------------------------------------------

    async def file_op(name: str, device: str, op: str, **args: Any) -> dict[str, Any]:
        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            if "fs.v1" in client.capabilities:
                result = await client.filesystem(op, **args)
            else:
                if (
                    args.get("cursor") is not None or args.get("revision") is not None
                    or args.get("max_bytes", MAX_READ_BYTES) != MAX_READ_BYTES
                    or args.get("max_entries", 1000) != 1000
                ):
                    raise RDRClientError("file pagination and custom budgets require fs.v1", "unsupported")
                result = await tools.helper(client, "info" if op == "stat" else op, **args)
            result["_bytes"] = result.get("bytes", len(result.get("text", "").encode("utf-8")))
            return result

        return await tools.call(name, device, work)

    @tool()
    async def read_file(
        device: str, path: str, offset: int = 0, length: int | None = None,
        max_bytes: int = MAX_READ_BYTES, cursor: int | None = None, revision: str | None = None,
    ) -> dict[str, Any]:
        """Read UTF-8 text by line range; offset<0 reads the tail.

        Resume at next_cursor with the same revision and no offset.
        A revision does not freeze changing virtual files such as procfs.
        Binary files report metadata only. Use file transfer for exact bytes.
        """
        return await file_op(
            "read_file", device, "read", path=path, offset=offset, length=length,
            max_bytes=max_bytes, cursor=cursor, revision=revision,
        )

    @tool()
    async def get_file_info(device: str, path: str) -> dict[str, Any]:
        """Path metadata. Native stat sets lines_complete when lines counts every LF byte."""
        return await file_op("get_file_info", device, "stat", path=path)

    @tool()
    async def list_directory(
        device: str, path: str, depth: int = 2, max_entries: int = 1000, cursor: int | None = None,
    ) -> dict[str, Any]:
        """List a directory with sizes. Continue at next_cursor while the tree is unchanged."""
        args = {"cursor": cursor} if cursor is not None else {}
        return await file_op("list_directory", device, "list", path=path, depth=depth, max_entries=max_entries, **args)

    @tool()
    async def create_directory(device: str, path: str) -> dict[str, Any]:
        """Create a directory and its parents."""
        return await file_op("create_directory", device, "mkdir", path=path)

    @tool()
    async def move_file(device: str, source: str, destination: str) -> dict[str, Any]:
        """Move or rename a path; fails if the destination exists."""
        return await file_op("move_file", device, "move", source=source, destination=destination)

    @tool()
    async def edit_block(
        device: str, path: str, old_string: str, new_string: str, expected_replacements: int = 1
    ) -> dict[str, Any]:
        """Replace exact text, writing atomically.

        Changes nothing unless old_string occurs exactly expected_replacements times.
        """
        return await file_op(
            "edit_block", device, "edit", path=path, old=old_string, new=new_string, expected=expected_replacements
        )

    @tool()
    async def read_multiple_files(device: str, paths: list[str], max_bytes: int = MAX_READ_BYTES) -> dict[str, Any]:
        """Read up to 50 text files in one call with a shared byte budget and per-file errors/cursors."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            if "fs.v1" in client.capabilities:
                result = await client.filesystem("read_many", paths=paths, max_bytes=max_bytes)
                return {**result, "_bytes": sum(f.get("bytes", 0) for f in result["files"])}
            if max_bytes != MAX_READ_BYTES:
                raise RDRClientError("a shared read budget requires fs.v1", "unsupported")
            if len(paths) > 50:
                raise RDRClientError("batch accepts up to 50 paths", "invalid")
            files = []
            for path in paths:
                try:
                    files.append(await tools.helper(client, "read", path=path))
                except HelperExit as exc:
                    files.append({"path": path, "error": str(exc)})
            return {"files": files, "_bytes": sum(len(f.get("text", "")) for f in files)}

        return await tools.call("read_multiple_files", device, work)

    @tool()
    async def write_file(
        device: str, path: str, content: str, mode: Literal["rewrite", "append"] = "rewrite"
    ) -> dict[str, Any]:
        """Write UTF-8 text. `rewrite` replaces the file atomically with checksum verification."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            data = content.encode("utf-8")
            if "fs.v1" in client.capabilities:
                result = await client.write_file(path, data, mode=mode)
                return {**result, "_bytes": len(data)}
            tools.require_legacy_fs(client)
            target = await tools.resolve(client, path)
            with tempfile.TemporaryDirectory(prefix="rdr-mcp-") as tmp:
                local = os.path.join(tmp, "content")
                with open(local, "wb") as f:
                    f.write(data)
                if mode == "rewrite":
                    await client.upload(local, target)
                else:
                    staged = posixpath.join(posixpath.dirname(target), f".rdr-append-{uuid.uuid4().hex}")
                    await client.upload(local, staged)
                    try:
                        await tools.helper(client, "append", path=target, source=staged)
                    except Exception:
                        # The helper removes the staged file once it runs; remove it if it never did.
                        with contextlib.suppress(Exception):
                            await client.exec('rm -f -- "$RDR_STAGED"', env={"RDR_STAGED": staged})
                        raise
            return {"path": target, "bytes_written": len(data), "mode": mode, "_bytes": len(data)}

        return await tools.call("write_file", device, work)

    # -- search (runs as a runtime-owned process; pages through its output) -----

    @tool()
    async def start_search(
        device: str,
        path: str,
        pattern: str,
        search_type: Literal["files", "content"] = "files",
        literal: bool = True,
        ignore_case: bool = True,
        file_pattern: str | None = None,
        max_results: int = 1000,
        wait_seconds: float = 2.0,
    ) -> dict[str, Any]:
        """Start a file-name or content search; returns early results and a search_id.

        Results stream from a process on the device; page with get_more_search_results.
        """
        search_id = f"{_SEARCH_PREFIX}{uuid.uuid4().hex[:16]}"
        args = {
            "op": "search",
            "path": path,
            "pattern": pattern,
            "search_type": search_type,
            "literal": literal,
            "ignore_case": ignore_case,
            "file_pattern": file_pattern,
            "max_results": max(1, min(max_results, 100_000)),
        }

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            if "fs.v1" in client.capabilities:
                record = await client.start_search(search_id, epoch=client.epoch, **args)
            else:
                tools.require_legacy_fs(client)
                if len(json.dumps(args)) > _MAX_ENV_ARG:
                    raise RDRClientError("search arguments too large for the device helper", "invalid")
                python = (client.identity or {}).get("executable") or "python3"
                record = await client.start_process(
                    f'exec {shlex.quote(python)} -c "$RDR_FS_HELPER"',
                    execution_id=search_id,
                    env={"RDR_FS_HELPER": HELPER_SOURCE, "RDR_FS_ARGS": json.dumps(args)},
                )
            tools.remember(device, record)
            return await _page(client, search_id, 0, wait_seconds, record["epoch"])

        return await tools.call("start_search", device, work)

    async def _page(client: RDRClient, search_id: str, cursor: int, wait: float, epoch: str | None) -> dict[str, Any]:
        meta, data = await client.read_process(
            search_id, cursor=cursor, max_bytes=_SEARCH_PAGE_BYTES, wait=max(0.0, min(wait, 30.0)), epoch=epoch
        )
        boundary = data.rfind(b"\n") + 1
        if not boundary and len(data) == _SEARCH_PAGE_BYTES:
            raise RDRClientError("search record exceeds the 256 KiB page limit", "limit")
        consumed = len(data) if meta["eof"] else boundary
        complete = data[:consumed]
        truncated = meta["truncated"]
        if truncated:
            _, _, complete = complete.partition(b"\n")
        results, done = [], None
        for line in complete.splitlines():
            try:
                item = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                truncated = True
                continue
            if not isinstance(item, dict):
                truncated = True
                continue
            if "done" in item:
                done = item
            elif "error" in item:
                done = {"done": True, "error": item["error"]}
            else:
                results.append(item)
        return {
            "search_id": search_id,
            "epoch": meta["epoch"],
            "exit_code": meta["exit_code"],
            "signal": meta["signal"],
            "_bytes": len(data),
            "results": results,
            "next_cursor": meta["start"] + consumed if consumed else cursor,
            "truncated": truncated,
            # A search stopped before its summary line still ends: no more output will come.
            "finished": done is not None or meta["eof"],
            "summary": done,
            "state": meta["state"],
        }

    @tool()
    async def get_more_search_results(
        device: str, search_id: str, cursor: int, wait_seconds: float = 1.0, epoch: str | None = None
    ) -> dict[str, Any]:
        """Next page of a search from `cursor` (the previous next_cursor)."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            page = await _page(client, search_id, cursor, wait_seconds, tools.epoch_for(device, search_id, epoch))
            tools.remember(device, {"execution_id": search_id, "epoch": page["epoch"]})
            return page

        return await tools.call("get_more_search_results", device, work)

    @tool()
    async def stop_search(device: str, search_id: str, epoch: str | None = None) -> dict[str, Any]:
        """Stop a running search."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            record = await client.cancel_process(search_id, epoch=tools.epoch_for(device, search_id, epoch, required=True))
            return {"search_id": search_id, "epoch": record["epoch"], "state": record["state"],
                    "exit_code": record["exit_code"], "signal": record["signal"]}

        return await tools.call("stop_search", device, work)

    @tool()
    async def list_searches(device: str) -> dict[str, Any]:
        """List searches the device runtime still retains."""

        async def work(client: RDRClient | None) -> dict[str, Any]:
            assert client is not None
            records = await client.list_processes()
            return {
                "searches": [
                    {"search_id": r["execution_id"], "state": r["state"], "started_at": r["started_at"], "epoch": r["epoch"]}
                    for r in records
                    if r["execution_id"].startswith(_SEARCH_PREFIX)
                ]
            }

        return await tools.call("list_searches", device, work)

    return mcp

