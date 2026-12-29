"""Pure allowlists for synthetic browser cases, routes and published results."""

from urllib.parse import urlsplit

CASES = ("de-desktop", "de-mobile", "en-desktop", "en-mobile")
SCREENSHOTS = ("setup", "source-review", "journal-csv", "failure")
REQUEST_FAILURES = {
    "ERR_ABORTED",
    "ERR_FAILED",
    "ERR_EMPTY_RESPONSE",
    "ERR_CONNECTION_RESET",
    "ERR_CONNECTION_REFUSED",
    "ERR_CONNECTION_CLOSED",
    "ERR_TIMED_OUT",
    "ERR_CONTENT_DECODING_FAILED",
    "ERR_INCOMPLETE_CHUNKED_ENCODING",
    "other",
}
RESOURCE_TYPES = {
    "document",
    "script",
    "stylesheet",
    "image",
    "font",
    "xhr",
    "fetch",
    "other",
}
PAGE_ERROR_KINDS = {
    "module_fetch",
    "syntax",
    "reference",
    "property_access",
    "security",
    "other",
    "abort",
    "fetch",
    "object_rejection",
}
REJECTION_CODES = {
    "unknown_error",
    "connection_lost",
    "unknown_flow",
    "not_found",
    "invalid_auth",
    "unauthorized",
    "invalid_format",
    "timeout",
    "not_loaded",
    "unknown_command",
    "not_supported",
    "http_400",
    "http_401",
    "http_403",
    "http_404",
    "http_409",
    "http_500",
    "other",
}


def rejection_code(value):
    code = value.get("code")
    if code == 3:
        return "connection_lost"
    if isinstance(code, str) and code in REJECTION_CODES:
        return code
    status = value.get("status")
    candidate = f"http_{status}" if type(status) is int else "other"
    return candidate if candidate in REJECTION_CODES else "other"


def request_failure(code, resource_type):
    """Reduce engine messages to fixed categories; never retain URLs or text."""
    normalized = str(code).removeprefix("net::")
    return {
        "code": normalized if normalized in REQUEST_FAILURES else "other",
        "resource": resource_type if resource_type in RESOURCE_TYPES else "other",
    }


def page_error_kind(error):
    message = str(error)
    if message == "Object":
        return "object_rejection"
    if "abort" in message.lower():
        return "abort"
    if "Failed to fetch" in message and "module" not in message:
        return "fetch"
    if "dynamically imported module" in message or "module script" in message:
        return "module_fetch"
    if "SyntaxError" in message or "Unexpected token" in message:
        return "syntax"
    if "ReferenceError" in message or "is not defined" in message:
        return "reference"
    if "Cannot read properties" in message or "is not a function" in message:
        return "property_access"
    if "SecurityError" in message or "Access is denied" in message:
        return "security"
    return "other"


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
        "request_failures",
        "page_error_kinds",
        "rejections",
    }
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError("Invalid browser failure diagnostics")
    checks = value["completed_checks"]
    if (
        not isinstance(checks, list)
        or not all(isinstance(item, str) for item in checks)
        or len(checks) != len(set(checks))
        or not set(checks) <= BROWSER_CHECKS
        or not isinstance(value["error"], str)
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
    failures = value["request_failures"]
    kinds = value["page_error_kinds"]
    rejections = value["rejections"]
    if (
        not isinstance(failures, list)
        or len(failures) > 16
        or not all(
            isinstance(item, dict)
            and set(item) == {"code", "resource"}
            and isinstance(item["code"], str)
            and item["code"] in REQUEST_FAILURES
            and isinstance(item["resource"], str)
            and item["resource"] in RESOURCE_TYPES
            for item in failures
        )
        or not isinstance(kinds, list)
        or len(kinds) > len(PAGE_ERROR_KINDS)
        or not all(isinstance(item, str) and item in PAGE_ERROR_KINDS for item in kinds)
        or len(kinds) != len(set(kinds))
        or not isinstance(rejections, list)
        or len(rejections) > 8
        or not all(
            isinstance(item, dict)
            and set(item) == {"code", "after"}
            and isinstance(item["code"], str)
            and item["code"] in REJECTION_CODES
            and isinstance(item["after"], str)
            and item["after"] in BROWSER_CHECKS | {"startup"}
            for item in rejections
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
