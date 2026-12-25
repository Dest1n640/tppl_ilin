from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

import outliers


def test_is_anomaly():
    assert not outliers.is_anomaly((1, 2, 3, 4))
    assert not outliers.is_anomaly((1, 21.5, 1013))
    assert outliers.is_anomaly((1, float("nan"), 1013))
    assert outliers.is_anomaly((1, float("inf"), 1013))
    assert outliers.is_anomaly((1, 999.989990234375, 1013))
    assert outliers.is_anomaly((1, 21.5, -500))


def test_format_stats():
    assert outliers.format_stats("server1", 10, 7, 2, 1) == (
        "server1: valid=70.0%, anomalies=2, duplicates=1"
    )
    assert outliers.format_stats("server2", 0, 0, 0, 0) == (
        "server2: valid=—, anomalies=0, duplicates=0"
    )


def test_clean_csv_and_main():
    with TemporaryDirectory() as folder:
        root = Path(folder)
        temp_file = root / "temp_pressure.csv"
        temp_file.write_text(
            "timestamp_us,temperature,pressure\n"
            "1,21.5,1010\n"
            "1,21.5,1010\n"
            "2,inf,-500\n"
            "3,999.989990234375,1010\n"
        )
        accel_file = root / "accel.csv"
        accel_file.write_text("timestamp_us,x,y,z\n1,2,3,4\n")
        empty_file = root / "empty.csv"
        empty_file.write_text("")

        assert outliers.clean_csv(empty_file) == (0, 0, 0)

        out = StringIO()
        with redirect_stdout(out):
            outliers.main([str(temp_file), str(accel_file), str(root / "missing.csv")])

        assert temp_file.read_text().splitlines() == [
            "timestamp_us,temperature,pressure",
            "1,21.5,1010",
        ]
        assert out.getvalue().splitlines() == [
            "temp_pressure.csv: saved=1, anomalies=2, duplicates=1",
            "accel.csv: saved=1, anomalies=0, duplicates=0",
        ]
