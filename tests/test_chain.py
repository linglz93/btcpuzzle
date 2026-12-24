"""Prize check against a fake Esplora explorer on 127.0.0.1 (no internet needed)."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from btcpuzzle import chain

REPLIES = {
    "there": {"chain_stats": {"funded_txo_sum": 710198782, "spent_txo_sum": 0, "tx_count": 9},
              "mempool_stats": {"funded_txo_sum": 0, "spent_txo_sum": 0, "tx_count": 0}},
    "moving": {"chain_stats": {"funded_txo_sum": 710198782, "spent_txo_sum": 0, "tx_count": 9},
               "mempool_stats": {"funded_txo_sum": 0, "spent_txo_sum": 710198782, "tx_count": 1}},
    "gone": {"chain_stats": {"funded_txo_sum": 710198782, "spent_txo_sum": 710198782, "tx_count": 10},
             "mempool_stats": {"funded_txo_sum": 0, "spent_txo_sum": 0, "tx_count": 0}},
}


class Explorer(BaseHTTPRequestHandler):
    def do_GET(self):                       # /api/address/<state>
        body = json.dumps(REPLIES[self.path.rsplit("/", 1)[1]]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ChainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Explorer)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/api"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_states(self):
        for state in REPLIES:
            b = chain.balance(state, sources=(("fake", self.base),))
            self.assertEqual(b.state, state)
            self.assertEqual(b.source, "fake")
        self.assertEqual(chain.balance("there", sources=(("fake", self.base),)).confirmed, 710198782)

    def test_fallback_and_failure(self):
        dead = ("dead", "http://127.0.0.1:9/api")       # nothing listens on the discard port
        b = chain.balance("there", sources=(dead, ("fake", self.base)), timeout=2)
        self.assertEqual(b.source, "fake")
        with self.assertRaises(chain.ChainError):
            chain.balance("there", sources=(dead,), timeout=2)

    def test_btc(self):
        self.assertEqual(chain.btc(710000000), "7.1")
        self.assertEqual(chain.btc(1400002880), "14.0000288")
        self.assertEqual(chain.btc(0), "0")


if __name__ == "__main__":
    unittest.main()
