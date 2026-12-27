"""Repair structural source assignments; temporary radio loss is not a repair."""

from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir

from .const import (
    BACKEND_ESPHOME,
    CONF_BACKEND,
    CONF_ENTITIES,
    CONF_ENTITY_BINDINGS,
    CONF_SOURCE_DEVICE,
    DOMAIN,
    MODE_CLOUD,
)
from .policy import data_mode
from .source import is_esphome_device, resolve_mapping


def source_issue_id(entry_id: str) -> str:
    return "local_source_" + entry_id


@callback
def async_update_source_issue(hass, entry) -> bool:
    """Keep one entry-bound issue until the saved assignment is usable again.

    Registry identity and enabled state matter, not current sensor readings.
    Choosing cloud-only deliberately does not require the old local source.
    Recreating an issue preserves the existing ignored state in HA.
    """
    device_id = entry.data.get(CONF_SOURCE_DEVICE)
    required = data_mode(entry) != MODE_CLOUD and (
        device_id is not None or entry.data.get(CONF_BACKEND) == BACKEND_ESPHOME
    )
    valid = (
        isinstance(device_id, str)
        and is_esphome_device(hass, device_id)
        and resolve_mapping(
            hass,
            device_id,
            entry.data.get(CONF_ENTITIES, {}),
            entry.data.get(CONF_ENTITY_BINDINGS),
        )
        is not None
    )
    issue_id = source_issue_id(entry.entry_id)
    if not required or valid:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return False
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        config_entry_id=entry.entry_id,
        data={"entry_id": entry.entry_id},
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="local_source",
        translation_placeholders={"name": entry.title},
        learn_more_url="https://github.com/zoid1988/ha-inateck-wallbox/blob/main/docs/local-setup.md",
    )
    return True
