from __future__ import annotations

import asyncio
import os
import signal
import struct
import time
from dataclasses import dataclass, field

from .history import OutputHistory, read_history
from .process import parse_signal, terminate_process_group
from .protocol import LockedFrameWriter

_CHUNK = 256 * 1024
_REPLAY_LIMIT = 4 * 1024 * 1024


@dataclass
class _Attachment:
    sender: LockedFrameWriter
    cursor: int
    task: asyncio.Task[None] | None = None


@dataclass
class TerminalHandle:
    terminal_id: str
    pid: int
    master_fd: int
    loop: asyncio.AbstractEventLoop
    history: OutputHistory
    command: str | None = None
    max_attachments: int = 2
    wait_task: asyncio.Task[None] | None = None
    closed: bool = False
    exit_code: int | None = None
    exit_signal: int | None = None
    started_at: float = field(default_factory=time.time)
    ended_at: float | None = None
    attachments: dict[LockedFrameWriter, _Attachment] = field(default_factory=dict)
    # Start of output that no attachment has received yet; the next attach
    # replays from here. None while some attachment is receiving output.
    replay_cursor: int | None = 0
    # False when revoke/shutdown discards the terminal instead of archiving it.
    archive: bool = True
    attachment_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    input_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @classmethod
    async def open(
        cls,
        *,
        terminal_id: str,
        command: str | None,
        cwd: str | None,
        env: dict[str, str] | None,
        rows: int,
        cols: int,
        max_attachments: int = 2,
        history_limit: int = _REPLAY_LIMIT,
    ) -> "TerminalHandle":
        if os.name != "posix" or not hasattr(os, "posix_spawn"):
            raise RuntimeError("PTY terminals require POSIX posix_spawn support; there is no Windows ConPTY backend yet")
        if max_attachments < 1:
            raise ValueError("max_attachments must be >= 1")

        import fcntl
        import termios

        master_fd, slave_fd = os.openpty()
        try:
            slave_name = os.ttyname(slave_fd)
        finally:
            os.close(slave_fd)

        child_env = os.environ.copy()
        if env:
            child_env.update({str(k): str(v) for k, v in env.items()})
        shell = child_env.get("SHELL", "/bin/bash")

        if cwd:
            child_env["RDR_CWD"] = cwd
            if command:
                child_env["RDR_COMMAND"] = command
                argv = [
                    shell,
                    "-lc",
                    'cd -- "$RDR_CWD" && exec "$SHELL" -lc "$RDR_COMMAND"',
                ]
            else:
                argv = [shell, "-lc", 'cd -- "$RDR_CWD" && exec "$SHELL" -l']
        elif command:
            argv = [shell, "-lc", command]
        else:
            argv = [shell, "-l"]

        # Open the slave inside the new session. This gives the child a real
        # controlling terminal without forkpty() in a potentially threaded process.
        file_actions = [
            (os.POSIX_SPAWN_OPEN, 0, slave_name, os.O_RDWR, 0),
            (os.POSIX_SPAWN_DUP2, 0, 1),
            (os.POSIX_SPAWN_DUP2, 0, 2),
        ]
        spawn = os.posix_spawn if os.path.isabs(shell) else os.posix_spawnp
        try:
            pid = spawn(
                shell,
                argv,
                child_env,
                file_actions=file_actions,
                setsid=True,
                setsigdef=(
                    signal.SIGINT,
                    signal.SIGQUIT,
                    signal.SIGTERM,
                    signal.SIGHUP,
                    signal.SIGPIPE,
                ),
            )
        except Exception:
            os.close(master_fd)
            raise

        os.set_blocking(master_fd, False)
        fcntl.ioctl(
            master_fd,
            termios.TIOCSWINSZ,
            struct.pack("HHHH", rows, cols, 0, 0),
        )

        handle = cls(
            terminal_id=terminal_id,
            pid=pid,
            master_fd=master_fd,
            loop=asyncio.get_running_loop(),
            history=OutputHistory(history_limit),
            command=command,
            max_attachments=max_attachments,
        )
        handle._start()
        return handle

    def _start(self) -> None:
        def readable() -> None:
            try:
                data = os.read(self.master_fd, _CHUNK)
            except BlockingIOError:
                return
            except OSError:
                data = b""
            if data:
                # Never blocks on readers: history is bounded and each
                # attachment drains it at its own pace.
                self.history.append(data)
            else:
                self._stop_reader()

        self.loop.add_reader(self.master_fd, readable)
        self.wait_task = asyncio.create_task(self._wait_for_exit())

    def _stop_reader(self) -> None:
        try:
            self.loop.remove_reader(self.master_fd)
        except Exception:
            pass

    @property
    def attachment_count(self) -> int:
        return len(self.attachments)

    async def _deliver(self, attachment: _Attachment) -> None:
        sender = attachment.sender
        try:
            while True:
                if attachment.cursor < self.history.latest:
                    start, data = self.history.read(attachment.cursor, _CHUNK)
                    header: dict[str, object] = {
                        "type": "terminal.output",
                        "terminal_id": self.terminal_id,
                    }
                    if start > attachment.cursor:
                        header["truncated"] = True
                        header["dropped_bytes"] = start - attachment.cursor
                    previous = attachment.cursor
                    attachment.cursor = start + len(data)
                    try:
                        await sender.send(header, data)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        attachment.cursor = previous
                        raise
                    continue
                if self.history.closed:
                    await sender.send(
                        {
                            "type": "terminal.exit",
                            "terminal_id": self.terminal_id,
                            "exit_code": self.exit_code,
                            "signal": self.exit_signal,
                        }
                    )
                    return
                await self.history.wait(attachment.cursor)
        except asyncio.CancelledError:
            raise
        except Exception:
            async with self.attachment_lock:
                if self.attachments.get(sender) is attachment:
                    del self.attachments[sender]
                    self._owe_replay(attachment)

    def _owe_replay(self, attachment: _Attachment) -> None:
        if not self.attachments and self.replay_cursor is None:
            self.replay_cursor = attachment.cursor

    async def _wait_for_exit(self) -> None:
        _, status = await asyncio.to_thread(os.waitpid, self.pid, 0)
        self._stop_reader()

        # Drain bytes that reached the PTY before child exit but not yet the event loop.
        while True:
            try:
                data = os.read(self.master_fd, _CHUNK)
            except (BlockingIOError, OSError):
                break
            if not data:
                break
            self.history.append(data)

        try:
            os.close(self.master_fd)
        except OSError:
            pass

        if os.WIFEXITED(status):
            self.exit_code = os.WEXITSTATUS(status)
        elif os.WIFSIGNALED(status):
            self.exit_signal = os.WTERMSIG(status)
        self.ended_at = time.time()
        self.closed = True
        # Exit is published after the final bytes; attachments send it once drained.
        self.history.close()

    async def attach(self, sender: LockedFrameWriter) -> tuple[int, bool]:
        """Attach one transport and replay output produced with zero attachments."""
        async with self.attachment_lock:
            if self.closed:
                raise RuntimeError("terminal is closed")
            if sender in self.attachments:
                return 0, False
            if len(self.attachments) >= self.max_attachments:
                raise RuntimeError(
                    f"terminal attachment limit reached ({self.max_attachments})"
                )

            # Replay exists only for periods where no client was attached. The
            # first returning attachment consumes it; later simultaneous viewers
            # receive live output from the point they attach.
            latest = self.history.latest
            if self.replay_cursor is None:
                start, truncated = latest, False
            else:
                start = max(
                    self.replay_cursor, self.history.earliest, latest - _REPLAY_LIMIT
                )
                truncated = start > self.replay_cursor
                self.replay_cursor = None
            attachment = _Attachment(sender, start)
            attachment.task = asyncio.create_task(self._deliver(attachment))
            self.attachments[sender] = attachment
            return latest - start, truncated

    async def detach(self, sender: LockedFrameWriter) -> bool:
        async with self.attachment_lock:
            attachment = self.attachments.pop(sender, None)
            if attachment is None:
                return False
            if attachment.task is not None:
                attachment.task.cancel()
            if not self.closed:
                self._owe_replay(attachment)
            return True

    def is_attached_to(self, sender: LockedFrameWriter) -> bool:
        return sender in self.attachments

    async def read(
        self, cursor: object, max_bytes: int, wait: float
    ) -> tuple[dict[str, object], bytes]:
        meta, data = await read_history(self.history, cursor, max_bytes, wait)
        return {
            "terminal_id": self.terminal_id,
            "state": "exited" if self.closed else "running",
            "exit_code": self.exit_code,
            "signal": self.exit_signal,
            **meta,
        }, data

    def to_dict(self) -> dict[str, object]:
        return {
            "terminal_id": self.terminal_id,
            "command": self.command,
            "pid": self.pid,
            "state": "exited" if self.closed else "running",
            "exit_code": self.exit_code,
            "signal": self.exit_signal,
            "attachments": len(self.attachments),
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "output": self.history.bounds(),
        }

    async def write(self, data: bytes) -> None:
        if self.closed:
            raise RuntimeError("terminal is closed")
        async with self.input_lock:
            view = memoryview(data)
            while view:
                try:
                    written = os.write(self.master_fd, view)
                    view = view[written:]
                except BlockingIOError:
                    await asyncio.sleep(0)

    def resize(self, rows: int, cols: int) -> None:
        import fcntl
        import termios

        fcntl.ioctl(
            self.master_fd,
            termios.TIOCSWINSZ,
            struct.pack("HHHH", rows, cols, 0, 0),
        )

    def send_signal(self, value: str | int) -> None:
        sig = parse_signal(value)
        try:
            os.killpg(self.pid, sig)
        except ProcessLookupError:
            pass

    async def close(self) -> None:
        if self.closed:
            return
        await terminate_process_group(self.pid)
        if self.wait_task is not None:
            try:
                await asyncio.wait_for(asyncio.shield(self.wait_task), timeout=2.0)
            except (asyncio.TimeoutError, BrokenPipeError, ConnectionResetError):
                pass
