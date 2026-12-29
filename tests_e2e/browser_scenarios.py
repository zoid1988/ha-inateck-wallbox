"""Real Chromium journeys against a disposable native HA and synthetic peers."""

import asyncio
import csv
import io
import json
import os
import re
from contextlib import suppress
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from urllib.parse import urlsplit

from browser_contract import (
    page_error_kind,
    rejection_code,
    request_failure,
    reviewed_failure,
    route_kind,
    screenshot_name,
)
from peers import EMAIL, PASSWORD
from playwright.async_api import async_playwright, expect


async def local_fixture(hass):
    from homeassistant import loader
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.inateck_wallbox.const import FIELDS

    parent = ConfigEntry(
        domain="esphome",
        title="Synthetic browser source",
        data={},
        options={},
        unique_id="synthetic-browser-source",
        version=1,
        minor_version=1,
        source="ignore",
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
    )
    await loader.async_get_integration(
        hass, "esphome"
    )  # Metadata only, no ESP API setup.
    await hass.config_entries.async_add(parent)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=parent.entry_id,
        identifiers={("esphome", "synthetic-browser-source")},
        name="Synthetic browser source",
    )
    mapping = {}
    values = {
        "status": "Ladung pausiert",
        "power": "0",
        "current": "0",
        "current_limit": "10",
        "voltage": "230",
        "temperature": "20",
        "session_energy": "0",
        "total_energy": "1",
        "energy_status": "recording",
        "energy_problem": "off",
        "connection": "on",
        "receiver_connection": "on",
        "receiver_confirmed": "on",
        "reply_age": "0",
    }
    for field in FIELDS:
        entity = er.async_get(hass).async_get_or_create(
            field.domain,
            "esphome",
            "browser_" + field.key,
            object_id_base="synthetic_browser_" + field.key,
            device_id=device.id,
            config_entry=parent,
            original_name=field.original_name,
        )
        mapping[field.key] = entity.entity_id

    async def report():
        while True:
            for field in FIELDS:
                hass.states.async_set(
                    mapping[field.key],
                    values[field.key],
                    {"unit_of_measurement": field.unit} if field.unit else {},
                )
            await asyncio.sleep(1)

    return device, mapping, asyncio.create_task(report())


async def seed_history(hass, entry):
    """Known synthetic display history; real timing is tested by the native lab."""
    from custom_components.inateck_wallbox.journal_model import Journal

    journal = entry.runtime_data.journal
    start = datetime.now(UTC) - timedelta(minutes=5)
    fixture = Journal("UTC", "EUR")
    fixture.configure({"enabled": True, "use_energy": True, "idle_minutes": 1}, start)
    fixture.add_tariff(start.date().isoformat(), "0.30", start)
    for seconds, power, energy in (
        (0, 0, "1"),
        (30, 2000, "1.01"),
        (60, 2000, "1.03"),
        (90, 0, "1.04"),
        (150, 0, "1.04"),
    ):
        fixture.observe(
            start + timedelta(seconds=seconds),
            power,
            energy,
            source="local",
            epoch="synthetic-history",
            energy_ok=True,
        )
    journal.book.records = deepcopy(fixture.records)
    await journal.async_save()
    journal._notify()


async def exercise_browser(hass, config, phase, origin, broker, port):
    language, viewport = phase.removeprefix("browser-").split("-")
    output = Path(os.environ["INATECK_BROWSER_OUTPUT"])
    output.mkdir(parents=True, exist_ok=True)
    base = f"http://127.0.0.1:{port}"
    assert "recorder" in hass.config.components
    user = await hass.auth.async_create_user("Synthetic UI owner")
    print("Browser fixture: owner created", flush=True)
    provider = hass.auth.get_auth_provider("homeassistant", None)
    await provider.async_add_auth("synthetic-owner", "synthetic-owner-password")
    credentials = await provider.async_get_or_create_credentials(
        {"username": "synthetic-owner"}
    )
    await hass.auth.async_link_user(user, credentials)
    from homeassistant.components.onboarding.const import STEPS

    onboarding = hass.data.get("onboarding")
    if onboarding:
        onboarding.steps["done"] = list(STEPS)
        onboarding.onboarded = True

    checks = {}

    def checked(name):
        checks[name] = True
        print("PASS " + name, flush=True)

    translations = json.loads(
        await asyncio.to_thread(
            (
                config
                / "custom_components/inateck_wallbox/translations"
                / (language + ".json")
            ).read_text
        )
    )
    config_text = translations["config"]["step"]
    print("Browser fixture: authentication prepared", flush=True)
    async with async_playwright() as playwright:
        print("Browser fixture: driver started", flush=True)
        browser = await playwright.chromium.launch(
            args=[
                "--disable-background-networking",
                "--disable-component-update",
                "--disable-sync",
                "--no-first-run",
            ]
        )
        context = await browser.new_context(
            locale="de-DE" if language == "de" else "en-US",
            viewport={"width": 390, "height": 844}
            if viewport == "mobile"
            else {"width": 1440, "height": 1000},
            is_mobile=viewport == "mobile",
            has_touch=viewport == "mobile",
            service_workers="block",
        )
        await context.add_init_script(
            "localStorage.setItem('selectedLanguage', "
            + json.dumps(json.dumps(language))
            + ");"
        )
        await context.add_init_script(
            "window.addEventListener('unhandledrejection', event => console.debug('INATECK_LAB_REJECTION', JSON.stringify({code: event.reason?.code ?? event.reason?.error?.code ?? (typeof event.reason === 'number' ? event.reason : undefined), status: event.reason?.status_code, message: event.reason?.message, name: event.reason?.name})))"
        )
        await context.add_init_script(
            "window.__inateckFlowClosures = 0; window.addEventListener('dialog-closed', event => { if (event.detail?.dialog === 'dialog-data-entry-flow') window.__inateckFlowClosures += 1; });"
        )
        unexpected = set()
        page_errors = []
        rejections = []

        async def route(request_route):
            decision = route_kind(request_route.request.url, base)
            if decision == "local":
                await request_route.continue_()
            else:
                if decision == "blocked":
                    unexpected.add("http")
                await request_route.abort()

        async def websocket_route(ws):
            if route_kind(ws.url, base, websocket=True) == "local":
                ws.connect_to_server()
            else:
                unexpected.add("websocket")
                await ws.close()

        await context.route("**/*", route)
        await context.route_web_socket("**/*", websocket_route)
        page = await context.new_page()
        page.set_default_timeout(15000)
        network_errors = {"failed_local_requests": 0, "local_http_errors": 0}
        request_failures = []

        def request_failed(request):
            if route_kind(request.url, base) == "local":
                network_errors["failed_local_requests"] = min(
                    10000, network_errors["failed_local_requests"] + 1
                )
                detail = request_failure(request.failure, request.resource_type)
                if detail not in request_failures and len(request_failures) < 16:
                    request_failures.append(detail)

        def response_received(response):
            if route_kind(response.url, base) == "local" and response.status >= 400:
                network_errors["local_http_errors"] = min(
                    10000, network_errors["local_http_errors"] + 1
                )

        page.on("requestfailed", request_failed)
        page.on("response", response_received)

        def page_error(error):
            if len(page_errors) < 8:
                page_errors.append(page_error_kind(error))
                print("Browser page exception: " + str(error)[:500], flush=True)

        page.on("pageerror", page_error)

        def console_message(message):
            if message.text.startswith("INATECK_LAB_REJECTION"):
                print(message.text[:1000], flush=True)
                with suppress(ValueError, TypeError):
                    value = json.loads(
                        message.text.removeprefix("INATECK_LAB_REJECTION ")
                    )
                    if len(rejections) < 8 and isinstance(value, dict):
                        rejections.append(
                            {
                                "code": rejection_code(value),
                                "after": next(reversed(checks), "startup"),
                            }
                        )

        page.on("console", console_message)
        try:
            await page.goto(
                base + "/config/integrations/dashboard", wait_until="domcontentloaded"
            )
            await page.locator("input[name=username]").fill(
                "synthetic-owner", timeout=60000
            )
            await page.locator("input[name=password]").fill("synthetic-owner-password")
            await page.get_by_role(
                "button", name="Anmelden" if language == "de" else "Log in", exact=True
            ).click()
            await page.wait_for_url("**/config/integrations/dashboard")
            pending = page.locator("dialog-http-pending-config")
            await pending.get_by_role(
                "button",
                name="Bestätigen" if language == "de" else "Confirm",
                exact=True,
            ).click()
            checked("native_browser_login")
            assert (
                await page.locator("home-assistant").evaluate(
                    "element => element.hass.language"
                )
                == language
            )
            checked("locale_rendered")

            async def submit():
                await page.get_by_role(
                    "button", name="OK" if language == "de" else "Submit", exact=True
                ).click()

            search_attempt = 0

            async def begin_cloud():
                nonlocal search_attempt
                await page.get_by_role(
                    "button",
                    name="Integration hinzufügen"
                    if language == "de"
                    else "Add integration",
                    exact=True,
                ).click()
                search = page.get_by_role("textbox", name="", exact=True)
                await search.fill("")
                await search.press_sequentially(
                    ("Inateck", "Inateck Wallbox", "Wallbox")[search_attempt], delay=35
                )
                search_attempt += 1
                await page.get_by_text("Inateck Wallbox", exact=True).click()
                await expect(
                    page.get_by_text(config_text["user"]["title"], exact=True)
                ).to_be_visible()
                await page.get_by_text(
                    config_text["user"]["menu_options"]["cloud"], exact=True
                ).click()

            async def until(predicate):
                async with asyncio.timeout(25):
                    while not predicate():
                        await asyncio.sleep(0.05)

            async def switch(label, enabled=True):
                item = page.get_by_role("switch", name=re.compile(re.escape(label)))
                if await item.is_checked() != enabled:
                    await item.locator("..").locator("[part=control]").click()
                if enabled:
                    await expect(item).to_be_checked()
                else:
                    await expect(item).not_to_be_checked()

            async def capture(stage):
                dialog = page.get_by_role("dialog")
                await expect(dialog).to_be_visible()
                box = await dialog.bounding_box()
                size = page.viewport_size
                assert box and size and box["x"] >= -1 and box["y"] >= -1
                assert box["x"] + box["width"] <= size["width"] + 1
                assert box["y"] + box["height"] <= size["height"] + 1
                await page.screenshot(
                    path=str(output / screenshot_name(language + "-" + viewport, stage))
                )

            async def finish():
                await close_dialog(
                    page.get_by_role(
                        "button",
                        name=re.compile(
                            "^(Fertigstellen|Schließen)$"
                            if language == "de"
                            else "^(Finish|Close)$"
                        ),
                    ).last
                )

            async def open_options():
                await page.get_by_role(
                    "button",
                    name="Konfigurieren" if language == "de" else "Configure",
                    exact=True,
                ).click()
                await expect(
                    page.get_by_text(options_text["init"]["title"], exact=True)
                ).to_be_visible()

            async def close_flow():
                await close_dialog(
                    page.get_by_role(
                        "button",
                        name="Schließen" if language == "de" else "Close",
                        exact=True,
                    )
                )

            async def close_dialog(button):
                before = await page.evaluate("window.__inateckFlowClosures")
                await button.click()
                # Hidden controls precede the native close event/flow cleanup.
                # Wait for the real lifecycle event before reusing the dialog.
                await page.wait_for_function(
                    "before => window.__inateckFlowClosures > before", arg=before
                )
                await expect(page.get_by_role("dialog")).to_have_count(0)

            await begin_cloud()
            await submit()
            await expect(
                page.get_by_text(
                    translations["config"]["error"]["download_consent"], exact=True
                )
            ).to_be_visible()
            assert origin.counts["app"] == 0
            checked("download_consent_error")
            await close_flow()
            assert not hass.config_entries.async_entries("inateck_wallbox")
            checked("setup_cancelled_without_entry")
            await begin_cloud()
            await (
                page.get_by_role("switch")
                .locator("..")
                .locator("[part=control]")
                .click()
            )
            await expect(page.get_by_role("switch")).to_be_checked()
            await submit()
            await page.locator("input[type=email]").fill(EMAIL)
            await page.locator("input[type=password]").fill("synthetic-wrong-password")
            await submit()
            await expect(
                page.get_by_text(
                    translations["config"]["error"]["invalid_auth"], exact=True
                )
            ).to_be_visible()
            checked("invalid_login_visible")
            await close_flow()
            assert not hass.config_entries.async_entries("inateck_wallbox")
            checked("login_cancelled_without_entry")
            await begin_cloud()
            await page.locator("input[type=email]").fill(EMAIL)
            await page.locator("input[type=password]").fill(PASSWORD)
            await submit()
            await expect(
                page.get_by_text(config_text["origin_device"]["title"], exact=True)
            ).to_be_visible()
            await submit()
            await close_dialog(
                page.get_by_role(
                    "button",
                    name="Überspringen und fertigstellen"
                    if language == "de"
                    else "Skip and finish",
                    exact=True,
                )
            )
            await page.get_by_role("link", name=re.compile("^Inateck Wallbox")).click()
            await expect(
                page.get_by_text("Synthetic charger", exact=True).first
            ).to_be_visible()
            checked("cloud_setup_via_browser")
            await until(
                lambda: (
                    hass.config_entries.async_entries("inateck_wallbox")[
                        0
                    ].runtime_data.cloud.state.accepted
                    > 0
                )
            )
            assert (
                hass.config_entries.async_entries("inateck_wallbox")[
                    0
                ].runtime_data.source.value("power")
                == 2300
            )
            checked("cloud_readings_received")
            options_text = translations["options"]["step"]
            entry = hass.config_entries.async_entries("inateck_wallbox")[0]
            old_identity, old_token = entry.entry_id, entry.data["origin"]["token"]
            await page.get_by_role(
                "button",
                name="Konfigurieren" if language == "de" else "Configure",
                exact=True,
            ).click()
            await page.get_by_text(
                options_text["init"]["menu_options"]["origin_login"], exact=True
            ).click()
            await page.locator("input[type=email]").fill(EMAIL)
            await page.locator("input[type=password]").fill(PASSWORD)
            await submit()
            await expect(
                page.get_by_text(config_text["origin_device"]["title"], exact=True)
            ).to_be_visible()
            await submit()
            await finish()
            assert (
                entry.entry_id == old_identity
                and entry.data["origin"]["token"] != old_token
            )
            checked("options_relogin_preserves_identity")
            device, _mapping, source_task = await local_fixture(hass)
            try:
                await (
                    page.locator("ha-config-entry-row")
                    .get_by_role(
                        "button",
                        name="Menü" if language == "de" else "Menu",
                        exact=True,
                    )
                    .first.click()
                )
                await page.get_by_text(
                    "Neu konfigurieren" if language == "de" else "Reconfigure",
                    exact=True,
                ).click()
                await expect(
                    page.get_by_text(config_text["local"]["title"], exact=True)
                ).to_be_visible()
                await page.get_by_role(
                    "button",
                    name=re.compile(
                        re.escape(config_text["local"]["data"]["source_device_id"])
                    ),
                ).click()
                await page.get_by_text("Synthetic browser source", exact=True).click()
                await submit()
                await expect(
                    page.get_by_text(config_text["entities"]["title"], exact=True)
                ).to_be_visible()
                await submit()
                await expect(
                    page.get_by_text(
                        config_text["attachment_review"]["title"], exact=True
                    )
                ).to_be_visible()
                await page.get_by_text(
                    config_text["attachment_review"]["menu_options"][
                        "confirm_local_attachment"
                    ],
                    exact=True,
                ).click()
                await switch(config_text["confirm_local_attachment"]["data"]["confirm"])
                await submit()
                await finish()
                await until(
                    lambda: (
                        getattr(entry, "runtime_data", None)
                        and entry.runtime_data.source.active_source == "local"
                    )
                )
                assert entry.data["source_device_id"] == device.id
                checked("local_source_attached_via_browser")

                async def source_review(mode):
                    await open_options()
                    await page.get_by_text(
                        options_text["init"]["menu_options"]["data_source"], exact=True
                    ).click()
                    await page.get_by_role(
                        "button",
                        name=re.compile(
                            re.escape(options_text["data_source"]["data"]["data_mode"])
                        ),
                    ).click()
                    await page.get_by_text(
                        translations["selector"]["data_mode"]["options"][mode],
                        exact=True,
                    ).click()
                    await submit()
                    await expect(
                        page.get_by_text(
                            options_text[
                                "source_review_cloud"
                                if mode == "cloud"
                                else "source_review_preferred"
                            ]["title"],
                            exact=True,
                        )
                    ).to_be_visible()

                baseline = deepcopy(dict(entry.options))
                await source_review("cloud")
                await capture("source-review")
                await page.get_by_text(
                    options_text["source_review_cloud"]["menu_options"][
                        "cancel_source_policy"
                    ],
                    exact=True,
                ).click()
                await finish()
                assert (
                    dict(entry.options) == baseline
                    and entry.runtime_data.cloud.status == "disabled"
                )
                checked("source_review_cancel_preserves_settings")
                await source_review("cloud")
                await page.get_by_text(
                    options_text["source_review_cloud"]["menu_options"][
                        "apply_source_policy"
                    ],
                    exact=True,
                ).click()
                await finish()
                await until(lambda: entry.runtime_data.source.active_source == "cloud")
                await source_review("local_preferred")
                await page.get_by_text(
                    options_text["source_review_preferred"]["menu_options"][
                        "apply_source_policy"
                    ],
                    exact=True,
                ).click()
                await finish()
                await until(
                    lambda: (
                        entry.runtime_data.source.active_source == "local"
                        and entry.runtime_data.cloud.status == "disabled"
                    )
                )
                checked("source_policy_applied_via_browser")
                await open_options()
                await capture("setup")
                await page.get_by_text(
                    options_text["init"]["menu_options"]["journal"], exact=True
                ).click()
                await page.get_by_text(
                    options_text["journal"]["menu_options"]["journal_tariff"],
                    exact=True,
                ).click()
                await page.get_by_role(
                    "spinbutton",
                    name=re.compile(
                        re.escape(options_text["journal_tariff"]["data"]["price"])
                    ),
                ).fill("0.30")
                await submit()
                await expect(
                    page.get_by_text(options_text["journal"]["title"], exact=True)
                ).to_be_visible()
                assert Decimal(
                    entry.runtime_data.journal.book.tariffs[0]["price"]
                ) == Decimal("0.3")
                checked("journal_tariff_saved_via_browser")
                await page.get_by_text(
                    options_text["journal"]["menu_options"]["journal_settings"],
                    exact=True,
                ).click()
                settings = options_text["journal_settings"]["data"]
                await switch(settings["enabled"])
                await switch(settings["use_energy"])
                await page.get_by_role(
                    "textbox", name=re.compile(re.escape(settings["currency"]))
                ).fill("EURO")
                await submit()
                await expect(
                    page.get_by_text(
                        translations["options"]["error"]["journal_invalid_settings"],
                        exact=True,
                    )
                ).to_be_visible()
                assert not entry.runtime_data.journal.book.settings["enabled"]
                checked("journal_invalid_settings_visible")
                await page.get_by_role(
                    "textbox", name=re.compile(re.escape(settings["currency"]))
                ).fill("EUR")
                await submit()
                await expect(
                    page.get_by_text(options_text["journal"]["title"], exact=True)
                ).to_be_visible()
                assert (
                    entry.runtime_data.journal.book.settings["enabled"]
                    and entry.runtime_data.journal.book.settings["use_energy"]
                )
                checked("journal_settings_saved_via_browser")
                await close_flow()
                await seed_history(hass, entry)
                await open_options()
                await page.get_by_text(
                    options_text["init"]["menu_options"]["journal"], exact=True
                ).click()
                await expect(
                    page.get_by_text(
                        re.compile(
                            "Abgeschlossene Einträge: 1"
                            if language == "de"
                            else "Completed records: 1"
                        )
                    )
                ).to_be_visible()
                row = entry.runtime_data.journal.book.rows()[0]
                assert Decimal(row["energy_kwh"]) == Decimal("0.04") and Decimal(
                    row["cost"]
                ) == Decimal("0.012")
                checked("journal_history_and_cost_visible")
                await page.get_by_text(
                    options_text["journal"]["menu_options"]["journal_export"],
                    exact=True,
                ).click()
                csv_text = await page.locator("pre code").inner_text()
                rows = list(csv.DictReader(io.StringIO(csv_text)))
                assert len(rows) == 1 and "0.04" in csv_text and "0.012" in csv_text
                assert all(
                    value not in csv_text for value in (EMAIL, PASSWORD, entry.entry_id)
                )
                await capture("journal-csv")
                checked("journal_csv_visible")
                checked("dialog_fits_viewport")
                await close_flow()
            finally:
                source_task.cancel()
                with suppress(asyncio.CancelledError):
                    await source_task
            assert not page_errors
            checked("no_unhandled_browser_errors")
            assert not unexpected, unexpected
            checked("browser_network_confined")
        except BaseException as error:
            with suppress(Exception):
                detail = reviewed_failure(
                    {
                        "completed_checks": sorted(checks),
                        "error": {
                            "TimeoutError": "timeout",
                            "AssertionError": "assertion",
                            "Error": "browser",
                        }.get(type(error).__name__, "other"),
                        "page_errors": len(page_errors),
                        "unexpected_http": "http" in unexpected,
                        "unexpected_websocket": "websocket" in unexpected,
                        **network_errors,
                        "login_page": urlsplit(page.url).path.startswith("/auth/"),
                        "request_failures": request_failures,
                        "page_error_kinds": sorted(set(page_errors)),
                        "rejections": rejections,
                    }
                )
                await asyncio.to_thread(
                    (output / (phase + "-failure.json")).write_text, json.dumps(detail)
                )
                await page.screenshot(
                    path=str(
                        output / screenshot_name(language + "-" + viewport, "failure")
                    )
                )
                print(await page.locator("body").aria_snapshot(), flush=True)
            raise
        finally:
            await context.close()
            await browser.close()
    checks["browser_resources_closed"] = not browser.is_connected()
    return checks
