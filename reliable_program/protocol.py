from struct import Struct

TEMP_PRESSURE_FIELDS = Struct(">Qfh")
ACCEL_FIELDS = Struct(">Qiii")
TEMP_PRESSURE_COLUMNS = ("timestamp_us", "temperature", "pressure")
ACCEL_COLUMNS = ("timestamp_us", "x", "y", "z")
ACCESS_KEY = b"isu_pt"
ACCESS_GRANTED = b"granted"
GET_COMMAND = b"get"


def parse_packet(packet: bytes, fields: Struct):
    if len(packet) != fields.size + 1:
        return None

    payload = packet[:-1]
    if sum(payload) % 256 != packet[-1]:
        return None

    return fields.unpack(payload)
