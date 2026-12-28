"""Fixed diagnostic fields; no names, source IDs, config entries or values."""

from homeassistant.config_entries import ConfigEntryState

from .const import BACKEND_ESPHOME, BACKEND_ORIGIN, CONF_BACKEND, CONF_FALLBACK
from .health import connection_report
from .policy import data_mode


async def async_get_config_entry_diagnostics(hass, entry):
    # Failed setup and unloading may leave no runtime. Even if a failed setup
    # left a partial one, it must not be presented as a running data source.
    runtime = (
        getattr(entry, "runtime_data", None)
        if entry.state is ConfigEntryState.LOADED
        else None
    )
    backend = entry.data.get(CONF_BACKEND)
    summary = {
        "schema_version": 8,
        "adapter": backend
        if backend in (BACKEND_ESPHOME, BACKEND_ORIGIN)
        else "unsupported",
        "entry_state": entry.state.value,
        "runtime_available": runtime is not None,
        "data_mode": data_mode(entry),
        "cloud_fallback": bool(entry.options.get(CONF_FALLBACK, False)),
        "read_only": True,
        "connection_check": connection_report(hass, entry),
        "origin_account": {
            "configured": bool(entry.data.get("origin")),
            "policy": "explicit_opt_in",
            "cloud_telemetry": "read_only",
        },
    }
    if runtime is None:
        return summary
    source = runtime.source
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
        **summary,
        "active_source": source.active_source,
        "local_status": source.local.health if source.local else "not_configured",
        "local_control": (
            runtime.control.diagnostic_summary()
            if runtime.control
            else {"status": "not_configured"}
        ),
        "cloud": {
            "enabled": bool(runtime.cloud._snapshot and runtime.cloud._snapshot[0]),
            "status": runtime.cloud.status,
            "broker_connected": runtime.cloud.broker_connected,
            "validated_replies": runtime.cloud.state.accepted,
            "rejected_messages": runtime.cloud.state.rejected,
            "read_publishes": runtime.cloud.read_publishes,
            "server_publishes": runtime.cloud.server_publishes,
            "http_reads": runtime.cloud.http_reads,
            "connection_attempts": runtime.cloud.connection_attempts,
        },
        "energy_quality": quality,
        "configured_fields": sorted(source.fields),
        "available_fields": sorted(
            key for key in source.fields if source.available(key)
        ),
    }
