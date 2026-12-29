"""Bounded loopback-only peers for the opt-in lab, never production services.

No connections or files are created on import. All identities and key material
are synthetic. This peer implements only the MQTT 3.1.1 subset used by our
read-only client, not a general-purpose MQTT broker.
"""

import asyncio
import base64
import hashlib
import io
import ipaddress
import json
import socket
import ssl
import traceback
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes, padding, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

EMAIL = "synthetic@example.test"
PASSWORD = "synthetic-lab-password"
SECRET = "synthetic-response-constant-for-local-interoperability-only"
UID = "synthetic-account"
DEVICE = "synthetic-charger"
AUTH = "synthetic-auth"
MQTT_USER = "synthetic-mqtt-user"
MQTT_PASSWORD = "synthetic-mqtt-password"
MAX_PACKET = 65536


def archive_fixture():
    """Generate inert nested ZIP data and pins; no vendor application is used."""
    library = b"inert synthetic fixture\0" + SECRET.encode() + b"\0end"

    def zipped(members):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            for name, value in members.items():
                archive.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), value)
        return output.getvalue()

    app = zipped(
        {
            "manifest.json": json.dumps(
                {
                    "package_name": "com.inateck.synergy",
                    "version_name": "1.2.7",
                    "version_code": "28",
                }
            ).encode(),
            "config.armeabi_v7a.apk": zipped({"lib/armeabi-v7a/libapp.so": library}),
        }
    )
    pins = {
        "archive_sha256": hashlib.sha256(app).hexdigest(),
        "library_sha256": hashlib.sha256(library).hexdigest(),
        "secret_sha256": hashlib.sha256(SECRET.encode()).hexdigest(),
        "offset": library.index(SECRET.encode()),
        "length": len(SECRET),
    }
    return app, pins


def tls_fixture(root: Path):
    """Temporary private CA and hostname-verified server certificate."""
    now = datetime.now(UTC)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Synthetic lab CA")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(hours=1))
        .not_valid_after(now + timedelta(days=2))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.KeyUsage(False, False, False, False, False, True, True, False, False),
            critical=True,
        )
        .sign(ca_key, hashes.SHA256())
    )
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(hours=1))
        .not_valid_after(now + timedelta(days=2))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.KeyUsage(True, False, True, False, False, False, False, False, False),
            critical=True,
        )
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .sign(ca_key, hashes.SHA256())
    )
    ca_path, cert_path, key_path = (
        root / name for name in ("ca.pem", "server.pem", "server.key")
    )
    ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key_path.chmod(0o600)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert_path, key_path)
    client = ssl.create_default_context(cafile=str(ca_path))
    assert client.check_hostname and client.verify_mode == ssl.CERT_REQUIRED
    return server, client, ca_path


def encrypted(value):
    """Independent encoder of the known format, using fixture-only material."""
    key = hashlib.sha256(f"{UID}:{SECRET}".encode()).digest()
    iv = hashlib.md5(f"{UID}:123456789".encode()).digest()
    padder = padding.PKCS7(128).padder()
    data = padder.update(json.dumps(value).encode()) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return base64.b64encode(encryptor.update(data) + encryptor.finalize()).decode()


def envelope(field, value, **extra):
    return {
        **extra,
        field: encrypted(value),
        "_encryption": {
            "algorithm": "AES-256-CBC",
            "timestamp": 123456789,
            "fields": [field],
        },
    }


class OriginPeer:
    def __init__(self, server_tls, broker):
        self.tls, self.broker = server_tls, broker
        self.token = "synthetic-token-initial"
        self.expired = False
        self.supported = True
        self.counts = {"app": 0, "login": 0, "profile": 0, "devices": 0}
        self.app_gate = asyncio.Event()
        self.app_gate.set()
        self.runner = None

    async def start(self):
        app = web.Application(client_max_size=8192)
        app.router.add_get("/fixture.xapk", self.download)
        app.router.add_post("/origin/api/auth/login", self.login)
        app.router.add_get("/origin/api/auth/profile", self.profile)
        app.router.add_get("/origin/api/device/list", self.devices)
        self.runner = web.AppRunner(app, access_log=None)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0, ssl_context=self.tls)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]

    async def stop(self):
        self.app_gate.set()
        if self.runner:
            await self.runner.cleanup()
            self.runner = None

    async def download(self, request):
        self.counts["app"] += 1
        await self.app_gate.wait()
        return web.Response(body=archive_fixture()[0])

    async def login(self, request):
        self.counts["login"] += 1
        data = await request.json()
        if data != {
            "account": EMAIL,
            "password": hashlib.md5(PASSWORD.encode()).hexdigest(),
        }:
            raise web.HTTPUnauthorized()
        self.token = "synthetic-token-" + str(self.counts["login"])
        self.expired = False
        return web.json_response(
            {"code": 200, "data": {"token": self.token, "user": {"id": UID}}}
        )

    def authorized(self, request):
        if (
            self.expired
            or request.headers.get("Authorization") != "Bearer " + self.token
        ):
            raise web.HTTPUnauthorized()

    async def profile(self, request):
        self.counts["profile"] += 1
        self.authorized(request)
        return web.json_response(
            {
                "code": 200,
                "data": envelope(
                    "mqtt_credentials",
                    {
                        "broker": "mqtts://localhost",
                        "port": self.broker.port,
                        "username": MQTT_USER,
                        "password": MQTT_PASSWORD,
                    },
                    user={"id": UID},
                ),
            }
        )

    async def devices(self, request):
        self.counts["devices"] += 1
        self.authorized(request)
        device = envelope(
            "communication_keys",
            {
                "network_keys": [
                    {"key_id": 16, "key": list(range(16)), "iv": list(range(16, 32))}
                ]
            },
            id=DEVICE,
            auth_id=AUTH,
            mqtt_support=1,
            device_name="Synthetic charger",
            product_model="VCS-Z4-22S" if self.supported else "unsupported",
            product_model_code=5242913 if self.supported else 1,
        )
        return web.json_response({"code": 200, "data": [device]})


def mqtt_string(value):
    data = value.encode() if isinstance(value, str) else value
    if len(data) > 65535:
        raise ValueError("MQTT string limit")
    return len(data).to_bytes(2, "big") + data


def mqtt_packet(header, payload=b""):
    if len(payload) > MAX_PACKET:
        raise ValueError("MQTT packet limit")
    length = len(payload)
    result = bytearray([header])
    while True:
        digit, length = length % 128, length // 128
        result.append(digit | (128 if length else 0))
        if not length:
            return bytes(result) + payload


async def read_packet(reader):
    header = (await reader.readexactly(1))[0]
    length = 0
    for index in range(4):
        digit = (await reader.readexactly(1))[0]
        length += (digit & 127) * 128**index
        if length > MAX_PACKET:
            raise ValueError("MQTT packet limit")
        if not digit & 128:
            return header, await reader.readexactly(length)
    raise ValueError("MQTT length limit")


class Cursor:
    def __init__(self, data):
        self.data, self.offset = data, 0

    def take(self, length):
        end = self.offset + length
        if end > len(self.data):
            raise ValueError("Truncated MQTT field")
        value = self.data[self.offset : end]
        self.offset = end
        return value

    def string(self):
        return self.take(int.from_bytes(self.take(2), "big")).decode("utf-8")

    def end(self):
        if self.offset != len(self.data):
            raise ValueError("Unexpected MQTT field")


class MqttPeer:
    def __init__(self, tls, reply):
        self.tls, self.reply = tls, reply
        self.server = None
        self.port = 0
        self.clients, self.tasks = set(), set()
        self.fault = "normal"
        self.error = None
        self.counts = {
            "connections": 0,
            "reads": 0,
            "server_reads": 0,
            "replies": 0,
            "violations": 0,
        }

    async def start(self):
        self.server = await asyncio.start_server(
            self.connected, "127.0.0.1", self.port, ssl=self.tls
        )
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self):
        server, self.server = self.server, None
        if server:
            server.close()
        for writer in tuple(self.clients):
            writer.transport.abort()  # Deliberately model abrupt broker loss.
        for task in tuple(self.tasks):
            task.cancel()
        if self.tasks:
            await asyncio.wait_for(
                asyncio.gather(*self.tasks, return_exceptions=True), timeout=5
            )
        # Python 3.14 waits for active connections too. Close clients first.
        if server:
            await asyncio.wait_for(server.wait_closed(), timeout=5)
        assert not self.clients and not self.tasks

    async def connected(self, reader, writer):
        task = asyncio.current_task()
        self.tasks.add(task)
        self.clients.add(writer)
        authenticated = False
        subscriptions = set()
        try:
            while True:
                header, payload = await read_packet(reader)
                kind, flags = header >> 4, header & 15
                cursor = Cursor(payload)
                if kind == 1 and not authenticated:
                    if flags or cursor.string() != "MQTT" or cursor.take(1) != b"\x04":
                        raise ValueError("MQTT version")
                    connect_flags = cursor.take(1)[0]
                    cursor.take(2)  # Keepalive, exercised by the real client.
                    if connect_flags != 0xC2:
                        raise ValueError("MQTT flags")
                    cursor.string()  # Ephemeral client identifier, never retained.
                    valid = (
                        cursor.string() == MQTT_USER
                        and cursor.string() == MQTT_PASSWORD
                    )
                    cursor.end()
                    writer.write(mqtt_packet(0x20, bytes([0, 0 if valid else 4])))
                    await writer.drain()
                    if not valid:
                        return
                    authenticated = True
                    self.counts["connections"] += 1
                elif not authenticated:
                    raise ValueError("MQTT authentication required")
                elif kind == 8 and flags == 2:
                    packet_id = cursor.take(2)
                    codes = bytearray()
                    while cursor.offset < len(payload):
                        topic, qos = cursor.string(), cursor.take(1)[0]
                        if (
                            topic
                            not in {
                                f"device/{AUTH}/send",
                                f"app/{MQTT_USER}/receive/server",
                            }
                            or qos != 1
                        ):
                            raise ValueError("MQTT subscription outside fixture")
                        subscriptions.add(topic)
                        codes.append(qos)
                    writer.write(mqtt_packet(0x90, packet_id + codes))
                elif kind == 3 and flags == 2:
                    topic, packet_id = cursor.string(), cursor.take(2)
                    body = cursor.take(len(payload) - cursor.offset)
                    writer.write(mqtt_packet(0x40, packet_id))
                    if topic == f"device/{AUTH}/receive":
                        # The callback validates read-only command, tags and keys.
                        frame = self.reply(body)
                        self.counts["reads"] += 1
                        if f"device/{AUTH}/send" not in subscriptions:
                            raise ValueError("Reply without subscription")
                        if self.fault == "missing":
                            continue
                        if self.fault == "delayed":
                            await asyncio.sleep(0.7)
                        if self.fault == "malformed":
                            frame = b"synthetic-invalid-frame"
                        writer.write(
                            mqtt_packet(
                                0x31 if self.fault == "retained" else 0x30,
                                mqtt_string(f"device/{AUTH}/send") + frame,
                            )
                        )
                        self.counts["replies"] += 1
                    elif topic == f"app/{MQTT_USER}/send/server":
                        if json.loads(body).get("code") not in {"CE00", "CE01"}:
                            raise ValueError("Unsupported server request")
                        self.counts["server_reads"] += 1
                    else:
                        raise ValueError("MQTT publish outside fixture")
                elif kind == 12 and not flags and not payload:
                    writer.write(mqtt_packet(0xD0))
                elif kind == 14 and not flags and not payload:
                    return
                else:
                    raise ValueError("Unsupported MQTT packet")
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.CancelledError):
            pass
        except (
            ValueError,
            AssertionError,
            UnicodeError,
            json.JSONDecodeError,
        ) as error:
            self.counts["violations"] += 1
            self.error = str(error)
        finally:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=1)
            except (OSError, TimeoutError):
                writer.transport.abort()
            self.clients.discard(writer)
            self.tasks.discard(task)


class LoopbackGuard:
    """Process-local fail-closed routing guard; not an OS security sandbox."""

    def __init__(self):
        self.denied = 0
        self.denials = []

    def check(self, address):
        if not isinstance(address, tuple):  # Local UNIX sockets are permitted.
            return
        host = address[0]
        try:
            valid = host == "localhost" or ipaddress.ip_address(host).is_loopback
        except ValueError:
            valid = False
        if not valid:
            self.denied += 1
            if len(self.denials) < 16:
                self.denials.append(
                    [frame.name for frame in traceback.extract_stack(limit=8)]
                )
            raise OSError("Lab refuses non-loopback destination")

    def install(self):
        original_connect = socket.socket.connect
        original_connect_ex = socket.socket.connect_ex
        original_lookup = socket.getaddrinfo
        original_bind = socket.socket.bind
        original_listen = socket.socket.listen
        original_sendto = socket.socket.sendto
        guard = self

        def connect(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                guard.check(address)
            return original_connect(sock, address)

        def connect_ex(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                guard.check(address)
            return original_connect_ex(sock, address)

        def lookup(host, port, *args, **kwargs):
            guard.check((host, port))
            return original_lookup(host, port, *args, **kwargs)

        def bind(sock, address):
            # Paho binds an ephemeral source address before connecting.
            # Listening on that wildcard is separately forbidden below.
            if sock.family in (socket.AF_INET, socket.AF_INET6) and address[:2] not in (
                ("", 0),
                ("0.0.0.0", 0),
                ("::", 0),
            ):
                guard.check(address)
            return original_bind(sock, address)

        def listen(sock, *args):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                guard.check(sock.getsockname())
            return original_listen(sock, *args)

        def sendto(sock, data, *args):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                guard.check(args[-1])
            return original_sendto(sock, data, *args)

        socket.socket.connect = connect
        socket.socket.connect_ex = connect_ex
        socket.getaddrinfo = lookup
        socket.socket.bind = bind
        socket.socket.listen = listen
        socket.socket.sendto = sendto
