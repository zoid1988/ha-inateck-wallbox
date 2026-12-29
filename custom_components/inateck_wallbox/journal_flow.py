"""Local journal settings and CSV preview inside the existing HA options UI."""

from decimal import Decimal
from zoneinfo import ZoneInfo

import probatio as p
from homeassistant.config_entries import ConfigEntryState, UnknownEntry
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util


class JournalSteps:
    _journal_revision = None

    def _journal(self):
        try:
            entry = self.config_entry
        except UnknownEntry:
            raise AbortFlow("check_entry_removed") from None
        journal = getattr(getattr(entry, "runtime_data", None), "journal", None)
        if (
            journal is None
            or not journal.current()
            or entry.state is not ConfigEntryState.LOADED
        ):
            raise AbortFlow("journal_not_running")
        return journal

    async def async_step_journal(self, user_input=None):
        journal = self._journal()
        summary = journal.book.summary(dt_util.utcnow())
        currency = journal.book.settings["currency"]
        return self.async_show_menu(
            step_id="journal",
            menu_options=[
                "journal_settings",
                "journal_tariff",
                "journal_export",
                "init",
            ],
            description_placeholders={
                "enabled": "✓" if journal.book.settings["enabled"] else "—",
                "open": "✓" if journal.book.current else "—",
                "storage": "⚠"
                if journal.invalid_storage or journal.storage_error
                else "—",
                "records": str(len(journal.book.records)),
                "timezone": journal.book.settings["timezone"],
                "currency": journal.book.settings["currency"],
                "today_energy": summary["energy_kwh"] + " kWh"
                if summary["energy_kwh"] is not None
                else "—",
                "today_partial": summary["recorded_energy_kwh"] + " kWh"
                if summary["recorded_energy_kwh"] is not None
                else "—",
                "today_cost": format(Decimal(summary["cost"]), ".2f") + " " + currency
                if summary["cost"] is not None
                else "—",
                "issues": str(len(summary["issues"])),
                "tariffs": "\n".join(
                    "- " + t["day"] + ": " + t["price"] + " " + currency + "/kWh"
                    for t in journal.book.tariffs
                )
                or "—",
            },
        )

    async def async_step_journal_settings(self, user_input=None):
        journal = self._journal()
        errors = {}
        if user_input is None:
            self._journal_revision = journal.book.settings_revision
        else:
            try:
                values = dict(user_input)
                for key in ("threshold_w", "idle_minutes"):
                    if values[key] == int(values[key]):
                        values[key] = int(values[key])
                await journal.async_configure(values, self._journal_revision)
                return await self.async_step_journal()
            except ValueError as error:
                reason = str(error)
                errors["base"] = "journal_" + (
                    reason
                    if reason
                    in {
                        "not_running",
                        "invalid_storage",
                        "storage_error",
                        "settings_changed",
                        "currency_locked",
                    }
                    else "invalid_settings"
                )
                self._journal_revision = journal.book.settings_revision
        settings = dict(journal.book.settings)
        if errors.get("base") == "journal_invalid_settings" and user_input:
            settings.update(
                {key: value for key, value in user_input.items() if key in settings}
            )
        return self.async_show_form(
            step_id="journal_settings",
            errors=errors,
            description_placeholders={"timezone": settings["timezone"]},
            data_schema=p.Schema(
                {
                    p.Required(
                        "enabled", default=settings["enabled"]
                    ): selector.BooleanSelector(),
                    p.Required(
                        "use_energy", default=settings["use_energy"]
                    ): selector.BooleanSelector(),
                    p.Required(
                        "threshold_w", default=settings["threshold_w"]
                    ): selector.NumberSelector(
                        {
                            "min": 1,
                            "max": 5000,
                            "step": 1,
                            "mode": "box",
                            "unit_of_measurement": "W",
                        }
                    ),
                    p.Required(
                        "idle_minutes", default=settings["idle_minutes"]
                    ): selector.NumberSelector(
                        {
                            "min": 1,
                            "max": 60,
                            "step": 1,
                            "mode": "box",
                            "unit_of_measurement": "min",
                        }
                    ),
                    p.Required(
                        "currency", default=settings["currency"]
                    ): selector.TextSelector(),
                }
            ),
        )

    async def async_step_journal_tariff(self, user_input=None):
        journal = self._journal()
        errors = {}
        if user_input is None:
            self._journal_revision = journal.book.settings_revision
        else:
            try:
                await journal.async_tariff(
                    user_input["effective_date"],
                    user_input["price"],
                    self._journal_revision,
                )
                return await self.async_step_journal()
            except ValueError as error:
                reason = str(error)
                errors["base"] = "journal_" + (
                    reason
                    if reason
                    in {
                        "not_running",
                        "invalid_storage",
                        "storage_error",
                        "settings_changed",
                        "tariff_history_locked",
                        "tariff_limit",
                    }
                    else "invalid_price"
                )
                self._journal_revision = journal.book.settings_revision
        today = (
            dt_util.utcnow()
            .astimezone(ZoneInfo(journal.book.settings["timezone"]))
            .date()
            .isoformat()
        )
        return self.async_show_form(
            step_id="journal_tariff",
            errors=errors,
            description_placeholders={
                "currency": journal.book.settings["currency"],
                "timezone": journal.book.settings["timezone"],
            },
            data_schema=p.Schema(
                {
                    p.Required(
                        "effective_date", default=today
                    ): selector.DateSelector(),
                    p.Required("price"): selector.NumberSelector(
                        {"min": 0, "max": 10000, "step": "any", "mode": "box"}
                    ),
                }
            ),
        )

    async def async_step_journal_export(self, user_input=None):
        journal = self._journal()
        if journal.invalid_storage:
            raise AbortFlow("journal_invalid_storage")
        return self.async_show_menu(
            step_id="journal_export",
            menu_options=["journal"],
            description_placeholders={"csv": journal.book.export_csv(50)},
        )
