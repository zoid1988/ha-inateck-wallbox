"""Hand source repairs to the existing, explicit reconfiguration flow."""

import probatio as p
from homeassistant.components.repairs import FlowType, RepairsFlow
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType

from .const import DOMAIN, MODE_CLOUD
from .policy import data_mode
from .source_issue import async_update_source_issue, source_issue_id


class LocalSourceRepairFlow(RepairsFlow):
    async def async_step_init(self, user_input=None):
        # HA may provide issue metadata here; it is not a user's confirmation.
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None):
        entry_id = self.data.get("entry_id") if isinstance(self.data, dict) else None
        entry = (
            self.hass.config_entries.async_get_entry(entry_id)
            if isinstance(entry_id, str)
            else None
        )
        if (
            entry is None
            or entry.domain != DOMAIN
            or self.issue_id != source_issue_id(entry.entry_id)
        ):
            return self.async_abort(reason="entry_missing")
        source_problem = async_update_source_issue(self.hass, entry)
        # A valid assignment does not restart an entry that failed setup.
        # Keep the explicit reconfiguration path for that local-only problem.
        needs_restart = (
            entry.state is ConfigEntryState.SETUP_ERROR
            and data_mode(entry) != MODE_CLOUD
        )
        if not source_problem and not needs_restart:
            return self.async_create_entry(data={})
        if user_input is None:
            return self.async_show_form(
                step_id="confirm",
                data_schema=p.Schema({}),
                description_placeholders={"name": entry.title},
            )
        # Reuse an already-open reconfiguration rather than creating a second one.
        for flow in self.hass.config_entries.flow.async_progress_by_handler(DOMAIN):
            context = flow["context"]
            if (
                context.get("source") == SOURCE_RECONFIGURE
                and context.get("entry_id") == entry.entry_id
            ):
                return self.async_abort(
                    reason="reconfigure",
                    next_flow=(FlowType.CONFIG_FLOW, flow["flow_id"]),
                )
        result = await self.hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        if result.get("step_id") == "receiver_manage":
            result = await self.hass.config_entries.flow.async_configure(
                result["flow_id"], {"next_step_id": "edit_source"}
            )
        if result["type"] == FlowResultType.ABORT:
            return self.async_abort(reason="reconfigure_unavailable")
        # An abort with next_flow keeps the issue until setup confirms the repair.
        return self.async_abort(
            reason="reconfigure",
            next_flow=(FlowType.CONFIG_FLOW, result["flow_id"]),
        )


async def async_create_fix_flow(hass, issue_id, data):
    return LocalSourceRepairFlow()
