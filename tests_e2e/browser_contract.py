"""Pure allowlists for synthetic browser cases, routes and published results."""

from urllib.parse import urlsplit

CASES = ("de-desktop", "de-mobile", "en-desktop", "en-mobile")
SCREENSHOTS = ("setup", "source-review", "journal-csv", "failure")
BROWSER_CHECKS = {
    "native_browser_login",
    "locale_rendered",
    "download_consent_error",
    "setup_cancelled_without_entry",
    "invalid_login_visible",
    "login_cancelled_without_entry",
    "cloud_setup_via_browser",
    "cloud_readings_received",
    "options_relogin_preserves_identity",
    "local_source_attached_via_browser",
    "source_review_cancel_preserves_settings",
    "source_policy_applied_via_browser",
    "journal_tariff_saved_via_browser",
    "journal_invalid_settings_visible",
    "journal_settings_saved_via_browser",
    "journal_history_and_cost_visible",
    "journal_csv_visible",
    "dialog_fits_viewport",
    "no_unhandled_browser_errors",
    "browser_network_confined",
    "browser_resources_closed",
}


def screenshot_name(case, stage):
    if case not in CASES or stage not in SCREENSHOTS:
        raise ValueError("Unknown browser screenshot")
    return f"browser-{case}-{stage}.png"


def reviewed_failure(value):
    keys = {
        "completed_checks",
        "error",
        "page_errors",
        "unexpected_http",
        "unexpected_websocket",
        "failed_local_requests",
        "local_http_errors",
        "login_page",
    }
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError("Invalid browser failure diagnostics")
    checks = value["completed_checks"]
    if (
        not isinstance(checks, list)
        or not all(isinstance(item, str) for item in checks)
        or len(checks) != len(set(checks))
        or not set(checks) <= BROWSER_CHECKS
        or value["error"] not in {"timeout", "assertion", "browser", "other"}
        or not all(
            type(value[key]) is bool
            for key in ("unexpected_http", "unexpected_websocket", "login_page")
        )
        or not all(
            type(value[key]) is int and 0 <= value[key] <= 10000
            for key in ("page_errors", "failed_local_requests", "local_http_errors")
        )
    ):
        raise ValueError("Invalid browser failure diagnostics")
    return value


def route_kind(url, base, *, websocket=False):
    """Only the exact temporary HA origin may connect. Brands remain blocked."""
    try:
        parts, local = urlsplit(url), urlsplit(base)
        if parts.username is not None or parts.password is not None:
            return "blocked"
        if websocket:
            return (
                "local"
                if (
                    parts.scheme == "ws"
                    and parts.netloc == local.netloc
                    and parts.path == "/api/websocket"
                    and not parts.query
                    and not parts.fragment
                )
                else "blocked"
            )
        if parts.scheme == "http" and parts.netloc == local.netloc:
            return "local"
        if (
            parts.scheme == "https"
            and parts.hostname == "brands.home-assistant.io"
            and parts.port in (None, 443)
        ):
            return "blocked_asset"
    except ValueError:
        pass
    return "blocked"
