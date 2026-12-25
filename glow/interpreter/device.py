import os
import termios
import tty
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from select import select
from time import monotonic


MAX_RESPONSE_BYTES = 256
STARTUP_TIMEOUT = 2.0


class DeviceError(OSError):
    """Ошибка обмена с устройством Glow."""


@contextmanager
def open_port(path: str, baud: int | None = None) -> Iterator[int]:
    if baud is None:
        baud = 115200
    speed = getattr(termios, f"B{baud}", None)
    if not speed:
        raise DeviceError(f"Система не поддерживает скорость {baud} бод")

    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        original = termios.tcgetattr(fd)
        settings = termios.tcgetattr(fd)
        tty.cfmakeraw(settings)
        settings[2] &= ~(termios.CSTOPB | getattr(termios, "CRTSCTS", 0))
        settings[2] |= termios.CLOCAL | termios.CREAD
        settings[4] = settings[5] = speed
        termios.tcsetattr(fd, termios.TCSANOW, settings)

        try:
            if termios.tcgetattr(fd)[4:6] != [speed, speed]:
                raise DeviceError(f"Драйвер порта не установил скорость {baud} бод")
            _wait_for_ready(fd)
            yield fd
        finally:
            with suppress(termios.error):
                termios.tcsetattr(fd, termios.TCSANOW, original)
    except termios.error as error:
        raise DeviceError(f"Не удалось настроить порт на {baud} бод: {error}") from error
    finally:
        os.close(fd)


def _wait_for_port(fd: int, deadline: float, *, write: bool = False) -> None:
    remaining = deadline - monotonic()
    if remaining > 0:
        readable, writable, _ = select(
            [] if write else [fd], [fd] if write else [], [], remaining
        )
        if readable or writable:
            return

    operation = "отправки кадра" if write else "ответа устройства"
    raise TimeoutError(f"Истекло время ожидания {operation}")


def _wait_for_ready(fd: int) -> None:
    deadline = monotonic() + STARTUP_TIMEOUT
    with suppress(TimeoutError):
        while _read_reply(fd, deadline) != b"READY":
            pass


def _read_reply(fd: int, deadline: float) -> bytes:
    response = bytearray()
    while True:
        try:
            _wait_for_port(fd, deadline)
        except TimeoutError as error:
            if not response:
                raise
            raise TimeoutError(
                f"{error}. До тайм-аута получено {len(response)} байт "
                f"без перевода строки: {bytes(response)!r}"
            ) from error
        try:
            char = os.read(fd, 1)
        except BlockingIOError:
            continue
        if not char:
            raise DeviceError("Последовательный порт закрылся до ответа устройства")

        if char != b"\n":
            response.extend(char)
            if len(response) > MAX_RESPONSE_BYTES:
                raise DeviceError(
                    f"Слишком длинный ответ устройства (лимит {MAX_RESPONSE_BYTES} байт). "
                    f"Первые {len(response)} байт: {bytes(response)!r}"
                )
            continue

        return bytes(response).removesuffix(b"\r")


def send_frame(fd: int, frame: bytes, timeout: float = 2.0) -> None:
    deadline = monotonic() + timeout
    pending = memoryview(frame)
    while pending:
        _wait_for_port(fd, deadline, write=True)
        try:
            written = os.write(fd, pending)
        except BlockingIOError:
            continue
        if written == 0:
            raise DeviceError("Последовательный порт не принял кадр")
        pending = pending[written:]

    while True:
        reply = _read_reply(fd, deadline)
        if reply == b"READY":
            continue
        if reply == b"OK":
            return
        if reply == b"ERR":
            raise DeviceError("Устройство вернуло ERR")
        raise DeviceError(f"Неожиданный ответ устройства ({len(reply)} байт): {reply!r}")
