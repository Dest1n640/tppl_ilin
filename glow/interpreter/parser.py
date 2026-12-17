from .errors import GlowError
from .lexer import Lexer
from .nodes import Node, Program, Repeat, SetBrightness, SetColor, Switch, Wait
from .token import Token, TokenType


class Parser:
    def __init__(self):
        self._lexer = Lexer()

    def _expect(self, token_type: TokenType, expected: str) -> Token:
        token = self._current_token
        if token.type_ != token_type:
            raise GlowError("syntax", f"Ожидалось {expected}", token.pos)
        self._current_token = self._lexer.next()
        return token

    def _target(self) -> Token:
        if self._current_token.type_ == TokenType.ALL:
            return self._expect(TokenType.ALL, "'all'")
        return self._expect(TokenType.INTEGER, "целое число или 'all'")

    def _set(self) -> SetColor | SetBrightness:
        self._expect(TokenType.SET, "'set'")
        target = self._target()
        property_token = self._current_token

        statement: SetColor | SetBrightness
        if property_token.type_ == TokenType.COLOR:
            self._expect(TokenType.COLOR, "'color'")
            color = self._expect(TokenType.COLOR_LITERAL, "значение цвета #RRGGBB")
            statement = SetColor(target, color)
        elif property_token.type_ == TokenType.BRIGHTNESS:
            self._expect(TokenType.BRIGHTNESS, "'brightness'")
            brightness = self._expect(TokenType.INTEGER, "целое число")
            self._expect(TokenType.PERCENT, "'%'")
            statement = SetBrightness(target, brightness)
        else:
            raise GlowError(
                "syntax", "Ожидалось свойство 'color' или 'brightness'", property_token.pos
            )

        self._expect(TokenType.SEMICOLON, "';'")
        return statement

    def _wait(self) -> Wait:
        self._expect(TokenType.WAIT, "'wait'")
        duration = self._expect(TokenType.INTEGER, "целое число")
        unit = self._current_token
        if unit.type_ not in (TokenType.MS, TokenType.S):
            raise GlowError("syntax", "Ожидалась единица времени 'ms' или 's'", unit.pos)
        self._current_token = self._lexer.next()
        self._expect(TokenType.SEMICOLON, "';'")
        return Wait(duration, unit)

    def _repeat(self) -> Repeat:
        self._expect(TokenType.REPEAT, "'repeat'")
        count = self._expect(TokenType.INTEGER, "целое число")
        self._expect(TokenType.LBRACE, "'{'")
        statements = self._statements_until(TokenType.RBRACE)
        self._expect(TokenType.RBRACE, "закрытие блока repeat символом '}'")
        return Repeat(count, statements)

    def _statement(self) -> Node:
        command = self._current_token
        if command.type_ == TokenType.SET:
            return self._set()

        if command.type_ == TokenType.WAIT:
            return self._wait()

        if command.type_ == TokenType.REPEAT:
            return self._repeat()

        if command.type_ not in (TokenType.ON, TokenType.OFF):
            raise GlowError(
                "syntax",
                "Ожидалась команда 'set', 'on', 'off', 'wait' или 'repeat'",
                command.pos,
            )

        self._current_token = self._lexer.next()
        target = self._target()
        self._expect(TokenType.SEMICOLON, "';'")
        return Switch(target, enabled=command.type_ == TokenType.ON)

    def _statements_until(self, end: TokenType) -> tuple[Node, ...]:
        statements = []
        while self._current_token.type_ not in (end, TokenType.EOF):
            statements.append(self._statement())
        return tuple(statements)

    def parse(self, source: str) -> Program:
        self._lexer.init(source)
        self._current_token = self._lexer.next()

        self._expect(TokenType.LEDS, "'leds'")
        led_count = self._expect(TokenType.INTEGER, "целое число")
        self._expect(TokenType.SEMICOLON, "';'")

        try:
            statements = self._statements_until(TokenType.EOF)
        except RecursionError:
            raise GlowError(
                "syntax", "Слишком глубокая вложенность блоков repeat", self._current_token.pos
            ) from None
        return Program(led_count, statements)
