"""Synthetic correlated cloud reads: no broker, account or charger required."""

import pytest

from inateck_wallbox.cloud_read import READ_TAGS, CloudReadState
from inateck_wallbox.codec import KeyMaterial, KeyRing, decode_packet, encode_packet

KEYS = KeyRing({16: KeyMaterial(bytes(range(16)), bytes(range(16, 32)))})


def response(
    seq=70,
    *,
    work=0,
    measure_work=None,
    power=0,
    layout=14,
    nonce=123,
    tail=b"",
    command=0x53,
    result=0,
):
    prefix = work if measure_work is None else measure_work
    measure = (
        bytes([prefix | (0x80 if layout == 22 else 0)])
        + (300).to_bytes(3, "big")
        + power.to_bytes(2, "big")
    )
    if layout == 14:
        measure += (
            (2300).to_bytes(2, "big")
            + (0).to_bytes(2, "big")
            + (100).to_bytes(4, "big")
        )
    else:
        measure += (
            (2300).to_bytes(2, "big") * 3
            + (0).to_bytes(2, "big")
            + b"\0" * 4
            + (100).to_bytes(4, "big")
        )
    tags = (
        b"\xc3\x00"
        + bytes([work])
        + b"\xc3\x02"
        + bytes([layout])
        + measure
        + b"\xc2\x0a"
        + (1300).to_bytes(2, "big")
        + b"\x2a\x17"
        + tail
    )
    return encode_packet(
        command,
        bytes([result]) + tags if command == 0x53 else tags,
        sequence=seq,
        nonce=nonce,
        keys=KEYS,
    )


def state():
    s = CloudReadState()
    g = s.begin(KEYS)
    s.request(70, 1, now=100)
    return s, g


@pytest.mark.parametrize("layout", [14, 22])
def test_fresh_correlated_device_reply(layout):
    s, g = state()
    assert not s.available("power", now=101)
    assert s.accept(response(layout=layout), retained=False, now=101, generation=g)
    assert (
        s.value("power") == 0
        and s.value("current_limit") == 13
        and s.value("status") == "unplugged"
    )
    assert s.value("session_energy") == 0.1 and s.value("temperature") == 23
    assert s.available("power", now=191) and not s.available("power", now=191.001)
    assert s.accepted == 1
    assert "total_energy" not in s._values


@pytest.mark.parametrize("seq", [64, 70, 223])
def test_request_can_only_encode_fixed_read(seq):
    s = CloudReadState()
    s.begin(KEYS)
    p = decode_packet(s.request(seq, 100, now=10), KEYS)
    assert p.command == 0x52 and p.payload == READ_TAGS and p.sequence == seq
    assert b"\xc2\x0f" not in p.payload


@pytest.mark.parametrize("seq", [63, 224, -1, True, "70"])
def test_other_transport_sequences_rejected(seq):
    s = CloudReadState()
    s.begin(KEYS)
    with pytest.raises(ValueError):
        s.request(seq, 1, now=10)


@pytest.mark.parametrize(
    "kind",
    [
        "retained",
        "wrong_sequence",
        "old_generation",
        "timeout",
        "bad_crc",
        "ack",
        "notification",
        "result_error",
        "unknown_tail",
        "contradiction",
    ],
)
def test_invalid_or_unrelated_reply_does_not_make_values_live(kind):
    s, g = state()
    frame = response()
    now = 101
    retained = False
    if kind == "retained":
        retained = True
    elif kind == "wrong_sequence":
        frame = response(seq=71)
    elif kind == "old_generation":
        g -= 1
    elif kind == "timeout":
        now = 113
    elif kind == "bad_crc":
        frame = frame[:-1] + bytes([frame[-1] ^ 1])
    elif kind == "ack":
        frame = response(command=0x51)
    elif kind == "notification":
        frame = response(command=0x56)
    elif kind == "result_error":
        frame = response(result=1)
    elif kind == "unknown_tail":
        frame = response(tail=b"\x01\x00")
    elif kind == "contradiction":
        frame = response(work=4, measure_work=5)
    assert not s.accept(frame, retained=retained, now=now, generation=g)
    assert not s.available("power", now=now) and s.accepted == 0


def test_duplicates_and_reconnect_cannot_refresh_old_data():
    s, g = state()
    frame = response()
    assert s.accept(frame, retained=False, now=101, generation=g)
    assert not s.accept(frame, retained=False, now=150, generation=g)
    assert not s.available("power", now=192)
    s.disconnect()
    g2 = s.begin(KEYS)
    assert g2 != g and not s.available("power", now=102)
    s.request(70, 2, now=103)
    assert not s.accept(frame, retained=False, now=104, generation=g)


def test_pending_request_must_expire_before_new_request():
    s, g = state()
    with pytest.raises(ValueError):
        s.request(71, 2, now=101)
    s.request(71, 2, now=113)
    assert not s.accept(response(), retained=False, now=114, generation=g)
    assert s.accept(response(seq=71), retained=False, now=115, generation=g)


@pytest.mark.parametrize("power", [25001, 65535])
def test_implausible_power_does_not_replace_trusted_values(power):
    s, g = state()
    assert s.accept(response(), retained=False, now=101, generation=g)
    s.request(71, 2, now=120)
    assert not s.accept(
        response(seq=71, power=power), retained=False, now=121, generation=g
    )
    assert s.value("power") == 0 and not s.available("power", now=192)
