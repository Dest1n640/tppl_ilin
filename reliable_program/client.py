import socket
import sys
from threading import Event, Lock
from time import monotonic

from protocol import ACCESS_GRANTED, ACCESS_KEY, GET_COMMAND, parse_packet

HOSTS = ("95.163.237.76", "84.237.21.36")
IO_TIMEOUT = 2.0
PARTIAL_TIMEOUT = 0.25
RECONNECT_DELAY = 0.1
MAX_RECONNECT_DELAY = 1.0
reported = set()
preferred_host = None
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
            chunk = sock.recv(size + 1 - len(received))
        except socket.timeout:
            continue
        except OSError:
            break

        if not chunk:
            break
        if not received and len(chunk) < size:
            deadline = min(deadline, monotonic() + PARTIAL_TIMEOUT)
        received.extend(chunk)

    return bytes(received)


def request_response(sock, request, response_size, deadline, stop):
    now = monotonic()
    request_deadline = min(deadline, now + IO_TIMEOUT)
    if stop.is_set() or request_deadline <= now:
        return None

    sock.settimeout(request_deadline - now)
    sock.sendall(request)
    return recv_exact(sock, response_size, request_deadline, stop)


def poll_sensor(host, port, fields, deadline, stop):
    global preferred_host
    fixed_host = host
    hosts = (fixed_host,) if fixed_host else HOSTS
    host = fixed_host or preferred_host or hosts[0]
    packet_size = fields.size + 1
    delay = RECONNECT_DELAY
    while not stop.is_set():
        remaining_time = deadline - monotonic()
        if remaining_time <= 0:
            return

        got_data = False
        try:
            timeout = min(IO_TIMEOUT, remaining_time)
            with socket.create_connection((host, port), timeout=timeout) as sock:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                confirmation = request_response(sock, ACCESS_KEY, len(ACCESS_GRANTED), deadline, stop)
                if confirmation != ACCESS_GRANTED:
                    raise ConnectionError("нет подтверждения доступа")
                if not fixed_host:
                    preferred_host = host

                while not stop.is_set():
                    packet = request_response(sock, GET_COMMAND, packet_size, deadline, stop)
                    if packet is None:
                        return
                    measurement = parse_packet(packet, fields)
                    yield bool(packet), measurement
                    if not packet:
                        raise ConnectionError("нет ответа на get")
                    got_data = True
                    if len(packet) != packet_size:
                        raise ConnectionError("неверная длина пакета")
                    if measurement is None:
                        raise ConnectionError("ошибка контрольной суммы")
        except OSError as error:
            remaining_time = deadline - monotonic()
            if stop.is_set() or remaining_time <= 0:
                return
            report_once(f"{host}:{port}", f"{error}, переподключение")
            if got_data:
                delay = RECONNECT_DELAY
                continue
            if not fixed_host and preferred_host is None and host != hosts[-1]:
                host = hosts[-1]
                continue
            if not fixed_host and preferred_host and delay < MAX_RECONNECT_DELAY:
                host = preferred_host
            else:
                if not fixed_host:
                    preferred_host = None
                host = hosts[0]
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
        packets = poll_sensor(self.host, self.port, self.fields, deadline, self.stop)
        for got_response, measurement in packets:
            if got_response:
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
