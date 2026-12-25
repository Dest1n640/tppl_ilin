import argparse
import os
import sys
from pathlib import Path

from .errors import GlowError, SemanticErrors
from .interpreter import Interpreter


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Интерпретатор Glow")
    parser.add_argument("filename", metavar="PROGRAM", help="путь к программе Glow")
    parser.add_argument("--device", metavar="PORT", help="путь к последовательному порту")
    parser.add_argument(
        "--baud",
        type=int,
        choices=(9600, 19200, 38400, 57600, 115200),
        help="скорость последовательного порта в бодах (по умолчанию 115200)",
    )
    args = parser.parse_args(argv)
    if args.baud is not None and args.device is None:
        parser.error("для --baud нужно указать --device")

    filename = args.filename
    try:
        source = Path(filename).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        print(f"{filename}: не удалось прочитать файл: {error}", file=sys.stderr)
        return 1

    try:
        interpreter = Interpreter()
        if args.device is not None:
            frames = interpreter.frames(source, real_time=True)
            if os.name != "posix":
                raise OSError("Режим устройства поддерживается на Unix")
            from .device import open_port, send_frame

            with open_port(args.device, baud=args.baud) as port:
                for number, frame in enumerate(frames, start=1):
                    try:
                        send_frame(port, frame)
                    except OSError as error:
                        raise OSError(f"кадр {number}: {error}") from error
            return 0

        trace = interpreter.run(source)
    except GlowError as error:
        errors = error.errors if isinstance(error, SemanticErrors) else (error,)
        for diagnostic in errors:
            line = source.count("\n", 0, diagnostic.pos) + 1
            column = diagnostic.pos - source.rfind("\n", 0, diagnostic.pos)
            print(f"{filename}:{line}:{column}: {diagnostic}", file=sys.stderr)
        return 1
    except NotImplementedError as error:
        print(error, file=sys.stderr)
        return 1
    except OSError as error:
        print(f"{args.device or filename}: {error}", file=sys.stderr)
        return 1

    for line in trace:
        print(line)
    return 0
