"""Loads the integration's entity platforms into a temporary HA instance; imported by the *_ha tests."""
import asyncio
from datetime import timedelta
import importlib
import logging
import tempfile
import unittest
from types import SimpleNamespace as NS

from homeassistant.config_entries import ConfigEntries, ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import (area_registry as ar, device_registry as dr, entity_registry as er,
                                   floor_registry as fr, label_registry as lr)
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity_platform import EntityPlatform

from custom_components.loxone import helpers
from custom_components.loxone.const import SENDDOMAIN, SIGNAL_STATE_UPDATE
from custom_components.loxone.miniserver import MiniServer


class PlatformHATestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="loxone_platform_test_")
        self.hass = HomeAssistant(self.directory.name)
        self.hass.config_entries = ConfigEntries(self.hass, {})
        await self.hass.config_entries.async_initialize()
        dr.async_setup(self.hass)
        await asyncio.gather(*(registry.async_load(self.hass) for registry in (ar, dr, er, fr, lr)))
        helpers.device_registry.clear()
        self.entry = ConfigEntry(version=4, minor_version=1, domain="loxone", title="ms", data={}, options={},
                                 source="user", unique_id="ms", discovery_keys={}, subentries_data=[])
        self.hass.config_entries._entries[self.entry.entry_id] = self.entry
        self.sent = []
        self.hass.bus.async_listen(SENDDOMAIN, callback(
            lambda event: self.sent.append((event.data["uuid"], event.data["value"]))))

    async def asyncTearDown(self):
        await self.hass.async_stop(force=True)
        self.directory.cleanup()

    async def load(self, controls, *domains):
        """Set up the platforms of these domains for a structure file with these controls."""
        self.hass.data["loxone"] = {self.entry.entry_id: NS(
            miniserver=MiniServer(self.hass, {"controls": controls}, self.entry))}
        for domain in domains:
            platform = EntityPlatform(
                hass=self.hass, logger=logging.getLogger(__name__), domain=domain, platform_name="loxone",
                platform=importlib.import_module(f"custom_components.loxone.{domain}"),
                scan_interval=timedelta(seconds=30), entity_namespace=None)
            self.assertTrue(await platform.async_setup_entry(self.entry))
        await self.hass.async_block_till_done()

    async def receive(self, values):
        """Values from the Miniserver."""
        async_dispatcher_send(self.hass, SIGNAL_STATE_UPDATE, NS(data=values))
        await self.hass.async_block_till_done()

    def state(self, entity_id):
        return self.hass.states.get(entity_id).state

    def entity(self, entity_id):
        domain = entity_id.split(".")[0]
        return self.hass.data["domain_platform_entities"][(domain, "loxone")][entity_id]


def control(kind, name, uuid, states, **extra):
    return {"type": kind, "name": name, "uuidAction": uuid, "room": "", "cat": "", "details": {},
            "states": {state: f"{uuid}-{state}" for state in states}, **extra}
