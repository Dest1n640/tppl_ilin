from dataclasses import dataclass
from enum import Enum, auto


class TokenType(Enum):
    LEDS = auto()
    SET = auto()
    ALL = auto()
    COLOR = auto()
    BRIGHTNESS = auto()
    ON = auto()
    OFF = auto()
    WAIT = auto()
    REPEAT = auto()
    MS = auto()
    S = auto()
    INTEGER = auto()
    COLOR_LITERAL = auto()
    SEMICOLON = auto()
    LBRACE = auto()
    RBRACE = auto()
    PERCENT = auto()
    EOF = auto()


@dataclass(frozen=True)
class Token:
    type_: TokenType
    value: str
    pos: int
