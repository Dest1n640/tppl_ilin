import os
from concurrent.futures import ThreadPoolExecutor
from select import select
from time import monotonic
from unittest.mock import patch

import pytest

from interpreter.cli import main


pytestmark = pytest.mark.skipif(os.name != "posix", reason="Требуется псевдотерминал Unix")
BLACK_FRAME = b"F" + b"000000" * 8 + b"\n"


@pytest.mark.parametrize(
    ("source", "replies", "expected_frames", "expected_waits", "diagnostic"),
    [
        pytest.param(
            "leds 2; set all color #010305; set all brightness 50%; "
            "on all; wait 1s; off 0; wait 250ms;",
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
            (b"OK\n", b"OK\n", b"OK\n"),
            (BLACK_FRAME, BLACK_FRAME, b"F" + b"000000" * 7 + b"0000FF\n"),
            (),
            "",
            id="eighth-led-in-frame",
        ),
        pytest.param(
            "leds 1; on all; wait 1s; off all;",
            (b"ERR\n",),
            (BLACK_FRAME,),
            (),
            "{port}: Устройство вернуло ERR\n",
            id="abort-on-device-error",
        ),
        pytest.param(
            "leds 1; on all;",
            (b"Starting...\r\n",),
            (BLACK_FRAME,),
            (),
            "{port}: Неожиданный ответ устройства (11 байт): b'Starting...'\n",
            id="unexpected-response",
        ),
        pytest.param(
            "leds 1; on all;",
            (b"X" * 256 + b"\n",),
            (BLACK_FRAME,),
            (),
            "{port}: Неожиданный ответ устройства (256 байт): " + repr(b"X" * 256) + "\n",
            id="response-at-limit",
        ),
        pytest.param(
            "leds 1; on all;",
            (b"\xff" + b"X" * 256,),
            (BLACK_FRAME,),
            (),
            "{port}: Слишком длинный ответ устройства (лимит 256 байт). "
            "Первые 257 байт: " + repr(b"\xff" + b"X" * 256) + "\n",
            id="overlong-response",
        ),
        pytest.param(
            "leds 1; on all;",
            (b"READYOK",),
            (BLACK_FRAME,),
            (),
            "{port}: Истекло время ожидания ответа устройства. "
            "До тайм-аута получено 7 байт без перевода строки: b'READYOK'\n",
            id="unterminated-response",
        ),
        pytest.param(
            "leds 1; on all;",
            (None,),
            (BLACK_FRAME,),
            (),
            "{port}: Истекло время ожидания ответа устройства\n",
            id="response-timeout",
        ),
        pytest.param(
            "leds 9;",
            (),
            (),
            (),
            "{filename}:1:6: Устройство поддерживает не больше 8 светодиодов\n",
            id="validate-capacity-before-opening-port",
        ),
    ],
)
def test_device(source, replies, expected_frames, expected_waits, diagnostic, tmp_path, capsys):
    import pty
    import tty

    filename = tmp_path / "program.glow"
    filename.write_text(source, encoding="utf-8")
    master, slave = pty.openpty()
    received = []
    waits = []

    def respond():
        for reply in replies:
            frame = bytearray()
            deadline = monotonic() + 3
            while not frame.endswith(b"\n"):
                readable, _, _ = select([master], [], [], max(0, deadline - monotonic()))
                assert readable, "Устройство не получило полный кадр"
                frame.extend(os.read(master, 1))
            received.append(bytes(frame))
            if reply is not None:
                os.write(master, reply)

    def record_wait(seconds):
        waits.append((len(received), seconds))

    try:
        tty.setraw(slave)
        if replies:
            port = os.ttyname(slave)
            os.write(master, b"READY\r\n")
        else:
            port = str(tmp_path / "missing-port")

        with ThreadPoolExecutor(max_workers=1) as pool:
            exchange = pool.submit(respond)
            with patch("interpreter.interpreter.sleep", side_effect=record_wait):
                exit_code = main([str(filename), "--device", port])
            exchange.result(timeout=3)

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
