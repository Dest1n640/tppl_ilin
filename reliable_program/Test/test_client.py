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
    assert sock.recv.call_args_list[:2] == [call(5), call(5 - len(chunks[0]))]


def test_oversized_response():
    payload = TEMP_PRESSURE_FIELDS.pack(1, 21.5, 1024)
    packet = payload + bytes([sum(payload) % 256])
    sender, receiver = socket.socketpair()
    with sender, receiver:
        sender.sendall(packet + b"x")
        response = client.recv_exact(receiver, len(packet), monotonic() + 1, Event())
    assert response == packet + b"x"


def test_partial_packet_timeout():
    sock = Mock()
    sock.recv.side_effect = [b"ab", socket.timeout()]
    with patch("client.monotonic", side_effect=[1, 1, 1.2, 1.26]):
        assert client.recv_exact(sock, 15, 3, Event()) == b"ab"
    sock.settimeout.assert_called_with(pytest.approx(0.05))


def test_expired_deadline():
    sock = Mock()
    stop = Event()
    assert client.recv_exact(sock, 7, 0, stop) == b""
    assert client.request_response(sock, b"get", 15, 0, stop) is None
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


def test_fallback():
    backup = connection(b"granted", bytes(15))
    second = connection(b"granted", bytes(21))
    with (
        patch("client.reported", set()),
        patch("client.preferred_host", None),
        patch("client.socket.create_connection", side_effect=[OSError, backup, second]) as connect,
    ):
        packets = client.poll_sensor(None, 5123, TEMP_PRESSURE_FIELDS, monotonic() + 5, Event())
        assert next(packets) == (True, (0, 0.0, 0))
        packets.close()
        packets2 = client.poll_sensor(None, 5124, ACCEL_FIELDS, monotonic() + 5, Event())
        assert next(packets2) == (True, (0, 0, 0, 0))
        packets2.close()
    assert [c.args[0] for c in connect.call_args_list] == [
        ("95.163.237.76", 5123),
        ("84.237.21.36", 5123),
        ("84.237.21.36", 5124),
    ]
    backup.setsockopt.assert_called_once_with(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


def test_preferred_host_retry_and_reset():
    stop = Event()
    sessions = [connection(b"granted", b"") for _ in range(5)] + [OSError(), OSError()]
    waits = 0

    def wait_side_effect(_):
        nonlocal waits
        waits += 1
        if waits == 6:
            stop.set()

    with (
        patch("client.reported", set()),
        patch("client.preferred_host", "84.237.21.36"),
        patch("client.socket.create_connection", side_effect=sessions) as connect,
        patch.object(stop, "wait", side_effect=wait_side_effect),
    ):
        list(client.poll_sensor(None, 5123, TEMP_PRESSURE_FIELDS, monotonic() + 5, stop))
    assert [c.args[0] for c in connect.call_args_list] == [
        ("84.237.21.36", 5123),
        ("84.237.21.36", 5123),
        ("84.237.21.36", 5123),
        ("84.237.21.36", 5123),
        ("84.237.21.36", 5123),
        ("95.163.237.76", 5123),
        ("84.237.21.36", 5123),
    ]


def test_reconnect():
    good = (1_000_000, 21.375, -100)
    payload = TEMP_PRESSURE_FIELDS.pack(*good)
    packet = payload + bytes([sum(payload) % 256])
    bad = packet[:-1] + b"\x00"
    sessions = [
        connection(b"denied!"),
        connection(b"granted", b""),
        connection(b"granted", packet[:4], b""),
        connection(b"granted", bad),
        connection(b"granted", packet),
    ]
    stop = Event()
    errors = StringIO()
    expected = [(False, None), (True, None), (True, None), (True, good)]
    with (
        patch("client.reported", set()),
        patch("client.socket.create_connection", side_effect=sessions) as connect,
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
    assert all(c.args[0] == ("localhost", 5123) for c in connect.call_args_list)
    assert sessions[3].sendall.call_args_list == [call(b"isu_pt"), call(b"get")]
    assert wait.call_args_list == [call(0.1), call(0.2)]
    assert errors.getvalue().count("переподключение") == 1


def test_deadline_before_get():
    sock = connection(b"granted")
    with (
        patch("client.socket.create_connection", return_value=sock),
        patch("client.monotonic", side_effect=[1, 1, 1, 2]),
    ):
        packets = client.poll_sensor("localhost", 5123, TEMP_PRESSURE_FIELDS, 2, Event())
        assert list(packets) == []
    sock.sendall.assert_called_once_with(b"isu_pt")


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
    replies = [(False, None), (True, None), (True, row), (True, row)]
    with patch("client.poll_sensor", return_value=replies):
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
        patch("client.poll_sensor", return_value=[(True, (5, 6, 7, 8))]),
        redirect_stderr(errors),
    ):
        requester(monotonic() + 5)
    output.save_measurement.assert_called_once_with((5, 6, 7, 8))
    assert requester.stop.is_set()
    assert results.get_nowait() == (1, 1, 0, False)
    assert "не сохранено (5, 6, 7, 8)" in errors.getvalue()
