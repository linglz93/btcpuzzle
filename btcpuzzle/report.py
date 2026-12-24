"""Console formatting, GPU telemetry and result saving shared by all searchers."""

from __future__ import annotations

import subprocess
import time

from .config import EUROMILLIONS_ODDS, OUTPUT_DIR
from .crypto import wif_compressed

_UNITS = ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K"))


def human(n):
    """Compact number: 1.2K, 3.4M, 5.6B, 7.8T, then scientific notation (9.01e+21)."""
    if n >= 1e15:
        return f"{n:.2e}"
    for size, unit in _UNITS:
        if n >= size:
            return f"{n / size:.1f}{unit}"
    return f"{n:.0f}"


def fmt_duration(sec):
    sec = int(sec)
    days, sec = divmod(sec, 86400)
    hms = f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"
    return f"{days}d {hms}" if days else hms


def odds_text(checked, space):
    """Probability that a random-start search has hit the key so far, in plain words."""
    if checked == 0:
        return "not started yet"
    one_in = space / checked
    return (f"odds so far 1 in {human(one_in)} "
            f"(one EuroMillions ticket is {human(one_in / EUROMILLIONS_ODDS)}x more likely to win)")


# ---------------- NVIDIA telemetry ----------------
_NVSMI = None  # None = not tried yet, True = available, False = unavailable


def gpu_stats():
    """Return (temperature C, SM clock MHz, power W) from nvidia-smi, or None."""
    global _NVSMI
    if _NVSMI is False:
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=temperature.gpu,clocks.sm,power.draw", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3)
        temp, clk, pw = [float(p.strip()) for p in out.stdout.strip().splitlines()[0].split(",")]
        _NVSMI = True
        return temp, clk, pw
    except Exception:
        _NVSMI = False
        return None


def fmt_gpu(stats):
    return f"GPU {stats[0]:.0f}C {stats[1]:.0f}MHz {stats[2]:.0f}W" if stats else None


# ---------------- found keys ----------------
def save_found_key(puzzle, key, verified):
    """Append the key to output/FOUND_KEY_<N>.txt and return the path. Never prints the key."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"FOUND_KEY_{puzzle.number}.txt"
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"puzzle #{puzzle.number}  {puzzle.address}\n")
        f.write(f"time: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"verified: {verified}\n")
        f.write(f"hex: {key:064x}\n")
        f.write(f"WIF: {wif_compressed(key)}\n\n")
    return path


def announce_found(path):
    bar = "!" * 64
    print("\n" + bar)
    print(f"KEY FOUND! It was written to {path} (it is NOT shown on screen).")
    print("Do nothing yet: do not broadcast, do not tell anyone, do not paste it into any AI or website.")
    print("Read the 'If you ever find a key' section of README.md before moving any coins.")
    print(bar)
