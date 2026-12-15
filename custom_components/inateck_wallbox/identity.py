"""Stable private wallbox binding independent of account-session removal."""

import hashlib

from .const import CONF_IDENTITY


def origin_identity(auth_id):
    return "origin_" + hashlib.sha256(auth_id.encode()).hexdigest()


def same_wallbox(data, device):
    link = data.get("origin", {})
    return (
        data.get(CONF_IDENTITY) == origin_identity(device.auth_id)
        or link.get("auth_id") == device.auth_id
        or bool(
            link.get("mac_address")
            and device.mac_address
            and link["mac_address"].casefold() == device.mac_address.casefold()
        )
    )
