import copy

import pytest

from inateck_wallbox.profile import ProfileError, ProfileProblem, parse_mqtt_profile


@pytest.fixture
def credentials():
    return {"broker": "broker.example.test", "port": 1883,
            "username": "synthetic-account", "password": "synthetic-password"}


@pytest.mark.parametrize("variant", ["direct", "wrapped", "nested", "aliases"])
def test_observed_profile_shapes(credentials, variant):
    profile = credentials
    if variant == "wrapped":
        profile = {"data": profile}
    elif variant == "nested":
        profile = {"data": {"user": {"id": "synthetic-user"}, "mqtt_credentials": profile}}
    elif variant == "aliases":
        profile = {"data": {"mqttBroker": credentials["broker"], "mqttPort": "1883",
                            "mqttUsername": credentials["username"], "mqttPassword": credentials["password"]}}
    before = copy.deepcopy(profile)
    result = parse_mqtt_profile(profile)
    assert (result.scheme, result.host, result.port) == ("mqtt", "broker.example.test", 1883)
    assert result.username == credentials["username"] and result.password == credentials["password"]
    assert result.broker_uri == "mqtt://broker.example.test:1883"
    assert repr(result) == "MqttProfile()"
    assert profile == before


@pytest.mark.parametrize("broker,port,host", [
    ("mqtt://BROKER.example.test/", 1883, "broker.example.test"),
    ("broker.example.test:1883", 1883, "broker.example.test"),
    ("mqtts://broker.example.test:8883", 8883, "broker.example.test"),
    ("mqtts://[2001:db8::1]:8883", 8883, "2001:db8::1"),
    ("mqtt://broker.example.test.", 1883, "broker.example.test"),
])
def test_broker_normalization(credentials, broker, port, host):
    result = parse_mqtt_profile({**credentials, "broker": broker, "port": port})
    assert result.host == host and result.port == port


@pytest.mark.parametrize("change,reason", [
    ({"broker": "https://broker.example.test"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://user:secret@broker.example.test"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://broker.example.test/path"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://broker.example.test?token=synthetic"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://broker.example.test#synthetic"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://broker.example.test:8883"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://broker.example.test:bad"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://broker.example.test:"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://[2001:db8::1]junk"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://[v1.synthetic]"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://broker.example.test\r\n"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://broker. example.test"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://bad_name.example.test"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://[2001:db8::1%scope]"}, ProfileProblem.INVALID_BROKER),
    ({"broker": "mqtt://broker.example.test\x00"}, ProfileProblem.INVALID_BROKER),
    ({"username": ""}, ProfileProblem.MISSING_FIELDS),
    ({"password": "   "}, ProfileProblem.MISSING_FIELDS),
    ({"port": True}, ProfileProblem.INVALID_PORT),
    ({"port": 0}, ProfileProblem.INVALID_PORT),
    ({"port": 65536}, ProfileProblem.INVALID_PORT),
    ({"port": "1.5"}, ProfileProblem.INVALID_PORT),
    ({"port": "١٨٨٣"}, ProfileProblem.INVALID_PORT),
    ({"port": "1" * 10000}, ProfileProblem.INVALID_PORT),
])
def test_invalid_fields_fail_with_fixed_reasons(credentials, change, reason):
    with pytest.raises(ProfileError) as error:
        parse_mqtt_profile({**credentials, **change})
    assert error.value.reason == reason
    assert str(error.value) == reason.value


@pytest.mark.parametrize("profile", [None, [], "synthetic", {"data": None}, {"data": []},
    {"mqtt_credentials": "encrypted-or-invalid"}, {"_encryption": "unexpected"},
    {"_encryption": {"fields": None}}, {"_encryption": {"fields": [7]}}])
def test_unexpected_schema_is_rejected(profile):
    with pytest.raises(ProfileError) as error:
        parse_mqtt_profile(profile)
    assert error.value.reason == ProfileProblem.INVALID_PROFILE


def test_aliases_must_agree_after_normalization(credentials):
    result = parse_mqtt_profile({**credentials, "mqttBroker": "mqtt://BROKER.example.test:1883",
                                 "mqttPort": "1883"})
    assert result.port == 1883
    for field, value in [("mqttBroker", "other.example.test"), ("mqttPort", "8883"),
                         ("mqttUsername", "different-user"), ("mqttPassword", "different-password")]:
        with pytest.raises(ProfileError) as error:
            parse_mqtt_profile({**credentials, field: value})
        assert error.value.reason == ProfileProblem.CONFLICTING_FIELDS


def test_credentials_preserve_significant_whitespace(credentials):
    result = parse_mqtt_profile({**credentials, "username": " user ", "password": " secret "})
    assert result.username == " user " and result.password == " secret "


def test_encrypted_profile_requires_explicit_decryption_and_does_not_mix_sources(credentials):
    profile = {"data": {"_encryption": {"algorithm": "AES-256-CBC", "fields": ["mqtt_credentials"]},
                        "mqtt_credentials": "synthetic-ciphertext-placeholder", **credentials}}
    with pytest.raises(ProfileError) as error:
        parse_mqtt_profile(profile)
    assert error.value.reason == ProfileProblem.ENCRYPTED_CREDENTIALS_REQUIRED
    result = parse_mqtt_profile(profile, resolved_mqtt_credentials=credentials)
    assert result.username == credentials["username"]
    with pytest.raises(ProfileError) as error:
        parse_mqtt_profile(profile, resolved_mqtt_credentials={"port": 1883})
    assert error.value.reason == ProfileProblem.MISSING_FIELDS
    profile["data"]["_encryption"]["algorithm"] = "unknown"
    with pytest.raises(ProfileError) as error:
        parse_mqtt_profile(profile, resolved_mqtt_credentials=credentials)
    assert error.value.reason == ProfileProblem.UNSUPPORTED_ENCRYPTION


def test_no_implicit_plaintext_override(credentials):
    with pytest.raises(ProfileError):
        parse_mqtt_profile(credentials, resolved_mqtt_credentials=credentials)


def test_errors_never_echo_credentials_or_uri_contents(credentials):
    marker = "SYNTHETIC_PRIVATE_ERROR_MARKER"
    with pytest.raises(ProfileError) as error:
        parse_mqtt_profile({**credentials, "broker": "mqtt://" + marker + "@broker.example.test"})
    assert marker not in str(error.value) and marker not in repr(error.value)
    assert error.value.__suppress_context__
    with pytest.raises(TypeError):
        ProfileError(marker)
