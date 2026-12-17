from collections.abc import Iterator
from decimal import Decimal, localcontext

from .errors import GlowError, SemanticErrors
from .nodes import Node, Program, Repeat, SetBrightness, SetColor, Switch, Wait
from .token import TokenType


MAX_WAIT_MS = (1 << 31) - 1


def _walk(statements: tuple[Node, ...]) -> Iterator[Node]:
    for statement in statements:
        yield statement
        if isinstance(statement, Repeat):
            yield from _walk(statement.statements)


def validate(program: Program) -> None:
    count = program.led_count
    led_count = Decimal(count.value)
    errors = []
    if led_count <= 0:
        errors.append(GlowError(
            "semantic", "Количество светодиодов должно быть больше нуля", count.pos
        ))

    for statement in _walk(program.statements):
        if led_count > 0 and isinstance(statement, (SetBrightness, SetColor, Switch)):
            target = statement.target
            if target.type_ != TokenType.ALL and not 0 <= Decimal(target.value) < led_count:
                with localcontext() as context:
                    context.prec = len(count.value)
                    last_index = led_count - 1

                errors.append(GlowError(
                    "semantic",
                    f"Индекс светодиода {target.value} вне диапазона 0..{last_index}",
                    target.pos,
                ))

        if isinstance(statement, SetBrightness):
            brightness = statement.brightness
            if not 0 <= Decimal(brightness.value) <= 100:
                errors.append(GlowError(
                    "semantic",
                    f"Яркость {brightness.value}% вне диапазона 0-100%",
                    brightness.pos,
                ))
        elif isinstance(statement, Wait):
            duration = statement.duration
            limit = (
                MAX_WAIT_MS // 1000 if statement.unit.type_ == TokenType.S else MAX_WAIT_MS
            )
            if not 0 <= Decimal(duration.value) <= limit:
                errors.append(GlowError(
                    "semantic",
                    f"Длительность {duration.value}{statement.unit.value} "
                    f"вне диапазона 0..{MAX_WAIT_MS} мс",
                    duration.pos,
                ))

    if errors:
        raise SemanticErrors(errors)
