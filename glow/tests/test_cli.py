from unittest.mock import patch

import pytest

from interpreter.cli import main
from interpreter.lexer import Lexer
from interpreter.token import Token, TokenType


@pytest.mark.parametrize(
    ("source", "stdout", "diagnostics"),
    [
        pytest.param(
            "leds 1;",
            "0ms: LED 0 off, color #000000, brightness 100%\n",
            (),
            id="header-only",
        ),
        pytest.param(
            "leds 9; on 8;",
            "".join(
                f"0ms: LED {index} off, color #000000, brightness 100%\n"
                for index in range(9)
            ) + "0ms: LED 8 on, color #000000, brightness 100%\n",
            (),
            id="declare-more-than-eight-leds",
        ),
        pytest.param(
            "leds 1;\n  on @;",
            "",
            (":2:6: Недопустимый символ '@'",),
            id="invalid-character",
        ),
        pytest.param(
            "leds 1;\nWAIT 1ms;",
            "",
            (":2:1: Неизвестное слово 'WAIT'",),
            id="uppercase-keyword",
        ),
        pytest.param(
            "leds 1;\nset all color #Ff00;",
            "",
            (":2:15: Ожидается цвет в формате #RRGGBB",),
            id="short-color",
        ),
        pytest.param(
            "leds 1;\nset all color #ff00000;",
            "",
            (":2:15: Ожидается цвет в формате #RRGGBB",),
            id="long-color",
        ),
        pytest.param(
            "leds 1;\nset all color #FF00GG;",
            "",
            (":2:15: Ожидается цвет в формате #RRGGBB",),
            id="non-hex-color",
        ),
        pytest.param("wait 1ms;", "", (":1:1: Ожидалось 'leds'",), id="missing-header"),
        pytest.param("leds ;", "", (":1:6: Ожидалось целое число",), id="missing-count"),
        pytest.param(
            "leds 1;\non 0\noff all;",
            "",
            (":3:1: Ожидалось ';'",),
            id="missing-semicolon",
        ),
        pytest.param(
            "leds 1;\non;",
            "",
            (":2:3: Ожидалось целое число или 'all'",),
            id="missing-target",
        ),
        pytest.param(
            "leds 1;\nwait 100;",
            "",
            (":2:9: Ожидалась единица времени 'ms' или 's'",),
            id="missing-time-unit",
        ),
        pytest.param(
            "leds 1;\nset 0 brightness 10;",
            "",
            (":2:20: Ожидалось '%'",),
            id="missing-percent",
        ),
        pytest.param(
            "leds 1;\nrepeat 2 {\n  on 0;\n",
            "",
            (":4:1: Ожидалось закрытие блока repeat символом '}'",),
            id="unclosed-repeat",
        ),
        pytest.param(
            "leds 0;",
            "",
            (":1:6: Количество светодиодов должно быть больше нуля",),
            id="zero-led-count",
        ),
        pytest.param(
            "leds 9;\noff 9;",
            "",
            (":2:5: Индекс светодиода 9 вне диапазона 0..8",),
            id="index-equals-declared-count",
        ),
        pytest.param(
            "leds 3;\nset 5 brightness 150%;",
            "",
            (
                ":2:5: Индекс светодиода 5 вне диапазона 0..2",
                ":2:18: Яркость 150% вне диапазона 0-100%",
            ),
            id="invalid-index-and-brightness",
        ),
        pytest.param(
            "leds 1;\nrepeat 0 {\n  repeat 2 {\n    set all brightness 101%;\n    off 1;\n  }\n}",
            "",
            (
                ":4:24: Яркость 101% вне диапазона 0-100%",
                ":5:9: Индекс светодиода 1 вне диапазона 0..0",
            ),
            id="validate-nested-body-of-repeat-zero",
        ),
        pytest.param(
            "leds 1;\non 0;\nwait 2147483648ms;\nwait 2147484s;",
            "",
            (
                ":3:6: Длительность 2147483648ms вне диапазона 0..2147483647 мс",
                ":4:6: Длительность 2147484s вне диапазона 0..2147483647 мс",
            ),
            id="wait-exceeds-limit-in-both-units",
        ),
        pytest.param(
            "leds 2; set all color #00aaff; set 0 brightness 0%; "
            "set 0 brightness 75%; on all; off 0; on 0; off all;",
            "0ms: LED 0 off, color #000000, brightness 100%\n"
            "0ms: LED 1 off, color #000000, brightness 100%\n"
            "0ms: LED 0 off, color #00AAFF, brightness 100%\n"
            "0ms: LED 1 off, color #00AAFF, brightness 100%\n"
            "0ms: LED 0 off, color #00AAFF, brightness 0%\n"
            "0ms: LED 0 off, color #00AAFF, brightness 75%\n"
            "0ms: LED 0 on, color #00AAFF, brightness 75%\n"
            "0ms: LED 1 on, color #00AAFF, brightness 100%\n"
            "0ms: LED 0 off, color #00AAFF, brightness 75%\n"
            "0ms: LED 0 on, color #00AAFF, brightness 75%\n"
            "0ms: LED 0 off, color #00AAFF, brightness 75%\n"
            "0ms: LED 1 off, color #00AAFF, brightness 100%\n",
            (),
            id="all-and-retained-led-settings",
        ),
        pytest.param(
            "leds 1; repeat 1 {} repeat 0 { set all brightness 10%; wait 7s; on all; } "
            "repeat 2 { on all; repeat 2 { wait 250ms; } off all; wait 1 s; } "
            "wait 0ms; on 0;",
            "0ms: LED 0 off, color #000000, brightness 100%\n"
            "0ms: LED 0 on, color #000000, brightness 100%\n"
            "500ms: LED 0 off, color #000000, brightness 100%\n"
            "1500ms: LED 0 on, color #000000, brightness 100%\n"
            "2000ms: LED 0 off, color #000000, brightness 100%\n"
            "3000ms: LED 0 on, color #000000, brightness 100%\n",
            (),
            id="nested-repeat-accumulates-time",
        ),
        pytest.param(
            "leds 1; wait 2147483647ms; on 0; wait 2147483s; off 0;",
            "0ms: LED 0 off, color #000000, brightness 100%\n"
            "2147483647ms: LED 0 on, color #000000, brightness 100%\n"
            "4294966647ms: LED 0 off, color #000000, brightness 100%\n",
            (),
            id="wait-limit-applies-to-each-command",
        ),
    ],
)
def test_program(source, stdout, diagnostics, tmp_path, capsys):
    filename = tmp_path / "program.glow"
    filename.write_text(source, encoding="utf-8")

    with patch("interpreter.interpreter.sleep", side_effect=AssertionError("Real delay")):
        exit_code = main([str(filename)])
    captured = capsys.readouterr()

    assert exit_code == (1 if diagnostics else 0)
    assert captured.out == stdout
    assert captured.err == "".join(f"{filename}{line}\n" for line in diagnostics)


def test_tokens():
    lexer = Lexer()
    lexer.init("// RGB\nleds 2;\nset all color #aBc123;\nwait 500ms; wait 1 s;")
    expected = [
        Token(TokenType.LEDS, "leds", 7),
        Token(TokenType.INTEGER, "2", 12),
        Token(TokenType.SEMICOLON, ";", 13),
        Token(TokenType.SET, "set", 15),
        Token(TokenType.ALL, "all", 19),
        Token(TokenType.COLOR, "color", 23),
        Token(TokenType.COLOR_LITERAL, "#aBc123", 29),
        Token(TokenType.SEMICOLON, ";", 36),
        Token(TokenType.WAIT, "wait", 38),
        Token(TokenType.INTEGER, "500", 43),
        Token(TokenType.MS, "ms", 46),
        Token(TokenType.SEMICOLON, ";", 48),
        Token(TokenType.WAIT, "wait", 50),
        Token(TokenType.INTEGER, "1", 55),
        Token(TokenType.S, "s", 57),
        Token(TokenType.SEMICOLON, ";", 58),
        Token(TokenType.EOF, "", 59),
    ]

    assert [lexer.next() for _ in expected] == expected


@pytest.mark.parametrize(
    "args",
    [
        ["--baud", "9600"],
        ["--device", "/dev/missing", "--baud", "12345"],
    ],
)
def test_invalid_baud_arguments(args, capsys):
    with pytest.raises(SystemExit) as error:
        main(["program.glow", *args])

    assert error.value.code == 2
    assert "--baud" in capsys.readouterr().err
