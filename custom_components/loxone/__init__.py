"""
Component to create an interface to the Loxone Miniserver.

For more details about this component, please refer to the documentation at
https://github.com/JoDehli/PyLoxone
"""

import asyncio
import logging
import re
import sys
import traceback
from datetime import timedelta
from functools import cached_property

import homeassistant.components.group as group
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (CONF_HOST, CONF_PASSWORD, CONF_PORT,
                                 CONF_USERNAME, EVENT_COMPONENT_LOADED,
                                 EVENT_HOMEASSISTANT_STARTED,
                                 EVENT_HOMEASSISTANT_STOP, EntityCategory,
                                 Platform)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.discovery import async_load_platform
from homeassistant.helpers.dispatcher import (async_dispatcher_connect,
                                              async_dispatcher_send)
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.setup import async_setup_component

from .const import (ATTR_AREA_CREATE, ATTR_CODE, ATTR_COMMAND, ATTR_DEVICE,
                    ATTR_UUID, ATTR_VALUE, CONF_AUTO_DISCOVERY,
                    CONF_LIGHTCONTROLLER_SUBCONTROLS_GEN, CONF_UDP_GATEWAY_BETA, CONF_UDP_MAX_SIGNALS,
                    CONF_UDP_PORT, DEFAULT, DEFAULT_AUTO_DISCOVERY,
                    DEFAULT_PORT, DEFAULT_UDP_MAX_SIGNALS, DEFAULT_UDP_PORT,
                    DOMAIN, DOMAIN_DEVICES, ERROR_VALUE, LOXONE_PLATFORMS,
                    SECUREDSENDDOMAIN, SENDDOMAIN, SIGNAL_STATE_UPDATE, cfmt)
from .coordinator import LoxoneCoordinator
from .helpers import get_miniserver_type
from .host_option import normalize_host
from .miniserver import MiniServer, get_miniserver_from_hass
from .pyloxone_api.connection import LoxoneConnection
from .pyloxone_api.exceptions import (LoxoneConnectionClosedOk,
                                      LoxoneConnectionError, LoxoneException,
                                      LoxoneServiceUnAvailableError,
                                      LoxoneUnauthorisedError)

REQUIREMENTS = ["websockets", "pycryptodome", "numpy"]

_LOGGER = logging.getLogger(__name__)

# Taktung, in der auto-entdeckte Klemmen per HTTP nachgezogen werden. Sie sind
# dem WS-Push-Kanal des Miniservers unbekannt (kein Visu-Haekchen), waeren ohne
# das also fuer immer auf ihrem Startwert eingefroren. 30s ist der Kompromiss
# aus Aktualitaet und Last: eine Abfrage je Klemme und Intervall.
DISCOVERY_POLL_INTERVAL = timedelta(seconds=30)
# Hoechstens so viele HTTP-Abfragen je Zyklus, unabhaengig von der Klemmenzahl:
# grosse Anlagen (Gateway/Client) werden im Umlauf abgefragt, die Last je
# Miniserver bleibt gedeckelt. 200 je 30 s sind im Mittel unter 7 Anfragen/s.
DISCOVERY_POLL_BATCH = 200

CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Required(CONF_USERNAME): cv.string,
                vol.Required(CONF_PASSWORD): cv.string,
                vol.Required(CONF_HOST): cv.string,
                vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
                vol.Required(CONF_LIGHTCONTROLLER_SUBCONTROLS_GEN, default=False): bool,
            }
        ),
    },
    extra=vol.ALLOW_EXTRA,
)

_UNDEF: dict = {}

# TODO: get version and check for updates https://update.loxone.com/updatecheck.xml?serial=xxxxxxxxx


async def async_unload_entry(hass, config_entry):
    """Completely unloads the Loxone integration and closes all connections."""
    # Get the Miniserver instance from hass.data
    coordinator = None
    for co in getattr(hass.data.get(DOMAIN, {}), "values", lambda: [])():
        if (
            hasattr(co, "config_entry")
            and co.config_entry.entry_id == config_entry.entry_id
        ):
            coordinator = co
            break

    from .ha_values import async_unload_values
    async_unload_values(hass, config_entry)
    manager = hass.data.get(DOMAIN + "_udp_setup", {}).pop(config_entry.entry_id, None)
    if manager is not None:
        await manager.close()
    hass.data.get(DOMAIN + "_udp", {}).pop(config_entry.entry_id, None)
    hass.data.get(DOMAIN + "_udp_unavailable", {}).pop(config_entry.entry_id, None)

    # Connection close
    if coordinator is not None:
        try:
            await coordinator.async_cleanup()
        except Exception as e:
            _LOGGER.warning("Error closing connection: %s", e)

            # Cancel and await the stored listening task (if any)
        try:
            task = getattr(coordinator, "_listening_task", None)
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    _LOGGER.debug(f"Error waiting for listening task to finish: {e}")

            hass.data[DOMAIN].pop(config_entry.entry_id, None)
        except Exception as e:
            raise e

    from . import helpers as _lox_helpers
    _lox_helpers.release(config_entry.entry_id)

    # Unload
    unload_ok = await hass.config_entries.async_unload_platforms(
        config_entry, LOXONE_PLATFORMS
    )
    return unload_ok


async def async_setup(hass, config):
    """setup loxone"""
    from .connection_diagnostics import run_check
    from homeassistant.exceptions import HomeAssistantError

    async def check_connection(call):
        entry = hass.config_entries.async_get_entry(call.data["entry_id"])
        if entry is None or entry.domain != DOMAIN:
            raise HomeAssistantError("Select an existing Loxone integration entry")
        await run_check(hass, entry)

    hass.services.async_register(DOMAIN, "check_connection", check_connection,
        schema=vol.Schema({vol.Required("entry_id"): cv.string}))
    # Command services and listeners belong to the integration, not to an entry: a reload
    # (connection loss, program upload) must not leave scripts with "Action not found".
    _async_setup_commands(hass)
    if DOMAIN in config:
        hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN, context={"source": "import"}, data=config[DOMAIN]
            )
        )
    return True


async def async_migrate_entry(hass, config_entry):
    options = {**config_entry.options}
    version = config_entry.version
    if version == 1:
        options[CONF_LIGHTCONTROLLER_SUBCONTROLS_GEN] = True
        version = 2
    if version == 2:
        version = 3
    if version == 3:
        # 1.5.0: light moods stay available as light effects. The generated
        # scene entities are gone, so their registry records must not linger.
        for key in ("generate_scenes", "generate_scenes_delay"):
            options.pop(key, None)
        registry = er.async_get(hass)
        for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
            if entry.domain == "scene":
                registry.async_remove(entry.entity_id)
        version = 4
    if version != config_entry.version:
        hass.config_entries.async_update_entry(config_entry, options=options, version=version)
        _LOGGER.info("Migration to version %s successful", version)
    return True


async def async_set_options(hass, config_entry):
    options_in = {**config_entry.options}
    options = {
        CONF_HOST: options_in.pop(CONF_HOST, ""),
        CONF_PORT: options_in.pop(CONF_PORT, DEFAULT_PORT),
        CONF_USERNAME: options_in.pop(CONF_USERNAME, ""),
        CONF_PASSWORD: options_in.pop(CONF_PASSWORD, ""),
        CONF_LIGHTCONTROLLER_SUBCONTROLS_GEN: options_in.pop(
            CONF_LIGHTCONTROLLER_SUBCONTROLS_GEN, ""
        ),
        CONF_AUTO_DISCOVERY: options_in.pop(
            CONF_AUTO_DISCOVERY, DEFAULT_AUTO_DISCOVERY
        ),
        CONF_UDP_PORT: options_in.pop(CONF_UDP_PORT, DEFAULT_UDP_PORT),
        "auto_configure_udp": options_in.pop("auto_configure_udp", False),
        CONF_UDP_MAX_SIGNALS: options_in.pop(CONF_UDP_MAX_SIGNALS, DEFAULT_UDP_MAX_SIGNALS),
        CONF_UDP_GATEWAY_BETA: options_in.pop(CONF_UDP_GATEWAY_BETA, False),
    }
    hass.config_entries.async_update_entry(
        config_entry, data=config_entry.data, options=options
    )


async def async_config_entry_updated(hass, entry) -> None:
    """Handle signals of config entry being updated.

    Causes for this is either discovery updating host address or config entry
    options changing.

    Die Optionen werden ausschliesslich in async_setup_entry gelesen. Ohne
    Reload bliebe eine Aenderung im Options-Dialog daher wirkungslos, bis
    jemand HA neu startet - am deutlichsten beim Abschalten von
    CONF_AUTO_DISCOVERY, das sichtbar "nichts tut".

    Nur Optionen loesen den Reload aus: den Token in ``data`` schreiben der HA-Stopp und der
    Token-Fehler. Ein Reload daraus lief mitten im Shutdown bzw. als zweiter, unmarkierter Reload.
    """
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if coordinator is not None and coordinator.applied_options == dict(entry.options):
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def create_group_for_loxone_entities(hass, entities, name, object_id):
    try:
        await group.Group.async_create_group(
            hass,
            name,
            created_by_service=False,
            entity_ids=entities,
            icon=None,
            mode=None,
            object_id=object_id,
            order=None,
        )
    except HomeAssistantError as err:
        await group.Group.async_create_group(
            hass,
            name,
            created_by_service=True,
            entity_ids=entities,
            icon=None,
            mode=None,
            object_id=object_id,
            order=None,
        )
        _LOGGER.error("Can't create group '%s' with error: %s", name, err)
    except Exception as e:
        _LOGGER.error(
            "Can't create group '%s'. Try to make at least one group manually. ("
            "https://www.home-assistant.io/integrations/group/)",
            e,
        )


async def _async_setup_block_parameters(hass, config_entry, program, loxconfig):
    """Block parameters as diagnostic entities, refreshed daily over HTTP.

    Separate from the terminal values on purpose: no UDP logger, no polling,
    not counted against udp_max_signals. Best effort, never blocks setup.
    """
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from .block_parameters import (REFRESH_HOURS, enumerate_parameters, parameter_values,
                                   without_structure_ids)
    from .param_number import SIGNAL_PARAMETERS
    from .topology import async_fetch_program

    store = hass.data.setdefault(DOMAIN + "_parameters", {})
    try:
        params = await hass.async_add_executor_job(enumerate_parameters, program)
        # json.dumps of LoxAPP3 plus a regex: not in the event loop either.
        store[config_entry.entry_id] = await hass.async_add_executor_job(without_structure_ids, params, loxconfig)
    except Exception as err:  # noqa: BLE001 - optional feature
        _LOGGER.warning("Loxone-Bausteinparameter nicht lesbar: %s", err)
        return
    config_entry.async_on_unload(lambda: store.pop(config_entry.entry_id, None) and None)
    _LOGGER.info("Loxone-Bausteinparameter: %s", len(store[config_entry.entry_id]))

    async def _refresh(_now):
        options = config_entry.options
        fresh = await async_fetch_program(
            async_get_clientsession(hass), options.get(CONF_HOST), options.get(CONF_PORT),
            options.get(CONF_USERNAME), options.get(CONF_PASSWORD))
        if fresh:
            async_dispatcher_send(hass, SIGNAL_PARAMETERS.format(config_entry.entry_id),
                                  await hass.async_add_executor_job(parameter_values, fresh))

    config_entry.async_on_unload(
        async_track_time_interval(hass, _refresh, timedelta(hours=REFRESH_HOURS)))


async def _async_load_topology(hass, config_entry, coordinator, _router):
    """Program download, device grouping and auto-discovery; returns (program, Miniservers).

    Every XML parse runs in the executor: a large program blocks the event loop for seconds.
    device_map and initial_values are merged, never rebound: two Miniservers set up at once.
    """
    _program = None
    _servers = []
    # Physische Geraete-Topologie aus dem Miniserver-Programm laden, damit die
    # Entities nach echtem Loxone-Geraet (TreeDevice) gruppiert werden statt je
    # Control ein eigenes HA-Geraet zu erzeugen. Best-effort: bei Fehlern bleibt
    # das bisherige Verhalten (Fallback in helpers.get_or_create_device).
    try:
        from homeassistant.helpers.aiohttp_client import async_get_clientsession

        from . import helpers as _lox_helpers
        from .topology import (async_fetch_program, async_fetch_values,
                               build_device_map, client_hosts,
                               enumerate_discoverable, interleave_by_miniserver,
                               miniservers, pollable_terminals, terminal_owner)

        _program = await async_fetch_program(
            async_get_clientsession(hass),
            config_entry.options.get(CONF_HOST),
            config_entry.options.get(CONF_PORT),
            config_entry.options.get(CONF_USERNAME),
            config_entry.options.get(CONF_PASSWORD),
        )
        if _program:
            _udp_port = int(config_entry.options.get(CONF_UDP_PORT, DEFAULT_UDP_PORT))
            await hass.async_add_executor_job(_router.configure, _program, _udp_port)
            # Gateway/Client: the full project lists every Miniserver. Client
            # terminals are polled at the client itself; the gateway only knows
            # foreign terminals its own program uses.
            _servers = await hass.async_add_executor_job(miniservers, _program)
            hass.data.setdefault(DOMAIN + "_topology", {})[config_entry.entry_id] = {
                "miniservers": [{k: m[k] for k in ("name", "role", "index", "host", "port")} for m in _servers],
                "client_terminals": 0,
            }
            def _remove_topology():
                # No return value: HA runs a truthy hook result as a coroutine.
                hass.data.get(DOMAIN + "_topology", {}).pop(config_entry.entry_id, None)

            config_entry.async_on_unload(_remove_topology)
            if len(_servers) > 1:
                _LOGGER.info("Loxone Gateway/Client: %s Miniserver im Projekt (%s)", len(_servers),
                             ", ".join(f"{m['name']} [{m['role']}]" for m in _servers))
            _devices = await hass.async_add_executor_job(build_device_map, _program)
            _lox_helpers.publish(config_entry.entry_id, _lox_helpers.device_map, _devices)
            await _async_setup_block_parameters(
                hass, config_entry, _program, coordinator.miniserver.lox_config.json)
            _LOGGER.info(
                "Loxone-Topologie: %s Entities auf %s physische Geraete gemappt",
                len(_devices),
                len({v[0] for v in _devices.values()}),
            )
            # Auto-Discovery: physische Klemmen OHNE Visu-Haekchen aus dem
            # Programm als Entities ergaenzen (gruppiert ueber die device_map).
            try:
                # Abschaltbar, weil grosse Kundenprojekte sonst hunderte
                # ungewollte Entities erzeugen. Die Geraete-Gruppierung oben
                # (device_map) bleibt davon unberuehrt - abgeschaltet wird nur
                # das Anlegen zusaetzlicher Entities.
                _auto_disc = config_entry.options.get(
                    CONF_AUTO_DISCOVERY, DEFAULT_AUTO_DISCOVERY
                )
                if not _auto_disc:
                    _LOGGER.info(
                        "Loxone Auto-Discovery ist per Option deaktiviert - es "
                        "entstehen nur Entities fuer Bausteine mit Visu-Haekchen"
                    )
                _loxconfig = coordinator.miniserver.lox_config.json
                if (
                    _auto_disc
                    and isinstance(_loxconfig, dict)
                    and isinstance(_loxconfig.get("controls"), dict)
                ):
                    # device_map durchreichen: sie ist oben schon gebaut,
                    # sonst parst enumerate_discoverable das Programm-XML
                    # ein zweites Mal.
                    _new = await hass.async_add_executor_job(
                        enumerate_discoverable, _program, _loxconfig, _devices
                    )
                    # Gateway/Client beta: rotate through the Miniservers so the
                    # limit below cannot starve the clients.
                    if config_entry.options.get(CONF_UDP_GATEWAY_BETA) and len(_servers) > 1:
                        _new = interleave_by_miniserver(
                            _new, await hass.async_add_executor_job(terminal_owner, _program))
                    # One limit for entities, polling and UDP loggers: program
                    # order is stable, so UdpSetup.select picks the same subset.
                    _limit = int(config_entry.options.get(CONF_UDP_MAX_SIGNALS) or DEFAULT_UDP_MAX_SIGNALS)
                    if len(_new) > _limit:
                        _LOGGER.warning(
                            "Loxone Auto-Discovery: %s Klemmen gefunden, Grenze %s; nur die ersten %s "
                            "werden angelegt (Option udp_max_signals erhoehen, falls gewuenscht)",
                            len(_new), _limit, _limit)
                        _new = _new[:_limit]
                    await hass.async_add_executor_job(
                        _router.configure, _program, _udp_port, _loxconfig, [_u for _u, _c in _new])
                    for _u, _ctrl in _new:
                        _loxconfig["controls"][_u] = _ctrl
                    _LOGGER.info(
                        "Loxone Auto-Discovery: %s zusaetzliche physische Klemmen "
                        "injiziert",
                        len(_new),
                    )
                    # Initialwerte per HTTP holen (WS pusht Konfig-Analogwerte nicht)
                    if _new:
                        _raw_uuids = {_u for _u, _c in _new if _c.get("auto_raw")}
                        # Disabled entities cost the Miniserver nothing: neither
                        # the ones a user switched off nor the diagnostics that
                        # start disabled. Re-read each cycle so changes apply live.
                        _default_off = {_u for _u, _c in _new if _c.get("auto_enabled_default") is False}
                        # Battery and device internals are read every few hours and
                        # never expire; unknown formats keep the normal rate.
                        _router.slow = {_u.lower() for _u, _c in _new
                                        if _c.get("auto_diagnostic") and not _c.get("auto_raw")}
                        _registry = er.async_get(hass)

                        def _pollable(uuids):
                            known = {e.unique_id: e.disabled_by for e in
                                     er.async_entries_for_config_entry(_registry, config_entry.entry_id)}
                            return pollable_terminals(uuids, known, _default_off)
                        _hosts = await hass.async_add_executor_job(
                            client_hosts, _program, [_u for _u, _c in _new])
                        hass.data[DOMAIN + "_topology"][config_entry.entry_id]["client_terminals"] = len(_hosts)
                        if _hosts:
                            _LOGGER.info("Loxone Gateway/Client: %s Klemmen werden direkt am Client abgefragt", len(_hosts))
                        _values = await async_fetch_values(
                            async_get_clientsession(hass),
                            config_entry.options.get(CONF_HOST),
                            config_entry.options.get(CONF_PORT),
                            config_entry.options.get(CONF_USERNAME),
                            config_entry.options.get(CONF_PASSWORD),
                            _pollable([_u for _u, _c in _new]),
                            _raw_uuids,
                            http_scales=_router.http_scales,
                            hosts=_hosts,
                        )
                        _lox_helpers.publish(config_entry.entry_id, _lox_helpers.initial_values, _values)
                        _LOGGER.info(
                            "Loxone Auto-Discovery: %s Initialwerte via HTTP geholt",
                            len(_values),
                        )
                        _router.seed(_values)

                        # Initial/fallback snapshots and periodic verification share
                        # one bounded poll task. A healthy heartbeat permits longer
                        # intervals without interpreting a quiet value as failure.
                        _poll_uuids = [_u for _u, _c in _new]
                        _session = async_get_clientsession(hass)
                        _opts = config_entry.options
                        # Rotation period in seconds; a value waiting for its turn
                        # must not expire as unavailable.
                        _cycles = -(-len(_poll_uuids) // DISCOVERY_POLL_BATCH)
                        _period = _cycles * DISCOVERY_POLL_INTERVAL.total_seconds()
                        _max_age = max(90, 3 * _period)

                        async def _poll_discovered(_now, _uuids=_poll_uuids):
                            if _poll_discovered.running or _poll_discovered.closed:
                                return
                            _poll_discovered.running = True
                            _connection = getattr(coordinator.api, "connection", None)
                            _router.websocket_state(getattr(getattr(_connection, "state", None), "name", "") == "OPEN")
                            snapshot = dict(_router.revision)
                            active = _pollable(_uuids)
                            try:
                                values = await async_fetch_values(
                                    _session, _opts.get(CONF_HOST), _opts.get(CONF_PORT),
                                    _opts.get(CONF_USERNAME), _opts.get(CONF_PASSWORD),
                                    _router.due(active, DISCOVERY_POLL_BATCH), _raw_uuids, _router.attempted, _router.http_scales,
                                    hosts=_hosts,
                                )
                                if not _poll_discovered.closed:
                                    _router.receive("poll", values, snapshot)
                                    _router.expire(active, max_age=_max_age)
                            finally:
                                _poll_discovered.running = False
                        _poll_discovered.running = False
                        _poll_discovered.closed = False
                        config_entry.async_on_unload(lambda: setattr(_poll_discovered, "closed", True))

                        config_entry.async_on_unload(
                            async_track_time_interval(
                                hass, _poll_discovered, DISCOVERY_POLL_INTERVAL
                            )
                        )
                        _LOGGER.info(
                            "Loxone Auto-Discovery: %s Klemmen werden per HTTP nachgezogen "
                            "(%s davon als Diagnose deaktiviert angelegt, deaktivierte werden nicht "
                            "abgefragt), hoechstens %s je %ss, jede Klemme etwa alle %ss",
                            len(_poll_uuids), len(_default_off), DISCOVERY_POLL_BATCH,
                            DISCOVERY_POLL_INTERVAL.total_seconds(), _period,
                        )

            except Exception as _e:  # noqa: BLE001
                _LOGGER.warning("Loxone Auto-Discovery uebersprungen: %s", _e)
    except Exception as err:  # noqa: BLE001 - Gruppierung ist optional
        _LOGGER.warning(
            "Loxone-Geraete-Topologie nicht ladbar (Fallback aktiv): %s", err
        )
    return _program, _servers


COMMANDS = DOMAIN + "_commands"


def _owns(config, uuid):
    for key, control in (config or {}).get("controls", {}).items():
        if uuid in (key.lower(), str(control.get("uuidAction", "")).lower()):
            return True
        for sub_key, sub in (control.get("subControls") or {}).items():
            if uuid in (sub_key.lower(), str(sub.get("uuidAction", "")).lower()):
                return True
    return False


def _command_coordinators(hass, uuid):
    """The Miniserver whose structure has ``uuid``; every one if none has it (UUIDs are unique)."""
    coordinators = list(hass.data.get(DOMAIN, {}).values())
    if len(coordinators) > 1:
        key = str(uuid).lower()
        owners = [c for c in coordinators if _owns(c.miniserver.lox_config.json, key)]
        if owners:
            return owners
    return coordinators


def _call_target(hass, data):
    """uuid and coordinators of a service call: the entity's own Miniserver, else the uuid's owner."""
    if data.get(ATTR_DEVICE) is None:
        entity_uuid = data.get(ATTR_UUID, DEFAULT)
        coordinators = _command_coordinators(hass, entity_uuid)
    else:
        entity = er.async_get(hass).async_get(data.get(ATTR_DEVICE))
        entity_uuid = entity.unique_id
        coordinator = hass.data.get(DOMAIN, {}).get(entity.config_entry_id)
        coordinators = [coordinator] if coordinator else _command_coordinators(hass, entity_uuid)
    if not coordinators:
        # While an entry reloads no Miniserver is connected; a script keeps running.
        _LOGGER.warning("Loxone: no Miniserver connected, command for %s not sent", entity_uuid)
    return entity_uuid, coordinators


def _assign_area(hass, entity_id, area_id):
    """Set the area of an entity, or of its device if HA allows the entity none of its own."""
    entities, devices = er.async_get(hass), dr.async_get(hass)
    try:
        entities.async_update_entity(entity_id, area_id=area_id)
    except ValueError:
        # Since HA 2026.11 an entity without a name of its own follows its device.
        entity = entities.async_get(entity_id)
        device = entity.device_id and devices.async_get(entity.device_id)
        if not device:
            raise
        owners = {device.config_entry_id} if hasattr(device, "config_entry_id") else set(device.config_entries)
        if device.area_id is None and owners == {entity.config_entry_id}:
            devices.async_update_device(device.id, area_id=area_id)


def _async_setup_commands(hass):
    """Command services and listeners exist once for all Miniservers, for the whole HA run.

    Registered per entry, the last entry's closures served every service call and every
    entity command went to every Miniserver; removed with the last entry, a reload left
    scripts with "Action not found".
    """
    if COMMANDS in hass.data:
        return

    async def handle_websocket_command(call):
        """Handle websocket command services."""
        value = call.data.get(ATTR_VALUE, DEFAULT)
        entity_uuid, coordinators = _call_target(hass, call.data)
        for coordinator in coordinators:
            await coordinator.api.send_websocket_command(entity_uuid, value)

    async def handle_secured_websocket_command(call):
        """Handle websocket command services."""
        value = call.data.get(ATTR_VALUE, DEFAULT)
        code = call.data.get(ATTR_CODE, DEFAULT)
        entity_uuid, coordinators = _call_target(hass, call.data)
        for coordinator in coordinators:
            await coordinator.api.send_secured__websocket_command(entity_uuid, value, code)

    async def sync_areas_with_loxone(data={}):
        create_areas = data.get(ATTR_AREA_CREATE, DEFAULT)
        if create_areas not in [True, False]:
            create_areas = False
        lox_items = []
        er_registry = er.async_get(hass)
        ar_registry = ar.async_get(hass)
        for id, entry in er_registry.entities.items():
            if entry.platform == DOMAIN:
                mapper = hass.data.get(DOMAIN + "_area_mapping", {}).get(entry.config_entry_id)
                if mapper and mapper.is_mapped(entry.unique_id):
                    continue  # Explicit UUID mapping takes precedence over legacy name sync.
                state = hass.states.get(entry.entity_id)
                if hasattr(state, "attributes") and "room" in state.attributes:
                    area = ar_registry.async_get_area_by_name(state.attributes["room"])
                    if area is None and create_areas:
                        area = ar_registry.async_get_or_create(state.attributes["room"])
                    if area and entry.area_id is None:
                        lox_items.append((entry.entity_id, area.id))

        for entity_id, area_id in lox_items:
            try:
                _assign_area(hass, entity_id, area_id)
            except Exception as err:  # noqa: BLE001 - one entity must not stop the others
                _LOGGER.warning("Loxone: area of %s not set: %s", entity_id, err)

    async def handle_sync_areas_with_loxone(call):
        await sync_areas_with_loxone(call.data)

    async def handle_reload(call):
        """Handle the service call to reload the integration."""
        _LOGGER.info("Reloading Loxone integration via service call")
        entries = hass.config_entries.async_entries(DOMAIN, include_disabled=False)
        # Each on its own: async_reload waits for a setup in progress, and a failure of
        # one entry must not leave another one unloaded.
        results = await asyncio.gather(
            *(hass.config_entries.async_reload(entry.entry_id) for entry in entries),
            return_exceptions=True,
        )
        for entry, result in zip(entries, results):
            if isinstance(result, BaseException):
                _LOGGER.error("Loxone entry %s could not be reloaded: %s", entry.title, result)
        _LOGGER.info("Loxone integration reload complete")

    async def loxone_send(event):
        """Listen for change Events from Loxone Components"""
        try:
            if not isinstance(event.data, dict):
                return
            value = event.data.get(ATTR_VALUE, DEFAULT)
            device_uuid = event.data.get(ATTR_UUID, DEFAULT)
            if value is None:
                value = DEFAULT
            if device_uuid is None:
                device_uuid = DEFAULT
            for coordinator in _command_coordinators(hass, device_uuid):
                if event.event_type == SENDDOMAIN:
                    await coordinator.api.send_websocket_command(device_uuid, value)
                elif event.event_type == SECUREDSENDDOMAIN:
                    code = event.data.get(ATTR_CODE, DEFAULT)
                    await coordinator.api.send_secured__websocket_command(
                        device_uuid, value, DEFAULT if code is None else code
                    )

        except Exception as e:
            _LOGGER.error(e)

    hass.services.async_register(
        DOMAIN, "event_websocket_command", handle_websocket_command
    )

    hass.services.async_register(
        DOMAIN, "event_secured_websocket_command", handle_secured_websocket_command
    )
    hass.services.async_register(DOMAIN, "sync_areas", handle_sync_areas_with_loxone)
    hass.services.async_register(DOMAIN, "reload", handle_reload)
    hass.data[COMMANDS] = [
        hass.bus.async_listen(SENDDOMAIN, loxone_send),
        hass.bus.async_listen(SECUREDSENDDOMAIN, loxone_send),
    ]


async def async_setup_entry(hass, config_entry):
    from .startup_trace import tracked_setup
    return await tracked_setup(hass, config_entry, _async_setup_entry)


async def _async_setup_entry(hass, config_entry):
    from .startup_trace import advance
    if DOMAIN not in hass.data:
        hass.data[DOMAIN] = {}

    # A brand-new installation has no registry entries yet; an update of an existing one does.
    from homeassistant.helpers import entity_registry as _er
    # The first verdict stays until setup succeeds, so a retried setup does not lose it.
    hass.data.setdefault(DOMAIN + "_fresh", {}).setdefault(
        config_entry.entry_id,
        not _er.async_entries_for_config_entry(_er.async_get(hass), config_entry.entry_id))

    if not config_entry.options:
        await async_set_options(hass, config_entry)
    # 1.5.0 dropped the vendor suffix from the integration name. Runs before the
    # update listener is registered, so it does not trigger a reload.
    if config_entry.title == "Loxone (smartmacherei)":
        hass.config_entries.async_update_entry(config_entry, title="Loxone")
    # 1.8.3: entries saved with a browser address ("http://host/") get the plain
    # host. Like the title fix, this runs before the update listener: no reload.
    stored = (config_entry.options.get(CONF_HOST, ""), config_entry.options.get(CONF_PORT, DEFAULT_PORT))
    host_port = normalize_host(*stored)
    if host_port != (stored[0], int(stored[1])):
        hass.config_entries.async_update_entry(config_entry, options={
            **config_entry.options, CONF_HOST: host_port[0], CONF_PORT: host_port[1]})

    coordinator = LoxoneCoordinator(hass, config_entry)
    host = config_entry.options.get(CONF_HOST)

    _LOGGER.info(
        "Setting up Loxone integration for Miniserver at %s:%s",
        host,
        config_entry.options.get(CONF_PORT),
    )

    try:
        await coordinator.async_config_entry_first_refresh()
    except LoxoneServiceUnAvailableError as err:
        _LOGGER.warning(
            "Loxone Miniserver at %s is unavailable (service restarting?). Will retry automatically",
            host,
        )
        raise ConfigEntryNotReady from err
    except LoxoneUnauthorisedError:
        _LOGGER.error(
            "Could not connect to Loxone Miniserver. Unauthorised. Please check username and password."
        )
        return False
    except OSError as err:
        await coordinator.api.close()
        _LOGGER.warning(
            "Network error connecting to Loxone Miniserver at %s: %s. Will retry automatically",
            host,
            err,
        )
        raise ConfigEntryNotReady from err
    except (
        LoxoneConnectionError,
        LoxoneConnectionClosedOk,
        TimeoutError,
        ConnectionError,
    ) as err:
        await coordinator.api.close()
        _LOGGER.warning(
            "Could not connect to Loxone Miniserver at %s: %s. Will retry automatically",
            host,
            err,
        )
        raise ConfigEntryNotReady from err
    except Exception as err:
        await coordinator.api.close()
        _LOGGER.warning(
            "Unexpected error connecting to Loxone Miniserver at %s: %s. Will retry automatically",
            host,
            err,
        )
        raise ConfigEntryNotReady from err

    _LOGGER.info(
        "Successfully connected to Loxone Miniserver at %s",
        host,
    )

    hass.data.setdefault(DOMAIN, {})[config_entry.entry_id] = coordinator
    # A setup that fails from here on does not run async_unload_entry.
    config_entry.async_on_unload(coordinator.api.close)

    # Optionsaenderungen wirken sonst erst nach einem HA-Neustart, weil die
    # Optionen nur hier gelesen werden. Bewusst NACH async_set_options
    # registriert: das schreibt beim allerersten Setup selbst am Eintrag und
    # wuerde sonst einen Reload direkt im Setup ausloesen.
    config_entry.async_on_unload(
        config_entry.add_update_listener(async_config_entry_updated)
    )

    advance(hass, config_entry, "topology_discovery")
    from .transport import SignalRouter, StateUpdate
    # Dispatcher instead of a bus event: the recorder would otherwise store
    # every Loxone value (and warn about oversized snapshots).
    _router = SignalRouter(lambda values: async_dispatcher_send(
        hass, SIGNAL_STATE_UPDATE, StateUpdate(values)))
    hass.data.setdefault(DOMAIN + "_transport", {})[config_entry.entry_id] = _router
    def _remove_transport():
        hass.data.get(DOMAIN + "_transport", {}).pop(config_entry.entry_id, None)

    config_entry.async_on_unload(_remove_transport)

    _program, _servers = await _async_load_topology(hass, config_entry, coordinator, _router)

    # Bind UDP before allowing any program modification. Even a program with no
    # discoverable terminals is monitored so a later Config upload is detected.
    _udp_ready = False
    _udp_port = int(config_entry.options.get(CONF_UDP_PORT, DEFAULT_UDP_PORT) or 0)
    _udp_wanted = bool(_udp_port and config_entry.options.get(CONF_AUTO_DISCOVERY, DEFAULT_AUTO_DISCOVERY))
    if _udp_wanted:
        from .udp_push import async_start_udp_push
        try:
            _udp_transport, _udp_proto = await async_start_udp_push(
                hass.loop, _udp_port, lambda values: _router.receive("udp", values),
                known=list(coordinator.miniserver.lox_config.json.get("controls", {})) + list(_router.udp_signals),
                # Every Miniserver of a Gateway/Client system sends from its own address.
                source_host=[config_entry.options.get(CONF_HOST)]
                + [m["host"] for m in _servers if m["role"] != "single" and m["host"]],
                dedupe=False,
            )
        except OSError as err:
            # Port in use, or no Miniserver address resolves (udp_push); err names which.
            _LOGGER.warning("Loxone UDP receiver on port %s not started (%s); automatic program changes disabled",
                            _udp_port, err)
        else:
            config_entry.async_on_unload(_udp_transport.close)
            hass.data.setdefault(DOMAIN + "_udp", {})[config_entry.entry_id] = _udp_proto
            _udp_ready = True

    setup_tasks = []
    advance(hass, config_entry, "area_mapping")
    from .area_mapping import AreaMapping
    _area_mapping = AreaMapping(hass, config_entry, coordinator.miniserver.lox_config.json)
    await _area_mapping.start()
    hass.data.setdefault(DOMAIN + "_area_mapping", {})[config_entry.entry_id] = _area_mapping

    def _remove_area_mapping():
        _area_mapping.close()
        hass.data.get(DOMAIN + "_area_mapping", {}).pop(config_entry.entry_id, None)

    config_entry.async_on_unload(_remove_area_mapping)
    advance(hass, config_entry, "entity_platforms")
    await hass.config_entries.async_forward_entry_setups(config_entry, LOXONE_PLATFORMS)
    for platform in LOXONE_PLATFORMS:
        setup_tasks.append(
            hass.async_create_task(
                async_load_platform(hass, platform, DOMAIN, {}, config_entry)
            )
        )

    if setup_tasks:
        await asyncio.wait(setup_tasks)
    await _area_mapping.apply()

    from .udp_setup import mark_connection_reload

    def _mark_reload():
        mark_connection_reload(hass, config_entry.entry_id)

    async def _reload_after_delay(delay: float) -> None:
        """Ends with the entry: an unload cancels the wait, but not the closing."""
        # Set when this load ends, so a setup still running cannot take the mark. Registered first:
        # a manual reload during the wait follows the lost connection too and must not upload.
        config_entry.async_on_unload(_mark_reload)
        await asyncio.shield(hass.async_create_task(coordinator.api.close()))
        await asyncio.sleep(delay)
        # Runs in its own task and waits for a setup in progress.
        hass.config_entries.async_schedule_reload(config_entry.entry_id)

    def _forget_token():
        # First we delete the invalid token then try to reload
        hass.config_entries.async_update_entry(
            config_entry,
            data={
                "token": "",
                "hash_alg": "",
                "valid_until": "",
            },
        )

    from .lifecycle import listener_ended, token_accepted

    def handle_task_result(task: asyncio.Task) -> None:
        listener_ended(hass, config_entry.entry_id, task,
                       lambda delay: config_entry.async_create_background_task(
                           hass, _reload_after_delay(delay), "loxone reload after connection loss"),
                       _forget_token)

    async def message_callback(message):
        """Fire message on HomeAssistant Bus."""
        if "control" in message:
            # Replies carry tokens, hashes and the user name.
            _LOGGER.debug("Reply with code %s", message["Code"])
        else:
            _LOGGER.debug(f"{message}")
        token_accepted(hass, config_entry.entry_id, coordinator.api)
        _router.receive("ws", message)

    async def loxone_discovered(event):
        _LOGGER.info("Creating groups")
        miniserver = get_miniserver_from_hass(hass, config_entry)
        if miniserver.miniserver_type < 2 and "component" in event.data:
            if event.data["component"] == DOMAIN:
                try:
                    _LOGGER.info("loxone discovered")
                    await asyncio.sleep(0.1)
                    # await sync_areas_with_loxone()
                    entity_ids = hass.states.async_all()
                    sensors_analog = []
                    sensors_digital = []
                    switches = []
                    covers = []
                    lights = []
                    dimmers = []
                    climates = []
                    fans = []
                    accontrols = []
                    numbers = []
                    texts = []
                    buttons = []

                    for s in entity_ids:
                        s_dict = s.as_dict()
                        attr = s_dict["attributes"]
                        if "platform" in attr and attr["platform"] == DOMAIN:
                            device_type = attr.get("device_type", "")
                            if device_type in ["analog_sensor", "Meter"]:
                                sensors_analog.append(s_dict["entity_id"])
                            elif device_type == "digital_sensor":
                                sensors_digital.append(s_dict["entity_id"])
                            elif device_type in ["Jalousie", "Gate", "Window"]:
                                covers.append(s_dict["entity_id"])
                            elif device_type in ["Switch", "TimedSwitch"]:
                                switches.append(s_dict["entity_id"])
                            elif device_type == "Pushbutton":
                                buttons.append(s_dict["entity_id"])
                            elif device_type in ["LightControllerV2"]:
                                lights.append(s_dict["entity_id"])
                            elif device_type == "Dimmer":
                                dimmers.append(s_dict["entity_id"])
                            elif device_type == "IRoomControllerV2":
                                climates.append(s_dict["entity_id"])
                            elif device_type == "Ventilation":
                                fans.append(s_dict["entity_id"])
                            elif device_type == "AcControl":
                                accontrols.append(s_dict["entity_id"])
                            elif device_type == "Slider":
                                numbers.append(s_dict["entity_id"])
                            elif device_type == "TextInput":
                                texts.append(s_dict["entity_id"])

                    sensors_analog.sort()
                    sensors_digital.sort()
                    covers.sort()
                    switches.sort()
                    buttons.sort()
                    lights.sort()
                    climates.sort()
                    dimmers.sort()
                    fans.sort()
                    accontrols.sort()
                    numbers.sort()
                    texts.sort()
                    await async_setup_component(hass, "group", {})
                    await create_group_for_loxone_entities(
                        hass, sensors_analog, "Loxone Analog Sensors", "loxone_analog"
                    )
                    await create_group_for_loxone_entities(
                        hass,
                        sensors_digital,
                        "Loxone Digital Sensors",
                        "loxone_digital",
                    )
                    await create_group_for_loxone_entities(
                        hass, switches, "Loxone Switches", "loxone_switches"
                    )
                    await create_group_for_loxone_entities(
                        hass, buttons, "Loxone Buttons", "loxone_buttons"
                    )
                    await create_group_for_loxone_entities(
                        hass, covers, "Loxone Covers", "loxone_covers"
                    )
                    await create_group_for_loxone_entities(
                        hass, lights, "Loxone LightControllers", "loxone_lights"
                    )
                    await create_group_for_loxone_entities(
                        hass, lights, "Loxone Dimmer", "loxone_dimmers"
                    )
                    await create_group_for_loxone_entities(
                        hass, climates, "Loxone Room Controllers", "loxone_climates"
                    )
                    await create_group_for_loxone_entities(
                        hass,
                        fans,
                        "Loxone Ventilation Controllers",
                        "loxone_ventilations",
                    )
                    await create_group_for_loxone_entities(
                        hass,
                        accontrols,
                        "Loxone AC Controllers",
                        "loxone_accontrollers",
                    )
                    await create_group_for_loxone_entities(
                        hass, numbers, "Loxone Numbers", "loxone_numbers"
                    )
                    await create_group_for_loxone_entities(
                        hass, texts, "Loxone Texts", "loxone_texts"
                    )
                    await hass.async_block_till_done()
                    await create_group_for_loxone_entities(
                        hass,
                        [
                            "group.loxone_analog",
                            "group.loxone_digital",
                            "group.loxone_switches",
                            "group.loxone_buttons",
                            "group.loxone_covers",
                            "group.loxone_lights",
                            "group.loxone_ventilations",
                            "group.loxone_numbers",
                            "group.loxone_texts",
                        ],
                        "Loxone Group",
                        "loxone_group",
                    )
                except Exception as err:
                    _LOGGER.error(
                        "Can't create group '%s'. Try to make at least one group manually. ("
                        "https://www.home-assistant.io/integrations/group/)",
                        err,
                    )

    async def start_event():
        try:
            listening_task = asyncio.create_task(
                coordinator.api.start_listening(callback=message_callback)
            )
            coordinator._listening_task = listening_task
            listening_task.add_done_callback(handle_task_result)

        except Exception as e:
            raise e

    async def stop_event(_):
        from .lifecycle import save_token_and_close
        _router.websocket_state(False)
        await save_token_and_close(hass, config_entry, coordinator.api)

    from .lifecycle import listen_once
    listen_once(hass, config_entry, EVENT_HOMEASSISTANT_STOP, stop_event)
    listen_once(hass, config_entry, EVENT_HOMEASSISTANT_STARTED, loxone_discovered)

    await start_event()

    from .registry_cleanup import async_cleanup_registry
    await async_cleanup_registry(hass, config_entry, _program, coordinator.miniserver.lox_config.json)

    from .udp_setup import UdpSetup, take_connection_reload
    after_connection_loss = take_connection_reload(hass, config_entry.entry_id)
    manager = None
    # A failed earlier setup does not run async_unload_entry; start without its reason.
    hass.data.get(DOMAIN + "_udp_unavailable", {}).pop(config_entry.entry_id, None)
    if _udp_ready and config_entry.options.get("auto_configure_udp", False):
        manager = UdpSetup(hass, config_entry)
        hass.data.setdefault(DOMAIN + "_udp_setup", {})[config_entry.entry_id] = manager
    elif config_entry.options.get("auto_configure_udp", False):
        # The option is on, but no UDP receiver runs: the button, the status and the
        # diagnostics name that instead of asking to switch the option on (#28).
        hass.data.setdefault(DOMAIN + "_udp_unavailable", {})[config_entry.entry_id] = (
            "receiver_failed" if _udp_wanted else "udp_port_off" if not _udp_port else "discovery_off")

    # Weg 3: stored wish list to the manager, sender for the labelled entities. Runs before
    # the manager starts, so even a first check already knows a freshly seeded value.
    from .ha_values import async_setup_values
    await async_setup_values(hass, config_entry,
                             fresh=hass.data.get(DOMAIN + "_fresh", {}).pop(config_entry.entry_id, False),
                             program=_program)
    if manager is not None:
        manager.start(after_connection_loss=after_connection_loss)

    return True


async def async_remove_config_entry_device(
    hass: HomeAssistant, config_entry: ConfigEntry, device_entry: DeviceEntry
) -> bool:
    """Remove a config entry from a device."""
    return True


class LoxoneEntity(Entity):
    """
    @DynamicAttrs
    """

    @property
    def device_info(self):
        return self._mapped_device_info(getattr(self, "_attr_device_info", None))

    def _mapped_device_info(self, info):
        platform = getattr(self, "platform", None)
        entry = getattr(platform, "config_entry", None)
        if info and entry:
            mapper = self.hass.data.get(DOMAIN + "_area_mapping", {}).get(entry.entry_id)
            if mapper:
                return mapper.device_info(self.unique_id, info)
        return info

    def __init__(self, **kwargs):
        for key in kwargs:
            if not hasattr(self, key):
                if key == "name":
                    self._attr_name = kwargs[key]
                else:
                    setattr(self, key, kwargs[key])
            else:
                try:
                    setattr(self, key, kwargs[key])
                except AttributeError:
                    _LOGGER.error(f"Could set {key} for {self.name}")
                except (Exception,):
                    traceback.print_exc()
                    sys.exit(-1)

        self.listener = None

        # Discovered device internals (online state, protective shutdowns,
        # internal temperature, raw formats) are diagnostics and start disabled:
        # no entity and no polling until someone enables them in HA.
        if kwargs.get("auto_diagnostic"):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if kwargs.get("auto_enabled_default") is False:
            self._attr_entity_registry_enabled_default = False

        # Initialize base extra state attributes with common Loxone fields
        self._attr_extra_state_attributes = {
            "uuid": kwargs.get("uuidAction", ""),
            "platform": "loxone",
        }

        # Add optional common attributes from Loxone JSON if they exist
        if "room" in kwargs and kwargs["room"]:
            self._attr_extra_state_attributes["room"] = kwargs["room"]
        if "cat" in kwargs and kwargs["cat"]:
            self._attr_extra_state_attributes["category"] = kwargs["cat"]

    async def async_added_to_hass(self):
        """Subscribe to Miniserver state updates."""
        self.listener = async_dispatcher_connect(self.hass, SIGNAL_STATE_UPDATE, self.event_handler)

    async def async_will_remove_from_hass(self):
        """Disconnect callbacks."""
        if self.listener:
            self.listener()
        self.listener = None

    async def event_handler(self, e):
        pass

    @cached_property
    def name(self):
        return self._attr_name

    # @name.setter
    # def name(self, n):
    #     self._attr_name = n

    @staticmethod
    def _clean_unit(lox_format):
        search = re.search(cfmt, lox_format, flags=re.X)
        if search:
            unit = lox_format.replace(search.group(0).strip(), "").strip()
            if unit == "%%":
                unit = unit.replace("%%", "%")
            return unit
        else:
            return lox_format

    @staticmethod
    def _get_format(lox_format):
        search = re.search(cfmt, lox_format, flags=re.X)
        if search:
            return search.group(0).strip()
        return None

    @cached_property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return self.uuidAction
