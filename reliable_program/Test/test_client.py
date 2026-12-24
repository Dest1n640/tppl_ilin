import socket
from contextlib import redirect_stderr
from io import StringIO
from queue import Queue
from threading import Event
from time import monotonic
from unittest.mock import MagicMock, Mock, call, patch

import pytest

import client
from protocol import ACCEL_FIELDS, TEMP_PRESSURE_FIELDS


@pytest.mark.parametrize(
    "chunks, expected",
    [
        ([b"ab", b"cd"], b"abcd"),
        ([b"a", socket.timeout(), b"bcd"], b"abcd"),
        ([b"ab", b""], b"ab"),
        ([b"a", ConnectionResetError()], b"a"),
    ],
)
def test_recv_exact(chunks, expected):
    sock = Mock()
    sock.recv.side_effect = chunks
    assert client.recv_exact(sock, 4, monotonic() + 5, Event()) == expected
    assert sock.recv.call_args_list[:2] == [call(4), call(4 - len(chunks[0]))]


def test_expired_deadline():
    sock = Mock()
    stop = Event()
    assert client.recv_exact(sock, 7, 0, stop) == b""
    assert client.request_response(sock, b"get", 15, 0, stop) == b""
    sock.recv.assert_not_called()
    sock.sendall.assert_not_called()
    with patch("client.socket.create_connection") as connect:
        assert (
            list(client.poll_sensor("localhost", 5123, TEMP_PRESSURE_FIELDS, 0, stop))
            == []
        )
        connect.assert_not_called()


def connection(*replies):
    sock = MagicMock()
    sock.__enter__.return_value = sock
    sock.recv.side_effect = replies
    return sock


def test_reconnect():
    good = (1_000_000, 21.375, -100)
    payload = TEMP_PRESSURE_FIELDS.pack(*good)
    packet = payload + bytes([sum(payload) % 256])
    bad = packet[:-1] + b"\x00"
    sessions = [
        connection(b"denied!"),
        connection(b"granted", b""),
        connection(b"granted", packet[:4], b""),
        connection(b"granted", bad, bad, bad),
        connection(b"granted", bad, bad, packet, bad, bad, packet, b""),
        connection(b"granted", packet),
    ]
    stop = Event()
    errors = StringIO()
    expected = [None] * 6 + [good, None, None, good, good]
    with (
        patch("client.reported", set()),
        patch("client.socket.create_connection", side_effect=sessions),
        patch.object(stop, "wait") as wait,
        redirect_stderr(errors),
    ):
        packets = client.poll_sensor(
            "localhost", 5123, TEMP_PRESSURE_FIELDS, monotonic() + 5, stop
        )
        for measurement in expected:
            assert next(packets) == measurement
        stop.set()
        assert list(packets) == []

    assert sessions[0].sendall.call_args_list == [call(b"isu_pt")]
    assert sessions[3].sendall.call_args_list == [call(b"isu_pt")] + [call(b"get")] * 3
    assert wait.call_args_list == [
        call(0.1),
        call(0.2),
        call(0.4),
        call(0.8),
        call(0.1),
    ]
    assert errors.getvalue().count("переподключение") == 1


def test_deadline_during_connection():
    with (
        patch("client.monotonic", side_effect=[1, 2]),
        patch("client.socket.create_connection", side_effect=OSError) as connect,
    ):
        assert (
            list(
                client.poll_sensor("localhost", 5123, TEMP_PRESSURE_FIELDS, 2, Event())
            )
            == []
        )
        connect.assert_called_once_with(("localhost", 5123), timeout=1)


def test_requester_counts():
    output = Mock()
    output.save_measurement.side_effect = [True, False]
    results = Queue()
    requester = client.Requester("localhost", 5124, ACCEL_FIELDS, output, results)
    row = (1, 2, 3, 4)
    with patch("client.poll_sensor", return_value=[None, row, row]):
        requester(monotonic() + 5)
    assert results.get_nowait() == (3, 2, 1, True)
    assert output.save_measurement.call_args_list == [call(row), call(row)]


def test_requester_write_error():
    output = Mock()
    output.name = "accel.csv"
    output.save_measurement.side_effect = OSError("disk full")
    results = Queue()
    requester = client.Requester("localhost", 5124, ACCEL_FIELDS, output, results)
    errors = StringIO()
    with (
        patch("client.reported", set()),
        patch("client.poll_sensor", return_value=[(5, 6, 7, 8)]),
        redirect_stderr(errors),
    ):
        requester(monotonic() + 5)
    output.save_measurement.assert_called_once_with((5, 6, 7, 8))
    assert requester.stop.is_set()
    assert results.get_nowait() == (1, 1, 0, False)
    assert "не сохранено (5, 6, 7, 8)" in errors.getvalue()
