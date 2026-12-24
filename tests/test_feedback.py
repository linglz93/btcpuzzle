"""Tests of the feedback client against a local stand-in for the Apps Script relay."""

import json
import os
import re
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from btcpuzzle import feedback


class FakeRelay(BaseHTTPRequestHandler):
    received = []
    answer = {"ok": True}

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        FakeRelay.received.append(json.loads(body))
        out = json.dumps(FakeRelay.answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


class TestFeedback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeRelay)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/exec"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeRelay.received.clear()
        FakeRelay.answer = {"ok": True}
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [mock.patch.dict(os.environ, {"BTCPUZZLE_FEEDBACK_URL": self.url,
                                                     "BTCPUZZLE_FEEDBACK_TOKEN": "secret"}),
                        mock.patch.object(feedback, "FEEDBACK_DIR", Path(self.tmp.name))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_ticket_id_format(self):
        tid = feedback.new_ticket_id(0)
        self.assertRegex(tid, r"^BP-\d{8}-\d{6}-[A-Z2-9]{4}$")
        self.assertNotEqual(feedback.new_ticket_id(0), feedback.new_ticket_id(0))  # random suffix

    def test_check(self):
        self.assertEqual(feedback.check("Li", "li@example.com", "", "hello"), [])
        self.assertEqual(feedback.check("Li", "li@example.com", "+33 6 12 34 56 78", "hello"), [])
        self.assertEqual(feedback.check("", "nope", "abc", " "), ["name", "email", "phone", "message"])

    def test_send_success(self):
        tid = feedback.send("Li", "li@example.com", "", "hello 你好", lang="zh")
        sent = FakeRelay.received[0]
        self.assertEqual(sent["id"], tid)
        self.assertEqual(sent["token"], "secret")
        self.assertEqual(sent["message"], "hello 你好")
        copy = Path(self.tmp.name) / f"{tid}.txt"
        self.assertIn("hello 你好", copy.read_text(encoding="utf-8"))

    def test_relay_refusal(self):
        FakeRelay.answer = {"ok": False, "error": "busy"}
        with self.assertRaises(feedback.SendError) as ctx:
            feedback.send("Li", "li@example.com", "", "hello")
        self.assertEqual(ctx.exception.code, "rejected")
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])   # no local copy of unsent messages

    def test_not_configured(self):
        with mock.patch.dict(os.environ, {"BTCPUZZLE_FEEDBACK_URL": ""}), \
                mock.patch.object(feedback, "CONFIG_FILE", Path(self.tmp.name) / "missing.json"):
            with self.assertRaises(feedback.SendError) as ctx:
                feedback.send("Li", "li@example.com", "", "hello")
        self.assertEqual(ctx.exception.code, "not_configured")

    def test_plain_http_refused(self):
        with mock.patch.dict(os.environ, {"BTCPUZZLE_FEEDBACK_URL": "http://example.com/exec"}):
            self.assertEqual(feedback.endpoint(), (None, None))

    def test_no_email_address_in_sources(self):
        # The author's address must live only in the relay's Script Properties.
        root = Path(feedback.__file__).resolve().parent.parent
        pattern = re.compile(r"[\w.+-]+@gmail\.com", re.I)
        for path in list((root / "btcpuzzle").rglob("*.py")) + list((root / "packaging").rglob("*.*")):
            if path.suffix in (".py", ".gs", ".iss", ".ps1", ".spec", ".txt"):
                found = [m for m in pattern.findall(path.read_text(encoding="utf-8-sig", errors="ignore"))
                         if m.lower() != "you@gmail.com"]           # documentation placeholder
                self.assertEqual(found, [], path)


if __name__ == "__main__":
    unittest.main()
