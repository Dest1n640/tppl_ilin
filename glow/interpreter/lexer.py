from string import digits, hexdigits

from .errors import GlowError
from .token import Token, TokenType


KEYWORDS = {
    "leds": TokenType.LEDS,
    "set": TokenType.SET,
    "all": TokenType.ALL,
    "color": TokenType.COLOR,
    "brightness": TokenType.BRIGHTNESS,
    "on": TokenType.ON,
    "off": TokenType.OFF,
    "wait": TokenType.WAIT,
    "repeat": TokenType.REPEAT,
    "ms": TokenType.MS,
    "s": TokenType.S,
}

SYMBOLS = {
    ";": TokenType.SEMICOLON,
    "{": TokenType.LBRACE,
    "}": TokenType.RBRACE,
    "%": TokenType.PERCENT,
}


class Lexer:
    def __init__(self):
        self.init("")

    def init(self, text: str) -> None:
        self._text = text
        self._pos = 0
        self._current_char = text[0] if text else None

    def _forward(self) -> None:
        self._pos += 1
        if self._pos < len(self._text):
            self._current_char = self._text[self._pos]
        else:
            self._current_char = None

    def _skip(self) -> None:
        while self._current_char is not None:
            if self._current_char.isspace():
                self._forward()
            elif self._text.startswith("//", self._pos):
                while self._current_char is not None and self._current_char not in "\r\n":
                    self._forward()
            else:
                break

    def _number(self) -> str:
        start = self._pos
        while self._current_char is not None and self._current_char in digits:
            self._forward()
        return self._text[start:self._pos]

    def _word(self) -> str:
        start = self._pos
        while self._current_char is not None and self._current_char.isalpha():
            self._forward()
        return self._text[start:self._pos]

    def _color(self) -> str:
        start = self._pos
        self._forward()
        while self._current_char is not None and self._current_char.isalnum():
            self._forward()

        value = self._text[start:self._pos]
        if len(value) != 7 or any(char not in hexdigits for char in value[1:]):
            raise GlowError("lexical", "Ожидается цвет в формате #RRGGBB", start)
        return value

    def next(self) -> Token:
        self._skip()
        start = self._pos
        char = self._current_char

        if char is None:
            return Token(TokenType.EOF, "", start)

        if char in SYMBOLS:
            self._forward()
            return Token(SYMBOLS[char], char, start)

        if char in digits:
            return Token(TokenType.INTEGER, self._number(), start)

        if char == "#":
            return Token(TokenType.COLOR_LITERAL, self._color(), start)

        if char.isalpha():
            word = self._word()
            token_type = KEYWORDS.get(word)
            if token_type is None:
                raise GlowError("lexical", f"Неизвестное слово {word!r}", start)
            return Token(token_type, word, start)

        raise GlowError("lexical", f"Недопустимый символ {char!r}", start)
