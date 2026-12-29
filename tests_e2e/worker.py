"""One disposable native HA process, invoked by the native/browser lab launchers.

The ZIP supplies every production module. Only fixture endpoints, synthetic
bootstrap pins and cloud timing constants are redirected inside this process.
No production client, flow, storage, parser or TLS verification is replaced.
"""

import asyncio
import json
import os
import socket
import ssl
import sys
from contextlib import AsyncExitStack, suppress
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from pathlib import Path
from types import MappingProxyType

sys.path.insert(0, str(Path(__file__).resolve().parent))
from peers import (
    AUTH,
    DEVICE,
    EMAIL,
    PASSWORD,
    SECRET,
    UID,
    LoopbackGuard,
    MqttPeer,
    OriginPeer,
    archive_fixture,
    tls_fixture,
)


async def until(predicate, label, timeout=25):
    try:
        async with asyncio.timeout(timeout):
            while not predicate():
                await asyncio.sleep(0.05)
    except TimeoutError:
        raise AssertionError("Timed out: " + label) from None


async def run(config, phase):
    sys.path.insert(0, str(config))
    guard = LoopbackGuard()
    guard.install()
    import aiohttp
    from homeassistant import bootstrap
    from homeassistant.components.network import util as network_util
    from homeassistant.config_entries import (
        ConfigEntry,
        ConfigEntryState,
    )
    from homeassistant.const import __version__ as ha_version
    from homeassistant.helpers import aiohttp_client as ha_http
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from homeassistant.runner import RuntimeConfig

    from custom_components.inateck_wallbox import cloud, origin_account
    from custom_components.inateck_wallbox._protocol import bootstrap as pins
    from custom_components.inateck_wallbox._protocol import origin_http
    from custom_components.inateck_wallbox._protocol.cloud_read import READ_TAGS
    from custom_components.inateck_wallbox._protocol.codec import (
        KeyMaterial,
        KeyRing,
        decode_packet,
        encode_packet,
    )
    from custom_components.inateck_wallbox.const import DOMAIN, FIELDS
    from custom_components.inateck_wallbox.journal import KEY_PREFIX

    assert Path(cloud.__file__).resolve().is_relative_to(config.resolve())
    checks = {}

    def checked(name, condition):
        if not condition:
            raise AssertionError(name)
        checks[name] = True
        print("PASS " + name, flush=True)

    keys = KeyRing({16: KeyMaterial(bytes(range(16)), bytes(range(16, 32)))})

    def reply(frame):
        request = decode_packet(frame, keys)
        assert request.command == 0x52 and request.payload == READ_TAGS
        measurement = (
            bytes([4])
            + (100).to_bytes(3, "big")
            + (2300).to_bytes(2, "big")
            + (2300).to_bytes(2, "big")
            + (1000).to_bytes(2, "big")
            + (10).to_bytes(4, "big")
        )
        data = b"\0\xc3\0\x04\xc3\x02\x0e" + measurement + b"\xc2\x0a\x05\x14\x2a\x17"
        return encode_packet(
            0x53, data, sequence=request.sequence, nonce=123, keys=keys
        )

    tls_root = config.parent / ("tls-" + phase)
    tls_root.mkdir()
    server_tls, client_tls, ca_path = tls_fixture(tls_root)
    os.environ["SSL_CERT_FILE"] = str(ca_path)
    broker = MqttPeer(server_tls, reply)
    origin = OriginPeer(server_tls, broker)
    cleanup = AsyncExitStack()
    cleanup.push_async_callback(origin.stop)
    cleanup.push_async_callback(broker.stop)

    class Resolver(aiohttp.abc.AbstractResolver):
        async def resolve(self, host, port=0, family=socket.AF_INET):
            if host != "localhost" or port != 443:
                raise OSError("Unexpected lab HTTPS destination")
            return [
                {
                    "hostname": host,
                    "host": "127.0.0.1",
                    "port": origin.port,
                    "family": socket.AF_INET,
                    "proto": 0,
                    "flags": 0,
                }
            ]

        async def close(self):
            pass

        async def real_close(self):
            await self.close()

    def session():
        return aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(ssl=client_tls, resolver=Resolver()),
            trust_env=False,
        )

    shared = session()
    cleanup.push_async_callback(shared.close)
    # Native HA also creates auxiliary HTTP clients (analytics/catalog). Keep
    # their DNS resolver from starting multicast discovery or reaching outside
    # this lab. The integration uses its own real sessions configured below.
    ha_http._async_make_resolver = lambda hass: Resolver()
    # Native interface detection otherwise probes multicast/public UDP routes.
    # Keep unrelated HA environment discovery inside the loopback fixture.
    network_util.async_get_source_ip = lambda target: "127.0.0.1"
    origin_http.BASE_URL = "https://localhost/origin/api/"
    origin_account.APP_URL = "https://localhost/fixture.xapk"
    origin_account.APP_HOSTS = {"localhost"}
    spec = pins.AppSpec(**archive_fixture()[1])
    origin_account.EXAMINED_APP = spec
    origin_account.valid_response_secret = partial(
        pins.valid_response_secret, spec=spec
    )
    origin_account.response_secret_from_app = partial(
        pins.response_secret_from_app, spec=spec
    )
    origin_account.async_create_clientsession = lambda hass: session()
    origin_account.async_get_clientsession = lambda hass: shared
    cloud.POLL_SECONDS = 0.15  # Only cloud test deadlines are accelerated.
    hass, heartbeat = None, None
    try:
        await broker.start()
        await origin.start()
        # HA loads HTTP as a core dependency. Use a disposable loopback port;
        # never inherit or bind the user's normal HA port/interface.
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            ha_port = reservation.getsockname()[1]
        configuration = config / "configuration.yaml"
        configuration.write_text(
            configuration.read_text().partition("\nhttp:\n")[0].rstrip()
            + f"\nhttp:\n  server_host: 127.0.0.1\n  server_port: {ha_port}\n"
        )
        # A foreign CA must fail before HTTP application data can be sent.
        untrusted = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        try:
            await asyncio.open_connection(
                "127.0.0.1", origin.port, ssl=untrusted, server_hostname="localhost"
            )
        except ssl.SSLCertVerificationError:
            checked("untrusted_tls_rejected", True)
        else:
            raise AssertionError("Untrusted TLS accepted")
        async with shared.get("https://localhost/origin/api/auth/profile") as response:
            checked("trusted_https_verified", response.status == 401)
        origin.counts["profile"] = 0
        hass = await bootstrap.async_setup_hass(
            RuntimeConfig(config_dir=str(config), skip_pip=True, log_no_color=True)
        )
        assert hass is not None
        cleanup.push_async_callback(hass.async_stop)
        await hass.async_start()
        checked(
            "native_loopback_environment",
            guard.denied == 0
            and not hass.config.safe_mode
            and not hass.config.recovery_mode,
        )
        registry, devices = er.async_get(hass), dr.async_get(hass)
        flows, options = hass.config_entries.flow, hass.config_entries.options
        private_path = config.parent / "expected.json"
        saved = (
            json.loads(await hass.async_add_executor_job(private_path.read_text))
            if private_path.exists()
            else {}
        )

        async def configure(result, data, *, manager=flows):
            return await manager.async_configure(result["flow_id"], data)

        async def option(entry, step, values=None):
            result = await options.async_init(entry.entry_id)
            result = await configure(result, {"next_step_id": step}, manager=options)
            if values is not None:
                result = await configure(result, values, manager=options)
            return result

        async def journal_settings(entry, enabled):
            result = await option(entry, "journal")
            result = await configure(
                result, {"next_step_id": "journal_settings"}, manager=options
            )
            result = await configure(
                result,
                {
                    "enabled": enabled,
                    "use_energy": True,
                    "threshold_w": 50,
                    "idle_minutes": 1,
                    "currency": "EUR",
                },
                manager=options,
            )
            assert result["step_id"] == "journal" and not result.get("errors")
            options.async_abort(result["flow_id"])

        async def policy(entry, mode):
            result = await option(
                entry, "data_source", {"data_mode": mode, "cloud_fallback": False}
            )
            result = await configure(
                result, {"next_step_id": "apply_source_policy"}, manager=options
            )
            assert result["type"] == "create_entry"
            await hass.async_block_till_done()

        def speed(entry):
            entry.runtime_data.cloud.state.ttl_s = 1.2
            entry.runtime_data.cloud.state.reply_timeout_s = 0.4

        async def loaded(entry):
            await until(lambda: entry.state is ConfigEntryState.LOADED, "entry loaded")
            speed(entry)

        def snapshot(entry):
            return {
                "entry_id": entry.entry_id,
                "unique_id": entry.unique_id,
                "entities": {
                    e.unique_id: [e.id, e.entity_id, e.name]
                    for e in er.async_entries_for_config_entry(registry, entry.entry_id)
                },
                "records": entry.runtime_data.journal.book.records,
                "tariffs": entry.runtime_data.journal.book.tariffs,
                "mapping": entry.data.get("entities"),
            }

        local_values = {"power": "0", "total_energy": "1", "reporting": True}

        def feed(mapping):
            values = {
                "status": "Ladung pausiert",
                "power": local_values["power"],
                "total_energy": local_values["total_energy"],
                "energy_problem": "off",
                "energy_status": "recording",
                "connection": "on",
                "receiver_connection": "on",
                "receiver_confirmed": "on",
                "reply_age": "0",
                "voltage": "230",
                "current": "0",
                "current_limit": "10",
                "temperature": "20",
                "session_energy": "0",
            }
            for field in FIELDS:
                if field.key in mapping:
                    attributes = (
                        {"unit_of_measurement": field.unit} if field.unit else {}
                    )
                    hass.states.async_set(
                        mapping[field.key], values[field.key], attributes
                    )

        async def reporting(mapping):
            while True:
                if local_values["reporting"]:
                    feed(mapping)
                await asyncio.sleep(1)

        if phase.startswith("browser-"):
            from browser_scenarios import exercise_browser

            checks.update(
                await exercise_browser(hass, config, phase, origin, broker, ha_port)
            )
        elif phase == "setup":
            checked(
                "empty_native_storage", not hass.config_entries.async_entries(DOMAIN)
            )

            async def begin():
                result = await flows.async_init(DOMAIN, context={"source": "user"})
                return await configure(result, {"next_step_id": "cloud"})

            result = await begin()
            assert result["step_id"] == "origin_prepare"
            result = await configure(result, {"download_app": False})
            checked(
                "explicit_consent_required",
                result.get("errors", {}).get("base") == "download_consent"
                and origin.counts["app"] == 0,
            )
            origin.app_gate.clear()
            result = await configure(result, {"download_app": True})
            await until(lambda: origin.counts["app"] == 1, "bootstrap started")
            flows.async_abort(result["flow_id"])
            origin.app_gate.set()
            await asyncio.sleep(0.2)
            checked(
                "cancelled_setup_no_cache",
                await origin_account.async_cached_secret(hass) is None
                and not hass.config_entries.async_entries(DOMAIN),
            )
            result = await begin()
            result = await configure(result, {"download_app": True})
            await until(
                lambda: (
                    not any(
                        p.get("step_id") == "origin_download"
                        for p in flows.async_progress()
                    )
                ),
                "bootstrap finished",
            )
            # Native progress advances to the next form; async_configure returns it.
            result = await flows.async_configure(result["flow_id"])
            assert result["step_id"] == "origin_login", result
            checked(
                "pinned_synthetic_bootstrap",
                await origin_account.async_cached_secret(hass) == SECRET,
            )
            result = await configure(result, {"email": EMAIL, "password": "wrong"})
            checked(
                "wrong_password_rejected",
                result.get("errors", {}).get("base") == "invalid_auth",
            )
            origin.supported = False
            result = await configure(result, {"email": EMAIL, "password": PASSWORD})
            checked(
                "unsupported_device_rejected",
                result.get("errors", {}).get("base") == "no_devices",
            )
            origin.supported = True
            result = await configure(result, {"email": EMAIL, "password": PASSWORD})
            assert result["step_id"] == "origin_device"
            result = await configure(result, {"device_id": DEVICE})
            entry = result["result"]
            await loaded(entry)
            await until(
                lambda: entry.runtime_data.cloud.state.accepted > 0, "real MQTT reply"
            )
            checked(
                "native_setup_https_mqtt",
                entry.runtime_data.source.value("power") == 2300
                and broker.counts["connections"] == 1,
            )
            checked(
                "password_not_stored",
                PASSWORD not in str(entry.data) and EMAIL not in str(entry.data),
            )

            for fault in ("retained", "delayed", "malformed", "missing"):
                before = entry.runtime_data.cloud.state.rejected
                broker.fault = fault
                await until(
                    lambda: not entry.runtime_data.cloud.available("power"),
                    fault + " expiry",
                    timeout=8,
                )
                checked(
                    fault + "_unavailable",
                    entry.runtime_data.source.active_source == "none",
                )
                if fault != "missing":
                    checked(
                        fault + "_rejected",
                        entry.runtime_data.cloud.state.rejected > before,
                    )
                broker.fault = "normal"
                await until(
                    lambda: entry.runtime_data.cloud.available("power"),
                    fault + " recovery",
                    timeout=8,
                )
            await broker.stop()
            await until(
                lambda: not entry.runtime_data.cloud.broker_connected,
                "broker disconnected",
            )
            checked(
                "broker_outage_unavailable",
                not entry.runtime_data.cloud.available("power"),
            )
            await broker.start()
            await until(
                lambda: entry.runtime_data.cloud.available("power"),
                "broker reconnected",
                timeout=15,
            )
            checked("broker_reconnect_real_client", broker.counts["connections"] >= 2)

            result = await option(entry, "journal")
            result = await configure(
                result, {"next_step_id": "journal_tariff"}, manager=options
            )
            result = await configure(
                result,
                {"effective_date": datetime.now(UTC).date().isoformat(), "price": 0.30},
                manager=options,
            )
            options.async_abort(result["flow_id"])
            await journal_settings(entry, True)
            await until(
                lambda: entry.runtime_data.journal.book.current is not None,
                "cloud journal opens",
            )
            await journal_settings(entry, False)
            checked(
                "cloud_energy_never_inferred",
                all(
                    r["energy_kwh"] is None and r["cost"] is None
                    for r in entry.runtime_data.journal.book.rows()
                ),
            )

            parent = ConfigEntry(
                domain="esphome",
                title="Synthetic state source",
                data={},
                options={},
                unique_id="synthetic-state-source",
                version=1,
                minor_version=1,
                source="ignore",  # Registry owner only; never load the ESP API.
                discovery_keys=MappingProxyType({}),
                subentries_data=None,
            )
            await hass.config_entries.async_add(parent)
            device = devices.async_get_or_create(
                config_entry_id=parent.entry_id,
                identifiers={("esphome", "synthetic-state-source")},
                name="Synthetic state source",
            )
            mapping = {}
            for field in FIELDS:
                entity = registry.async_get_or_create(
                    field.domain,
                    "esphome",
                    "lab_" + field.key,
                    object_id_base="synthetic_" + field.key,
                    device_id=device.id,
                    config_entry=parent,
                    original_name=field.original_name,
                )
                mapping[field.key] = entity.entity_id
            feed(mapping)
            result = await flows.async_init(
                DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
            )
            result = await configure(result, {"source_device_id": device.id})
            result = await configure(result, mapping)
            assert result["step_id"] == "attachment_review", result
            result = await configure(
                result, {"next_step_id": "confirm_local_attachment"}
            )
            result = await configure(result, {"confirm": True})
            assert result["type"] == "abort", result
            await loaded(entry)
            heartbeat = asyncio.create_task(reporting(mapping))
            await until(
                lambda: entry.runtime_data.source.active_source == "local",
                "local preferred",
            )
            reads = dict(origin.counts)
            await asyncio.sleep(1)
            checked(
                "local_preferred_closes_cloud",
                entry.runtime_data.cloud.status == "disabled"
                and not broker.clients
                and reads == origin.counts,
            )
            await journal_settings(entry, True)
            await asyncio.sleep(1.1)
            local_values["power"] = "7200"
            feed(mapping)
            await until(
                lambda: entry.runtime_data.journal.book.current is not None,
                "local journal opens",
            )
            for value in ("1.006", "1.012", "1.018"):
                await asyncio.sleep(3)
                local_values["total_energy"] = value
                feed(mapping)
            local_values["power"] = "0"
            feed(mapping)
            await until(
                lambda: entry.runtime_data.journal.book.current is None,
                "real one-minute idle",
                timeout=95,
            )
            rows = entry.runtime_data.journal.book.rows()
            good = [row for row in rows if row["energy_kwh"] is not None]
            checked(
                "local_energy_and_cost",
                len(good) == 1
                and Decimal(good[0]["energy_kwh"]) == Decimal("0.018")
                and Decimal(good[0]["cost"]) == Decimal("0.0054"),
            )
            response = await hass.services.async_call(
                DOMAIN,
                "export_journal",
                {"entry_id": entry.entry_id},
                blocking=True,
                return_response=True,
            )
            checked(
                "native_csv_export",
                "0.018" in response["csv"] and response["currency"] == "EUR",
            )
            checked(
                "csv_has_no_account_data",
                all(
                    value not in response["csv"]
                    for value in (
                        EMAIL,
                        PASSWORD,
                        SECRET,
                        UID,
                        AUTH,
                        DEVICE,
                        entry.entry_id,
                    )
                ),
            )
            local_values["power"] = "7200"
            feed(mapping)
            await until(
                lambda: entry.runtime_data.journal.book.current is not None,
                "activity before stale data",
            )
            local_values["reporting"] = False
            hass.states.async_set(
                mapping["reply_age"], "61", {"unit_of_measurement": "s"}
            )
            await until(
                lambda: entry.runtime_data.journal.book.current is None,
                "stale source closes journal",
            )
            row = entry.runtime_data.journal.book.rows()[0]
            checked(
                "local_data_gap_uncertain",
                row["finish_reason"] == "data_gap"
                and row["energy_kwh"] is None
                and not entry.runtime_data.source.available("power"),
            )
            local_values["power"], local_values["reporting"] = "0", True
            feed(mapping)
            await until(
                lambda: entry.runtime_data.journal.book.previous is not None,
                "fresh idle baseline",
            )
            power = registry.async_get_entity_id(
                "sensor", DOMAIN, entry.entry_id + "_power"
            )
            registry.async_update_entity(
                power, name="My lab power", new_entity_id="sensor.lab_renamed_power"
            )
            local_values["power"] = "7200"
            feed(mapping)
            await until(
                lambda: entry.runtime_data.journal.book.current is not None,
                "open session before shutdown",
            )
            saved = snapshot(entry)
            saved["source_device"] = device.id
            await hass.async_add_executor_job(
                private_path.write_text, json.dumps(saved)
            )
        else:
            entries = hass.config_entries.async_entries(DOMAIN)
            checked(
                "native_saved_entry_loaded",
                len(entries) == 1 and entries[0].entry_id == saved["entry_id"],
            )
            entry = entries[0]
            await loaded(entry)
            current = snapshot(entry)
            checked(
                "registry_identity_persisted",
                current["unique_id"] == saved["unique_id"]
                and current["entities"] == saved["entities"],
            )
            checked(
                "journal_and_tariff_persisted",
                len(current["records"]) > len(saved["records"])
                and current["tariffs"] == saved["tariffs"]
                if phase == "restart"
                else current["records"] == saved["records"]
                and current["tariffs"] == saved["tariffs"],
            )
            checked(
                "shutdown_segment_uncertain",
                any(
                    r["finish_reason"] == "restart" and r["energy_kwh"] is None
                    for r in entry.runtime_data.journal.book.rows()
                ),
            )
            checked(
                "no_cached_charging_after_restart",
                entry.runtime_data.source.active_source == "none"
                and not entry.runtime_data.source.available("power")
                and entry.runtime_data.journal.book.current is None,
            )
            checked(
                "restart_no_cloud_requests",
                origin.counts == {"app": 0, "login": 0, "profile": 0, "devices": 0}
                and not broker.clients,
            )
            mapping = entry.data["entities"]
            local_values["total_energy"] = "1.018"
            heartbeat = asyncio.create_task(reporting(mapping))
            await until(
                lambda: entry.runtime_data.source.active_source == "local",
                "fresh local source after restart",
            )
            if phase == "restart":
                await journal_settings(entry, False)
                origin.expired = True
                await policy(entry, "cloud")
                await until(
                    lambda: entry.runtime_data.cloud.status == "reauth_required",
                    "expired account reauth",
                )
                checked(
                    "expired_auth_no_measurements",
                    not entry.runtime_data.cloud.available("power"),
                )
                await until(
                    lambda: any(
                        p["context"].get("source") == "reauth"
                        for p in flows.async_progress()
                    ),
                    "native reauth flow",
                )
                progress = next(
                    p
                    for p in flows.async_progress()
                    if p["context"].get("source") == "reauth"
                )
                result = await flows.async_configure(progress["flow_id"])
                assert result["step_id"] == "origin_login", result
                result = await configure(result, {"email": EMAIL, "password": PASSWORD})
                result = await configure(
                    result, {"device_id": DEVICE, "confirm_local_device": True}
                )
                assert result["type"] == "abort", result
                await loaded(entry)
                await until(
                    lambda: entry.runtime_data.cloud.available("power"),
                    "reauthenticated cloud reply",
                )
                checked(
                    "reauth_preserves_identity",
                    entry.entry_id == saved["entry_id"]
                    and snapshot(entry)["entities"] == saved["entities"],
                )
                checked("restart_uses_cached_bootstrap", origin.counts["app"] == 0)
                await policy(entry, "local_preferred")
                await until(
                    lambda: entry.runtime_data.cloud.status == "disabled",
                    "cloud closed after reauth",
                )
                await journal_settings(entry, True)
                saved = snapshot(entry)
                await hass.async_add_executor_job(
                    private_path.write_text, json.dumps(saved)
                )
            else:
                checked(
                    "no_phantom_journal_session",
                    entry.runtime_data.journal.book.current is None,
                )
                source_id = entry.data["source_device_id"]
                journal_path = config / ".storage" / (KEY_PREFIX + entry.entry_id)
                checked("native_journal_store_exists", journal_path.is_file())
                await hass.config_entries.async_remove(entry.entry_id)
                await asyncio.sleep(1)
                checked("removal_cleans_journal_store", not journal_path.exists())
                checked(
                    "removal_preserves_source",
                    devices.async_get(source_id) is not None
                    and all(
                        registry.async_get(e) is not None for e in mapping.values()
                    ),
                )
    except BaseException:
        print(
            "Fixture diagnostics",
            origin.counts,
            broker.counts,
            broker.error,
            flush=True,
        )
        print("Guard diagnostics", guard.denied, guard.denials, flush=True)
        if hass and hass.config_entries.async_entries(DOMAIN):
            print(
                "Cloud status",
                getattr(
                    getattr(
                        getattr(
                            hass.config_entries.async_entries(DOMAIN)[0],
                            "runtime_data",
                            None,
                        ),
                        "cloud",
                        None,
                    ),
                    "status",
                    "not_loaded",
                ),
                flush=True,
            )
        raise
    finally:
        try:
            if heartbeat:
                heartbeat.cancel()
                with suppress(asyncio.CancelledError):
                    await heartbeat
        finally:
            await cleanup.aclose()
    checked("no_control_or_topic_violations", broker.counts["violations"] == 0)
    checked("no_external_connections", guard.denied == 0)
    checks["peer_cleanup"] = (
        not broker.clients
        and not broker.tasks
        and broker.server is None
        and origin.runner is None
    )
    return {
        "phase": phase,
        "ha_version": ha_version,
        "checks": checks,
        "http_counts": origin.counts,
        "mqtt_counts": broker.counts,
    }


async def main():
    config_path, phase_name, output_path = sys.argv[1:]
    result = await run(Path(config_path), phase_name)
    # HA's blocking-I/O detector remains installed until process exit.
    await asyncio.to_thread(
        Path(output_path).write_text, json.dumps(result, indent=2) + "\n"
    )


if __name__ == "__main__":
    asyncio.run(main())
