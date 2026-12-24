"""The "you found it!" fanfare, synthesized at run time (no audio file, nothing to license).

A rising arpeggio, a bright held chord and a sprinkle of high "coin" notes, about 3 seconds.
Played asynchronously with the standard-library winsound on Windows; elsewhere a system beep.
"""

from __future__ import annotations

import math
import random
import struct
import tempfile
import wave
from pathlib import Path

RATE = 22050
_path = None


def _note(freq, start, length, volume, buf, decay=3.0):
    """Add a soft bell-like tone (fundamental + two harmonics) to ``buf``."""
    i0, n = int(start * RATE), int(length * RATE)
    attack = int(0.012 * RATE)
    for i in range(n):
        if i0 + i >= len(buf):
            break
        x = i / RATE
        env = min(1.0, i / attack) * math.exp(-decay * x)
        w = 2 * math.pi * freq * x
        buf[i0 + i] += volume * env * (math.sin(w) + 0.35 * math.sin(2 * w) + 0.12 * math.sin(3 * w))


def fanfare_samples():
    total = 3.2
    buf = [0.0] * int(total * RATE)
    c5, e5, g5, c6, e6, g6 = 523.25, 659.25, 783.99, 1046.5, 1318.5, 1568.0
    for k, f in enumerate((c5, e5, g5, c6)):                 # rising arpeggio
        _note(f, 0.11 * k, 0.5, 0.30, buf, decay=4.0)
    for f in (c5, e5, g5, c6):                               # held chord
        _note(f, 0.50, 2.6, 0.20, buf, decay=1.2)
    _note(e6, 0.62, 0.6, 0.18, buf, decay=4.0)
    _note(g6, 0.74, 0.8, 0.18, buf, decay=3.5)
    rnd = random.Random(71)                                  # same sparkle every time
    for k in range(14):                                      # coins
        _note(rnd.choice((c6, e6, g6, 2093.0)), 0.9 + 0.13 * k + rnd.random() * 0.05, 0.25, 0.07, buf, decay=9.0)
    peak = max(abs(v) for v in buf) or 1.0
    fade = int(0.25 * RATE)
    for i in range(fade):                                    # no click at the end
        buf[-1 - i] *= i / fade
    return [v / peak * 0.85 for v in buf]


def write_wav(path):
    samples = fanfare_samples()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(v * 32767)) for v in samples))


def play_fanfare():
    global _path
    try:
        import winsound
    except ImportError:                       # not Windows
        from PySide6.QtWidgets import QApplication
        QApplication.beep()
        return
    if _path is None:
        _path = Path(tempfile.gettempdir()) / "btcpuzzle_fanfare.wav"
        write_wav(_path)
    winsound.PlaySound(str(_path), winsound.SND_FILENAME | winsound.SND_ASYNC)
