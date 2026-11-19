"""The Bluetooth framing shared by the phone (Radio.kt) and the laptop bridge (ble_bridge.py)."""

import base64
import json
import os
import random

from phantom_node.ble_bridge import Reassembler, chunks, payload


def roundtrip(data: bytes, mtu: int, shuffle: bool = False) -> bytes:
    parts = chunks(0x1234, data, payload(mtu))
    if shuffle:
        random.Random(7).shuffle(parts)
    r = Reassembler()
    done = None
    for p in parts:
        assert len(p) <= min(mtu - 3, 512), "a packet never exceeds the link's attribute size"
        done = r.add(p) or done
    assert done is not None and done[0] == 0x1234
    return done[1]


def photo_message() -> bytes:
    """A photo question as the phone sends it: about 90 KB of base64 inside a JSON body inside a request."""
    body = json.dumps({"client": "app-test", "q": "What does this sign say?",
                       "image": base64.b64encode(os.urandom(67_000)).decode()})
    return json.dumps({"m": "POST", "p": "/v1/guest/ask", "b": body}).encode()


def test_small_messages_keep_the_short_header():
    parts = chunks(7, b"x" * 1000, payload(517))
    assert len(parts) == 2 and parts[0][:4] == bytes([0, 7, 0, 2])


def test_a_photo_crosses_a_full_size_link():
    msg = photo_message()
    assert roundtrip(msg, 517) == msg
    assert len(chunks(1, msg, payload(517))) <= 255      # ~180 packets: the short form


def test_a_photo_crosses_the_smallest_link_in_any_order():
    msg = photo_message()
    parts = chunks(1, msg, payload(23))                 # 20-byte packets: thousands of them
    assert len(parts) > 255 and parts[0][2:4] == bytes([0, 0])  # the long form
    assert roundtrip(msg, 23, shuffle=True) == msg


def test_an_old_receiver_ignores_long_form_packets():
    long_packet = chunks(1, b"y" * 20_000, payload(23))[0]
    msg_id, index, count = long_packet[0] << 8 | long_packet[1], long_packet[2], long_packet[3]
    assert count == 0 and index == 0   # the old code returns None for count 0: never misread as data
