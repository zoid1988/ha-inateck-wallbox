"""Locked local-only controls over the existing ESPHome client; no account I/O."""

import asyncio
import base64
import json
import re
import secrets
from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_time_interval

from .const import CONF_SOURCE_DEVICE

ACTION = "inateck_receiver_control_v1"
LEVELS = (6, 8, 10, 13, 16, 20, 24, 32)
# Hardware acceptance is deliberately not a HA option or persisted setting.
HARDWARE_ACCEPTED = False
# Prepared owner opt-in, independent of hardware acceptance and device reports.
# No public setup UI enables this while the control adapter is release-locked.
OWNER_ENABLED = "local_control_enabled"
PHASES = {
    "locked",
    "idle",
    "prepared",
    "awaiting_write",
    "awaiting_evidence",
    "ack_only",
    "evidence_only",
    "confirmed",
    "no_change",
    "rejected",
    "unconfirmed",
    "expired",
    "cancelled",
    "disconnected",
}
PENDING = {
    "prepared",
    "awaiting_write",
    "awaiting_evidence",
    "ack_only",
    "evidence_only",
}
REASONS = {
    "none",
    "hardware_not_accepted",
    "disabled",
    "no_link",
    "busy",
    "stale",
    "unsupported",
    "bad_state",
    "alarm",
    "already_target",
    "invalid_limit",
    "installation_limit",
    "write_timeout",
    "write_failed",
    "ack_rejected",
    "feedback_timeout",
    "ack_missing",
    "cancelled",
    "link_changed",
    "preparation_expired",
    "invalid_request",
    "target_mismatch",
    "boot_changed",
    "not_found",
    "request_conflict",
    "encoding_unavailable",
    "policy_changed",
}
FIELDS = {
    "schema",
    "request_id",
    "boot_id",
    "target_mac",
    "hardware_accepted",
    "ceiling",
    "offered",
    "phase",
    "reason",
    "pending",
    "dispatched",
    "ack",
    "effect",
}


class ControlError(Exception):
    """Fixed reason only; peer exceptions and response text never reach HA errors."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def endpoint(hass, device_id):
    device = dr.async_get(hass).async_get(device_id)
    entry = (
        hass.config_entries.async_get_entry(device.config_entry_id) if device else None
    )
    runtime = getattr(entry, "runtime_data", None) if entry else None
    if (
        not entry
        or entry.domain != "esphome"
        or entry.state is not ConfigEntryState.LOADED
        or runtime is None
        or not runtime.available
        or runtime.main_device_entry_id != device_id
    ):
        raise ControlError("offline")
    try:
        key = base64.b64decode(runtime.client.noise_psk or "", validate=True)
    except ValueError, TypeError:
        key = b""
    if len(key) != 32 or not any(key):
        raise ControlError("unsupported")
    from aioesphomeapi import UserServiceArgType
    from aioesphomeapi.model import SupportsResponseType

    services = [s for s in runtime.services.values() if s.name == ACTION]
    expected = {
        "operation",
        "request_id",
        "target_mac",
        "expected_boot",
        "action",
        "amps",
    }
    if len(services) != 1:
        raise ControlError("unsupported")
    service = services[0]
    if (
        service.supports_response != SupportsResponseType.ONLY
        or len(service.args) != 6
        or {a.name for a in service.args} != expected
        or any(
            a.type
            != (
                UserServiceArgType.INT
                if a.name == "amps"
                else UserServiceArgType.STRING
            )
            for a in service.args
        )
    ):
        raise ControlError("unsupported")
    return runtime, service


class LocalControls:
    def __init__(
        self,
        hass,
        entry,
        *,
        accepted=HARDWARE_ACCEPTED,
        poll_seconds=0.25,
        timeout_seconds=16,
    ):
        self.hass, self.entry = hass, entry
        self._accepted, self._poll_seconds = accepted, poll_seconds
        self._timeout_seconds = timeout_seconds
        self.supported = False
        self.status = "locked" if not accepted else "offline"
        self.options = []
        self._caps = None
        self._caps_policy = None
        self._bound_target = None
        self._bound_context = None
        self._last_context = None
        self._listeners = set()
        self._tasks = set()
        self._lock = asyncio.Lock()
        self._unsub = None
        self._stopped = False
        self._rpc_counts = {"inspect": 0, "submit": 0, "status": 0}

    def diagnostic_summary(self):
        """Fixed local observations, with no RPC or identifying payload."""
        statuses = PHASES | {
            "pending",
            "offline",
            "unsupported",
            "busy",
            "invalid_limit",
            "installation_limit",
            "invalid_reply",
            "control_failed",
            "disabled",
            "policy_changed",
        }
        return {
            "release_locked": not self._accepted,
            "owner_enabled": self.owner_enabled,
            "interface_seen": self.supported,
            "status": self.status if self.status in statuses else "unsupported",
            "monitoring": bool(self._tasks),
            "stopped": self._stopped,
            "receiver_release": (
                "not_observed"
                if self._caps is None
                else "accepted"
                if self._caps["hardware_accepted"]
                else "locked"
            ),
            "rpc_attempts": dict(self._rpc_counts),
        }

    def subscribe(self, listener):
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    def _notify(self):
        for listener in tuple(self._listeners):
            listener()

    @property
    def stopped(self):
        return self._stopped

    @property
    def owner_enabled(self):
        return self.entry.options.get(OWNER_ENABLED) is True

    def _check_policy(self, policy):
        # Config-entry options are immutable objects. A replacement invalidates
        # the pending intent even if consent was revoked and then restored.
        if self.entry.options is not policy:
            raise ControlError("policy_changed")
        if policy.get(OWNER_ENABLED) is not True:
            raise ControlError("disabled")

    @property
    def available(self):
        if (
            self._stopped
            or self._lock.locked()
            or not self._accepted
            or not self.owner_enabled
            or not self._caps
            or self._caps_policy is not self.entry.options
            or not self._caps["hardware_accepted"]
            or self._caps["reason"] == "disabled"
            or self._caps["pending"]
        ):
            return False
        try:
            endpoint(self.hass, self.entry.data.get(CONF_SOURCE_DEVICE))
        except ControlError, AttributeError:
            return False
        return True

    async def async_start(self):
        self._stopped = False
        await self.async_refresh()

        async def refresh(_):
            await self.async_refresh()

        self._unsub = async_track_time_interval(
            self.hass, refresh, timedelta(seconds=5)
        )

    async def async_stop(self):
        self._stopped = True
        if self._unsub:
            self._unsub()
            self._unsub = None
        current = asyncio.current_task()
        jobs = [t for t in self._tasks if t is not current]
        for task in jobs:
            task.cancel()
        if jobs:
            await asyncio.gather(*jobs, return_exceptions=True)
        self._caps = None
        self._caps_policy = None
        self.options = []

    async def async_refresh(self):
        if self._stopped:
            return
        try:
            endpoint(self.hass, self.entry.data.get(CONF_SOURCE_DEVICE))
            self.supported = True
            if not self._accepted:
                self.status = (
                    "locked"  # Metadata-only check; no RPC while release locked.
                )
            elif not self.owner_enabled:
                self._caps = self._caps_policy = None
                self.options = []
                self.status = "disabled"
            elif not self._lock.locked():
                await self._probe()
        except ControlError as error:
            self._caps = None
            self._caps_policy = None
            self.options = []
            self.status = error.reason
        except AttributeError, TypeError, ImportError:
            # Optional adapter-version mismatch must not break read-only setup.
            self._caps = None
            self._caps_policy = None
            self.options = []
            self.status = "unsupported"
        self._notify()

    async def _rpc(
        self, operation, request_id, action="", amps=0, caps=None, policy=None
    ):
        if not self._accepted:
            raise ControlError("locked")
        policy = self.entry.options if policy is None else policy
        self._check_policy(policy)
        source = self.entry.data.get(CONF_SOURCE_DEVICE)
        runtime, service = endpoint(self.hass, source)
        if caps and (
            self._bound_context is None
            or self._bound_context[0] != source
            or self._bound_context[1] is not runtime
        ):
            raise ControlError("unconfirmed")
        expected = caps or {}
        target = expected.get("target_mac", self._bound_target or "")
        try:
            self._check_policy(policy)
            if operation in self._rpc_counts:
                self._rpc_counts[operation] = min(
                    self._rpc_counts[operation] + 1, 0xFFFFFFFF
                )
            reply = await runtime.client.execute_service(
                service,
                {
                    "operation": operation,
                    "request_id": request_id,
                    "target_mac": target,
                    "expected_boot": expected.get("boot_id", ""),
                    "action": action,
                    "amps": amps,
                },
                return_response=True,
                timeout=5,
            )
            if (
                reply is None
                or reply.success is not True
                or not isinstance(reply.response_data, bytes)
                or len(reply.response_data) > 2048
            ):
                raise ControlError("invalid_reply")
            data = json.loads(reply.response_data)
        except asyncio.CancelledError:
            raise
        except ControlError:
            raise
        except Exception:  # noqa: BLE001 — peer exceptions can contain secrets.
            raise ControlError("unconfirmed") from None
        if self._stopped:
            raise ControlError("offline")
        self._check_policy(policy)
        if (
            self.entry.data.get(CONF_SOURCE_DEVICE) != source
            or endpoint(self.hass, source)[0] is not runtime
        ):
            raise ControlError("unconfirmed")
        if (
            not isinstance(data, dict)
            or set(data) != FIELDS
            or type(data["schema"]) is not int
            or data["schema"] != 1
            or data["request_id"] != request_id
        ):
            raise ControlError("invalid_reply")
        if (
            not isinstance(data["boot_id"], str)
            or not re.fullmatch("[0-9a-f]{32}", data["boot_id"])
            or not isinstance(data["target_mac"], str)
            or not re.fullmatch("[0-9a-f]{12}", data["target_mac"])
        ):
            raise ControlError("invalid_reply")
        if (
            target
            and target != data["target_mac"]
            or expected
            and expected["boot_id"] != data["boot_id"]
        ):
            raise ControlError("unconfirmed")
        if (
            any(
                type(data[k]) is not bool
                for k in ["hardware_accepted", "pending", "dispatched", "ack", "effect"]
            )
            or type(data["ceiling"]) is not int
            or not (data["ceiling"] == 0 or 6 <= data["ceiling"] <= 32)
        ):
            raise ControlError("invalid_reply")
        if (
            not isinstance(data["offered"], list)
            or len(data["offered"]) > 8
            or any(type(v) is not int or v not in LEVELS for v in data["offered"])
            or len(set(data["offered"])) != len(data["offered"])
        ):
            raise ControlError("invalid_reply")
        if (
            not isinstance(data["phase"], str)
            or data["phase"] not in PHASES
            or not isinstance(data["reason"], str)
            or data["reason"] not in REASONS
            or data["pending"] != (data["phase"] in PENDING)
        ):
            raise ControlError("invalid_reply")
        if data["phase"] == "confirmed" and not (
            data["dispatched"] and data["ack"] and data["effect"]
        ):
            raise ControlError("invalid_reply")
        if data["phase"] == "confirmed" and not data["hardware_accepted"]:
            raise ControlError("invalid_reply")
        self._last_context = (source, runtime)
        return data

    async def _probe(self, policy=None):
        policy = self.entry.options if policy is None else policy
        caps = await self._rpc("inspect", secrets.token_hex(16), policy=policy)
        if self._bound_target and caps["target_mac"] != self._bound_target:
            raise ControlError("unconfirmed")
        self._bound_target = caps["target_mac"]
        self._caps = caps
        self._caps_policy = policy
        self._bound_context = self._last_context
        self.options = [
            v for v in LEVELS if v in caps["offered"] and v <= caps["ceiling"]
        ]
        self.status = (
            "locked"
            if not caps["hardware_accepted"]
            else "disabled"
            if caps["reason"] == "disabled"
            else caps["phase"]
        )
        return caps

    async def execute(self, action, amps=0):
        if not self._accepted:
            raise ControlError("locked")
        policy = self.entry.options
        self._check_policy(policy)
        if self._stopped:
            raise ControlError("offline")
        if (
            action not in {"start", "stop", "set_current"}
            or type(amps) is not int
            or (action != "set_current" and amps != 0)
            or (action == "set_current" and amps not in LEVELS)
        ):
            raise ControlError("invalid_limit")
        if self._lock.locked():
            raise ControlError("busy")
        task = asyncio.current_task()
        self._tasks.add(task)
        dispatched = False
        try:
            async with self._lock, asyncio.timeout(self._timeout_seconds):
                caps = await self._probe(policy)
                if not caps["hardware_accepted"]:
                    raise ControlError("locked")
                if caps["reason"] == "disabled":
                    raise ControlError("disabled")
                if caps["pending"]:
                    raise ControlError("busy")
                if (
                    action in {"start", "set_current"}
                    and not 6 <= caps["ceiling"] <= 32
                    or action == "set_current"
                    and amps not in self.options
                ):
                    raise ControlError("installation_limit")
                identifier = secrets.token_hex(16)
                self.status = "pending"
                self._notify()
                dispatched = (
                    True  # After this boundary, loss of confirmation is uncertain.
                )
                reply = await self._rpc(
                    "submit", identifier, action, amps, caps, policy
                )
                while reply["pending"]:
                    await asyncio.sleep(self._poll_seconds)
                    reply = await self._rpc(
                        "status", identifier, caps=caps, policy=policy
                    )
                self.status = reply["phase"]
                self._notify()
                if reply["phase"] not in {"confirmed", "no_change"}:
                    raise ControlError(
                        reply["phase"]
                        if reply["phase"]
                        in {
                            "locked",
                            "rejected",
                            "unconfirmed",
                            "cancelled",
                            "disconnected",
                            "expired",
                        }
                        else "unconfirmed"
                    )
                return reply["phase"]
        except asyncio.CancelledError:
            self.status = "unconfirmed" if dispatched else "cancelled"
            self._notify()
            raise
        except TimeoutError:
            self.status = "unconfirmed"
            self._notify()
            raise ControlError("unconfirmed") from None
        except ControlError as error:
            self.status = (
                "unconfirmed"
                if dispatched
                and error.reason
                not in {"rejected", "cancelled", "disconnected", "expired"}
                else error.reason
            )
            self._notify()
            if dispatched and error.reason not in {
                "rejected",
                "cancelled",
                "disconnected",
                "expired",
            }:
                raise ControlError("unconfirmed") from None
            raise
        except Exception:  # noqa: BLE001 — keep failures after handoff uncertain.
            self.status = "unconfirmed" if dispatched else "unsupported"
            self._notify()
            raise ControlError(self.status) from None
        finally:
            self._tasks.discard(task)
            if not self._stopped:
                self._notify()
