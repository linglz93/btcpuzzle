"""Entry point of BTCPuzzle.exe, the desktop app."""

import sys

if __name__ == "__main__":
    from btcpuzzle.gui.app import main
    sys.exit(main())
