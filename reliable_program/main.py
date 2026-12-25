import argparse
import signal
import sys
from math import isfinite
from queue import Queue
from threading import Thread
from time import monotonic, sleep

import client
from measurement_file import MeasurementFile, open_csv
from outliers import format_stats
from protocol import (
    ACCEL_COLUMNS,
    ACCEL_FIELDS,
    TEMP_PRESSURE_COLUMNS,
    TEMP_PRESSURE_FIELDS,
)

CONNECTIONS_PER_SERVER = 4


class InterruptHandler:
    def __init__(self, requesters):
        self.requesters = requesters
        self.interrupted = False

    def __call__(self, signum, frame):
        if self.interrupted:
            return
        self.interrupted = True
        for requester in self.requesters:
            requester.stop.set()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Сбор показаний двух датчиков")
    parser.add_argument(
        "--duration", type=float, default=60, help="время сбора в секундах (по умолчанию 60)"
    )
    parser.add_argument("--host", help="использовать только этот адрес для обоих датчиков")
    parser.add_argument(
        "--connections",
        type=int,
        choices=range(1, CONNECTIONS_PER_SERVER + 1),
        default=CONNECTIONS_PER_SERVER,
        help="соединений на датчик (по умолчанию 4)",
    )
    args = parser.parse_args(argv)
    if args.host is not None and not args.host.strip():
        parser.error("--host не может быть пустым")
    if not isfinite(args.duration) or args.duration <= 0:
        parser.error("--duration должен быть конечным положительным числом")

    sensors = (
        ("server1", 5123, TEMP_PRESSURE_FIELDS, "temp_pressure.csv", TEMP_PRESSURE_COLUMNS),
        ("server2", 5124, ACCEL_FIELDS, "accel.csv", ACCEL_COLUMNS),
    )
    files = []
    outputs = {}
    requesters = []
    threads = []
    results = {}
    success = True

    interrupt = InterruptHandler(requesters)
    client.reported.clear()
    client.preferred_host = None
    previous = signal.signal(signal.SIGINT, interrupt)
    previous_term = signal.signal(signal.SIGTERM, interrupt)
    try:
        for name, port, fields, path, columns in sensors:
            results[name] = Queue()
            try:
                file = open_csv(path)
                files.append(file)
                output = MeasurementFile(file, columns)
            except OSError as error:
                print(f"{path}: {error}", file=sys.stderr)
                continue
            outputs[name] = output
            requesters.append(client.Requester(args.host, port, fields, output, results[name]))

        deadline = monotonic() + args.duration
        for index in range(args.connections):
            if index and not interrupt.interrupted:
                sleep(min(0.01, max(0, deadline - monotonic())))
            for requester in requesters:
                if interrupt.interrupted:
                    requester.stop.set()
                thread = Thread(target=requester, args=(deadline,))
                thread.start()
                threads.append(thread)
    except BaseException:
        interrupt(None, None)
        raise
    finally:
        for thread in threads:
            thread.join()
        for file in files:
            try:
                file.close()
            except OSError as error:
                print(f"{file.name}: {error}", file=sys.stderr)
                success = False
        signal.signal(signal.SIGINT, previous)
        signal.signal(signal.SIGTERM, previous_term)

    for name, sensor_results in results.items():
        received = valid = saved = 0
        if sensor_results.qsize() != args.connections:
            success = False
        while not sensor_results.empty():
            worker_received, worker_valid, worker_saved, saved_all = sensor_results.get()
            success = success and saved_all
            received += worker_received
            valid += worker_valid
            saved += worker_saved
        print(f"{name}: received={received}, valid={valid}, saved={saved}")
        output = outputs.get(name)
        if output is not None:
            print(
                format_stats(name, received, valid, output.anomalies, output.duplicates),
                file=sys.stderr,
            )
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
