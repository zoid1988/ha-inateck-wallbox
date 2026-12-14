"""Connection-generation-aware timestamps, with no transport or cached values."""
from enum import Enum

from .recovery import _seconds


class Observation(str, Enum):
    WORK_STATE = "work_state"
    CURRENT_LIMIT = "current_limit"
    ALARMS = "alarms"
    MEASUREMENTS = "measurements"


def observation_is_fresh(seen_at: float | None, *, now: float, ttl_s: float) -> bool:
    ttl = _seconds(ttl_s, positive=True)
    try:
        seen, current = _seconds(seen_at), _seconds(now)
    except ValueError:
        return False
    return 0 <= current - seen <= ttl


class FreshnessTracker:
    """Reconnection invalidates all observations; old callbacks cannot refresh them.

    Supply process-local monotonic timestamps only for newly validated data.
    Generations do not prove freshness of retained MQTT or cached HA values.
    """
    def __init__(self):
        self._generation = 0
        self._connected = False
        self._seen: dict[Observation, float] = {}

    def on_connected(self) -> int:
        self._generation += 1
        self._connected = True
        self._seen.clear()
        return self._generation

    def on_disconnected(self) -> None:
        self._connected = False
        self._seen.clear()

    def mark_seen(self, observation: Observation, received_at: float, *, generation: int) -> bool:
        if not isinstance(observation, Observation):
            raise ValueError("Observation required")
        if not self._connected or type(generation) is not int or generation != self._generation:
            return False
        try:
            stamp = _seconds(received_at)
        except ValueError:
            return False
        if observation in self._seen and stamp < self._seen[observation]:
            return False
        self._seen[observation] = stamp
        return True

    def is_fresh(self, observation: Observation, *, now: float, ttl_s: float) -> bool:
        if not isinstance(observation, Observation):
            raise ValueError("Observation required")
        return observation_is_fresh(self._seen.get(observation) if self._connected else None,
                                    now=now, ttl_s=ttl_s)
