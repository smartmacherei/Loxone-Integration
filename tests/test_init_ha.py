"""Entry lifecycle of the integration with the real HA runtime; skipped without HA.

Two Miniservers side by side, entry updates and program parsing. Uses a temporary HA
instance and registries, fake Miniserver connections; no network.
"""
import asyncio
import base64
import datetime
import importlib.util
import json
from pathlib import Path
import struct
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace as NS
from unittest import mock
from urllib.parse import unquote

HAS_HA = importlib.util.find_spec("homeassistant") is not None
if HAS_HA:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import aiohttp
    from aiohttp import web
    from Crypto.Cipher import AES, PKCS1_v1_5
    from Crypto.PublicKey import RSA
    from Crypto.Util import Padding
    from homeassistant import loader
    from homeassistant.core import CoreState, HomeAssistant
    from homeassistant.config_entries import ConfigEntry, ConfigEntries, ConfigEntryDisabler, ConfigEntryState
    from homeassistant.helpers import (area_registry as ar, category_registry as cr, device_registry as dr,
                                       entity, entity_registry as er, floor_registry as fr, frame,
                                       issue_registry as ir, label_registry as lr)
    from custom_components import loxone
    from custom_components.loxone import (area_mapping, block_parameters, coordinator as coordinator_module, helpers,
                                          lifecycle, registry_cleanup, topology, transport, udp_setup)
    from custom_components.loxone.const import SENDDOMAIN
    from custom_components.loxone.pyloxone_api import connection as lox
    from custom_components.loxone.pyloxone_api.exceptions import LoxoneConnectionError, LoxoneTokenError

A_UUID = "0f000000-0000-0001-ffffaaaaaaaaaaaa"
B_UUID = "0f000000-0000-0002-ffffbbbbbbbbbbbb"


def program(live, extension, uuid):
    return f'''<Root><C Type="LoxLIVE" U="{live}" Title="{live}">
      <C Type="LoxDigin" U="{live}-ext" Title="{extension}">
        <C Type="DigitalIn" U="{uuid}" Title="I1"><IoData Visu="false"/><Display Unit="&lt;v&gt;"/></C>
      </C></C></Root>'''.encode()


class Api:
    def __init__(self):
        self.sent, self.connection = [], None

    async def send_websocket_command(self, uuid, value):
        self.sent.append((uuid, value))

    async def send_secured__websocket_command(self, uuid, value, code):
        self.sent.append((uuid, value, code))

    async def close(self):
        pass


class Coordinator:
    def __init__(self, entry, controls):
        self.config_entry, self.api = entry, Api()
        self.miniserver = NS(lox_config=NS(json={"controls": controls}))
        self.applied_options = dict(entry.options)

    async def async_cleanup(self):
        pass


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class InitHATest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="loxone_init_test_")
        self.hass = HomeAssistant(self.directory.name)
        self.hass.config_entries = ConfigEntries(self.hass, {})
        await self.hass.config_entries.async_initialize()
        dr.async_setup(self.hass)
        await asyncio.gather(dr.async_load(self.hass), er.async_load(self.hass))
        self.entries = {}
        for name in ("a", "b"):
            options = {"host": f"ms-{name}.invalid", "port": 80, "username": "test", "password": "FAKE_SECRET",
                       "auto_discovery": True, "udp_port": 0, "udp_max_signals": 50}
            entry = ConfigEntry(version=4, minor_version=1, domain="loxone", title=name, data={},
                                options=options, source="user", unique_id=name, discovery_keys={},
                                subentries_data=[])
            self.hass.config_entries._entries[entry.entry_id] = entry
            self.entries[name] = entry

    async def asyncTearDown(self):
        for entry_id in list(self.hass.data.get("loxone", {})):
            await loxone.async_unload_entry(self.hass, self.hass.config_entries.async_get_entry(entry_id))
        await self.hass.async_stop(force=True)
        self.directory.cleanup()

    def load(self, name, controls):
        """What setup does for the commands of one Miniserver."""
        entry = self.entries[name]
        coordinator = Coordinator(entry, controls)
        self.hass.data.setdefault("loxone", {})[entry.entry_id] = coordinator
        loxone._async_setup_commands(self.hass)
        return coordinator

    async def test_token_write_does_not_reload_but_an_option_change_does(self):
        # HA stop writes the token into the entry data: that must not reload during shutdown.
        entry, reloads = self.entries["a"], []

        async def reload(entry_id):
            reloads.append(entry_id)
            return True
        self.hass.config_entries.async_reload = reload
        self.load("a", {})
        entry.add_update_listener(loxone.async_config_entry_updated)
        self.hass.config_entries.async_update_entry(
            entry, data={"token": "t", "hash_alg": "SHA256", "valid_until": 42})
        self.hass.config_entries.async_update_entry(entry, data={"token": "", "hash_alg": "", "valid_until": ""})
        await self.hass.async_block_till_done()
        self.assertEqual(reloads, [])
        self.hass.config_entries.async_update_entry(entry, options={**entry.options, "auto_discovery": False})
        await self.hass.async_block_till_done()
        self.assertEqual(reloads, [entry.entry_id])

    async def test_commands_go_only_to_the_miniserver_that_owns_the_uuid(self):
        a = self.load("a", {"uuid-a": {"uuidAction": "uuid-a", "subControls": {
            "uuid-a/sub": {"uuidAction": "uuid-a/sub"}}}})
        b = self.load("b", {"uuid-b": {"uuidAction": "uuid-b"}})
        await self.hass.services.async_call("loxone", "event_websocket_command",
                                            {"uuid": "uuid-a", "value": "on"}, blocking=True)
        entity = er.async_get(self.hass).async_get_or_create(
            "switch", "loxone", "uuid-b", config_entry=self.entries["b"])
        await self.hass.services.async_call("loxone", "event_secured_websocket_command",
                                            {"device": entity.entity_id, "value": "off", "code": "1234"}, blocking=True)
        self.hass.bus.async_fire(SENDDOMAIN, {"uuid": "uuid-b", "value": "pulse"})
        self.hass.bus.async_fire(SENDDOMAIN, {"uuid": "uuid-a/sub", "value": "off"})
        await self.hass.async_block_till_done()
        self.assertEqual(a.api.sent, [("uuid-a", "on"), ("uuid-a/sub", "off")])
        self.assertEqual(b.api.sent, [("uuid-b", "off", "1234"), ("uuid-b", "pulse")])

    async def test_unloading_one_miniserver_keeps_the_services_of_the_other(self):
        self.load("a", {"uuid-a": {"uuidAction": "uuid-a"}})
        b = self.load("b", {"uuid-b": {"uuidAction": "uuid-b"}})

        async def shade(call):
            pass
        self.hass.services.async_register("loxone", "quick_shade", shade)  # cover entity service
        self.assertTrue(await loxone.async_unload_entry(self.hass, self.entries["a"]))
        for service in ("event_websocket_command", "event_secured_websocket_command", "sync_areas", "reload",
                        "quick_shade"):
            self.assertTrue(self.hass.services.has_service("loxone", service), service)
        self.hass.bus.async_fire(SENDDOMAIN, {"uuid": "uuid-b", "value": "pulse"})
        await self.hass.async_block_till_done()
        self.assertEqual(b.api.sent, [("uuid-b", "pulse")])
        self.assertTrue(await loxone.async_unload_entry(self.hass, self.entries["b"]))
        # A reload unloads the last Miniserver too: scripts calling the services in that
        # window must not stop with "Action not found".
        for service in ("event_websocket_command", "quick_shade"):
            self.assertTrue(self.hass.services.has_service("loxone", service), service)
        self.hass.bus.async_fire(SENDDOMAIN, {"uuid": "uuid-b", "value": "pulse"})
        await self.hass.async_block_till_done()
        self.assertEqual(b.api.sent, [("uuid-b", "pulse")])

    async def test_services_exist_while_no_miniserver_is_loaded(self):
        # Registered with the integration, not with an entry: the reload after a program upload
        # removed them, and the demo scripts of the shop window stopped with "Action not found".
        await loxone.async_setup(self.hass, {})
        with self.assertLogs("custom_components.loxone", "WARNING"):
            await self.hass.services.async_call("loxone", "event_websocket_command",
                                                {"uuid": "uuid-a", "value": "on"}, blocking=True)

    async def topology(self, programs, names):
        values_for = {}

        async def fetch_program(session, host, port, username, password):
            await asyncio.sleep(0)
            return programs[host]

        async def fetch_values(session, host, port, username, password, uuids, *args, **kwargs):
            await asyncio.sleep(0)
            return {u: 1.0 for u in uuids}

        coordinators = []
        with mock.patch.object(topology, "async_fetch_program", fetch_program), \
                mock.patch.object(topology, "async_fetch_values", fetch_values), \
                mock.patch("homeassistant.helpers.aiohttp_client.async_get_clientsession", lambda hass: None):
            for name in names:
                coordinator = Coordinator(self.entries[name], {})
                self.hass.data.setdefault("loxone", {})[self.entries[name].entry_id] = coordinator
                coordinators.append(coordinator)
            await asyncio.gather(*(loxone._async_load_topology(
                self.hass, self.entries[name], coordinator, transport.SignalRouter(values_for.update))
                for name, coordinator in zip(names, coordinators)))
        return coordinators

    async def test_two_miniservers_starting_together_keep_their_initial_values(self):
        programs = {"ms-a.invalid": program("ms-a", "DI Flur", A_UUID),
                    "ms-b.invalid": program("ms-b", "DI Garage", B_UUID)}
        await self.topology(programs, ["a", "b"])
        self.assertEqual({A_UUID: 1.0, B_UUID: 1.0},
                         {u: helpers.initial_values.get(u) for u in (A_UUID, B_UUID)})
        self.assertEqual(helpers.device_map[A_UUID][1], "DI Flur")
        self.assertEqual(helpers.device_map[B_UUID][1], "DI Garage")
        self.assertEqual(helpers.get_or_create_device(A_UUID, "I1", "Terminal", "")["name"], "DI Flur")
        # Reload of A after renaming its extension in Loxone Config.
        self.assertTrue(await loxone.async_unload_entry(self.hass, self.entries["a"]))
        self.assertNotIn(A_UUID, helpers.initial_values)
        self.assertIn(B_UUID, helpers.initial_values)
        programs["ms-a.invalid"] = program("ms-a", "DI Eingang", A_UUID)
        await self.topology(programs, ["a"])
        self.assertEqual(helpers.get_or_create_device(A_UUID, "I1", "Terminal", "")["name"], "DI Eingang")

    async def test_program_is_parsed_off_the_event_loop(self):
        loop_thread, threads = threading.get_ident(), {}

        def probe(name, function):
            def run(*args, **kwargs):
                threads.setdefault(name, set()).add(threading.get_ident())
                return function(*args, **kwargs)
            return run
        with mock.patch.object(topology, "build_device_map", probe("devices", topology.build_device_map)), \
                mock.patch.object(topology, "enumerate_discoverable",
                                  probe("discovery", topology.enumerate_discoverable)), \
                mock.patch.object(transport, "_inventory", probe("loggers", transport._inventory)), \
                mock.patch.object(block_parameters, "without_structure_ids",
                                  probe("parameters", block_parameters.without_structure_ids)):
            await self.topology({"ms-a.invalid": program("ms-a", "DI Flur", A_UUID)}, ["a"])
        self.assertEqual(set(threads), {"devices", "discovery", "loggers", "parameters"})
        self.assertEqual({name: loop_thread in seen for name, seen in threads.items()},
                         dict.fromkeys(threads, False))

    async def test_area_sync_uses_the_device_for_entities_without_a_name_of_their_own(self):
        # HA 2026.11 refuses an area for them; the service stopped in the middle of the list.
        await ar.async_load(self.hass)
        areas, devices, entities = ar.async_get(self.hass), dr.async_get(self.hass), er.async_get(self.hass)
        kitchen, manual = areas.async_create("Kitchen").id, areas.async_create("Chosen by hand").id

        def add(uuid, name, area=None):
            device = devices.async_get_or_create(
                config_entry_id=self.entries["a"].entry_id, identifiers={("loxone", uuid)}, name="Lamp " + uuid)
            if area:
                devices.async_update_device(device.id, area_id=area)
            record = entities.async_get_or_create("light", "loxone", uuid, config_entry=self.entries["a"],
                                                  device_id=device.id, original_name=name)
            self.hass.states.async_set(record.entity_id, "on", {"room": "Kitchen"})
            return device.id, record.entity_id

        nameless, assigned = add("1", "Lamp 1"), add("2", "Lamp 2", manual)
        broken, named = add("3", "Lamp 3 Broken"), add("4", "Lamp 4 Spot")
        update = entities.async_update_entity

        def update_entity(entity_id, **kwargs):
            if entity_id == broken[1]:
                raise RuntimeError("registry")
            return update(entity_id, **kwargs)
        loxone._async_setup_commands(self.hass)
        with mock.patch.object(entities, "async_update_entity", update_entity), \
                self.assertLogs("custom_components.loxone", "WARNING") as logs:
            await self.hass.services.async_call("loxone", "sync_areas", {}, blocking=True)
        self.assertEqual([len(logs.output), broken[1] in logs.output[0]], [1, True])
        self.assertEqual([(devices.async_get(d).area_id, entities.async_get(e).area_id)
                          for d, e in (nameless, assigned, broken, named)],
                         [(kitchen, None), (manual, None), (None, None), (None, kitchen)])


class ListeningApi(Api):
    """Listens until the test ends the connection."""
    authentication_state, is_connected = "accepted", False

    def __init__(self):
        super().__init__()
        self.lost, self.closed = asyncio.get_running_loop().create_future(), False

    async def start_listening(self, callback):
        await self.lost

    async def close(self):
        self.closed = True

    def get_token_dict(self):
        return {}


class RealSetup(unittest.IsolatedAsyncioTestCase):
    """The real async_setup_entry, driven by HA's own config entries."""

    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="loxone_reload_test_", ignore_cleanup_errors=True)
        self.addCleanup(self.directory.cleanup)
        self.hass = hass = HomeAssistant(self.directory.name)
        hass.config_entries = ConfigEntries(hass, {})
        await hass.config_entries.async_initialize()
        entity.async_setup(hass)
        frame.async_setup(hass)
        loader.async_setup(hass)
        dr.async_setup(hass)
        for registry in (fr, lr, ar, cr, dr, er, ir):
            await registry.async_load(hass)
        hass.config.components.add("loxone")
        await loxone.async_setup(hass, {})
        hass.set_state(CoreState.running)

        async def no_topology(*args):
            return None, []
        self.patch(loxone, "_async_load_topology", no_topology)
        self.patch(loxone, "LOXONE_PLATFORMS", [])
        # On Windows paths HA does not recognise a custom integration and raises instead of ignoring.
        self.patch(frame, "report_usage", lambda *args, **kwargs: None)

    async def asyncTearDown(self):
        for entry in self.hass.config_entries.async_entries("loxone"):
            if entry.state is ConfigEntryState.LOADED:
                await self.hass.config_entries.async_unload(entry.entry_id)
        await self.hass.async_stop(force=True)

    def patch(self, *args):
        patcher = mock.patch.object(*args)
        patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, name, host="offline.invalid", port=80, username="test"):
        entry = ConfigEntry(version=4, minor_version=1, domain="loxone", title=name, data={}, source="user",
                            options={"host": host, "port": port, "username": username, "password": "FAKE_SECRET",
                                     "udp_port": 0, "auto_discovery": True},
                            unique_id=name, discovery_keys={}, subentries_data=[])
        self.hass.config_entries._entries[entry.entry_id] = entry
        return entry

    async def until(self, condition, timeout=8):
        async with asyncio.timeout(timeout):
            while not condition():
                await asyncio.sleep(0.02)


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class ReloadHATest(RealSetup):
    """What a lost connection does to the entries; fake connection."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.loads, self.apis, self.marks, self.gate, self.down = [], {}, [], {}, set()
        test = self

        async def refresh(coordinator):
            name = coordinator.config_entry.title
            test.loads.append(name)
            coordinator.api = test.apis[name] = ListeningApi()
            if name in test.gate:
                await test.gate[name].wait()
            if name in test.down:
                raise TimeoutError("probe")
            coordinator.miniserver = NS(lox_config=NS(json={"controls": {}, "msInfo": {}}), miniserver_type=2)
        self.patch(coordinator_module.LoxoneCoordinator, "async_config_entry_first_refresh", refresh)
        take = udp_setup.take_connection_reload

        def taken(hass, entry_id):
            self.marks.append((hass.config_entries.async_get_entry(entry_id).title, take(hass, entry_id)))
            return self.marks[-1][1]
        self.patch(udp_setup, "take_connection_reload", taken)

    async def setup_entry(self, entry):
        await self.hass.config_entries.async_setup(entry.entry_id)

    async def test_connection_loss_reloads_only_its_entry_while_another_is_in_setup(self):
        # The common unload failed for the entry in setup, and the other one stayed unloaded for good.
        a, b = self.add("a"), self.add("b")
        await self.setup_entry(b)
        self.gate["a"] = asyncio.Event()
        setup = asyncio.create_task(self.setup_entry(a))
        await self.until(lambda: "a" in self.apis)
        self.apis["b"].lost.set_exception(LoxoneConnectionError("lost"))
        await self.until(lambda: self.loads.count("b") == 2 and b.state is ConfigEntryState.LOADED)
        self.assertIs(a.state, ConfigEntryState.SETUP_IN_PROGRESS)
        self.gate["a"].set()
        await setup
        self.assertIs(a.state, ConfigEntryState.LOADED)
        self.assertEqual(self.loads, ["b", "a", "b"])
        self.assertEqual(self.marks, [("b", False), ("b", True), ("a", False)])
        self.assertFalse(self.apis["a"].closed or self.apis["b"].closed)

    async def test_connection_loss_during_the_own_setup_reloads_after_it(self):
        # The entry finished as loaded with a closed connection and no listener.
        entry, listening, finish = self.add("a"), asyncio.Event(), asyncio.Event()

        async def cleanup(*args):
            listening.set()
            await finish.wait()
        with mock.patch.object(registry_cleanup, "async_cleanup_registry", cleanup):
            setup = asyncio.create_task(self.setup_entry(entry))
            await listening.wait()
            first = self.apis["a"]
            first.lost.set_exception(LoxoneConnectionError("lost"))
            await asyncio.sleep(1.2)  # The delay of the reload ends within the setup.
            self.assertIs(entry.state, ConfigEntryState.SETUP_IN_PROGRESS)
            finish.set()
            await setup
            await self.until(lambda: len(self.loads) == 2 and entry.state is ConfigEntryState.LOADED)
        self.assertTrue(first.closed)
        self.assertFalse(self.apis["a"].closed)
        # The interrupted setup must not use up the mark of the reload.
        self.assertEqual(self.marks, [("a", False), ("a", True)])

    async def test_unreachable_miniserver_after_a_connection_loss_ends_in_the_retry_of_ha(self):
        entry = self.add("a")
        await self.setup_entry(entry)
        self.down.add("a")
        self.apis["a"].lost.set_exception(LoxoneConnectionError("lost"))
        await self.until(lambda: entry.state is ConfigEntryState.SETUP_RETRY)
        self.assertIsNotNone(entry._async_cancel_retry_setup)

    async def test_manual_reload_cancels_the_waiting_reload(self):
        entry = self.add("a")
        self.hass.data[lifecycle.LISTENER_FAILURES] = {entry.entry_id: 1}  # The next delay is 2 s.
        await self.setup_entry(entry)
        self.apis["a"].lost.set_exception(LoxoneTokenError())
        await self.until(lambda: self.apis["a"].closed)
        await self.hass.config_entries.async_reload(entry.entry_id)
        await asyncio.sleep(2.3)
        self.assertEqual(self.loads, ["a", "a"])
        # The client distribution can still be running: this load must not upload either.
        self.assertEqual(self.marks, [("a", False), ("a", True)])
        self.assertFalse(self.apis["a"].closed)

    async def test_manual_reload_while_the_miniserver_restarts_keeps_the_mark_for_the_retry(self):
        entry = self.add("a")
        await self.setup_entry(entry)
        self.down.add("a")
        self.apis["a"].lost.set_exception(LoxoneConnectionError("lost"))
        await self.until(lambda: self.apis["a"].closed)
        await self.hass.config_entries.async_reload(entry.entry_id)
        self.assertIs(entry.state, ConfigEntryState.SETUP_RETRY)
        self.down.clear()
        await self.hass.config_entries.async_reload(entry.entry_id)
        self.assertEqual(self.marks, [("a", False), ("a", True)])

    async def test_reload_service_continues_after_a_failure_and_skips_disabled_entries(self):
        a, b, disabled = self.add("a"), self.add("b"), self.add("disabled")
        disabled.disabled_by = ConfigEntryDisabler.USER
        await self.setup_entry(b)
        a._async_set_state(self.hass, ConfigEntryState.FAILED_UNLOAD, None)
        with self.assertLogs("custom_components.loxone", "ERROR"):
            await self.hass.services.async_call("loxone", "reload", blocking=True)
        self.assertEqual(self.loads, ["b", "b"])
        self.assertIs(b.state, ConfigEntryState.LOADED)
        self.assertIs(disabled.state, ConfigEntryState.NOT_LOADED)


class Miniserver:
    """Login, token refresh and WebSocket of a Miniserver on 127.0.0.1."""

    def __init__(self):
        self.key = RSA.generate(2048)
        self.accepted, self.open, self.most, self.commands, self.lifetimes = 0, 0, 0, [], []

    async def start(self):
        def reply(control, value):
            async def handler(request):
                return web.json_response({"LL": {"control": control, "value": value, "Code": "200"}})
            return handler

        async def structure(request):
            return web.json_response({"controls": {}, "msInfo": {"miniserverType": 2, "serialNr": "504F94000000"}})
        public = base64.b64encode(self.key.public_key().export_key("DER")).decode()
        app = web.Application()
        app.router.add_get("/jdev/cfg/apiKey", reply(
            "apiKey", "{'snr':'50:4F:94:00:00:00','version':'14.5.0.0','local':true}"))
        app.router.add_get("/data/LoxAPP3.json", structure)
        app.router.add_get("/jdev/sys/getPublicKey", reply(
            "getPublicKey", f"-----BEGIN CERTIFICATE-----{public}-----END CERTIFICATE-----"))
        app.router.add_get("/ws/rfc6455", self.websocket)
        self.runner = web.AppRunner(app, shutdown_timeout=1)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        return site._server.sockets[0].getsockname()[1]

    def decrypt(self, text, key, iv):
        text = Padding.unpad(AES.new(key, AES.MODE_CBC, iv).decrypt(base64.b64decode(unquote(text))), 16)
        text = text.rstrip(b"\0").decode()
        return text.split("/", 3)[3] if text.startswith("nextSalt") else text.split("/", 2)[2]

    async def websocket(self, request):
        socket = web.WebSocketResponse()
        await socket.prepare(request)
        self.accepted += 1
        self.open += 1
        self.most = max(self.most, self.open)

        async def reply(control, value, code=200):
            body = json.dumps({"LL": {"control": control, "value": value, "Code": str(code)}}).encode()
            await socket.send_bytes(struct.pack("<BBBBI", 3, 0, 0, 0, len(body)))
            await socket.send_bytes(body)
        try:
            async for message in socket:
                command = message.data
                if command.startswith("jdev/sys/keyexchange/"):
                    session = PKCS1_v1_5.new(self.key).decrypt(base64.b64decode(command.split("/", 3)[3]), None)
                    key, iv = (bytes.fromhex(part) for part in session.decode().split(":"))
                    await reply("jdev/sys/keyexchange", "ok")
                    continue
                if command.startswith("jdev/sys/enc/"):
                    command = self.decrypt(command.removeprefix("jdev/sys/enc/"), key, iv)
                self.commands.append(command)
                if "getkey2" in command:
                    await reply(command, {"key": "41" * 20, "salt": "SECRETSALT", "hashAlg": "SHA256"})
                elif "getjwt" in command:
                    now = (datetime.datetime.now() - datetime.datetime(2009, 1, 1)).total_seconds()
                    await reply(command, {"token": "SECRETJWT", "key": "", "unsecurePass": False,
                                          "validUntil": now + (self.lifetimes.pop(0) if self.lifetimes else 86400)})
                elif "refreshjwt" in command:
                    await reply(command, {}, 401)
                elif command.endswith("getkey"):
                    await reply(command, "%040x" % len(self.commands))
                elif command != "keepalive":
                    await reply(command, "1")
        finally:
            self.open -= 1
        return socket

    def count(self, text):
        return sum(text in command for command in self.commands)


@unittest.skipUnless(HAS_HA, "Run with the installed Home Assistant Python runtime")
class ConnectionHATest(RealSetup):
    """The real connection against a local Miniserver."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.miniserver, self.session = Miniserver(), aiohttp.ClientSession()
        self.entry = self.add("a", "127.0.0.1", await self.miniserver.start(), "SECRETUSER")
        self.patch(coordinator_module, "async_get_clientsession", lambda hass: self.session)

    async def asyncTearDown(self):
        await super().asyncTearDown()
        await self.session.close()
        await self.miniserver.runner.cleanup()

    async def test_every_load_uses_one_websocket_and_closes_it(self):
        # Each load left the socket of the setup open: two per loaded entry, one more per reload.
        for load in (1, 2, 3):
            self.assertTrue(await self.hass.config_entries.async_setup(self.entry.entry_id))
            await self.until(lambda: self.miniserver.count("enablebinstatusupdate") == load)
            self.assertEqual((self.miniserver.accepted, self.miniserver.open), (load, 1))
            await self.hass.config_entries.async_unload(self.entry.entry_id)
            await self.until(lambda: not self.miniserver.open)
        self.assertEqual(self.miniserver.most, 1)

    async def test_failed_setup_closes_the_websocket(self):
        async def broken(mapping):
            raise RuntimeError("storage")
        with mock.patch.object(area_mapping.AreaMapping, "start", broken):
            await self.hass.config_entries.async_setup(self.entry.entry_id)
        self.assertIs(self.entry.state, ConfigEntryState.SETUP_ERROR)
        self.assertEqual(self.miniserver.accepted, 1)
        await self.until(lambda: not self.miniserver.open)

    async def test_refused_token_refresh_logs_in_again_and_keeps_secrets_out_of_the_log(self):
        self.miniserver.lifetimes = [3]  # The first token is refreshed after one second.
        self.patch(lox, "DELAY_CHECK_TOKEN_REFRESH", 0)
        with self.assertLogs("custom_components.loxone", "DEBUG") as logs:
            await self.hass.config_entries.async_setup(self.entry.entry_id)
            await self.until(lambda: self.miniserver.count("enablebinstatusupdate"))
            api = self.hass.data["loxone"][self.entry.entry_id].api
            await api.send_secured__websocket_command("uuid", "on", "1234")
            await self.until(lambda: self.miniserver.count("enablebinstatusupdate") == 2)
            await asyncio.sleep(0.2)
        self.assertEqual((self.miniserver.count("refreshjwt"), self.miniserver.count("getjwt")), (1, 2))
        self.assertIs(self.entry.state, ConfigEntryState.LOADED)
        self.assertEqual(self.hass.data["loxone"][self.entry.entry_id].api.authentication_state, "accepted")
        self.assertEqual(self.miniserver.open, 1)
        text = "\n".join(logs.output)
        self.assertIn("Reply with code 200", text)
        self.assertNotIn("SECRET", text)
        for command in self.miniserver.commands:
            for part in command.split("/"):
                if len(part) == 64:  # HMAC-SHA256 of password or token
                    self.assertNotIn(part, text)
