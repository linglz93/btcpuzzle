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
from .crypto import G, P, address_to_hash160, ec_add, ec_mul, hash160_of_key, ripemd160_func
from .report import announce_found, fmt_duration, human, odds_text, save_found_key

TARGET = 71
TEST = 20
BATCH = 2048          # keys per batch (one shared inversion per batch)
REPORT_EVERY = 10     # seconds between progress lines


def worker(target, lo, hi, start, counter, stop, results):
    """Search process. ``start`` is fixed in test mode, None means a random start."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C is handled by the main process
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

    print(f"Target : #{puzzle.number}  {puzzle.address}")
    print(f"Range  : 0x{lo:x} .. 0x{hi - 1:x}  ({human(space)} keys)")
    print(f"Workers: {n_workers}    press Ctrl+C to stop\n")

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
    try:
        while True:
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
                print(f"[{fmt_duration(now - t0)}] checked {checked:,} | {speed:,.0f} keys/s | "
                      f"{odds_text(checked, space)}", flush=True)
    except KeyboardInterrupt:
        print("\nCtrl+C received, stopping...")
    finally:
        stop.set()
        for pr in procs:
            pr.join(timeout=5)

    elapsed = time.time() - t0
    checked = counter.value

    if args.test:
        if found == puzzle.known_key:
            print(f"Self-test PASSED: found the #20 key 0x{found:x} in {elapsed:.1f} s.")
            print("You can start the real search: python -m btcpuzzle brute-cpu")
            return 0
        print(f"Self-test FAILED: got {found!r}, expected 0x{puzzle.known_key:x}. Do not run the real search.")
        return 1

    if found is not None:
        path = save_found_key(puzzle, found, hash160_of_key(found) == target)
        announce_found(path)
        return 0

    print(f"\nRan for {fmt_duration(elapsed)}, checked {checked:,} keys.")
    print(odds_text(checked, space) + ". No luck this time.")
    return 0
