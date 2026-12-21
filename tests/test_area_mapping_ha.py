"""Real HA flow/registry tests, also runnable standalone inside an HA container.

Uses a temporary HA instance, synthetic rooms and fake HTTP; never touches the
running HA instance, Miniserver configuration or installed integration.
"""
import asyncio
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

HAS_HA = importlib.util.find_spec("homeassistant") is not None
if HAS_HA:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from homeassistant.core import HomeAssistant
    from homeassistant.config_entries import ConfigEntry, ConfigEntries
    from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
    from custom_components.loxone import config_flow as flow
    from custom_components.loxone.area_mapping import AreaMapping


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class AreaMappingHATest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="loxone_room_mapping_test_")
        self.hass = HomeAssistant(self.directory.name)
        self.hass.config_entries = ConfigEntries(self.hass, {})
        await self.hass.config_entries.async_initialize()
        dr.async_setup(self.hass)
        await asyncio.gather(ar.async_load(self.hass), dr.async_load(self.hass), er.async_load(self.hass))
        self.office = ar.async_get(self.hass).async_create("Existing office")
        self.kitchen = ar.async_get(self.hass).async_create("Existing kitchen")
        self.options = {"host": "offline.invalid", "port": 80, "username": "test", "password": "FAKE_SECRET"}
        self.rooms = {"room-1": "Loxone office", "room-2": "Loxone kitchen"}
        self.entry = ConfigEntry(version=3, minor_version=1, domain="loxone", title="Test",
                                 data={}, options=self.options, source="user", unique_id=None,
                                 discovery_keys={}, subentries_data=[])
        self.hass.config_entries._entries[self.entry.entry_id] = self.entry

    async def asyncTearDown(self):
        await self.hass.async_stop(force=True)
        self.directory.cleanup()

    def new_flow(self):
        handler = flow.LoxoneFlowHandler()
        handler.hass = self.hass
        return handler

    async def test_diagnostic_download_includes_rejected_program_with_real_ha(self):
        import base64
        import json
        from types import SimpleNamespace as NS
        from custom_components.loxone import diagnostics as diag
        raw = b"invalid ZIP support reproduction"
        self.hass.data["loxone_udp_setup"] = {self.entry.entry_id: NS(
            status={"state": "error"}, failed_program=(raw, "2026-09-10T14:00:00+00:00"))}
        with patch.object(diag, "connection_diagnostics", AsyncMock(return_value={})), patch.object(diag, "startup_diagnostics", AsyncMock(return_value={})):
            result = await diag.async_get_config_entry_diagnostics(self.hass, self.entry)
        result = json.loads(json.dumps(result))
        self.assertEqual(base64.b64decode(result["program_archive"]["data_base64"]), raw)
        self.assertEqual(result["program_archive"]["validation"]["code"], "ARCHIVE_INVALID_ZIP")

    async def test_meter_shared_device_info_does_not_set_read_only_property(self):
        from custom_components.loxone.sensor import LoxoneMeterSensor
        info = {"identifiers": {("loxone", "parent-meter")}, "name": "Meter"}
        sensor = LoxoneMeterSensor(device_info=info, parent_id="parent-meter", uuidAction="meter-value",
                                  type="analog", room="Room", cat="", name="Meter Actual",
                                  details={"format": "%.1f kWh"})
        self.assertEqual(sensor.name, "Meter Actual")
        self.assertEqual(sensor.device_info, info)

    async def test_caught_platform_failure_is_partial_then_recovers(self):
        from custom_components.loxone import startup_trace as trace
        async def broken(hass, entry):
            raise AttributeError("PRIVATE_PROJECT")
        broken.__module__ = "custom_components.loxone.sensor"
        broken = trace.tracked_platform(broken)
        async def setup(hass, entry):
            trace.advance(hass, entry, "entity_platforms")
            try: await broken(hass, entry)
            except AttributeError: pass  # HA catches platform failures internally.
            return True
        await trace.tracked_setup(self.hass, self.entry, setup)
        result = await trace.diagnostics(self.hass, self.entry)
        self.assertEqual(result["state"], "partial")
        self.assertEqual(result["failed_platforms"], ["sensor"])
        self.assertNotIn("PRIVATE_PROJECT", str(result))
        async def recovered(hass, entry): return True
        recovered.__module__ = "custom_components.loxone.sensor"
        await trace.tracked_platform(recovered)(self.hass, self.entry)
        result = await trace.diagnostics(self.hass, self.entry)
        self.assertEqual(result["state"], "completed")
        self.assertNotIn("error_code", result)

    async def test_room_mapping_defaults_on_but_can_be_skipped(self):
        for schema in (flow.DATA_SCHEMA_SETUP, flow.DATA_SCHEMA_OPTIONS):
            self.assertTrue(schema(self.options)["edit_room_mapping"])
            self.assertFalse(schema({**self.options, "edit_room_mapping": False})["edit_room_mapping"])

    async def test_customer_registry_iterator_does_not_crash_constructor(self):
        from types import SimpleNamespace as NS
        class EntryIterator(dict):
            def __iter__(self): return iter(self.values())
        registry = NS(devices=EntryIterator({"device": NS(id="device", config_entries=set())}))
        with patch.object(dr, "async_get", return_value=registry):
            manager = AreaMapping(self.hass, self.entry, {"controls": {}})
        self.assertEqual(manager.initial_devices, {"device"})

    async def test_startup_failure_is_safe_persistent_and_cleared_on_recovery(self):
        from custom_components.loxone import startup_trace as trace
        async def broken(hass, entry):
            trace.advance(hass, entry, "area_mapping")
            raise TypeError("PASSWORD_AND_PRIVATE_PROJECT")
        with self.assertRaises(TypeError):
            await trace.tracked_setup(self.hass, self.entry, broken)
        self.hass.data.pop(trace.KEY)
        stored = await trace.diagnostics(self.hass, self.entry)
        self.assertEqual(stored["error_code"], "AREA_MAPPING_FAILED")
        self.assertTrue(stored["historical"])
        self.assertNotIn("PASSWORD_AND_PRIVATE_PROJECT", str(stored))
        await trace.tracked_setup(self.hass, self.entry, AsyncMock(return_value=True))
        recovered = await trace.diagnostics(self.hass, self.entry)
        self.assertEqual(recovered["state"], "completed")
        self.assertNotIn("error_code", recovered)

    async def test_connection_check_persists_without_provisioning(self):
        from custom_components.loxone import connection_diagnostics as diag
        result = {"state": "completed", "checks": {}, "completed_at": "2026-09-10T00:00:00Z"}
        with patch.object(diag, "probe", return_value=result), patch.object(diag.persistent_notification, "async_create") as notification:
            await diag.run_check(self.hass, self.entry)
        self.assertTrue(notification.called)
        self.hass.data.pop(diag.KEY)
        stored = await diag.diagnostics(self.hass, self.entry)
        self.assertEqual(stored["last_explicit_check"]["state"], "completed")
        self.assertEqual(stored["current"]["udp_receive_state"], "listener_missing")

    async def test_connection_action_is_available_without_loaded_miniserver(self):
        from custom_components.loxone import async_setup
        from custom_components.loxone import connection_diagnostics as diag
        with patch.object(diag, "run_check", AsyncMock()) as check:
            await async_setup(self.hass, {})
            await self.hass.services.async_call("loxone", "check_connection", {"entry_id": self.entry.entry_id}, blocking=True)
        check.assert_awaited_once_with(self.hass, self.entry)

    async def test_room_fetch_accepts_https_and_url_hosts(self):
        from unittest.mock import MagicMock
        response = MagicMock()
        response.json = AsyncMock(return_value={"rooms": {"r": {"name": "Room"}}})
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=response)
        context.__aexit__ = AsyncMock(return_value=False)
        session = MagicMock()
        session.get.return_value = context
        for host, port, expected in (("server.invalid", 443, "https://server.invalid/data/LoxAPP3.json"),
                                     ("https://server.invalid", 443, "https://server.invalid/data/LoxAPP3.json"),
                                     ("server.invalid", 80, "http://server.invalid/data/LoxAPP3.json")):
            with patch("homeassistant.helpers.aiohttp_client.async_get_clientsession", return_value=session):
                result = await flow.async_load_rooms(self.hass, {**self.options, "host": host, "port": port})
            self.assertEqual(str(session.get.call_args.args[0]), expected)
            self.assertEqual(result, {"r": "Room"})

    async def test_setup_mapping_step_and_stable_saved_ids(self):
        handler = self.new_flow()
        with patch.object(flow, "async_load_rooms", AsyncMock(return_value=self.rooms)):
            result = await handler.async_step_user({**self.options, "edit_room_mapping": True})
        self.assertEqual(result["step_id"], "room_mapping")
        result = await handler.async_step_room_mapping({"Loxone: Loxone office": self.office.id, "Loxone: Loxone kitchen": self.kitchen.id})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["options"]["room_area_mapping"], {"room-1": self.office.id, "room-2": self.kitchen.id})
        self.assertNotIn("room", result["options"])
        self.assertNotIn("edit_room_mapping", result["options"])

    async def test_skipping_does_not_connect_or_change_existing_options(self):
        handler = self.new_flow()
        with patch.object(flow, "async_load_rooms", AsyncMock(side_effect=AssertionError("unexpected network"))):
            result = await handler.async_step_user(self.options)
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["options"]["password"], "FAKE_SECRET")

    async def test_options_mapping_can_be_changed_and_removed(self):
        self.hass.config_entries.async_update_entry(self.entry, options={**self.options, "room_area_mapping": {"room-1": self.office.id}})
        handler = flow.LoxoneFlowHandler.async_get_options_flow(self.entry)
        handler.hass = self.hass
        with patch.object(flow, "async_load_rooms", AsyncMock(return_value=self.rooms)):
            await handler.async_step_init({**self.options, "edit_room_mapping": True})
        result = await handler.async_step_room_mapping({"Loxone: Loxone kitchen": self.kitchen.id})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"]["room_area_mapping"], {"room-2": self.kitchen.id})
        self.assertEqual(result["data"]["password"], "FAKE_SECRET")

    async def test_list_contains_named_area_pickers_and_existing_selections(self):
        from types import SimpleNamespace as NS
        handler = NS(parent_handler=NS(hass=self.hass),
                     flow_state={"rooms": {"r1": "Office", "r2": "Office", "r3": "Kitchen"}},
                     options={"room_area_mapping": {"r1": self.office.id, "r3": "deleted-area"}})
        schema = await flow.mapping_form(handler)
        fields = {str(marker): (marker, selector) for marker, selector in schema.schema.items()}
        self.assertEqual(len(fields), 3)
        self.assertEqual(await flow.mapping_suggestions(handler), {"Loxone: Office (r1)": self.office.id})
        self.assertTrue(all("area" in selector.serialize()["selector"] for _, selector in fields.values()))
        self.assertEqual(schema({}), {})  # Clearing must not reinsert saved defaults.
        result = await flow.validate_mapping(handler, {"Loxone: Office (r1)": None, "Loxone: Office (r2)": ""})
        self.assertEqual(result, {"room_area_mapping": {}, "room_area_unmapped": ["r1", "r2", "r3"]})

    async def test_empty_list_clears_all_saved_mappings(self):
        self.hass.config_entries.async_update_entry(self.entry, options={**self.options, "room_area_mapping": {"room-1": self.office.id}})
        handler = flow.LoxoneFlowHandler.async_get_options_flow(self.entry)
        handler.hass = self.hass
        with patch.object(flow, "async_load_rooms", AsyncMock(return_value=self.rooms)):
            await handler.async_step_init({**self.options, "edit_room_mapping": True})
        result = await handler.async_step_room_mapping({})
        self.assertEqual(result["data"]["room_area_mapping"], {})

    async def test_validation_retry_does_not_restore_cleared_room(self):
        self.hass.config_entries.async_update_entry(self.entry, options={**self.options, "room_area_mapping": {"room-1": self.office.id}})
        handler = flow.LoxoneFlowHandler.async_get_options_flow(self.entry)
        handler.hass = self.hass
        with patch.object(flow, "async_load_rooms", AsyncMock(return_value=self.rooms)):
            first = await handler.async_step_init({**self.options, "edit_room_mapping": True})
        initial = next(k for k in first["data_schema"].schema if str(k) == "Loxone: Loxone office")
        self.assertEqual(initial.description["suggested_value"], self.office.id)
        result = await handler.async_step_room_mapping({"Loxone: Loxone kitchen": "deleted-area"})
        self.assertEqual(result["type"], "form")
        cleared = next(k for k in result["data_schema"].schema if str(k) == "Loxone: Loxone office")
        self.assertNotIn("suggested_value", cleared.description or {})

    async def test_invalid_area_or_missing_room_stays_in_form(self):
        handler = self.new_flow()
        with patch.object(flow, "async_load_rooms", AsyncMock(return_value=self.rooms)):
            await handler.async_step_user({**self.options, "edit_room_mapping": True})
        for data in ({"Loxone: Loxone office": "deleted"}, {"unknown": self.office.id}):
            result = await handler.async_step_room_mapping(data)
            self.assertEqual(result["type"], "form")
            self.assertTrue(result["errors"])

    async def test_fetch_error_is_safe_and_can_be_skipped(self):
        handler = self.new_flow()
        with patch.object(flow, "async_load_rooms", AsyncMock(side_effect=TimeoutError("FAKE_SECRET"))):
            result = await handler.async_step_user({**self.options, "edit_room_mapping": True})
        self.assertEqual(result["errors"], {"base": "room_fetch_failed"})
        self.assertNotIn("FAKE_SECRET", str(result["errors"]))
        result = await handler.async_step_user({**self.options, "edit_room_mapping": False})
        self.assertEqual(result["type"], "create_entry")

    async def test_setup_saves_plain_host_from_browser_address(self):
        handler = self.new_flow()
        result = await handler.async_step_user({**self.options, "host": " http://192.0.2.10:8080/ "})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual((result["options"]["host"], result["options"]["port"]), ("192.0.2.10", 8080))

    def suggested(self, result):
        return {str(k): (k.description or {}).get("suggested_value") for k in result["data_schema"].schema}

    async def test_same_named_area_is_preselected_on_first_mapping(self):
        rooms = {"room-1": " existing OFFICE", "room-2": "Loxone kitchen"}
        handler = self.new_flow()
        with patch.object(flow, "async_load_rooms", AsyncMock(return_value=rooms)):
            result = await handler.async_step_user({**self.options, "edit_room_mapping": True})
        values = self.suggested(result)
        self.assertEqual(values["Loxone:  existing OFFICE"], self.office.id)
        self.assertIsNone(values["Loxone: Loxone kitchen"])
        # A preselection is only a suggestion: saving decides.
        result = await handler.async_step_room_mapping({"Loxone:  existing OFFICE": self.office.id})
        self.assertEqual(result["options"]["room_area_mapping"], {"room-1": self.office.id})
        self.assertEqual(result["options"]["room_area_unmapped"], ["room-2"])

    async def test_room_left_empty_is_not_preselected_again_but_new_room_is(self):
        rooms = {"room-1": "Existing office", "room-2": "Existing kitchen"}
        self.hass.config_entries.async_update_entry(self.entry, options={
            **self.options, "room_area_mapping": {}, "room_area_unmapped": ["room-1"]})
        handler = flow.LoxoneFlowHandler.async_get_options_flow(self.entry)
        handler.hass = self.hass
        with patch.object(flow, "async_load_rooms", AsyncMock(return_value=rooms)):
            result = await handler.async_step_init({**self.options, "edit_room_mapping": True})
        values = self.suggested(result)
        self.assertIsNone(values["Loxone: Existing office"])
        self.assertEqual(values["Loxone: Existing kitchen"], self.kitchen.id)

    async def test_mapping_saved_before_1_8_3_gets_no_name_preselection(self):
        # Without the list of rooms left empty, an empty field may be a deliberate choice.
        self.hass.config_entries.async_update_entry(self.entry, options={
            **self.options, "room_area_mapping": {"room-1": self.office.id}})
        handler = flow.LoxoneFlowHandler.async_get_options_flow(self.entry)
        handler.hass = self.hass
        with patch.object(flow, "async_load_rooms", AsyncMock(return_value={"room-1": "Loxone office", "room-2": "Existing kitchen"})):
            result = await handler.async_step_init({**self.options, "edit_room_mapping": True})
        values = self.suggested(result)
        self.assertEqual(values["Loxone: Loxone office"], self.office.id)
        self.assertIsNone(values["Loxone: Existing kitchen"])

    async def test_validation_retry_does_not_restore_cleared_name_match(self):
        handler = self.new_flow()
        with patch.object(flow, "async_load_rooms", AsyncMock(return_value={"room-1": "Existing office", "room-2": "Loxone kitchen"})):
            await handler.async_step_user({**self.options, "edit_room_mapping": True})
        result = await handler.async_step_room_mapping({"Loxone: Loxone kitchen": "deleted-area"})
        self.assertEqual(result["type"], "form")
        self.assertIsNone(self.suggested(result)["Loxone: Existing office"])

    async def test_actual_registries_persist_mapping_and_protect_user_edit(self):
        from types import SimpleNamespace as NS
        entry = NS(entry_id=self.entry.entry_id, options={"room_area_mapping": {"room-1": self.office.id}}, async_on_unload=lambda f: None)
        manager = AreaMapping(self.hass, entry, {"controls": {"control": {"room": "room-1"}}})
        await manager.start()
        devices, entities = dr.async_get(self.hass), er.async_get(self.hass)
        device = devices.async_get_or_create(config_entry_id=self.entry.entry_id, identifiers={("loxone", "device")})
        entity = entities.async_get_or_create("light", "loxone", "control", config_entry=self.entry, device_id=device.id)
        await manager.apply()
        self.assertEqual(devices.async_get(device.id).area_id, self.office.id)
        manager.close()
        reloaded = AreaMapping(self.hass, entry, {"controls": {"control": {"room": "room-1"}}})
        await reloaded.start()
        reloaded.mapping = {"room-1": self.kitchen.id}
        await reloaded.apply()
        self.assertEqual(devices.async_get(device.id).area_id, self.kitchen.id)
        devices.async_update_device(device.id, area_id=None)
        await reloaded.apply()
        self.assertIsNone(devices.async_get(device.id).area_id)
        reloaded.close()

    async def test_light_and_button_do_not_create_duplicate_original_area(self):
        from types import SimpleNamespace as NS
        from custom_components.loxone.lights.lightcontroller import LoxoneLightControllerV2
        from custom_components.loxone.button import LoxoneButton
        entry = NS(entry_id=self.entry.entry_id, options={"room_area_mapping": {"room-1": self.office.id}})
        manager = AreaMapping(self.hass, entry, {"controls": {"control": {"room": "room-1"}}})
        self.hass.data["loxone_area_mapping"] = {entry.entry_id: manager}
        for cls in (LoxoneLightControllerV2, LoxoneButton):
            entity = cls(uuidAction="control", name="Test", room="Loxone office", type="Pushbutton", states={}, async_add_devices=lambda *args: None)
            entity.hass = self.hass
            entity.platform = NS(config_entry=entry)
            self.assertIsNone(entity.device_info.get("suggested_area"))



BLOCK = "20fd118e-02ad-b{:03d}-ffffa13734b4be2f"
CONNECTOR = "20fd118e-02ad-d{:03d}-00ffa13734b4be2f"


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class RoomMappingWithParametersHATest(unittest.IsolatedAsyncioTestCase):
    """Whole entry setup on real registries: blocks 0-1 have a control, block 2 is pure logic."""

    async def asyncSetUp(self):
        from homeassistant.helpers import frame, label_registry as lr, restore_state
        from custom_components.loxone import helpers
        self.directory = tempfile.TemporaryDirectory(prefix="loxone_room_parameters_test_")
        self.hass = hass = HomeAssistant(self.directory.name)
        hass.config_entries = ConfigEntries(hass, {})
        await hass.config_entries.async_initialize()
        frame.async_setup(hass)
        dr.async_setup(hass)
        await asyncio.gather(ar.async_load(hass), dr.async_load(hass), er.async_load(hass), lr.async_load(hass))
        await restore_state.async_load(hass)
        helpers.device_registry.clear()
        self.living = ar.async_get(hass).async_create("My living room").id
        self.kitchen = ar.async_get(hass).async_create("Kitchen").id
        self.entry = ConfigEntry(version=4, minor_version=1, domain="loxone", title="Miniserver", data={}, options={
            "host": "127.0.0.1", "port": 80, "username": "u", "password": "p", "udp_port": 0,
            "auto_configure_udp": False, "auto_discovery": True}, source="user", unique_id=None,
            discovery_keys={}, subentries_data=[])
        hass.config_entries._entries[self.entry.entry_id] = self.entry
        self.platforms = []

    async def asyncTearDown(self):
        await self.unload()
        await self.hass.async_stop(force=True)
        self.directory.cleanup()

    async def load(self, area, parameters=True, program=True):
        """One setup of the entry with the Loxone room mapped to ``area``."""
        from datetime import timedelta
        import importlib
        import logging
        from types import SimpleNamespace as NS
        from homeassistant.helpers.entity_platform import EntityPlatform
        from custom_components import loxone
        from custom_components.loxone import topology
        hass, entry = self.hass, self.entry
        controls = {BLOCK.format(i): {
            "uuidAction": BLOCK.format(i), "name": f"Presence {i}", "type": "PresenceDetector", "room": "room-1",
            "cat": "", "states": {"active": f"20fd118e-02ad-c{i:03d}-0001a13734b4be2f"}} for i in range(2)}
        structure = {"msInfo": {"serialNr": "SER"}, "softwareVersion": [17, 3], "controls": controls,
                     "rooms": {"room-1": {"name": "Living"}}, "cats": {}}
        blocks = "".join(
            f'<C Type="AutoJalousie" V="178" U="{BLOCK.format(i)}" Title="Presence {i}">'
            + (f'<Co K="TimeEnd" Def="75" U="{CONNECTOR.format(i)}"/>' if parameters else "")
            + f'<IoData Visu="{"true" if i < 2 else "false"}" Pr="room-1"/></C>' for i in range(3))
        xml = ('<C Type="Document" U="18f7cbc0-0000-0000-ffffa13734b4be2f"><C Type="LoxLIVE" U="x" Title="MS"/>'
               f'<C Type="Program" U="p"><C Type="Page" U="pg">{blocks}</C></C></C>').encode()

        async def listen(callback):
            await asyncio.sleep(3600)
        api = NS(connection=None, is_connected=False, authentication_state="accepted",
                 start_listening=listen, close=AsyncMock())
        miniserver = NS(lox_config=NS(json=structure), serial="SER", listeners=[], miniserver_type=2,
                        async_signal_new_device=lambda kind: "new_" + str(kind))
        coordinator = NS(config_entry=entry, api=api, applied_options=dict(entry.options), miniserver=miniserver,
                         async_config_entry_first_refresh=AsyncMock(), async_cleanup=AsyncMock())

        async def forward(entry, names):
            async def one(name):
                platform = EntityPlatform(
                    hass=hass, logger=logging.getLogger(__name__), domain=str(name), platform_name="loxone",
                    platform=importlib.import_module(f"custom_components.loxone.{name}"),
                    scan_interval=timedelta(hours=1), entity_namespace=None)
                platform.async_load_translations = AsyncMock()
                self.platforms.append(platform)
                hass.data.setdefault("entity_platform", {}).setdefault("loxone", []).append(platform)
                await platform.async_setup_entry(entry)
            await asyncio.gather(*(one(name) for name in names))
        hass.config_entries.async_forward_entry_setups = forward
        hass.config_entries.async_update_entry(entry, options={**entry.options, "room_area_mapping": {"room-1": area}})
        with patch.object(loxone, "LoxoneCoordinator", lambda *a: coordinator), \
                patch.object(topology, "async_fetch_program", AsyncMock(return_value=xml if program else None)), \
                patch.object(topology, "async_fetch_values", AsyncMock(return_value={})), \
                patch("homeassistant.helpers.aiohttp_client.async_get_clientsession", lambda hass: None), \
                patch.object(loxone, "async_load_platform", AsyncMock()), \
                patch("custom_components.loxone.registry_cleanup.async_cleanup_registry", AsyncMock()):
            result = await loxone.async_setup_entry(hass, entry)
        self.assertTrue(result)
        await self.settle()

    async def settle(self):
        for _ in range(10):  # the mapping also runs after registry events
            await asyncio.sleep(0.01)

    async def unload(self):
        from custom_components.loxone import helpers
        from custom_components.loxone.ha_values import async_unload_values
        for platform in self.platforms:
            await platform.async_destroy()
        self.platforms = []
        coordinator = self.hass.data.get("loxone", {}).pop(self.entry.entry_id, None)
        if hasattr(coordinator, "_listening_task"):
            coordinator._listening_task.cancel()
        for hook in self.entry._on_unload or []:
            closing = hook()
            if asyncio.iscoroutine(closing):
                await closing
        self.entry._on_unload = None
        async_unload_values(self.hass, self.entry)
        helpers.release(self.entry.entry_id)

    def device(self, i):
        from custom_components.loxone.registry_compat import registry_entries
        return next((d for d in registry_entries(dr.async_get(self.hass).devices)
                     if ("loxone", BLOCK.format(i)) in d.identifiers), None)

    def areas(self):
        return [self.device(i).area_id if self.device(i) else None for i in range(3)]

    def own_areas(self):
        return {e.entity_id: e.area_id for e in er.async_entries_for_config_entry(
            er.async_get(self.hass), self.entry.entry_id) if e.area_id}

    def store(self):
        from homeassistant.helpers.storage import Store
        return Store(self.hass, 1, f"loxone.area_mapping.{self.entry.entry_id}")

    def entity(self, domain, unique_id):
        registry = er.async_get(self.hass)
        return registry.async_get(registry.async_get_entity_id(domain, "loxone", unique_id))

    async def test_room_can_be_mapped_to_another_area_after_the_update_added_parameters(self):
        await self.load(self.living, parameters=False)
        self.assertEqual(self.areas(), [self.living, self.living, None])
        await self.unload()
        await self.load(self.living)
        self.assertEqual(self.areas(), [self.living] * 3)
        await self.unload()
        await self.load(self.kitchen)
        self.assertEqual(self.areas(), [self.kitchen] * 3)
        self.assertEqual(self.own_areas(), {})
        self.assertEqual((await self.store().async_load())["overridden_entities"], [])

    async def test_new_installation_gets_its_areas_and_no_second_room_area(self):
        await self.load(self.living)
        self.assertEqual(self.areas(), [self.living] * 3)
        self.assertEqual({a.name for a in ar.async_get(self.hass).async_list_areas()}, {"My living room", "Kitchen"})

    async def test_mapping_change_works_while_the_program_download_fails(self):
        await self.load(self.living)
        await self.unload()
        await self.load(self.kitchen, program=False)
        self.assertEqual(self.areas()[:2], [self.kitchen] * 2)
        self.assertEqual(self.own_areas(), {})

    async def test_manual_device_area_survives_a_mapping_change(self):
        await self.load(self.living)
        bath = ar.async_get(self.hass).async_create("Bath").id
        dr.async_get(self.hass).async_update_device(self.device(0).id, area_id=bath)
        await self.settle()
        await self.unload()
        await self.load(self.kitchen)
        self.assertEqual(self.areas(), [bath, self.kitchen, self.kitchen])

    async def test_new_installation_damaged_by_1_8_5_heals(self):
        await self.load(self.living)
        await self.unload()
        # What 1.8.5 left: no area on control devices, a second area for logic blocks, false overrides.
        devices = dr.async_get(self.hass)
        second = ar.async_get(self.hass).async_create("Living").id
        for i, area in enumerate((None, None, second)):
            devices.async_update_device(self.device(i).id, area_id=area)
        await self.store().async_save({
            "devices": {}, "entities": {}, "overridden_devices": [],
            "overridden_entities": [self.entity("binary_sensor", BLOCK.format(i)).id for i in range(2)]})
        await self.load(self.living)
        self.assertEqual(self.areas(), [self.living] * 3)
        stored = await self.store().async_load()
        self.assertEqual((stored["overridden_devices"], stored["overridden_entities"]), ([], []))
        await self.unload()
        await self.load(self.kitchen)
        self.assertEqual(self.areas(), [self.kitchen] * 3)

    async def test_mapping_change_interrupted_in_1_8_5_heals(self):
        await self.load(self.living)
        await self.unload()
        # Setup stopped after moving one device: registry ahead of the store, the others in the old area.
        dr.async_get(self.hass).async_update_device(self.device(1).id, area_id=self.kitchen)
        await self.store().async_save({"devices": {self.device(i).id: self.living for i in range(2)}, "entities": {},
                                       "overridden_devices": [], "overridden_entities": []})
        await self.load(self.kitchen)
        self.assertEqual(self.areas()[:2], [self.kitchen] * 2)
        await self.unload()
        await self.load(self.living)
        self.assertEqual(self.areas()[:2], [self.living] * 2)

    async def test_refused_area_is_logged_once_and_setup_continues(self):
        registry = er.async_get(self.hass)
        await self.load(self.living)
        await self.unload()
        # A second room on the same device: areas go to the entities, and HA refuses the nameless one.
        update = dr.async_get(self.hass).async_update_device
        update(self.device(0).id, area_id=None)
        await self.store().async_save({"parameter_rooms": True})
        from custom_components.loxone import area_mapping
        original = area_mapping.room_index

        def two_rooms(config):
            return {**original(config), "other-room": "room-2"}
        other = registry.async_get_or_create("sensor", "loxone", "other-room", config_entry=self.entry,
                                             device_id=self.device(0).id, original_name="Other")
        with patch.object(area_mapping, "room_index", two_rooms), \
                self.assertLogs("custom_components.loxone.area_mapping", "WARNING") as logs:
            await self.load(self.living)
            registry.async_update_entity(other.entity_id, icon="mdi:door")
            await self.settle()
        self.assertEqual(len([r for r in logs.records if "binary_sensor" in r.getMessage()]), 1)
        self.assertEqual(self.areas()[1:], [self.living] * 2)
        self.assertEqual((await self.store().async_load())["overridden_entities"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
