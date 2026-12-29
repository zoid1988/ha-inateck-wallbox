"""Journal opt-in, real HA flows/entities/storage and read-only service response."""

import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import yaml
from homeassistant.core import Context
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers.storage import Store
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util

from custom_components.inateck_wallbox.const import DOMAIN
from custom_components.inateck_wallbox.journal import KEY_PREFIX
from custom_components.inateck_wallbox.journal_sensor import JOURNAL_FIELDS

from .test_integration import setup_entry


async def journal_page(hass, entry, step="journal"):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


async def observe(hass, source, freezer, seconds, power, energy):
    freezer.tick(delta=timedelta(seconds=seconds))
    hass.states.async_set(source[1]["power"], str(power), {"unit_of_measurement": "W"})
    hass.states.async_set(
        source[1]["total_energy"], str(energy), {"unit_of_measurement": "kWh"}
    )
    hass.states.async_set(source[1]["energy_problem"], "off")
    await hass.async_block_till_done()


async def enabled(hass, source):
    hass.states.async_set(source[1]["power"], "0", {"unit_of_measurement": "W"})
    hass.states.async_set(
        source[1]["total_energy"], "1", {"unit_of_measurement": "kWh"}
    )
    hass.states.async_set(source[1]["energy_problem"], "off")
    entry = await setup_entry(hass, source)
    journal = entry.runtime_data.journal
    await journal.async_tariff(journal.book._day(dt_util.utcnow()), "0.30", 0)
    await journal.async_configure(
        {"enabled": True, "use_energy": True, "idle_minutes": 1}, 1
    )
    await hass.async_block_till_done()
    return entry, journal


async def test_default_off_passive_settings_and_export_do_not_refresh_source(
    hass, source
):
    entry = await setup_entry(hass, source)
    journal = entry.runtime_data.journal
    assert not journal.visible and not journal.book.records
    with patch.object(
        entry.runtime_data.source,
        "async_refresh",
        side_effect=AssertionError("unexpected refresh"),
    ):
        result = await journal_page(hass, entry)
        for step in ("journal_settings", "journal_tariff", "journal_export"):
            result = await hass.config_entries.options.async_configure(
                result["flow_id"], {"next_step_id": step}
            )
            hass.config_entries.options.async_abort(result["flow_id"])
            result = await journal_page(hass, entry)
        hass.config_entries.options.async_abort(result["flow_id"])
    assert journal.book.settings["enabled"] is False
    assert await journal.store.async_load() is None


async def test_enable_records_real_source_values_updates_entities_and_csv(
    hass, source, entity_registry, freezer
):
    entry, journal = await enabled(hass, source)
    await observe(hass, source, freezer, 30, 2000, "1.01")
    await observe(hass, source, freezer, 30, 2000, "1.03")
    await observe(hass, source, freezer, 30, 0, "1.04")
    await observe(hass, source, freezer, 30, 0, "1.04")
    await observe(hass, source, freezer, 30, 0, "1.04")
    journal.sample()
    await hass.async_block_till_done()
    assert len(journal.book.records) == 1
    row = journal.book.rows()[0]
    assert row["issues"] == [], row["issues"]
    assert Decimal(row["energy_kwh"]) == Decimal("0.04")
    assert Decimal(row["cost"]) == Decimal("0.012")
    for key in JOURNAL_FIELDS:
        entity = entity_registry.async_get_entity_id(
            "sensor", DOMAIN, entry.entry_id + "_" + key
        )
        assert entity is not None
        assert hass.states.get(entity).attributes.get("state_class") is None
    response = await hass.services.async_call(
        DOMAIN,
        "export_journal",
        {"entry_id": entry.entry_id},
        blocking=True,
        return_response=True,
    )
    assert "0.04" in response["csv"] and response["currency"] == "EUR"
    assert source[0].id not in response["csv"]
    assert "synthetic" not in response["csv"].lower()


async def test_native_settings_tariff_and_stale_dialog_are_local(hass, source):
    entry = await setup_entry(hass, source)
    journal = entry.runtime_data.journal
    first = await journal_page(hass, entry)
    second = await journal_page(hass, entry)
    first = await hass.config_entries.options.async_configure(
        first["flow_id"], {"next_step_id": "journal_settings"}
    )
    second = await hass.config_entries.options.async_configure(
        second["flow_id"], {"next_step_id": "journal_settings"}
    )
    values = {
        "enabled": False,
        "use_energy": True,
        "threshold_w": 75,
        "idle_minutes": 3,
        "currency": "EUR",
    }
    with patch.object(
        entry.runtime_data.source,
        "async_refresh",
        side_effect=AssertionError("transport refresh"),
    ):
        first = await hass.config_entries.options.async_configure(
            first["flow_id"], values
        )
        assert first["step_id"] == "journal"
        second = await hass.config_entries.options.async_configure(
            second["flow_id"], values
        )
    assert second["errors"] == {"base": "journal_settings_changed"}
    assert journal.book.settings["threshold_w"] == 75


async def test_invalid_journal_currency_retains_unsaved_form_choices(hass, source):
    entry = await setup_entry(hass, source)
    result = await journal_page(hass, entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "journal_settings"}
    )
    values = {
        "enabled": True,
        "use_energy": True,
        "threshold_w": 75,
        "idle_minutes": 2,
        "currency": "EURO",
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], values
    )
    assert result["errors"] == {"base": "journal_invalid_settings"}
    assert entry.runtime_data.journal.book.settings["enabled"] is False
    assert result["data_schema"]({}) == values
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**values, "currency": "EUR"}
    )
    assert result["step_id"] == "journal"
    assert entry.runtime_data.journal.book.settings["enabled"] is True
    assert entry.runtime_data.journal.book.settings["use_energy"] is True


async def test_reload_preserves_journal_identity_and_custom_names(
    hass, source, entity_registry, freezer
):
    entry, journal = await enabled(hass, source)
    await observe(hass, source, freezer, 30, 2000, "1.01")
    session_id = journal.book.current["id"]
    entity_id = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, entry.entry_id + "_journal"
    )
    registry_id = entity_registry.async_get(entity_id).id
    entity_registry.async_update_entity(
        entity_id, name="Synthetic personal journal name"
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    replacement = entry.runtime_data.journal
    assert journal.closed and replacement is not journal
    row = next(row for row in replacement.book.rows() if row["id"] == session_id)
    assert row["finish_reason"] == "restart" and row["energy_kwh"] is None
    assert entity_registry.async_get(entity_id).id == registry_id
    assert (
        entity_registry.async_get(entity_id).name == "Synthetic personal journal name"
    )


async def test_failed_storage_is_visible_and_retry_does_not_break_source(hass, source):
    entry = await setup_entry(hass, source)
    journal = entry.runtime_data.journal
    with (
        patch.object(
            journal.store,
            "async_save",
            AsyncMock(side_effect=OSError("synthetic save failure")),
        ),
        pytest.raises(ValueError, match="storage_error"),
    ):
        await journal.async_configure({"enabled": True}, 0)
    assert journal.status == "storage_error"
    assert entry.runtime_data.source.available("power")
    await journal.async_save()
    assert not journal.storage_error


async def test_invalid_store_is_not_overwritten(hass, source):
    entry = await setup_entry(hass, source)
    store = Store(hass, 1, KEY_PREFIX + entry.entry_id)
    await store.async_save(
        {"schema": 999, "synthetic_private_marker": "keep untouched"}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    journal = entry.runtime_data.journal
    assert journal.invalid_storage and journal.status == "storage_error"
    await journal.async_save()
    assert (await store.async_load())["synthetic_private_marker"] == "keep untouched"


async def test_remove_cleans_only_own_store_and_upstream_remains(hass, source):
    entry, journal = await enabled(hass, source)
    assert await journal.store.async_load() is not None
    await hass.config_entries.async_remove(entry.entry_id)
    assert journal.closed
    assert await Store(hass, 1, KEY_PREFIX + entry.entry_id).async_load() is None
    assert hass.states.get(source[1]["power"]) is not None


async def test_stale_sampler_and_open_dialog_cannot_write_after_unload(
    hass, source, freezer
):
    entry, journal = await enabled(hass, source)
    result = await journal_page(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    before = journal.book.dump()
    journal.sample()
    assert journal.book.dump() == before
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "journal_export"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "journal_not_running"


async def test_export_rejects_missing_entry(hass, source):
    await setup_entry(hass, source)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN,
            "export_journal",
            {"entry_id": "synthetic-missing"},
            blocking=True,
            return_response=True,
        )


async def test_export_requires_administrator(hass, source, hass_admin_user):
    entry, _ = await enabled(hass, source)
    user = await hass.auth.async_create_user("Synthetic non-admin", group_ids=[])
    assert not user.is_admin
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "export_journal",
            {"entry_id": entry.entry_id},
            context=Context(user_id=user.id),
            blocking=True,
            return_response=True,
        )


async def test_disabled_empty_journal_keeps_registry_identity_and_name(
    hass, source, entity_registry
):
    entry, journal = await enabled(hass, source)
    entity_id = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, entry.entry_id + "_journal"
    )
    identity = entity_registry.async_get(entity_id).id
    entity_registry.async_update_entity(
        entity_id, name="Synthetic retained journal name"
    )
    await journal.async_configure({"enabled": False}, journal.book.settings_revision)
    assert not journal.book.records
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entity_registry.async_get(entity_id).id == identity
    assert (
        entity_registry.async_get(entity_id).name == "Synthetic retained journal name"
    )
    assert hass.states.get(entity_id).state == "disabled"


@pytest.mark.parametrize("language", ["de", "en"])
async def test_journal_descriptions_match_real_flow_placeholders(
    hass, source, language
):
    entry = await setup_entry(hass, source)
    result = await journal_page(hass, entry)
    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components/inateck_wallbox/translations"
        / f"{language}.json"
    )
    text = json.loads(path.read_text())["options"]["step"]["journal"]["description"]
    rendered = text.format(**result["description_placeholders"])
    assert "{" not in rendered
    assert "EUR" in rendered
    assert "energy_kwh" not in rendered


@pytest.mark.parametrize("known", [True, False])
async def test_actual_dashboard_template_preserves_unknowns_and_table_rows(hass, known):
    path = (
        Path(__file__).resolve().parents[1] / "examples/charging_journal_dashboard.yaml"
    )
    card = yaml.safe_load(path.read_text())
    row = {
        "started_at": "2026-12-29T12:00:00+00:00",
        "ended_at": "2026-12-29T12:01:00+00:00",
        "duration_seconds": 60,
        "energy_kwh": "0.04" if known else None,
        "cost": "0.012" if known else None,
        "currency": "EUR",
        "issues": [] if known else ["data_gap"],
    }
    summary = {
        "energy_kwh": row["energy_kwh"],
        "cost": row["cost"],
        "issues": row["issues"],
        "recorded_energy_kwh": "0.04",
    }
    hass.states.async_set(
        "sensor.deine_wallbox_ladejournal",
        "idle",
        {
            "currency": "EUR",
            "recent_sessions": [row],
            "today": summary,
            "month": summary,
        },
    )
    rendered = Template(card["content"], hass).async_render()
    assert "| --- | ---: | ---: | ---: | --- |\n|" in rendered
    if known:
        assert "0.04 kWh" in rendered and "0.01 EUR" in rendered
    else:
        assert "| — | — |" in rendered
        assert "— bedeutet unbekannt" in rendered


async def test_disabled_history_rolls_today_forward_without_recording(
    hass, source, entity_registry, freezer
):
    from .test_journal_model import configured, session

    entry, journal = await enabled(hass, source)
    now = dt_util.utcnow()
    book = configured(now=now, timezone=journal.book.settings["timezone"])
    session(book, now=now)
    book.configure({"enabled": False}, now)
    journal.book = book
    journal.sample()
    await hass.async_block_till_done()
    entity_id = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, entry.entry_id + "_journal_today_energy"
    )
    assert hass.states.get(entity_id).state == "0.04"
    freezer.tick(delta=timedelta(days=1))
    journal.sample()
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "unknown"
    assert len(book.records) == 1 and book.current is None


async def test_idle_sampling_does_not_schedule_unchanged_storage_writes(hass, source):
    _entry, journal = await enabled(hass, source)
    assert journal.book.current is None
    journal.sample()
    assert journal._save_cancel is None


async def test_disabled_recording_still_prunes_expired_history(hass, source, freezer):
    from .test_journal_model import configured, session

    _entry, journal = await enabled(hass, source)
    now = dt_util.utcnow()
    book = configured(now=now, timezone=journal.book.settings["timezone"])
    session(book, now=now)
    book.configure({"enabled": False}, now)
    journal.book = book
    freezer.tick(delta=timedelta(days=367))
    journal.sample()
    assert not book.records and journal._save_cancel is not None
