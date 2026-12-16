"""Offline receiver evidence; no HA, radio, cloud, identifiers or device writes."""

import argparse
import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

MAX_SAMPLES = 100_000
MAX_WINDOW_SECONDS = 366 * 86400
MAX_DETAILS = 64
MAX_INPUT_BYTES = 16 * 1024 * 1024


def _number(value: object, *, maximum: float) -> bool:
    return (
        type(value) in (int, float) and 0 <= value <= maximum and math.isfinite(value)
    )


@dataclass(frozen=True)
class ReceiverObservation:
    """A collector snapshot at a relative second, not a sensor change timestamp.

    None means unknown/unavailable. Uptime is seconds; heap measurements must
    use the same internal 8-bit-capable memory pool throughout the input.
    """

    at: float
    health: bool | None = None
    rounds: int | None = None
    uptime: float | None = None
    internal_free: int | None = None
    internal_block: int | None = None

    def __post_init__(self) -> None:
        if not _number(self.at, maximum=MAX_WINDOW_SECONDS):
            raise ValueError("Invalid observation time")
        if self.health is not None and type(self.health) is not bool:
            raise ValueError("Invalid health observation")
        if self.uptime is not None and not _number(self.uptime, maximum=2**53):
            raise ValueError("Invalid uptime observation")
        for value in (self.rounds, self.internal_free, self.internal_block):
            if value is not None and (
                type(value) is not int or not 0 <= value <= 2**53
            ):
                raise ValueError("Invalid counter or memory observation")


def assess_receiver(
    observations: Iterable[ReceiverObservation],
    *,
    end: float,
    timeout: float = 90,
) -> dict:
    """Assess [0, end] conservatively using reported health AND counter growth.

    Repeated identical counters cannot refresh proof. A reset, missing counter
    or long collector gap requires a new baseline followed by fresh growth.
    The first snapshot is a baseline, even if its cached health flag is true.
    This cannot establish the cause of an outage or discover unseen reboots.
    """
    if not _number(end, maximum=MAX_WINDOW_SECONDS) or end == 0:
        raise ValueError("Invalid observation window")
    if not _number(timeout, maximum=3600) or timeout == 0:
        raise ValueError("Invalid evidence timeout")

    totals = dict.fromkeys(("confirmed", "unconfirmed", "unknown"), 0.0)
    segments: list[dict] = []
    segment_count = 0
    last_segment: dict | None = None
    resets: list[dict] = []
    reset_count = uptime_decreases = round_decreases = progress = count = 0
    minimum_free = minimum_block = None
    previous: ReceiverObservation | None = None
    last_uptime = last_rounds = proof_until = None
    status = "unknown"

    def segment(start: float, stop: float, state: str) -> None:
        nonlocal segment_count, last_segment
        if stop <= start:
            return
        totals[state] += stop - start
        if (
            last_segment
            and last_segment["status"] == state
            and last_segment["end"] == start
        ):
            last_segment["end"] = stop
            return
        segment_count += 1
        last_segment = {"start": start, "end": stop, "status": state}
        if len(segments) < MAX_DETAILS:
            segments.append(last_segment)

    def extend(stop: float) -> str:
        if previous is None:
            segment(0, stop, "unknown")
            return "unknown"
        start = previous.at
        coverage_end = min(stop, previous.at + timeout)
        current = status
        if current == "confirmed" and proof_until is not None:
            fresh_end = min(coverage_end, proof_until)
            segment(start, fresh_end, "confirmed")
            start = max(start, fresh_end)
            if coverage_end >= proof_until:
                current = "unconfirmed"
        segment(start, coverage_end, current)
        segment(coverage_end, stop, "unknown")
        return "unknown" if stop >= previous.at + timeout else current

    # One extra input is inspected only to reject truncation; never report a
    # partial window as complete when its event limit was reached.
    for sample in islice(observations, MAX_SAMPLES + 1):
        count += 1
        if count > MAX_SAMPLES:
            raise ValueError("Observation limit exceeded")
        if not isinstance(sample, ReceiverObservation):
            raise TypeError("ReceiverObservation required")
        if sample.at > end or (previous and sample.at <= previous.at):
            raise ValueError("Observations must be ordered within the window")
        status = extend(sample.at)
        gap = previous is None or sample.at - previous.at >= timeout
        uptime_reset = (
            sample.uptime is not None
            and last_uptime is not None
            and sample.uptime < last_uptime
        )
        round_reset = (
            sample.rounds is not None
            and last_rounds is not None
            and sample.rounds < last_rounds
        )
        if uptime_reset or round_reset:
            reset_count += 1
            uptime_decreases += int(uptime_reset)
            round_decreases += int(round_reset)
            if len(resets) < MAX_DETAILS:
                resets.append(
                    {
                        "at": sample.at,
                        "uptime_decreased": uptime_reset,
                        "rounds_decreased": round_reset,
                    }
                )
        valid = sample.health is True and sample.rounds is not None
        prior_valid = (
            previous is not None
            and previous.health is True
            and previous.rounds is not None
        )
        if gap or uptime_reset or round_reset or not valid or not prior_valid:
            proof_until = None
        elif sample.rounds > previous.rounds:
            progress += 1
            proof_until = sample.at + timeout

        if sample.health is False:
            status = "unconfirmed"
        elif not valid:
            status = "unknown"
        elif proof_until is not None:
            status = "confirmed" if sample.at < proof_until else "unconfirmed"
        else:
            status = "unknown"
        if sample.uptime is not None:
            last_uptime = sample.uptime
        if sample.rounds is not None:
            last_rounds = sample.rounds
        if sample.internal_free is not None:
            minimum_free = (
                sample.internal_free
                if minimum_free is None
                else min(minimum_free, sample.internal_free)
            )
        if sample.internal_block is not None:
            minimum_block = (
                sample.internal_block
                if minimum_block is None
                else min(minimum_block, sample.internal_block)
            )
        previous = sample

    current = extend(end)
    # An observation exactly at the end contributes no duration, but is the
    # current evidence (in particular, a last-moment reset cannot stay green).
    if previous is not None and previous.at == end:
        current = status
    tail = (
        end - last_segment["start"]
        if current == "confirmed"
        and last_segment
        and last_segment["status"] == "confirmed"
        else 0
    )
    return {
        "schema_version": 1,
        "window_seconds": end,
        "evidence_timeout_seconds": timeout,
        "observations": count,
        "seconds": totals,
        "confirmed_percent": totals["confirmed"] / end * 100,
        "current": current,
        "continuous_confirmed_tail_seconds": tail,
        "progress_observations": progress,
        "reset_observations": reset_count,
        "uptime_decreases": uptime_decreases,
        "round_counter_decreases": round_decreases,
        "minimum_observed_internal_free_bytes": minimum_free,
        "minimum_observed_internal_block_bytes": minimum_block,
        "segments": segments,
        "segments_total": segment_count,
        "segments_truncated": segment_count > len(segments),
        "resets": resets,
        "resets_truncated": reset_count > len(resets),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Assess an offline receiver observation file; no device access."
    )
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        with args.input.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("Input limit exceeded")
        data = json.loads(raw)
        if type(data) is not dict or set(data) - {"end", "timeout", "observations"}:
            raise ValueError("Invalid input schema")
        if type(data["observations"]) is not list:
            raise ValueError("Invalid observations")
        result = assess_receiver(
            (ReceiverObservation(**row) for row in data["observations"]),
            end=data["end"],
            timeout=data.get("timeout", 90),
        )
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        parser.exit(2, "Invalid receiver observation file.\n")
    print(json.dumps(result, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
