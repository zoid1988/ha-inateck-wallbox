"""Bounded credential handoff; no account requests, device I/O or secret repr."""

import re

from .codec import KeyRing

ACTION = "inateck_receiver_provision_v1"
ARGUMENTS = {"operation", "request_id", "target_mac", "material"}


class ReceiverSetupError(Exception):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def normalize_mac(value):
    if not isinstance(value, str):
        raise ReceiverSetupError("receiver_identity")
    if not re.fullmatch(
        r"(?:[0-9a-fA-F]{12}|(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})", value
    ):
        raise ReceiverSetupError("receiver_identity")
    result = value.replace(":", "").lower()
    if not re.fullmatch(r"[0-9a-f]{12}", result) or result in {"0" * 12, "f" * 12}:
        raise ReceiverSetupError("receiver_identity")
    return result


def network_material(keys):
    if not isinstance(keys, KeyRing):
        raise ReceiverSetupError("receiver_material")
    slots = keys.export_network_material()
    if not 1 <= len(slots) <= 8:
        raise ReceiverSetupError("receiver_material")
    return "".join(
        f"{slot:02x}" + value.key.hex() + value.iv.hex()
        for slot, value in sorted(slots.items())
    )


def validate_reply(response, transaction, target, operation):
    """Correlated structured response, never trust peer exception/error text."""
    if (
        not isinstance(response, dict)
        or set(response)
        != {"schema", "request_id", "target_mac", "result", "configured"}
        or type(response.get("schema")) is not int
        or response["schema"] != 1
        or response["request_id"] != transaction
        or response["target_mac"] != target
        or type(response["configured"]) is not bool
        or not isinstance(response["result"], str)
    ):
        raise ReceiverSetupError("receiver_response")
    # An identified but unhealthy store may be repaired by the already confirmed
    # install/erase operation. This never counts as a successful write response.
    if operation == "inspect" and response["result"] == "storage_error":
        return response["configured"]
    expected = {"inspect": "inspected", "install": "stored", "erase": "erased"}
    if response["result"] != expected[operation]:
        reason = {
            "target_mismatch": "receiver_identity",
            "busy": "receiver_busy",
            "storage_error": "receiver_storage",
            "invalid_material": "receiver_material",
        }.get(response["result"], "receiver_response")
        raise ReceiverSetupError(reason)
    if operation in {"install", "erase"} and response["configured"] != (
        operation == "install"
    ):
        raise ReceiverSetupError("receiver_response")
    return response["configured"]
