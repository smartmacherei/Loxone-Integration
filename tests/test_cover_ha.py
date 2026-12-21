"""Cover state, commands and services with the real HA runtime; skipped without HA.

Structure File 17.0, Jalousie: position 0 is up; "shade" works on every Jalousie, "auto" and
"NoAuto" only on one with details.isAutomatic.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

HAS_HA = importlib.util.find_spec("homeassistant") is not None
if HAS_HA:
    sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
    from ha_platforms import PlatformHATestCase, control
else:
    PlatformHATestCase = unittest.TestCase

JALOUSIE_STATES = ("up", "down", "position", "shadePosition", "targetPosition", "autoInfoText", "autoState")
CONTROLS = {
    "gate": ("Gate", "Garage", ("position", "active"), {"animation": 0}),
    "window": ("Window", "Dachfenster", ("position", "direction"), {}),
    "blind": ("Jalousie", "Raffstore", JALOUSIE_STATES, {"animation": 0, "isAutomatic": True}),
    "shutter": ("Jalousie", "Rollladen", JALOUSIE_STATES, {"animation": 1, "isAutomatic": False}),
}
GATE, WINDOW, BLIND, SHUTTER = "cover.garage", "cover.dachfenster", "cover.raffstore", "cover.rollladen"


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class CoverHATest(PlatformHATestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.load({uuid: control(kind, name, uuid, states, details=details)
                         for uuid, (kind, name, states, details) in CONTROLS.items()}, "cover")

    def states(self):
        return [self.state(entity_id) for entity_id in (GATE, WINDOW, BLIND, SHUTTER)]

    async def test_covers_are_unknown_until_their_first_position(self):
        self.assertEqual(self.states(), ["unknown"] * 4)
        self.assertNotIn("current_position", self.entity(BLIND).state_attributes)
        await self.receive({"gate-position": 1.0, "window-position": 0.5, "blind-position": 0.0,
                            "shutter-position": 1.0})
        self.assertEqual(self.states(), ["open", "open", "open", "closed"])

    async def test_other_values_before_the_position_keep_it_unknown(self):
        await self.receive({"gate-active": 0, "window-direction": 0, "blind-shadePosition": 0.0, "blind-up": 0,
                            "blind-down": 0, "shutter-up": 0})
        self.assertEqual(self.states(), ["unknown"] * 4)

    async def test_open_and_close_are_sent_while_the_position_is_unknown(self):
        for entity_id in (GATE, WINDOW, BLIND):
            await self.entity(entity_id).async_open_cover()
            await self.entity(entity_id).async_close_cover()
        await self.hass.async_block_till_done()
        self.assertEqual(self.sent, [("gate", "open"), ("gate", "close"), ("window", "fullopen"),
                                     ("window", "fullclose"), ("blind", "FullUp"), ("blind", "FullDown")])
        self.assertEqual(self.states(), ["unknown"] * 4)

    async def test_a_scene_can_position_a_blind_before_its_first_value(self):
        from homeassistant.components.cover import CoverEntityFeature
        self.assertTrue(self.entity(BLIND).supported_features & CoverEntityFeature.SET_POSITION)

    async def call(self, service, **target):
        self.sent.clear()
        await self.hass.services.async_call("loxone", service, target, blocking=True)
        await self.hass.async_block_till_done()
        return self.sent

    async def test_services_for_an_area_skip_covers_without_the_feature(self):
        area = ar.async_get(self.hass).async_create("Wohnzimmer")
        for entity_id in (GATE, WINDOW, BLIND, SHUTTER):
            device_id = er.async_get(self.hass).async_get(entity_id).device_id
            dr.async_get(self.hass).async_update_device(device_id, area_id=area.id)
        self.assertEqual(await self.call("enable_sun_automation", area_id=area.id), [("blind", "auto")])
        self.assertEqual(await self.call("disable_sun_automation", area_id=area.id), [("blind", "NoAuto")])
        self.assertEqual(sorted(await self.call("quick_shade", area_id=area.id)),
                         [("blind", "shade"), ("shutter", "shade")])

    async def test_a_gate_named_in_the_call_is_refused_with_a_clear_error(self):
        with self.assertRaises(HomeAssistantError):
            await self.call("quick_shade", entity_id=[GATE])
        self.assertEqual(self.sent, [])
