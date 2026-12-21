"""Switch commands with the real HA runtime; skipped without HA.

Structure File 17.0: pulse starts the countdown from off. A stairwell switch (isStairwayLs) restarts a
running countdown on pulse; a comfort switch turns off on pulse. on keeps the output on permanently.
A Switch reports active; with lockedOn the logic holds it on and off changes nothing.
"""
import importlib.util
from pathlib import Path
import sys
import tempfile
from time import monotonic
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

HAS_HA = importlib.util.find_spec("homeassistant") is not None
if HAS_HA:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from homeassistant.core import HomeAssistant, callback
    from custom_components.loxone.const import SENDDOMAIN
    from custom_components.loxone.switch import LoxoneIntercomSubControl, LoxoneSwitch, LoxoneTimedSwitch

ACTIVE = "00000000-0000-0000-0000000000000041"
DELAY = "00000000-0000-0000-0000000000000031"
STATES = {"deactivationDelay": DELAY, "deactivationDelayTotal": "00000000-0000-0000-0000000000000032"}


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class SwitchHATestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="loxone_switch_test_")
        self.hass = HomeAssistant(self.directory.name)
        self.sent = []
        self.hass.bus.async_listen(SENDDOMAIN, callback(lambda event: self.sent.append(event.data["value"])))

    async def asyncTearDown(self):
        await self.hass.async_stop(force=True)
        self.directory.cleanup()

    def prepare(self, entity):
        entity.hass = self.hass
        entity.schedule_update_ha_state = entity.async_schedule_update_ha_state = lambda *args: None
        return entity

    async def sent_by(self, *actions):
        self.sent.clear()
        for action in actions:
            await self.hass.async_add_executor_job(action)
        await self.hass.async_block_till_done()
        return self.sent


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class TimedSwitchTurnOnHATest(SwitchHATestCase):
    async def create(self, stairway, delay=None):
        entity = self.prepare(LoxoneTimedSwitch(
            name="Licht", uuidAction="00000000-0000-0000-0000000000000030", type="TimedSwitch",
            room="", cat="", details={"isStairwayLs": stairway}, states=STATES))
        if delay is not None:
            await entity.event_handler(NS(data={DELAY: delay}))
        return entity

    async def sent_on_turn_on(self, stairway, delay=None):
        return await self.sent_by((await self.create(stairway, delay)).turn_on)

    async def test_comfort_switch_that_is_on_keeps_its_countdown(self):
        # on would replace the countdown by permanently on, pulse would switch it off.
        assert await self.sent_on_turn_on(False, 120.0) == []
        assert await self.sent_on_turn_on(False, -1.0) == []

    async def test_second_turn_on_before_the_answer_does_not_switch_a_comfort_switch_off(self):
        entity = await self.create(False, 0.0)
        assert await self.sent_by(entity.turn_on, entity.turn_on) == ["pulse"]

    async def test_comfort_switch_follows_the_reported_state_not_the_last_command(self):
        # A pulse without effect, or a countdown that ended, must not block the next turn_on.
        entity = await self.create(False, 0.0)
        for _ in range(2):
            assert await self.sent_by(entity.turn_on) == ["pulse"]
            assert entity.is_on is False
            await entity.event_handler(NS(data={DELAY: 0.0}))
        assert await self.sent_by(entity.turn_on) == ["pulse"]
        with patch("custom_components.loxone.switch.monotonic", return_value=monotonic() + 60):
            assert await self.sent_by(entity.turn_on) == ["pulse"]

    async def test_turn_on_right_after_turn_off_starts_the_countdown_again(self):
        entity = await self.create(False, 0.0)
        assert await self.sent_by(entity.turn_on, entity.turn_off, entity.turn_on) == ["pulse", "off", "pulse"]
        entity = await self.create(False, 120.0)
        assert await self.sent_by(entity.turn_off, entity.turn_on) == ["off", "pulse"]

    async def test_comfort_switch_with_unknown_state_is_switched_on(self):
        assert await self.sent_on_turn_on(False) == ["on"]

    async def test_comfort_switch_that_is_off_starts_its_countdown(self):
        assert await self.sent_on_turn_on(False, 0.0) == ["pulse"]

    async def test_stairwell_switch_starts_or_restarts_its_countdown(self):
        assert await self.sent_on_turn_on(True, 0.0) == ["pulse"]
        assert await self.sent_on_turn_on(True, 120.0) == ["pulse"]
        assert await self.sent_on_turn_on(True, -1.0) == ["pulse"]


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class SwitchCommandHATest(SwitchHATestCase):
    async def create(self, cls=None, active=None, **extra):
        entity = self.prepare((cls or LoxoneSwitch)(
            name="Pumpe", uuidAction="00000000-0000-0000-0000000000000040", type="Switch",
            room="", cat="", details={}, states={"active": ACTIVE}, **extra))
        await entity.event_handler(NS(data={ACTIVE: active}))
        return entity

    async def test_command_the_miniserver_refused_can_be_repeated(self):
        entity = await self.create(active=1.0)
        assert await self.sent_by(entity.turn_off, entity.turn_off) == ["Off", "Off"]
        assert entity.is_on
        entity = await self.create(active=0.0)
        assert await self.sent_by(entity.turn_on, entity.turn_on) == ["On", "On"]
        assert not entity.is_on

    async def test_active_event_decides_the_state(self):
        entity = await self.create(active=0.0)
        await self.sent_by(entity.turn_on)
        await entity.event_handler(NS(data={ACTIVE: 1.0}))
        assert entity.is_on

    async def test_intercom_output_repeats_its_command_too(self):
        entity = await self.create(LoxoneIntercomSubControl, active=0.0)
        assert await self.sent_by(entity.turn_on, entity.turn_on) == ["on", "on"]
        assert not entity.is_on

    async def test_discovered_output_shows_the_command_until_its_value_is_read(self):
        # The Miniserver does not stream these terminals; without UDP the next value takes a poll.
        entity = await self.create(active=0.0, auto_discovered=True)
        assert await self.sent_by(entity.turn_on, entity.turn_on) == ["On", "On"]
        assert entity.is_on
        await entity.event_handler(NS(data={ACTIVE: 0.0}))
        assert not entity.is_on
