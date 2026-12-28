"""Read-only source selection; close cloud while the local-preferred path is usable."""

import asyncio
from datetime import timedelta

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval

from .cloud import CLOUD_ENABLED
from .const import (
    BACKEND_ORIGIN,
    CONF_BACKEND,
    CONF_FALLBACK,
    CONF_MODE,
    MODE_CLOUD,
    MODE_LOCAL,
    MODE_LOCAL_PREFERRED,
)
from .source import retained_local_fields

MEASUREMENT_KEYS = (
    "status",
    "power",
    "current",
    "current_limit",
    "voltage",
    "temperature",
)
LOCAL_ONLY_KEYS = (
    "connection",
    "energy_status",
    "energy_problem",
    "reply_age",
    "receiver_connection",
    "receiver_confirmed",
)
LOCAL_LOSS_SECONDS = 30
LOCAL_RECOVERY_SECONDS = 10


def data_mode(entry):
    default = (
        MODE_CLOUD if entry.data.get(CONF_BACKEND) == BACKEND_ORIGIN else MODE_LOCAL
    )
    mode = entry.options.get(CONF_MODE, default)
    return mode if mode in (MODE_LOCAL, MODE_CLOUD, MODE_LOCAL_PREFERRED) else default


class SelectedSource:
    """Never splice cloud raw counters into existing local energy statistics.

    Optional ESP diagnostics bound reply freshness. Unchanged measurements do
    not become stale merely because their last_changed is old.
    """

    def __init__(self, hass, entry, local, cloud):
        self.hass, self.entry, self.local, self.cloud = hass, entry, local, cloud
        self._listeners = set()
        self._unsub = []
        self._closed = False
        self._task = None
        self._dirty = False
        self._lock = asyncio.Lock()
        self._now = hass.loop.time
        self._local_selected = self._local_usable()
        self._fallback_eligible = False
        self._mode = data_mode(entry)
        self._lost_since = None
        self._recovered_since = None

    @property
    def fields(self):
        return tuple(
            dict.fromkeys(
                (
                    *(self.local.fields if self.local else MEASUREMENT_KEYS),
                    *(retained_local_fields(self.entry) if self.local is None else ()),
                    *(("local_status",) if self.local else ()),
                    "active_source",
                )
            )
        )

    def _local_usable(self):
        return bool(
            self.local
            and self.local.available("status")
            and self.local.available("power")
        )

    @property
    def active_source(self):
        mode = data_mode(self.entry)
        if mode == MODE_LOCAL:
            return "local" if self._local_usable() else "none"
        if mode == MODE_LOCAL_PREFERRED and self._local_selected:
            return "local" if self._local_usable() else "none"
        if (
            mode == MODE_CLOUD or bool(self.entry.options.get(CONF_FALLBACK))
        ) and self.cloud.value("fresh"):
            return "cloud"
        return "none"

    def _route(self, key):
        if self.local and key in LOCAL_ONLY_KEYS:
            return self.local
        if data_mode(self.entry) == MODE_LOCAL:
            return self.local
        active = self.active_source
        if active == "local":
            return self.local
        if active == "cloud" and key in MEASUREMENT_KEYS:
            return self.cloud
        return None

    def available(self, key):
        if key == "local_status":
            return self.local is not None
        if key == "active_source":
            return True
        source = self._route(key)
        return bool(source and key in source.fields and source.available(key))

    def value(self, key):
        if key == "active_source":
            return self.active_source
        if key == "local_status":
            return self.local.health if self.local else None
        source = self._route(key)
        return source.value(key) if source and key in source.fields else None

    @callback
    def async_subscribe(self, key, listener):
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def _notify(self):
        for listener in tuple(self._listeners):
            listener()

    @callback
    def _local_changed(self, now=None):
        if self._closed:
            return
        self._dirty = True
        self._notify()
        if self._task is None or self._task.done():
            self._task = self.hass.async_create_task(
                self._flush(), "Inateck source selection"
            )

    async def _flush(self):
        while self._dirty and not self._closed:
            self._dirty = False
            await self.async_refresh()

    async def async_start(self):
        if self.local:
            self._unsub.extend(
                self.local.async_subscribe(key, self._local_changed)
                for key in self.local.fields
            )
        self._unsub.append(self.cloud.async_subscribe("fresh", self._notify))
        self._unsub.append(
            async_track_time_interval(
                self.hass, self._local_changed, timedelta(seconds=5)
            )
        )
        await self.async_refresh()

    async def async_refresh(self, *, force=False):
        async with self._lock:
            if self._closed:
                return
            mode = data_mode(self.entry)
            if mode != self._mode:
                self._mode = mode
                self._local_selected = self._local_usable()
                self._lost_since = self._recovered_since = None
                self._fallback_eligible = False
            if mode == MODE_LOCAL_PREFERRED:
                now = self._now()
                if self._local_usable():
                    self._lost_since = None
                    if not self._local_selected:
                        if self._recovered_since is None:
                            self._recovered_since = now
                        if now - self._recovered_since >= LOCAL_RECOVERY_SECONDS:
                            self._local_selected = True
                            self._fallback_eligible = False
                else:
                    self._recovered_since = None
                    if self._lost_since is None:
                        self._lost_since = now
                    if now - self._lost_since >= LOCAL_LOSS_SECONDS:
                        self._local_selected = False
                        self._fallback_eligible = True
                enabled = (
                    self._fallback_eligible
                    and not self._local_selected
                    and bool(self.entry.options.get(CONF_FALLBACK, False))
                )
            else:
                # Preserve the old, explicitly enabled diagnostic observer in
                # local mode. Local-preferred always overrides it while healthy.
                enabled = mode == MODE_CLOUD or bool(
                    self.entry.options.get(CLOUD_ENABLED, False)
                )
            await self.cloud.async_apply(enabled=enabled, force=force)
            self._notify()

    async def async_stop(self):
        self._closed = True
        for remove in self._unsub:
            remove()
        self._unsub.clear()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.cloud.async_stop()
