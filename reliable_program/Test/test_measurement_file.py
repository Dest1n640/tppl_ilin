from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from measurement_file import MeasurementFile, open_csv
from protocol import ACCEL_COLUMNS, TEMP_PRESSURE_COLUMNS


def test_open_csv():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "accel.csv"
        with open_csv(path) as file:
            file.write(b"previous")
        with open_csv(path) as file:
            assert file.tell() == 0
            file.write(b"second")
        backup = path.with_suffix(".csv.bak")
        assert backup.read_bytes() == b"previous"
        with open_csv(path):
            assert backup.read_bytes() == b"second"
        assert list(path.parent.glob("*.bak")) == [backup]


@pytest.mark.parametrize("temperature, pressure", [
    (float("nan"), 900), (float("inf"), 900), (float("-inf"), 900),
    (999.989990234375, 900), (21.5, -500),
])
def test_anomaly(temperature, pressure):
    file = BytesIO()
    file.name = "temp_pressure.csv"
    output = MeasurementFile(file, TEMP_PRESSURE_COLUMNS)
    assert not output.save_measurement((1, temperature, pressure))
    assert output.anomalies == 1
    assert output.duplicates == 0
    assert file.getvalue() == b"timestamp_us,temperature,pressure\n"


def test_duplicate_temperature():
    file = BytesIO()
    file.name = "temp_pressure.csv"
    output = MeasurementFile(file, TEMP_PRESSURE_COLUMNS)
    assert output.save_measurement((1, 0.0, 900))
    assert not output.save_measurement((1, -0.0, 900))
    assert output.save_measurement((1, 0.0, 901))
    assert output.anomalies == 0
    assert output.duplicates == 1
    assert file.getvalue().splitlines()[1:] == [
        b"1,0.0,900",
        b"1,0.0,901",
    ]


class LimitedFile(BytesIO):
    name = "accel.csv"
    limit = None

    def write(self, data):
        return super().write(data[: self.limit])


@pytest.mark.parametrize("written", [0, 3])
def test_short_write(written):
    file = LimitedFile()
    output = MeasurementFile(file, ACCEL_COLUMNS)
    assert output.save_measurement((1, 2, 3, 4))
    before = file.getvalue()
    file.limit = written
    with pytest.raises(OSError, match="строка записана частично"):
        output.save_measurement((5, 6, 7, 8))
    assert file.getvalue() == before
