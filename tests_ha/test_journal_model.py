"""Synthetic counter histories, civil time boundaries and conservative costs."""

import csv
import io
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from custom_components.inateck_wallbox.journal_model import Journal, number

NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)


def configured(now=NOW, timezone="Europe/Vienna", price="0.30"):
    book = Journal(timezone, "EUR")
    book.configure({"enabled": True, "use_energy": True, "idle_minutes": 1}, now)
    if price is not None:
        book.add_tariff(book._day(now), price, now)
    return book


def sample(book, seconds, power, energy, *, now=NOW, **kwargs):
    book.observe(
        now + timedelta(seconds=seconds),
        power,
        energy,
        source="local",
        epoch="synthetic-counter",
        energy_ok=True,
        **kwargs,
    )


def session(book, *, now=NOW):
    for seconds, power, energy in [
        (0, 0, "1"),
        (30, 2000, "1.01"),
        (60, 2000, "1.03"),
        (90, 0, "1.04"),
        (120, 0, "1.04"),
        (150, 0, "1.04"),
    ]:
        sample(book, seconds, power, energy, now=now)
    assert book.current is None
    return book.rows(1)[0]


def test_complete_session_exact_energy_cost_duration_and_export():
    book = configured()
    row = session(book)
    assert Decimal(row["energy_kwh"]) == Decimal("0.04")
    assert Decimal(row["cost"]) == Decimal("0.0120")
    assert row["duration_seconds"] == 90
    assert row["observed_active_seconds"] == 30
    assert row["quality"] == "complete" and row["pause_count"] == 0
    assert book.summary(NOW)["cost"] == row["cost"]
    exported = list(csv.DictReader(io.StringIO(book.export_csv())))
    assert exported[0]["energy_kwh"] == row["energy_kwh"]
    assert "synthetic-counter" not in book.export_csv()


def test_short_pause_resumes_same_session_long_pause_closes():
    book = configured()
    for seconds, power, energy in [
        (0, 0, "1"),
        (30, 1000, "1.01"),
        (60, 0, "1.02"),
        (90, 1000, "1.02"),
        (120, 0, "1.03"),
        (150, 0, "1.03"),
        (180, 0, "1.03"),
    ]:
        sample(book, seconds, power, energy)
    assert len(book.records) == 1
    assert book.rows()[0]["pause_count"] == 1
    assert Decimal(book.rows()[0]["energy_kwh"]) == Decimal("0.03")
    sample(book, 210, 1000, "1.04")
    assert book.current is not None and book.current["id"] != book.records[0]["id"]


@pytest.mark.parametrize(
    "reason", ["data_gap", "disabled", "settings_changed", "restart", "source_changed"]
)
def test_interrupted_record_preserves_partial_energy_without_complete_total(reason):
    book = configured()
    sample(book, 0, 0, "1")
    sample(book, 30, 1000, "1.01")
    book.finish(reason)
    row = book.rows()[0]
    assert reason in row["issues"]
    assert row["energy_kwh"] is None and row["cost"] is None
    assert Decimal(row["recorded_energy_kwh"]) == Decimal("0.01")


def test_start_while_already_charging_and_missing_price_are_unknown():
    book = configured(price=None)
    sample(book, 0, 1000, "1")
    sample(book, 30, 1000, "1.01")
    assert {"start_unobserved", "tariff_missing"} <= set(book.rows()[0]["issues"])
    assert book.rows()[0]["cost"] is None


def test_gap_and_recovery_do_not_join_or_bridge_counters():
    book = configured()
    sample(book, 0, 0, "1")
    sample(book, 30, 1000, "1.01")
    sample(book, 180, 1000, "2")
    assert len(book.records) == 1
    assert book.rows()[1]["finish_reason"] == "data_gap"
    assert "start_unobserved" in book.rows()[0]["issues"]
    assert book.rows()[0]["recorded_energy_kwh"] == "0"


@pytest.mark.parametrize(
    "counter, issue",
    [("0.1", "counter_reset"), ("99", "counter_jump"), (None, "energy_unavailable")],
)
def test_invalid_counter_continuity_never_yields_complete_cost(counter, issue):
    book = configured()
    sample(book, 0, 0, "1")
    sample(book, 30, 1000, "1.01")
    sample(book, 60, 1000, counter)
    assert issue in book.rows()[0]["issues"]
    assert book.rows()[0]["energy_kwh"] is None and book.rows()[0]["cost"] is None


def test_source_replacement_closes_previous_record_without_counter_splicing():
    book = configured()
    sample(book, 0, 0, "1")
    sample(book, 30, 1000, "1.01")
    book.observe(
        NOW + timedelta(seconds=60),
        1000,
        "9.876",
        source="local",
        epoch="replacement",
        energy_ok=True,
    )
    assert book.records[0]["finish_reason"] == "source_changed"
    assert book.current["recorded_energy_kwh"] == "0"


def test_cloud_power_records_activity_without_using_cloud_energy():
    book = configured()
    book.observe(NOW, 0, source="cloud", epoch="cloud")
    book.observe(NOW + timedelta(seconds=30), 1000, source="cloud", epoch="cloud")
    row = book.rows()[0]
    assert row["energy_kwh"] is None and row["cost"] is None
    assert row["source"] == "cloud"


def test_midnight_and_tariff_boundary_do_not_guess_interval_distribution():
    now = datetime(2026, 12, 29, 22, 59, 15, tzinfo=UTC)
    book = configured(now=now)
    book.add_tariff("2026-12-30", "0.50", now)
    sample(book, 0, 0, "1", now=now)
    sample(book, 30, 1000, "1.01", now=now)
    sample(book, 60, 1000, "1.03", now=now)
    row = book.rows()[0]
    assert Decimal(row["energy_kwh"]) == Decimal("0.03")
    assert row["cost"] is None
    assert {"calendar_boundary", "tariff_boundary"} <= set(row["issues"])
    assert book.summary(now + timedelta(seconds=60))["energy_kwh"] is None
    assert book.summary(now + timedelta(seconds=60))["recorded_energy_kwh"] == "0"


@pytest.mark.parametrize(
    "now",
    [
        datetime(2026, 3, 29, 0, 59, 30, tzinfo=UTC),
        datetime(2026, 10, 25, 0, 59, 30, tzinfo=UTC),
    ],
)
def test_dst_changes_use_real_elapsed_utc_time(now):
    book = configured(now=now)
    row = session(book, now=now)
    assert row["duration_seconds"] == 90
    assert row["energy_kwh"] == "0.04" and row["issues"] == []


def test_tariff_history_and_currency_are_not_silently_rewritten():
    book = configured()
    session(book)
    before = book.dump()
    with pytest.raises(ValueError, match="tariff_history_locked"):
        book.add_tariff(book._day(NOW), "0.99", NOW)
    with pytest.raises(ValueError, match="currency_locked"):
        book.configure({"currency": "USD"}, NOW)
    assert book.dump() == before


def test_saved_active_session_is_closed_as_incomplete_after_process_restart():
    book = configured()
    sample(book, 0, 0, "1")
    sample(book, 30, 1000, "1.01")
    restored = Journal.restore(book.dump())
    assert restored.current is None
    assert restored.rows()[0]["finish_reason"] == "restart"
    assert restored.tariffs == book.tariffs
    assert restored.settings == book.settings


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.update(schema=99),
        lambda s: s["settings"].update(currency="=BAD"),
        lambda s: s["records"][0].update(source="private topic"),
        lambda s: s["records"][0].update(recorded_energy_kwh="nan"),
        lambda s: s["records"][0].update(id="=formula"),
    ],
)
def test_invalid_saved_data_is_rejected(change):
    book = configured()
    session(book)
    saved = deepcopy(book.dump())
    change(saved)
    with pytest.raises((ValueError, TypeError, KeyError)):
        Journal.restore(saved)


@pytest.mark.parametrize(
    "value", [True, float("nan"), float("inf"), -1, "1e-1000000000", "0." + "1" * 100]
)
def test_bounded_decimal_validation(value):
    assert number(value) is None


def test_retention_marks_aggregates_incomplete_after_record_limit():
    book = configured()
    session(book)
    row = book.records[0]
    book.records = [{**deepcopy(row), "id": f"{i:032x}"} for i in range(505)]
    book.prune(NOW + timedelta(hours=1))
    assert len(book.records) == 500
    assert "retention_limit" in book.summary(NOW)["issues"]


def test_same_month_midnight_keeps_month_energy_and_constant_price_cost():
    now = datetime(2026, 12, 29, 22, 59, 15, tzinfo=UTC)
    book = configured(now=now)
    sample(book, 0, 0, "1", now=now)
    sample(book, 30, 2000, "1.01", now=now)
    sample(book, 60, 2000, "1.03", now=now)
    summary = book.summary(now + timedelta(seconds=60), month=True)
    assert Decimal(summary["energy_kwh"]) == Decimal("0.03")
    assert Decimal(summary["cost"]) == Decimal("0.009")
    assert book.summary(now + timedelta(seconds=60))["energy_kwh"] is None


def test_small_exact_cost_survives_storage_without_intermediate_rounding():
    book = configured(price="0.000001")
    sample(book, 0, 0, "1")
    sample(book, 30, 2000, "1.000000001")
    sample(book, 60, 0, "1.000000001")
    sample(book, 90, 0, "1.000000001")
    sample(book, 120, 0, "1.000000001")
    restored = Journal.restore(book.dump())
    assert Decimal(restored.rows()[0]["cost"]) == Decimal("0.000000000000001")


def test_ha_unit_conversion_float_tail_is_normalized_before_accounting():
    from homeassistant.util.unit_conversion import EnergyConverter

    value = EnergyConverter.convert(1234.56, "Wh", "kWh")
    assert number(value) == Decimal("1.23456")
    book = configured()
    sample(book, 0, 0, 1.2)
    sample(book, 30, 2000, value)
    assert Decimal(book.rows()[0]["energy_kwh"]) == Decimal("0.03456")
    assert Decimal(book.rows()[0]["cost"]) == Decimal("0.010368")
