"""Stopping a search and talking to the desktop app.

The desktop app (``btcpuzzle.gui``) runs every command as a child process with
``BTCPUZZLE_GUI=1`` in the environment. In that mode:

* a line ``stop`` on stdin (or stdin being closed, e.g. because the app died) asks the
  search to stop cleanly, exactly like Ctrl+C does in a terminal;
* :func:`emit` writes machine-readable events as lines ``@@{json}`` next to the normal
  console output, so the app can fill its dashboard without parsing English text.

Outside the app (plain terminal use) stdin is not touched and :func:`emit` prints nothing.
"""

import json
import os
import signal
import sys
import threading
import time

GUI = os.environ.get("BTCPUZZLE_GUI") == "1"
EVENT_PREFIX = "@@"


class StopFlag:
    """Truthy once a stop was requested. Safe to set from a signal handler or another thread."""

    def __init__(self):
        self._event = threading.Event()

    def set(self, *_):
        self._event.set()

    def __bool__(self):
        return self._event.is_set()


def stop_on_request():
    """Return a :class:`StopFlag` that is set by Ctrl+C / Ctrl+Break and, under the app, by stdin."""
    flag = StopFlag()
    signal.signal(signal.SIGINT, flag.set)
    if hasattr(signal, "SIGBREAK"):          # Windows: Ctrl+Break
        signal.signal(signal.SIGBREAK, flag.set)
    if GUI:
        threading.Thread(target=_watch_stdin, args=(flag,), daemon=True).start()
    return flag


def _watch_stdin(flag):
    if os.name == "nt":
        _poll_stdin_windows(flag)
        return
    try:
        for line in sys.stdin:
            if line.strip() == "stop":
                break
    except (OSError, ValueError):
        pass
    flag.set()


def _poll_stdin_windows(flag):
    """Like _watch_stdin, but never leaves a read pending on the pipe.

    On Windows a blocking read on an inherited pipe also blocks every child process that
    touches the same handle while starting (multiprocessing workers, nvidia-smi), so only
    read when PeekNamedPipe says that data is waiting.
    """
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.PeekNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                       ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    try:
        fd = sys.stdin.fileno()
        handle = msvcrt.get_osfhandle(fd)
    except (AttributeError, OSError, ValueError):
        return                                  # no stdin at all: nothing to watch
    avail = wintypes.DWORD()
    received = b""
    while not flag:
        if not kernel32.PeekNamedPipe(handle, None, 0, None, ctypes.byref(avail), None):
            if ctypes.get_last_error() == 109:  # ERROR_BROKEN_PIPE: the app closed stdin or died
                break
            return                              # stdin is not a pipe (e.g. a console): don't watch
        if avail.value:
            received += os.read(fd, avail.value)
            if b"stop" in received:
                break
        time.sleep(0.2)
    flag.set()


def emit(kind, **data):
    """Send one event to the desktop app (no-op in a terminal)."""
    if GUI:
        print(EVENT_PREFIX + json.dumps({"type": kind, **data}), flush=True)
