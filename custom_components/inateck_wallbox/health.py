"""Bounded observations for the options check and downloadable diagnostics.

No refresh, retry, subscription, transport, configuration update or device call.
Only fixed field keys, reason codes, booleans and counts leave this module.
"""

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_ENTITIES,
    CONF_ENTITY_BINDINGS,
    CONF_SOURCE_DEVICE,
    FIELDS,
    LOCAL_STATUSES,
)
from .policy import data_mode
from .source import CONVERTERS, is_esphome_device, retained_local_fields

FIELD_STATES = (
    "unassigned",
    "missing",
    "wrong_source",
    "disabled",
    "invalid_mapping",
    "not_running",
    "unavailable",
    "invalid_unit",
    "invalid_value",
    "waiting",
    "available",
)
CLOUD_STATUSES = (
    "disabled",
    "setup_required",
    "connecting",
    "waiting_for_device",
    "receiving",
    "no_device_data",
    "reconnecting",
    "reauth_required",
    "device_mismatch",
    "account_error",
    "retry_exhausted",
    "internal_error",
    "unknown",
)
LOCAL_CHECKS = (
    *LOCAL_STATUSES,
    "not_configured",
    "not_running",
    "mapping_problem",
    "invalid_reading",
)
ENERGY_CHECKS = ("not_configured", "unknown", "reported_problem", "no_problem_reported")


def _field_state(hass, field, device_id, mapping, bindings, local):
    if field.key not in mapping:
        return "unassigned"
    saved = mapping[field.key]
    if not isinstance(saved, str) or not saved:
        return "invalid_mapping"
    registry = er.async_get(hass)
    if bindings is None:
        entity = registry.async_get(saved)
    else:
        binding = bindings.get(field.key) if isinstance(bindings, dict) else None
        if not isinstance(binding, str):
            return "invalid_mapping"
        entity = registry.async_get(binding)
    if entity is None:
        return "missing"
    if entity.device_id != device_id or entity.domain != field.domain:
        return "wrong_source"
    if entity.disabled:
        return "disabled"
    if local is None:
        return "not_running"
    state = local.state(field.key) if field.key in local.fields else None
    if state is None:
        return "unavailable"
    if field.unit:
        unit = state.attributes.get("unit_of_measurement")
        if not isinstance(unit, str) or unit not in CONVERTERS[field.unit].VALID_UNITS:
            return "invalid_unit"
    if local.value(field.key) is None:
        return "invalid_value"
    return "available" if local.available(field.key) else "waiting"


def connection_report(hass, entry):
    """Take a new snapshot of existing evidence, including stopped entries."""
    runtime = (
        getattr(entry, "runtime_data", None)
        if entry.state is ConfigEntryState.LOADED
        else None
    )
    source = runtime.source if runtime else None
    local = source.local if source else None
    saved = entry.data.get(CONF_ENTITIES, {})
    mapping = saved if isinstance(saved, dict) else {}
    bindings = entry.data.get(CONF_ENTITY_BINDINGS)
    device_id = entry.data.get(CONF_SOURCE_DEVICE)
    assigned = bool(device_id or mapping)
    device_exists = isinstance(device_id, str) and is_esphome_device(hass, device_id)
    fields = {
        field.key: _field_state(hass, field, device_id, mapping, bindings, local)
        for field in FIELDS
    }
    structural = {"missing", "wrong_source", "disabled", "invalid_mapping"}
    if not assigned:
        local_status = "not_configured"
    elif (
        not device_exists
        or any(value in structural for value in fields.values())
        or any(fields[field.key] == "unassigned" for field in FIELDS if field.required)
    ):
        local_status = "mapping_problem"
    elif local is None:
        local_status = "not_running"
    elif any(value in {"invalid_unit", "invalid_value"} for value in fields.values()):
        local_status = "invalid_reading"
    else:
        local_status = local.health
        if local_status not in LOCAL_STATUSES:
            local_status = "source_unavailable"
    cloud = runtime.cloud if runtime else None
    cloud_status = cloud.status if cloud else "not_running"
    if cloud_status not in (*CLOUD_STATUSES, "not_running"):
        cloud_status = "unknown"
    energy = "not_configured"
    if "energy_problem" in mapping:
        energy = "unknown"
        if local and local.available("energy_problem"):
            energy = (
                "reported_problem"
                if local.value("energy_problem")
                else "no_problem_reported"
            )
    active = source.active_source if source else "none"
    if active not in ("local", "cloud", "none"):
        active = "none"
    fresh = bool(cloud and cloud.value("fresh"))
    if cloud_status == "receiving" and not fresh:
        cloud_status = "no_device_data"
    return {
        "runtime_available": runtime is not None,
        "mode": data_mode(entry),
        "active_source": active,
        "origin_linked": bool(entry.data.get("origin")),
        "local": {
            "status": local_status,
            "device_exists": device_exists,
            "fields": fields,
        },
        "cloud": {
            "status": cloud_status,
            "broker_connected": bool(cloud and cloud.broker_connected),
            "fresh": fresh,
        },
        "energy": energy,
        "retained_local_fields": list(retained_local_fields(entry)),
        "required_available": sum(
            fields[field.key] == "available" for field in FIELDS if field.required
        ),
        "optional_available": sum(
            fields[field.key] == "available" for field in FIELDS if not field.required
        ),
        "optional_assigned": sum(
            field.key in mapping for field in FIELDS if not field.required
        ),
        "field_counts": {
            state: sum(value == state for value in fields.values())
            for state in FIELD_STATES
        },
    }
