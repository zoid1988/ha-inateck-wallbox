"""Fixed diagnostic fields; no names, source IDs, config entries or values."""

from .const import CONF_BACKEND, CONF_FALLBACK
from .policy import data_mode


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
        "schema_version": 6,
        "adapter": entry.data[CONF_BACKEND],
        "data_mode": data_mode(entry),
        "active_source": source.active_source,
        "local_status": source.local.health if source.local else "not_configured",
        "cloud_fallback": bool(entry.options.get(CONF_FALLBACK, False)),
        "read_only": True,
        "local_control": (
            entry.runtime_data.control.diagnostic_summary()
            if entry.runtime_data.control
            else {"status": "not_configured"}
        ),
        "origin_account": {
            "configured": bool(entry.data.get("origin")),
            "policy": "explicit_opt_in",
            "cloud_telemetry": "read_only",
        },
        "cloud": {
            "enabled": bool(
                entry.runtime_data.cloud._snapshot
                and entry.runtime_data.cloud._snapshot[0]
            ),
            "status": entry.runtime_data.cloud.status,
            "broker_connected": entry.runtime_data.cloud.broker_connected,
            "validated_replies": entry.runtime_data.cloud.state.accepted,
            "rejected_messages": entry.runtime_data.cloud.state.rejected,
            "read_publishes": entry.runtime_data.cloud.read_publishes,
            "server_publishes": entry.runtime_data.cloud.server_publishes,
            "http_reads": entry.runtime_data.cloud.http_reads,
            "connection_attempts": entry.runtime_data.cloud.connection_attempts,
        },
        "energy_quality": quality,
        "configured_fields": sorted(source.fields),
        "available_fields": sorted(
            key for key in source.fields if source.available(key)
        ),
    }
