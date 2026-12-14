import pytest

from inateck_wallbox.freshness import FreshnessTracker, Observation, observation_is_fresh


def test_disconnect_reconnect_and_late_callback_from_old_generation():
    tracker = FreshnessTracker()
    assert not tracker.is_fresh(Observation.WORK_STATE, now=10, ttl_s=5)
    first = tracker.on_connected()
    assert not tracker.is_fresh(Observation.WORK_STATE, now=10, ttl_s=5)
    assert tracker.mark_seen(Observation.WORK_STATE, 10, generation=first)
    assert tracker.is_fresh(Observation.WORK_STATE, now=14, ttl_s=5)
    assert not tracker.is_fresh(Observation.WORK_STATE, now=16, ttl_s=5)
    tracker.on_disconnected()
    assert not tracker.is_fresh(Observation.WORK_STATE, now=14, ttl_s=5)
    assert not tracker.mark_seen(Observation.WORK_STATE, 14, generation=first)
    second = tracker.on_connected()
    assert second != first
    assert not tracker.mark_seen(Observation.WORK_STATE, 15, generation=first)
    assert not tracker.is_fresh(Observation.WORK_STATE, now=16, ttl_s=5)
    assert tracker.mark_seen(Observation.WORK_STATE, 16, generation=second)
    assert tracker.is_fresh(Observation.WORK_STATE, now=17, ttl_s=5)


def test_observations_are_independent_and_backwards_update_is_rejected():
    tracker = FreshnessTracker()
    generation = tracker.on_connected()
    tracker.mark_seen(Observation.WORK_STATE, 10, generation=generation)
    assert not tracker.is_fresh(Observation.MEASUREMENTS, now=11, ttl_s=5)
    assert not tracker.mark_seen(Observation.WORK_STATE, 8, generation=generation)
    assert tracker.is_fresh(Observation.WORK_STATE, now=15, ttl_s=5)
    assert not tracker.mark_seen(Observation.WORK_STATE, 14, generation=True)


@pytest.mark.parametrize("stamp", [None, True, -1, float('nan'), float('inf'), "cached"])
def test_invalid_timestamps_never_become_live(stamp):
    assert not observation_is_fresh(stamp, now=10, ttl_s=5)


def test_future_timestamp_clock_regression_and_boundary():
    assert not observation_is_fresh(11, now=10, ttl_s=5)
    assert not observation_is_fresh(1, now=float('nan'), ttl_s=5)
    assert observation_is_fresh(0, now=5, ttl_s=5)
    assert not observation_is_fresh(0, now=5.01, ttl_s=5)


@pytest.mark.parametrize("ttl", [True, 0, -1, None, float('inf')])
def test_invalid_freshness_window(ttl):
    with pytest.raises(ValueError):
        observation_is_fresh(None, now=10, ttl_s=ttl)
