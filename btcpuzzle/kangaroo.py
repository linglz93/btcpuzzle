"""Puzzle #140 with Pollard's kangaroo on the GPU (OpenCL).

The public key of #140 is on chain, so the key can be found in about 2*sqrt(W) group
operations (W = 2^139 is the width of the range) instead of W/2 for brute force.

Reality check: that is still about 2^70.5 jumps, i.e. far beyond a single computer.
Unlike brute force there is also no realistic chance of an early lucky hit. Treat this
as a project for learning the kangaroo algorithm, not as a way to win.

Tame kangaroos start at known keys a + d, wild kangaroos start at Q + d*G (Q = target).
Both herds report "distinguished points" (DPs); when a tame and a wild kangaroo hit the
same DP, k = a + d_tame - d_wild. DPs are stored in output/dp_140.dat so that work
survives restarts.

Usage:
    python -m btcpuzzle kangaroo --list         list OpenCL devices
    python -m btcpuzzle kangaroo --test         solve small planted keys to verify the code
    python -m btcpuzzle kangaroo --bench        measure jump speed
    python -m btcpuzzle kangaroo                real run, Ctrl+C to stop
    python -m btcpuzzle kangaroo --email        real run + hourly progress e-mails
    python -m btcpuzzle kangaroo --email-test   send one test e-mail
"""

import argparse
import hashlib
import os
import secrets
import signal
import time
from math import isqrt

from .config import OUTPUT_DIR, PUZZLES
from .crypto import decompress_pubkey, ec_add, ec_mul
from .notify import Mailer
from .opencl import build_program, cl, limbs, list_devices, np, pick_device, soa, work_group_size
from .report import announce_found, fmt_duration, fmt_gpu, gpu_stats, human, save_found_key

TARGET = 140
KERNEL_FILES = ("field.cl", "kangaroo.cl")
NTHREADS = 8192                # number of kangaroos (half tame, half wild)
DP_CAP = 1 << 20               # max distinguished points collected per launch
REPORT_EVERY = 10              # seconds between progress lines
EMAIL_EVERY = 3600             # seconds between progress e-mails
HOT_GPU_C = 90                 # temperature that is flagged in e-mails
DP_STORE = OUTPUT_DIR / f"dp_{TARGET}.dat"
STORE_MAGIC = b"KANG140A"
# DP store format: header = magic(8) + range_bits(4, LE) + sha256(pubkey + ":" + bits)(32),
# then records of x(32, LE) + distance(20, LE) + kind(4, LE; 0 = tame, 1 = wild).
HEADER_SIZE = 44
RECORD_SIZE = 56


class Kangaroo:
    def __init__(self, device):
        self.device = device
        self.ctx = cl.Context([device])
        self.queue = cl.CommandQueue(self.ctx)
        self.kernel = cl.Kernel(build_program(self.ctx, KERNEL_FILES), "hop")
        self.wg = work_group_size(self.kernel, device)
        self.store = None
        self.resumed = False

    def setup(self, Q, a, W, nth, dpbits):
        """Prepare a search for Q = k*G with k in [a, a+W), using ``nth`` kangaroos."""
        nth = -(-nth // self.wg) * self.wg
        self.Q, self.a, self.nth = Q, a, nth
        mean_jump = max(2, isqrt(W))
        # Jumps are powers of two 2^0 .. 2^(n-1); pick n so the mean jump is close to sqrt(W).
        self.njump = min(range(4, 78), key=lambda n: abs((2 ** n - 1) / n - mean_jump))
        jd = [1 << i for i in range(self.njump)]
        jp = [ec_mul(x) for x in jd]
        self.dpmask = (1 << dpbits) - 1
        mf = cl.mem_flags
        self.jpx = cl.Buffer(self.ctx, mf.READ_ONLY | mf.COPY_HOST_PTR, hostbuf=limbs([p[0] for p in jp]))
        self.jpy = cl.Buffer(self.ctx, mf.READ_ONLY | mf.COPY_HOST_PTR, hostbuf=limbs([p[1] for p in jp]))
        self.jdist = cl.Buffer(self.ctx, mf.READ_ONLY | mf.COPY_HOST_PTR, hostbuf=limbs(jd, 20))
        nt = nth // 2
        pts, dist, kind = [], [], []
        for i in range(nt):                         # tame: spread evenly over the range
            dd = (W * (i + 1)) // (nt + 1)
            pts.append(ec_mul(a + dd))
            dist.append(dd)
            kind.append(0)
        for i in range(nth - nt):                   # wild: Q plus a small random offset
            dd = secrets.randbelow(mean_jump) + i
            pts.append(ec_add(Q, ec_mul(dd)) if dd else Q)
            dist.append(dd)
            kind.append(1)
        self.gx = cl.Buffer(self.ctx, mf.READ_WRITE | mf.COPY_HOST_PTR, hostbuf=soa([p[0] for p in pts]))
        self.gy = cl.Buffer(self.ctx, mf.READ_WRITE | mf.COPY_HOST_PTR, hostbuf=soa([p[1] for p in pts]))
        self.gdist = cl.Buffer(self.ctx, mf.READ_WRITE | mf.COPY_HOST_PTR, hostbuf=soa(dist, 20))
        self.gkind = cl.Buffer(self.ctx, mf.READ_ONLY | mf.COPY_HOST_PTR, hostbuf=np.array(kind, np.uint32))
        self.dp_out = cl.Buffer(self.ctx, mf.READ_WRITE, size=DP_CAP * 16 * 4)
        self.dp_cnt = cl.Buffer(self.ctx, mf.READ_WRITE, size=4)
        self.seen = {}                              # x -> (kind, distance)

    def open_store(self, path, pubkey_hex, range_bits):
        """Load the DP store from disk (if it matches this target) and open it for appending.
        Returns the number of DPs loaded."""
        path.parent.mkdir(parents=True, exist_ok=True)
        hid = hashlib.sha256((pubkey_hex + ":%d" % range_bits).encode()).digest()
        valid = False
        if os.path.exists(path) and os.path.getsize(path) >= HEADER_SIZE:
            with open(path, "rb") as f:
                if (f.read(8) == STORE_MAGIC and int.from_bytes(f.read(4), "little") == range_bits
                        and f.read(32) == hid):
                    valid = True
        self.resumed = valid
        loaded = 0
        if valid:
            with open(path, "rb") as f:
                f.seek(HEADER_SIZE)
                while True:
                    rec = f.read(RECORD_SIZE)
                    if len(rec) < RECORD_SIZE:
                        break
                    x = int.from_bytes(rec[0:32], "little")
                    dv = int.from_bytes(rec[32:52], "little")
                    kd = int.from_bytes(rec[52:56], "little")
                    self.seen[x] = (kd, dv)
                    loaded += 1
            self.store = open(path, "ab")
        else:
            if os.path.exists(path):
                print("The DP store does not match the current target; starting a new one.")
            self.store = open(path, "wb")
            self.store.write(STORE_MAGIC + range_bits.to_bytes(4, "little") + hid)
            self.store.flush()
        self.store_writes = 0
        return loaded

    def close_store(self):
        if self.store is not None:
            self.store.close()
            self.store = None

    def hop(self, iters):
        """Run one batch of ``iters`` jumps per kangaroo.
        Returns (seconds, number of new DPs, found key or None)."""
        cl.enqueue_copy(self.queue, self.dp_cnt, np.zeros(1, np.uint32))
        self.kernel.set_args(self.gx, self.gy, self.gdist, self.jpx, self.jpy, self.jdist,
                             np.uint32(self.njump), np.uint32(self.dpmask),
                             self.dp_out, self.dp_cnt, np.uint32(DP_CAP), self.gkind, np.uint32(iters))
        t = time.time()
        cl.enqueue_nd_range_kernel(self.queue, self.kernel, (self.nth,), (self.wg,))
        cnt = np.empty(1, np.uint32)
        cl.enqueue_copy(self.queue, cnt, self.dp_cnt)
        elapsed = time.time() - t
        n = min(int(cnt[0]), DP_CAP)
        found = None
        if n:
            buf = np.empty(n * 16, np.uint32)
            cl.enqueue_copy(self.queue, buf, self.dp_out)
            for i in range(n):
                e = buf[i * 16:i * 16 + 16]
                x = int.from_bytes(e[:8].tobytes(), "little")
                dv = int.from_bytes(e[8:13].tobytes(), "little")
                kd = int(e[13])
                if x in self.seen:
                    k0, d0 = self.seen[x]
                    if k0 != kd:                    # tame meets wild -> collision
                        td, wd = (d0, dv) if k0 == 0 else (dv, d0)
                        k = self.a + td - wd
                        if ec_mul(k) == self.Q:
                            found = k
                            break
                else:
                    self.seen[x] = (kd, dv)
                    if self.store is not None:
                        self.store.write(x.to_bytes(32, "little") + dv.to_bytes(20, "little") + kd.to_bytes(4, "little"))
                        self.store_writes += 1
                        if self.store_writes % 1000 == 0:
                            self.store.flush()
        return elapsed, n, found


def pick_dpbits(range_bits):
    """Distinguished-point threshold: larger ranges use rarer DPs, balancing detection delay and memory."""
    return max(3, min(30, (range_bits - 1) // 2 - NTHREADS.bit_length() - 1))


def next_iters(iters, elapsed, target_seconds=0.25):
    if elapsed <= 0:
        return iters
    return max(1, min(iters * 2, int(iters * target_seconds / elapsed)))


def self_test(kang):
    ok_all = True
    for bits in (28, 36):
        W = 1 << (bits - 1)
        a = 1 << (bits - 1)
        k = a + secrets.randbelow(W)
        Q = ec_mul(k)
        dpbits = max(1, (bits // 2) - 5)
        print(f"Self-test: plant a random known key in a {bits}-bit range and solve it with kangaroos...", flush=True)
        kang.setup(Q, a, W, 1024, dpbits)
        found, jumps = None, 0
        t0 = time.time()
        while found is None and jumps < 60_000_000 and time.time() - t0 < 90:
            _, _, found = kang.hop(128)
            jumps += kang.nth * 128
        ok = found == k
        ok_all &= ok
        print(f"   {'PASS' if ok else 'FAIL'} ({jumps:,} jumps)\n")
    if ok_all:
        print("Self-test passed, the kangaroo code works.")
        return 0
    print("Self-test FAILED. Please open an issue with the output above.")
    return 1


def bench(kang):
    puzzle = PUZZLES[TARGET]
    Q = decompress_pubkey(puzzle.pubkey)
    kang.setup(Q, puzzle.lo, puzzle.space, NTHREADS, pick_dpbits(puzzle.number))
    kang.hop(8)                                     # warm-up
    iters, jumps = 64, 0
    t0 = time.time()
    while time.time() - t0 < 4:
        kang.hop(iters)
        jumps += kang.nth * iters
    print(f"Speed: about {human(jumps / (time.time() - t0))} jumps/s")
    return 0


def run(kang, mailer=None):
    puzzle = PUZZLES[TARGET]
    Q = decompress_pubkey(puzzle.pubkey)
    a, W = puzzle.lo, puzzle.space
    dpbits = pick_dpbits(puzzle.number)
    expected = 2 * isqrt(W)
    print(f"Target   : #{puzzle.number}  {puzzle.address}")
    print(f"Pubkey   : {puzzle.pubkey}")
    print(f"Kangaroos: {NTHREADS} (half tame, half wild)    press Ctrl+C to stop")
    print(f"Expected work: about {human(expected)} jumps - not realistic on one computer, this is a learning project.\n")
    stop = {"f": False}
    signal.signal(signal.SIGINT, lambda *_: stop.update(f=True))
    print("Initialising kangaroos (thousands of starting points, takes a few seconds)...", flush=True)
    kang.setup(Q, a, W, NTHREADS, dpbits)
    if stop["f"]:
        print("Stopped before the search started.")
        return 0
    loaded = kang.open_store(DP_STORE, puzzle.pubkey, puzzle.number)
    if kang.resumed:
        print(f"Resuming from {DP_STORE} ({loaded:,} DPs already stored).\n")
    else:
        print(f"Created a new DP store {DP_STORE} (it is reused automatically after a restart).\n")
    jumps, found = 0, None
    t0 = last = time.time()
    last_j, iters = 0, 64
    hour_t0, hour_j0, hour_no, hour_max_temp = t0, 0, 0, None
    cur, stats = 0.0, None
    if mailer:
        mailer.send(f"[#{TARGET} kangaroo] started",
                    f"Started: {time.strftime('%Y-%m-%d %H:%M:%S')}\n{NTHREADS} kangaroos.\n"
                    f"Expected about {human(expected)} jumps, so a result is practically impossible; "
                    f"this is a learning project. E-mails never contain a private key.")
    try:
        while not stop["f"]:
            elapsed, _, found = kang.hop(iters)
            jumps += kang.nth * iters
            if found is not None:
                break
            iters = next_iters(iters, elapsed)
            now = time.time()
            if now - last < REPORT_EVERY:
                continue
            cur = (jumps - last_j) / (now - last)
            last, last_j = now, jumps
            stats = gpu_stats()
            if stats:
                hour_max_temp = stats[0] if hour_max_temp is None else max(hour_max_temp, stats[0])
            parts = [f"[{fmt_duration(now - t0)}]", f"{human(cur)} jumps/s",
                     f"total {human(jumps)} ({jumps / expected * 100:.2e}% of expected)",
                     f"{len(kang.seen):,} DPs stored"]
            if stats:
                parts.append(fmt_gpu(stats))
            print(" | ".join(parts), flush=True)
            if mailer and now - hour_t0 >= EMAIL_EVERY:
                hour_no += 1
                problems = []
                if hour_max_temp is not None and hour_max_temp >= HOT_GPU_C:
                    problems.append(f"GPU peak temperature {hour_max_temp:.0f}C")
                gpu_line = f"GPU: {fmt_gpu(stats) or 'unavailable'}"
                if hour_max_temp is not None:
                    gpu_line += f", peak {hour_max_temp:.0f}C"
                body = "\n".join([
                    f"Progress report #{hour_no} ({time.strftime('%Y-%m-%d %H:%M')})", "",
                    f"Jumps in this period: {human(jumps - hour_j0)}",
                    f"Current speed: {human(cur)} jumps/s",
                    f"Total: running {fmt_duration(now - t0)}, {human(jumps)} jumps (expected about {human(expected)})",
                    f"Distinguished points stored: {len(kang.seen):,}",
                    gpu_line,
                    "", "Status: " + ("running normally (a result is not expected, that is normal)"
                                      if not problems else "ATTENTION - " + "; ".join(problems)),
                ])
                mailer.send(f"[#{TARGET} kangaroo] hour {hour_no}: {human(cur)} jumps/s", body)
                hour_t0, hour_j0, hour_max_temp = now, jumps, None
    finally:
        kang.close_store()

    total = time.time() - t0
    if found is not None:
        path = save_found_key(puzzle, found, ec_mul(found) == Q)
        announce_found(path)
        if mailer:
            mailer.send(f"[#{TARGET} kangaroo] SOLVED - get back to your computer",
                        f"The program reports that #{TARGET} is solved. The key is only on your computer in "
                        f"{path.name}; this e-mail does not contain it.\n"
                        "Do not forward this e-mail or tell anyone. Follow the private-broadcast procedure "
                        "described in README.md.", wait=True)
        return 0
    print(f"\nStopped. Ran for {fmt_duration(total)}, {human(jumps)} jumps, not solved.")
    if mailer:
        mailer.send(f"[#{TARGET} kangaroo] stopped",
                    f"Stopped: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                    f"Ran for {fmt_duration(total)}, {human(jumps)} jumps. Not solved.", wait=True)
    return 0


def main(argv=None, prog=None):
    ap = argparse.ArgumentParser(prog=prog, description="Bitcoin puzzle #140 with Pollard's kangaroo (GPU, OpenCL)")
    ap.add_argument("--list", action="store_true", help="list OpenCL devices")
    ap.add_argument("--device", type=int, help="device index from --list (default: the biggest NVIDIA GPU)")
    ap.add_argument("--test", action="store_true", help="solve small planted keys to verify the code")
    ap.add_argument("--bench", action="store_true", help="measure jump speed")
    ap.add_argument("--email", action="store_true", help="send hourly progress e-mails (see README)")
    ap.add_argument("--email-test", action="store_true", help="send one test e-mail and exit")
    args = ap.parse_args(argv)

    if args.list:
        list_devices()
        return 0
    if args.email_test:
        ok = Mailer().send(f"[#{TARGET} kangaroo] test e-mail", "If you can read this, e-mail is set up correctly.",
                           wait=True)
        print("Test e-mail sent, check your inbox." if ok else "Sending failed, check the settings.")
        return 0 if ok else 1

    mailer = Mailer() if args.email else None     # fail early if e-mail is requested but not configured
    device = pick_device(args.device)
    print(f"Device: {device.name.strip()}")
    print("Compiling the GPU kernel, the first time can take a dozen seconds...", flush=True)
    try:
        kang = Kangaroo(device)
        if args.bench:
            return bench(kang)
        if args.test:
            print()
            return self_test(kang)
        return run(kang, mailer)
    except cl.Error as e:
        print(f"\nOpenCL error: {e}")
        return 1
