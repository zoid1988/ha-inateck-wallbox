"""Inateck Wallbox alpha. The first adapter observes existing ESPHome data."""

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import entity_registry as er

from .const import (
    BACKEND_ESPHOME,
    CONF_BACKEND,
    CONF_ENTITIES,
    CONF_SOURCE_DEVICE,
    DOMAIN,
)
from .source import LocalSource, WallboxSource, is_esphome_device, valid_mapping

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


@dataclass
class WallboxRuntime:
    source: WallboxSource
    via_device_id: str | None = None


type WallboxConfigEntry = ConfigEntry[WallboxRuntime]


async def async_setup_entry(hass: HomeAssistant, entry: WallboxConfigEntry) -> bool:
    if entry.data.get(CONF_BACKEND) != BACKEND_ESPHOME:
        raise ConfigEntryError("This alpha supports the ESPHome observation adapter")
    device_id, mapping = entry.data[CONF_SOURCE_DEVICE], entry.data[CONF_ENTITIES]
    if not is_esphome_device(hass, device_id) or not valid_mapping(
        hass, device_id, mapping
    ):
        raise ConfigEntryError(
            "Configured ESPHome source or required entities are missing"
        )
    entry.runtime_data = WallboxRuntime(
        LocalSource(hass, device_id, dict(mapping)), device_id
    )
    # An explicitly removed optional mapping removes only our derived entity.
    registry = er.async_get(hass)
    active_ids = {f"{entry.entry_id}_{key}" for key in mapping}
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.platform == DOMAIN and entity.unique_id not in active_ids:
            registry.async_remove(entity.entity_id)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WallboxConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
