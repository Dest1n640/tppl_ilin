import os
from concurrent.futures import ThreadPoolExecutor
from select import select
from time import monotonic
from unittest.mock import patch

import pytest

from interpreter.cli import main


pytestmark = pytest.mark.skipif(os.name != "posix", reason="Требуется псевдотерминал Unix")
READY = b"READY\r\n"
BLACK_FRAME = b"F" + b"000000" * 8 + b"\n"


@pytest.mark.parametrize(
    ("source", "baud", "greeting", "replies", "expected_frames", "expected_waits", "diagnostic"),
    [
        pytest.param(
            "leds 2; set all color #010305; set all brightness 50%; "
            "on all; wait 1s; off 0; wait 250ms;",
            None,
            READY,
            (b"OK\r\n", b"OK\n", b"OK\n", b"OK\n", b"OK\n"),
            (
                BLACK_FRAME,
                BLACK_FRAME,
                BLACK_FRAME,
                b"F010203010203" + b"000000" * 6 + b"\n",
                b"F000000010203" + b"000000" * 6 + b"\n",
            ),
            ((4, 1.0), (5, 0.25)),
            "",
            id="frame-format-brightness-all-and-waits",
        ),
        pytest.param(
            "leds 8; set 7 color #0000FF; on 7;",
            9600,
            READY,
            (b"OK\n", b"OK\n", b"OK\n"),
            (BLACK_FRAME, BLACK_FRAME, b"F" + b"000000" * 7 + b"0000FF\n"),
            (),
            "",
            id="eighth-led-in-frame",
        ),
        pytest.param(
            "leds 1; on all; wait 1s; off all;",
            19200,
            READY,
            (b"ERR\n",),
            (BLACK_FRAME,),
            (),
            "{port}: кадр 1: Устройство вернуло ERR\n",
            id="abort-on-device-error",
        ),
        pytest.param(
            "leds 1; on all;",
            38400,
            READY,
            (b"Starting...\r\n",),
            (BLACK_FRAME,),
            (),
            "{port}: кадр 1: Неожиданный ответ устройства (11 байт): b'Starting...'\n",
            id="unexpected-response",
        ),
        pytest.param(
            "leds 1; on all;",
            57600,
            READY,
            (b"X" * 256 + b"\n",),
            (BLACK_FRAME,),
            (),
            "{port}: кадр 1: Неожиданный ответ устройства (256 байт): " + repr(b"X" * 256) + "\n",
            id="response-at-limit",
        ),
        pytest.param(
            "leds 1; on all;",
            115200,
            READY,
            (b"\xff" + b"X" * 256,),
            (BLACK_FRAME,),
            (),
            "{port}: кадр 1: Слишком длинный ответ устройства (лимит 256 байт). "
            "Первые 257 байт: " + repr(b"\xff" + b"X" * 256) + "\n",
            id="overlong-response",
        ),
        pytest.param(
            "leds 1; on all;",
            None,
            READY,
            (b"READYOK",),
            (BLACK_FRAME,),
            (),
            "{port}: кадр 1: Истекло время ожидания ответа устройства. "
            "До тайм-аута получено 7 байт без перевода строки: b'READYOK'\n",
            id="unterminated-response",
        ),
        pytest.param(
            "leds 1; on all;",
            None,
            READY,
            (b"READY\nOK\n", None),
            (BLACK_FRAME, BLACK_FRAME),
            (),
            "{port}: кадр 2: Истекло время ожидания ответа устройства\n",
            id="response-timeout",
        ),
        pytest.param(
            "leds 1;",
            None,
            b"Starting...\r\nREADY\r\n",
            (b"OK\n",),
            (BLACK_FRAME,),
            (),
            "",
            id="delayed-ready",
        ),
        pytest.param(
            "leds 1;",
            None,
            None,
            (b"OK\n",),
            (BLACK_FRAME,),
            (),
            "",
            id="no-ready",
        ),
        pytest.param(
            "leds 9;",
            None,
            None,
            (),
            (),
            (),
            "{filename}:1:6: Устройство поддерживает не больше 8 светодиодов\n",
            id="validate-capacity-before-opening-port",
        ),
    ],
)
def test_device(
    source, baud, greeting, replies, expected_frames, expected_waits, diagnostic, tmp_path, capsys
):
    import pty
    import termios
    import tty

    filename = tmp_path / "program.glow"
    filename.write_text(source, encoding="utf-8")
    master, slave = pty.openpty()
    received = []
    waits = []

    def respond():
        if not replies:
            return
        if greeting:
            os.write(master, greeting[:-1])
        assert not select([master], [], [], 0.1)[0], "Первый кадр отправлен слишком рано"
        if greeting:
            os.write(master, greeting[-1:])

        for reply in replies:
            frame = bytearray()
            deadline = monotonic() + (1 if greeting else 3)
            while not frame.endswith(b"\n"):
                readable, _, _ = select([master], [], [], max(0, deadline - monotonic()))
                assert readable, "Устройство не получило полный кадр"
                frame.extend(os.read(master, 1))
            speed = getattr(termios, f"B{baud or 115200}")
            assert termios.tcgetattr(slave)[4:6] == [speed, speed]
            received.append(bytes(frame))
            if reply is not None:
                os.write(master, reply)

    def record_wait(seconds):
        waits.append((len(received), seconds))

    try:
        tty.setraw(slave)
        original_speeds = termios.tcgetattr(slave)[4:6]
        if replies:
            port = os.ttyname(slave)
        else:
            port = str(tmp_path / "missing-port")

        args = [str(filename), "--device", port]
        if baud is not None:
            args.extend(["--baud", str(baud)])

        with ThreadPoolExecutor(max_workers=1) as pool:
            exchange = pool.submit(respond)
            with patch("interpreter.interpreter.sleep", side_effect=record_wait):
                exit_code = main(args)
            exchange.result(timeout=3)

        assert termios.tcgetattr(slave)[4:6] == original_speeds
        assert not select([master], [], [], 0)[0], "Получен лишний кадр"
    finally:
        os.close(slave)
        os.close(master)

    captured = capsys.readouterr()
    assert tuple(received) == expected_frames
    assert tuple(waits) == expected_waits
    assert exit_code == (1 if diagnostic else 0)
    assert captured.out == ""
    assert captured.err == diagnostic.format(port=port, filename=filename)


def test_driver_ignores_baud():
    import pty
    import termios

    from interpreter.device import DeviceError, open_port

    master, slave = pty.openpty()
    try:
        baud = 9600 if termios.tcgetattr(slave)[5] != termios.B9600 else 115200
        with patch("termios.tcsetattr"), pytest.raises(DeviceError, match=f"{baud} бод"):
            with open_port(os.ttyname(slave), baud=baud):
                pytest.fail("Порт открыт с неверной скоростью")
    finally:
        os.close(slave)
        os.close(master)
