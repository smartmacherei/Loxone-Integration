"""Audio zone state and volume with the real HA runtime; skipped without HA."""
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

ZONE = "media_player.kueche"


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class AudioZoneHATest(PlatformHATestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.load({"zone": control("AudioZoneV2", "Kueche", "zone", ("volume", "playState"))}, "media_player")

    async def test_state_and_volume_are_unknown_until_the_first_value(self):
        self.assertEqual(self.state(ZONE), "unknown")
        self.assertIsNone(self.entity(ZONE).volume_level)
        await self.receive({"zone-playState": 2, "zone-volume": 30.0})
        self.assertEqual(self.state(ZONE), "playing")
        self.assertEqual(self.hass.states.get(ZONE).attributes["volume_level"], 0.3)

    async def test_volume_is_rounded_to_the_requested_percent(self):
        for percent in range(101):
            await self.entity(ZONE).async_set_volume_level(percent / 100)
        await self.hass.async_block_till_done()
        self.assertEqual(self.sent, [("zone", f"volume/{percent}") for percent in range(101)])
