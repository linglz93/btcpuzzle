"""Runs one btcpuzzle command as a child process and turns its output into Qt signals.

The search code runs in its own process (``btcpuzzle-cli.exe`` in the installed app,
``python -m btcpuzzle`` from source). A GPU driver error or a hung kernel therefore never
freezes or crashes the window, and the CLI and the app share exactly the same code.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from ..config import PROJECT_ROOT
from ..control import EVENT_PREFIX

STOP_GRACE_MS = 15_000          # after "stop", wait this long for a clean exit before killing
CREATE_NO_WINDOW = 0x08000000   # Windows: no console window for the child


def worker_command():
    """The command line that starts the CLI, without the sub-command."""
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).with_name("btcpuzzle-cli.exe"))]
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").exists():
        exe = exe.with_name("python.exe")      # pythonw has no usable stdout
    return [str(exe), "-m", "btcpuzzle"]


class Task(QObject):
    """At most one running command. Emits every console line and every ``@@{json}`` event."""

    line = Signal(str)
    event = Signal(object)          # dict
    finished = Signal(int, bool)    # exit code, True if the user asked it to stop
    _exited = Signal(int)           # from the reader thread to the GUI thread

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc = None
        self.stopping = False
        self._kill_timer = QTimer(self, singleShot=True, interval=STOP_GRACE_MS)
        self._kill_timer.timeout.connect(self.kill)
        self._exited.connect(self._on_exit)

    @property
    def running(self):
        return self.proc is not None

    def start(self, args):
        if self.running:
            raise RuntimeError("a task is already running")
        env = dict(os.environ, BTCPUZZLE_GUI="1", BTCPUZZLE_LANG="en",   # raw output (expert mode) stays English
                   PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        self.stopping = False
        self.proc = subprocess.Popen(
            worker_command() + [str(a) for a in args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            cwd=str(PROJECT_ROOT) if not getattr(sys, "frozen", False) else None,
            env=env, text=True, encoding="utf-8", errors="replace", bufsize=1,
            creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def _read(self, proc):
        for raw in proc.stdout:
            text = raw.rstrip("\r\n")
            if text.startswith(EVENT_PREFIX):
                try:
                    self.event.emit(json.loads(text[len(EVENT_PREFIX):]))
                    continue
                except ValueError:
                    pass
            self.line.emit(text)
        self._exited.emit(proc.wait())

    def _on_exit(self, code):
        self._kill_timer.stop()
        stopped = self.stopping
        self.proc = None
        self.stopping = False
        self.finished.emit(code, stopped)

    def stop(self):
        """Ask for a clean stop (same as Ctrl+C); kill if it hasn't exited after STOP_GRACE_MS."""
        if not self.running or self.stopping:
            return
        self.stopping = True
        try:
            self.proc.stdin.write("stop\n")
            self.proc.stdin.flush()
        except OSError:
            pass
        self._kill_timer.start()

    def kill(self):
        """Kill the child and everything it started (the CPU searcher runs worker processes)."""
        if not self.running:
            return
        self.stopping = True
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                           capture_output=True, creationflags=CREATE_NO_WINDOW)
        else:
            self.proc.kill()
