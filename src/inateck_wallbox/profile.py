"""Validate supplied Origin profile data; no login, decryption, files or I/O."""
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
import ipaddress
import re
from urllib.parse import urlsplit


class ProfileProblem(str, Enum):
    INVALID_PROFILE = "invalid_profile"
    MISSING_FIELDS = "missing_fields"
    CONFLICTING_FIELDS = "conflicting_fields"
    INVALID_BROKER = "invalid_broker"
    INVALID_PORT = "invalid_port"
    ENCRYPTED_CREDENTIALS_REQUIRED = "encrypted_credentials_required"
    UNSUPPORTED_ENCRYPTION = "unsupported_encryption"


class ProfileError(ValueError):
    """Fixed reason codes only: never retain the response or a field value."""
    def __init__(self, reason: ProfileProblem):
        if not isinstance(reason, ProfileProblem):
            raise TypeError("ProfileProblem required")
        self.reason = reason
        super().__init__(reason.value)


@dataclass(frozen=True, slots=True)
class MqttProfile:
    scheme: str = field(repr=False)
    host: str = field(repr=False)
    port: int = field(repr=False)
    username: str = field(repr=False)
    password: str = field(repr=False)

    @property
    def broker_uri(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{self.scheme}://{host}:{self.port}"


def _credential(value):
    if not isinstance(value, str) or not value.strip():
        raise ProfileError(ProfileProblem.MISSING_FIELDS)
    return value  # Credential whitespace is significant; do not silently alter it.


def _port(value):
    if type(value) is int:
        port = value
    elif isinstance(value, str) and 1 <= len(value) <= 5 and value.isascii() and value.isdecimal():
        port = int(value)
    else:
        raise ProfileError(ProfileProblem.INVALID_PORT)
    if not 1 <= port <= 65535:
        raise ProfileError(ProfileProblem.INVALID_PORT)
    return port


def _alias(data, names, validate):
    values = [validate(data[name]) for name in names if data.get(name) is not None]
    if not values:
        raise ProfileError(ProfileProblem.MISSING_FIELDS)
    if any(v != values[0] for v in values[1:]):
        raise ProfileError(ProfileProblem.CONFLICTING_FIELDS)
    return values[0]


def _broker(value, port):
    if not isinstance(value, str) or not value.strip():
        raise ProfileError(ProfileProblem.INVALID_BROKER)
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ProfileError(ProfileProblem.INVALID_BROKER)
    value = value.strip()
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value):
        raise ProfileError(ProfileProblem.INVALID_BROKER)
    try:
        uri = urlsplit(value if "://" in value else "mqtt://" + value)
        host = uri.hostname
        if (uri.scheme not in ("mqtt", "mqtts") or not host
                or uri.username is not None or uri.password is not None
                or uri.path not in ("", "/") or uri.query or uri.fragment
                or uri.port not in (None, port) or "%" in host):
            raise ValueError()
        if uri.netloc.startswith("["):
            if not re.fullmatch(r"\[[^\]]+\](?::[0-9]+)?", uri.netloc):
                raise ValueError()
            address = ipaddress.ip_address(host)
            if address.version != 6:
                raise ValueError()
            return uri.scheme, str(address)
        if not re.fullmatch(r"[^:]+(?::[0-9]+)?", uri.netloc):
            raise ValueError()
        if host.endswith("."):
            host = host[:-1]
        try:
            host = str(ipaddress.ip_address(host))
        except ValueError:
            host = host.encode("idna").decode("ascii").lower()
            if len(host) > 253 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                                          for label in host.split(".")):
                raise ValueError()
        return uri.scheme, host
    except (ValueError, UnicodeError):
        raise ProfileError(ProfileProblem.INVALID_BROKER) from None


def parse_mqtt_profile(response: Mapping, *, resolved_mqtt_credentials: Mapping | None = None) -> MqttProfile:
    """Parse the observed nested and legacy fields without mixing their sources.

    Encrypted fields need an explicitly resolved mapping from the caller's
    authorized decryptor. No response key or manufacturer table is bundled.
    HTTP/authentication status must be validated separately before calling.
    """
    if not isinstance(response, Mapping):
        raise ProfileError(ProfileProblem.INVALID_PROFILE)
    data = response.get("data", response)
    if not isinstance(data, Mapping):
        raise ProfileError(ProfileProblem.INVALID_PROFILE)
    metadata = data.get("_encryption")
    encrypted = False
    if metadata is not None:
        if not isinstance(metadata, Mapping):
            raise ProfileError(ProfileProblem.INVALID_PROFILE)
        fields = metadata.get("fields", [])
        if not isinstance(fields, list) or not all(isinstance(v, str) for v in fields):
            raise ProfileError(ProfileProblem.INVALID_PROFILE)
        encrypted = "mqtt_credentials" in fields
        if encrypted:
            if metadata.get("algorithm") != "AES-256-CBC":
                raise ProfileError(ProfileProblem.UNSUPPORTED_ENCRYPTION)
            if not isinstance(data.get("mqtt_credentials"), str) or not data["mqtt_credentials"]:
                raise ProfileError(ProfileProblem.INVALID_PROFILE)
            if resolved_mqtt_credentials is None:
                raise ProfileError(ProfileProblem.ENCRYPTED_CREDENTIALS_REQUIRED)
    if resolved_mqtt_credentials is not None:
        if not encrypted or not isinstance(resolved_mqtt_credentials, Mapping):
            raise ProfileError(ProfileProblem.INVALID_PROFILE)
        source = resolved_mqtt_credentials
    elif data.get("mqtt_credentials") is not None:
        source = data["mqtt_credentials"]
        if not isinstance(source, Mapping):
            raise ProfileError(ProfileProblem.INVALID_PROFILE)
    else:
        source = data
    port = _alias(source, ("port", "mqttPort"), _port)
    scheme, host = _alias(source, ("broker", "mqttBroker"), lambda value: _broker(value, port))
    username = _alias(source, ("username", "mqttUsername"), _credential)
    password = _alias(source, ("password", "mqttPassword"), _credential)
    return MqttProfile(scheme, host, port, username, password)
