"""Lab boundary regressions, without opening sockets or starting Home Assistant."""

import asyncio
import importlib.util
import json
import socket
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest


@pytest.fixture
def peers():
    path = Path(__file__).resolve().parents[1] / "tests_e2e/peers.py"
    spec = importlib.util.spec_from_file_location("lab_peers", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def tool(monkeypatch):
    directory = Path(__file__).resolve().parents[1] / "tools"
    monkeypatch.syspath_prepend(str(directory))
    spec = importlib.util.spec_from_file_location(
        "lab_tool", directory / "check_ha_end_to_end.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "address",
    [("example.test", 443), ("0.0.0.0", 80), ("::", 80), ("224.0.0.251", 5353)],
)
def test_guard_refuses_dns_wildcard_and_multicast_before_socket_use(peers, address):
    guard = peers.LoopbackGuard()
    with pytest.raises(OSError, match="non-loopback"):
        guard.check(address)
    assert guard.denied == 1


def test_guard_allows_only_loopback_and_local_unix_addresses(peers):
    guard = peers.LoopbackGuard()
    for address in (
        ("127.0.0.1", 1234),
        ("::1", 1234),
        ("localhost", 443),
        "/synthetic/local.sock",
    ):
        guard.check(address)
    assert guard.denied == 0


def test_installed_guard_covers_dns_tcp_udp_and_wildcard_listeners(peers, monkeypatch):
    calls = []

    def original(*args, **kwargs):
        calls.append(True)
        return 0

    with monkeypatch.context() as patcher:
        for name in ("connect", "connect_ex", "bind", "listen", "sendto"):
            patcher.setattr(socket.socket, name, original)
        patcher.setattr(socket, "getaddrinfo", original)
        guard = peers.LoopbackGuard()
        guard.install()
        sock = SimpleNamespace(
            family=socket.AF_INET, getsockname=lambda: ("0.0.0.0", 1234)
        )
        operations = (
            lambda: socket.socket.connect(sock, ("outside.example.test", 443)),
            lambda: socket.socket.connect_ex(sock, ("outside.example.test", 443)),
            lambda: socket.socket.bind(sock, ("0.0.0.0", 1234)),
            lambda: socket.socket.listen(sock, 1),
            lambda: socket.socket.sendto(sock, b"synthetic", ("224.0.0.251", 5353)),
            lambda: socket.getaddrinfo("outside.example.test", 443),
        )
        for operation in operations:
            with pytest.raises(OSError, match="non-loopback"):
                operation()
        assert not calls and guard.denied == 6
        socket.socket.bind(sock, ("", 0))
        socket.socket.connect(sock, ("127.0.0.1", 1234))
        assert len(calls) == 2


@pytest.mark.parametrize(
    "body", [b"\x30\xff\xff\xff\xff", b"\x30\x81\x80\x04", b"\x30\x05xx"]
)
def test_wire_reader_rejects_oversize_or_truncated_packet(peers, body):
    async def read():
        reader = asyncio.StreamReader()
        reader.feed_data(body)
        reader.feed_eof()
        with pytest.raises((ValueError, asyncio.IncompleteReadError)):
            await peers.read_packet(reader)

    asyncio.run(read())


def test_packet_reader_accepts_fragmented_stream_without_socket(peers):
    async def read():
        reader = asyncio.StreamReader()
        packet = peers.mqtt_packet(0x30, b"synthetic" * 100)
        task = asyncio.create_task(peers.read_packet(reader))
        for offset in range(0, len(packet), 13):
            reader.feed_data(packet[offset : offset + 13])
            await asyncio.sleep(0)
        assert await task == (0x30, b"synthetic" * 100)

    asyncio.run(read())


def test_peer_closes_active_connections_before_waiting_for_server_shutdown(peers):
    async def close():
        aborted = asyncio.Event()

        class Transport:
            def abort(self):
                aborted.set()

        class Writer:
            transport = Transport()

        class Server:
            def close(self):
                pass

            async def wait_closed(self):
                await aborted.wait()

        peer = peers.MqttPeer(None, None)
        peer.server = Server()
        writer = Writer()
        peer.clients.add(writer)

        async def handler():
            try:
                await asyncio.Future()
            finally:
                peer.clients.discard(writer)
                peer.tasks.discard(asyncio.current_task())

        task = asyncio.create_task(handler())
        peer.tasks.add(task)
        await asyncio.sleep(0)
        await asyncio.wait_for(peer.stop(), timeout=0.2)
        assert aborted.is_set() and not peer.tasks and not peer.clients

    asyncio.run(close())


@pytest.mark.parametrize("data", [b"", b"\0\x05xx", b"\0\x01\xff"])
def test_mqtt_string_reader_fails_closed_on_truncation_or_invalid_utf8(peers, data):
    with pytest.raises((ValueError, UnicodeError)):
        peers.Cursor(data).string()


def stage(tool, phase="setup"):
    return {
        "phase": phase,
        "ha_version": "2026.12.3",
        "checks": dict.fromkeys(tool.PHASE_CHECKS[phase], True),
        **{key: dict.fromkeys(names, 0) for key, names in tool.COUNTERS.items()},
    }


@pytest.mark.parametrize(
    "fault",
    [
        "extra_payload",
        "omitted_check",
        "false_check",
        "secret_check_name",
        "private_version",
        "float_counter",
        "huge_counter",
        "wrong_phase",
    ],
)
def test_public_report_rejects_missing_checks_and_private_or_unbounded_fields(
    tool, fault
):
    report = stage(tool)
    if fault == "extra_payload":
        report["token"] = "synthetic-private"
    elif fault == "omitted_check":
        report["checks"].pop("no_external_connections")
    elif fault == "false_check":
        report["checks"]["no_external_connections"] = False
    elif fault == "secret_check_name":
        report["checks"]["synthetic-private"] = True
    elif fault == "private_version":
        report["ha_version"] = "synthetic-account@example.test"
    elif fault == "float_counter":
        report["http_counts"]["login"] = 1.0
    elif fault == "huge_counter":
        report["http_counts"]["login"] = 100001
    else:
        report["phase"] = "restart"
    with pytest.raises(ValueError, match="Invalid lab"):
        tool.reviewed_stage(report, "setup")


@pytest.mark.parametrize("phase", ["setup", "restart", "final"])
def test_public_report_accepts_complete_fixed_schema(tool, phase):
    report = stage(tool, phase)
    assert tool.reviewed_stage(report, phase) == report
    assert "synthetic-private" not in json.dumps(report)


def test_child_failure_removes_temporary_install_and_does_not_read_real_home(
    tool, tmp_path, monkeypatch
):
    artifact = tmp_path / "unused.zip"
    work_seen = []

    def install(_archive, config):
        assert not list(config.iterdir())
        return {"version": "0.1.0-alpha.test", "sha256": "0" * 64}

    def fail(_args, **kwargs):
        work = kwargs["cwd"]
        work_seen.append(work)
        assert kwargs["env"]["HOME"] == str(work)
        assert kwargs["env"]["TMPDIR"] == str(work / "tmp")
        assert "SYNTHETIC_LAB_CREDENTIAL" not in kwargs["env"]
        raise TimeoutError("synthetic failure")

    monkeypatch.setenv("SYNTHETIC_LAB_CREDENTIAL", "must-not-inherit")
    with (
        patch.object(tool, "install_archive", install),
        patch.object(tool.subprocess, "run", fail),
        pytest.raises(tool.LabFailure) as failure,
    ):
        tool.run_lab(artifact, "unused-python")
    assert len(work_seen) == 1 and not work_seen[0].exists()
    assert failure.value.report["status"] == "failed"
    assert failure.value.report["failed_phase"] == "setup"
    assert "synthetic failure" not in str(failure.value)
