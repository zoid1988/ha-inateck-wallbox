"""All keys are intentionally synthetic; no private files or network required."""
import pytest
import socket
from inateck_wallbox.codec import KeyMaterial, KeyRing


@pytest.fixture
def keys():
    return KeyRing({index: KeyMaterial(bytes((index + n) & 255 for n in range(16)),
                                     bytes((index + 32 + n) & 255 for n in range(16)))
                    for index in range(24)})


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Tests must not open network connections")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
