"""Import and execute the published blueprints in HA, without device services."""

import json
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.setup import async_setup_component

ROOT = Path(__file__).resolve().parents[1]


async def setup_blueprint(hass, filename, inputs=None):
    directory = Path(hass.config.path("blueprints/script/inateck_wallbox"))
    directory.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "blueprints/script" / filename, directory / filename)
    calls = []

    async def notification(call):
        calls.append(("notification", dict(call.data)))

    async def logbook(call):
        calls.append(("logbook", dict(call.data)))

    hass.services.async_register("persistent_notification", "create", notification)
    hass.services.async_register("logbook", "log", logbook)
    assert await async_setup_component(
        hass,
        "script",
        {
            "script": {
                "community_test": {
                    "alias": "Synthetic community test",
                    "use_blueprint": {
                        "path": "inateck_wallbox/" + filename,
                        "input": inputs or {},
                    },
                }
            }
        },
    )
    await hass.async_block_till_done()
    assert hass.states.get("script.community_test") is not None
    return calls


async def execute(hass, variables=None):
    await hass.services.async_call(
        "script", "community_test", variables or {}, blocking=True
    )
    await hass.async_block_till_done()


def report(calls):
    assert len(calls) == 1 and calls[0][0] == "notification"
    data = calls[0][1]
    assert data["notification_id"] == "inateck_wallbox_community_diagnostics"
    return json.loads(data["message"].split("```json\n", 1)[1].split("```", 1)[0])


def local_sources(hass):
    inputs = {
        "receiver_api": "binary_sensor.synthetic_api",
        "ble_link": "binary_sensor.synthetic_ble",
        "confirmed_exchange": "binary_sensor.synthetic_confirmed",
        "reply_age": "sensor.synthetic_reply_age",
        "wifi_signal": "sensor.synthetic_wifi",
        "uptime": "sensor.synthetic_uptime",
        "internal_free": "sensor.synthetic_free",
        "internal_block": "sensor.synthetic_block",
        "ha_disconnects": "sensor.synthetic_ha_disconnects",
        "ble_disconnects": "sensor.synthetic_ble_disconnects",
    }
    values = {
        "receiver_api": ("on", None),
        "ble_link": ("on", None),
        "confirmed_exchange": ("on", None),
        "reply_age": ("3", "s"),
        "wifi_signal": ("-69", "dBm"),
        "uptime": ("123.456", "s"),
        "internal_free": ("78000", "B"),
        "internal_block": ("70000", "B"),
        "ha_disconnects": ("2", None),
        "ble_disconnects": ("1", None),
    }
    for role, (value, unit) in values.items():
        hass.states.async_set(
            inputs[role], value, {"unit_of_measurement": unit} if unit else {}
        )
    return inputs


async def test_empty_blueprint_has_no_invented_measurements(hass):
    calls = await setup_blueprint(hass, "diagnostic_snapshot.yaml")
    await execute(hass)
    result = report(calls)
    assert result["receiver_api"] == "not_assigned"
    assert result["wallbox_reply_evidence"] == "not_assigned"
    assert result["reply_age_s"] is None
    assert result["wifi_dbm"] is None
    assert result["ha_disconnects"] is None


async def test_local_snapshot_uses_real_states_and_has_no_identifiers(hass):
    inputs = local_sources(hass)
    calls = await setup_blueprint(hass, "diagnostic_snapshot.yaml", inputs)
    await execute(hass)
    result = report(calls)
    assert result["wallbox_reply_evidence"] == "recent_reply_reported"
    assert result["wifi_dbm"] == -69
    assert result["uptime_s"] == 123.456
    assert result["internal_free_bytes"] == 78000
    assert result["ha_disconnects"] == 2
    assert result["cloud_broker_flag"] == "not_assigned"
    assert all(value not in calls[0][1]["message"] for value in inputs.values())


@pytest.mark.parametrize("role", ["receiver_api", "ble_link"])
@pytest.mark.parametrize("state", ["off", "unknown", "unavailable"])
async def test_age_alone_cannot_confirm_reply_evidence(hass, role, state):
    inputs = local_sources(hass)
    hass.states.async_set(inputs[role], state)
    calls = await setup_blueprint(hass, "diagnostic_snapshot.yaml", inputs)
    await execute(hass)
    assert report(calls)["wallbox_reply_evidence"] == "not_confirmed"


async def test_frozen_fresh_looking_age_expires(hass, freezer):
    inputs = local_sources(hass)
    calls = await setup_blueprint(hass, "diagnostic_snapshot.yaml", inputs)
    freezer.tick(timedelta(seconds=91))
    await execute(hass)
    result = report(calls)
    assert result["reply_age_s"] == 3
    assert result["age_sensor_report_age_s"] >= 91
    assert result["wallbox_reply_evidence"] == "not_confirmed"


@pytest.mark.parametrize(
    ("age", "expected"), [("40", "recent_reply_reported"), ("40.0001", "not_confirmed")]
)
async def test_reply_age_display_boundary(hass, age, expected):
    inputs = local_sources(hass)
    hass.states.async_set(inputs["reply_age"], age, {"unit_of_measurement": "s"})
    calls = await setup_blueprint(hass, "diagnostic_snapshot.yaml", inputs)
    await execute(hass)
    assert report(calls)["wallbox_reply_evidence"] == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(90, "recent_reply_reported"), (90.001, "not_confirmed"), (-1, "not_confirmed")],
)
async def test_report_timestamp_boundaries_and_future_time(
    hass, freezer, seconds, expected
):
    inputs = local_sources(hass)
    calls = await setup_blueprint(hass, "diagnostic_snapshot.yaml", inputs)
    freezer.tick(timedelta(seconds=seconds))
    await execute(hass)
    assert report(calls)["wallbox_reply_evidence"] == expected


async def test_removed_age_source_does_not_break_snapshot(hass):
    inputs = local_sources(hass)
    hass.states.async_remove(inputs["reply_age"])
    calls = await setup_blueprint(hass, "diagnostic_snapshot.yaml", inputs)
    await execute(hass)
    result = report(calls)
    assert result["reply_age_s"] is None
    assert result["age_sensor_report_age_s"] is None
    assert result["wallbox_reply_evidence"] == "not_confirmed"


@pytest.mark.parametrize(
    ("value", "unit"),
    [("-1", "s"), ("nan", "s"), ("inf", "s"), ("3", "min"), ("private-raw-text", "s")],
)
async def test_invalid_age_is_null_and_raw_text_is_not_echoed(hass, value, unit):
    inputs = local_sources(hass)
    hass.states.async_set(inputs["reply_age"], value, {"unit_of_measurement": unit})
    calls = await setup_blueprint(hass, "diagnostic_snapshot.yaml", inputs)
    await execute(hass)
    result = report(calls)
    assert result["reply_age_s"] is None
    assert result["wallbox_reply_evidence"] == "not_confirmed"
    assert "private-raw-text" not in calls[0][1]["message"]


async def test_counter_and_heap_units_are_not_guessed(hass):
    inputs = local_sources(hass)
    hass.states.async_set(inputs["internal_free"], "78", {"unit_of_measurement": "kB"})
    hass.states.async_set(inputs["ha_disconnects"], "1.5")
    calls = await setup_blueprint(hass, "diagnostic_snapshot.yaml", inputs)
    await execute(hass)
    result = report(calls)
    assert result["internal_free_bytes"] is None
    assert result["ha_disconnects"] is None


async def test_cloud_only_broker_does_not_invent_device_readings(hass):
    hass.states.async_set("binary_sensor.synthetic_broker", "on")
    hass.states.async_set("binary_sensor.synthetic_cloud_fresh", "off")
    calls = await setup_blueprint(
        hass,
        "diagnostic_snapshot.yaml",
        {
            "cloud_broker": "binary_sensor.synthetic_broker",
            "cloud_fresh": "binary_sensor.synthetic_cloud_fresh",
        },
    )
    await execute(hass)
    result = report(calls)
    assert result["cloud_broker_flag"] == "on"
    assert result["cloud_measurements_current_flag"] == "off"
    assert result["wallbox_reply_evidence"] == "not_assigned"
    assert result["uptime_s"] is None


@pytest.mark.parametrize("context", [None, "binary_sensor.synthetic_api"])
async def test_marker_only_logs_and_can_have_optional_context(hass, context):
    calls = await setup_blueprint(
        hass,
        "planned_test_marker.yaml",
        {"context_entity": context} if context else {},
    )
    await execute(hass)
    assert len(calls) == 1 and calls[0][0] == "logbook"
    assert calls[0][1]["message"] == "Planned move or power interruption announced"
    assert calls[0][1].get("entity_id") == context


async def test_marker_bounds_explicit_note_without_announcing_a_real_outage(hass):
    calls = await setup_blueprint(hass, "planned_test_marker.yaml")
    await execute(hass, {"note": "TEST only; no physical action. " + "x" * 300})
    assert calls[0][0] == "logbook"
    assert calls[0][1]["message"].startswith("TEST only; no physical action.")
    assert len(calls[0][1]["message"]) == 240
