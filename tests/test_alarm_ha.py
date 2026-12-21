"""Alarm control panel state with the real HA runtime; skipped without HA."""
import importlib.util
from pathlib import Path
import sys
import unittest

HAS_HA = importlib.util.find_spec("homeassistant") is not None
if HAS_HA:
    sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
    from ha_platforms import PlatformHATestCase, control
else:
    PlatformHATestCase = unittest.TestCase

ALARM = "alarm_control_panel.haus"


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class AlarmHATest(PlatformHATestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.load({"alarm": control("Alarm", "Haus", "alarm", (
            "armed", "disabledMove", "armedAt", "nextLevelAt", "armedDelay", "armedDelayTotal", "level"),
            isSecured=False)}, "alarm_control_panel")

    async def test_armed_alarm_is_never_disarmed_after_a_restart(self):
        self.assertEqual(self.state(ALARM), "unknown")
        await self.receive({"alarm-level": 0.0, "alarm-disabledMove": 0.0})
        self.assertEqual(self.state(ALARM), "unknown")
        await self.receive({"alarm-armed": 1.0})
        self.assertEqual(self.state(ALARM), "armed_away")

    async def test_disarmed_alarm_is_disarmed_with_its_first_value(self):
        self.assertEqual(self.state(ALARM), "unknown")
        await self.receive({"alarm-armed": 0.0})
        self.assertEqual(self.state(ALARM), "disarmed")

    async def test_triggered_level_is_reported_before_the_armed_state(self):
        await self.receive({"alarm-level": 2.0})
        self.assertEqual(self.state(ALARM), "triggered")
