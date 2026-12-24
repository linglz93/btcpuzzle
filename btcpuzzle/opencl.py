"""OpenCL plumbing shared by the GPU searchers: devices, kernel loading, data layout."""

import sys
import warnings
from pathlib import Path

from .control import emit
from .i18n import pick

try:
    import numpy as np
    import pyopencl as cl
except ImportError:
    sys.exit("Missing dependencies (numpy, pyopencl). Run: pip install -r requirements.txt")

warnings.filterwarnings("ignore", category=cl.CompilerWarning)

KERNEL_DIR = Path(__file__).resolve().parent / "kernels"


def build_program(ctx, files, options=()):
    """Concatenate the given .cl files from btcpuzzle/kernels and compile them."""
    src = "\n".join((KERNEL_DIR / name).read_text(encoding="utf-8") for name in files)
    return cl.Program(ctx, src).build(options=list(options))


def limbs(values, nbytes=32):
    """Integers -> little-endian 32-bit limbs (nbytes/4 per integer), one integer after another."""
    return np.frombuffer(b"".join(v.to_bytes(nbytes, "little") for v in values), dtype="<u4").copy()


def soa(values, nbytes=32):
    """Like limbs(), but limb-major ("structure of arrays") so neighbouring GPU threads
    read neighbouring memory (coalesced access): limb l of thread t is at [l * n + t]."""
    return limbs(values, nbytes).reshape(len(values), nbytes // 4).T.copy()


def work_group_size(kernel, device, cap=128):
    """Largest power of two <= min(cap, device limit for this kernel)."""
    max_wg = kernel.get_work_group_info(cl.kernel_work_group_info.WORK_GROUP_SIZE, device)
    wg = 1
    while wg * 2 <= min(cap, max_wg):
        wg *= 2
    return wg


def all_devices():
    out = []
    try:
        platforms = cl.get_platforms()
    except cl.Error:
        return out
    for p in platforms:
        try:
            out.extend(p.get_devices())
        except cl.Error:
            pass
    return out


def list_devices():
    devices = all_devices()
    if not devices:
        print(pick("没有找到 OpenCL 设备。", "No OpenCL device found.", "Aucun appareil OpenCL trouvé."))
    found = []
    for i, d in enumerate(devices):
        kind = "GPU" if d.type & cl.device_type.GPU else "CPU/other"
        units = pick(f"{d.max_compute_units} 个计算单元", f"{d.max_compute_units} compute units",
                     f"{d.max_compute_units} unités de calcul")
        print(f"[{i}] {d.name.strip()}  ({kind}, {d.platform.name.strip()}, {units})")
        found.append({"index": i, "name": d.name.strip(), "gpu": kind == "GPU",
                      "platform": d.platform.name.strip(), "units": d.max_compute_units,
                      "memory_mb": d.global_mem_size // 2**20})
    emit("devices", devices=found, default=devices.index(pick_device(quiet=True)) if devices else None)


def pick_device(index=None, quiet=False):
    """Use device ``index`` from --list, otherwise the biggest NVIDIA GPU, then any GPU."""
    devices = all_devices()
    if not devices:
        sys.exit(pick("没有找到 OpenCL 设备。请确认已安装显卡驱动（NVIDIA 驱动自带 OpenCL，不需要 CUDA）。",
                      "No OpenCL device found. Make sure the GPU driver is installed "
                      "(NVIDIA drivers ship OpenCL; CUDA is not needed).",
                      "Aucun appareil OpenCL trouvé. Vérifiez que le pilote graphique est installé "
                      "(les pilotes NVIDIA incluent OpenCL ; CUDA n'est pas nécessaire)."))
    if index is not None:
        if not 0 <= index < len(devices):
            sys.exit(f"There is no device #{index}; run with --list to see the devices.")
        return devices[index]
    gpus = [d for d in devices if d.type & cl.device_type.GPU]
    nvidia = [d for d in gpus if "NVIDIA" in (d.vendor + d.platform.name).upper()]
    if nvidia:
        return max(nvidia, key=lambda d: d.max_compute_units)
    if gpus:
        return max(gpus, key=lambda d: d.max_compute_units)
    if not quiet:
        print(pick("注意：没有找到显卡，改用 CPU 上的 OpenCL（非常慢，只适合测试）。\n",
                   "Note: no GPU found, falling back to OpenCL on the CPU (very slow, only good for testing).\n",
                   "Remarque : aucun GPU trouvé, repli sur OpenCL côté CPU (très lent, pour les tests seulement).\n"))
    return devices[0]
