"""Puzzle definitions and file locations shared by every searcher."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _output_dir():
    """All runtime files (found keys, kangaroo DP store) go here.

    From a source checkout: <project>/output (git-ignored). In the installed app the program
    folder may not be writable, so: %LOCALAPPDATA%/BTCPuzzle/output. BTCPUZZLE_OUTPUT overrides both.
    """
    if os.environ.get("BTCPUZZLE_OUTPUT"):
        return Path(os.environ["BTCPUZZLE_OUTPUT"])
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "BTCPuzzle" / "output"
    return PROJECT_ROOT / "output"


OUTPUT_DIR = _output_dir()

# Odds of winning the EuroMillions jackpot with one ticket, used as a sanity yardstick.
EUROMILLIONS_ODDS = 139_838_160


@dataclass(frozen=True)
class Puzzle:
    """Puzzle #N: the private key lies in [2^(N-1), 2^N)."""

    number: int
    address: str
    pubkey: Optional[str] = None      # compressed public key (hex), known only if coins were ever spent
    known_key: Optional[int] = None   # answer of an already-solved puzzle, used for self-tests

    @property
    def lo(self) -> int:
        return 1 << (self.number - 1)

    @property
    def hi(self) -> int:
        """Exclusive upper bound of the key range."""
        return 1 << self.number

    @property
    def space(self) -> int:
        return self.hi - self.lo


PUZZLES = {
    # Already solved; used only to self-test the brute-force searchers.
    20: Puzzle(20, "1HsMJxNiV7TLxmoF6uJNkydxPFDog4NQum", known_key=0xD2C55),
    # Unsolved, public key NOT exposed -> brute force over hash160 is the only option.
    71: Puzzle(71, "1PWo3JeB9jrGwfHDNpdGK54CRas7fsVzXU"),
    # Unsolved, public key exposed on chain -> Pollard's kangaroo applies.
    140: Puzzle(140, "1QKBaU6WAeycb3DbKbLBkX7vJiaS8r42Xo",
                pubkey="031f6a332d3c5c4f2de2378c012f429cd109ba07d69690c6c701b6bb87860d6640"),
}
