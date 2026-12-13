"""A slow local readiness probe must not expire control-link presence."""

from __future__ import annotations

import asyncio
import json
import time
import unittest

from test_gateway import GatewayFixture, RUNTIME_TOKEN
from rdr.relay import RelayAgent, tls_client_context


class SlowProbeHeartbeatTest(GatewayFixture):
    async def test_slow_probe_keeps_control_presence(self) -> None:
        # The gateway declares silence after 3 x 0.5 s; the probe below takes 2 s.
        token = self.device_cli("add", "slow").strip()
        runtime_port = self.start_runtime("slow")
        agent = RelayAgent(
            gateway=("127.0.0.1", self.agent_port),
            tls=tls_client_context(str(self.cert)),
            server_name="localhost",
            device="slow",
            device_token=token,
            runtime=("127.0.0.1", runtime_port),
            runtime_token=RUNTIME_TOKEN["slow"],
        )
        real_probe = agent.probe

        async def slow_probe():
            await asyncio.sleep(2.0)
            return await real_probe()

        agent.probe = slow_probe
        task = asyncio.create_task(agent.run())
        try:
            async with self.session("rdr:device:slow") as mcp:
                devices = await self.until(mcp, lambda d: d["slow"]["online"])
                self.assertEqual(devices["slow"]["relay_sessions"], 1, devices["slow"])
                await asyncio.sleep(4)
                devices = await self.devices(mcp)
                self.assertTrue(devices["slow"]["online"], devices["slow"])
                self.assertEqual(devices["slow"]["relay_sessions"], 1, devices["slow"])
                self.assertTrue(devices["slow"]["ready"], devices["slow"])
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        deadline = time.monotonic() + 5
        while True:
            log = (self.dir / "gateway.log").read_text(errors="replace")
            if "gateway.device_offline" in log:
                break
            self.assertLess(time.monotonic(), deadline, "gateway never logged the offline event")
            await asyncio.sleep(0.1)
        offline = [json.loads(line) for line in log.splitlines() if '"gateway.device_offline"' in line][-1]
        self.assertEqual(offline["device"], "slow")
        self.assertGreater(offline["beats"], 0)
