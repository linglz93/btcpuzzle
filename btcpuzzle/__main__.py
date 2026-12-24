"""Command-line dispatcher: ``python -m btcpuzzle <command> [options]``.

Each command lives in its own module and is imported lazily, so the CPU searcher
works without numpy / pyopencl installed.
"""

import importlib
import sys

COMMANDS = {
    "brute-cpu": ("btcpuzzle.brute_cpu", "Puzzle #71 brute force on the CPU (pure Python, no extra packages)"),
    "brute-gpu": ("btcpuzzle.brute_gpu", "Puzzle #71 brute force on the GPU (OpenCL)"),
    "kangaroo": ("btcpuzzle.kangaroo", "Puzzle #140 Pollard's kangaroo on the GPU (OpenCL)"),
    "prize": ("btcpuzzle.chain", "Check whether the #71 / #140 prizes are still unclaimed (online)"),
    "gui": ("btcpuzzle.gui.app", "Desktop app (needs PySide6)"),
}


def usage():
    lines = ["usage: python -m btcpuzzle <command> [options]", "", "commands:"]
    for name, (_, desc) in COMMANDS.items():
        lines.append(f"  {name:<11} {desc}")
    lines += ["", "Run 'python -m btcpuzzle <command> --help' for the options of a command,",
              "or 'python -m btcpuzzle --version' for the version."]
    return "\n".join(lines)


def main(argv=None):
    if sys.version_info < (3, 8):
        sys.exit("Python 3.8 or newer is required.")
    # When output is redirected on Windows the encoding may be cp1252; never crash on a
    # non-ASCII character (e.g. a file path in a localized folder) - escape it instead.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("-V", "--version"):
        from . import __version__
        print(f"btcpuzzle {__version__}")
        return 0
    if not argv or argv[0] in ("-h", "--help"):
        print(usage())
        return 0
    if argv[0] not in COMMANDS:
        print(f"unknown command: {argv[0]}\n\n{usage()}", file=sys.stderr)
        return 2
    module = importlib.import_module(COMMANDS[argv[0]][0])
    return module.main(argv[1:], prog=f"python -m btcpuzzle {argv[0]}")


if __name__ == "__main__":
    sys.exit(main())
