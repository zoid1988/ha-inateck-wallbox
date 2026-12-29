"""Browser runner/privacy boundary checks; no browser, network or HA is started."""

import hashlib
import importlib.util
import json
import signal
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def tool(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "tools"))
    monkeypatch.syspath_prepend(str(root / "tests_e2e"))
    spec = importlib.util.spec_from_file_location(
        "browser_tool", root / "tools/check_ha_browser.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def contract(tool):
    import browser_contract

    return browser_contract


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:1234/", "http://127.0.0.1:1234/auth/authorize?x=1"]
)
def test_only_exact_http_origin_can_connect(contract, url):
    assert contract.route_kind(url, "http://127.0.0.1:1234") == "local"


@pytest.mark.parametrize(
    "url",
    [
        "https://outside.example.test/",
        "http://127.0.0.1:1235/",
        "http://127.0.0.1.outside.example.test:1234/",
        "http://synthetic-user@127.0.0.1:1234/",
        "file:///synthetic/private",
        "https://[invalid/",
    ],
)
def test_external_and_aliased_http_routes_cannot_connect(contract, url):
    assert contract.route_kind(url, "http://127.0.0.1:1234") == "blocked"


def test_optional_brand_asset_is_classified_as_blocked_not_allowed(contract):
    assert (
        contract.route_kind(
            "https://brands.home-assistant.io/inateck_wallbox/icon.png",
            "http://127.0.0.1:1234",
        )
        == "blocked_asset"
    )
    assert (
        contract.route_kind(
            "https://brands.home-assistant.io:444/icon.png", "http://127.0.0.1:1234"
        )
        == "blocked"
    )


@pytest.mark.parametrize(
    "url,allowed",
    [
        ("ws://127.0.0.1:1234/api/websocket", True),
        ("ws://127.0.0.1:1235/api/websocket", False),
        ("wss://outside.example.test/api/websocket", False),
        ("ws://127.0.0.1:1234/other", False),
        ("ws://127.0.0.1:1234/api/websocket?token=synthetic", False),
    ],
)
def test_websocket_cannot_escape_native_ha_endpoint(contract, url, allowed):
    assert (
        contract.route_kind(url, "http://127.0.0.1:1234", websocket=True) == "local"
    ) is allowed


@pytest.mark.parametrize(
    "case,stage",
    [
        ("../outside", "setup"),
        ("de-desktop", "../../outside"),
        ("de-desktop", "tokens"),
        ("unknown", "failure"),
    ],
)
def test_artifact_names_cannot_carry_paths_or_private_payloads(contract, case, stage):
    with pytest.raises(ValueError, match="Unknown browser screenshot"):
        contract.screenshot_name(case, stage)


def test_all_screenshot_names_are_distinct_fixed_pngs(contract):
    names = {
        contract.screenshot_name(case, stage)
        for case in contract.CASES
        for stage in contract.SCREENSHOTS
    }
    assert len(names) == 16 and all(
        name.endswith(".png") and "/" not in name for name in names
    )


def test_failure_diagnostics_allow_only_fixed_bounded_evidence(contract):
    value = {
        "completed_checks": ["native_browser_login"],
        "error": "timeout",
        "page_errors": 0,
        "unexpected_http": False,
        "unexpected_websocket": False,
        "failed_local_requests": 1,
        "local_http_errors": 0,
        "login_page": True,
        "request_failures": [],
        "page_error_kinds": [],
        "rejections": [],
    }
    assert contract.reviewed_failure(value) == value
    with pytest.raises(ValueError):
        contract.reviewed_failure({**value, "token": "synthetic-private"})


def test_failure_diagnostics_reject_private_errors_and_unknown_checks(contract):
    value = {
        "completed_checks": [],
        "error": "synthetic-private-error",
        "page_errors": 0,
        "unexpected_http": False,
        "unexpected_websocket": False,
        "failed_local_requests": 0,
        "local_http_errors": 0,
        "login_page": False,
        "request_failures": [],
        "page_error_kinds": [],
        "rejections": [],
    }
    with pytest.raises(ValueError):
        contract.reviewed_failure(value)
    with pytest.raises(ValueError):
        contract.reviewed_failure(
            {**value, "error": "timeout", "completed_checks": ["synthetic-private"]}
        )
    for invalid in (
        {"error": []},
        {"page_error_kinds": ["synthetic-private"]},
        {"rejections": [{"code": "synthetic-private", "after": "startup"}]},
        {"request_failures": [{"code": "synthetic-private", "resource": "fetch"}]},
        {
            "request_failures": [
                {"code": "ERR_FAILED", "resource": "fetch", "url": "synthetic-private"}
            ]
        },
    ):
        with pytest.raises(ValueError):
            contract.reviewed_failure({**value, "error": "timeout", **invalid})


def test_engine_diagnostics_reduce_messages_to_fixed_categories(contract):
    assert contract.request_failure("net::ERR_CONTENT_DECODING_FAILED", "script") == {
        "code": "ERR_CONTENT_DECODING_FAILED",
        "resource": "script",
    }
    assert contract.request_failure("synthetic-private", "synthetic-private") == {
        "code": "other",
        "resource": "other",
    }
    assert (
        contract.page_error_kind(
            "Failed to fetch dynamically imported module: synthetic-private"
        )
        == "module_fetch"
    )
    assert contract.page_error_kind("synthetic-private") == "other"
    assert contract.rejection_code({"code": 3}) == "connection_lost"
    assert (
        contract.rejection_code({"code": "synthetic-private", "status": 404})
        == "http_404"
    )
    assert contract.rejection_code({"code": "synthetic-private"}) == "other"


def test_native_error_sites_expose_code_fingerprints_not_paths_or_messages(tool):
    diagnostic = tool.native_failure_sites(
        "synthetic-private\nError handling message: Unknown error\n"
        "Traceback (most recent call last):\n"
        '  File "/synthetic/private/site-packages/homeassistant/core.py", line 123, in example\n'
        "AttributeError: synthetic-private\n"
        "2026-12-29 12:00:00 next log with synthetic-private\n"
    )
    assert diagnostic == {
        "native_error_classes": ["AttributeError"],
        "native_code_sites": [
            {
                "code_sha256": hashlib.sha256(b"homeassistant/core.py").hexdigest(),
                "line": 123,
            }
        ],
    }
    assert "synthetic-private" not in json.dumps(diagnostic)
    assert tool.native_failure_sites("synthetic-private") == {
        "native_error_classes": [],
        "native_code_sites": [],
    }


def test_timeout_kills_entire_browser_process_group_before_return(tool):
    calls = []

    class Process:
        pid = 123456

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def wait(self, timeout=None):
            calls.append(("wait", timeout))
            if timeout:
                raise subprocess.TimeoutExpired("synthetic-browser-worker", timeout)
            return -9

    with (
        patch.object(tool.subprocess, "Popen", return_value=Process()) as spawn,
        patch.object(
            tool.os, "killpg", side_effect=lambda pid, sig: calls.append((pid, sig))
        ),
        pytest.raises(subprocess.TimeoutExpired),
    ):
        tool.run_worker(["unused"], Path("/synthetic"), {}, None)
    assert spawn.call_args.kwargs["start_new_session"] is True
    assert calls == [("wait", 300), (123456, signal.SIGKILL), ("wait", None)]


def test_failed_case_cleans_private_root_and_publishes_only_fixed_summary(
    tool, tmp_path, monkeypatch
):
    roots = []
    output = tmp_path / "artifacts"
    output.mkdir()
    (output / "report.json").write_text(
        '{"status":"passed","token":"synthetic-private-old"}'
    )
    (output / "browser-de-desktop-setup.png").write_bytes(b"old")
    monkeypatch.setenv("ORIGIN_SYNTHETIC_TEST_SECRET", "must-not-inherit")

    def install(_archive, config):
        roots.append(config.parent)
        return {"version": "0.1.0-alpha.test", "sha256": "0" * 64}

    def fail(_arguments, work, environment, _log):
        assert environment["HOME"] == str(work)
        assert environment["INATECK_BROWSER_OUTPUT"] == str(output)
        assert "ORIGIN_SYNTHETIC_TEST_SECRET" not in environment
        raise OSError("synthetic-private-detail")

    with (
        patch.object(tool, "install_archive", install),
        patch.object(tool, "run_worker", fail),
        pytest.raises(tool.BrowserLabFailure) as error,
    ):
        tool.run_browser_lab(
            Path("unused.zip"), "unused-python", output, ["de-desktop"]
        )
    report = json.loads((output / "report.json").read_text())
    assert report["status"] == "failed" and report["failed_case"] == "de-desktop"
    assert (
        not roots[0].exists() and not (output / "browser-de-desktop-setup.png").exists()
    )
    assert "synthetic-private" not in str(error.value) + json.dumps(report)


@pytest.mark.parametrize("cases", [[], ["de-desktop", "de-desktop"], ["../outside"]])
def test_empty_duplicate_or_unknown_cases_never_launch(tool, tmp_path, cases):
    with patch.object(tool, "run_worker") as run, pytest.raises(ValueError):
        tool.run_browser_lab(Path("unused.zip"), "unused", tmp_path, cases)
    run.assert_not_called()
