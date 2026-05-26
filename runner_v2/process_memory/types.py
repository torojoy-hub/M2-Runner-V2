# -*- coding: utf-8 -*-
import ctypes
import math
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None


from ..win_process import (
    MEM_COMMIT,
    MEM_RELEASE,
    MEM_RESERVE,
    PAGE_GUARD,
    PAGE_NOACCESS,
    PROCESS_ACCESS_INJECT,
    PROCESS_ACCESS_SCAN,
    PROCESS_CREATE_THREAD,
    PROCESS_QUERY_INFORMATION,
    PROCESS_VM_OPERATION,
    PROCESS_VM_READ,
    PROCESS_VM_WRITE,
    SYNCHRONIZE,
    alloc_remote_executable,
)

WAIT_OBJECT_0 = 0x00000000

from ..core.offsets import legacy_offset_dict

M2_OFFSETS = legacy_offset_dict()


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", ctypes.c_ulong),
        ("RegionSize", ctypes.c_size_t),
        ("State", ctypes.c_ulong),
        ("Protect", ctypes.c_ulong),
        ("Type", ctypes.c_ulong),
    ]


@dataclass
class MonsterRow:
    obj: int
    x: float
    y: float
    z: float
    id: int = 0
    hp: int = 0
    max_hp: int = 0
    level: int = 0
    name: str = ""
    model: str = ""
    dist: float = 999999.0
    sx: int | None = None
    sy: int | None = None
    seen_at: float = 0.0




class ProcessMemoryBase:
    def __init__(self, cfg: dict, log):
        self.pipe_client = None
        self.cfg = cfg
        self.log = log
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._bind_kernel32()
        self.handle = None
        self.pid = 0
        self.can_execute = False
        self.module_cache: dict[str, tuple[int, int]] = {}
        self.rows: list[MonsterRow] = []
        self.last_scan_at = 0.0
        self.last_full_scan_at = 0.0
        self.last_refresh_at = 0.0
        self.last_tree_log_at = 0.0
        self.last_tree_fail_log_at = 0.0
        self.last_player_log_at = 0.0
        self.last_scan_debug = {}
        self._last_good_player_xy: tuple[float, float] | None = None
        self._pipe_scan_fail_until = 0.0
        self._full_scan_blocked_until = 0.0
        self._last_tree_pipe_failed = False
        self._last_rpm_tree_at = 0.0
        # DLL injection attack channel
        self.dll_injected = False
        self.last_inject_attempt_at = 0.0
        self.inject_cooldown_sec = 5.0
        self._closing = False
        self._io_lock = threading.RLock()
        self._last_write_target_id = 0
        self._dll_config_pending = False
        self._dll_config_applied = False
        self._dll_route_ok: bool | None = None
        self._exc_log_state: dict = {}
        # obj -> {"streak": int, "first_at": float} for debounced is_dead()
        self._dead_confirm_state: dict[int, dict] = {}

    def _bind_kernel32(self) -> None:
        self.kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        self.kernel32.OpenProcess.restype = ctypes.c_void_p
        self.kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        self.kernel32.CloseHandle.restype = ctypes.c_int
        self.kernel32.ReadProcessMemory.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        self.kernel32.ReadProcessMemory.restype = ctypes.c_int
        self.kernel32.WriteProcessMemory.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        self.kernel32.WriteProcessMemory.restype = ctypes.c_int
        self.kernel32.VirtualAllocEx.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_uint32,
            ctypes.c_uint32,
        ]
        self.kernel32.VirtualAllocEx.restype = ctypes.c_void_p
        self.kernel32.VirtualFreeEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
        self.kernel32.VirtualFreeEx.restype = ctypes.c_int
        self.kernel32.CreateRemoteThread.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        self.kernel32.CreateRemoteThread.restype = ctypes.c_void_p
        self.kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self.kernel32.WaitForSingleObject.restype = ctypes.c_uint32
        self.kernel32.GetExitCodeThread.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        self.kernel32.GetExitCodeThread.restype = ctypes.c_int

