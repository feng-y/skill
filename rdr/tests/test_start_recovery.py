"""A confirmed start must survive a disconnect while reading its first output."""

from __future__ import annotations

import unittest

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:  # optional extra
    FastMCP = None

from rdr.client import RDRClientError
from rdr.mcp_tools import RDRTools, build_server


class FakeClient:
    epoch = "epoch-1"

    def __init__(self) -> None:
        self.stderr_calls = 0

    async def start_process(self, command: str, **kwargs):
        return {
            "execution_id": kwargs["execution_id"],
            "epoch": self.epoch,
            "pid": 123,
            "state": "running",
        }

    async def read_process(self, execution_id: str, *, stream: str = "stdout", **kwargs):
        if stream == "stderr":
            self.stderr_calls += 1
            return (
                {"epoch": self.epoch, "start": 0, "next": 0, "eof": True,
                 "state": "exited", "exit_code": 0, "signal": None},
                b"",
            )
        raise RDRClientError("RDR connection closed", "connection_closed")


class FakeDevices:
    def __init__(self, client: FakeClient) -> None:
        self.client_obj = client

    def names(self) -> list[str]:
        return ["lab"]

    async def client(self, name: str) -> FakeClient:
        return self.client_obj

    async def status(self, name: str) -> dict:
        return {}

    def drop(self, name: str, client: FakeClient) -> None:
        pass


@unittest.skipIf(FastMCP is None, "optional MCP dependency not installed")
class StartRecoveryTest(unittest.IsolatedAsyncioTestCase):
    async def test_confirmed_start_survives_stdout_disconnect(self) -> None:
        fake = FakeClient()
        tools = RDRTools(FakeDevices(fake))
        mcp = build_server(tools)
        tool = mcp._tool_manager.get_tool("start_process")
        result = await tool.fn(
            command="printf x", device="lab", execution_id="confirmed", wait_seconds=0,
        )
        self.assertTrue(result["start_confirmed"])
        self.assertEqual(
            (result["process"]["execution_id"], result["process"]["epoch"]),
            ("confirmed", "epoch-1"),
        )
        self.assertEqual(fake.stderr_calls, 0, "stderr must not be requested after stdout disconnected")
        self.assertEqual(result["stderr"]["error"], "offline")
        self.assertIn("output_errors", result)


if __name__ == "__main__":
    unittest.main()
