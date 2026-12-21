"""
Loxone climate

For more details about this component, please refer to the documentation at
https://github.com/JoDehli/PyLoxone
"""

import json
import logging
from abc import ABC
from time import monotonic

from homeassistant.components.climate import PLATFORM_SCHEMA, ClimateEntity
from homeassistant.components.climate.const import (ClimateEntityFeature,
                                                    HVACAction, HVACMode)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from voluptuous import All, Optional, Range

from .startup_trace import tracked_platform
from . import LoxoneEntity
from .const import CONF_HVAC_AUTO_MODE, REPORT_TIME, SENDDOMAIN
from .helpers import (add_room_and_cat_to_value_values, get_all,
                      get_or_create_device)
from .miniserver import get_miniserver_from_hass

_LOGGER = logging.getLogger(__name__)


# operatingMode: 0/1/2 automatic with heating and cooling / heating only / cooling only (the
# app's Auto, Heizen, Kühlen), 3/4/5 the same as manual modes, -1 off (the app's Aus).
OPMODES = {
    -1: HVACMode.OFF,
    0: HVACMode.AUTO,
    1: HVACMode.HEAT,
    2: HVACMode.COOL,
    3: HVACMode.HEAT_COOL,
    4: HVACMode.HEAT,
    5: HVACMode.COOL,
}

OPMODETOLOXONE = {
    HVACMode.HEAT_COOL: 3,
    HVACMode.HEAT: 1,
    HVACMode.COOL: 2,
    HVACMode.OFF: -1,
}

AUTOMATIC_OPMODES = (0, 1, 2)
OPMODE_COOLING_ONLY = 2
ACTIVE_MODE_MANUAL = 3
OVERRIDE_REASON_MANUAL = 11

# IRoomController (legacy) mode: 0 automatic (no heating or cooling period), 1/2 automatic
# currently heating/cooling (not selectable), 3/4 automatic heating/cooling, 5/6 manual
# heating/cooling. It has no off mode: service mode 1 switches heating and cooling off,
# service/0 ends the service mode.
IRC_MODES = {
    0: HVACMode.AUTO,
    1: HVACMode.AUTO,
    2: HVACMode.AUTO,
    3: HVACMode.HEAT,
    4: HVACMode.COOL,
    5: HVACMode.HEAT,
    6: HVACMode.COOL,
}

IRC_MODETOLOXONE = {
    HVACMode.AUTO: 0,
    HVACMode.HEAT: 3,
    HVACMode.COOL: 4,
}

IRC_COOLING_MODES = (2, 4, 6)
IRC_SERVICE_OFF = 1
# details.restrictedToMode: 0 heating and cooling, 1 cooling only, 2 heating only.
IRC_COOLING_ONLY = 1
IRC_HEATING_ONLY = 2

# The Structure File gives neither the sign nor the reference of such a value.
RELATIVE_TEMPERATURE = {
    "de": "{}: Die aktive Temperatur ist im Miniserver relativ zur Komforttemperatur festgelegt und kann "
          "nicht als fester Wert gesetzt werden. Bitte in der Loxone App ändern.",
    "en": "{}: the active temperature is defined relative to the comfort temperature on the Miniserver "
          "and cannot be set to a fixed value. Please change it in the Loxone app.",
}


def temperature_unit_from_format(format_str: str | None) -> str:
    """Unit of a Loxone format string such as "%.1f°F"; Celsius unless it names Fahrenheit."""
    if format_str and "F" in format_str:
        return UnitOfTemperature.FAHRENHEIT
    return UnitOfTemperature.CELSIUS


PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        Optional(CONF_HVAC_AUTO_MODE, default=0): All(int, Range(min=0, max=2)),
    }
)


# noinspection PyUnusedLocal
async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    # value_template = config.get(CONF_VALUE_TEMPLATE)
    # auto_mode = 0 if config.get(CONF_HVAC_AUTO_MODE) is None else config.get(CONF_HVAC_AUTO_MODE)
    #
    # if value_template is not None:
    #     value_template.hass = hass
    # config = hass.data[DOMAIN]
    return True


@tracked_platform
async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up LoxoneRoomControllerV2."""
    miniserver = get_miniserver_from_hass(hass, config_entry)
    loxconfig = miniserver.lox_config.json
    entities = []

    for climate in get_all(loxconfig, "IRoomControllerV2"):
        climate = add_room_and_cat_to_value_values(loxconfig, climate)
        climate.update(
            {
                "hass": hass,
                CONF_HVAC_AUTO_MODE: 0,
            }
        )
        entities.append(LoxoneRoomControllerV2(**climate))

    for climate in get_all(loxconfig, "IRoomController"):
        climate = add_room_and_cat_to_value_values(loxconfig, climate)
        climate.update(
            {
                "hass": hass,
                CONF_HVAC_AUTO_MODE: 0,
            }
        )
        entities.append(LoxoneRoomController(**climate))

    for accontrol in get_all(loxconfig, "AcControl"):
        accontrol = add_room_and_cat_to_value_values(loxconfig, accontrol)
        accontrol.update(
            {
                "hass": hass,
            }
        )
        entities.append(LoxoneAcControl(**accontrol))

    async_add_entities(entities)


class LoxoneRoomController(LoxoneEntity, ClimateEntity, ABC):
    """Loxone room controller (legacy, non-V2)"""

    def __init__(self, **kwargs):
        # Add room name to entity name for better identification in HomeKit
        if "room" in kwargs and kwargs["room"]:
            kwargs["name"] = f"{kwargs['room']} Climate"

        super().__init__(**kwargs)
        self.hass = kwargs["hass"]
        self._autoMode = kwargs[CONF_HVAC_AUTO_MODE]
        self._stateAttribUuids = kwargs["states"]
        self._stateAttribValues = {}
        self.type = "RoomController"
        # Heating or cooling mode and time of the last request until the Miniserver reports
        self._requested_mode: tuple[int, float] | None = None

        # Set supported features
        self._attr_supported_features = (
            ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TURN_ON
        )

        # Flatten UUID values - some might be lists (e.g., "temperatures")
        self._all_uuids = set()
        for value in self._stateAttribUuids.values():
            if isinstance(value, list):
                self._all_uuids.update(value)
            else:
                self._all_uuids.add(value)

        self._attr_device_info = get_or_create_device(
            self.unique_id, self.name, self.type, self.room
        )

    async def event_handler(self, event):
        update = False

        for key in self._all_uuids & event.data.keys():
            self._stateAttribValues[key] = event.data[key]
            update = True
        if self._stateAttribUuids.get("mode") in event.data:
            self._requested_mode = None

        if update:
            self.async_write_ha_state()

    def get_state_value(self, name):
        uuid = self._stateAttribUuids.get(name)
        if isinstance(uuid, list):
            # For "temperatures" which is a list of UUIDs
            return [
                self._stateAttribValues.get(u)
                for u in uuid
                if u in self._stateAttribValues
            ]
        return (
            self._stateAttribValues[uuid]
            if uuid and uuid in self._stateAttribValues
            else None
        )

    @property
    def extra_state_attributes(self):
        """Return device specific state attributes."""
        return {
            **self._attr_extra_state_attributes,
            "mode": self.get_state_value("mode"),
            "override": self.get_state_value("override"),
            "open_window": self.get_state_value("openWindow"),
            "curr_heat_temp_ix": self.get_state_value("currHeatTempIx"),
            "curr_cool_temp_ix": self.get_state_value("currCoolTempIx"),
        }

    @property
    def native_current_temperature(self):
        """Return the current temperature."""
        return self.get_state_value("tempActual")

    @property
    def native_target_temperature(self) -> float | None:
        """Return the temperature we try to reach."""
        return self.get_state_value("tempTarget")

    def set_temperature(self, **kwargs):
        """Set new target temperature"""
        if (hvac_mode := kwargs.get("hvac_mode")) is not None:
            self.set_hvac_mode(hvac_mode)
        mode = self.get_state_value("mode")
        if self._requested_mode and monotonic() - self._requested_mode[1] < REPORT_TIME:
            mode = self._requested_mode[0]
        temp = kwargs.get("temperature")
        if temp is None:
            return

        # settemp/<temperature id>/<value> changes the temperature in use: the cooling one in
        # the cooling modes, otherwise the heating one.
        temp_idx = self.get_state_value("currHeatTempIx")
        if mode in IRC_COOLING_MODES:
            cool_idx = self.get_state_value("currCoolTempIx")
            if cool_idx is not None:
                temp_idx = cool_idx

        if temp_idx is not None:
            details = self.details.get("temperatures", {}).get(str(int(temp_idx)), {})
            if not details.get("isAbsolute", True):
                language = str(getattr(self.hass.config, "language", "en"))
                raise ServiceValidationError(RELATIVE_TEMPERATURE[
                    "de" if language.lower().startswith("de") else "en"].format(self.name))
            self.hass.bus.fire(
                SENDDOMAIN,
                dict(
                    uuid=self.uuidAction,
                    value=f"settemp/{int(temp_idx)}/{temp}",
                ),
            )
            self.schedule_update_ha_state()

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return the current HVAC action (heating, cooling)."""
        valve_heat = self.get_state_value("valveHeat")
        valve_cool = self.get_state_value("valveCool")

        if valve_heat and valve_heat > 0:
            return HVACAction.HEATING
        elif valve_cool and valve_cool > 0:
            return HVACAction.COOLING

        if self.get_state_value("isPreparing") == 1:
            return HVACAction.PREHEATING

        return HVACAction.IDLE

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return hvac operation mode."""
        if self.get_state_value("serviceMode") == IRC_SERVICE_OFF:
            return HVACMode.OFF
        return IRC_MODES.get(self.get_state_value("mode"))

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return the list of available hvac operation modes."""
        restricted = self.details.get("restrictedToMode")
        modes = [HVACMode.OFF, HVACMode.AUTO]
        if restricted != IRC_COOLING_ONLY:
            modes.append(HVACMode.HEAT)
        if restricted != IRC_HEATING_ONLY:
            modes.append(HVACMode.COOL)
        return modes

    @property
    def native_temperature_unit(self) -> str:
        """Return the unit of measurement used by the platform."""
        return temperature_unit_from_format(self.details.get("format"))

    # HA before 2026.11 reads the old names.
    current_temperature = native_current_temperature
    temperature_unit = native_temperature_unit
    target_temperature = native_target_temperature

    @property
    def target_temperature_step(self) -> float | None:
        """Return the supported step of target temperature."""
        return 0.5

    def send(self, value):
        self.hass.bus.fire(SENDDOMAIN, dict(uuid=self.uuidAction, value=value))

    def set_hvac_mode(self, hvac_mode: str):
        """Set new target hvac mode."""
        # Like HA's service validation; mode/4 would make a heating-only controller cool.
        if hvac_mode not in self.hvac_modes:
            raise ServiceValidationError(f"{self.name}: hvac mode {hvac_mode} is not supported")
        if hvac_mode == HVACMode.OFF:
            self.send(f"service/{IRC_SERVICE_OFF}")
        else:
            self.turn_on()
            mode = IRC_MODETOLOXONE[hvac_mode]
            # In automatic the period decides between heating and cooling: the reported mode applies.
            self._requested_mode = None if hvac_mode == HVACMode.AUTO else (mode, monotonic())
            self.send(f"mode/{mode}")

        self.schedule_update_ha_state()

    def turn_on(self):
        """Leave the service mode heating and cooling off, keeping the mode."""
        if self.get_state_value("serviceMode") == IRC_SERVICE_OFF:
            self.send("service/0")
            self.schedule_update_ha_state()


class LoxoneRoomControllerV2(LoxoneEntity, ClimateEntity, ABC):
    """Loxone room controller"""

    _attr_supported_features = (
        ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_OFF
        | ClimateEntityFeature.TURN_ON
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.hass = kwargs["hass"]
        self._autoMode = kwargs[CONF_HVAC_AUTO_MODE]
        self._stateAttribUuids = kwargs["states"]
        self._stateAttribValues = {}
        self.type = "RoomControllerV2"
        # Mode and time of the last request until the Miniserver reports
        self._requested_operating_mode: tuple[int, float] | None = None
        self._modeList = kwargs["details"]["timerModes"]

        self._attr_device_info = get_or_create_device(
            self.unique_id, self.name, self.type, self.room
        )

    def get_mode_from_id(self, mode_id):
        for mode in self._modeList:
            if mode["id"] == mode_id:
                return mode["name"]

    async def event_handler(self, event):
        # _LOGGER.debug(f"Climate Event data: {event.data}")
        update = False

        for key in set(self._stateAttribUuids.values()) & event.data.keys():
            self._stateAttribValues[key] = event.data[key]
            update = True
        if self._stateAttribUuids["operatingMode"] in event.data:
            self._requested_operating_mode = None

        if update:
            self.schedule_update_ha_state()

        # _LOGGER.debug(f"State attribs after event handling: {self._stateAttribValues}")

    def get_state_value(self, name):
        uuid = self._stateAttribUuids[name]
        return (
            self._stateAttribValues[uuid] if uuid in self._stateAttribValues else None
        )

    @property
    def extra_state_attributes(self):
        """Return device specific state attributes.

        Implemented by platform classes.
        """
        return {
            **self._attr_extra_state_attributes,
            "is_overridden": self.is_overridden,
        }

    @property
    def _override_entries(self) -> list:
        entries = self.get_state_value("overrideEntries")
        if isinstance(entries, str):
            try:
                entries = json.loads(entries)
            except ValueError:
                return []
        return entries if isinstance(entries, list) else []

    @property
    def is_overridden(self) -> bool:
        return bool(self._override_entries)

    @property
    def native_current_temperature(self):
        """Return the current temperature."""
        return self.get_state_value("tempActual")

    def set_temperature(self, **kwargs):
        """Set new target temperature"""
        if (hvac_mode := kwargs.get("hvac_mode")) is not None:
            self.set_hvac_mode(hvac_mode)
        reported_mode = self.get_state_value("operatingMode")
        operating_mode = reported_mode
        # Without a report the Miniserver did not adopt the mode, e.g. with a connected Mode input.
        if (self._requested_operating_mode
                and monotonic() - self._requested_operating_mode[1] < REPORT_TIME):
            operating_mode = self._requested_operating_mode[0]
        active_mode = self.get_state_value("activeMode")
        automatic = operating_mode in AUTOMATIC_OPMODES and reported_mode in AUTOMATIC_OPMODES
        overridden = automatic and active_mode == ACTIVE_MODE_MANUAL
        if overridden:
            # A running manual override is replaced by one with the same end; without an
            # end the Miniserver does not start it (PyLoxone pull request #569).
            until = next((entry["end"] for entry in self._override_entries
                          if entry.get("reason") == OVERRIDE_REASON_MANUAL and entry.get("end")), None)
            if until is not None:
                self.hass.bus.fire(
                    SENDDOMAIN,
                    dict(
                        uuid=self.uuidAction,
                        value=f'override/{ACTIVE_MODE_MANUAL}/{int(until)}/{kwargs["temperature"]}',
                    ),
                )
                return
        if overridden or (operating_mode is not None and operating_mode > 2):
            # Set manual temp if any of the manual modes selected
            self.hass.bus.fire(
                SENDDOMAIN,
                dict(
                    uuid=self.uuidAction,
                    value=f'setManualTemperature/{kwargs["temperature"]}',
                ),
            )
            return
        # The Miniserver takes setComfortModeTemp as the new comfortTemperatureOffset
        # (PyLoxone issue #544). In economy and comfort (activeMode 0/1) the target follows
        # the comfort temperature, while cooling comfortTemperatureCool: shift the current
        # offset by the requested change of the target. Off and building protection hold a
        # protection target, so there the offset is taken from the comfort temperature itself;
        # likewise after a mode change, while the target still belongs to the previous mode.
        if automatic and operating_mode in (0, reported_mode) and active_mode in (0, 1):
            reference = self.get_state_value("tempTarget")
            offset = self.get_state_value("comfortTemperatureOffset") or 0
        else:
            reference = None
            # With a single comfort temperature comfortTemperature also applies to cooling.
            if operating_mode == OPMODE_COOLING_ONLY and not self.details.get("singleComfortTemperature"):
                reference = self._stateAttribValues.get(self._stateAttribUuids.get("comfortTemperatureCool"))
            if reference is None:
                reference = self.get_state_value("comfortTemperature")
            offset = 0
        if operating_mode is None or reference is None:
            raise HomeAssistantError(
                f"{self.name}: the room controller states have not been received from the "
                "Miniserver yet, try again shortly")
        new_offset = round(kwargs["temperature"] - reference + offset, 2)
        self.hass.bus.fire(
            SENDDOMAIN,
            dict(uuid=self.uuidAction, value=f"setComfortModeTemp/{new_offset}"),
        )

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return the current HVAC action (heating, cooling)."""
        if self.get_state_value("prepareState") == 1:
            return HVACAction.PREHEATING
        return None  # return none due to unknown other state (HVACAction.IDLE, HVACAction.COOLING, HVACAction.HEATING)

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return hvac operation ie. heat, cool mode.

        Need to be one of HVAC_MODE_*.
        """
        return OPMODES.get(self.get_state_value("operatingMode"))

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return the list of available hvac operation modes.

        Need to be a subset of HVAC_MODES.
        """
        return [
            HVACMode.AUTO,
            HVACMode.HEAT,
            HVACMode.HEAT_COOL,
            HVACMode.COOL,
            HVACMode.OFF,
        ]

    @property
    def native_temperature_unit(self) -> str:
        """Return the unit of measurement used by the platform."""
        # The Loxone Config app allows the designer to set an arbitrary
        # format string for the room controller's input temperature sensor.
        return temperature_unit_from_format(self.details.get("format"))

    @property
    def native_target_temperature(self) -> float | None:
        """Return the temperature we try to reach."""

        return self.get_state_value("tempTarget")

    # HA before 2026.11 reads the old names.
    current_temperature = native_current_temperature
    temperature_unit = native_temperature_unit
    target_temperature = native_target_temperature

    @property
    def target_temperature_step(self) -> float | None:
        """Return the supported step of target temperature."""
        return 0.5

    @property
    def preset_mode(self):
        """Return the current preset mode, e.g., home, away, temp.

        Requires SUPPORT_PRESET_MODE.
        """
        # return self._activeMode
        return self.get_mode_from_id(self.get_state_value("activeMode"))

    @property
    def preset_modes(self):
        """Return a list of available preset modes.

        Requires SUPPORT_PRESET_MODE.
        """
        return [mode["name"] for mode in self._modeList]

    def set_hvac_mode(self, hvac_mode: str):
        """Set new target hvac mode."""
        if hvac_mode not in self.hvac_modes:
            raise ServiceValidationError(f"{self.name}: hvac mode {hvac_mode} is not supported")

        target_mode = (
            self._autoMode if hvac_mode == HVACMode.AUTO else OPMODETOLOXONE[hvac_mode]
        )
        self._requested_operating_mode = (target_mode, monotonic())

        self.hass.bus.fire(
            SENDDOMAIN,
            dict(uuid=self.uuidAction, value=f"setOperatingMode/{target_mode}"),
        )

        self.schedule_update_ha_state()

    def turn_on(self):
        """Turn on in the automatic mode; HA would pick the manual HEAT_COOL."""
        self.set_hvac_mode(HVACMode.AUTO)

    def set_preset_mode(self, preset_mode: str):
        """Set new preset mode."""
        mode_id = next(
            (mode["id"] for mode in self._modeList if mode["name"] == preset_mode), None
        )
        if mode_id is not None:
            self.hass.bus.fire(
                SENDDOMAIN, dict(uuid=self.uuidAction, value=f"override/{mode_id}")
            )
            self.schedule_update_ha_state()


# ------------------ AC CONTROL --------------------------------------------------------
class LoxoneAcControl(LoxoneEntity, ClimateEntity, ABC):
    """Representation of a ACControl Loxone device."""

    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.SWING_MODE
        | ClimateEntityFeature.TURN_OFF
        | ClimateEntityFeature.TURN_ON
    )

    def __init__(self, **kwargs):
        _LOGGER.debug(f"Input AcControl: {kwargs}")
        super().__init__(**kwargs)
        self.hass = kwargs["hass"]

        self._stateAttribUuids = kwargs["states"]
        self._stateAttribValues = {}
        self.type = "AcControl"
        self._attr_device_info = get_or_create_device(
            self.unique_id, self.name, self.type, self.room
        )

    async def event_handler(self, event):
        # _LOGGER.debug(f"Climate Event data: {event.data}")
        update = False

        for key in set(self._stateAttribUuids.values()) & event.data.keys():
            self._stateAttribValues[key] = event.data[key]
            update = True

        if update:
            self.schedule_update_ha_state()

        # _LOGGER.debug(f"State attribs after event handling: {self._stateAttribValues}")

    def get_state_value(self, name):
        # minTemp and maxTemp are missing before Config 15.3.
        return self._stateAttribValues.get(self._stateAttribUuids.get(name))

    @property
    def extra_state_attributes(self):
        """Return device specific state attributes.

        Implemented by platform classes.
        """
        return {
            **self._attr_extra_state_attributes,
            "device_type": self.type,
        }

    @property
    def native_current_temperature(self):
        """Return the current temperature."""
        return self.get_state_value("temperature")

    def set_temperature(self, **kwargs):
        """Set new target temperature"""
        if (hvac_mode := kwargs.get("hvac_mode")) is not None:
            self.set_hvac_mode(hvac_mode)
        temp = kwargs.get("temperature")
        if temp is None:
            return
        self.hass.bus.fire(
            SENDDOMAIN,
            dict(
                uuid=self.uuidAction,
                value=f"setTarget/{temp}",
            ),
        )

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return hvac operation ie. heat, cool mode.

        Need to be one of HVAC_MODE_*.
        """
        status = self.get_state_value("status")
        if status is None:
            return None
        if status:
            if self.get_state_value("mode") == 2:
                return HVACMode.HEAT
            elif self.get_state_value("mode") == 3:
                return HVACMode.COOL
            elif self.get_state_value("mode") == 4:
                return HVACMode.DRY
            elif self.get_state_value("mode") == 5:
                return HVACMode.FAN_ONLY
            else:
                return HVACMode.AUTO
        return HVACMode.OFF

    def set_hvac_mode(self, hvac_mode):
        """Set new target hvac mode."""
        if hvac_mode not in self.hvac_modes:
            raise ServiceValidationError(f"{self.name}: hvac mode {hvac_mode} is not supported")
        # Off keeps the configured mode for the next power on.
        if hvac_mode == HVACMode.OFF:
            self.hass.bus.fire(SENDDOMAIN, dict(uuid=self.uuidAction, value="off"))
            return

        mode = 1
        match hvac_mode:
            case HVACMode.HEAT:
                mode = 2
            case HVACMode.COOL:
                mode = 3
            case HVACMode.DRY:
                mode = 4
            case HVACMode.FAN_ONLY:
                mode = 5

        self.turn_on()
        self.hass.bus.fire(
            SENDDOMAIN,
            dict(
                uuid=self.uuidAction,
                value=f"setMode/{mode}",
            ),
        )

    def turn_on(self):
        """Power on in the configured mode."""
        self.hass.bus.fire(SENDDOMAIN, dict(uuid=self.uuidAction, value="on"))

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return the list of available hvac operation modes.

        Need to be a subset of HVAC_MODES.
        """
        return [
            HVACMode.OFF,
            HVACMode.HEAT,
            HVACMode.COOL,
            HVACMode.DRY,
            HVACMode.FAN_ONLY,
            HVACMode.AUTO,
        ]

    @property
    def native_temperature_unit(self) -> str:
        """Return the unit of measurement used by the platform."""
        return temperature_unit_from_format(self.details.get("format"))

    @property
    def native_target_temperature(self) -> float | None:
        """Return the temperature we try to reach."""

        return self.get_state_value("targetTemperature")

    # HA before 2026.11 reads the old names.
    current_temperature = native_current_temperature
    temperature_unit = native_temperature_unit
    target_temperature = native_target_temperature

    @property
    def target_temperature_step(self) -> float | None:
        """Return the supported step of target temperature."""
        return 0.5

    @property
    def min_temp(self) -> float:
        """Lowest target temperature, HA's default before the state minTemp arrives."""
        value = self.get_state_value("minTemp")
        return super().min_temp if value is None else value

    @property
    def max_temp(self) -> float:
        """Highest target temperature, HA's default before the state maxTemp arrives."""
        value = self.get_state_value("maxTemp")
        return super().max_temp if value is None else value

    @property
    def fan_mode(self) -> str | None:
        """Return current fan mode."""

        if self.get_state_value("fanspeeds") is not None:
            modes = json.loads(self.get_state_value("fanspeeds"))

            for mode in modes:
                if self.get_state_value("fan") == mode["id"]:
                    return mode["name"]

        return "Auto"

    def set_fan_mode(self, fan_mode):
        """Set new target fan mode."""
        self.hass.bus.fire(
            SENDDOMAIN,
            dict(
                uuid=self.uuidAction,
                value=f'setFan/{next((o["id"] for o in json.loads(self.get_state_value("fanspeeds")) if o["name"] == fan_mode), None)}',
            ),
        )

    @property
    def fan_modes(self) -> list[str]:
        """Return the list of available hvac operation modes."""

        if self.get_state_value("fanspeeds") is not None:
            return [o["name"] for o in json.loads(self.get_state_value("fanspeeds"))]
        else:
            return None

    @property
    def swing_mode(self) -> str | None:
        """Return current swing mode."""

        if self.get_state_value("airflows") is not None:
            modes = json.loads(self.get_state_value("airflows"))

            for mode in modes:
                if self.get_state_value("ventMode") == mode["id"]:
                    return mode["name"]

        return "Auto"

    def set_swing_mode(self, swing_mode):
        """Set new target swing mode."""

        self.hass.bus.fire(
            SENDDOMAIN,
            dict(
                uuid=self.uuidAction,
                value=f'setAirDir/{next((o["id"] for o in json.loads(self.get_state_value("airflows")) if o["name"] == swing_mode), None)}',
            ),
        )

    @property
    def swing_modes(self) -> list[str]:
        """Return the list of available swing modes."""

        if self.get_state_value("airflows") is not None:
            return [o["name"] for o in json.loads(self.get_state_value("airflows"))]
        else:
            return None
