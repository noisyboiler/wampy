# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.

import json
import struct

import pytest

from wampy.transports.websocket.connection import WebSocket


def server_text_frame(payload):
    """ An unmasked, single-frame Text message, as a server sends it. """
    length = len(payload)
    if length < 126:
        header = struct.pack('!BB', 0x81, length)
    elif length < (1 << 16):
        header = struct.pack('!BBH', 0x81, 126, length)
    else:
        header = struct.pack('!BBQ', 0x81, 127, length)
    return header + payload


class FakeSocket(object):
    """ Serves ``data`` in reads of at most the requested size. """

    def __init__(self, data):
        self.data = data
        self.position = 0

    def recv(self, bufsize):
        chunk = self.data[self.position:self.position + bufsize]
        self.position += len(chunk)
        return chunk


def make_websocket(data):
    websocket = WebSocket(server_url='ws://localhost:8080')
    websocket.socket = FakeSocket(data)
    return websocket


@pytest.mark.parametrize('size', [
    125,      # largest 7-bit length
    126,      # smallest 16-bit extended length
    1000,
    32767,    # largest length that fits a *signed* 16-bit int
    32768,    # regression: used to be parsed as a negative length
    50000,
    65535,    # largest 16-bit extended length
    65536,    # smallest 64-bit extended length
    70000,
])
def test_receive_text_frame_of_any_length(size):
    message = [50, 1, {}, ['a' * (size - 20)]]
    payload = json.dumps(message).encode('utf-8')
    payload += b' ' * (size - len(payload))  # pad to exactly ``size``
    assert len(payload) == size

    websocket = make_websocket(server_text_frame(payload))
    frame = websocket.receive()

    assert frame.payload == payload.decode('utf-8')
    assert json.loads(frame.payload) == message


def test_receive_does_not_read_into_the_next_frame():
    payload = json.dumps([50, 1, {}, ['x' * 40000]]).encode('utf-8')
    first = server_text_frame(payload)
    second = server_text_frame(b'[6,{},"wamp.close.normal"]')

    websocket = make_websocket(first + second)

    assert websocket.receive().payload == payload.decode('utf-8')
    assert websocket.receive().payload == '[6,{},"wamp.close.normal"]'


def test_undecodable_payload_raises_unicode_error():
    websocket = make_websocket(b'\x81\x02\xff\xfe')

    frame = websocket.receive()

    with pytest.raises(UnicodeDecodeError):
        frame.payload
