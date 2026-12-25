import csv
import sys
from math import isfinite
from pathlib import Path

DEFAULT_FILES = ("temp_pressure.csv", "accel.csv")


def is_anomaly(measurement):
    if len(measurement) != 3:
        return False
    _, temperature, pressure = measurement
    return not isfinite(temperature) or round(temperature, 2) == 999.99 or pressure == -500


def format_stats(name, received, valid, anomalies, duplicates):
    percent = f"{valid / received * 100:.1f}%" if received else "—"
    return f"{name}: valid={percent}, anomalies={anomalies}, duplicates={duplicates}"


def _parse_row(row):
    if len(row) == 3:
        return int(row[0]), float(row[1]), int(row[2])
    return tuple(int(value) for value in row)


def clean_csv(path):
    path = Path(path)
    with path.open(newline="") as file:
        rows = list(csv.reader(file))
    if not rows:
        return 0, 0, 0

    header, body = rows[0], rows[1:]
    seen = set()
    kept = []
    anomalies = duplicates = 0
    for row in body:
        measurement = _parse_row(row)
        if is_anomaly(measurement):
            anomalies += 1
        elif measurement in seen:
            duplicates += 1
        else:
            seen.add(measurement)
            kept.append(row)

    if anomalies or duplicates:
        tmp = path.with_name(f"{path.name}.tmp")
        with tmp.open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(header)
            writer.writerows(kept)
        tmp.replace(path)
    return len(kept), anomalies, duplicates


def main(files=None):
    for filename in files or DEFAULT_FILES:
        path = Path(filename)
        if not path.is_file():
            continue
        saved, anomalies, duplicates = clean_csv(path)
        print(f"{path.name}: saved={saved}, anomalies={anomalies}, duplicates={duplicates}")


if __name__ == "__main__":
    main(sys.argv[1:])
