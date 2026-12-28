"""Read-only connection check inside the existing HA options flow."""

from homeassistant.config_entries import UnknownEntry

from .health import connection_report


class ConnectionCheckSteps:
    async def async_step_connection_check(self, user_input=None):
        return self._show_connection_check("active")

    async def async_step_check_local(self, user_input=None):
        return self._show_connection_check("local")

    async def async_step_check_cloud(self, user_input=None):
        return self._show_connection_check("cloud")

    async def async_step_check_energy(self, user_input=None):
        return self._show_connection_check("energy")

    async def async_step_check_fields(self, user_input=None):
        return self._show_connection_check("fields")

    def _show_connection_check(self, layer):
        try:
            entry = self.config_entry
        except UnknownEntry:
            return self.async_abort(reason="check_entry_removed")
        if self.hass.config_entries.async_get_entry(entry.entry_id) is not entry:
            return self.async_abort(reason="check_entry_removed")
        report = connection_report(self.hass, entry)
        values = {
            key: str(report[key])
            for key in ("required_available", "optional_available", "optional_assigned")
        }
        values.update(
            {
                "count_" + key: str(value)
                for key, value in report["field_counts"].items()
            }
        )
        symbols = {
            "available": "✓",
            "unassigned": "—",
            "not_running": "⏸",
            "waiting": "⏸",
            "unavailable": "?",
        }
        values.update(
            {
                "field_" + key: symbols.get(state, "⚠")
                for key, state in report["local"]["fields"].items()
            }
        )
        if layer == "fields":
            step, choices = "check_fields", ["check_fields", "connection_check"]
        elif layer == "active":
            status = (
                report["active_source"] if report["runtime_available"] else "stopped"
            )
            step = "check_active_" + status
            choices = [
                "check_local",
                "check_cloud",
                "check_energy",
                "check_fields",
                "connection_check",
                "init",
            ]
        else:
            status = report["energy"] if layer == "energy" else report[layer]["status"]
            step = "check_" + layer + "_" + status
            choices = ["check_" + layer, "connection_check"]
        return self.async_show_menu(
            step_id=step, menu_options=choices, description_placeholders=values
        )

    async_step_check_active_local = async_step_connection_check
    async_step_check_active_cloud = async_step_connection_check
    async_step_check_active_none = async_step_connection_check
    async_step_check_active_stopped = async_step_connection_check
    async_step_check_local_receiver_unavailable = async_step_check_local
    async_step_check_local_receiver_unconfirmed = async_step_check_local
    async_step_check_local_connection_unknown = async_step_check_local
    async_step_check_local_wallbox_disconnected = async_step_check_local
    async_step_check_local_freshness_unknown = async_step_check_local
    async_step_check_local_stale = async_step_check_local
    async_step_check_local_waiting_for_data = async_step_check_local
    async_step_check_local_source_unavailable = async_step_check_local
    async_step_check_local_freshness_unmonitored = async_step_check_local
    async_step_check_local_receiving = async_step_check_local
    async_step_check_local_not_configured = async_step_check_local
    async_step_check_local_not_running = async_step_check_local
    async_step_check_local_mapping_problem = async_step_check_local
    async_step_check_local_invalid_reading = async_step_check_local
    async_step_check_cloud_disabled = async_step_check_cloud
    async_step_check_cloud_setup_required = async_step_check_cloud
    async_step_check_cloud_connecting = async_step_check_cloud
    async_step_check_cloud_waiting_for_device = async_step_check_cloud
    async_step_check_cloud_receiving = async_step_check_cloud
    async_step_check_cloud_no_device_data = async_step_check_cloud
    async_step_check_cloud_reconnecting = async_step_check_cloud
    async_step_check_cloud_reauth_required = async_step_check_cloud
    async_step_check_cloud_device_mismatch = async_step_check_cloud
    async_step_check_cloud_account_error = async_step_check_cloud
    async_step_check_cloud_retry_exhausted = async_step_check_cloud
    async_step_check_cloud_internal_error = async_step_check_cloud
    async_step_check_cloud_unknown = async_step_check_cloud
    async_step_check_cloud_not_running = async_step_check_cloud
    async_step_check_energy_not_configured = async_step_check_energy
    async_step_check_energy_unknown = async_step_check_energy
    async_step_check_energy_reported_problem = async_step_check_energy
    async_step_check_energy_no_problem_reported = async_step_check_energy
