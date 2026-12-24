"""OpenCL plumbing shared by the GPU searchers: devices, kernel loading, data layout."""

import sys
import warnings
from pathlib import Path

try:
    import numpy as np
    import pyopencl as cl
except ImportError:
    sys.exit("Missing dependencies. Run: pip install -r requirements.txt")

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
        print("No OpenCL device found.")
    for i, d in enumerate(devices):
        kind = "GPU" if d.type & cl.device_type.GPU else "CPU/other"
        print(f"[{i}] {d.name.strip()}  ({kind}, {d.platform.name.strip()}, {d.max_compute_units} compute units)")


def pick_device(index=None):
    """Use device ``index`` from --list, otherwise the biggest NVIDIA GPU, then any GPU."""
    devices = all_devices()
    if not devices:
        sys.exit("No OpenCL device found. Make sure the GPU driver is installed "
                 "(NVIDIA drivers ship OpenCL; CUDA is not needed).")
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
    print("Note: no GPU found, falling back to OpenCL on the CPU (very slow, only good for testing).\n")
    return devices[0]
