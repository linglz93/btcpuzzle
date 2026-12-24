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
import struct
import time

from .config import PUZZLES
from .control import emit, stop_on_request
from .crypto import G, address_to_hash160, ec_add, ec_mul, hash160_of_key
from .opencl import build_program, cl, limbs, list_devices, np, pick_device, soa, work_group_size
from .i18n import pick
from .report import (announce_found, fmt_duration, fmt_gpu, fmt_int, gpu_stats, human, odds_text,
                     save_found_key)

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
    print(pick("设备：", "Device: ", "Appareil : ") + device.name.strip())
    print(pick(f"每组参数针对真实的 #71 目标运行约 {BENCH_SECONDS:.0f} 秒。\n",
               f"Each setting runs for about {BENCH_SECONDS:.0f} s against the real #71 target.\n",
               f"Chaque réglage tourne environ {BENCH_SECONDS:.0f} s sur la vraie cible #71.\n"))
    results = []
    trials = len(BENCH_GRPS) * len(BENCH_THREADS)
    emit("bench_plan", trials=trials, seconds=BENCH_SECONDS)
    for grp in BENCH_GRPS:
        try:
            s = GpuSearcher(device, grp=grp)
        except cl.Error as e:
            for th in BENCH_THREADS:
                emit("bench_try", grp=grp, threads=th, speed=None)
            print(f"  GRP={grp}: " + pick("编译失败，跳过", "build failed, skipped", "échec de compilation, ignoré") +
                  f" ({str(e).splitlines()[0]})")
            continue
        s.set_target(target)
        for th in BENCH_THREADS:
            try:
                s.set_bases(random_start(puzzle, th), SPAN, th)
                kps = measure(s, BENCH_SECONDS)
                results.append((kps, grp, s.threads))
                emit("bench_try", grp=grp, threads=s.threads, speed=kps)
                print(f"  GRP={grp:<4} threads={s.threads:<7}  " +
                      pick(f"每秒 {human(kps)} 个", f"{human(kps)} keys/s", f"{human(kps)} clés/s"))
            except cl.Error as e:
                emit("bench_try", grp=grp, threads=th, speed=None)
                print(f"  GRP={grp:<4} threads={th:<7}  " + pick("失败，跳过", "failed, skipped", "échec, ignoré") +
                      f" ({str(e).splitlines()[0]})")
    if not results:
        print(pick("\n所有参数都失败了。请附上以上输出提交 issue。",
                   "\nNo setting worked. Please open an issue with the output above.",
                   "\nAucun réglage n'a fonctionné. Merci d'ouvrir une issue avec la sortie ci-dessus."))
        return 1
    results.sort(reverse=True)
    best_kps, best_grp, best_th = results[0]
    emit("bench", grp=best_grp, threads=best_th, speed=best_kps)
    print(pick(f"\n最快：GRP={best_grp}，线程 {best_th}，约每秒 {human(best_kps)} 个",
               f"\nFastest: GRP={best_grp}, threads={best_th}, about {human(best_kps)} keys/s",
               f"\nLe plus rapide : GRP={best_grp}, threads={best_th}, environ {human(best_kps)} clés/s"))
    print(pick("真实搜索请使用：", "Use it for the real search: ", "Pour la vraie recherche : ") +
          f"python -m btcpuzzle brute-gpu --threads {best_th} --grp {best_grp}")
    return 0


# ---------------- self-test ----------------
def verdict(ok):
    return pick("通过", "PASS", "RÉUSSI") if ok else pick("失败", "FAIL", "ÉCHEC")


def self_test(s, threads):
    ok_all = True

    print(pick("自检 1/3：在 #20 的范围里找出已公开的答案……",
               "Self-test 1/3: find the public answer inside the #20 range...",
               "Autotest 1/3 : retrouver la réponse publique dans la plage du #20..."), flush=True)
    p20 = PUZZLES[TEST]
    s.set_target(address_to_hash160(p20.address))
    s.set_bases(p20.lo, 4096, p20.space // 4096)   # 128 threads x 4096 keys = exactly the #20 range
    _, key = s.launch(4096 // s.grp)
    ok = key == p20.known_key
    ok_all &= ok
    emit("test_step", n=1, total=3, ok=bool(ok))
    print(f"   {verdict(ok)}: " + pick(f"找到 {key}（应为 {p20.known_key}）", f"found {key} (expected {p20.known_key})",
                                       f"trouvé {key} (attendu {p20.known_key})") + "\n")

    p71 = PUZZLES[TARGET]
    k0 = random_start(p71, threads)
    print(pick(f"自检 2/3：在 #71 的范围里埋一个随机测试私钥，用 {threads} 个线程把它找出来……",
               f"Self-test 2/3: plant a random test key in the #71 range and find it with {threads} threads...",
               f"Autotest 2/3 : placer une clé de test aléatoire dans la plage du #71 et la retrouver "
               f"avec {threads} threads..."), flush=True)
    s.set_bases(k0, SPAN, threads)
    tid = secrets.randbelow(s.threads)
    want = k0 + tid * SPAN - 1 + s.grp            # last key of the first group (also checks the -1 start offset)
    s.set_target(hash160_of_key(want))
    _, key = s.launch(1)
    ok = key == want
    ok_all &= ok
    emit("test_step", n=2, total=3, ok=bool(ok))
    print(f"   {verdict(ok)}\n")

    print(pick("自检 3/3：从上一批接着算（跨批次偏移 + 抽查）……",
               "Self-test 3/3: continue from the previous batch (cross-batch offsets + spot check)...",
               "Autotest 3/3 : continuer depuis le lot précédent (décalages entre lots + contrôle ponctuel)..."),
          flush=True)
    tid = secrets.randbelow(s.threads)
    want = k0 + tid * s.span - 1 + s.grp + 1 + secrets.randbelow(2 * s.grp)
    s.set_target(hash160_of_key(want))
    _, key = s.launch(2)
    chk = s.verify_thread(secrets.randbelow(s.threads))
    ok = (key == want) and chk
    ok_all &= ok
    emit("test_step", n=3, total=3, ok=bool(ok))
    print(f"   {verdict(ok)} (" + pick("抽查", "spot check", "contrôle ponctuel") + " " +
          (pick("正常", "OK", "OK") if chk else pick("不一致", "MISMATCH", "INCOHÉRENT")) + ")\n")

    emit("test", ok=bool(ok_all))
    if ok_all:
        print(pick("三项自检全部通过。可以开始真实搜索了：python -m btcpuzzle brute-gpu",
                   "All three self-tests passed. You can start the real search: python -m btcpuzzle brute-gpu",
                   "Les trois autotests sont réussis. Vous pouvez lancer la vraie recherche : "
                   "python -m btcpuzzle brute-gpu"))
        return 0
    print(pick("自检失败。请不要开始真实搜索；请附上以上输出提交 issue。",
               "Self-test FAILED. Do not run the real search; please open an issue with the output above.",
               "Autotest ÉCHOUÉ. Ne lancez pas la vraie recherche ; merci d'ouvrir une issue avec la sortie "
               "ci-dessus."))
    return 1


# ---------------- real search ----------------
def run(s, threads):
    puzzle = PUZZLES[TARGET]
    space = puzzle.space
    target = address_to_hash160(puzzle.address)
    stop = stop_on_request()
    print(pick("正在计算起点……", "Computing starting points...", "Calcul des points de départ..."), flush=True)
    s.set_bases(random_start(puzzle, threads), SPAN, threads)
    s.set_target(target)
    print(pick("目标  ：", "Target : ", "Cible  : ") + f"#{puzzle.number}  {puzzle.address}")
    print(pick("范围  ：", "Range  : ", "Plage  : ") + f"0x{puzzle.lo:x} .. 0x{puzzle.hi - 1:x}  " +
          pick(f"（{human(space)} 个私钥）", f"({human(space)} keys)", f"({human(space)} clés)"))
    print(pick("起点  ：随机（每次运行都是一张新彩票）", "Start  : random (every run is a fresh lottery ticket)",
               "Départ : aléatoire (chaque lancement est un nouveau ticket)"))
    print(pick(f"线程  ：{s.threads}，GRP={s.grp}    按 Ctrl+C 停止\n",
               f"Threads: {s.threads}, GRP={s.grp}    press Ctrl+C to stop\n",
               f"Threads : {s.threads}, GRP={s.grp}    Ctrl+C pour arrêter\n"))
    emit("start", puzzle=puzzle.number, space=space, threads=s.threads, grp=s.grp)

    iters, checked, found = 1, 0, None
    t0 = last = time.time()
    last_checked = 0
    while not stop:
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
            parts = [f"[{fmt_duration(now - t0)}]",
                     pick(f"当前 {human(cur)}/秒，平均 {human(avg)}/秒", f"now {human(cur)}/s, avg {human(avg)}/s",
                          f"actuel {human(cur)}/s, moyenne {human(avg)}/s")]
            raw_stats = gpu_stats()
            stats = fmt_gpu(raw_stats)
            if stats:
                parts.append(stats)
            parts.append(pick("抽查正常", "check OK", "contrôle OK") if ok else
                         pick("抽查失败：GPU 可能过热，请降低频率或改善散热",
                              "CHECK FAILED - GPU may be overheating, lower clocks or improve cooling",
                              "CONTRÔLE ÉCHOUÉ : le GPU surchauffe peut-être, baissez les fréquences "
                              "ou améliorez le refroidissement"))
            parts.append(odds_text(checked, space))
            print(" | ".join(parts), flush=True)
            emit("progress", elapsed=now - t0, checked=checked, speed=cur, avg=avg, space=space,
                 check=ok, gpu=raw_stats)

    total = time.time() - t0
    if found is not None:
        path = save_found_key(puzzle, found, hash160_of_key(found) == target)
        announce_found(path)
        return 0

    print(pick("\n已停止。", "\nStopped.", "\nArrêté."))
    print(pick(f"运行了 {fmt_duration(total)}，共检查 {fmt_int(checked)} 个私钥。",
               f"Ran for {fmt_duration(total)}, checked {fmt_int(checked)} keys.",
               f"Durée {fmt_duration(total)}, {fmt_int(checked)} clés vérifiées."))
    print(odds_text(checked, space))
    print(pick("这次没有命中。", "No luck this time.", "Pas de chance cette fois."))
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

    print(pick("设备：", "Device: ", "Appareil : ") + device.name.strip() +
          pick(f"（{device.max_compute_units} 个计算单元）", f" ({device.max_compute_units} compute units)",
               f" ({device.max_compute_units} unités de calcul)"))
    print(pick("正在编译 GPU 内核，第一次可能需要十几秒……",
               "Compiling the GPU kernel, the first time can take a dozen seconds...",
               "Compilation du noyau GPU, la première fois peut prendre une quinzaine de secondes..."), flush=True)
    try:
        searcher = GpuSearcher(device, grp=args.grp)
        if args.test:
            print()
            return self_test(searcher, args.threads)
        return run(searcher, args.threads)
    except cl.Error as e:
        print(pick("\nOpenCL 错误：", "\nOpenCL error: ", "\nErreur OpenCL : ") + str(e))
        print(pick("如果是 OUT_OF_RESOURCES 一类的错误，请减少线程数：--threads 16384",
                   "For OUT_OF_RESOURCES-type errors, try fewer threads: --threads 16384",
                   "Pour une erreur du type OUT_OF_RESOURCES, réduisez les threads : --threads 16384"))
        print(pick("GRP 过大（例如 512）也可能导致此问题；请调小 --grp。",
                   "A large GRP (e.g. 512) can also cause it; try a smaller --grp.",
                   "Un GRP élevé (p. ex. 512) peut aussi en être la cause ; essayez un --grp plus petit."))
        print(pick("如果还是失败，请附上以上输出提交 issue。",
                   "If it still fails, please open an issue with the output above.",
                   "Si l'erreur persiste, merci d'ouvrir une issue avec la sortie ci-dessus."))
        return 1
