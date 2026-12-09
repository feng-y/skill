"""Platform smoke for the runtime-owned process path.

Commands are built from ``sys.executable`` and quoted for the platform shell
(bash on POSIX, cmd.exe on Windows), so this module runs unchanged on Linux,
macOS and Windows. The rest of the suite assumes bash and POSIX PTYs.
"""

from __future__ import annotations

import asyncio
import os
import shlex
import subprocess
import sys
import unittest

from rdr.client import RDRClient
from rdr.server import RDRServer

WINDOWS = os.name == "nt"


def shell(*argv: str) -> str:
    """Quote for the shell the runtime uses: cmd.exe on Windows, bash on POSIX.

    subprocess.list2cmdline applies CreateProcess rules (backslash-escaped
    quotes), which cmd.exe does not understand; cmd doubles inner quotes.
    """
    if WINDOWS:
        return " ".join('"' + arg.replace('"', '""') + '"' for arg in argv)
    return shlex.join(argv)


def pid_alive(pid: int) -> bool:
    if WINDOWS:  # os.kill(pid, 0) would terminate the process on Windows
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


# One line, no double quotes: cmd.exe ends a command at a newline and does not
# accept CreateProcess-style escaped quotes.
PARENT = (
    "import subprocess, sys, time; "
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
    "print(child.pid, flush=True); time.sleep(60)"
)


class PlatformProcessTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.server = RDRServer("127.0.0.1", 0, ("platform-secret",))
        await self.server.set_enabled(True)
        port = self.server.listener.sockets[0].getsockname()[1]
        self.client = RDRClient("127.0.0.1", port, "platform-secret")
        await self.client.connect()

    async def asyncTearDown(self) -> None:
        await self.client.close()
        await self.server.close()

    async def read_all(self, execution_id: str, stream: str) -> bytes:
        data, cursor = b"", 0
        while True:
            meta, chunk = await self.client.read_process(execution_id, stream=stream, cursor=cursor, wait=5)
            data += chunk
            cursor = meta["next"]
            if meta["eof"]:
                return data

    async def test_streams_and_exit_code(self) -> None:
        code = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(4)"
        await self.client.start_process(shell(sys.executable, "-c", code), execution_id="smoke")
        self.assertEqual((await self.read_all("smoke", "stdout")).strip(), b"out")
        self.assertTrue((await self.read_all("smoke", "stderr")).rstrip().endswith(b"err"))
        record = await self.client.get_process("smoke")
        self.assertEqual((record["state"], record["exit_code"]), ("exited", 4))

    async def test_cancel_kills_the_process_tree(self) -> None:
        await self.client.start_process(shell(sys.executable, "-c", PARENT), execution_id="tree")
        for _ in range(30):  # startup can be slow on a loaded CI runner
            meta, data = await self.client.read_process("tree", stream="stdout", cursor=0, wait=10)
            if data.strip() or meta["eof"]:
                break
        if not data.strip():
            record = await self.client.get_process("tree")
            self.fail(f"no child pid; record={record}, stderr={await self.read_all('tree', 'stderr')!r}")
        child = int(data.split()[0])
        self.assertTrue(pid_alive(child))
        record = await self.client.cancel_process("tree")
        self.assertEqual(record["state"], "cancelled")
        for _ in range(50):
            if not pid_alive(child):
                break
            await asyncio.sleep(0.1)
        self.assertFalse(pid_alive(child), f"child {child} survived cancel")

    async def test_terminal_lifecycle(self) -> None:
        """PTY on POSIX, ConPTY (pywinpty, extra `windows`) on Windows; same TerminalHandle."""
        code = "import sys; print('ready', flush=True); line = input(); print('got:' + line, flush=True); sys.exit(6)"
        term = await self.client.open_terminal(command=shell(sys.executable, "-c", code), terminal_id="plat-pty")
        output = b""
        for _ in range(100):
            meta, output = await self.client.read_terminal("plat-pty", cursor=0, wait=0.2)
            if b"ready" in output:
                break
        self.assertIn(b"ready", output)
        await term.resize(30, 100)
        await term.write(b"hello\r\n" if WINDOWS else b"hello\n")
        for _ in range(20):
            if meta["eof"]:
                break
            meta, output = await self.client.read_terminal("plat-pty", cursor=0, wait=5)
        self.assertIn(b"got:hello", output)
        states = []
        for _ in range(80):  # ConPTY publishes exit after its reader reaches EOF
            record = await self.client.get_terminal("plat-pty")
            states.append(record["state"])
            if record["state"] == "exited":
                break
            await asyncio.sleep(0.25)
        self.assertEqual((record["state"], record["exit_code"]), ("exited", 6),
                         f"states={states[-5:]}, record={record}, output={output[-200:]!r}")


if __name__ == "__main__":
    unittest.main()
