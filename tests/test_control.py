"""End-to-end tests of the desktop-app protocol (BTCPUZZLE_GUI=1): events on stdout, stop via stdin.

They run the real CPU searcher in a child process exactly like the app does, so they take a few
seconds. No GPU and no PySide6 needed.
"""

import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def start(*args):
    env = dict(os.environ, BTCPUZZLE_GUI="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    return subprocess.Popen([sys.executable, "-m", "btcpuzzle", *args], cwd=ROOT, env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8")


def events(output):
    return [json.loads(line[2:]) for line in output.splitlines() if line.startswith("@@")]


class TestAppProtocol(unittest.TestCase):
    def test_self_test_reports_pass(self):
        # stdin stays open (like in the app); worker processes must still start normally.
        proc = start("brute-cpu", "--test")
        try:
            out = proc.stdout.read()
            proc.wait(timeout=120)
        finally:
            proc.stdin.close()
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn({"type": "test", "ok": True}, events(out))

    def test_stop_line_stops_search(self):
        proc = start("brute-cpu", "--workers", "1")
        time.sleep(3)
        t0 = time.time()
        proc.stdin.write("stop\n")
        proc.stdin.flush()
        out = proc.stdout.read()
        proc.wait(timeout=30)
        proc.stdin.close()
        self.assertEqual(proc.returncode, 0, out)
        self.assertLess(time.time() - t0, 15, "search did not stop promptly")
        kinds = [e["type"] for e in events(out)]
        self.assertEqual(kinds[0], "start")
        self.assertEqual(kinds[-1], "progress")      # final summary

    def test_closed_stdin_stops_search(self):
        # If the app dies, its end of the pipe closes; the search must not run on as an orphan.
        proc = start("brute-cpu", "--workers", "1")
        time.sleep(3)
        proc.stdin.close()
        proc.stdout.read()
        self.assertEqual(proc.wait(timeout=30), 0)


if __name__ == "__main__":
    unittest.main()
