"""HA-only account linking/re-authentication; existing local data stays independent."""

from datetime import UTC, datetime

import probatio as p
from homeassistant.config_entries import OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers import selector

from ._protocol.bootstrap import BootstrapError
from ._protocol.origin import OriginError, OriginProblem
from .cloud import CLOUD_ENABLED
from .origin_account import (
    async_cached_secret,
    async_prepare_secret,
    make_origin_client,
)

CONF_ORIGIN = "origin"


class OriginSteps:
    _origin_secret = None
    _origin_account = None
    _origin_devices = ()
    _origin_bootstrap_task = None
    _origin_bootstrap_error = None

    def _origin_target(self):
        return (
            self.config_entry
            if isinstance(self, OptionsFlow)
            else self._get_reauth_entry()
        )

    async def async_step_origin_prepare(self, user_input=None):
        errors = {}
        if self._origin_bootstrap_error:
            errors["base"] = self._origin_bootstrap_error
            self._origin_bootstrap_error = None
            # HA can forward the previous consent input through an immediately
            # completed progress step. Never auto-retry a failed download.
            user_input = None
        if user_input is not None:
            if not user_input.get("download_app"):
                errors["base"] = "download_consent"
            else:
                self._origin_bootstrap_task = self.hass.async_create_task(
                    async_prepare_secret(self.hass)
                )
                return await self.async_step_origin_download()
        return self.async_show_form(
            step_id="origin_prepare",
            errors=errors,
            data_schema=p.Schema(
                {p.Required("download_app", default=False): selector.BooleanSelector()}
            ),
        )

    async def async_step_origin_download(self, user_input=None):
        task = self._origin_bootstrap_task
        if task is None:
            return await self.async_step_origin_prepare()
        if task.done():
            try:
                self._origin_secret = task.result()
            except BootstrapError as error:
                self._origin_bootstrap_error = error.reason
                return self.async_show_progress_done(next_step_id="origin_prepare")
            finally:
                self._origin_bootstrap_task = None
            return self.async_show_progress_done(next_step_id="origin_login")
        return self.async_show_progress(
            step_id="origin_download",
            progress_action="download_app",
            progress_task=task,
        )

    async def async_step_origin_login(self, user_input=None):
        if self._origin_secret is None:
            self._origin_secret = await async_cached_secret(self.hass)
        if self._origin_secret is None:
            return await self.async_step_origin_prepare()
        errors = {}
        if user_input is not None and (
            CONF_EMAIL in user_input or CONF_PASSWORD in user_input
        ):
            password = user_input.pop(CONF_PASSWORD, "")
            email = user_input.pop(CONF_EMAIL, "")
            self._origin_account, self._origin_devices = None, ()
            try:
                client = make_origin_client(self.hass, self._origin_secret)
                session = await client.async_login(email, password)
                password = email = None
                account = await client.async_profile(session)
                old = self._origin_target().data.get(CONF_ORIGIN, {})
                if old and account.session.user_id != old.get("user_id"):
                    raise OriginError(OriginProblem.ACCOUNT_MISMATCH)
                inventory = await client.async_devices(account)
                # Explicit user confirmation binds the chosen cloud device to
                # this local source. No automatic cross-transport identity claim.
                supported = tuple(
                    d
                    for d in inventory.devices
                    if d.product_model_code == 5242913
                    or d.product_model == "VCS-Z4-22S"
                )
                if not supported:
                    errors["base"] = "no_devices"
                else:
                    self._origin_account, self._origin_devices = account, supported
                    return await self.async_step_origin_device()
            except OriginError as error:
                errors["base"] = {
                    OriginProblem.INVALID_LOGIN: "invalid_auth",
                    OriginProblem.AUTH_REQUIRED: "invalid_auth",
                    OriginProblem.ACCOUNT_MISMATCH: "account_mismatch",
                    OriginProblem.ACCESS_DENIED: "access_denied",
                    OriginProblem.RATE_LIMITED: "rate_limited",
                    OriginProblem.NETWORK: "cannot_connect",
                    OriginProblem.SERVER: "cannot_connect",
                }.get(error.reason, "invalid_response")
            finally:
                password = email = None
        return self.async_show_form(
            step_id="origin_login",
            errors=errors,
            data_schema=p.Schema(
                {
                    p.Required(CONF_EMAIL): selector.TextSelector({"type": "email"}),
                    p.Required(p.Secret(CONF_PASSWORD)): selector.TextSelector(
                        {"type": "password"}
                    ),
                }
            ),
        )

    async def async_step_origin_device(self, user_input=None):
        if self._origin_account is None:
            return await self.async_step_origin_login()
        errors = {}
        if user_input is not None:
            device = next(
                (
                    d
                    for d in self._origin_devices
                    if d.device_id == user_input.get("device_id")
                ),
                None,
            )
            old = self._origin_target().data.get(CONF_ORIGIN, {})
            if device is None:
                errors["base"] = "invalid_device"
            elif old and device.device_id != old.get("device_id"):
                errors["base"] = "device_mismatch"
            elif not user_input.get("confirm_local_device"):
                errors["base"] = "confirm_device"
            else:
                account = self._origin_account
                value = {
                    "token": account.session.token,
                    "user_id": account.session.user_id,
                    "device_id": device.device_id,
                    "auth_id": device.auth_id,
                    "mac_address": device.mac_address,
                    "product_model": device.product_model,
                    "product_model_code": device.product_model_code,
                    "verified_at": datetime.now(UTC).isoformat(),
                }
                entry = self._origin_target()
                data = {**entry.data, CONF_ORIGIN: value}
                # Only a fully validated, explicitly selected candidate replaces
                # the previous session. No password, digest or full profile saved.
                self._origin_account, self._origin_devices = None, ()
                if isinstance(self, OptionsFlow):
                    self.hass.config_entries.async_update_entry(entry, data=data)
                    return self.async_create_entry(title="", data=dict(entry.options))
                return self.async_update_reload_and_abort(entry, data=data)
        options = [
            {
                "value": d.device_id,
                "label": d.name + (" · " + d.product_model if d.product_model else ""),
            }
            for d in self._origin_devices
        ]
        return self.async_show_form(
            step_id="origin_device",
            errors=errors,
            description_placeholders={"local_name": self._origin_target().title},
            data_schema=p.Schema(
                {
                    p.Required("device_id"): selector.SelectSelector(
                        {"options": options, "mode": "dropdown"}
                    ),
                    p.Required(
                        "confirm_local_device", default=False
                    ): selector.BooleanSelector(),
                }
            ),
        )


class OriginOptionsFlow(OriginSteps, OptionsFlow):
    async def async_step_init(self, user_input=None):
        choices = ["origin_login"]
        if self.config_entry.data.get(CONF_ORIGIN):
            choices.append("origin_remove")
            choices.append("cloud_readings")
        return self.async_show_menu(step_id="init", menu_options=choices)

    async def async_step_origin_remove(self, user_input=None):
        if user_input is not None and user_input.get("confirm"):
            entry = self.config_entry
            data = {k: v for k, v in entry.data.items() if k != CONF_ORIGIN}
            self.hass.config_entries.async_update_entry(entry, data=data)
            return self.async_create_entry(
                title="", data={**entry.options, CLOUD_ENABLED: False}
            )
        return self.async_show_form(
            step_id="origin_remove",
            data_schema=p.Schema(
                {p.Required("confirm", default=False): selector.BooleanSelector()}
            ),
        )

    async def async_step_cloud_readings(self, user_input=None):
        entry = self.config_entry
        if not entry.data.get(CONF_ORIGIN):
            return self.async_abort(reason="origin_not_configured")
        if user_input is not None:
            enabled = user_input[CLOUD_ENABLED]
            if (
                enabled
                and entry.options.get(CLOUD_ENABLED)
                and hasattr(entry, "runtime_data")
            ):
                await entry.runtime_data.cloud.async_apply(force=True)
            return self.async_create_entry(
                title="", data={**entry.options, CLOUD_ENABLED: enabled}
            )
        return self.async_show_form(
            step_id="cloud_readings",
            data_schema=p.Schema(
                {
                    p.Required(
                        CLOUD_ENABLED,
                        default=bool(entry.options.get(CLOUD_ENABLED, False)),
                    ): selector.BooleanSelector()
                }
            ),
        )
