"""Opt-in local journal lifecycle, bounded HA storage and read-only export."""

import asyncio
import hashlib
import logging
from datetime import timedelta

import probatio as p
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .journal_model import MAX_RECORDS, Journal

KEY_PREFIX = DOMAIN + ".charging_journal."
_LOGGER = logging.getLogger(__name__)


class ChargingJournal:
    def __init__(self, hass, entry, source):
        self.hass, self.entry, self.source = hass, entry, source
        self.store = Store(hass, 1, KEY_PREFIX + entry.entry_id)
        self.book = Journal(hass.config.time_zone, hass.config.currency or "EUR")
        self.invalid_storage = False
        self.storage_error = False
        self.closed = False
        self._listeners = set()
        self._remove = []
        self._lock = asyncio.Lock()
        self._save_cancel = None
        self._sample_handle = None

    async def async_load(self):
        try:
            if (saved := await self.store.async_load()) is not None:
                self.book = Journal.restore(saved)
        except (
            ValueError,
            KeyError,
            TypeError,
            OverflowError,
            OSError,
            HomeAssistantError,
        ):
            self.invalid_storage = True

    @property
    def visible(self):
        return bool(
            self.book.settings["enabled"]
            or self.book.records
            or self.book.current
            or self.invalid_storage
            or er.async_get(self.hass).async_get_entity_id(
                "sensor", DOMAIN, self.entry.entry_id + "_journal"
            )
            is not None
        )

    @property
    def status(self):
        if self.invalid_storage or self.storage_error:
            return "storage_error"
        if not self.book.settings["enabled"]:
            return "disabled"
        if self.book.current:
            return "paused" if self.book.current["paused_at"] else "recording"
        return "waiting" if self.book.previous is None else "idle"

    @callback
    def subscribe(self, listener):
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def _notify(self):
        for listener in tuple(self._listeners):
            listener()

    def current(self):
        return (
            not self.closed
            and self.hass.config_entries.async_get_entry(self.entry.entry_id)
            is self.entry
            and getattr(getattr(self.entry, "runtime_data", None), "journal", None)
            is self
        )

    async def async_start(self):
        self._remove = [
            self.source.async_subscribe("power", self._schedule_sample),
            async_track_time_interval(
                self.hass, self._schedule_sample, timedelta(seconds=30)
            ),
        ]
        self.sample()

    @callback
    def _schedule_sample(self, now=None):
        # A decoded reply updates power and counter as separate HA events.
        # Observe their settled state once, rather than inventing a counter tail.
        if self._sample_handle is None and self.current():

            @callback
            def sample():
                self._sample_handle = None
                self.sample()

            self._sample_handle = self.hass.loop.call_soon(sample)

    @callback
    def sample(self, now=None):
        if not self.current() or self.invalid_storage:
            return
        now = dt_util.utcnow()
        was_open, old_count = self.book.current is not None, len(self.book.records)
        self.book.prune(now)
        if not self.book.settings["enabled"]:
            if len(self.book.records) != old_count:
                self._schedule_save()
            if self.visible:
                self._notify()  # Disabled history still changes calendar period.
            return
        power, counter, energy_ok = None, None, False
        active = self.source.active_source
        epoch = active
        if active == "local":
            local = self.source.local
            power_state = local.state("power")
            fresh = (
                power_state
                and 0 <= (now - power_state.last_reported).total_seconds() <= 90
            )
            if fresh and self.source.available("power"):
                power = self.source.value("power")
            binding = local.bindings.get("total_energy", "")
            epoch = hashlib.sha256(
                (local.device_id + ":" + binding).encode()
            ).hexdigest()
            if "total_energy" in local.fields:
                energy_state = local.state("total_energy")
                energy_ok = bool(
                    energy_state
                    and 0 <= (now - energy_state.last_reported).total_seconds() <= 90
                    and self.source.available("total_energy")
                    and (
                        "energy_problem" not in local.fields
                        or local.available("energy_problem")
                        and local.value("energy_problem") is False
                    )
                )
                counter = self.source.value("total_energy") if energy_ok else None
        elif active == "cloud" and self.source.available("power"):
            power = self.source.value("power")
        self.book.observe(
            now, power, counter, source=active, epoch=epoch, energy_ok=energy_ok
        )
        self._notify()
        if (
            was_open
            or self.book.current is not None
            or len(self.book.records) != old_count
        ):
            self._schedule_save()

    @callback
    def _schedule_save(self):
        if self._save_cancel is None and not self.closed:
            from homeassistant.helpers.event import async_call_later

            @callback
            def save(now):
                self._save_cancel = None
                if self.current():
                    self.hass.async_create_task(
                        self.async_save(), "Save Inateck charging journal"
                    )

            self._save_cancel = async_call_later(self.hass, 30, save)

    async def async_save(self, *, final=False):
        if self.invalid_storage or self.closed and not final:
            return
        async with self._lock:
            try:
                await self.store.async_save(self.book.dump())
                self.storage_error = False
            except OSError:
                self.storage_error = True
                _LOGGER.error(
                    "Could not save charging journal; in-memory observations retained"
                )
            self._notify()

    async def async_configure(self, values, revision):
        self._check_revision(revision)
        self.book.configure(values, dt_util.utcnow())
        self.sample()
        self._notify()
        await self.async_save()
        if self.storage_error:
            raise ValueError("storage_error")

    async def async_tariff(self, day, price, revision):
        self._check_revision(revision)
        self.book.add_tariff(day, price, dt_util.utcnow())
        await self.async_save()
        if self.storage_error:
            raise ValueError("storage_error")

    def _check_revision(self, revision):
        if not self.current() or self.entry.state is not ConfigEntryState.LOADED:
            raise ValueError("not_running")
        if self.invalid_storage:
            raise ValueError("invalid_storage")
        if revision != self.book.settings_revision:
            raise ValueError("settings_changed")

    async def async_stop(self):
        if self.closed:
            return
        self.closed = True
        for remove in self._remove:
            remove()
        self._remove.clear()
        if self._sample_handle:
            self._sample_handle.cancel()
            self._sample_handle = None
        if self._save_cancel:
            self._save_cancel()
            self._save_cancel = None
        self.book.finish("restart")
        if self.visible:
            await self.async_save(final=True)

    async def async_remove(self):
        await self.async_stop()
        async with self._lock:
            await self.store.async_remove()


@callback
def register_export(hass):
    if hass.services.has_service(DOMAIN, "export_journal"):
        return

    async def export(call):
        if call.context.user_id:
            user = await hass.auth.async_get_user(call.context.user_id)
            if user is None or not user.is_admin:
                raise Unauthorized()
        entry = hass.config_entries.async_get_entry(call.data["entry_id"])
        journal = getattr(getattr(entry, "runtime_data", None), "journal", None)
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
            or journal is None
            or not journal.current()
            or journal.invalid_storage
        ):
            raise HomeAssistantError("Charging journal is not available")
        return {
            "filename": "inateck-journal-" + dt_util.now().date().isoformat() + ".csv",
            "csv": journal.book.export_csv(call.data["limit"]),
            "currency": journal.book.settings["currency"],
            "timezone": journal.book.settings["timezone"],
        }

    hass.services.async_register(
        DOMAIN,
        "export_journal",
        export,
        schema=p.Schema(
            {
                p.Required("entry_id"): str,
                p.Optional("limit", default=MAX_RECORDS): p.All(
                    p.Coerce(int), p.Range(min=1, max=MAX_RECORDS)
                ),
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )
