from functools import cached_property

from homeassistant.components.light import (ATTR_BRIGHTNESS, ColorMode,
                                            LightEntity)
from homeassistant.const import STATE_UNKNOWN
from homeassistant.helpers.entity import DeviceInfo

from .. import LoxoneEntity
from ..const import DOMAIN, SENDDOMAIN
from ..helpers import get_or_create_device, hass_to_lox, lox_to_hass


def dimmer_position(brightness):
    """Loxone position for a HASS brightness; only brightness 0 gives 0, which is off."""
    return max(1, round(hass_to_lox(brightness))) if brightness else 0


class LoxoneDimmer(LoxoneEntity, LightEntity):
    """Representation of a Loxone Dimmer."""

    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_available = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        """Initialize the dimmer ."""
        self._attr_unique_id = self.uuidAction
        self._position = 0.0
        self._step = 1
        self._min_uuid = kwargs.get("states", {}).get("min", None)
        self._max_uuid = kwargs.get("states", {}).get("max", None)
        self._position_uuid = kwargs.get("states", {}).get("position", None)
        self._step_uuid = kwargs.get("states", {}).get("step", None)
        self._min = STATE_UNKNOWN
        self._max = STATE_UNKNOWN
        self._async_add_devices = kwargs["async_add_devices"]
        self._light_controller_id = kwargs.get("lightcontroller_id", None)
        self._light_controller_name = kwargs.get("lightcontroller_name", None)

        self._name = self._attr_name
        if self._light_controller_name:
            self._attr_name = f"{self._light_controller_name}-{self._attr_name}"

        if self._light_controller_id:
            self.type = "LightControllerV2"
            self._attr_entity_registry_enabled_default = kwargs.get("enabled_default", True)
            self._attr_device_info = get_or_create_device(
                self._light_controller_id, self.name, self.type, self.room
            )
        else:
            self.type = "Dimmer"
            self._attr_device_info = get_or_create_device(
                self.unique_id, self.name, self.type, self.room
            )

        state_attributes = {
            "device_type": self.type,
        }
        if self._light_controller_name:
            state_attributes.update({"light_controller": self._light_controller_name})

        self._attr_extra_state_attributes.update(state_attributes)

    @cached_property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return self._attr_unique_id

    async def async_turn_on(self, **kwargs) -> None:
        if ATTR_BRIGHTNESS in kwargs:
            self.hass.bus.async_fire(
                SENDDOMAIN,
                dict(
                    uuid=self.uuidAction,
                    value=dimmer_position(kwargs[ATTR_BRIGHTNESS]),
                ),
            )
        else:
            self.hass.bus.async_fire(SENDDOMAIN, dict(uuid=self.uuidAction, value="On"))
        self.async_schedule_update_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        self.hass.bus.async_fire(SENDDOMAIN, dict(uuid=self.uuidAction, value="Off"))
        self.async_schedule_update_ha_state()

    async def event_handler(self, e):
        request_update = False
        if self._min_uuid in e.data:
            self._min = e.data[self._min_uuid]
            request_update = True

        if self._max_uuid in e.data:
            self._max = e.data[self._max_uuid]
            request_update = True

        if self._step_uuid in e.data:
            self._step = e.data[self._step_uuid]
            request_update = True

        if self._position_uuid in e.data:
            # min is the lowest on-level; only position 0 is off
            position = e.data[self._position_uuid]
            if self._max is not None and self._max != STATE_UNKNOWN:
                position = min(position, self._max)
            self._attr_brightness = lox_to_hass(position)
            self._attr_is_on = self._attr_brightness > 0
            request_update = True

        if request_update:
            if not self._attr_available:
                min_max_values_are_not_unknown = self._min != STATE_UNKNOWN and self._max != STATE_UNKNOWN
                if min_max_values_are_not_unknown or self._attr_is_on is not None:
                    self._attr_available = True
            self.async_schedule_update_ha_state()

    @cached_property
    def icon(self):
        """Return the sensor icon."""
        return "mdi:brightness-6"


class EIBDimmer(LoxoneDimmer):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        if self._light_controller_id:
            self.type = "LightControllerV2"
            self._attr_entity_registry_enabled_default = kwargs.get("enabled_default", True)
            self._attr_device_info = get_or_create_device(
                self._light_controller_id, self.name, self.type, self.room
            )
        else:
            self.type = "EIBDimmer"
            self._attr_device_info = get_or_create_device(
                self.unique_id, self.name, self.type, self.room
            )

    @cached_property
    def icon(self):
        """Return the sensor icon."""
        return "mdi:brightness-4"
