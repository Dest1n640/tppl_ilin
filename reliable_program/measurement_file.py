from pathlib import Path
from threading import Lock

from outliers import is_anomaly


def open_csv(filename):
    path = Path(filename)
    if path.is_file():
        path.replace(f"{path}.bak")
    return path.open("xb", buffering=0)


class MeasurementFile:
    def __init__(self, file, columns):
        self.name = file.name
        self._file = file
        self._lock = Lock()
        self._seen = set()
        self.anomalies = 0
        self.duplicates = 0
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
        with self._lock:
            if is_anomaly(measurement):
                self.anomalies += 1
                return False
            if measurement in self._seen:
                self.duplicates += 1
                return False
            self._write_row(measurement)
            self._seen.add(measurement)
            return True
