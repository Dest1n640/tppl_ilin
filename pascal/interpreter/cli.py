import json
from pathlib import Path
import sys

from .errors import PascalError
from .interpreter import Interpreter


def main(argv: list[str] | None = None) -> int:
  args = sys.argv[1:] if argv is None else argv
  if len(args) != 1:
    print("Usage: python main.py path/to/program.pas", file=sys.stderr)
    return 1

  filename = args[0]
  try:
    source = Path(filename).read_text(encoding="utf-8")
  except (OSError, UnicodeError) as error:
    print(f"{filename}: unable to read file: {error}", file=sys.stderr)
    return 1

  try:
    result = Interpreter().eval(source)
    output = json.dumps(result, sort_keys=True, allow_nan=False)
  except PascalError as error:
    line = source.count("\n", 0, error.pos) + 1
    column = error.pos - source.rfind("\n", 0, error.pos)
    print(f"{filename}:{line}:{column}: {error.category}: {error}", file=sys.stderr)
    return 1
  except (ValueError, OverflowError, RecursionError) as error:
    print(f"{filename}: runtime: {error}", file=sys.stderr)
    return 1

  print(output)
  return 0
