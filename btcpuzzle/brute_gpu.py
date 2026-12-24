"""Puzzle #71 brute force on the GPU (OpenCL).

Every run picks a random starting key. Each GPU thread owns a contiguous slice of
SPAN keys, walks through it and compares the hash160 of every compressed public key
with the target. Everything runs locally; nothing is sent over the network.
Compiling the kernel the first time can take a dozen seconds or so.

Setup:  pip install -r requirements.txt   (NVIDIA drivers already include OpenCL; CUDA is not needed)

Usage:
    python -m btcpuzzle brute-gpu --list      list OpenCL devices
    python -m btcpuzzle brute-gpu --bench     try several settings and report the fastest
    python -m btcpuzzle brute-gpu --test      three self-tests, all must PASS
    python -m btcpuzzle brute-gpu             real search, Ctrl+C to stop
    python -m btcpuzzle brute-gpu --threads 131072 --grp 256    use the settings found by --bench
"""

import argparse
import secrets
import signal
import struct
import time

from .config import PUZZLES
from .crypto import G, address_to_hash160, ec_add, ec_mul, hash160_of_key
from .opencl import build_program, cl, limbs, list_devices, np, pick_device, soa, work_group_size
from .report import announce_found, fmt_duration, fmt_gpu, gpu_stats, human, odds_text, save_found_key

TARGET = 71
TEST = 20
KERNEL_FILES = ("field.cl", "hash160.cl", "brute.cl")
DEFAULT_GRP = 256          # keys per group per thread (one inversion shared by the group)
DEFAULT_THREADS = 65536
SPAN = 2**40               # keys owned by each thread: years of work, so threads never overlap
LAUNCH_SECONDS = 0.25      # target duration of one kernel launch; long launches trigger the Windows GPU watchdog (TDR)
REPORT_EVERY = 10          # seconds between progress lines
# Settings tried by --bench
BENCH_SECONDS = 3.0
BENCH_GRPS = (128, 256, 512)
BENCH_THREADS = (65536, 131072)


class GpuSearcher:
    def __init__(self, device, grp=DEFAULT_GRP):
        self.device = device
        self.grp = grp
        self.ctx = cl.Context([device])
        self.queue = cl.CommandQueue(self.ctx)
        program = build_program(self.ctx, KERNEL_FILES, [f"-DGRP={grp}"])
        self.kernel = cl.Kernel(program, "search")
        self.wg = work_group_size(self.kernel, device)
        mf = cl.mem_flags
        tx, ty, pt = [], [], G
        for _ in range(grp):                       # 1G, 2G, ..., grp*G
            tx.append(pt[0])
            ty.append(pt[1])
            pt = ec_add(pt, G)
        self.tblx = cl.Buffer(self.ctx, mf.READ_ONLY | mf.COPY_HOST_PTR, hostbuf=limbs(tx))
        self.tbly = cl.Buffer(self.ctx, mf.READ_ONLY | mf.COPY_HOST_PTR, hostbuf=limbs(ty))
        self.target = cl.Buffer(self.ctx, mf.READ_ONLY, size=20)
        self.found = cl.Buffer(self.ctx, mf.READ_WRITE, size=16)
        self.found_host = np.zeros(4, dtype=np.uint32)
        self.threads = 0

    def set_target(self, h160):
        cl.enqueue_copy(self.queue, self.target, np.array(struct.unpack("<5I", h160), dtype=np.uint32))
        cl.enqueue_copy(self.queue, self.found, np.zeros(4, dtype=np.uint32))

    def set_bases(self, k0, span, threads):
        """Thread t owns the keys starting at k0 + t*span."""
        threads = -(-threads // self.wg) * self.wg    # round up to a multiple of the work-group size
        self.threads, self.k0, self.span, self.done = threads, k0, span, 0
        step = ec_mul(span)
        pt = ec_mul(k0 - 1)                        # start at key-1 so the first key checked is exactly k0
        xs, ys = [], []
        for _ in range(threads):
            xs.append(pt[0])
            ys.append(pt[1])
            pt = ec_add(pt, step)
        mf = cl.mem_flags
        self.gx = cl.Buffer(self.ctx, mf.READ_WRITE | mf.COPY_HOST_PTR, hostbuf=soa(xs))
        self.gy = cl.Buffer(self.ctx, mf.READ_WRITE | mf.COPY_HOST_PTR, hostbuf=soa(ys))

    def launch(self, iters):
        """Run one batch of ``iters`` groups per thread. Returns (seconds, found key or None)."""
        self.kernel.set_args(self.gx, self.gy, self.tblx, self.tbly, self.target, self.found, np.uint32(iters))
        t = time.time()
        cl.enqueue_nd_range_kernel(self.queue, self.kernel, (self.threads,), (self.wg,))
        cl.enqueue_copy(self.queue, self.found_host, self.found)   # blocking read = wait for the kernel
        elapsed = time.time() - t
        key = None
        if self.found_host[0]:
            tid, off = int(self.found_host[1]), int(self.found_host[2])
            key = self.k0 + tid * self.span - 1 + self.done + off
        self.done += iters * self.grp
        return elapsed, key

    def verify_thread(self, tid):
        """Spot check: read back one thread's current point and recompute it on the CPU.
        Catches silent GPU arithmetic errors (e.g. overheating or unstable overclock)."""
        hx = np.empty(self.threads * 8, dtype=np.uint32)
        hy = np.empty(self.threads * 8, dtype=np.uint32)
        cl.enqueue_copy(self.queue, hx, self.gx)
        cl.enqueue_copy(self.queue, hy, self.gy)
        gx = int.from_bytes(b"".join(int(hx[l * self.threads + tid]).to_bytes(4, "little") for l in range(8)), "little")
        gy = int.from_bytes(b"".join(int(hy[l * self.threads + tid]).to_bytes(4, "little") for l in range(8)), "little")
        scalar = self.k0 + tid * self.span - 1 + self.done
        return (gx, gy) == ec_mul(scalar)


def next_iters(iters, elapsed):
    """Adapt the batch size so each launch takes about LAUNCH_SECONDS."""
    if elapsed <= 0:
        return iters
    return max(1, min(iters * 2, int(iters * LAUNCH_SECONDS / elapsed)))


def random_start(puzzle, threads):
    """Random k0 such that all threads' slices stay inside the puzzle range."""
    return puzzle.lo + secrets.randbelow(puzzle.space - (threads + 1) * SPAN)


# ---------------- benchmark ----------------
def measure(s, seconds):
    """Run for ``seconds`` with the current target/bases and return keys per second."""
    s.launch(1)                                    # warm-up, ignore first-launch overhead
    iters, checked = 1, 0
    t0 = time.time()
    while time.time() - t0 < seconds:
        elapsed, _ = s.launch(iters)
        checked += s.threads * iters * s.grp
        iters = next_iters(iters, elapsed)
    return checked / (time.time() - t0)


def bench(device):
    puzzle = PUZZLES[TARGET]
    target = address_to_hash160(puzzle.address)
    print(f"Device: {device.name.strip()}")
    print(f"Each setting runs for about {BENCH_SECONDS:.0f} s against the real #71 target.\n")
    results = []
    for grp in BENCH_GRPS:
        try:
            s = GpuSearcher(device, grp=grp)
        except cl.Error as e:
            print(f"  GRP={grp}: build failed, skipped ({str(e).splitlines()[0]})")
            continue
        s.set_target(target)
        for th in BENCH_THREADS:
            try:
                s.set_bases(random_start(puzzle, th), SPAN, th)
                kps = measure(s, BENCH_SECONDS)
                results.append((kps, grp, s.threads))
                print(f"  GRP={grp:<4} threads={s.threads:<7}  {human(kps)} keys/s")
            except cl.Error as e:
                print(f"  GRP={grp:<4} threads={th:<7}  failed, skipped ({str(e).splitlines()[0]})")
    if not results:
        print("\nNo setting worked. Please open an issue with the output above.")
        return 1
    results.sort(reverse=True)
    best_kps, best_grp, best_th = results[0]
    print(f"\nFastest: GRP={best_grp}, threads={best_th}, about {human(best_kps)} keys/s")
    print(f"Use it for the real search: python -m btcpuzzle brute-gpu --threads {best_th} --grp {best_grp}")
    return 0


# ---------------- self-test ----------------
def self_test(s, threads):
    ok_all = True

    print("Self-test 1/3: find the public answer inside the #20 range...", flush=True)
    p20 = PUZZLES[TEST]
    s.set_target(address_to_hash160(p20.address))
    s.set_bases(p20.lo, 4096, p20.space // 4096)   # 128 threads x 4096 keys = exactly the #20 range
    _, key = s.launch(4096 // s.grp)
    ok = key == p20.known_key
    ok_all &= ok
    print(f"   {'PASS' if ok else 'FAIL'}: found {key} (expected {p20.known_key})\n")

    p71 = PUZZLES[TARGET]
    k0 = random_start(p71, threads)
    print(f"Self-test 2/3: plant a random test key in the #71 range and find it with {threads} threads...", flush=True)
    s.set_bases(k0, SPAN, threads)
    tid = secrets.randbelow(s.threads)
    want = k0 + tid * SPAN - 1 + s.grp            # last key of the first group (also checks the -1 start offset)
    s.set_target(hash160_of_key(want))
    _, key = s.launch(1)
    ok = key == want
    ok_all &= ok
    print(f"   {'PASS' if ok else 'FAIL'}\n")

    print("Self-test 3/3: continue from the previous batch (cross-batch offsets + spot check)...", flush=True)
    tid = secrets.randbelow(s.threads)
    want = k0 + tid * s.span - 1 + s.grp + 1 + secrets.randbelow(2 * s.grp)
    s.set_target(hash160_of_key(want))
    _, key = s.launch(2)
    chk = s.verify_thread(secrets.randbelow(s.threads))
    ok = (key == want) and chk
    ok_all &= ok
    print(f"   {'PASS' if ok else 'FAIL'} (spot check {'OK' if chk else 'MISMATCH'})\n")

    if ok_all:
        print("All three self-tests passed. You can start the real search: python -m btcpuzzle brute-gpu")
        return 0
    print("Self-test FAILED. Do not run the real search; please open an issue with the output above.")
    return 1


# ---------------- real search ----------------
def run(s, threads):
    puzzle = PUZZLES[TARGET]
    space = puzzle.space
    target = address_to_hash160(puzzle.address)
    print("Computing starting points...", flush=True)
    s.set_bases(random_start(puzzle, threads), SPAN, threads)
    s.set_target(target)
    print(f"Target : #{puzzle.number}  {puzzle.address}")
    print(f"Range  : 0x{puzzle.lo:x} .. 0x{puzzle.hi - 1:x}  ({human(space)} keys)")
    print("Start  : random (every run is a fresh lottery ticket)")
    print(f"Threads: {s.threads}, GRP={s.grp}    press Ctrl+C to stop\n")

    stop = {"flag": False}

    def on_ctrl_c(signum, frame):
        stop["flag"] = True
    signal.signal(signal.SIGINT, on_ctrl_c)

    iters, checked, found = 1, 0, None
    t0 = last = time.time()
    last_checked = 0
    while not stop["flag"]:
        elapsed, key = s.launch(iters)
        checked += s.threads * iters * s.grp
        if key is not None:
            found = key
            break
        iters = next_iters(iters, elapsed)
        now = time.time()
        if now - last >= REPORT_EVERY:
            cur = (checked - last_checked) / (now - last)
            avg = checked / (now - t0)
            ok = s.verify_thread(secrets.randbelow(s.threads))
            last, last_checked = now, checked
            parts = [f"[{fmt_duration(now - t0)}]", f"now {human(cur)}/s, avg {human(avg)}/s"]
            stats = fmt_gpu(gpu_stats())
            if stats:
                parts.append(stats)
            parts.append("check OK" if ok else "CHECK FAILED - GPU may be overheating, lower clocks or improve cooling")
            parts.append(odds_text(checked, space))
            print(" | ".join(parts), flush=True)

    total = time.time() - t0
    if found is not None:
        path = save_found_key(puzzle, found, hash160_of_key(found) == target)
        announce_found(path)
        return 0

    print("\nStopped by Ctrl+C.")
    print(f"Ran for {fmt_duration(total)}, checked {checked:,} keys.")
    print(odds_text(checked, space) + ". No luck this time.")
    return 0


def main(argv=None, prog=None):
    ap = argparse.ArgumentParser(prog=prog, description="Bitcoin puzzle #71 brute force (GPU, OpenCL)")
    ap.add_argument("--list", action="store_true", help="list OpenCL devices")
    ap.add_argument("--device", type=int, help="device index from --list (default: the biggest NVIDIA GPU)")
    ap.add_argument("--bench", action="store_true", help="benchmark several settings")
    ap.add_argument("--test", action="store_true", help="run the self-tests")
    ap.add_argument("--threads", type=int, default=DEFAULT_THREADS, help=f"parallel threads (default {DEFAULT_THREADS})")
    ap.add_argument("--grp", type=int, default=DEFAULT_GRP, help=f"keys per group per thread (default {DEFAULT_GRP})")
    args = ap.parse_args(argv)

    if args.list:
        list_devices()
        return 0

    device = pick_device(args.device)
    if args.bench:
        return bench(device)

    print(f"Device: {device.name.strip()} ({device.max_compute_units} compute units)")
    print("Compiling the GPU kernel, the first time can take a dozen seconds...", flush=True)
    try:
        searcher = GpuSearcher(device, grp=args.grp)
        if args.test:
            print()
            return self_test(searcher, args.threads)
        return run(searcher, args.threads)
    except cl.Error as e:
        print(f"\nOpenCL error: {e}")
        print("For OUT_OF_RESOURCES-type errors, try fewer threads: --threads 16384")
        print("A large GRP (e.g. 512) can also cause it; try a smaller --grp.")
        print("If it still fails, please open an issue with the output above.")
        return 1
