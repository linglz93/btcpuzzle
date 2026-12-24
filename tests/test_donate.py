"""The tip address shown in the app must be a well-formed Solana address (guards against typos)."""

import re
import unittest
from pathlib import Path

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
SOURCE = Path(__file__).resolve().parent.parent / "btcpuzzle" / "gui" / "donate.py"


def b58decode(text):
    n = 0
    for c in text:
        n = n * 58 + B58.index(c)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return b"\0" * (len(text) - len(text.lstrip("1"))) + raw


class DonateTest(unittest.TestCase):
    def test_solana_address(self):
        address = re.search(r'^SOLANA_ADDRESS = "([^"]+)"', SOURCE.read_text(encoding="utf-8"), re.M).group(1)
        self.assertEqual(address, "6Uh6YXj1VqJuDPhCnDoQzwVaJqnAvgSED9iCSX3Geii6")
        self.assertEqual(len(b58decode(address)), 32)      # an ed25519 public key
        self.assertTrue((SOURCE.parent / "assets" / "solana_qr.png").is_file())


if __name__ == "__main__":
    unittest.main()
