"""Observe existing HA entities. This adapter cannot issue any device command."""

import math
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import datetime
from typing import Protocol

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import (
    DurationConverter,
    ElectricCurrentConverter,
    ElectricPotentialConverter,
    EnergyConverter,
    PowerConverter,
    TemperatureConverter,
)

from .const import (
    CONF_BACKEND,
    CONF_ENTITIES,
    CONF_ENTITY_BINDINGS,
    CONF_RETAINED_FIELDS,
    CONF_SOURCE_DEVICE,
    FIELDS,
    FIELDS_BY_KEY,
    LOCAL_MAX_REPLY_AGE_SECONDS,
    SourceField,
)

UNAVAILABLE = {STATE_UNKNOWN, STATE_UNAVAILABLE}
CONVERTERS = {
    "W": PowerConverter,
    "A": ElectricCurrentConverter,
    "V": ElectricPotentialConverter,
    "°C": TemperatureConverter,
    "kWh": EnergyConverter,
    "s": DurationConverter,
}


def retained_local_fields(entry) -> tuple[str, ...]:
    """Fixed unavailable entity roles retained after deliberate local detachment."""
    saved = entry.data.get(CONF_RETAINED_FIELDS, [])
    if not isinstance(saved, list):
        return ()
    return tuple(key for key in (*FIELDS_BY_KEY, "local_status") if key in saved)


def source_configuration(entry):
    """In-memory topology comparison; account/session changes are independent."""
    return deepcopy(
        tuple(
            entry.data.get(key)
            for key in (
                CONF_BACKEND,
                CONF_SOURCE_DEVICE,
                CONF_ENTITIES,
                CONF_ENTITY_BINDINGS,
                CONF_RETAINED_FIELDS,
            )
        )
    )


def is_esphome_device(hass: HomeAssistant, device_id: str) -> bool:
    device = dr.async_get(hass).async_get(device_id)
    entry = (
        hass.config_entries.async_get_entry(device.config_entry_id) if device else None
    )
    return bool(entry and entry.domain == "esphome")


def source_entities(hass: HomeAssistant, device_id: str, domain: str) -> list[str]:
    return sorted(
        entity.entity_id
        for entity in er.async_entries_for_device(er.async_get(hass), device_id)
        if entity.device_id == device_id
        and entity.domain == domain
        and not entity.disabled
    )


def suggested_mapping(hass: HomeAssistant, device_id: str) -> dict[str, str]:
    result = {}
    for field in FIELDS:
        candidates = [
            entity.entity_id
            for entity in er.async_entries_for_device(er.async_get(hass), device_id)
            if entity.device_id == device_id
            and entity.domain == field.domain
            and not entity.disabled
            and (
                entity.original_name == field.original_name
                or entity.entity_id.endswith("_inateck_wallbox_" + field.suffix)
                or (
                    field.key.startswith("receiver_")
                    and entity.entity_id.endswith("_" + field.suffix)
                )
            )
        ]
        if len(candidates) == 1:
            result[field.key] = candidates[0]
    return result


def mapping_errors(
    hass: HomeAssistant, device_id: str, mapping: dict, *, check_units: bool = False
) -> dict[str, str]:
    """Explain selection errors without requiring live readings or guessing identity.

    Unit checks are setup-only. An offline source with no unit can still be
    configured, and existing runtime mappings keep their structural contract.
    """
    if not isinstance(mapping, dict) or set(mapping) - FIELDS_BY_KEY.keys():
        return {"base": "invalid_entities"}
    errors = {}
    registry = er.async_get(hass)
    selected = {}
    for field in FIELDS:
        value = mapping.get(field.key)
        if field.key not in mapping:
            if field.required:
                errors[field.key] = "mapping_required"
            continue
        if not isinstance(value, str) or not value:
            errors[field.key] = "mapping_selection"
            continue
        entity = registry.async_get(value)
        if entity is None:
            errors[field.key] = "mapping_missing"
        elif entity.device_id != device_id:
            errors[field.key] = "mapping_device"
        elif entity.domain != field.domain:
            errors[field.key] = "mapping_domain"
        elif entity.disabled:
            errors[field.key] = "mapping_disabled"
        else:
            selected.setdefault(value, []).append(field.key)
    for keys in selected.values():
        if len(keys) > 1:
            errors.update({key: "mapping_duplicate" for key in keys})
    if check_units:
        for field in FIELDS:
            if field.key not in mapping or field.key in errors or not field.unit:
                continue
            state = hass.states.get(mapping[field.key])
            if state is None:
                continue
            unit = state.attributes.get("unit_of_measurement")
            if unit is None and (
                state.state in UNAVAILABLE or state.attributes.get("restored")
            ):
                continue
            if (
                not isinstance(unit, str)
                or unit not in CONVERTERS[field.unit].VALID_UNITS
            ):
                errors[field.key] = "mapping_unit_" + field.device_class
    return errors


def valid_mapping(hass: HomeAssistant, device_id: str, mapping: dict) -> bool:
    return not mapping_errors(hass, device_id, mapping)


def mapping_bindings(hass: HomeAssistant, mapping: dict[str, str]) -> dict[str, str]:
    """Store stable registry identities, never a guess based on a reused name."""
    registry = er.async_get(hass)
    return {key: registry.async_get(entity_id).id for key, entity_id in mapping.items()}


def resolve_mapping(
    hass: HomeAssistant, device_id: str, mapping: dict, bindings: dict | None
) -> dict[str, str] | None:
    """Follow renames, including while unloaded; refuse missing/replaced sources."""
    if not valid_mapping(hass, device_id, mapping) and bindings is None:
        return None
    if bindings is None:
        return dict(mapping)
    if not isinstance(mapping, dict) or not isinstance(bindings, dict):
        return None
    if set(mapping) != set(bindings):
        return None
    registry = er.async_get(hass)
    resolved = {}
    for key, registry_id in bindings.items():
        if not isinstance(registry_id, str):
            return None
        entity = registry.async_get(registry_id)
        if entity is None or entity.id != registry_id:
            return None
        resolved[key] = entity.entity_id
    return resolved if valid_mapping(hass, device_id, resolved) else None


class WallboxSource(Protocol):
    """One read-only entity interface for local and future Origin adapters."""

    @property
    def fields(self) -> tuple[str, ...]: ...
    def available(self, key: str) -> bool: ...
    def value(self, key: str) -> str | float | bool | None: ...
    def async_subscribe(
        self, key: str, listener: Callable[[], None]
    ) -> Callable[[], None]: ...


@dataclass
class LocalSource:
    hass: HomeAssistant
    device_id: str
    mapping: dict[str, str]
    bindings: dict[str, str]
    _gate_was_bad: bool = dataclass_field(default=False, init=False)
    _recover_after: datetime | None = dataclass_field(default=None, init=False)

    def recovery_checkpoint(self) -> tuple[str, bool, datetime | None, datetime]:
        """Only a small in-memory marker; no subscriptions or entity objects."""
        return self.device_id, self._gate_was_bad, self._recover_after, dt_util.utcnow()

    def restore_recovery(
        self, checkpoint: tuple[str, bool, datetime | None, datetime]
    ) -> None:
        """Reloading this integration is not a new charger measurement."""
        if checkpoint[0] == self.device_id:
            self._gate_was_bad, self._recover_after = checkpoint[1:3]
            for key in (
                "connection",
                "receiver_connection",
                "receiver_confirmed",
                "reply_age",
            ):
                if key in self.mapping and (state := self.state(key)):
                    # State OR attribute changes can hide a fault while no
                    # listener was installed (e.g. restored=True or wrong unit).
                    # Identical reports alone do not change last_updated.
                    if state.last_updated > checkpoint[3]:
                        self._recover_after = max(
                            self._recover_after or state.last_updated,
                            state.last_updated,
                        )

    @property
    def fields(self) -> tuple[str, ...]:
        return tuple(self.mapping)

    def value(self, key: str) -> str | float | bool | None:
        field = FIELDS_BY_KEY[key]
        state = self.state(key)
        if state is None:
            return None
        if field.domain == "binary_sensor":
            return (
                state.state == STATE_ON
                if state.state in (STATE_ON, STATE_OFF)
                else None
            )
        return self.numeric_value(field) if field.unit else state.state

    def async_subscribe(
        self, key: str, listener: Callable[[], None]
    ) -> Callable[[], None]:
        entities = {self.mapping[key]}
        if FIELDS_BY_KEY[key].requires_connection:
            entities.update(
                self.mapping[k]
                for k in (
                    "connection",
                    "receiver_connection",
                    "receiver_confirmed",
                    "reply_age",
                )
                if k in self.mapping
            )

        @callback
        def changed(event: Event) -> None:
            state = event.data.get("new_state")
            if event.data["entity_id"] in {
                self.mapping.get(k)
                for k in ("connection", "receiver_connection", "receiver_confirmed")
            } and (
                state is None
                or state.state != STATE_ON
                or state.attributes.get("restored")
            ):
                # Preserve even a rapid off/on sequence queued before callbacks.
                self._gate_was_bad = True
            self._sync_gate(state.last_updated if state else dt_util.utcnow())
            listener()

        return async_track_state_change_event(self.hass, entities, changed)

    def state(self, key: str) -> State | None:
        if not is_esphome_device(self.hass, self.device_id):
            return None
        entity = er.async_get(self.hass).async_get(self.mapping[key])
        if (
            entity is None
            or entity.id != self.bindings[key]
            or entity.device_id != self.device_id
            or entity.disabled
        ):
            return None
        state = self.hass.states.get(self.mapping[key])
        return (
            state
            if state
            and state.state not in UNAVAILABLE
            and not state.attributes.get("restored")
            else None
        )

    def available(self, key: str) -> bool:
        field = FIELDS_BY_KEY[key]
        if field.requires_connection:
            if self._sync_gate() is not None:
                return False
            if not self._reported_after_recovery(key):
                return False
        return self._value_available(key)

    def _value_available(self, key: str) -> bool:
        field = FIELDS_BY_KEY[key]
        if self.state(key) is None:
            return False
        if field.domain == "binary_sensor":
            return self.value(key) is not None
        return (
            FIELDS_BY_KEY[key].unit is None
            or self.numeric_value(FIELDS_BY_KEY[key]) is not None
        )

    def reply_age(self) -> float | None:
        """Age of a verified reply plus elapsed time since the ESP age report.

        Measurement last_changed is deliberately irrelevant. Unchanged reports
        refresh last_reported; a frozen age sensor must still become stale.
        """
        if "reply_age" not in self.mapping:
            return None
        state = self.state("reply_age")
        age = self.numeric_value(FIELDS_BY_KEY["reply_age"])
        if state is None or age is None or age < 0:
            return None
        elapsed = (dt_util.utcnow() - state.last_reported).total_seconds()
        return age + elapsed if elapsed >= 0 else None

    def _gate_problem(self) -> str | None:
        if "receiver_connection" in self.mapping:
            state = self.state("receiver_connection")
            if state is None or state.state != STATE_ON:
                return "receiver_unavailable"
        if "receiver_confirmed" in self.mapping:
            state = self.state("receiver_confirmed")
            if state is None or state.state != STATE_ON:
                return "receiver_unconfirmed"
        if "connection" in self.mapping:
            state = self.state("connection")
            if state is None or state.state not in (STATE_ON, STATE_OFF):
                return "connection_unknown"
            if state.state == STATE_OFF:
                return "wallbox_disconnected"
        if "reply_age" in self.mapping:
            age = self.reply_age()
            if age is None:
                return "freshness_unknown"
            if age > LOCAL_MAX_REPLY_AGE_SECONDS:
                return "stale"
        return None

    def _sync_gate(self, recovered_at: datetime | None = None) -> str | None:
        problem = self._gate_problem()
        if problem:
            self._gate_was_bad = True
        elif self._gate_was_bad:
            anchors = [recovered_at or dt_util.utcnow()]
            for key in (
                "connection",
                "receiver_connection",
                "receiver_confirmed",
                "reply_age",
            ):
                if key in self.mapping and (state := self.state(key)):
                    anchors.append(
                        state.last_reported
                        if key == "reply_age"
                        else state.last_changed
                    )
            self._recover_after = max(anchors)
            self._gate_was_bad = False
        return problem

    def _reported_after_recovery(self, key: str) -> bool:
        state = self.state(key)
        return bool(
            state
            and (
                self._recover_after is None
                or state.last_reported >= self._recover_after
            )
        )

    @property
    def health(self) -> str:
        """Describe observed evidence, without guessing charger power or cause."""
        if not is_esphome_device(self.hass, self.device_id):
            return "source_unavailable"
        if problem := self._sync_gate():
            return problem
        if not all(self._value_available(k) for k in ("status", "power")):
            return "source_unavailable"
        if not all(self._reported_after_recovery(k) for k in ("status", "power")):
            return "waiting_for_data"
        return "receiving" if "reply_age" in self.mapping else "freshness_unmonitored"

    def numeric_value(self, field: SourceField) -> float | None:
        state = self.state(field.key)
        if state is None:
            return None
        try:
            value = float(state.state)
            unit = state.attributes.get("unit_of_measurement")
            converter = CONVERTERS[field.unit]
            if not math.isfinite(value) or unit not in converter.VALID_UNITS:
                return None
            converted = converter.convert(value, unit, field.unit)
            return converted if math.isfinite(converted) else None
        except ValueError, TypeError, OverflowError:
            return None
