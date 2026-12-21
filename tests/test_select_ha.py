"""Radio block options with the real HA runtime; skipped without HA.

Structure File 17.0, Radio: allOff is an empty string if selecting neither output is not an option.
"""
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

RADIO = "select.szene"


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class RadioHATest(PlatformHATestCase):
    async def radio(self, **details):
        await self.load({"radio": control("Radio", "Szene", "radio", ("activeOutput",), details={
            "outputs": {"1": "Tag", "2": "Nacht"}, **details})}, "select")
        return self.hass.states.get(RADIO).attributes["options"]

    async def test_empty_all_off_name_is_no_option(self):
        self.assertEqual(await self.radio(allOff=""), ["Tag", "Nacht"])
        await self.receive({"radio-activeOutput": 2.0})
        self.assertEqual(self.state(RADIO), "Nacht")

    async def test_named_all_off_deselects_the_outputs(self):
        self.assertEqual(await self.radio(allOff="Aus"), ["Aus", "Tag", "Nacht"])
        await self.receive({"radio-activeOutput": 0.0})
        self.assertEqual(self.state(RADIO), "Aus")
        await self.entity(RADIO).async_select_option("Aus")
        await self.hass.async_block_till_done()
        self.assertEqual(self.sent, [("radio", "reset")])
