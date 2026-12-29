"""Bounded charging observations and exact counter accounting; no I/O or control."""

import csv
import io
import re
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from zoneinfo import ZoneInfo

MAX_RECORDS = 500
MAX_TARIFFS = 64
MAX_GAP = 90
ISSUES = {
    "start_unobserved",
    "data_gap",
    "restart",
    "disabled",
    "settings_changed",
    "source_changed",
    "energy_unavailable",
    "counter_reset",
    "energy_problem",
    "energy_not_enabled",
    "tariff_missing",
    "tariff_boundary",
    "calendar_boundary",
    "month_boundary",
    "counter_after_activity",
    "counter_jump",
    "retention_limit",
    "record_limit",
}
ENERGY_ISSUES = ISSUES - {
    "tariff_missing",
    "tariff_boundary",
    "calendar_boundary",
    "month_boundary",
}


def number(value, maximum=Decimal(1000000000), *, places=9):
    if isinstance(value, bool) or value is None or len(str(value)) > 64:
        return None
    try:
        result = Decimal(str(value))
        if isinstance(value, float) and result.is_finite():
            if not 0 <= result <= maximum:
                return None
            normalized = result.quantize(Decimal(1).scaleb(-places))
            if normalized == 0 and result != 0:
                return None
            result = normalized
        return (
            result
            if result.is_finite()
            and result.as_tuple().exponent >= -places
            and 0 <= result <= maximum
            else None
        )
    except InvalidOperation, ValueError:
        return None


def stamp(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("aware_timestamp_required")
    return value.astimezone(UTC)


def iso(value):
    return stamp(value).isoformat()


class Journal:
    def __init__(self, timezone="UTC", currency="EUR"):
        ZoneInfo(timezone)
        self.settings = {
            "enabled": False,
            "use_energy": False,
            "threshold_w": 50,
            "idle_minutes": 5,
            "timezone": timezone,
            "currency": currency,
        }
        self.settings_revision = 0
        self.records = []
        self.tariffs = []
        self.current = None
        self.previous = None
        self.truncated_before = None

    def configure(self, values, now):
        candidate = {**self.settings, **values}
        if (
            set(candidate) != set(self.settings)
            or type(candidate["enabled"]) is not bool
            or type(candidate["use_energy"]) is not bool
            or type(candidate["threshold_w"]) is not int
            or not 1 <= candidate["threshold_w"] <= 5000
            or type(candidate["idle_minutes"]) is not int
            or not 1 <= candidate["idle_minutes"] <= 60
            or not re.fullmatch(r"[A-Z]{3}", candidate["currency"])
            or candidate["timezone"] != self.settings["timezone"]
        ):
            raise ValueError("invalid_settings")
        if candidate["currency"] != self.settings["currency"] and (
            self.records or self.current or self.tariffs
        ):
            raise ValueError("currency_locked")
        if candidate != self.settings:
            self.finish("settings_changed" if candidate["enabled"] else "disabled")
            self.previous = None
            self.settings = candidate
            self.settings_revision += 1
        self.prune(now)

    def add_tariff(self, day, price, now):
        day = date.fromisoformat(day).isoformat()
        value = number(price, Decimal(10000))
        if value is None:
            raise ValueError("invalid_price")
        today = stamp(now).astimezone(ZoneInfo(self.settings["timezone"])).date()
        if date.fromisoformat(day) < today:
            raise ValueError("tariff_history_locked")
        if day == today.isoformat() and (self.records or self.current):
            raise ValueError("tariff_history_locked")
        if len(self.tariffs) >= MAX_TARIFFS and not any(
            t["day"] == day for t in self.tariffs
        ):
            raise ValueError("tariff_limit")
        self.tariffs = sorted(
            [t for t in self.tariffs if t["day"] != day]
            + [{"day": day, "price": str(value)}],
            key=lambda t: t["day"],
        )
        self.settings_revision += 1

    def _day(self, when):
        return (
            stamp(when)
            .astimezone(ZoneInfo(self.settings["timezone"]))
            .date()
            .isoformat()
        )

    def _price(self, when):
        day = self._day(when)
        match = [t for t in self.tariffs if t["day"] <= day]
        return Decimal(match[-1]["price"]) if match else None

    def _issue(self, reason):
        if self.current and reason not in self.current["issues"]:
            self.current["issues"].append(reason)

    def finish(self, reason="idle_timeout"):
        if self.current is None:
            return
        if reason != "idle_timeout":
            self._issue(reason)
        row = self.current
        row["ended_at"] = (
            row["paused_at"] if reason == "idle_timeout" else row["last_seen_at"]
        )
        row["finish_reason"] = reason
        self.records.append(row)
        self.current = None

    def observe(
        self, now, power=None, counter=None, *, source="none", epoch="", energy_ok=False
    ):
        now = stamp(now)
        if not self.settings["enabled"]:
            return
        power = number(power, Decimal(1000000))
        previous = self.previous
        if previous and now < stamp(previous["at"]):
            return  # Do not move chronology backwards after a wall-clock correction.
        if power is None or source not in {"local", "cloud"}:
            self.finish("data_gap")
            self.previous = None
            return
        counter = number(counter) if energy_ok and self.settings["use_energy"] else None
        active = power >= self.settings["threshold_w"]
        continuous = bool(
            previous and (now - stamp(previous["at"])).total_seconds() <= MAX_GAP
        )
        if previous and not continuous:
            self.finish("data_gap")
            previous = None
        if self.current and self.current["epoch"] != epoch:
            self.finish("source_changed")
            previous = None
        if (
            self.current
            and (now - stamp(self.current["started_at"])).total_seconds() > 7 * 86400
        ):
            self.finish("record_limit")
            previous = None
        if self.current and self.current["paused_at"]:
            paused = stamp(self.current["paused_at"])
            if (now - paused).total_seconds() >= self.settings["idle_minutes"] * 60:
                self.finish()
        if active and self.current is None:
            start = previous["at"] if previous and not previous["active"] else iso(now)
            self.current = {
                "id": uuid4().hex,
                "started_at": start,
                "last_seen_at": iso(now),
                "ended_at": None,
                "paused_at": None,
                "source": source,
                "epoch": epoch,
                "recorded_energy_kwh": "0",
                "recorded_cost": "0",
                "active_seconds": 0,
                "pause_count": 0,
                "issues": [],
                "days": {},
                "months": {},
                "finish_reason": None,
            }
            if previous is None or previous["active"]:
                self._issue("start_unobserved")
        if self.current:
            row = self.current
            row["last_seen_at"] = iso(now)
            if active and row["paused_at"]:
                row["pause_count"] += 1
                row["paused_at"] = None
            elif not active and row["paused_at"] is None:
                row["paused_at"] = iso(now)
            if not self.settings["use_energy"]:
                self._issue("energy_not_enabled")
            elif not energy_ok:
                self._issue("energy_problem")
            if previous:
                elapsed = (now - stamp(previous["at"])).total_seconds()
                if previous["active"] and active:
                    row["active_seconds"] += elapsed
                before = number(previous["counter"])
                if counter is None or before is None:
                    self._issue("energy_unavailable")
                elif counter < before:
                    self._issue("counter_reset")
                else:
                    delta = counter - before
                    if delta > Decimal(100) * Decimal(str(elapsed)) / 3600 + Decimal(
                        "0.01"
                    ):
                        self._issue("counter_jump")
                        delta = Decimal(0)
                    if delta:
                        if not active and not previous["active"]:
                            self._issue("counter_after_activity")
                        row["recorded_energy_kwh"] = str(
                            Decimal(row["recorded_energy_kwh"]) + delta
                        )
                        start_price, end_price = (
                            self._price(previous["at"]),
                            self._price(now),
                        )
                        priced = start_price is not None and start_price == end_price
                        if start_price is None or end_price is None:
                            self._issue("tariff_missing")
                        elif not priced:
                            self._issue("tariff_boundary")
                        cost = delta * start_price if priced else Decimal(0)
                        row["recorded_cost"] = str(Decimal(row["recorded_cost"]) + cost)
                        day = self._day(now)
                        old_day = self._day(previous["at"])
                        if day[:7] != old_day[:7]:
                            self._issue("month_boundary")
                        else:
                            bucket = row["months"].setdefault(
                                day[:7], {"energy": "0", "cost": "0", "priced": True}
                            )
                            bucket["energy"] = str(Decimal(bucket["energy"]) + delta)
                            bucket["cost"] = str(Decimal(bucket["cost"]) + cost)
                            bucket["priced"] &= priced
                        if day != self._day(previous["at"]):
                            self._issue("calendar_boundary")
                        else:
                            bucket = row["days"].setdefault(
                                day, {"energy": "0", "cost": "0", "priced": True}
                            )
                            bucket["energy"] = str(Decimal(bucket["energy"]) + delta)
                            bucket["cost"] = str(Decimal(bucket["cost"]) + cost)
                            bucket["priced"] &= priced
        self.previous = {
            "at": iso(now),
            "active": active,
            "counter": str(counter) if counter is not None else None,
        }
        self.prune(now)

    def prune(self, now):
        cutoff = stamp(now) - timedelta(days=365)
        eligible = [r for r in self.records if stamp(r["ended_at"]) >= cutoff]
        removed = (
            self.records[: len(self.records) - len(eligible)] + eligible[:-MAX_RECORDS]
        )
        if removed:
            self.truncated_before = max(
                [r["ended_at"] for r in removed]
                + ([self.truncated_before] if self.truncated_before else [])
            )
        self.records = eligible[-MAX_RECORDS:]

    def rows(self, limit=50):
        rows = [*self.records, *([self.current] if self.current else [])]
        return [self.public_row(r) for r in reversed(rows[-limit:])]

    def public_row(self, row):
        issues = sorted(row["issues"])
        energy = (
            row["recorded_energy_kwh"]
            if not ENERGY_ISSUES.intersection(issues)
            else None
        )
        cost = (
            row["recorded_cost"]
            if energy is not None
            and not {"tariff_missing", "tariff_boundary"}.intersection(issues)
            else None
        )
        return {
            "id": row["id"],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "duration_seconds": (
                stamp(row["ended_at"] or row["last_seen_at"]) - stamp(row["started_at"])
            ).total_seconds(),
            "observed_active_seconds": row["active_seconds"],
            "pause_count": row["pause_count"],
            "energy_kwh": energy,
            "cost": cost,
            "recorded_energy_kwh": row["recorded_energy_kwh"],
            "currency": self.settings["currency"],
            "issues": issues,
            "quality": ("open_incomplete" if issues else "open")
            if row["ended_at"] is None
            else ("incomplete" if issues else "complete"),
            "source": row["source"],
            "finish_reason": row["finish_reason"],
        }

    def summary(self, now, *, month=False):
        prefix = self._day(now)[:7] if month else self._day(now)
        energy, cost, issues = Decimal(0), Decimal(0), set()
        if (
            self.truncated_before
            and prefix <= self._day(self.truncated_before)[: len(prefix)]
        ):
            issues.add("retention_limit")
        rows = [*self.records, *([self.current] if self.current else [])]
        count = 0
        for row in rows:
            touches = (
                any(day.startswith(prefix) for day in row["days"])
                or self._day(row["started_at"]).startswith(prefix)
                or self._day(row["ended_at"] or row["last_seen_at"]).startswith(prefix)
            )
            if not touches:
                continue
            count += 1
            issues.update(
                set(row["issues"]) - ({"calendar_boundary"} if month else set())
            )
            for day, bucket in row["months" if month else "days"].items():
                if day.startswith(prefix):
                    energy += Decimal(bucket["energy"])
                    cost += Decimal(bucket["cost"])
        return {
            "period": prefix,
            "sessions": count,
            "recorded_energy_kwh": str(energy) if self.settings["use_energy"] else None,
            "energy_kwh": str(energy)
            if self.settings["use_energy"]
            and not (
                ENERGY_ISSUES | {"month_boundary" if month else "calendar_boundary"}
            ).intersection(issues)
            and count
            else None,
            "cost": str(cost)
            if self.settings["use_energy"] and not issues and count
            else None,
            "currency": self.settings["currency"],
            "issues": sorted(issues),
        }

    def export_csv(self, limit=MAX_RECORDS):
        rows = self.rows(limit)
        columns = [
            "id",
            "started_at",
            "ended_at",
            "duration_seconds",
            "observed_active_seconds",
            "pause_count",
            "energy_kwh",
            "recorded_energy_kwh",
            "cost",
            "currency",
            "quality",
            "issues",
            "source",
            "finish_reason",
        ]
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "issues": "|".join(row["issues"])})
        return output.getvalue()

    def dump(self):
        return deepcopy(
            {
                "schema": 1,
                "settings": self.settings,
                "settings_revision": self.settings_revision,
                "tariffs": self.tariffs,
                "records": self.records,
                "current": self.current,
                "truncated_before": self.truncated_before,
            }
        )

    @classmethod
    def restore(cls, saved):
        if not isinstance(saved, dict) or saved.get("schema") != 1:
            raise ValueError("invalid_storage")
        settings = saved["settings"]
        result = cls(settings["timezone"], settings["currency"])
        result.configure(settings, datetime.now(UTC))
        records, tariffs = saved["records"], saved["tariffs"]
        if (
            not isinstance(records, list)
            or len(records) > MAX_RECORDS
            or not isinstance(tariffs, list)
            or len(tariffs) > MAX_TARIFFS
        ):
            raise ValueError("invalid_storage")
        for tariff in tariffs:
            date.fromisoformat(tariff["day"])
            if number(tariff["price"], Decimal(10000)) is None:
                raise ValueError("invalid_storage")
        result.tariffs = sorted(deepcopy(tariffs), key=lambda t: t["day"])
        for row in [*records, *([saved["current"]] if saved["current"] else [])]:
            if (
                not re.fullmatch(r"[0-9a-f]{32}", row["id"])
                or row["source"] not in {"local", "cloud"}
                or set(row["issues"]) - ISSUES
            ):
                raise ValueError("invalid_storage")
            if (
                len(row["days"]) > 9
                or len(row["months"]) > 2
                or number(row["recorded_energy_kwh"]) is None
                or number(row["recorded_cost"], Decimal("1e15"), places=18) is None
            ):
                raise ValueError("invalid_storage")
            if stamp(row["last_seen_at"]) < stamp(row["started_at"]):
                raise ValueError("invalid_storage")
            if row["ended_at"] is not None and stamp(row["ended_at"]) < stamp(
                row["started_at"]
            ):
                raise ValueError("invalid_storage")
            if row["paused_at"] is not None:
                stamp(row["paused_at"])
            if (
                not isinstance(row["epoch"], str)
                or len(row["epoch"]) > 256
                or number(row["active_seconds"], Decimal(604890)) is None
                or type(row["pause_count"]) is not int
                or not 0 <= row["pause_count"] <= 100000
            ):
                raise ValueError("invalid_storage")
            if row["finish_reason"] not in {None, "idle_timeout", *ISSUES}:
                raise ValueError("invalid_storage")
            for day, bucket in [*row["days"].items(), *row["months"].items()]:
                date.fromisoformat(day + "-01" if len(day) == 7 else day)
                if (
                    number(bucket["energy"]) is None
                    or number(bucket["cost"], Decimal("1e15"), places=18) is None
                    or type(bucket["priced"]) is not bool
                ):
                    raise ValueError("invalid_storage")
        result.records = deepcopy(records)
        result.current = deepcopy(saved["current"])
        result.settings_revision = saved["settings_revision"]
        if (
            type(result.settings_revision) is not int
            or not 0 <= result.settings_revision <= 1000000
        ):
            raise ValueError("invalid_storage")
        result.finish("restart")
        result.records = result.records[-MAX_RECORDS:]
        result.truncated_before = saved.get("truncated_before")
        if result.truncated_before:
            stamp(result.truncated_before)
        return result
