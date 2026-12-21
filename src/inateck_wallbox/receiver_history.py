"""Read saved HA history into conservative receiver evidence; no network I/O."""

import argparse
import json
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .receiver_health import (
    MAX_INPUT_BYTES,
    MAX_SAMPLES,
    MAX_WINDOW_SECONDS,
    ReceiverObservation,
    assess_receiver,
)

MAX_HISTORY_ROWS = 100_000
MAX_SERIES = 1_000
ROLES = ("health", "rounds", "uptime", "internal_free", "internal_block")
ENTITY_ID = re.compile(r"[a-z][a-z0-9_]*\.[a-z0-9_]+\Z")
NUMERIC_STATE = re.compile(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\Z")


def _entity(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= 255
        and bool(ENTITY_ID.fullmatch(value))
    )


@dataclass(frozen=True)
class HistoryEntities:
    """Explicit source roles; identities never enter the returned report."""

    health: str
    rounds: str
    uptime: str | None = None
    internal_free: str | None = None
    internal_block: str | None = None

    def __post_init__(self) -> None:
        values = [getattr(self, name) for name in ROLES]
        if not _entity(self.health) or not _entity(self.rounds):
            raise ValueError("Invalid required history source")
        selected = [value for value in values if value is not None]
        if any(not _entity(value) for value in selected) or len(set(selected)) != len(
            selected
        ):
            raise ValueError("Invalid or repeated history source")

    def selected(self) -> dict[str, str]:
        return {
            value: name for name in ROLES if (value := getattr(self, name)) is not None
        }


def _timestamp(value: object) -> datetime:
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        raise ValueError("Invalid history timestamp")
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError()
        return parsed.astimezone(UTC)
    except (ValueError, OverflowError):
        raise ValueError("Invalid history timestamp") from None


def _value(role: str, row: dict) -> bool | int | float | None:
    value = row.get("state")
    if "state" not in row or (value is not None and not isinstance(value, str)):
        raise ValueError("Invalid history state")
    attributes = row.get("attributes", {})
    if not isinstance(attributes, dict):
        raise TypeError("Invalid history attributes")
    if "restored" in attributes and attributes["restored"] is not False:
        return None
    if role == "health":
        return {"on": True, "off": False}.get(value)
    if value is None or len(value) > 64 or not NUMERIC_STATE.fullmatch(value):
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    if not number.is_finite() or not 0 <= number <= 2**53:
        return None
    if role == "uptime":
        result = float(number)
        return result if math.isfinite(result) else None
    # Do not round a fractional counter or lose an integer above float precision.
    return int(number) if number == number.to_integral_value() else None


def assess_ha_history(
    history: object,
    *,
    entities: HistoryEntities,
    start: str,
    end: str,
    timeout: float = 90,
) -> dict:
    """Join only recorded state events, never fabricate periodic observations.

    HA minimal-response rows inherit the first row's entity ID. Same-time
    updates from separate sources are applied together. Leading context values
    seed an unknown baseline; a true flag alone never proves delivery. Events
    outside the requested window are not credited as progress within it.
    """
    if not isinstance(entities, HistoryEntities):
        raise TypeError("HistoryEntities required")
    since, until = _timestamp(start), _timestamp(end)
    duration = (until - since).total_seconds()
    if not 0 < duration <= MAX_WINDOW_SECONDS:
        raise ValueError("Invalid history window")
    if type(history) is not list or len(history) > MAX_SERIES:
        raise ValueError("Invalid history series")

    selected = entities.selected()
    found: set[str] = set()
    seen: set[str] = set()
    baseline = dict.fromkeys(ROLES)
    events: dict[float, dict] = {}
    row_count = 0
    for series in history:
        if type(series) is not list:
            raise ValueError("Invalid history series")
        row_count += len(series)
        if row_count > MAX_HISTORY_ROWS:
            raise ValueError("History row limit exceeded")
        if not series:
            continue
        if any(type(row) is not dict for row in series):
            raise ValueError("Invalid history row")
        entity = series[0].get("entity_id")
        if not _entity(entity) or entity in seen:
            raise ValueError("Invalid or repeated history series")
        seen.add(entity)
        role = selected.get(entity)
        if role is None:
            continue
        previous = None
        for row in series:
            if row.get("entity_id", entity) != entity:
                raise ValueError("Mixed history identities")
            at = _timestamp(row.get("last_updated", row.get("last_changed")))
            if (
                "last_updated" in row
                and "last_changed" in row
                and _timestamp(row["last_changed"]) > at
            ):
                raise ValueError("Inconsistent history timestamps")
            if previous is not None and at <= previous:
                raise ValueError("History source must be strictly ordered")
            previous = at
            value = _value(role, row)
            if at <= until:
                found.add(role)
            if at < since:
                baseline[role] = value
            elif at <= until:
                events.setdefault((at - since).total_seconds(), {})[role] = value

    if len(set(events) | {0.0}) > MAX_SAMPLES:
        raise ValueError("Reconstructed observation limit exceeded")
    latest = baseline.copy()
    observations = []
    for at in sorted(set(events) | {0.0}):
        latest.update(events.get(at, {}))
        observations.append(ReceiverObservation(at=at, **latest))
    report = assess_receiver(observations, end=duration, timeout=timeout)
    report.update(
        source_kind="reconstructed_ha_state_history",
        missing_history_roles=sorted(set(selected.values()) - found),
        collection_limits=[
            "State history is not a continuous collector log; no periodic samples are invented.",
            "Carried-forward values are recorded states, not fresh measurements of every source.",
            "Short interruptions and reboots hidden inside gaps may be missed.",
            "This report does not certify 24-hour continuity or identify a fault cause.",
        ],
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Assess a saved HA history export; no device access."
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--health", required=True)
    parser.add_argument("--rounds", required=True)
    parser.add_argument("--uptime")
    parser.add_argument("--internal-free")
    parser.add_argument("--internal-block")
    parser.add_argument("--timeout", type=float, default=90)
    args = parser.parse_args()
    try:
        with args.input.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("History file limit exceeded")
        report = assess_ha_history(
            json.loads(raw),
            entities=HistoryEntities(
                args.health,
                args.rounds,
                args.uptime,
                args.internal_free,
                args.internal_block,
            ),
            start=args.start,
            end=args.end,
            timeout=args.timeout,
        )
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        parser.exit(2, "Invalid HA receiver history file.\n")
    print(json.dumps(report, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
