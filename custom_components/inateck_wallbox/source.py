"""Observe existing HA entities. This adapter cannot issue any device command."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util.unit_conversion import (
    ElectricCurrentConverter,
    ElectricPotentialConverter,
    EnergyConverter,
    PowerConverter,
    TemperatureConverter,
)

from .const import FIELDS, FIELDS_BY_KEY, SourceField

UNAVAILABLE = {STATE_UNKNOWN, STATE_UNAVAILABLE}
CONVERTERS = {
    "W": PowerConverter,
    "A": ElectricCurrentConverter,
    "V": ElectricPotentialConverter,
    "°C": TemperatureConverter,
    "kWh": EnergyConverter,
}


def is_esphome_device(hass: HomeAssistant, device_id: str) -> bool:
    device = dr.async_get(hass).async_get(device_id)
    entry = (
        hass.config_entries.async_get_entry(device.config_entry_id) if device else None
    )
    return bool(entry and entry.domain == "esphome")


def source_entities(hass: HomeAssistant, device_id: str, domain: str) -> list[str]:
    return sorted(
        entity.entity_id
        for entity in er.async_get(hass).entities.values()
        if entity.device_id == device_id
        and entity.domain == domain
        and not entity.disabled
    )


def suggested_mapping(hass: HomeAssistant, device_id: str) -> dict[str, str]:
    result = {}
    for field in FIELDS:
        candidates = [
            entity.entity_id
            for entity in er.async_get(hass).entities.values()
            if entity.device_id == device_id
            and entity.domain == field.domain
            and not entity.disabled
            and (
                entity.original_name == field.original_name
                or entity.entity_id.endswith("_inateck_wallbox_" + field.suffix)
            )
        ]
        if len(candidates) == 1:
            result[field.key] = candidates[0]
    return result


def valid_mapping(hass: HomeAssistant, device_id: str, mapping: dict) -> bool:
    if not isinstance(mapping, dict) or set(mapping) - FIELDS_BY_KEY.keys():
        return False
    if not all(isinstance(value, str) for value in mapping.values()) or len(
        set(mapping.values())
    ) != len(mapping):
        return False
    for field in FIELDS:
        if field.key not in mapping:
            if field.required:
                return False
            continue
        if mapping[field.key] not in source_entities(hass, device_id, field.domain):
            return False
    return True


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
        if FIELDS_BY_KEY[key].requires_connection and "connection" in self.mapping:
            entities.add(self.mapping["connection"])

        @callback
        def changed(event: Event) -> None:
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
        if field.requires_connection and "connection" in self.mapping:
            connection = self.state("connection")
            if connection is None or connection.state != STATE_ON:
                return False
        if self.state(key) is None:
            return False
        if field.domain == "binary_sensor":
            return self.value(key) is not None
        return (
            FIELDS_BY_KEY[key].unit is None
            or self.numeric_value(FIELDS_BY_KEY[key]) is not None
        )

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
