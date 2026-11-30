"""Select platform for Fenix V24 heating system integration.

Creates a mode select entity for each heating zone, allowing users to
view and change the operating mode (Auto, Manual, Off, Antifreeze).

Each select also:
- exposes the zone's temperature levels (comfort, eco, boost, manual,
  antifreeze), heating state and decoded weekly programme as attributes
- provides the `fenix_v24.set_manual` entity service, which switches the zone
  to Manual at one of its programme levels (preset) or a given temperature
"""
from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import FenixV24API
from .const import (
    MODE_MANUAL,
    MODE_MAPPINGS,
    MODE_NAME_TO_VALUE,
    PRESET_FIELDS,
)
from .schedule import api_to_celsius, celsius_to_api, decode_programme, level_at

_LOGGER = logging.getLogger(__name__)

SERVICE_SET_MANUAL = "set_manual"
ATTR_PRESET = "preset"
ATTR_TEMPERATURE = "temperature"

SET_MANUAL_SCHEMA = vol.All(
    cv.make_entity_service_schema(
        {
            vol.Exclusive(ATTR_PRESET, "setpoint"): vol.In(list(PRESET_FIELDS)),
            vol.Exclusive(ATTR_TEMPERATURE, "setpoint"): vol.All(
                vol.Coerce(float), vol.Range(min=5, max=37)
            ),
        }
    ),
    cv.has_at_least_one_key(ATTR_PRESET, ATTR_TEMPERATURE),
)

def _int_or_none(value) -> int | None:
    """Parse an API number such as "450", or None if it isn't one."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


# Device field -> attribute name for temperatures exposed in °C
TEMPERATURE_ATTRIBUTES = {
    "consigne_confort": "comfort_temperature",
    "consigne_eco": "eco_temperature",
    "consigne_boost": "boost_temperature",
    "consigne_manuel": "manual_temperature",
    "consigne_hg": "antifreeze_temperature",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Fenix V24 mode select entities from a config entry."""
    email = entry.data["email"]
    password = entry.data["password"]
    smarthome_id = entry.data["smarthome_id"]

    api = FenixV24API(email, password, smarthome_id)

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_SET_MANUAL, SET_MANUAL_SCHEMA, "async_set_manual"
    )

    try:
        await hass.async_add_executor_job(api.authenticate)
        zones = await hass.async_add_executor_job(api.get_zones)

        selects = []
        for zone_id, zone_data in zones:
            zone_label = zone_data.get("zone_label", "Unknown")

            device_id = None
            devices = zone_data.get("devices", [])
            if isinstance(devices, list) and len(devices) > 0:
                device_id = devices[0].get("id_device")

            selects.append(FenixModeSelect(api, zone_id, zone_label, device_id))

        async_add_entities(selects, True)
        _LOGGER.info(f"Added {len(selects)} Fenix V24 mode select entities")

    except Exception as e:
        _LOGGER.error(f"Failed to set up Fenix V24 mode selects: {e}")


class FenixModeSelect(SelectEntity):
    """Select entity for controlling a Fenix V24 zone's operating mode."""

    _attr_options = list(MODE_NAME_TO_VALUE.keys())
    # The decoded programme rarely changes; keep it out of the recorder history
    _unrecorded_attributes = frozenset({"schedule"})

    def __init__(
        self,
        api: FenixV24API,
        zone_id: str,
        zone_label: str,
        device_id: str | None = None,
    ):
        self._api = api
        self._zone_id = zone_id
        self._zone_label = zone_label
        self._device_id = device_id
        self._device: dict = {}

        # "Heating" rather than "Mode" so it isn't confused with the read-only
        # mode sensor. The entity ID (select.fenix_<zone>_mode) is unchanged.
        self._attr_name = f"Fenix {zone_label} Heating"
        self._attr_unique_id = f"fenix_v24_{api.smarthome_id}_{zone_id}_mode_select"
        self._attr_icon = "mdi:thermostat"
        self._attr_current_option = None

    @property
    def device_id(self) -> str | None:
        """Return the device ID."""
        return self._device_id

    @property
    def extra_state_attributes(self) -> dict:
        """Return temperature levels, heating state and programme."""
        dev = self._device
        if not dev:
            return {"device_id": self._device_id}

        attrs: dict = {
            "device_id": self._device_id,
            "raw_mode": str(dev.get("nv_mode")),
            "heating": str(dev.get("heating_up")) == "1",
            # The heater's rated power in watts (Fenix "puissance_app"), for energy estimates
            "rated_power": _int_or_none(dev.get("puissance_app")),
        }
        for field, name in TEMPERATURE_ATTRIBUTES.items():
            attrs[name] = api_to_celsius(dev.get(field))

        programme = dev.get("programme")
        now = dt_util.now()
        attrs["schedule_level"] = level_at(programme, now.weekday(), now.hour, now.minute)
        attrs["schedule"] = decode_programme(programme)
        return attrs

    def update(self) -> None:
        """Fetch the latest mode and device data from the API."""
        try:
            self._api.authenticate()
            zones = self._api.get_zones()

            for zone_id, zone_data in zones:
                if zone_id == self._zone_id:
                    devices = zone_data.get("devices", [])

                    primary_device = None
                    if isinstance(devices, list) and len(devices) > 0:
                        primary_device = devices[0]
                    elif isinstance(devices, dict):
                        primary_device = devices.get("0", {})

                    if primary_device:
                        self._device = primary_device
                        mode_raw = primary_device.get("nv_mode")
                        if mode_raw is not None:
                            mode_name = MODE_MAPPINGS.get(str(mode_raw))
                            # Unknown modes show as no selection rather than a stale one
                            self._attr_current_option = mode_name
                            _LOGGER.debug(
                                f"{self._zone_label} mode: {mode_name} (raw: {mode_raw})"
                            )
                    break

        except Exception as e:
            _LOGGER.error(f"Failed to update mode select {self._zone_label}: {e}")

    def select_option(self, option: str) -> None:
        """Change the operating mode.

        Choosing Manual keeps the zone's current manual temperature; use the
        set_manual service to choose the temperature at the same time.
        """
        if self._device_id is None:
            _LOGGER.error(f"No device ID for zone {self._zone_label}")
            return

        mode_value = MODE_NAME_TO_VALUE.get(option)
        if mode_value is None:
            _LOGGER.error(f"Unknown mode: {option}")
            return

        self._api.authenticate()
        success = self._api.set_mode(self._device_id, mode_value)

        if success:
            self._attr_current_option = option
            _LOGGER.info(f"Set {self._zone_label} to {option}")
        else:
            _LOGGER.error(f"Failed to set {self._zone_label} to {option}")

    async def async_set_manual(
        self, preset: str | None = None, temperature: float | None = None
    ) -> None:
        """Service handler: switch to Manual at a preset level or temperature."""
        await self.hass.async_add_executor_job(self._set_manual, preset, temperature)

    def _set_manual(self, preset: str | None, temperature: float | None) -> None:
        if self._device_id is None:
            raise HomeAssistantError(f"No device ID for zone {self._zone_label}")

        if preset is not None:
            # Refresh so the preset uses the zone's current level temperature
            self.update()
            setpoint = self._device.get(PRESET_FIELDS[preset])
            if setpoint in (None, ""):
                raise HomeAssistantError(
                    f"{self._zone_label} has no {preset} temperature to copy"
                )
            setpoint = str(setpoint)
        else:
            setpoint = celsius_to_api(temperature)
            low = self._device.get("min_set_point")
            high = self._device.get("max_set_point")
            if low and high and not int(low) <= int(setpoint) <= int(high):
                raise HomeAssistantError(
                    f"{temperature}°C is outside {self._zone_label}'s allowed range "
                    f"({api_to_celsius(low)}–{api_to_celsius(high)}°C)"
                )

        self._api.authenticate()
        if not self._api.set_mode(self._device_id, MODE_MANUAL, setpoint):
            raise HomeAssistantError(f"Failed to set {self._zone_label} to Manual")

        self._attr_current_option = "Manual"
        _LOGGER.info(
            f"Set {self._zone_label} to Manual at {api_to_celsius(setpoint)}°C"
            + (f" ({preset})" if preset else "")
        )
