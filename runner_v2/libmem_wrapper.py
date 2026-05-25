# -*- coding: utf-8 -*-
"""
libmem ctypes 封装层（独立实验工具用，Runner 主路径不依赖）。

Runner 背包扫描请用 ProcessMemory.scan_inventory_rpm()。
仅 pickup_test_libmem / quiz_hook 等根目录脚本 import 本模块。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any


# ============================================================
#  CTYPES 类型定义
# ============================================================

class lm_process_t(ctypes.Structure):
    _fields_ = [
        ("pid", ctypes.c_uint32),
        ("ppid", ctypes.c_uint32),
        ("arch", ctypes.c_uint32),
        ("_pad1", ctypes.c_uint32),    # padding to align bits to 8
        ("bits", ctypes.c_size_t),      # lm_size_t = size_t = 8 bytes
        ("start_time", ctypes.c_uint64),
        ("path", ctypes.c_char * 260),
        ("name", ctypes.c_char * 260),
    ]


class lm_module_t(ctypes.Structure):
    _fields_ = [
        ("base", ctypes.c_uint64),      # lm_address_t = uintptr_t = 8
        ("end", ctypes.c_uint64),
        ("size", ctypes.c_size_t),      # lm_size_t = 8 bytes
        ("path", ctypes.c_char * 260),
        ("name", ctypes.c_char * 260),
    ]


class lm_inst_t(ctypes.Structure):
    _fields_ = [
        ("mnemonic", ctypes.c_char * 32),
        ("op_str", ctypes.c_char * 160),
        ("address", ctypes.c_void_p),
        ("size", ctypes.c_uint32),
        ("bytes", ctypes.c_uint8 * 16),
    ]


# ============================================================
#  libmem 单例加载
# ============================================================

_LIB = None


def _get_lib() -> ctypes.CDLL:
    global _LIB
    if _LIB is not None:
        return _LIB
    # 尝试多个路径
    dll_paths = [
        Path(__file__).parent.parent / "libmem.dll",
        Path(__file__).parent / "libmem.dll",
        Path.cwd() / "libmem.dll",
    ]
    for p in dll_paths:
        if p.exists():
            _LIB = ctypes.CDLL(str(p.resolve()))
            _setup_funcs(_LIB)
            return _LIB
    raise RuntimeError(
        f"libmem.dll not found. Tried: {[str(p) for p in dll_paths]}"
    )


# ============================================================
#  函数签名配置
# ============================================================

def _setup_funcs(dll: ctypes.CDLL):
    """配置所有函数参数/返回类型"""
    # ---------- Process ----------
    dll.LM_FindProcess.argtypes = [
        ctypes.c_char_p,
        ctypes.POINTER(lm_process_t),
    ]
    dll.LM_FindProcess.restype = ctypes.c_bool

    dll.LM_GetProcess.argtypes = [
        ctypes.POINTER(lm_process_t),
    ]
    dll.LM_GetProcess.restype = ctypes.c_bool

    dll.LM_GetProcessEx.argtypes = [
        ctypes.c_uint32,
        ctypes.POINTER(lm_process_t),
    ]
    dll.LM_GetProcessEx.restype = ctypes.c_bool

    # ---------- Module ----------
    dll.LM_FindModule.argtypes = [
        ctypes.c_char_p,
        ctypes.POINTER(lm_module_t),
    ]
    dll.LM_FindModule.restype = ctypes.c_bool

    dll.LM_FindModuleEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_char_p,
        ctypes.POINTER(lm_module_t),
    ]
    dll.LM_FindModuleEx.restype = ctypes.c_bool

    # ---------- Memory ----------
    dll.LM_ReadMemoryEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    dll.LM_ReadMemoryEx.restype = ctypes.c_bool

    dll.LM_WriteMemoryEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    dll.LM_WriteMemoryEx.restype = ctypes.c_bool

    dll.LM_ProtMemoryEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64,
        ctypes.c_size_t,       # lm_size_t = 8 bytes on x64
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    dll.LM_ProtMemoryEx.restype = ctypes.c_bool

    dll.LM_AllocMemoryEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64,       # lm_address_t = 8 bytes on x64
        ctypes.c_size_t,       # lm_size_t = 8 bytes on x64
        ctypes.c_uint32,
    ]
    dll.LM_AllocMemoryEx.restype = ctypes.c_uint64  # lm_address_t

    dll.LM_FreeMemoryEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64,
    ]
    dll.LM_FreeMemoryEx.restype = ctypes.c_bool

    dll.LM_SetMemoryEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64,
        ctypes.c_uint8,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    dll.LM_SetMemoryEx.restype = ctypes.c_bool

    # ---------- Deep Pointer ----------
    dll.LM_DeepPointerEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint64),
    ]
    dll.LM_DeepPointerEx.restype = ctypes.c_bool

    # ---------- Pattern Scan ----------
    dll.LM_PatternScanEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64, ctypes.c_uint32,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_uint64),
    ]
    dll.LM_PatternScanEx.restype = ctypes.c_bool

    dll.LM_DataScanEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    dll.LM_DataScanEx.restype = ctypes.c_bool

    # ---------- Hook ----------
    dll.LM_HookCode.argtypes = [
        ctypes.c_uint64,
        ctypes.c_uint64,
        ctypes.POINTER(ctypes.c_uint64),
    ]
    dll.LM_HookCode.restype = ctypes.c_bool

    dll.LM_HookCodeEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64,
        ctypes.c_uint64,
        ctypes.POINTER(ctypes.c_uint64),
    ]
    dll.LM_HookCodeEx.restype = ctypes.c_bool

    dll.LM_UnhookCode.argtypes = [ctypes.c_uint64]
    dll.LM_UnhookCode.restype = ctypes.c_bool

    dll.LM_UnhookCodeEx.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_uint64,
        ctypes.c_uint64,
        ctypes.c_uint64,
    ]
    dll.LM_UnhookCodeEx.restype = ctypes.c_bool

    # ---------- Assembly ----------
    dll.LM_Assemble.restype = ctypes.c_void_p  # lm_inst_t*
    # LM_CodeLength
    dll.LM_CodeLength.argtypes = [
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    dll.LM_CodeLength.restype = ctypes.c_bool

    # ---------- Module I/O ----------
    dll.LM_LoadModule.argtypes = [
        ctypes.POINTER(lm_process_t),
        ctypes.c_char_p,
        ctypes.POINTER(lm_module_t),
    ]
    dll.LM_LoadModule.restype = ctypes.c_bool


# ============================================================
#  Pythonic 封装
# ============================================================

class LibmemProcess:
    """libmem 进程操作封装"""

    def __init__(self):
        self._lib = _get_lib()
        self._proc = lm_process_t()
        self._proc_valid = False
        self._modules: dict[str, lm_module_t] = {}

    @property
    def pid(self) -> int:
        return int(self._proc.pid) if self._proc_valid else 0

    # ---------- Process ----------

    def find_process(self, keyword: str = "game_m2.exe") -> bool:
        """按名称查找进程（可能在某些环境慢，建议用 open_by_pid）"""
        proc = lm_process_t()
        try:
            ok = self._lib.LM_FindProcess(keyword.encode(), ctypes.byref(proc))
            if ok:
                self._proc = proc
                self._proc_valid = True
                return True
        except Exception as exc:
            from .log_util import log_exception_module

            log_exception_module("[V2_LIBMEM] find_process", exc, key="libmem_find")
        return False

    def open_by_pid(self, pid: int) -> bool:
        """按 PID 打开进程（只填 PID，libmem Ex 函数会自动 OpenProcess）"""
        self._proc.pid = ctypes.c_uint32(pid)
        self._proc_valid = True
        return True

    def get_process_info(self) -> dict:
        return {
            "pid": int(self._proc.pid),
            "ppid": int(self._proc.ppid),
            "bits": int(self._proc.bits),
            "name": self._proc.name.decode("utf-8", errors="replace"),
            "path": self._proc.path.decode("utf-8", errors="replace"),
        }

    # ---------- Module ----------

    def find_module(self, name: str = "game_m2.exe", base_hint: int = 0) -> int | None:
        """查找模块基址。如果 base_hint 不为 0 则直接使用（跳过 API 调用）"""
        if base_hint:
            mod = lm_module_t()
            mod.base = base_hint
            self._modules[name] = mod
            return base_hint

        mod = lm_module_t()
        if self._proc_valid:
            ok = self._lib.LM_FindModuleEx(
                ctypes.byref(self._proc),
                name.encode(),
                ctypes.byref(mod),
            )
        else:
            ok = self._lib.LM_FindModule(
                name.encode(),
                ctypes.byref(mod),
            )
        if not ok:
            return None
        self._modules[name] = mod
        return int(mod.base)

    def get_module_base(self, name: str = "game_m2.exe") -> int:
        if name in self._modules:
            return int(self._modules[name].base)
        result = self.find_module(name)
        return result or 0

    # ---------- Memory Read ----------

    def read_bytes(self, addr: int, size: int) -> bytes:
        buf = ctypes.create_string_buffer(size)
        nread = ctypes.c_uint32(0)
        ok = self._lib.LM_ReadMemoryEx(
            ctypes.byref(self._proc),
            ctypes.c_uint64(addr),
            buf,
            ctypes.c_uint32(size),
            ctypes.byref(nread),
        )
        if not ok:
            return b""
        return buf.raw[: nread.value]

    def read_u32(self, addr: int) -> int:
        data = self.read_bytes(addr, 4)
        if len(data) < 4:
            return 0
        return struct.unpack_from("<I", data, 0)[0]

    def read_u64(self, addr: int) -> int:
        data = self.read_bytes(addr, 8)
        if len(data) < 8:
            return 0
        return struct.unpack_from("<Q", data, 0)[0]

    def read_float(self, addr: int) -> float:
        data = self.read_bytes(addr, 4)
        if len(data) < 4:
            return 0.0
        return struct.unpack_from("<f", data, 0)[0]

    def read_string(self, addr: int, max_len: int = 128) -> str:
        data = self.read_bytes(addr, max_len)
        null_idx = data.find(b"\x00")
        if null_idx >= 0:
            data = data[:null_idx]
        return data.decode("utf-8", errors="replace")

    def read_i32(self, addr: int) -> int:
        data = self.read_bytes(addr, 4)
        if len(data) < 4:
            return 0
        return struct.unpack_from("<i", data, 0)[0]

    def read_u16(self, addr: int) -> int:
        data = self.read_bytes(addr, 2)
        if len(data) < 2:
            return 0
        return struct.unpack_from("<H", data, 0)[0]

    # ---------- Memory Write ----------

    def write_bytes(self, addr: int, data: bytes) -> bool:
        nwritten = ctypes.c_uint32(0)
        return self._lib.LM_WriteMemoryEx(
            ctypes.byref(self._proc),
            ctypes.c_uint64(addr),
            ctypes.c_char_p(data),
            ctypes.c_uint32(len(data)),
            ctypes.byref(nwritten),
        )

    def write_u32(self, addr: int, value: int) -> bool:
        return self.write_bytes(addr, struct.pack("<I", value))

    def write_float(self, addr: int, value: float) -> bool:
        return self.write_bytes(addr, struct.pack("<f", value))

    # ---------- Pointer Chain ----------

    def resolve_pointer(self, base: int, offsets: list[int]) -> int | None:
        """解析指针链（同 CE 指针扫描）"""
        off_arr = (ctypes.c_uint32 * len(offsets))(*offsets)
        result = ctypes.c_uint64(0)
        ok = self._lib.LM_DeepPointerEx(
            ctypes.byref(self._proc),
            ctypes.c_uint64(base),
            off_arr,
            ctypes.c_uint32(len(offsets)),
            ctypes.byref(result),
        )
        if not ok:
            return None
        return int(result.value)

    # ---------- Pattern Scan ----------

    def pattern_scan(
        self, pattern: str, module: str = "game_m2.exe", start: int = 0, size: int = 0
    ) -> int | None:
        """特征码扫描。pattern 格式: '48 8B 05 ?? ?? 00 00'（?? 表示通配）"""
        mod = self._modules.get(module)
        if not mod and not self.find_module(module):
            return None
        mod = self._modules[module]
        base = int(mod.base)
        if start == 0:
            start = base
        if size == 0:
            size = int(mod.size)

        result = ctypes.c_uint64(0)
        ok = self._lib.LM_PatternScanEx(
            ctypes.byref(self._proc),
            ctypes.c_uint64(start),
            ctypes.c_uint32(size),
            pattern.encode(),
            ctypes.byref(result),
        )
        if not ok:
            return None
        return int(result.value)

    def scan_all_pattern(
        self, pattern: str, module: str = "game_m2.exe"
    ) -> list[int]:
        """扫描所有匹配的地址"""
        results = []
        addr = self.pattern_scan(pattern, module)
        while addr:
            results.append(addr)
            mod = self._modules.get(module)
            if not mod:
                break
            base = int(mod.base)
            end = base + int(mod.size)
            if addr + 1 >= end:
                break
            addr = self.pattern_scan(pattern, module, addr + 1, end - addr - 1)
        return results

    # ---------- Data Scan ----------

    def data_scan(self, value: int, module: str = "game_m2.exe") -> list[int]:
        """扫描所有值为 value 的 DWORD"""
        mod = self._modules.get(module)
        if not mod and not self.find_module(module):
            return []
        mod = self._modules[module]
        base = int(ctypes.c_void_p(mod.base).value)
        size = int(mod.size)

        max_results = ctypes.c_uint32(4096)
        addrs = (ctypes.c_uint32 * max_results.value)()
        nfound = ctypes.c_size_t(0)
        val = ctypes.c_uint32(value)

        ok = self._lib.LM_DataScanEx(
            ctypes.byref(self._proc),
            ctypes.c_void_p(base),
            ctypes.c_uint32(size),
            ctypes.byref(val),
            ctypes.c_uint32(4),
            addrs,
            ctypes.c_size_t(max_results.value),
            ctypes.byref(nfound),
        )
        if not ok:
            return []
        return [int(addrs[i]) for i in range(nfound.value)]

    # ---------- Memory Protection ----------

    def protect(self, addr: int, size: int, prot: int) -> int | None:
        """修改内存保护属性。返回旧的保护属性"""
        old = ctypes.c_uint32(0)
        ok = self._lib.LM_ProtMemoryEx(
            ctypes.byref(self._proc),
            ctypes.c_uint64(addr),
            ctypes.c_size_t(size),
            ctypes.c_uint32(prot),
            ctypes.byref(old),
        )
        if not ok:
            return None
        return int(old.value)

    def allocate(self, addr: int, size: int, prot: int) -> int | None:
        """在远程进程分配内存"""
        result = self._lib.LM_AllocMemoryEx(
            ctypes.byref(self._proc),
            ctypes.c_uint64(addr),
            ctypes.c_size_t(size),
            ctypes.c_uint32(prot),
        )
        addr_val = int(result)
        return addr_val if addr_val else None

    def free(self, addr: int) -> bool:
        return bool(self._lib.LM_FreeMemoryEx(
            ctypes.byref(self._proc),
            ctypes.c_uint64(addr),
        ))

    # ---------- Hook ----------

    def hook(self, target_addr: int, handler_addr: int) -> int | None:
        """设置本地 Hook。返回 trampoline 地址"""
        original = ctypes.c_uint64(0)
        ok = self._lib.LM_HookCode(
            ctypes.c_uint64(target_addr),
            ctypes.c_uint64(handler_addr),
            ctypes.byref(original),
        )
        if not ok:
            return None
        return int(original.value)

    def hook_ex(self, target_addr: int, handler_addr: int) -> int | None:
        """设置远程进程 Hook。返回原始函数 trampoline 在目标进程中的地址"""
        trampoline = ctypes.c_uint64(0)
        ok = self._lib.LM_HookCodeEx(
            ctypes.byref(self._proc),
            ctypes.c_uint64(target_addr),
            ctypes.c_uint64(handler_addr),
            ctypes.byref(trampoline),
        )
        if not ok:
            return None
        return int(trampoline.value)

    def unhook(self, target_addr: int) -> bool:
        return bool(self._lib.LM_UnhookCode(ctypes.c_uint64(target_addr)))

    # ---------- Module Load (DLL Injection) ----------

    def inject_dll(self, dll_path: str) -> int | None:
        """注入 DLL 到进程。返回模块基址"""
        dll_path = os.path.abspath(dll_path)
        mod = lm_module_t()
        ok = self._lib.LM_LoadModuleEx(
            ctypes.byref(self._proc),
            dll_path.encode(),
            ctypes.byref(mod),
        )
        if not ok:
            return None
        self._modules[os.path.basename(dll_path)] = mod
        return int(ctypes.c_void_p(mod.base).value)

    # ---------- Assembly ----------

    def assemble(self, code: str, address: int = 0) -> bytes | None:
        """汇编代码为机器码。自动获取架构"""
        size = ctypes.c_size_t(0)
        ok = self._lib.LM_CodeLength(
            ctypes.c_void_p(0),
            ctypes.c_size_t(0),
            ctypes.byref(size),
        )
        if not ok:
            return None

        payload_ptr = self._lib.LM_AssembleEx(
            code.encode(),
            ctypes.c_int(0),  # arch: 0 = auto/64bit
            ctypes.c_void_p(address),
            ctypes.byref(ctypes.c_size_t(0)),
        )
        if not payload_ptr:
            return None
        # 这里 payload_ptr 是 lm_payload_t*, bytes at offset 0
        return ctypes.string_at(payload_ptr, size.value)

    # ---------- Utility ----------

    def resolve_ptr_chain_from_module(
        self, module: str, module_offset: int, offsets: list[int]
    ) -> int | None:
        """从模块基址 + 偏移 + 指针链解析最终地址"""
        mod_base = self.get_module_base(module)
        if not mod_base:
            return None
        start = mod_base + module_offset
        return self.resolve_pointer(start, offsets)

    def read_u32_ptr_chain(self, module: str, module_offset: int, offsets: list[int]) -> int:
        """读取指针链最终地址的 DWORD 值"""
        addr = self.resolve_ptr_chain_from_module(module, module_offset, offsets)
        if not addr:
            return 0
        return self.read_u32(addr)

    def read_player_coord(self) -> tuple[float, float] | None:
        """通过 player_static_coord 读取玩家坐标"""
        mod = self._modules.get("game_m2.exe")
        if not mod:
            return None
        base = int(ctypes.c_void_p(mod.base).value)
        x = self.read_float(base + 0x00DED268)
        y = self.read_float(base + 0x00DED26C)
        return (x, y)
