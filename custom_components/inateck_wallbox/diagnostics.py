"""Fixed diagnostic fields; no names, source IDs, config entries or values."""

from .const import BACKEND_ESPHOME


async def async_get_config_entry_diagnostics(hass, entry):
    source = entry.runtime_data.source
    return {
        "schema_version": 1,
        "adapter": BACKEND_ESPHOME,
        "read_only": True,
        "configured_fields": sorted(source.fields),
        "available_fields": sorted(
            key for key in source.fields if source.available(key)
        ),
    }
