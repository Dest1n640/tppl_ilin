from pathlib import Path
import subprocess
import sys

import pytest

from interpreter.cli import main


@pytest.mark.parametrize(
    ("source", "stdout", "diagnostic"),
    [
        pytest.param("BEGIN END.", "{}\n", "", id="empty-block"),
        pytest.param("Begin ; ; eNd.", "{}\n", "", id="empty-statements"),
        pytest.param(
            "BEGIN y := 2 / 2 - 2 + 3 * ((1 + 1) + (1 + 1)); x := 2 + 3 * (2 + 3) END.",
            '{"x": 17, "y": 11.0}\n', "", id="arithmetic-and-sorted-keys",
        ),
        pytest.param(
            "BEGIN a := -7 / 2; b := +3 * -2; c := 10 - 3 - 2; d := 8 / 4 / 2 END.",
            '{"a": -3.5, "b": -6, "c": 5, "d": 1.0}\n', "", id="unary-and-associativity",
        ),
        pytest.param(
            "BEGIN a := 1.5; b := a * 2; c := 1 / 4; d := a + 1; e := 4 / 2 END.",
            '{"a": 1.5, "b": 3.0, "c": 0.25, "d": 2.5, "e": 2.0}\n',
            "", id="real-numbers",
        ),
        pytest.param(
            "BEGIN ; x:=1;; BEGIN x := x + 1; y := 10 END; z := x; END.",
            '{"x": 2, "z": 2}\n', "", id="nested-block-and-outer-assignment",
        ),
        pytest.param(
            "BEGIN\n\tx := 1; X := 2; _ := x + X;\nEND.",
            '{"X": 2, "_": 3, "x": 1}\n', "", id="case-sensitive-identifiers",
        ),
        pytest.param(
            "BEGIN\n  x := 2 ^ 3\nEND.", "", ":2:10: lexical: bad token '^'",
            id="power-removed",
        ),
        pytest.param(
            "BEGIN\n  x : = 1\nEND.", "", ":2:5: lexical: bad token ':'", id="split-assignment",
        ),
        pytest.param(
            "BEGIN x := 1 @ 2 END.", "", ":1:14: lexical: bad token '@'", id="invalid-symbol",
        ),
        pytest.param(
            "BEGIN\n  x := 1\n  y := 2\nEND.", "", ":3:3: syntax: expected ';'",
            id="missing-semicolon",
        ),
        pytest.param(
            "BEGIN x 1 END.", "", ":1:9: syntax: expected ASSIGN", id="missing-assign",
        ),
        pytest.param(
            "BEGIN x := .5 END.", "", ":1:12: syntax: invalid factor", id="leading-dot",
        ),
        pytest.param(
            "BEGIN x := 5. END.", "", ":1:13: syntax: expected END", id="trailing-dot-in-number",
        ),
        pytest.param(
            "BEGIN x := (1 + 2 END.", "", ":1:19: syntax: expected RPAREN", id="unclosed-parenthesis",
        ),
        pytest.param(
            "BEGIN\n  x := 1", "", ":2:9: syntax: expected END", id="premature-eof",
        ),
        pytest.param(
            "BEGIN END", "", ":1:10: syntax: expected DOT", id="missing-final-dot",
        ),
        pytest.param(
            "BEGIN END..", "", ":1:11: syntax: unexpected token '.'", id="extra-token",
        ),
        pytest.param(
            "BEGIN\n  x := y + 1\nEND.", "", ":2:8: runtime: undefined variable 'y'",
            id="undefined-variable",
        ),
        pytest.param(
            "BEGIN BEGIN y := 1 END; x := y END.", "", ":1:30: runtime: undefined variable 'y'",
            id="local-variable-expired",
        ),
        pytest.param(
            "BEGIN\n  x := 1 / 0\nEND.", "", ":2:12: runtime: division by zero",
            id="zero-divisor",
        ),
        pytest.param(
            "BEGIN\n  x := 1 / (0.0)\nEND.", "", ":2:12: runtime: division by zero",
            id="real-zero-divisor",
        ),
    ],
)
def test_program(source, stdout, diagnostic, tmp_path, capsys):
    filename = tmp_path / "program.pas"
    filename.write_text(source, encoding="utf-8")

    exit_code = main([str(filename)])
    captured = capsys.readouterr()

    assert exit_code == (1 if diagnostic else 0)
    assert captured.out == stdout
    assert captured.err == (f"{filename}{diagnostic}\n" if diagnostic else "")


@pytest.mark.parametrize("args", [[], ["one.pas", "two.pas"]])
def test_invalid_arguments(args, capsys):
    assert main(args) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Usage: python main.py path/to/program.pas\n"


@pytest.mark.parametrize("contents", [None, b"\xff"], ids=["missing", "invalid-utf8"])
def test_unreadable_file(contents, tmp_path, capsys):
    filename = tmp_path / "program.pas"
    if contents is not None:
        filename.write_bytes(contents)

    assert main([str(filename)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith(f"{filename}: unable to read file:")


def test_script_entrypoint(tmp_path):
    script = Path(__file__).resolve().parents[1] / "main.py"
    filename = tmp_path / "program with spaces.pas"
    filename.write_text("BEGIN x := 5 END.", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(script), str(filename)], capture_output=True, text=True, timeout=5,
    )

    assert (result.returncode, result.stdout, result.stderr) == (0, '{"x": 5}\n', "")
