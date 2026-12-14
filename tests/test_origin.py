"""Synthetic account workflows; no sockets, live accounts or charger commands."""

import asyncio
import base64
import hashlib
import json
from copy import deepcopy

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from inateck_wallbox.codec import decode_packet, encode_packet
from inateck_wallbox.origin import (
    MAX_BODY,
    MAX_ENCRYPTED_FIELD,
    OriginAccount,
    OriginClient,
    OriginError,
    OriginProblem,
    OriginSession,
    ResponseCipher,
    decode_json,
)
from inateck_wallbox.profile import parse_mqtt_profile
from inateck_wallbox.recovery import FailureKind, RetryAction, retry_decision

SECRET = "synthetic-response-secret"
UID = "synthetic-account"
TOKEN = "synthetic-opaque-token"
MQTT = {
    "broker": "mqtts://broker.example.test",
    "port": 8883,
    "username": "synthetic-mqtt-user",
    "password": "synthetic-mqtt-password",
}
KEYS = {
    "network_keys": [{"key_id": 16, "key": list(range(16)), "iv": list(range(16, 32))}],
    "original_keys": "ignored manufacturer material",
    "device_keys": "ignored too",
}


def encrypted(values, *, uid=UID, timestamp=123456789, secret=SECRET):
    # Independent wire encryption, without a production encrypt helper.
    encryptor = Cipher(
        algorithms.AES(hashlib.sha256(f"{uid}:{secret}".encode()).digest()),
        modes.CBC(hashlib.md5(f"{uid}:{timestamp}".encode()).digest()),
    ).encryptor()
    plain = json.dumps(values).encode()
    pad = 16 - len(plain) % 16
    return base64.b64encode(
        encryptor.update(plain + bytes([pad]) * pad) + encryptor.finalize()
    ).decode()


def protected(name, value):
    return {
        name: encrypted(value),
        "_encryption": {
            "algorithm": "AES-256-CBC",
            "timestamp": 123456789,
            "fields": [name],
        },
    }


def profile():
    return {
        "code": 200,
        "data": {"user": {"id": UID}, **protected("mqtt_credentials", MQTT)},
    }


def device():
    return {
        "id": "synthetic-charger",
        "auth_id": "synthetic-auth",
        "mqtt_support": 1,
        "device_name": "Test charger",
        "product_model": "SYNTHETIC-EVSE",
        "mac_address": None,
        **protected("communication_keys", KEYS),
    }


class Transport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.payload_references = []

    async def request(self, endpoint, *, token=None, payload=None):
        self.calls.append((endpoint, token, deepcopy(payload)))
        if payload is not None:
            self.payload_references.append(payload)
        result = self.responses.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result


def account():
    return OriginAccount(OriginSession(TOKEN, UID), parse_mqtt_profile(MQTT))


def test_complete_encrypted_account_inventory_and_protocol_handoff():
    transport = Transport(
        {"code": 200, "data": {"token": TOKEN}},
        profile(),
        {"code": 200, "data": [device()]},
    )
    client = OriginClient(transport, cipher=ResponseCipher(SECRET))

    async def scenario():
        session = await client.async_login(
            "  Synthetic@Example.test  ", "  test-password  "
        )
        assert session.user_id is None
        verified = await client.async_profile(session)
        inventory = await client.async_devices(verified)
        assert (
            verified.session.user_id == UID
            and verified.mqtt.password == MQTT["password"]
        )
        assert verified.receive_topic == "app/synthetic-mqtt-user/receive/server"
        assert len(inventory.devices) == 1 and inventory.unsupported_count == 0
        charger = inventory.devices[0]
        assert charger.receive_topic == "device/synthetic-auth/send"
        # Returned network key material works with the existing protocol codec.
        frame = encode_packet(
            0x52,
            bytes.fromhex("C2 0A"),
            sequence=65,
            nonce=123,
            keys=charger.network_keys,
        )
        assert decode_packet(frame, charger.network_keys).payload == bytes.fromhex(
            "C2 0A"
        )
        for value in (
            session,
            verified,
            inventory,
            charger,
            client,
            ResponseCipher(SECRET),
        ):
            for private in (
                SECRET,
                TOKEN,
                UID,
                MQTT["password"],
                "synthetic-auth",
                "Test charger",
            ):
                assert private not in repr(value)
        assert not hasattr(charger, "mqtt_password")
        assert not hasattr(charger.network_keys, "original_keys")

    asyncio.run(scenario())
    assert [call[0] for call in transport.calls] == [
        "auth/login",
        "auth/profile",
        "device/list",
    ]
    assert transport.calls[0][2] == {
        "account": "synthetic@example.test",
        "password": hashlib.md5(b"test-password").hexdigest(),
    }
    assert transport.payload_references == [
        {}
    ]  # No lingering password-derived request dict.


@pytest.mark.parametrize(
    "email,password",
    [
        (None, "x"),
        ("no-account", "x"),
        ("a@b", " "),
        ("a@b", None),
        ("a@b", "a" * 2049),
        ("a b@c", "x"),
        ("a\x00b@c", "x"),
        ("a@b", "\ud800"),
        ("\ud800@b", "x"),
    ],
)
def test_invalid_login_performs_no_request(email, password):
    transport = Transport()
    with pytest.raises(OriginError, match="^invalid_login$"):
        asyncio.run(OriginClient(transport).async_login(email, password))
    assert transport.calls == []


def test_login_clears_derived_credentials_on_cancellation():
    transport = Transport(asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(
            OriginClient(transport).async_login(
                "a@example.test", "unpersisted-password"
            )
        )
    assert transport.payload_references == [{}]


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"token": ""},
        {"token": "a\r\nb"},
        {"token": "one", "access_token": "two"},
        {"token": None},
        [],
    ],
)
def test_invalid_login_session_is_not_accepted(data):
    with pytest.raises(OriginError):
        asyncio.run(OriginClient(Transport({"data": data})).async_login("a@b", "x"))


@pytest.mark.parametrize(
    "reason",
    [
        OriginProblem.AUTH_REQUIRED,
        OriginProblem.NETWORK,
        OriginProblem.INVALID_RESPONSE,
        OriginProblem.RESPONSE_KEY_REQUIRED,
    ],
)
def test_failed_replacement_preserves_old_session_and_retries_are_caller_owned(reason):
    old = OriginSession("old-valid-token", UID)
    transport = Transport(OriginError(reason))
    with pytest.raises(OriginError) as error:
        asyncio.run(OriginClient(transport).async_profile(old))
    assert error.value.reason is reason and old.token == "old-valid-token"
    assert len(transport.calls) == 1


def test_profile_identity_mismatch_is_not_silently_adopted():
    with pytest.raises(OriginError, match="^account_mismatch$"):
        asyncio.run(
            OriginClient(
                Transport(profile()), cipher=ResponseCipher(SECRET)
            ).async_profile(OriginSession(TOKEN, "other-account"))
        )


@pytest.mark.parametrize(
    "kind",
    ["missing_key", "wrong_key", "algorithm", "timestamp", "padding", "field_list"],
)
def test_encrypted_profile_fails_explicitly_without_credential_fallback(kind):
    response = profile()
    cipher = ResponseCipher(SECRET)
    expected = OriginProblem.DECRYPTION_FAILED
    if kind == "missing_key":
        cipher, expected = None, OriginProblem.RESPONSE_KEY_REQUIRED
    elif kind == "wrong_key":
        cipher = ResponseCipher("wrong-secret")
    elif kind == "algorithm":
        response["data"]["_encryption"]["algorithm"] = "unexpected"
        expected = OriginProblem.UNSUPPORTED_ENCRYPTION
    elif kind == "timestamp":
        response["data"]["_encryption"]["timestamp"] = True
        expected = OriginProblem.INVALID_RESPONSE
    elif kind == "padding":
        response["data"]["mqtt_credentials"] = base64.b64encode(bytes(16)).decode()
    elif kind == "field_list":
        response["data"]["_encryption"]["fields"] = "mqtt_credentials"
        expected = OriginProblem.INVALID_RESPONSE
    # Never substitute direct fields/device passwords for broken account data.
    response["data"].update(MQTT)
    with pytest.raises(OriginError) as error:
        asyncio.run(
            OriginClient(Transport(response), cipher=cipher).async_profile(
                OriginSession(TOKEN, UID)
            )
        )
    assert error.value.reason is expected
    assert SECRET not in str(error.value) and "synthetic-mqtt" not in repr(error.value)


@pytest.mark.parametrize(
    "field,value",
    [
        ("broker", "mqtts://u:p@broker.example.test"),
        ("port", True),
        ("port", 0),
        ("username", "a/+"),
        ("username", "a/#"),
        ("username", "a\x00b"),
    ],
)
def test_mqtt_profile_and_account_topic_are_validated(field, value):
    raw = {"data": {"user": {"id": UID}, "mqtt_credentials": {**MQTT, field: value}}}
    with pytest.raises(OriginError, match="^invalid_response$"):
        asyncio.run(OriginClient(Transport(raw)).async_profile(OriginSession(TOKEN)))


def test_unencrypted_profile_needs_no_response_key():
    raw = {"data": {"user": {"id": UID}, "mqtt_credentials": MQTT}}
    result = asyncio.run(
        OriginClient(Transport(raw)).async_profile(OriginSession(TOKEN))
    )
    assert result.session.user_id == UID


@pytest.mark.parametrize(
    "mutation",
    [
        "duplicate_device",
        "duplicate_topic",
        "wildcard_topic",
        "no_keys",
        "duplicate_key",
        "bad_key_id",
        "bad_key_bytes",
        "bad_iv_bytes",
        "bool_support",
        "unknown_support",
    ],
)
def test_corrupt_inventory_cannot_produce_a_usable_charger(mutation):
    first, second = device(), device()
    data = [first]
    key_data = deepcopy(KEYS)
    if mutation.startswith("duplicate_") and mutation in (
        "duplicate_device",
        "duplicate_topic",
    ):
        second["id"] = "other-charger" if mutation == "duplicate_topic" else first["id"]
        second["auth_id"] = (
            "other-auth" if mutation == "duplicate_device" else first["auth_id"]
        )
        data.append(second)
    elif mutation == "wildcard_topic":
        first["auth_id"] = "topic/#"
    elif mutation == "no_keys":
        key_data = {}
    elif mutation == "duplicate_key":
        key_data["network_keys"] *= 2
    elif mutation == "bad_key_id":
        key_data["network_keys"][0]["key_id"] = 0
    elif mutation == "bad_key_bytes":
        key_data["network_keys"][0]["key"][0] = True
    elif mutation == "bad_iv_bytes":
        key_data["network_keys"][0]["iv"] = [0] * 15
    elif mutation == "bool_support":
        first["mqtt_support"] = True
    elif mutation == "unknown_support":
        first["mqtt_support"] = 2
    if mutation in (
        "no_keys",
        "duplicate_key",
        "bad_key_id",
        "bad_key_bytes",
        "bad_iv_bytes",
    ):
        first.update(protected("communication_keys", key_data))
    with pytest.raises(OriginError):
        asyncio.run(
            OriginClient(
                Transport({"data": data}), cipher=ResponseCipher(SECRET)
            ).async_devices(account())
        )


def test_inventory_counts_non_mqtt_products_and_handles_empty_account():
    client = OriginClient(
        Transport({"data": [{"mqtt_support": 0}, device()]}, {"data": []}),
        cipher=ResponseCipher(SECRET),
    )

    async def scenario():
        first = await client.async_devices(account())
        assert first.unsupported_count == 1 and len(first.devices) == 1
        assert (await client.async_devices(account())).devices == ()

    asyncio.run(scenario())


def test_origin_empty_model_label_preserves_code_without_claiming_capabilities():
    raw = device()
    raw.update(product_model="", product_model_code=12345)
    inventory = asyncio.run(
        OriginClient(
            Transport({"data": [raw]}), cipher=ResponseCipher(SECRET)
        ).async_devices(account())
    )
    assert inventory.devices[0].product_model is None
    assert inventory.devices[0].product_model_code == 12345


@pytest.mark.parametrize(
    "body",
    [
        b'{"token":"one","token":"two"}',
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b'{"x":1e999}',
        b"\xff",
        b"{",
        b" " * (MAX_BODY + 1),
        b"[" * 2000 + b"]" * 2000,
    ],
)
def test_untrusted_json_is_bounded_and_unambiguous(body):
    with pytest.raises(OriginError, match="^invalid_response$"):
        decode_json(body)


@pytest.mark.parametrize(
    "value",
    ["?", "", "A" * (MAX_ENCRYPTED_FIELD + 1), base64.b64encode(b"short").decode()],
)
def test_bad_ciphertext_has_fixed_error(value):
    with pytest.raises(OriginError) as error:
        ResponseCipher(SECRET).decrypt(value, user_id=UID, timestamp=123)
    assert str(error.value) in ("invalid_response", "decryption_failed")


@pytest.mark.parametrize(
    "code,reason",
    [
        (401, OriginProblem.AUTH_REQUIRED),
        (403, OriginProblem.ACCESS_DENIED),
        (500, OriginProblem.INVALID_RESPONSE),
        (True, OriginProblem.INVALID_RESPONSE),
    ],
)
def test_application_failure_is_not_mistaken_for_http_success(code, reason):
    with pytest.raises(OriginError) as error:
        asyncio.run(
            OriginClient(
                Transport(
                    {
                        "code": code,
                        "data": {"token": TOKEN},
                        "message": "secret-server-detail",
                    }
                )
            ).async_login("a@b", "x")
        )
    assert error.value.reason is reason and "secret-server-detail" not in str(
        error.value
    )


def test_error_classification_reuses_bounded_recovery_policy():
    auth = OriginError(OriginProblem.AUTH_REQUIRED)
    assert retry_decision(auth.failure_kind, 1).action is RetryAction.REAUTHENTICATE
    assert OriginError(OriginProblem.NETWORK).failure_kind is FailureKind.NETWORK
    limited = OriginError(OriginProblem.RATE_LIMITED, retry_after_s=120)
    assert (
        retry_decision(
            limited.failure_kind, 1, retry_after_s=limited.retry_after_s
        ).delay_s
        == 120
    )
    assert (
        retry_decision(
            OriginError(OriginProblem.DECRYPTION_FAILED).failure_kind, 1
        ).action
        is RetryAction.STOP
    )
