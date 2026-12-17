from dataclasses import dataclass

from .token import Token


class Node:
    """Базовый узел синтаксического дерева Glow."""


@dataclass(frozen=True)
class Program(Node):
    led_count: Token
    statements: tuple[Node, ...] = ()


@dataclass(frozen=True)
class Switch(Node):
    target: Token
    enabled: bool


@dataclass(frozen=True)
class SetColor(Node):
    target: Token
    color: Token


@dataclass(frozen=True)
class SetBrightness(Node):
    target: Token
    brightness: Token


@dataclass(frozen=True)
class Wait(Node):
    duration: Token
    unit: Token


@dataclass(frozen=True)
class Repeat(Node):
    count: Token
    statements: tuple[Node, ...]
