"""Review a source-policy change before committing options or retrying reads."""

from copy import deepcopy

import probatio as p
from homeassistant.config_entries import ConfigEntryState, UnknownEntry
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import selector

from .cloud import CLOUD_ENABLED
from .const import (
    CONF_FALLBACK,
    CONF_MODE,
    CONF_SOURCE_DEVICE,
    MODE_CLOUD,
    MODE_LOCAL,
    MODE_LOCAL_PREFERRED,
)
from .health import connection_report
from .policy import data_mode


def settings_snapshot(entry):
    """Private in-memory comparison only; never serialize account/config data."""
    return deepcopy((dict(entry.data), dict(entry.options)))


class SourcePolicySteps:
    _source_proposal = None
    _source_baseline = None

    def _source_policy_entry(self):
        try:
            entry = self.config_entry
        except UnknownEntry:
            raise AbortFlow("check_entry_removed") from None
        if (
            self._source_baseline is not None
            and settings_snapshot(entry) != self._source_baseline
        ):
            raise AbortFlow("source_settings_changed")
        return entry

    @staticmethod
    def _proposal_errors(entry, proposal):
        if proposal[CONF_MODE] not in (MODE_LOCAL, MODE_LOCAL_PREFERRED, MODE_CLOUD):
            return {"base": "invalid_mode"}
        if (
            proposal[CONF_MODE] == MODE_CLOUD or proposal[CONF_FALLBACK]
        ) and not entry.data.get("origin"):
            return {"base": "origin_required"}
        return {}

    async def async_step_data_source(self, user_input=None):
        entry = self._source_policy_entry()
        if not entry.data.get(CONF_SOURCE_DEVICE):
            return self.async_abort(reason="source_missing")
        if self._source_baseline is None:
            self._source_baseline = settings_snapshot(entry)
        errors = {}
        defaults = self._source_proposal or {
            CONF_MODE: data_mode(entry),
            CONF_FALLBACK: bool(entry.options.get(CONF_FALLBACK, False)),
        }
        if user_input is not None:
            mode = user_input[CONF_MODE]
            defaults = {
                CONF_MODE: mode,
                CONF_FALLBACK: bool(user_input.get(CONF_FALLBACK, False))
                if mode == MODE_LOCAL_PREFERRED
                else False,
            }
            errors = self._proposal_errors(entry, defaults)
            if not errors:
                self._source_proposal = dict(defaults)
                return await self.async_step_source_policy_review()
        return self.async_show_form(
            step_id="data_source",
            errors=errors,
            data_schema=p.Schema(
                {
                    p.Required(
                        CONF_MODE, default=defaults[CONF_MODE]
                    ): selector.SelectSelector(
                        {
                            "options": [MODE_LOCAL_PREFERRED, MODE_LOCAL, MODE_CLOUD],
                            "translation_key": "data_mode",
                            "mode": "dropdown",
                        }
                    ),
                    p.Required(
                        CONF_FALLBACK, default=defaults[CONF_FALLBACK]
                    ): selector.BooleanSelector(),
                }
            ),
        )

    async def async_step_source_policy_review(self, user_input=None):
        entry = self._source_policy_entry()
        if self._source_proposal is None:
            return await self.async_step_data_source()
        if self._proposal_errors(entry, self._source_proposal):
            return await self.async_step_data_source(self._source_proposal)
        mode = self._source_proposal[CONF_MODE]
        code = (
            "cloud"
            if mode == MODE_CLOUD
            else "local"
            if mode == MODE_LOCAL
            else "fallback"
            if self._source_proposal[CONF_FALLBACK]
            else "preferred"
        )
        if code == "local" and entry.options.get(CLOUD_ENABLED, False):
            code = "local_observer"
        report = connection_report(self.hass, entry)
        return self.async_show_menu(
            step_id="source_review_" + code,
            menu_options=[
                "apply_source_policy",
                "data_source",
                "source_policy_review",
                "cancel_source_policy",
            ],
            description_placeholders={
                "required_available": str(report["required_available"]),
                "optional_available": str(report["optional_available"]),
                "optional_assigned": str(report["optional_assigned"]),
            },
        )

    async def async_step_apply_source_policy(self, user_input=None):
        entry = self._source_policy_entry()
        if self._source_proposal is None:
            return await self.async_step_data_source()
        errors = self._proposal_errors(entry, self._source_proposal)
        if errors:
            return await self.async_step_data_source(self._source_proposal)
        mode = self._source_proposal[CONF_MODE]
        options = {**entry.options, **self._source_proposal}
        if mode != MODE_LOCAL:
            options[CLOUD_ENABLED] = False
        runtime = (
            getattr(entry, "runtime_data", None)
            if entry.state is ConfigEntryState.LOADED
            else None
        )
        if dict(entry.options) == options and runtime is not None:
            # Preserve the existing deliberate read-retry path, only on Apply.
            await runtime.source.async_refresh(force=True)
            self._source_policy_entry()
        return self.async_create_entry(title="", data=options)

    async def async_step_cancel_source_policy(self, user_input=None):
        return self.async_abort(reason="source_policy_cancelled")

    async_step_source_review_local = async_step_source_policy_review
    async_step_source_review_local_observer = async_step_source_policy_review
    async_step_source_review_preferred = async_step_source_policy_review
    async_step_source_review_fallback = async_step_source_policy_review
    async_step_source_review_cloud = async_step_source_policy_review
