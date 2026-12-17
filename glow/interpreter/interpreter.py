from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from time import sleep

from .errors import GlowError
from .nodes import Node, Program, Repeat, SetBrightness, SetColor, Switch, Wait
from .parser import Parser
from .semantic import validate
from .token import TokenType


DEVICE_LED_COUNT = 8


@dataclass
class Led:
    enabled: bool = False
    color: str = "#000000"
    brightness: int = 100

    def trace_line(self, index: int, time_ms: int) -> str:
        state = "on" if self.enabled else "off"
        return (
            f"{time_ms}ms: LED {index} {state}, "
            f"color {self.color}, brightness {self.brightness}%"
        )

    def effective_color(self) -> str:
        if not self.enabled:
            return "000000"

        components = bytes.fromhex(self.color[1:])
        return "".join(
            f"{(component * self.brightness + 50) // 100:02X}"
            for component in components
        )


def _encode_frame(leds: list[Led]) -> bytes:
    colors = [led.effective_color() for led in leds]
    colors.extend(["000000"] * (DEVICE_LED_COUNT - len(colors)))
    return ("F" + "".join(colors) + "\n").encode("ascii")


def _execution_order(statements: tuple[Node, ...]) -> Iterator[Node]:
    for statement in statements:
        if isinstance(statement, Repeat):
            if not statement.statements:
                continue
            count = int(Decimal(statement.count.value))
            for _ in range(count):
                yield from _execution_order(statement.statements)
        else:
            yield statement


def _states(
    program: Program, *, real_time: bool = False
) -> Iterator[tuple[int, list[Led], range | tuple[int, ...]]]:
    led_count = int(Decimal(program.led_count.value))
    leds = [Led() for _ in range(led_count)]
    time_ms = 0
    yield time_ms, leds, range(led_count)

    for statement in _execution_order(program.statements):
        if isinstance(statement, Wait):
            duration = int(Decimal(statement.duration.value))
            if statement.unit.type_ == TokenType.S:
                duration *= 1000
            if real_time and duration:
                sleep(duration / 1000)
            time_ms += duration
            continue

        if not isinstance(statement, (SetBrightness, SetColor, Switch)):
            raise NotImplementedError(
                f"Исполнение узла {type(statement).__name__} ещё не реализовано."
            )

        if statement.target.type_ == TokenType.ALL:
            indices = range(led_count)
        else:
            indices = (int(Decimal(statement.target.value)),)

        if isinstance(statement, Switch):
            for index in indices:
                leds[index].enabled = statement.enabled
        elif isinstance(statement, SetColor):
            color = statement.color.value.upper()
            for index in indices:
                leds[index].color = color
        else:
            brightness = int(Decimal(statement.brightness.value))
            for index in indices:
                leds[index].brightness = brightness

        yield time_ms, leds, indices


class Interpreter:
    def __init__(self):
        self.parser = Parser()

    def _parse(self, source: str) -> Program:
        program = self.parser.parse(source)
        validate(program)
        return program

    def run(self, source: str) -> list[str]:
        return self.execute(self._parse(source))

    def execute(self, program: Program) -> list[str]:
        trace = []
        for time_ms, leds, indices in _states(program):
            trace.extend(leds[index].trace_line(index, time_ms) for index in indices)
        return trace

    def frames(self, source: str, *, real_time: bool = False) -> Iterator[bytes]:
        program = self._parse(source)
        count = program.led_count
        if Decimal(count.value) > DEVICE_LED_COUNT:
            raise GlowError(
                "semantic",
                f"Устройство поддерживает не больше {DEVICE_LED_COUNT} светодиодов",
                count.pos,
            )
        return (
            _encode_frame(leds)
            for _, leds, _ in _states(program, real_time=real_time)
        )
