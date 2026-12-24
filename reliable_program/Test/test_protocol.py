import pytest

from protocol import ACCEL_FIELDS, TEMP_PRESSURE_FIELDS, parse_packet

TEMP = bytes.fromhex("00000000000f4240 41ab0000 ff9c 18")
ACCEL = bytes.fromhex("00000000000f4240 ffffffff 00000100 80000000 0e")


@pytest.mark.parametrize(
    "packet, fields, expected",
    [
        (TEMP, TEMP_PRESSURE_FIELDS, (1_000_000, 21.375, -100)),
        (ACCEL, ACCEL_FIELDS, (1_000_000, -1, 256, -2_147_483_648)),
        (b"", TEMP_PRESSURE_FIELDS, None),
        (TEMP[:-1], TEMP_PRESSURE_FIELDS, None),
        (TEMP + b"\x00", TEMP_PRESSURE_FIELDS, None),
        (TEMP[:-1] + b"\x00", TEMP_PRESSURE_FIELDS, None),
        (ACCEL[:-1] + b"\x00", ACCEL_FIELDS, None),
        (ACCEL, TEMP_PRESSURE_FIELDS, None),
    ],
)
def test_parse_packet(packet, fields, expected):
    assert parse_packet(packet, fields) == expected
