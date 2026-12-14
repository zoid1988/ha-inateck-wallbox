"""Transport-free retry decisions. No clock reads, sleeps, connections or SETs."""
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from enum import Enum
import math


class FailureKind(str, Enum):
    AUTH_REQUIRED = "auth_required"
    ACCESS_DENIED = "access_denied"
    NETWORK = "network"
    RATE_LIMITED = "rate_limited"
    SERVER = "server"
    INVALID_PROFILE = "invalid_profile"
    UNEXPECTED_RESPONSE = "unexpected_response"


class RetryAction(str, Enum):
    RETRY = "retry"
    REAUTHENTICATE = "reauthenticate"
    STOP = "stop"


def _seconds(value, *, positive=False):
    try:
        if type(value) not in (int, float):
            raise ValueError()
        result = float(value)
        if not math.isfinite(result) or result < 0 or positive and result == 0:
            raise ValueError()
        return result
    except (ValueError, OverflowError):
        raise ValueError("Finite nonnegative seconds required") from None


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    base_delay_s: float = 1
    max_delay_s: float = 60
    max_retries: int = 5
    max_server_wait_s: float = 3600

    def __post_init__(self):
        base = _seconds(self.base_delay_s, positive=True)
        maximum = _seconds(self.max_delay_s, positive=True)
        server = _seconds(self.max_server_wait_s, positive=True)
        if maximum < base or server < maximum or type(self.max_retries) is not int or not 0 <= self.max_retries <= 20:
            raise ValueError("Invalid retry policy bounds")


@dataclass(frozen=True, slots=True)
class RetryDecision:
    action: RetryAction
    delay_s: float | None = None
    reason: str = ""


def failure_from_http(status: int) -> FailureKind | None:
    """Classify status for the examined 200-response login/profile endpoints."""
    if type(status) is not int or not 100 <= status <= 599:
        raise ValueError("An HTTP status integer is required")
    if status == 200:
        return None
    if status == 401:
        return FailureKind.AUTH_REQUIRED
    if status == 403:
        return FailureKind.ACCESS_DENIED
    if status == 429:
        return FailureKind.RATE_LIMITED
    if status in (408, 425) or 500 <= status <= 599:
        return FailureKind.SERVER
    return FailureKind.UNEXPECTED_RESPONSE


def retry_after_seconds(header: str | None, *, now: datetime | None = None) -> float | None:
    """Parse delay-seconds or HTTP-date; date form requires supplied aware time."""
    if not isinstance(header, str):
        return None
    value = header.strip()
    if not value or len(value) > 128:
        return None
    if value.isascii() and value.isdecimal():
        try:
            return _seconds(int(value))
        except ValueError:
            return None
    try:
        date = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if date.tzinfo is None or date.utcoffset() is None:
        return None
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("An aware reference datetime is required for HTTP-date")
    return max(0.0, (date - now).total_seconds())


def retry_decision(failure: FailureKind, failure_count: int, *,
                   policy: RetryPolicy = RetryPolicy(), retry_after_s: float | None = None) -> RetryDecision:
    """Count 1..max_retries permits retries; the next failure exhausts the budget.

    Apply only to connection/read recovery, never to replaying charge commands.
    The caller owns counters, scheduling and reset after validated recovery.
    """
    if not isinstance(failure, FailureKind) or not isinstance(policy, RetryPolicy):
        raise ValueError("FailureKind and RetryPolicy required")
    if type(failure_count) is not int or failure_count < 1:
        raise ValueError("A positive failure count is required")
    if failure == FailureKind.AUTH_REQUIRED:
        return RetryDecision(RetryAction.REAUTHENTICATE, reason=failure.value)
    if failure in (FailureKind.ACCESS_DENIED, FailureKind.INVALID_PROFILE, FailureKind.UNEXPECTED_RESPONSE):
        return RetryDecision(RetryAction.STOP, reason=failure.value)
    if failure_count > policy.max_retries:
        return RetryDecision(RetryAction.STOP, reason="retry_budget_exhausted")
    delay = min(policy.max_delay_s, policy.base_delay_s * 2 ** (failure_count - 1))
    if retry_after_s is not None:
        hint = _seconds(retry_after_s)
        if hint > policy.max_server_wait_s:
            return RetryDecision(RetryAction.STOP, reason="server_wait_exceeds_budget")
        delay = max(delay, hint)  # Never shorten a valid server wait to the backoff cap.
    return RetryDecision(RetryAction.RETRY, delay, failure.value)
