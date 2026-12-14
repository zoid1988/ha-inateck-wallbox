from datetime import datetime, timezone

import pytest

from inateck_wallbox.recovery import (FailureKind, RetryAction, RetryPolicy,
    failure_from_http, retry_after_seconds, retry_decision)


@pytest.mark.parametrize("status,expected", [
    (200, None), (401, FailureKind.AUTH_REQUIRED), (403, FailureKind.ACCESS_DENIED),
    (429, FailureKind.RATE_LIMITED), (408, FailureKind.SERVER), (503, FailureKind.SERVER),
    (500, FailureKind.SERVER), (302, FailureKind.UNEXPECTED_RESPONSE),
    (404, FailureKind.UNEXPECTED_RESPONSE), (201, FailureKind.UNEXPECTED_RESPONSE),
])
def test_http_outcomes(status, expected):
    assert failure_from_http(status) == expected


@pytest.mark.parametrize("status", [True, None, "200", 200.0, 0, 600])
def test_invalid_http_status(status):
    with pytest.raises(ValueError):
        failure_from_http(status)


def test_bounded_exponential_backoff_then_stop():
    policy = RetryPolicy(base_delay_s=2, max_delay_s=10, max_retries=5)
    results = [retry_decision(FailureKind.NETWORK, n, policy=policy) for n in range(1, 7)]
    assert [r.delay_s for r in results] == [2, 4, 8, 10, 10, None]
    assert results[-1].action == RetryAction.STOP
    assert results[-1].reason == "retry_budget_exhausted"
    assert retry_decision(FailureKind.NETWORK, 10**100).action == RetryAction.STOP


@pytest.mark.parametrize("failure,expected", [
    (FailureKind.AUTH_REQUIRED, RetryAction.REAUTHENTICATE),
    (FailureKind.ACCESS_DENIED, RetryAction.STOP),
    (FailureKind.INVALID_PROFILE, RetryAction.STOP),
    (FailureKind.UNEXPECTED_RESPONSE, RetryAction.STOP),
])
def test_nontransient_errors_never_loop(failure, expected):
    decision = retry_decision(failure, 1)
    assert decision.action == expected and decision.delay_s is None


def test_server_wait_is_never_shortened_to_local_backoff_cap():
    decision = retry_decision(FailureKind.RATE_LIMITED, 1, retry_after_s=120)
    assert decision.action == RetryAction.RETRY and decision.delay_s == 120
    decision = retry_decision(FailureKind.RATE_LIMITED, 1, retry_after_s=3601)
    assert decision.action == RetryAction.STOP and decision.delay_s is None
    assert decision.reason == "server_wait_exceeds_budget"
    assert retry_decision(FailureKind.RATE_LIMITED, 1, retry_after_s=0).delay_s == 1


def test_retry_after_seconds_and_http_date_with_injected_clock():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert retry_after_seconds("120") == 120
    assert retry_after_seconds("Thu, 01 Jan 2026 12:02:00 GMT", now=now) == 120
    assert retry_after_seconds("Thu, 01 Jan 2026 11:59:00 GMT", now=now) == 0
    with pytest.raises(ValueError):
        retry_after_seconds("Thu, 01 Jan 2026 12:02:00 GMT")


@pytest.mark.parametrize("value", [None, "", "bad header", "1.5", "-1", "inf", "١٢", "1"*129])
def test_bad_retry_after_is_not_echoed_or_used(value):
    assert retry_after_seconds(value) is None


@pytest.mark.parametrize("settings", [{"base_delay_s": 0}, {"base_delay_s": True},
    {"max_delay_s": .5}, {"max_retries": -1}, {"max_retries": True}, {"max_retries": 21},
    {"max_server_wait_s": 30}, {"max_delay_s": float('inf')}, {"base_delay_s": float('nan')}])
def test_invalid_policies(settings):
    with pytest.raises(ValueError):
        RetryPolicy(**settings)


def test_zero_retry_budget_disables_automatic_recovery():
    assert retry_decision(FailureKind.NETWORK, 1, policy=RetryPolicy(max_retries=0)).action == RetryAction.STOP


@pytest.mark.parametrize("value", [True, 0, -1, "1", None])
def test_invalid_failure_counter(value):
    with pytest.raises(ValueError):
        retry_decision(FailureKind.NETWORK, value)


@pytest.mark.parametrize("hint", [True, -1, float('nan'), float('inf'), "secret"])
def test_invalid_server_delay(hint):
    with pytest.raises(ValueError):
        retry_decision(FailureKind.NETWORK, 1, retry_after_s=hint)
