"""Admission checks for private Colonization processes. Sizes are in MiB."""
import ctypes
import shutil
from socket import gethostname

from catalog import ROOT, read, require

MIB = 1024 ** 2
RESERVE = 2048
MIN_GAME = 1536
LIMIT = ROOT / "limits" / (gethostname() + ".json")


class Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (name, ctypes.c_uint64) for name in ("total", "free", "page", "commit", "virtual", "addr", "ext")]


class ProcessMemory(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32)] + [
        (name, ctypes.c_size_t) for name in ("peak_ws", "ws", "peak_pool", "pool", "peak_np",
                                            "np", "page", "peak_page", "private")]


def available():
    info = Memory(ctypes.sizeof(Memory))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
        raise ctypes.WinError()
    return dict(total=info.total // MIB, free=info.free // MIB, commit=info.commit // MIB,
                disk=shutil.disk_usage(ROOT.parent).free // MIB)


def footprint(proc):
    if proc.poll() is not None:
        return 0
    info = ProcessMemory(ctypes.sizeof(ProcessMemory))
    handle = ctypes.c_void_p(int(proc._handle))
    if not ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(info), info.cb):
        if proc.poll() is not None:
            return 0
        raise ctypes.WinError()
    return max(info.peak_ws, info.peak_page, info.private) // MIB


def admission(children):
    peak = max((footprint(p) for p in children), default=0)
    needed = RESERVE + max(MIN_GAME, (peak * 115 + 99) // 100)
    sample = dict(available(), peak=peak, required=needed)
    reason = ""
    if min(sample["free"], sample["commit"]) < needed:
        reason = "memory"
    elif sample["disk"] < 4096:
        reason = "disk"
    return dict(sample, blocked=reason)


def worker_count(requested):
    record = read(LIMIT) if LIMIT.is_file() else {}
    verified = record.get("verified", 2)
    require(type(verified) is int and verified >= 0, "Invalid local calibration")
    ceiling = verified if record.get("stop") in ("crash", "hang") else max(8, verified)
    count = requested if requested is not None else verified
    require(type(count) is int and 1 <= count <= ceiling,
            "Worker count must be between 1 and %d on this machine. Check capacity.py." % ceiling)
    return count
