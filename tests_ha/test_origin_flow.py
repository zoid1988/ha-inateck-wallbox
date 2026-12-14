"""Real HA options/reauth flows; synthetic accounts, no sockets or real passwords."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType, InvalidData

from custom_components.inateck_wallbox._protocol.codec import KeyMaterial, KeyRing
from custom_components.inateck_wallbox._protocol.origin import (
    OriginAccount,
    OriginDevice,
    OriginError,
    OriginInventory,
    OriginProblem,
    OriginSession,
)
from custom_components.inateck_wallbox._protocol.profile import parse_mqtt_profile
from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .test_integration import bridge_id, setup_entry

SECRET = "synthetic-response-only"
TOKEN = "synthetic-new-session"
UID = "synthetic-origin-account"
DEVICE = "synthetic-origin-device"


def account(uid=UID):
    return OriginAccount(
        OriginSession(TOKEN, uid),
        parse_mqtt_profile(
            {
                "broker": "mqtts://broker.example.test",
                "port": 8883,
                "username": "synthetic-mqtt-user",
                "password": "synthetic-mqtt-password",
            }
        ),
    )


def device(identifier=DEVICE, model=5242913):
    return OriginDevice(
        identifier,
        "synthetic-auth",
        "Synthetic charger",
        None,
        None,
        KeyRing({16: KeyMaterial(bytes(range(16)), bytes(range(16, 32)))}),
        model,
    )


@pytest.fixture
def origin_client():
    client = AsyncMock()
    client.async_login.return_value = OriginSession(TOKEN, UID)
    client.async_profile.return_value = account()
    client.async_devices.return_value = OriginInventory((device(),))
    with (
        patch(
            "custom_components.inateck_wallbox.origin_flow.async_cached_secret",
            AsyncMock(return_value=SECRET),
        ),
        patch(
            "custom_components.inateck_wallbox.origin_flow.make_origin_client",
            return_value=client,
        ),
    ):
        yield client


async def login_form(hass, entry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "origin_login"}
    )


async def submit_login(hass, result):
    credentials = {
        "email": "synthetic@example.test",
        "password": "synthetic-password-never-save",
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], credentials
    )
    assert "synthetic-password-never-save" not in str(result)
    return result


async def test_gui_login_validates_before_committing_and_keeps_local_entities(
    hass, source, entity_registry, origin_client
):
    entry = await setup_entry(hass, source)
    runtime = entry.runtime_data
    total = bridge_id(entity_registry, entry, "total_energy")
    result = await login_form(hass, entry)
    assert result["step_id"] == "origin_login"
    result = await submit_login(hass, result)
    assert result["step_id"] == "origin_device"
    assert "origin" not in entry.data
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"device_id": DEVICE, "confirm_local_device": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert (
        entry.data["origin"]["token"] == TOKEN
        and entry.data["origin"]["user_id"] == UID
    )
    assert entry.data["origin"]["device_id"] == DEVICE
    assert (
        "password" not in entry.data["origin"] and "email" not in entry.data["origin"]
    )
    assert entry.runtime_data is runtime and entry.state is ConfigEntryState.LOADED
    assert bridge_id(entity_registry, entry, "total_energy") == total
    assert hass.states.get(total).state == "1.234"
    diagnostic = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostic["origin_account"]["configured"]
    assert TOKEN not in str(diagnostic) and UID not in str(diagnostic)
    assert "synthetic-mqtt-password" not in str(entry.data)
    assert (
        origin_client.async_login.await_count == 1
        and origin_client.async_devices.await_count == 1
    )


@pytest.mark.parametrize(
    "operation,problem,expected",
    [
        ("async_login", OriginProblem.INVALID_LOGIN, "invalid_auth"),
        ("async_login", OriginProblem.AUTH_REQUIRED, "invalid_auth"),
        ("async_profile", OriginProblem.NETWORK, "cannot_connect"),
        ("async_profile", OriginProblem.RATE_LIMITED, "rate_limited"),
        ("async_profile", OriginProblem.INVALID_RESPONSE, "invalid_response"),
        ("async_devices", OriginProblem.AUTH_REQUIRED, "invalid_auth"),
        ("async_devices", OriginProblem.SERVER, "cannot_connect"),
        ("async_devices", OriginProblem.ACCESS_DENIED, "access_denied"),
    ],
)
async def test_login_errors_keep_previous_session_and_local_operation(
    hass, source, origin_client, operation, problem, expected
):
    entry = await setup_entry(hass, source)
    old = {"token": "synthetic-working-old-token", "user_id": UID, "device_id": DEVICE}
    hass.config_entries.async_update_entry(entry, data={**entry.data, "origin": old})
    runtime = entry.runtime_data
    getattr(origin_client, operation).side_effect = OriginError(problem)
    result = await submit_login(hass, await login_form(hass, entry))
    assert result["step_id"] == "origin_login" and result["errors"] == {
        "base": expected
    }
    assert entry.data["origin"] == old and entry.runtime_data is runtime
    assert entry.state is ConfigEntryState.LOADED
    # Form does not echo email/password as defaults or suggested values.
    assert "synthetic-password-never-save" not in str(result)


async def test_wrong_account_rejected_without_fetching_devices(
    hass, source, origin_client
):
    entry = await setup_entry(hass, source)
    old = {
        "token": "synthetic-old",
        "user_id": "synthetic-other-owner",
        "device_id": DEVICE,
    }
    hass.config_entries.async_update_entry(entry, data={**entry.data, "origin": old})
    result = await submit_login(hass, await login_form(hass, entry))
    assert result["errors"] == {"base": "account_mismatch"}
    assert entry.data["origin"] == old
    origin_client.async_devices.assert_not_awaited()


@pytest.mark.parametrize("devices", [(), (device(model=12345),)])
async def test_no_supported_wallbox_does_not_store_account(
    hass, source, origin_client, devices
):
    entry = await setup_entry(hass, source)
    origin_client.async_devices.return_value = OriginInventory(devices)
    result = await submit_login(hass, await login_form(hass, entry))
    assert result["errors"] == {"base": "no_devices"}
    assert "origin" not in entry.data


async def test_device_confirmation_and_stable_old_device_required(
    hass, source, origin_client
):
    entry = await setup_entry(hass, source)
    old = {
        "token": "synthetic-old",
        "user_id": UID,
        "device_id": "synthetic-previous-wallbox",
    }
    hass.config_entries.async_update_entry(entry, data={**entry.data, "origin": old})
    result = await submit_login(hass, await login_form(hass, entry))
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"device_id": DEVICE, "confirm_local_device": True}
    )
    assert result["errors"] == {"base": "device_mismatch"}
    assert entry.data["origin"] == old


@pytest.mark.parametrize(
    "selection,confirm,error",
    [("missing", True, "invalid_device"), (DEVICE, False, "confirm_device")],
)
async def test_invalid_or_unconfirmed_device_never_commits(
    hass, source, origin_client, selection, confirm, error
):
    entry = await setup_entry(hass, source)
    result = await submit_login(hass, await login_form(hass, entry))
    if selection == "missing":
        with pytest.raises(InvalidData):
            await hass.config_entries.options.async_configure(
                result["flow_id"],
                {"device_id": selection, "confirm_local_device": confirm},
            )
        assert "origin" not in entry.data
        return
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"device_id": selection, "confirm_local_device": confirm}
    )
    assert result["errors"] == {"base": error} and "origin" not in entry.data


async def test_cancel_after_valid_login_preserves_previous_session(
    hass, source, origin_client
):
    entry = await setup_entry(hass, source)
    old = {"token": "synthetic-old", "user_id": UID, "device_id": DEVICE}
    hass.config_entries.async_update_entry(entry, data={**entry.data, "origin": old})
    result = await submit_login(hass, await login_form(hass, entry))
    hass.config_entries.options.async_abort(result["flow_id"])
    assert entry.data["origin"] == old and entry.state is ConfigEntryState.LOADED


async def test_unlink_is_explicit_and_does_not_reload_local_source(
    hass, source, origin_client
):
    entry = await setup_entry(hass, source)
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            "origin": {"token": TOKEN, "user_id": UID, "device_id": DEVICE},
        },
    )
    runtime = entry.runtime_data
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "origin_remove"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": False}
    )
    assert "origin" in entry.data
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY and "origin" not in entry.data
    assert entry.runtime_data is runtime
    origin_client.async_login.assert_not_awaited()


async def test_native_ha_reauth_uses_same_account_device_and_entry(
    hass, source, origin_client
):
    entry = await setup_entry(hass, source)
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            "origin": {"token": "synthetic-old", "user_id": UID, "device_id": DEVICE},
        },
    )
    result = await hass.config_entries.flow.async_init(
        "inateck_wallbox",
        context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=dict(entry.data),
    )
    assert result["step_id"] == "origin_login"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"email": "synthetic@example.test", "password": "synthetic-only"},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": DEVICE, "confirm_local_device": True}
    )
    assert (
        result["type"] is FlowResultType.ABORT
        and result["reason"] == "reauth_successful"
    )
    await hass.async_block_till_done()
    assert (
        entry.data["origin"]["token"] == TOKEN
        and entry.state is ConfigEntryState.LOADED
    )


async def test_bootstrap_requires_consent_before_any_download(hass, source):
    entry = await setup_entry(hass, source)
    with (
        patch(
            "custom_components.inateck_wallbox.origin_flow.async_cached_secret",
            AsyncMock(return_value=None),
        ),
        patch(
            "custom_components.inateck_wallbox.origin_flow.async_prepare_secret",
            AsyncMock(),
        ) as prepare,
    ):
        result = await login_form(hass, entry)
        assert result["step_id"] == "origin_prepare"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"download_app": False}
        )
        assert result["errors"] == {"base": "download_consent"}
        prepare.assert_not_awaited()


async def test_abort_cancels_bootstrap_task_without_saving_account(hass, source):
    import asyncio

    entry = await setup_entry(hass, source)
    cancelled = asyncio.Event()

    async def prepare(hass):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    with (
        patch(
            "custom_components.inateck_wallbox.origin_flow.async_cached_secret",
            AsyncMock(return_value=None),
        ),
        patch(
            "custom_components.inateck_wallbox.origin_flow.async_prepare_secret",
            prepare,
        ),
    ):
        result = await login_form(hass, entry)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"download_app": True}
        )
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        await asyncio.sleep(0)
        hass.config_entries.options.async_abort(result["flow_id"])
        await asyncio.wait_for(cancelled.wait(), 1)
        assert "origin" not in entry.data


async def test_bootstrap_completion_goes_to_login_without_saving_account(hass, source):
    import asyncio

    entry = await setup_entry(hass, source)
    ready = asyncio.Event()

    async def prepare(hass):
        await ready.wait()
        return SECRET

    with (
        patch(
            "custom_components.inateck_wallbox.origin_flow.async_cached_secret",
            AsyncMock(return_value=None),
        ),
        patch(
            "custom_components.inateck_wallbox.origin_flow.async_prepare_secret",
            prepare,
        ),
    ):
        result = await login_form(hass, entry)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"download_app": True}
        )
        ready.set()
        await hass.async_block_till_done()
        flow = hass.config_entries.options.async_get(result["flow_id"])
        assert flow["step_id"] == "origin_login"
        result = await hass.config_entries.options.async_configure(result["flow_id"])
        assert (
            result["type"] is FlowResultType.FORM
            and result["step_id"] == "origin_login"
        )
        assert "origin" not in entry.data


async def test_bootstrap_changed_file_reports_fixed_error(hass, source):
    from custom_components.inateck_wallbox._protocol.bootstrap import BootstrapError

    entry = await setup_entry(hass, source)

    async def prepare(hass):
        raise BootstrapError("app_changed")

    with (
        patch(
            "custom_components.inateck_wallbox.origin_flow.async_cached_secret",
            AsyncMock(return_value=None),
        ),
        patch(
            "custom_components.inateck_wallbox.origin_flow.async_prepare_secret",
            prepare,
        ),
    ):
        result = await login_form(hass, entry)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"download_app": True}
        )
        await hass.async_block_till_done()
        flow = hass.config_entries.options._progress[result["flow_id"]]
        assert flow.cur_step["step_id"] == "origin_prepare"
        assert flow.cur_step["errors"] == {"base": "app_changed"}
        assert "origin" not in entry.data
