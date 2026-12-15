"""Optional read-only Origin observer; independent from the local data source."""

import asyncio
import json
import logging
import secrets
import ssl
import time
import uuid
from datetime import timedelta

import aiomqtt
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval

from ._protocol.cloud_read import CloudReadState
from ._protocol.origin import OriginError, OriginProblem, OriginSession
from .const import DOMAIN
from .origin_account import async_cached_secret, make_origin_client

CLOUD_ENABLED = "cloud_readings"
POLL_SECONDS = 30
RETRY_DELAYS = (5, 15, 45)
CLOUD_STATUSES = (
    "disabled",
    "setup_required",
    "connecting",
    "waiting_for_device",
    "receiving",
    "no_device_data",
    "reconnecting",
    "reauth_required",
    "device_mismatch",
    "account_error",
    "retry_exhausted",
    "internal_error",
)


def mqtt_client(profile, tls_context):
    # The transport's debug output can include private topics. Expose only our
    # fixed status codes/counters instead of enabling third-party packet logs.
    quiet = logging.getLogger(DOMAIN + ".mqtt_transport")
    quiet.disabled = True
    return aiomqtt.Client(
        hostname=profile.host,
        port=profile.port,
        username=profile.username,
        password=profile.password,
        identifier="ha-inateck-" + uuid.uuid4().hex,
        protocol=aiomqtt.ProtocolVersion.V311,
        clean_session=True,
        timeout=10,
        keepalive=30,
        tls_context=tls_context,
        max_queued_incoming_messages=64,
        max_queued_outgoing_messages=4,
        max_inflight_messages=2,
        logger=quiet,
    )


class CloudSource:
    """Cloud-only diagnostic values; never replace the local energy baseline."""

    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.state = CloudReadState()
        self.status = "disabled"
        self.broker_connected = False
        self._listeners = set()
        self._task = None
        self._timer = None
        self._snapshot = None
        self._lifecycle_lock = asyncio.Lock()
        self._closed = False
        self._reply = asyncio.Event()
        self._sequence = secrets.randbelow(160) + 64
        self.http_reads = 0
        self.connection_attempts = 0
        self.read_publishes = 0
        self.server_publishes = 0
        self.received_messages = 0

    @property
    def fields(self):
        return (
            "status",
            "power",
            "current",
            "current_limit",
            "voltage",
            "temperature",
            "session_energy",
            "transport_status",
            "broker",
            "fresh",
        )

    def available(self, key):
        return key in ("transport_status", "broker", "fresh") or self.state.available(
            key, now=self.hass.loop.time()
        )

    def value(self, key):
        if key == "transport_status":
            return self.status
        if key == "broker":
            return self.broker_connected
        if key == "fresh":
            return self.state.available(
                "status", now=self.hass.loop.time()
            ) and self.state.available("power", now=self.hass.loop.time())
        return self.state.value(key)

    @callback
    def async_subscribe(self, key, listener):
        self._listeners.add(listener)

        @callback
        def remove():
            self._listeners.discard(listener)

        return remove

    @callback
    def _notify(self, now=None):
        for listener in tuple(self._listeners):
            listener()

    def _configuration(self, enabled=None):
        link = self.entry.data.get("origin")
        return (
            bool(self.entry.options.get(CLOUD_ENABLED, False))
            if enabled is None
            else bool(enabled),
            dict(link) if isinstance(link, dict) else None,
        )

    async def async_apply(self, *, enabled=None, force=False):
        async with self._lifecycle_lock:
            await self._async_apply(enabled=enabled, force=force)

    async def _async_apply(self, *, enabled=None, force=False):
        if self._closed:
            return
        current = self._configuration(enabled)
        if current == self._snapshot and not force:
            return
        await self._async_stop()
        self._snapshot = current
        enabled, link = current
        if not enabled:
            self.status = "disabled"
        elif not link:
            self.status = "setup_required"
        else:
            self.status = "connecting"
            self._timer = async_track_time_interval(
                self.hass, self._notify, timedelta(seconds=5)
            )
            self._task = self.hass.async_create_background_task(
                self._run(dict(link)), "Inateck optional cloud observer"
            )
        self._notify()

    async def async_stop(self):
        async with self._lifecycle_lock:
            self._closed = True
            await self._async_stop()

    async def _async_stop(self):
        task, self._task = self._task, None
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        if self._timer:
            self._timer()
            self._timer = None
        self.broker_connected = False
        self.state.disconnect()
        self.status = "disabled"
        self._notify()

    async def _account_and_device(self, link):
        secret = await async_cached_secret(self.hass)
        if secret is None:
            self.status = "setup_required"
            return None
        client = make_origin_client(self.hass, secret)
        self.http_reads += 1
        account = await client.async_profile(
            OriginSession(link["token"], link["user_id"])
        )
        self.http_reads += 1
        inventory = await client.async_devices(account)
        devices = [
            d
            for d in inventory.devices
            if d.device_id == link["device_id"] and d.auth_id == link["auth_id"]
        ]
        if len(devices) != 1 or (
            devices[0].product_model_code != 5242913
            and devices[0].product_model != "VCS-Z4-22S"
        ):
            self.status = "device_mismatch"
            return None
        if link.get("mac_address") and devices[0].mac_address != link["mac_address"]:
            self.status = "device_mismatch"
            return None
        return account, devices[0]

    async def _run(self, link):
        failures = 0
        try:
            while True:
                try:
                    verified = await self._account_and_device(link)
                    if verified is None:
                        return
                    account, device = verified
                    profile = account.mqtt
                    tls = (
                        await self.hass.async_add_executor_job(
                            ssl.create_default_context
                        )
                        if profile.scheme == "mqtts"
                        else None
                    )
                    self.connection_attempts += 1
                    async with mqtt_client(profile, tls) as client:
                        # Two exact owned-device/account topics. No wildcard or
                        # other device subscription; broker ACK is not data.
                        await client.subscribe(
                            [(device.receive_topic, 1), (account.receive_topic, 1)]
                        )
                        self.broker_connected = True
                        generation = self.state.begin(device.network_keys)
                        self.status = "waiting_for_device"
                        self._notify()
                        receiver = self.hass.async_create_background_task(
                            self._receive(client, device.receive_topic, generation),
                            "Inateck MQTT reads",
                        )
                        try:

                            async def publish_server(
                                code, device=device, profile=profile, client=client
                            ):
                                if code not in ("CE00", "CE01"):
                                    raise ValueError("Unsupported server read")
                                data = (
                                    {"timestamp": str(int(time.time() * 1000))}
                                    if code == "CE00"
                                    else {"device_id": device.device_id}
                                )
                                await client.publish(
                                    "app/" + profile.username + "/send/server",
                                    json.dumps({"code": code, "data": data}).encode(),
                                    qos=1,
                                    retain=False,
                                )
                                self.server_publishes += 1

                            await publish_server("CE00")
                            await publish_server("CE01")
                            while True:
                                if receiver.done():
                                    await receiver
                                    raise aiomqtt.MqttError("receiver ended")
                                self._sequence = (
                                    64 if self._sequence == 223 else self._sequence + 1
                                )
                                frame = self.state.request(
                                    self._sequence,
                                    secrets.randbelow(65536),
                                    now=self.hass.loop.time(),
                                )
                                self._reply.clear()
                                await client.publish(
                                    "device/" + device.auth_id + "/receive",
                                    frame,
                                    qos=1,
                                    retain=False,
                                )
                                self.read_publishes += 1
                                try:
                                    await asyncio.wait_for(
                                        self._reply.wait(), self.state.reply_timeout_s
                                    )
                                    if receiver.done() or not self.broker_connected:
                                        await receiver
                                        raise aiomqtt.MqttError("receiver ended")
                                    failures = 0
                                    self.status = "receiving"
                                except TimeoutError:
                                    self.status = "no_device_data"
                                self._notify()
                                done, _ = await asyncio.wait(
                                    (receiver,), timeout=POLL_SECONDS
                                )
                                if done:
                                    await receiver
                                    raise aiomqtt.MqttError("receiver ended")
                                await publish_server("CE00")
                        finally:
                            receiver.cancel()
                            try:
                                await receiver
                            except asyncio.CancelledError, aiomqtt.MqttError:
                                pass
                except OriginError as error:
                    if error.reason == OriginProblem.AUTH_REQUIRED:
                        self.status = "reauth_required"
                        self.entry.async_start_reauth(self.hass)
                        return
                    if error.reason in (
                        OriginProblem.ACCOUNT_MISMATCH,
                        OriginProblem.ACCESS_DENIED,
                        OriginProblem.INVALID_RESPONSE,
                        OriginProblem.RESPONSE_KEY_REQUIRED,
                        OriginProblem.DECRYPTION_FAILED,
                    ):
                        self.status = "account_error"
                        return
                    failures += 1
                    delay = max(
                        RETRY_DELAYS[min(failures - 1, 2)], error.retry_after_s or 0
                    )
                    if delay > 3600:
                        self.status = "retry_exhausted"
                        return
                except aiomqtt.MqttCodeError as error:
                    code = getattr(error.rc, "value", error.rc)
                    if code in (4, 5, 0x86, 0x87):
                        self.status = "reauth_required"
                        self.entry.async_start_reauth(self.hass)
                        return
                    failures += 1
                    delay = RETRY_DELAYS[min(failures - 1, 2)]
                except aiomqtt.MqttError, OSError, TimeoutError:
                    failures += 1
                    delay = RETRY_DELAYS[min(failures - 1, 2)]
                finally:
                    self.broker_connected = False
                    self.state.disconnect()
                    self._notify()
                if failures > len(RETRY_DELAYS):
                    self.status = "retry_exhausted"
                    return
                self.status = "reconnecting"
                self._notify()
                await asyncio.sleep(delay)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - isolate the optional transport without logging private exception text
            # Never include raw exception text from credential-bearing objects.
            self.status = "internal_error"
        finally:
            self.broker_connected = False
            self.state.disconnect()
            if self._timer:
                self._timer()
                self._timer = None
            self._notify()

    async def _receive(self, client, topic, generation):
        try:
            async for message in client.messages:
                self.received_messages += 1
                if str(message.topic) != topic:
                    continue
                if self.state.accept(
                    message.payload,
                    retained=message.retain,
                    now=self.hass.loop.time(),
                    generation=generation,
                ):
                    self._reply.set()
                    self._notify()
        finally:
            if generation == self.state.generation:
                self.broker_connected = False
                self.state.disconnect()
                if not self._closed:
                    self.status = "reconnecting"
                self._reply.set()
                self._notify()
