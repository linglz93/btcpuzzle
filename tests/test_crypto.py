"""Unit tests for the host-side crypto helpers. Run with: python -m unittest discover -s tests -v"""

import unittest

from btcpuzzle.config import PUZZLES
from btcpuzzle.crypto import (G, P, address_to_hash160, compress_point, decompress_pubkey, ec_add, ec_mul,
                              hash160, hash160_of_key, hash160_to_address, wif_compressed)


class TestCurve(unittest.TestCase):
    def test_generator_on_curve(self):
        x, y = G
        self.assertEqual((y * y - x ** 3 - 7) % P, 0)

    def test_mul_matches_repeated_add(self):
        pt = None
        for k in range(1, 20):
            pt = ec_add(pt, G)
            self.assertEqual(ec_mul(k), pt)

    def test_compress_roundtrip(self):
        for k in (1, 2, 12345, 2**70 + 99):
            pt = ec_mul(k)
            self.assertEqual(decompress_pubkey(compress_point(pt).hex()), pt)


class TestKeys(unittest.TestCase):
    # Well-known vectors for private key 1.
    def test_key_one_address(self):
        self.assertEqual(hash160_of_key(1).hex(), "751e76e8199196d454941c45d1b3a323f1433bd6")
        self.assertEqual(hash160_to_address(hash160_of_key(1)), "1BgGZ9tcN4rm9KBzDn7KprQz87SZ26SAMH")

    def test_key_one_wif(self):
        self.assertEqual(wif_compressed(1), "KwDiBf89QgGbjEhKnhXJuH7LrciVrZi3qYjgd9M7rFU73sVHnoWn")

    def test_bad_checksum_rejected(self):
        addr = PUZZLES[71].address
        broken = addr[:-1] + ("1" if addr[-1] != "1" else "2")
        with self.assertRaises(ValueError):
            address_to_hash160(broken)


class TestPuzzles(unittest.TestCase):
    def test_solved_puzzle_20(self):
        p = PUZZLES[20]
        self.assertTrue(p.lo <= p.known_key < p.hi)
        self.assertEqual(hash160_of_key(p.known_key), address_to_hash160(p.address))

    def test_puzzle_140_pubkey_matches_address(self):
        p = PUZZLES[140]
        self.assertEqual(hash160(bytes.fromhex(p.pubkey)), address_to_hash160(p.address))
        decompress_pubkey(p.pubkey)  # must be on the curve

    def test_ranges(self):
        p = PUZZLES[71]
        self.assertEqual((p.lo, p.hi), (2**70, 2**71))


if __name__ == "__main__":
    unittest.main()
