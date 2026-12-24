import socket
import sys
from threading import Event, Lock
from time import monotonic

from protocol import ACCESS_GRANTED, ACCESS_KEY, GET_COMMAND, parse_packet

IO_TIMEOUT = 2.0
RECONNECT_DELAY = 0.1
MAX_RECONNECT_DELAY = 1.0
MAX_BAD_PACKETS = 3
reported = set()
report_lock = Lock()


def report_once(source: str, message: str) -> None:
    with report_lock:
        if source not in reported:
            print(f"{source}: {message}", file=sys.stderr)
            reported.add(source)


def recv_exact(sock: socket.socket, size: int, deadline: float, stop: Event) -> bytes:
    received = bytearray()
    while len(received) < size and not stop.is_set():
        remaining_time = deadline - monotonic()
        if remaining_time <= 0:
            break

        sock.settimeout(min(remaining_time, 0.1))
        try:
            chunk = sock.recv(size - len(received))
        except socket.timeout:
            continue
        except OSError:
            break

        if not chunk:
            break
        received.extend(chunk)

    return bytes(received)


def request_response(sock, request, response_size, deadline, stop):
    now = monotonic()
    request_deadline = min(deadline, now + IO_TIMEOUT)
    if stop.is_set() or request_deadline <= now:
        return b""

    sock.settimeout(request_deadline - now)
    sock.sendall(request)
    return recv_exact(sock, response_size, request_deadline, stop)


def poll_sensor(host, port, fields, deadline, stop):
    packet_size = fields.size + 1
    delay = RECONNECT_DELAY
    while not stop.is_set():
        remaining_time = deadline - monotonic()
        if remaining_time <= 0:
            return

        try:
            timeout = min(IO_TIMEOUT, remaining_time)
            with socket.create_connection((host, port), timeout=timeout) as sock:
                confirmation = request_response(sock, ACCESS_KEY, len(ACCESS_GRANTED), deadline, stop)
                if confirmation != ACCESS_GRANTED:
                    raise ConnectionError("нет подтверждения доступа")

                bad_packets = 0
                while not stop.is_set():
                    packet = request_response(sock, GET_COMMAND, packet_size, deadline, stop)
                    if len(packet) != packet_size:
                        if packet:
                            yield None
                        raise ConnectionError("не получен полный ответ")

                    measurement = parse_packet(packet, fields)
                    yield measurement
                    if measurement is None:
                        bad_packets += 1
                        if bad_packets >= MAX_BAD_PACKETS:
                            raise ConnectionError(f"повреждённых пакетов подряд: {bad_packets}")
                    else:
                        bad_packets = 0
                        delay = RECONNECT_DELAY
        except OSError as error:
            remaining_time = deadline - monotonic()
            if stop.is_set() or remaining_time <= 0:
                return
            report_once(f"{host}:{port}", f"{error}, переподключение")
            stop.wait(min(delay, remaining_time))
            delay = min(delay * 2, MAX_RECONNECT_DELAY)


class Requester:
    def __init__(self, host, port, fields, output, results):
        self.host = host
        self.port = port
        self.fields = fields
        self.output = output
        self.results = results
        self.stop = Event()

    def __call__(self, deadline):
        received = valid = saved = 0
        success = True
        for measurement in poll_sensor(self.host, self.port, self.fields, deadline, self.stop):
            received += 1
            if measurement is None:
                continue
            valid += 1
            try:
                if self.output.save_measurement(measurement):
                    saved += 1
            except OSError as error:
                self.stop.set()
                success = False
                report_once(self.output.name, f"ошибка записи: {error}")
                print(f"{self.output.name}: не сохранено {measurement}", file=sys.stderr)
                break
        self.results.put((received, valid, saved, success))
