"""Windows runtime selection and per-turn NVIDIA memory telemetry."""

from contextlib import contextmanager
import ctypes as c
from dataclasses import dataclass
import os
import sys
import struct

# LOAD_LIBRARY_SEARCH_SYSTEM32. Never search the current working directory.
_SYSTEM = 0x800
_OVERRIDES = frozenset({
    "OLLAMA_LLM_LIBRARY", "CUDA_VISIBLE_DEVICES", "HIP_VISIBLE_DEVICES",
    "ROCR_VISIBLE_DEVICES", "GGML_VK_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL",
    "OLLAMA_VULKAN", "OLLAMA_IGPU_ENABLE", "CUDA_DEVICE_ORDER",
})


def single_attempt(sock):
    """No SYN retries for this one loopback test. Unsupported stacks keep their defaults."""
    if os.name != "nt":
        return
    try:
        ioctl = c.WinDLL("ws2_32.dll", winmode=_SYSTEM).WSAIoctl
        ioctl.argtypes = (c.c_size_t, c.c_uint, c.c_void_p, c.c_uint, c.c_void_p,
                          c.c_uint, c.POINTER(c.c_uint), c.c_void_p, c.c_void_p)
        # mstcpip.h: SIO_TCP_INITIAL_RTO, unspecified RTT, no SYN retransmissions.
        params = struct.pack("<HBx", 0xFFFF, 0xFE)
        ioctl(sock.fileno(), 0x98000011, params, len(params), None, 0, c.byref(c.c_uint()), None, None)
    except (OSError, AttributeError):
        pass


@dataclass(frozen=True)
class Device:
    driver: int
    capability: tuple[int, int]
    free: int


class _Memory(c.Structure):
    _fields_ = [("total", c.c_uint64), ("free", c.c_uint64), ("used", c.c_uint64)]


def _device():
    """Read the driver and board without creating a CUDA compute context."""
    nv = c.WinDLL("nvml.dll", winmode=_SYSTEM)
    if nv.nvmlInit_v2() != 0:
        return None
    try:
        count, handle, driver = c.c_uint(), c.c_void_p(), c.c_int()
        major, minor, memory = c.c_int(), c.c_int(), _Memory()
        if (nv.nvmlDeviceGetCount_v2(c.byref(count)) or count.value != 1
                or nv.nvmlDeviceGetHandleByIndex_v2(c.c_uint(0), c.byref(handle)) or not handle.value
                or nv.nvmlSystemGetCudaDriverVersion_v2(c.byref(driver))
                or nv.nvmlDeviceGetCudaComputeCapability(handle, c.byref(major), c.byref(minor))
                or nv.nvmlDeviceGetMemoryInfo(handle, c.byref(memory))
                or not 0 < memory.total < 2**50 or memory.free > memory.total):
            return None
        return Device(driver.value, (major.value, minor.value), memory.free)
    finally:
        nv.nvmlShutdown()


def _management_library():
    if os.name == "nt":
        return c.WinDLL("nvml.dll", winmode=_SYSTEM)
    if sys.platform == "linux":
        for directory in ("/usr/lib/x86_64-linux-gnu", "/usr/lib/aarch64-linux-gnu",
                          "/usr/lib64", "/usr/lib", "/usr/lib/wsl/lib"):
            try:
                return c.CDLL(directory + "/libnvidia-ml.so.1")
            except OSError:
                continue
    return None


@contextmanager
def vram_monitor(*, include_total=False):
    """Hold one NVML reference per candidate. Never create a CUDA context."""
    try:
        nv = _management_library()
        initialized = nv is not None and nv.nvmlInit_v2() == 0
    except (OSError, AttributeError):
        initialized = False
    if not initialized:
        yield None
        return
    try:
        count, handle = c.c_uint(), c.c_void_p()
        try:
            single = (not nv.nvmlDeviceGetCount_v2(c.byref(count)) and count.value == 1
                      and not nv.nvmlDeviceGetHandleByIndex_v2(c.c_uint(0), c.byref(handle)) and handle.value)
        except (OSError, AttributeError):
            single = False

        def read():
            memory = _Memory()
            try:
                if (not nv.nvmlDeviceGetMemoryInfo(handle, c.byref(memory))
                        and 0 < memory.total < 2**50 and memory.free <= memory.total):
                    return (memory.total, memory.free) if include_total else memory.free
            except (OSError, AttributeError):
                pass
            return None

        yield read if single else None
    finally:
        nv.nvmlShutdown()


def backend(executable, env, enabled, *, previous=None, preferred=None):
    """Select only a known compatible installed runtime. Never override user GPU policy."""
    if not enabled or os.name != "nt" or _OVERRIDES.intersection(env):
        return None, None
    try:
        root = executable.parent / "lib" / "ollama"
        if not root.is_dir():
            return None, None
        device = _device()
        if device and (7, 5) <= device.capability < (13, 0):
            # A retry favors the alternate. A new server can favor the
            # last verified runtime, subject to every compatibility check.
            prefer_12 = previous == "cuda_v13" if previous else preferred == "cuda_v12"
            for major in ((12, 13) if prefer_12 else (13, 12)):
                if device.driver < major * 1000 or (major == 12 and device.capability >= (10, 0)):
                    continue
                folder = root / f"cuda_v{major}"
                if (folder / "ggml-cuda.dll").is_file() and (folder / f"cudart64_{major}.dll").is_file():
                    return folder.name, device.free
    except (OSError, AttributeError):
        pass
    return None, None
