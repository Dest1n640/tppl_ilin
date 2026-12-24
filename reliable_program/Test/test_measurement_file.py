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
        assert next(path.parent.glob("accel.csv.*.bak")).read_bytes() == b"previous"


def test_duplicate_temperature():
    file = BytesIO()
    file.name = "temp_pressure.csv"
    output = MeasurementFile(file, TEMP_PRESSURE_COLUMNS)
    assert output.save_measurement((1, float("nan"), 900))
    assert not output.save_measurement((1, float("nan"), 900))
    assert output.save_measurement((1, 0.0, 900))
    assert not output.save_measurement((1, -0.0, 900))
    assert output.save_measurement((1, 0.0, 901))
    assert file.getvalue().splitlines()[1:] == [
        b"1,nan,900",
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
