from __future__ import annotations

import asyncio
import json
import logging
import re
import sys
import threading
import uuid
from functools import partial
from typing import Any, TYPE_CHECKING

from . import fs_helper
from .filesystem import FS_CONCURRENCY, MAX_WRITE_BYTES, MUTATIONS, dispatch_fs
from .execution import ExecHandle, cancel_exec, run_exec
from .identity import runtime_identity
from .process import terminate_process_group
from .protocol import (
    CAPABILITIES,
    LockedFrameWriter,
    OperationError,
    ProtocolError,
    read_frame,
)
from .terminal import TerminalHandle
from .transfer import (
    UploadHandle,
    cleanup_upload,
    finish_upload,
    send_file,
    start_upload,
    write_upload,
)

if TYPE_CHECKING:
    from .runtime import RDRServer


logger = logging.getLogger(__name__)

_DEFAULT_READ_BYTES = 64 * 1024
MAX_READ_BYTES = 1 << 20
MAX_READ_WAIT_SECONDS = 30.0
_FS_OPS = frozenset({"read", "read_many", "stat", "resolve", "list", "search"}) | MUTATIONS
_ID_PATTERN = re.compile(r"[A-Za-z0-9._:-]{1,128}")


def _read_args(header: dict[str, Any]) -> tuple[object, int, float]:
    max_bytes = header.get("max_bytes", _DEFAULT_READ_BYTES)
    wait = header.get("wait", 0)
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
        raise OperationError("invalid", "max_bytes must be a positive integer")
    if isinstance(wait, bool) or not isinstance(wait, (int, float)) or wait < 0:
        raise OperationError("invalid", "wait must be a non-negative number")
    return (
        header.get("cursor", 0),
        min(max_bytes, MAX_READ_BYTES),
        min(float(wait), MAX_READ_WAIT_SECONDS),
    )


class ClientConnection:
    def __init__(
        self,
        server: "RDRServer",
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        self.server = server
        self.reader = reader
        self.writer = writer
        self.sender = LockedFrameWriter(writer)
        self.execs: dict[str, ExecHandle] = {}
        # Connection-local membership only. The runtime owns terminal lifetime.
        self.terminals: dict[str, TerminalHandle] = {}
        self.uploads: dict[str, UploadHandle] = {}
        self.fs_tasks: dict[str, asyncio.Task[Any]] = {}
        self.tasks: set[asyncio.Task[Any]] = set()
        self.closed = False

    async def run(self) -> None:
        peer = self.writer.get_extra_info("peername")
        client_ip = peer[0] if isinstance(peer, tuple) and peer else "unknown"
        try:
            header, _ = await asyncio.wait_for(
                read_frame(self.reader, max_payload_bytes=0), timeout=10.0
            )
            if header.get("type") != "auth":
                await self.sender.send({"type": "auth.error", "error": "auth required"})
                return

            token = header.get("token")
            if not self.server.tokens:
                await self.sender.send(
                    {"type": "auth.error", "error": "server token not configured"}
                )
                return
            if not isinstance(token, str) or not self.server.authenticate(token):
                logger.warning("RDR auth failed from %s", client_ip)
                await self.sender.send({"type": "auth.error", "error": "invalid token"})
                return

            logger.info("RDR auth success from %s", client_ip)
            await self.sender.send(
                {
                    "type": "ready",
                    "protocol": 1,
                    "identity": runtime_identity(),
                    "capabilities": list(CAPABILITIES),
                    "epoch": self.server.epoch,
                    "limits": self.server.limits,
                }
            )
            while True:
                header, payload = await read_frame(self.reader)
                await self.dispatch(header, payload)
        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
            pass
        except asyncio.CancelledError:
            raise
        except ProtocolError as exc:
            try:
                await self.sender.send({"type": "protocol.error", "error": str(exc)})
            except Exception:
                pass
        finally:
            await self.close()

    async def dispatch(self, header: dict[str, Any], payload: bytes) -> None:
        msg_type = header.get("type")
        request_id = str(header.get("request_id") or "")

        if msg_type == "identity":
            await self.sender.send(
                {
                    "type": "identity.result",
                    "request_id": request_id,
                    "identity": runtime_identity(),
                }
            )
            return

        if msg_type == "exec.start":
            await self._start_exec(header)
            return
        if msg_type == "exec.cancel":
            await self._cancel_exec(header)
            return

        if msg_type == "terminal.open":
            await self._open_terminal(header)
            return
        if msg_type == "terminal.attach":
            await self._attach_terminal(header)
            return
        if msg_type == "terminal.detach":
            await self._detach_terminal(header)
            return
        if msg_type == "terminal.write":
            await self._terminal_write(header, payload)
            return
        if msg_type == "terminal.resize":
            await self._terminal_resize(header)
            return
        if msg_type == "terminal.signal":
            await self._terminal_signal(header)
            return
        if msg_type == "terminal.close":
            await self._terminal_close(header)
            return

        if msg_type == "fs.cancel":
            task = self.fs_tasks.pop(str(header.get("target_request_id", "")), None)
            if task is not None:
                task.cancel()
            return

        if isinstance(msg_type, str) and msg_type.startswith("fs.") and msg_type[3:] in _FS_OPS:
            op = msg_type[3:]
            if op == "search":
                await self._reply(request_id, msg_type, partial(self._fs_search, header, payload))
            elif request_id in self.fs_tasks or self.server.fs_active >= FS_CONCURRENCY:
                await self.sender.send({
                    "type": "error", "request_id": request_id, "code": "busy",
                    "error": "filesystem concurrency limit reached",
                })
            else:
                self.server.fs_active += 1
                task = asyncio.create_task(self._reply(request_id, msg_type, partial(self._fs, op, header, payload)))
                self.fs_tasks[request_id] = task
                task.add_done_callback(partial(self._release_fs, request_id))
                self._track(task)
            return

        operation = self._operations.get(str(msg_type))
        if operation is not None:
            if msg_type == "process.start":
                # Inline so a following write/read on this connection sees it.
                await self._reply(request_id, msg_type, partial(operation, self, header, payload))
            else:
                self._track(
                    asyncio.create_task(
                        self._reply(request_id, msg_type, partial(operation, self, header, payload))
                    )
                )
            return

        if msg_type == "file.get":
            path = header.get("path")
            if not isinstance(path, str):
                await self.sender.send(
                    {"type": "file.error", "request_id": request_id, "error": "path required"}
                )
                return
            offset = header.get("offset", 0)
            task = asyncio.create_task(
                send_file(
                    self.sender,
                    request_id=request_id or uuid.uuid4().hex,
                    path=path,
                    offset=offset if isinstance(offset, int) and offset > 0 else 0,
                )
            )
            self._track(task)
            return

        if msg_type == "file.put.start":
            await self._file_put_start(header)
            return
        if msg_type == "file.put.data":
            await self._file_put_data(header, payload)
            return
        if msg_type == "file.put.end":
            await self._file_put_end(header)
            return
        if msg_type == "file.put.cancel":
            self._file_put_cancel(header)
            return

        await self.sender.send(
            {"type": "error", "request_id": request_id, "error": f"unsupported message type: {msg_type}"}
        )

    async def _reply(self, request_id: str, msg_type: str, operation: Any) -> None:
        try:
            header, payload = await operation()
        except OperationError as exc:
            header, payload = {"type": "error", "code": exc.code, "error": str(exc)}, b""
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            header, payload = {"type": "error", "code": "internal", "error": str(exc)}, b""
        else:
            header = {"type": f"{msg_type}.result", **header}
        header["request_id"] = request_id
        try:
            await self.sender.send(header, payload)
        except Exception:
            pass

    def _release_fs(self, request_id: str, task: asyncio.Task[Any]) -> None:
        if self.fs_tasks.get(request_id) is task:
            self.fs_tasks.pop(request_id)
        self.server.fs_active -= 1

    async def _fs(self, op: str, header: dict[str, Any], payload: bytes) -> Any:
        args = header.get("args")
        if not isinstance(args, dict) or (payload and op != "write"):
            raise OperationError("invalid", "filesystem request requires args and only write accepts payload")
        if len(payload) > MAX_WRITE_BYTES:
            raise OperationError("limit", "filesystem payload exceeds the inline write limit")

        async def run():
            stop = threading.Event()
            worker = asyncio.create_task(asyncio.to_thread(dispatch_fs, op, args, payload, stop))
            try:
                return await asyncio.shield(worker)
            except asyncio.CancelledError:
                stop.set()
                # A thread cannot be killed safely. Keep the slot and mutation
                # lock until it stops, including after a connection is revoked.
                try:
                    await asyncio.shield(worker)
                except asyncio.CancelledError:
                    # Disconnect can race a prior fs.cancel.
                    await asyncio.gather(worker, return_exceptions=True)
                except Exception:
                    pass
                raise

        if op in MUTATIONS:
            async with self.server.fs_mutation:
                result = await run()
        else:
            result = await run()
        return {}, result

    async def _fs_search(self, header: dict[str, Any], payload: bytes) -> Any:
        args = header.get("args")
        execution_id = header.get("execution_id")
        if not isinstance(execution_id, str) or not _ID_PATTERN.fullmatch(execution_id):
            raise OperationError("invalid", "invalid search execution_id")
        if payload or not isinstance(args, dict) or not all(
            isinstance(args.get(key), str) and args[key] and "\0" not in args[key] for key in ("path", "pattern")
        ):
            raise OperationError("invalid", "search requires path and pattern")
        packed = json.dumps({**args, "op": "search"})
        # Windows CreateProcess accepts a command line of at most 32767 UTF-16 units.
        if len(packed) > 12000:
            raise OperationError("limit", "search arguments exceed 12000 bytes")
        params = {"argv": [sys.executable, "-I", fs_helper.__file__, packed]}
        handle, reused = await self.server.start_process(execution_id, params)
        return {"process": handle.to_dict(), "reused": reused}, b""

    def _execution(self, header: dict[str, Any]) -> Any:
        epoch = header.get("epoch")
        if epoch is not None and epoch != self.server.epoch:
            raise OperationError(
                "epoch_mismatch",
                f"runtime restarted: epoch {self.server.epoch}, requested {epoch}",
            )
        return self.server.get_process(str(header.get("execution_id") or ""))

    async def _process_start(self, header: dict[str, Any], payload: bytes) -> Any:
        execution_id = header.get("execution_id") or uuid.uuid4().hex
        if not isinstance(execution_id, str) or not _ID_PATTERN.fullmatch(execution_id):
            raise OperationError("invalid", "execution_id must match [A-Za-z0-9._:-]{1,128}")
        command = header.get("command")
        if not isinstance(command, str) or not command:
            raise OperationError("invalid", "command required")
        cwd = header.get("cwd")
        env = header.get("env")
        timeout = header.get("timeout")
        if cwd is not None and not isinstance(cwd, str):
            raise OperationError("invalid", "cwd must be a string")
        if env is not None and not isinstance(env, dict):
            raise OperationError("invalid", "env must be an object")
        if timeout is not None and (
            isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0
        ):
            raise OperationError("invalid", "timeout must be a positive number")
        params = {
            "command": command,
            "cwd": cwd,
            "env": env or None,
            "timeout": timeout,
            "stdin": bool(header.get("stdin", False)),
        }
        handle, reused = await self.server.start_process(execution_id, params)
        return {"process": handle.to_dict(), "reused": reused}, b""

    async def _process_get(self, header: dict[str, Any], payload: bytes) -> Any:
        return {"process": self._execution(header).to_dict()}, b""

    async def _process_list(self, header: dict[str, Any], payload: bytes) -> Any:
        return {
            "epoch": self.server.epoch,
            "processes": [handle.to_dict() for handle in self.server.list_processes()],
        }, b""

    async def _process_read(self, header: dict[str, Any], payload: bytes) -> Any:
        handle = self._execution(header)
        cursor, max_bytes, wait = _read_args(header)
        return await handle.read(header.get("stream", "stdout"), cursor, max_bytes, wait)

    async def _process_write(self, header: dict[str, Any], payload: bytes) -> Any:
        written = await self._execution(header).write(payload, eof=bool(header.get("eof")))
        return {"bytes": written}, b""

    async def _process_cancel(self, header: dict[str, Any], payload: bytes) -> Any:
        handle = self._execution(header)
        await handle.cancel("client")
        return {"process": handle.to_dict()}, b""

    async def _terminal_get(self, header: dict[str, Any], payload: bytes) -> Any:
        handle = self.server.find_terminal(str(header.get("terminal_id") or ""))
        return {"terminal": handle.to_dict()}, b""

    async def _terminal_list(self, header: dict[str, Any], payload: bytes) -> Any:
        return {
            "epoch": self.server.epoch,
            "terminals": [handle.to_dict() for handle in self.server.list_terminals()],
        }, b""

    async def _terminal_read(self, header: dict[str, Any], payload: bytes) -> Any:
        handle = self.server.find_terminal(str(header.get("terminal_id") or ""))
        cursor, max_bytes, wait = _read_args(header)
        return await handle.read(cursor, max_bytes, wait)

    _operations = {
        "process.start": _process_start,
        "process.get": _process_get,
        "process.list": _process_list,
        "process.read": _process_read,
        "process.write": _process_write,
        "process.cancel": _process_cancel,
        "terminal.get": _terminal_get,
        "terminal.list": _terminal_list,
        "terminal.read": _terminal_read,
    }

    def _track(self, task: asyncio.Task[Any]) -> None:
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _start_exec(self, header: dict[str, Any]) -> None:
        request_id = str(header.get("request_id") or uuid.uuid4().hex)
        command = header.get("command")
        if not isinstance(command, str) or not command:
            await self.sender.send(
                {"type": "exec.error", "request_id": request_id, "error": "command required"}
            )
            return
        if request_id in self.execs:
            await self.sender.send(
                {"type": "exec.error", "request_id": request_id, "error": "duplicate request_id"}
            )
            return

        cwd = header.get("cwd") if isinstance(header.get("cwd"), str) else None
        env = header.get("env") if isinstance(header.get("env"), dict) else None
        timeout_value = header.get("timeout")
        timeout = (
            float(timeout_value)
            if isinstance(timeout_value, (int, float)) and timeout_value > 0
            else None
        )

        async def runner() -> None:
            try:
                await run_exec(
                    handle,
                    self.sender,
                    command=command,
                    cwd=cwd,
                    env=env,
                    timeout=timeout,
                )
            finally:
                self.execs.pop(request_id, None)

        task = asyncio.create_task(runner())
        handle = ExecHandle(request_id=request_id, task=task)
        self.execs[request_id] = handle
        self._track(task)

    async def _cancel_exec(self, header: dict[str, Any]) -> None:
        request_id = str(header.get("request_id") or "")
        target_id = str(header.get("target_request_id") or "")
        handle = self.execs.get(target_id)
        if handle is not None:
            await cancel_exec(handle)
        await self.sender.send(
            {
                "type": "exec.cancelled",
                "request_id": request_id,
                "target_request_id": target_id,
                "found": handle is not None,
            }
        )

    async def _terminal_error(
        self, request_id: str, terminal_id: str, error: str
    ) -> None:
        await self.sender.send(
            {
                "type": "terminal.error",
                "request_id": request_id,
                "terminal_id": terminal_id,
                "error": error,
            }
        )

    async def _open_terminal(self, header: dict[str, Any]) -> None:
        request_id = str(header.get("request_id") or "")
        terminal_id = str(header.get("terminal_id") or uuid.uuid4().hex)
        if self.server.get_terminal(terminal_id) is not None:
            await self._terminal_error(request_id, terminal_id, "duplicate terminal_id")
            return
        max_terminals = self.server.limits["max_terminals"]
        if len(self.server.terminals) >= max_terminals:
            await self._terminal_error(
                request_id, terminal_id, f"terminal limit reached ({max_terminals})"
            )
            return

        try:
            handle = await TerminalHandle.open(
                terminal_id=terminal_id,
                command=header.get("command") if isinstance(header.get("command"), str) else None,
                cwd=header.get("cwd") if isinstance(header.get("cwd"), str) else None,
                env=header.get("env") if isinstance(header.get("env"), dict) else None,
                rows=max(1, int(header.get("rows") or 24)),
                cols=max(1, int(header.get("cols") or 80)),
                history_limit=self.server.limits["terminal_history_bytes"],
            )
            self.server.register_terminal(handle)
            replayed_bytes, replay_truncated = await handle.attach(self.sender)
        except Exception as exc:
            existing = self.server.get_terminal(terminal_id)
            if existing is not None:
                self.server.terminals.pop(terminal_id, None)
                await existing.close()
            await self._terminal_error(request_id, terminal_id, str(exc))
            return

        self.terminals[terminal_id] = handle
        await self.sender.send(
            {
                "type": "terminal.ready",
                "request_id": request_id,
                "terminal_id": terminal_id,
                "pid": handle.pid,
                "replayed_bytes": replayed_bytes,
                "replay_truncated": replay_truncated,
            }
        )

    async def _attach_terminal(self, header: dict[str, Any]) -> None:
        request_id = str(header.get("request_id") or "")
        terminal_id = str(header.get("terminal_id") or "")
        if not terminal_id:
            await self._terminal_error(request_id, terminal_id, "terminal_id required")
            return
        handle = self.server.get_terminal(terminal_id)
        if handle is None:
            await self._terminal_error(request_id, terminal_id, "unknown terminal")
            return

        try:
            replayed_bytes, replay_truncated = await handle.attach(self.sender)
        except Exception as exc:
            await self._terminal_error(request_id, terminal_id, str(exc))
            return

        self.terminals[terminal_id] = handle
        await self.sender.send(
            {
                "type": "terminal.attached",
                "request_id": request_id,
                "terminal_id": terminal_id,
                "pid": handle.pid,
                "replayed_bytes": replayed_bytes,
                "replay_truncated": replay_truncated,
            }
        )

    async def _detach_terminal(self, header: dict[str, Any]) -> None:
        request_id = str(header.get("request_id") or "")
        terminal_id = str(header.get("terminal_id") or "")
        handle = self.terminals.pop(terminal_id, None)
        if handle is None:
            await self._terminal_error(request_id, terminal_id, "terminal not attached")
            return
        await handle.detach(self.sender)
        await self.sender.send(
            {
                "type": "terminal.detached",
                "request_id": request_id,
                "terminal_id": terminal_id,
            }
        )

    def _terminal(self, terminal_id: str) -> TerminalHandle:
        try:
            handle = self.terminals[terminal_id]
        except KeyError as exc:
            raise RuntimeError(f"terminal not attached: {terminal_id}") from exc
        if not handle.is_attached_to(self.sender):
            self.terminals.pop(terminal_id, None)
            raise RuntimeError(f"terminal not attached: {terminal_id}")
        return handle

    async def _terminal_write(self, header: dict[str, Any], payload: bytes) -> None:
        terminal_id = str(header.get("terminal_id") or "")
        try:
            await self._terminal(terminal_id).write(payload)
        except Exception as exc:
            await self.sender.send(
                {"type": "terminal.error", "terminal_id": terminal_id, "error": str(exc)}
            )

    async def _terminal_resize(self, header: dict[str, Any]) -> None:
        terminal_id = str(header.get("terminal_id") or "")
        try:
            self._terminal(terminal_id).resize(
                max(1, int(header.get("rows") or 24)),
                max(1, int(header.get("cols") or 80)),
            )
        except Exception as exc:
            await self.sender.send(
                {"type": "terminal.error", "terminal_id": terminal_id, "error": str(exc)}
            )

    async def _terminal_signal(self, header: dict[str, Any]) -> None:
        terminal_id = str(header.get("terminal_id") or "")
        try:
            self._terminal(terminal_id).send_signal(header.get("signal", "INT"))
        except Exception as exc:
            await self.sender.send(
                {"type": "terminal.error", "terminal_id": terminal_id, "error": str(exc)}
            )

    async def _terminal_close(self, header: dict[str, Any]) -> None:
        terminal_id = str(header.get("terminal_id") or "")
        handle = self.terminals.pop(terminal_id, None)
        if handle is None:
            return
        await handle.detach(self.sender)
        if self.server.get_terminal(terminal_id) is handle:
            self.server.terminals.pop(terminal_id, None)
        await handle.close()

    async def _file_put_start(self, header: dict[str, Any]) -> None:
        request_id = str(header.get("request_id") or uuid.uuid4().hex)
        path = header.get("path")
        if not isinstance(path, str):
            await self.sender.send(
                {"type": "file.error", "request_id": request_id, "error": "path required"}
            )
            return
        if request_id in self.uploads:
            await self.sender.send(
                {"type": "file.error", "request_id": request_id, "error": "duplicate upload"}
            )
            return
        handle = await start_upload(
            self.sender,
            request_id=request_id,
            path=path,
            expected_size=header.get("size"),
        )
        if handle is not None:
            self.uploads[request_id] = handle

    async def _file_put_data(self, header: dict[str, Any], payload: bytes) -> None:
        request_id = str(header.get("request_id") or "")
        handle = self.uploads.get(request_id)
        if handle is None:
            await self.sender.send(
                {"type": "file.error", "request_id": request_id, "error": "unknown upload"}
            )
            return
        try:
            write_upload(handle, payload)
        except Exception as exc:
            self.uploads.pop(request_id, None)
            cleanup_upload(handle)
            await self.sender.send(
                {"type": "file.error", "request_id": request_id, "error": str(exc)}
            )

    async def _file_put_end(self, header: dict[str, Any]) -> None:
        request_id = str(header.get("request_id") or "")
        handle = self.uploads.pop(request_id, None)
        if handle is None:
            await self.sender.send(
                {"type": "file.error", "request_id": request_id, "error": "unknown upload"}
            )
            return
        await finish_upload(
            self.sender, handle, expected_checksum=header.get("checksum")
        )

    def _file_put_cancel(self, header: dict[str, Any]) -> None:
        request_id = str(header.get("request_id") or "")
        handle = self.uploads.pop(request_id, None)
        if handle is not None:
            cleanup_upload(handle)

    async def close(self) -> None:
        if self.closed:
            return
        self.closed = True

        for handle in list(self.execs.values()):
            if handle.process is not None and handle.process.returncode is None:
                await terminate_process_group(handle.process.pid)
            handle.task.cancel()
        self.execs.clear()

        # Transport disconnect only detaches stateful terminals. Their process
        # lifetime belongs to RDRServer and survives reconnect.
        for handle in list(self.terminals.values()):
            await handle.detach(self.sender)
        self.terminals.clear()

        for handle in list(self.uploads.values()):
            cleanup_upload(handle)
        self.uploads.clear()

        for task in list(self.tasks):
            if task is asyncio.current_task():
                continue
            if not task.done():
                task.cancel()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)

        self.writer.close()
        try:
            await self.writer.wait_closed()
        except Exception:
            pass
        self.server.connections.discard(self)
