from math import isnan
from pathlib import Path
from threading import Lock
from time import time_ns


def open_csv(filename):
    path = Path(filename)
    if path.is_file():
        path.rename(f"{path}.{time_ns()}.bak")
    return path.open("xb", buffering=0)


def measurement_key(measurement):
    if len(measurement) == 3:
        timestamp, temperature, pressure = measurement
        if isnan(temperature):
            return timestamp, "nan", pressure
    return measurement


class MeasurementFile:
    def __init__(self, file, columns):
        self.name = file.name
        self._file = file
        self._lock = Lock()
        self._seen = set()
        self._write_row(columns)

    def _write_row(self, row):
        data = (",".join(map(str, row)) + "\n").encode()
        written = self._file.write(data)
        if written != len(data):
            if written:
                self._file.seek(-written, 1)
                self._file.truncate()
            raise OSError("строка записана частично")

    def save_measurement(self, measurement):
        key = measurement_key(measurement)
        with self._lock:
            if key in self._seen:
                return False
            self._write_row(measurement)
            self._seen.add(key)
            return True
