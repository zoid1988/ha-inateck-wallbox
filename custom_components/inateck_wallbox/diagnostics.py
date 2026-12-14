"""Fixed diagnostic fields; no names, source IDs, config entries or values."""

from .const import BACKEND_ESPHOME


async def async_get_config_entry_diagnostics(hass, entry):
    source = entry.runtime_data.source
    quality = "not_configured"
    if "energy_problem" in source.fields:
        quality = "unknown"
        if source.available("energy_problem"):
            quality = (
                "reported_problem"
                if source.value("energy_problem")
                else "no_problem_reported"
            )
    return {
        "schema_version": 2,
        "adapter": BACKEND_ESPHOME,
        "read_only": True,
        "origin_account": {
            "configured": bool(entry.data.get("origin")),
            "policy": "setup_only_on_demand",
            "cloud_telemetry": "not_implemented",
        },
        "energy_quality": quality,
        "configured_fields": sorted(source.fields),
        "available_fields": sorted(
            key for key in source.fields if source.available(key)
        ),
    }
