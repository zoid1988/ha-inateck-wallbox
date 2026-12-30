"""Inateck Wallbox read-only integration with local and Origin data sources."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .cloud import CloudSource
from .cloud_entity import CLOUD_FIELDS
from .const import (
    BACKEND_ESPHOME,
    BACKEND_ORIGIN,
    CONF_BACKEND,
    CONF_ENTITIES,
    CONF_ENTITY_BINDINGS,
    CONF_FALLBACK,
    CONF_IDENTITY,
    CONF_SOURCE_DEVICE,
    DOMAIN,
    FIELDS_BY_KEY,
    MODE_CLOUD,
    MODE_LOCAL_PREFERRED,
)
from .control import LocalControls
from .identity import origin_identity
from .journal import KEY_PREFIX, ChargingJournal, register_export
from .journal_sensor import JOURNAL_FIELDS
from .policy import SelectedSource, data_mode
from .source import (
    LocalSource,
    WallboxSource,
    is_esphome_device,
    mapping_bindings,
    resolve_mapping,
    source_configuration,
)
from .source_issue import async_update_source_issue

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SELECT]
RECOVERY_CHECKPOINTS = f"{DOMAIN}_local_recovery"


@dataclass
class WallboxRuntime:
    source: WallboxSource
    via_device_id: str | None = None
    cloud: CloudSource | None = None
    control: LocalControls | None = None
    unsubscribe: Callable[[], None] | None = None
    request_reload: Callable[[], None] | None = None
    journal: ChargingJournal | None = None


type WallboxConfigEntry = ConfigEntry[WallboxRuntime]


async def async_setup_entry(hass: HomeAssistant, entry: WallboxConfigEntry) -> bool:
    backend = entry.data.get(CONF_BACKEND)
    if backend not in (BACKEND_ESPHOME, BACKEND_ORIGIN):
        raise ConfigEntryError("Unsupported wallbox adapter")
    link = entry.data.get("origin", {})
    if (
        isinstance(link, dict)
        and isinstance(link.get("auth_id"), str)
        and link["auth_id"]
    ):
        identity = origin_identity(link["auth_id"])
        if entry.data.get(CONF_IDENTITY) not in (None, identity):
            raise ConfigEntryError("Stored wallbox identity mismatch")
        if CONF_IDENTITY not in entry.data:
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_IDENTITY: identity}
            )
    async_update_source_issue(hass, entry)
    device_id = entry.data.get(CONF_SOURCE_DEVICE)
    local = None
    mapping, bindings = {}, {}
    if device_id is not None:
        mapping = resolve_mapping(
            hass,
            device_id,
            entry.data.get(CONF_ENTITIES, {}),
            entry.data.get(CONF_ENTITY_BINDINGS),
        )
        if not is_esphome_device(hass, device_id) or mapping is None:
            saved = entry.data.get(CONF_ENTITIES, {})
            bindings = entry.data.get(CONF_ENTITY_BINDINGS, {})
            can_fallback = data_mode(entry) == MODE_CLOUD or (
                data_mode(entry) == MODE_LOCAL_PREFERRED
                and entry.options.get(CONF_FALLBACK, False)
            )
            if not (
                can_fallback
                and entry.data.get("origin")
                and isinstance(saved, dict)
                and isinstance(bindings, dict)
                and set(saved) == set(bindings)
                and set(saved) <= FIELDS_BY_KEY.keys()
                and {"status", "power"} <= set(saved)
                and all(
                    isinstance(v, str) for v in (*saved.values(), *bindings.values())
                )
            ):
                raise ConfigEntryError(
                    "Configured ESPHome source or required entities are missing"
                )
            mapping = dict(saved)
        else:
            bindings = mapping_bindings(hass, mapping)
            hass.config_entries.async_update_entry(
                entry,
                data={
                    **entry.data,
                    CONF_ENTITIES: mapping,
                    CONF_ENTITY_BINDINGS: bindings,
                },
            )
        local = LocalSource(hass, device_id, dict(mapping), bindings)
        if checkpoint := hass.data.get(RECOVERY_CHECKPOINTS, {}).get(entry.entry_id):
            local.restore_recovery(checkpoint)
    elif backend == BACKEND_ESPHOME:
        raise ConfigEntryError("Configured ESPHome source is missing")
    cloud = CloudSource(hass, entry)
    source = SelectedSource(hass, entry, local, cloud)
    control = LocalControls(hass, entry) if device_id else None
    runtime = WallboxRuntime(source, device_id, cloud, control)
    initial_source_config = source_configuration(entry)
    entry.runtime_data = runtime
    register_export(hass)
    runtime.journal = ChargingJournal(hass, entry, source)
    await runtime.journal.async_load()
    # An explicitly removed optional mapping removes only our derived entity.
    registry = er.async_get(hass)
    active_ids = {f"{entry.entry_id}_{key}" for key in source.fields}
    active_ids.update(
        f"{entry.entry_id}_control_{key}"
        for key in ("start", "stop", "current", "status")
    )
    if runtime.journal.visible:
        active_ids.update(f"{entry.entry_id}_{key}" for key in JOURNAL_FIELDS)
    active_ids.update(f"{entry.entry_id}_cloud_{field.key}" for field in CLOUD_FIELDS)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.platform == DOMAIN and entity.unique_id not in active_ids:
            registry.async_remove(entity.entity_id)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def registry_updated(event):
        async_update_source_issue(hass, entry)
        if event.data.get("action") != "update" or "old_entity_id" not in event.data:
            return
        entity = registry.async_get(event.data["entity_id"])
        if entity is None or entity.id not in bindings.values():
            return
        current = resolve_mapping(hass, device_id, entry.data[CONF_ENTITIES], bindings)
        if current is None or current == entry.data[CONF_ENTITIES]:
            return
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_ENTITIES: current}
        )

    # Registry IDs also resolve a rename made while this listener was unloaded.
    # Filter by stable identity, so rapid repeated renames cannot be missed.
    unsubscribe_callbacks = [
        hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, registry_updated),
        hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, registry_updated),
    ]

    def runtime_is_current() -> bool:
        return (
            hass.config_entries.async_get_entry(entry.entry_id) is entry
            and getattr(entry, "runtime_data", None) is runtime
        )

    @callback
    def request_reload():
        if runtime_is_current():
            hass.config_entries.async_schedule_reload(entry.entry_id)

    runtime.request_reload = request_reload

    async def updated(hass, entry):
        # A queued or suspended update can outlive unload/reload of this entry.
        if not runtime_is_current():
            return
        if source_configuration(entry) != initial_source_config:
            # Source/device/field changes replace the adapter; policy/account
            # changes only refresh its existing source selection.
            request_reload()
            return
        async_update_source_issue(hass, entry)
        await runtime.source.async_refresh()
        if runtime.control and runtime_is_current():
            await runtime.control.async_refresh()

    async def shutdown(event):
        # A suspended stop listener must never switch to a replacement runtime.
        await runtime.journal.async_stop()
        if runtime.control:
            await runtime.control.async_stop()
        await runtime.source.async_stop()

    unsubscribe_callbacks.extend(
        (
            entry.add_update_listener(updated),
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, shutdown),
        )
    )

    @callback
    def unsubscribe():
        # HA may skip its normal unload cleanup after a platform failure.
        # The same cleanup can safely run from normal unload or entry removal.
        while unsubscribe_callbacks:
            unsubscribe_callbacks.pop()()

    runtime.unsubscribe = unsubscribe
    entry.async_on_unload(unsubscribe)
    if control:
        await control.async_start()
    await entry.runtime_data.source.async_start()
    await runtime.journal.async_start()
    _clear_checkpoint(hass, entry.entry_id)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WallboxConfigEntry) -> bool:
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.journal.async_stop()
        if local := entry.runtime_data.source.local:
            hass.data.setdefault(RECOVERY_CHECKPOINTS, {})[entry.entry_id] = (
                local.recovery_checkpoint()
            )
        if entry.runtime_data.control:
            await entry.runtime_data.control.async_stop()
        await entry.runtime_data.source.async_stop()
        return True
    return False


@callback
def _clear_checkpoint(hass, entry_id):
    if saved := hass.data.get(RECOVERY_CHECKPOINTS):
        saved.pop(entry_id, None)
        if not saved:
            hass.data.pop(RECOVERY_CHECKPOINTS, None)


async def async_remove_entry(hass: HomeAssistant, entry: WallboxConfigEntry) -> None:
    _clear_checkpoint(hass, entry.entry_id)
    if runtime := getattr(entry, "runtime_data", None):
        try:
            if runtime.unsubscribe:
                runtime.unsubscribe()
            if runtime.control:
                await runtime.control.async_stop()
        finally:
            try:
                await runtime.source.async_stop()
            finally:
                if runtime.journal:
                    await runtime.journal.async_remove()
    # Normal unload clears runtime_data before HA invokes entry removal.
    await Store(hass, 1, KEY_PREFIX + entry.entry_id).async_remove()
