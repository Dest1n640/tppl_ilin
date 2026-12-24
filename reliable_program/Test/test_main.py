import signal
from contextlib import redirect_stderr, redirect_stdout
from functools import partial
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import Mock, patch

import pytest

import main
from measurement_file import open_csv


def poll(barrier, host, port, fields, deadline, stop):
    barrier.wait()
    yield None
    if port == 5123:
        yield (1_000_000, 21.375, -100)
    else:
        yield (1_000_000, -1, 256, -2_147_483_648)


def open_in_folder(folder, name):
    return open_csv(folder / name)


def open_file(name):
    if name == "accel.csv":
        handler = signal.getsignal(signal.SIGINT)
        handler(signal.SIGINT, None)
        handler(signal.SIGINT, None)
    file = BytesIO()
    file.name = name
    return file


@pytest.mark.parametrize(
    "option, value",
    [
        ("--host", " "),
        ("--duration", "-1"),
        ("--duration", "nan"),
        ("--duration", "inf"),
        ("--connections", "0"),
        ("--connections", "5"),
    ],
)
def test_invalid_arguments(option, value):
    with pytest.raises(SystemExit) as error:
        main.main([option, value])
    assert error.value.code == 2


def test_parallel_collection():
    barrier = Barrier(4, timeout=5)
    stdout = StringIO()

    with TemporaryDirectory() as folder:
        root = Path(folder)
        with (
            patch("main.open_csv", side_effect=partial(open_in_folder, root)),
            patch("client.poll_sensor", side_effect=partial(poll, barrier)) as sensor,
            redirect_stdout(stdout),
        ):
            assert main.main(["--host", "localhost", "--connections", "2"]) == 0
        assert sorted(c.args[:2] for c in sensor.call_args_list) == [
            ("localhost", 5123),
            ("localhost", 5123),
            ("localhost", 5124),
            ("localhost", 5124),
        ]
        assert (root / "accel.csv").read_text().splitlines() == [
            "timestamp_us,x,y,z",
            "1000000,-1,256,-2147483648",
        ]
        assert (root / "temp_pressure.csv").read_text().splitlines() == [
            "timestamp_us,temperature,pressure",
            "1000000,21.375,-100",
        ]
    assert stdout.getvalue().splitlines() == [
        "server1: received=4, valid=2, saved=1",
        "server2: received=4, valid=2, saved=1",
    ]


def test_interrupt_during_startup():
    previous = signal.getsignal(signal.SIGINT)
    stdout = StringIO()

    with (
        patch("main.open_csv", side_effect=open_file),
        patch("client.socket.create_connection") as connect,
        redirect_stdout(stdout),
    ):
        assert main.main(["--duration", "0.5"]) == 0
        connect.assert_not_called()
    assert signal.getsignal(signal.SIGINT) == previous
    assert stdout.getvalue().count("received=0, valid=0, saved=0") == 2


@pytest.mark.parametrize("failure", ["open", "close"])
def test_file_error(failure):
    first = Mock(wraps=BytesIO())
    first.name = "temp_pressure.csv"
    first.close.side_effect = OSError("close failed")
    second = BytesIO()
    second.name = "accel.csv"
    files = [OSError("open failed") if failure == "open" else first, second]
    errors = StringIO()
    stdout = StringIO()
    with (
        patch("main.open_csv", side_effect=files),
        patch("client.poll_sensor", return_value=[(1, 2, 3, 4)]),
        redirect_stderr(errors),
        redirect_stdout(stdout),
    ):
        assert main.main(["--connections", "1"]) == 1
    assert f"temp_pressure.csv: {failure} failed" in errors.getvalue()
    assert "server2: received=1, valid=1, saved=1" in stdout.getvalue()
    assert second.closed
