"""Console formatting, GPU telemetry and result saving shared by all searchers."""

from __future__ import annotations

import subprocess
import time

from .config import OUTPUT_DIR
from .control import emit
from .crypto import wif_compressed
from .i18n import duration, integer, num, odds, pick

# Formatting follows the language chosen with BTCPUZZLE_LANG (see i18n.py).
human = num
fmt_duration = duration
fmt_int = integer


def odds_text(checked, space):
    """Probability that a random-start search has hit the key so far, in plain words."""
    if checked == 0:
        return pick("尚未开始", "not started yet", "pas encore commencé")
    headline, comparison = odds(checked, space)
    return pick(f"目前命中概率 {headline}（{comparison}）", f"odds so far {headline} ({comparison})",
                f"probabilité jusqu'ici {headline} ({comparison})")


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
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=3)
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
    emit("found", path=str(path))
    bar = "!" * 64
    print("\n" + bar)
    print(pick(f"找到私钥了！已写入 {path}（不会显示在屏幕上）。",
               f"KEY FOUND! It was written to {path} (it is NOT shown on screen).",
               f"CLÉ TROUVÉE ! Elle a été écrite dans {path} (elle n'est PAS affichée à l'écran)."))
    print(pick("先什么都别做：不要广播交易，不要告诉任何人，不要粘贴到任何 AI 或网站。",
               "Do nothing yet: do not broadcast, do not tell anyone, do not paste it into any AI or website.",
               "Ne faites rien pour l'instant : ne diffusez rien, n'en parlez à personne, ne la collez dans "
               "aucune IA ni aucun site."))
    print(pick("移动任何币之前，请先阅读 README.md 中“If you ever find a key”一节。",
               "Read the 'If you ever find a key' section of README.md before moving any coins.",
               "Lisez la section « If you ever find a key » du README.md avant de déplacer des bitcoins."))
    print(bar)
