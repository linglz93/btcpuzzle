"""Entry point of btcpuzzle-cli.exe: the same commands as ``python -m btcpuzzle``.

The desktop app runs every search through this executable.
"""

import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()      # brute-cpu starts worker processes from this exe
    from btcpuzzle.__main__ import main
    sys.exit(main())
