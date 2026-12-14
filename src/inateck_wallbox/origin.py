"""Origin account/device reads with caller-supplied response decryption material.

No files, password persistence, MQTT connection, sharing or charger writes.
Only account MQTT credentials and device network keys are retained in results;
original/device manufacturer key tables from a response are deliberately ignored.
"""

import base64
import binascii
import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .codec import KeyMaterial, KeyRing
from .profile import MqttProfile, ProfileError, parse_mqtt_profile
from .recovery import FailureKind

MAX_BODY = 1024 * 1024
MAX_ENCRYPTED_FIELD = 128 * 1024


class OriginProblem(str, Enum):
    INVALID_LOGIN = "invalid_login"
    AUTH_REQUIRED = "auth_required"
    ACCESS_DENIED = "access_denied"
    NETWORK = "network"
    RATE_LIMITED = "rate_limited"
    SERVER = "server"
    INVALID_RESPONSE = "invalid_response"
    RESPONSE_KEY_REQUIRED = "response_key_required"
    UNSUPPORTED_ENCRYPTION = "unsupported_encryption"
    DECRYPTION_FAILED = "decryption_failed"
    ACCOUNT_MISMATCH = "account_mismatch"


class OriginError(Exception):
    """Fixed reason codes, never arbitrary server text, identifiers or secrets."""

    def __init__(self, reason: OriginProblem, *, retry_after_s: float | None = None):
        if not isinstance(reason, OriginProblem):
            raise TypeError("OriginProblem required")
        self.reason = reason
        self.retry_after_s = retry_after_s
        super().__init__(reason.value)

    @property
    def failure_kind(self) -> FailureKind:
        return {
            OriginProblem.AUTH_REQUIRED: FailureKind.AUTH_REQUIRED,
            OriginProblem.ACCESS_DENIED: FailureKind.ACCESS_DENIED,
            OriginProblem.NETWORK: FailureKind.NETWORK,
            OriginProblem.RATE_LIMITED: FailureKind.RATE_LIMITED,
            OriginProblem.SERVER: FailureKind.SERVER,
        }.get(self.reason, FailureKind.INVALID_PROFILE)


def _invalid():
    raise OriginError(OriginProblem.INVALID_RESPONSE)


def _text(value, *, maximum=4096):
    if not isinstance(value, str) or not 1 <= len(value) <= maximum:
        _invalid()
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        _invalid()
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise OriginError(OriginProblem.INVALID_RESPONSE) from None
    return value


def _topic_segment(value):
    value = _text(value, maximum=256)
    if any(c in value for c in ("/", "#", "+")) or value != value.strip():
        _invalid()
    return value


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _invalid()
        result[key] = value
    return result


def decode_json(body: bytes):
    """Bounded strict UTF-8 JSON, including duplicate-key and non-finite checks."""
    if not isinstance(body, bytes) or len(body) > MAX_BODY:
        _invalid()
    try:
        result = json.loads(
            body.decode("utf-8"),
            object_pairs_hook=_unique_pairs,
            parse_constant=lambda value: _invalid(),
        )
        pending = [(result, 0)]
        while pending:
            value, depth = pending.pop()
            if depth > 32 or isinstance(value, float) and not math.isfinite(value):
                _invalid()
            if isinstance(value, dict):
                pending.extend((child, depth + 1) for child in value.values())
            elif isinstance(value, list):
                pending.extend((child, depth + 1) for child in value)
        return result
    except (ValueError, UnicodeError, RecursionError):
        raise OriginError(OriginProblem.INVALID_RESPONSE) from None


@dataclass(frozen=True, slots=True)
class OriginSession:
    token: str = field(repr=False)
    user_id: str | None = field(default=None, repr=False)

    def __post_init__(self):
        _text(self.token, maximum=16384)
        # A session is an opaque bearer token, not a locally trusted JWT identity.
        if any(c.isspace() for c in self.token):
            _invalid()
        if self.user_id is not None:
            _text(self.user_id, maximum=256)


@dataclass(frozen=True, slots=True)
class OriginAccount:
    session: OriginSession = field(repr=False)
    mqtt: MqttProfile = field(repr=False)

    @property
    def receive_topic(self):
        return "app/" + _topic_segment(self.mqtt.username) + "/receive/server"


@dataclass(frozen=True, slots=True)
class OriginDevice:
    device_id: str = field(repr=False)
    auth_id: str = field(repr=False)
    name: str = field(repr=False)
    product_model: str | None = field(repr=False)
    mac_address: str | None = field(repr=False)
    network_keys: KeyRing = field(repr=False)
    product_model_code: int | None = field(default=None, repr=False)

    @property
    def receive_topic(self):
        return "device/" + self.auth_id + "/send"


@dataclass(frozen=True, slots=True)
class OriginInventory:
    devices: tuple[OriginDevice, ...] = field(repr=False)
    unsupported_count: int = 0


class OriginTransport(Protocol):
    async def request(
        self,
        endpoint: str,
        *,
        token: str | None = None,
        payload: dict | None = None,
    ) -> Mapping: ...


class ResponseCipher:
    """App-compatible response cipher; no default/bundled key or private cache."""

    def __init__(self, secret: str):
        self._secret = _text(secret)

    def __repr__(self):
        return "ResponseCipher()"

    def decrypt(self, value: str, *, user_id: str, timestamp: int):
        _text(user_id, maximum=256)
        if type(timestamp) is not int or not 0 <= timestamp <= 2**63 - 1:
            _invalid()
        if not isinstance(value, str) or not 1 <= len(value) <= MAX_ENCRYPTED_FIELD:
            _invalid()
        try:
            ciphertext = base64.b64decode(value, validate=True)
            if not ciphertext or len(ciphertext) % 16:
                raise ValueError()
            key = hashlib.sha256(f"{user_id}:{self._secret}".encode()).digest()
            iv = hashlib.md5(f"{user_id}:{timestamp}".encode()).digest()
            decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
            padded = decryptor.update(ciphertext) + decryptor.finalize()
            count = padded[-1]
            if not 1 <= count <= 16 or padded[-count:] != bytes([count]) * count:
                raise ValueError()
            result = decode_json(padded[:-count])
            if not isinstance(result, dict):
                raise ValueError()
            return result
        except (ValueError, binascii.Error, OriginError):
            raise OriginError(OriginProblem.DECRYPTION_FAILED) from None


def _resolved(data, name, user_id, cipher):
    metadata = data.get("_encryption")
    if metadata is not None:
        if not isinstance(metadata, dict):
            _invalid()
        fields = metadata.get("fields")
        if (
            not isinstance(fields, list)
            or len(fields) > 64
            or not all(isinstance(v, str) for v in fields)
            or len(set(fields)) != len(fields)
        ):
            _invalid()
        if name in fields:
            if metadata.get("algorithm") != "AES-256-CBC":
                raise OriginError(OriginProblem.UNSUPPORTED_ENCRYPTION)
            if cipher is None:
                raise OriginError(OriginProblem.RESPONSE_KEY_REQUIRED)
            return cipher.decrypt(
                data.get(name), user_id=user_id, timestamp=metadata.get("timestamp")
            )
    value = data.get(name)
    if not isinstance(value, dict):
        _invalid()
    return value


def _network_keys(value):
    rows = value.get("network_keys")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 8:
        _invalid()
    material = {}
    for row in rows:
        if not isinstance(row, dict):
            _invalid()
        key_id = row.get("key_id")
        if type(key_id) is not int or not 16 <= key_id <= 23 or key_id in material:
            _invalid()

        def octets(name):
            values = row.get(name)
            if (
                not isinstance(values, list)
                or len(values) != 16
                or not all(type(v) is int and 0 <= v <= 255 for v in values)
            ):
                _invalid()
            return bytes(values)

        material[key_id] = KeyMaterial(octets("key"), octets("iv"))
    return KeyRing(material)


def _envelope(response):
    if not isinstance(response, Mapping):
        _invalid()
    code = response.get("code")
    if code is not None:
        if type(code) is not int:
            _invalid()
        if code == 401:
            raise OriginError(OriginProblem.AUTH_REQUIRED)
        if code == 403:
            raise OriginError(OriginProblem.ACCESS_DENIED)
        if code != 200:
            _invalid()
    return response.get("data", response)


class OriginClient:
    """Stateless account operations. Caller owns session storage and retries."""

    def __init__(
        self, transport: OriginTransport, *, cipher: ResponseCipher | None = None
    ):
        self._transport, self._cipher = transport, cipher

    async def async_login(self, email: str, password: str) -> OriginSession:
        if (
            not isinstance(email, str)
            or not 3 <= len(email.strip()) <= 320
            or "@" not in email
            or any(c.isspace() for c in email.strip())
            or any(ord(c) < 32 or ord(c) == 127 for c in email.strip())
            or not isinstance(password, str)
            or not password.strip()
            or len(password) > 2048
        ):
            raise OriginError(OriginProblem.INVALID_LOGIN)
        # Observed Origin 1.2.7 wire format; this digest is not a storage format.
        try:
            email.encode("utf-8")
            payload = {
                "account": email.strip().lower(),
                "password": hashlib.md5(password.strip().encode("utf-8")).hexdigest(),
            }
        except UnicodeError:
            raise OriginError(OriginProblem.INVALID_LOGIN) from None
        password = None
        try:
            data = _envelope(
                await self._transport.request("auth/login", payload=payload)
            )
        finally:
            payload.clear()
        if not isinstance(data, dict):
            _invalid()
        tokens = [
            data[k] for k in ("token", "access_token", "accessToken") if k in data
        ]
        if not tokens or any(token != tokens[0] for token in tokens):
            _invalid()
        user = data.get("user")
        user_id = user.get("id") if isinstance(user, dict) else None
        return OriginSession(tokens[0], user_id)

    async def async_profile(self, session: OriginSession) -> OriginAccount:
        data = _envelope(
            await self._transport.request("auth/profile", token=session.token)
        )
        if not isinstance(data, dict):
            _invalid()
        user = data.get("user")
        user_id = user.get("id") if isinstance(user, dict) else data.get("id")
        user_id = _text(user_id, maximum=256)
        if session.user_id is not None and session.user_id != user_id:
            raise OriginError(OriginProblem.ACCOUNT_MISMATCH)
        mqtt = _resolved(data, "mqtt_credentials", user_id, self._cipher)
        try:
            profile = parse_mqtt_profile(mqtt)
        except ProfileError:
            raise OriginError(OriginProblem.INVALID_RESPONSE) from None
        _topic_segment(profile.username)
        return OriginAccount(OriginSession(session.token, user_id), profile)

    async def async_devices(self, account: OriginAccount) -> OriginInventory:
        session = account.session
        if session.user_id is None:
            _invalid()
        data = _envelope(
            await self._transport.request("device/list", token=session.token)
        )
        if not isinstance(data, list) or len(data) > 256:
            _invalid()
        result, seen_ids, seen_topics, unsupported = [], set(), set(), 0
        for item in data:
            if not isinstance(item, dict):
                _invalid()
            # Inventory support is not a claim that every product is controllable.
            support = item.get("mqtt_support")
            if type(support) is not int or support not in (0, 1):
                _invalid()
            if support == 0:
                unsupported += 1
                continue
            device_id = _text(item.get("id"), maximum=256)
            auth_id = _topic_segment(item.get("auth_id"))
            if device_id in seen_ids or auth_id in seen_topics:
                _invalid()
            seen_ids.add(device_id)
            seen_topics.add(auth_id)
            keys = _network_keys(
                _resolved(item, "communication_keys", session.user_id, self._cipher)
            )
            mac = item.get("mac_address")
            if mac is not None:
                mac = _text(mac, maximum=64)
            # Origin supplies an empty model label for the examined charger;
            # retain the numeric code without inventing a model or capabilities.
            model = item.get("product_model")
            model = None if model in (None, "") else _text(model, maximum=256)
            model_code = item.get("product_model_code")
            if model_code is not None and (
                type(model_code) is not int or not 0 <= model_code <= 0xFFFFFFFF
            ):
                _invalid()
            result.append(
                OriginDevice(
                    device_id,
                    auth_id,
                    _text(
                        item.get("device_alias") or item.get("device_name"), maximum=256
                    ),
                    model,
                    mac,
                    keys,
                    model_code,
                )
            )
        return OriginInventory(tuple(result), unsupported)
