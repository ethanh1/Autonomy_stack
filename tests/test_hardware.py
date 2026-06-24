"""Hardware layer tests — no physical autopilot required."""

import json
import math
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hivemind.core.types import Vector3
from hivemind.hardware.config import HardwareConfig
from hivemind.hardware.frame import LocalFrame


class TestLocalFrame:
    def test_roundtrip(self):
        from hivemind.core.types import GeoPoint
        frame = LocalFrame(37.0, -122.0, 100.0)
        pt = GeoPoint(lat=37.001, lon=-122.001, alt_m=110.0)
        local = frame.gps_to_local(pt.lat, pt.lon, pt.alt_m)
        restored = frame.local_to_gps(local)
        assert abs(restored.lat - pt.lat) < 0.0001
        assert abs(restored.lon - pt.lon) < 0.0001

    def test_ned_down_positive(self):
        frame = LocalFrame(0.0, 0.0, 100.0)
        local = frame.gps_to_local(0.0, 0.0, 80.0)  # higher altitude = negative down
        assert local.z < 0


class TestHardwareConfig:
    def test_defaults(self):
        cfg = HardwareConfig()
        assert cfg.profile == "quad_recon"
        assert cfg.autopilot_connection == "udp:127.0.0.1:14550"

    def test_from_json_file(self):
        data = {"agent_id": "test-1", "profile": "fpv_scout", "swarm_id": "bravo"}
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(data, f)
            path = f.name
        cfg = HardwareConfig.from_file(path)
        assert cfg.agent_id == "test-1"
        assert cfg.swarm_id == "bravo"
        Path(path).unlink()

    def test_resolved_agent_id(self):
        cfg = HardwareConfig(agent_id="drone-42")
        assert str(cfg.resolved_agent_id) == "drone-42"


class TestAutopilotLink:
  @pytest.mark.asyncio
  async def test_telemetry_from_global_position(self):
      from hivemind.hardware.autopilot import AutopilotLink

      link = AutopilotLink("udp:127.0.0.1:14550")
      msg = MagicMock()
      msg.get_type.return_value = "GLOBAL_POSITION_INT"
      msg.lat = int(37.0 * 1e7)
      msg.lon = int(-122.0 * 1e7)
      msg.alt = 100_000
      msg.relative_alt = 50_000
      msg.vx = 100
      msg.vy = 200
      msg.vz = -50

      link._handle_message(msg)
      assert link.telemetry.lat == pytest.approx(37.0, abs=0.001)
      assert link.frame is not None
      pose = link.get_pose()
      assert pose is not None
      assert pose.position.x == pytest.approx(0, abs=1.0)

  def test_gps_lock(self):
      from hivemind.hardware.autopilot import AutopilotLink, TelemetrySnapshot

      link = AutopilotLink("udp:127.0.0.1:14550")
      link._telemetry = TelemetrySnapshot(gps_fix=3, satellites=8)
      assert link.has_gps_lock()


class TestHardwareAgent:
    @pytest.mark.asyncio
    async def test_rtb_sends_rtl(self):
        from hivemind.comms.adapters.memory import InMemoryTransport
        from hivemind.agent.profiles import create_agent
        from hivemind.comms.bus import MeshBus
        from hivemind.hardware.agent import HardwareAgent
        from hivemind.hardware.autopilot import AutopilotLink
        from hivemind.core.messages import Message, MessageType, OperatorCommand

        InMemoryTransport.reset()
        bus = MeshBus(swarm_id="test", simulate_link_effects=False)
        await bus.start()

        ap = AutopilotLink("udp:127.0.0.1:14550")
        ap.rtl = AsyncMock()
        ap.get_pose = MagicMock(return_value=None)
        ap.telemetry = MagicMock(battery_pct=90.0)
        ap.has_gps_lock = MagicMock(return_value=True)
        ap.disconnect = AsyncMock()

        state = create_agent("quad_recon")
        agent = HardwareAgent(state, bus, ap, require_gps=False)
        bus.register_agent(state)
        await agent.start()

        cmd = OperatorCommand(command="rtb")
        await agent._on_command(Message(
            msg_id="c1", msg_type=MessageType.COMMAND,
            sender=state.agent_id, payload=cmd.model_dump(),
        ))
        ap.rtl.assert_called_once()
        await agent.stop()
