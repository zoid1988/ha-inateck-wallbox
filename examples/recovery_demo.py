"""Synthetic profile/recovery walkthrough. No credentials, account or device I/O."""
import json

from inateck_wallbox.freshness import FreshnessTracker, Observation
from inateck_wallbox.profile import parse_mqtt_profile
from inateck_wallbox.recovery import FailureKind, RetryPolicy, retry_decision


def main():
    profile = parse_mqtt_profile({"data": {"mqtt_credentials": {
        "broker": "mqtts://broker.example.test", "port": 8883,
        "username": "synthetic-account", "password": "synthetic-password"}}})
    policy = RetryPolicy(max_retries=3)
    retry = [retry_decision(FailureKind.NETWORK, n, policy=policy) for n in range(1, 5)]
    tracker = FreshnessTracker()
    first = tracker.on_connected()
    tracker.mark_seen(Observation.WORK_STATE, 10, generation=first)
    before = tracker.is_fresh(Observation.WORK_STATE, now=12, ttl_s=5)
    tracker.on_disconnected()
    tracker.on_connected()
    late_accepted = tracker.mark_seen(Observation.WORK_STATE, 13, generation=first)
    print(json.dumps({
        "profile_repr": repr(profile),
        "retry_delays_s": [item.delay_s for item in retry],
        "after_budget": retry[-1].action.value,
        "expired_session": retry_decision(FailureKind.AUTH_REQUIRED, 1).action.value,
        "fresh_before_disconnect": before,
        "old_callback_accepted": late_accepted,
        "fresh_after_reconnect": tracker.is_fresh(Observation.WORK_STATE, now=14, ttl_s=5),
    }, indent=2))


if __name__ == "__main__":
    main()
