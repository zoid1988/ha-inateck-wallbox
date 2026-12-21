"""Prepare a logical energy-checkpoint candidate; no NVS, firmware or device I/O."""

import argparse
import json
import os
import re
from pathlib import Path

MAX_INPUT_BYTES = 4096
MAGIC = 0x494E415445434B31
UINT32_MAX = (1 << 32) - 1
WORD = re.compile(r"[0-9a-fA-F]{16}\Z")


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated checkpoint field")
        result[key] = value
    return result


def prepare_energy_checkpoint(legacy_words: object) -> dict:
    """Preserve five exact words and always retain a historical-quality warning.

    The logical source is version, observed total Wh, trusted raw Wh, duration
    seconds and epoch/uncertain-jump flags. A HA kWh float is not a checkpoint.
    This validates structure, not authenticity, source identity or meter accuracy.
    """
    if type(legacy_words) is not list or len(legacy_words) != 5:
        raise ValueError("Five checkpoint words required")
    if any(
        not isinstance(word, str) or not WORD.fullmatch(word) for word in legacy_words
    ):
        raise ValueError("Invalid checkpoint word")
    words = [int(word, 16) for word in legacy_words]
    if words[0] != MAGIC:
        raise ValueError("Unsupported or uninitialized checkpoint")
    if words[2] > UINT32_MAX or words[3] > UINT32_MAX:
        raise ValueError("Invalid raw counter or duration width")
    return {
        "schema_version": 1,
        "purpose": "logical_checkpoint_review_only",
        "target_format": "receiver_energy_record_v1",
        "words": [f"{word:016x}" for word in words],
        "history_incomplete": 1,
        "reserved": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare an offline energy-checkpoint candidate; never write a device."
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if not args.input.is_file():
            raise ValueError("Regular checkpoint input file required")
        with args.input.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("Checkpoint file limit exceeded")
        source = json.loads(raw, object_pairs_hook=_unique_fields)
        if (
            type(source) is not dict
            or set(source) != {"schema_version", "legacy_words"}
            or type(source["schema_version"]) is not int
            or source["schema_version"] != 1
        ):
            raise ValueError("Invalid checkpoint input schema")
        candidate = prepare_energy_checkpoint(source["legacy_words"])
        encoded = json.dumps(candidate, allow_nan=False, indent=2) + "\n"
        if args.output is None:
            print(encoded, end="")
        else:
            # Never overwrite the source or a previously reviewed candidate.
            fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write(encoded)
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        parser.exit(2, "Invalid checkpoint input or unavailable new output file.\n")


if __name__ == "__main__":
    main()
