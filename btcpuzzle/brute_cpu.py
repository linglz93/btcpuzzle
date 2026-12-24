"""Puzzle #71 brute force on the CPU (pure Python, multi-process, no extra packages).

Each worker process picks a random starting key in the range and then checks keys
one after another, comparing the hash160 of each compressed public key with the
target. Points are produced in batches that share one modular inversion
(Montgomery's trick), which is much faster than a scalar multiplication per key.

Usage:
    python -m btcpuzzle brute-cpu --test        self-test on solved puzzle #20 (a few seconds)
    python -m btcpuzzle brute-cpu               real search, Ctrl+C to stop
    python -m btcpuzzle brute-cpu --workers 4   use only 4 CPU cores (default: all)
"""

import argparse
import hashlib
import multiprocessing as mp
import os
import queue
import secrets
import signal
import time

from .config import PUZZLES
from .control import emit, stop_on_request
from .crypto import G, P, address_to_hash160, ec_add, ec_mul, hash160_of_key, ripemd160_func
from .i18n import pick
from .report import announce_found, fmt_duration, fmt_int, human, odds_text, save_found_key

TARGET = 71
TEST = 20
BATCH = 2048          # keys per batch (one shared inversion per batch)
REPORT_EVERY = 10     # seconds between progress lines


def worker(target, lo, hi, start, counter, stop, results):
    """Search process. ``start`` is fixed in test mode, None means a random start."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C is handled by the main process
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.SIG_IGN)
    rmd = ripemd160_func()
    sha256 = hashlib.sha256
    p = P
    b2, b3 = b"\x02", b"\x03"

    # Precompute 1G, 2G, ..., BATCH*G
    tx = [0] * (BATCH + 1)
    ty = [0] * (BATCH + 1)
    pt = G
    for i in range(1, BATCH + 1):
        tx[i], ty[i] = pt
        pt = ec_add(pt, G)
    prefix = [0] * (BATCH + 1)

    def new_start():
        k0 = start if start is not None else lo + secrets.randbelow(hi - lo - BATCH)
        if hash160_of_key(k0) == target:
            results.put(k0)
            stop.set()
        return k0

    k = new_start()
    qx, qy = ec_mul(k)

    while not stop.is_set():
        if k + BATCH >= hi:            # reached the end of the range
            if start is not None:      # test mode: one sweep and done
                return
            k = new_start()
            qx, qy = ec_mul(k)
            continue

        # One inversion for the whole batch k+1 ... k+BATCH (Montgomery batch inversion)
        acc = 1
        for i in range(1, BATCH + 1):
            prefix[i] = acc
            acc = acc * (tx[i] - qx) % p
        inv = pow(acc, -1, p)

        nx = ny = 0
        for i in range(BATCH, 0, -1):
            x2 = tx[i]
            dinv = inv * prefix[i] % p
            inv = inv * (x2 - qx) % p
            lam = (ty[i] - qy) * dinv % p
            x3 = (lam * lam - qx - x2) % p
            y3 = (lam * (qx - x3) - qy) % p
            if i == BATCH:
                nx, ny = x3, y3
            if rmd(sha256((b3 if y3 & 1 else b2) + x3.to_bytes(32, "big")).digest()) == target:
                results.put(k + i)
                stop.set()
                return

        qx, qy = nx, ny
        k += BATCH
        with counter.get_lock():
            counter.value += BATCH


def main(argv=None, prog=None):
    ap = argparse.ArgumentParser(prog=prog, description="Bitcoin puzzle #71 brute force (CPU)")
    ap.add_argument("--test", action="store_true", help="self-test on the solved puzzle #20")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1, help="number of CPU processes")
    args = ap.parse_args(argv)

    puzzle = PUZZLES[TEST if args.test else TARGET]
    lo, hi, space = puzzle.lo, puzzle.hi, puzzle.space
    target = address_to_hash160(puzzle.address)
    n_workers = 1 if args.test else max(1, args.workers)
    ripemd160_func()  # fail early if RIPEMD-160 is unavailable

    print(pick("目标  ：", "Target : ", "Cible  : ") + f"#{puzzle.number}  {puzzle.address}")
    print(pick("范围  ：", "Range  : ", "Plage  : ") + f"0x{lo:x} .. 0x{hi - 1:x}  " +
          pick(f"（{human(space)} 个私钥）", f"({human(space)} keys)", f"({human(space)} clés)"))
    print(pick(f"进程数：{n_workers}    按 Ctrl+C 停止\n", f"Workers: {n_workers}    press Ctrl+C to stop\n",
               f"Processus : {n_workers}    Ctrl+C pour arrêter\n"))
    emit("start", puzzle=puzzle.number, space=space, workers=n_workers)

    ctx = mp.get_context("spawn")
    counter = ctx.Value("Q", 0)
    stop = ctx.Event()
    results = ctx.Queue()
    procs = []
    for _ in range(n_workers):
        start = lo if args.test else None
        proc = ctx.Process(target=worker, args=(target, lo, hi, start, counter, stop, results), daemon=True)
        proc.start()
        procs.append(proc)

    t0 = time.time()
    last_report = t0
    found = None
    user_stop = stop_on_request()
    try:
        while not user_stop:
            try:
                found = results.get(timeout=1.0)
                break
            except queue.Empty:
                pass
            if not any(pr.is_alive() for pr in procs):
                break
            now = time.time()
            if now - last_report >= REPORT_EVERY:
                last_report = now
                checked = counter.value
                speed = checked / (now - t0)
                print(f"[{fmt_duration(now - t0)}] " +
                      pick(f"已检查 {fmt_int(checked)} | 每秒 {human(speed)} 个",
                           f"checked {fmt_int(checked)} | {human(speed)} keys/s",
                           f"vérifiées {fmt_int(checked)} | {human(speed)} clés/s") +
                      f" | {odds_text(checked, space)}", flush=True)
                emit("progress", elapsed=now - t0, checked=checked, speed=speed, space=space)
        if user_stop:
            print(pick("\n收到停止请求，正在停止……", "\nStop requested, stopping...", "\nArrêt demandé, arrêt en cours..."))
    finally:
        stop.set()
        for pr in procs:
            pr.join(timeout=5)

    elapsed = time.time() - t0
    checked = counter.value

    if args.test:
        emit("test", ok=found == puzzle.known_key)
        if found == puzzle.known_key:
            print(pick(f"自检通过：{elapsed:.1f} 秒内找到了 #20 的私钥 0x{found:x}。",
                       f"Self-test PASSED: found the #20 key 0x{found:x} in {elapsed:.1f} s.",
                       f"Autotest RÉUSSI : clé du #20 trouvée (0x{found:x}) en {elapsed:.1f} s."))
            print(pick("可以开始真实搜索了：python -m btcpuzzle brute-cpu",
                       "You can start the real search: python -m btcpuzzle brute-cpu",
                       "Vous pouvez lancer la vraie recherche : python -m btcpuzzle brute-cpu"))
            return 0
        print(pick(f"自检失败：得到 {found!r}，应为 0x{puzzle.known_key:x}。请不要开始真实搜索。",
                   f"Self-test FAILED: got {found!r}, expected 0x{puzzle.known_key:x}. Do not run the real search.",
                   f"Autotest ÉCHOUÉ : obtenu {found!r}, attendu 0x{puzzle.known_key:x}. "
                   "Ne lancez pas la vraie recherche."))
        return 1

    if found is not None:
        path = save_found_key(puzzle, found, hash160_of_key(found) == target)
        announce_found(path)
        return 0

    emit("progress", elapsed=elapsed, checked=checked, speed=checked / max(elapsed, 1e-9), space=space)
    print(pick(f"\n运行了 {fmt_duration(elapsed)}，共检查 {fmt_int(checked)} 个私钥。",
               f"\nRan for {fmt_duration(elapsed)}, checked {fmt_int(checked)} keys.",
               f"\nDurée {fmt_duration(elapsed)}, {fmt_int(checked)} clés vérifiées."))
    print(odds_text(checked, space))
    print(pick("这次没有命中。", "No luck this time.", "Pas de chance cette fois."))
    return 0
