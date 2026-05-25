# -*- coding: utf-8 -*-
"""
m2_dll_injector.py - DLL 注入器 (64位Python -> 32位进程)

将 m2_attack_dll.dll 注入到目标游戏进程中。
关键：从目标32位进程中获取正确的 LoadLibraryW 地址，
而非使用64位Python本地的地址。

用法:
    from m2_dll_injector import inject_dll, is_dll_injected, InjectResult
    result = inject_dll(pid, r"C:/path/to/m2_attack_dll.dll")
"""

import ctypes
import os
import struct
import traceback

from pathlib import Path

from .log_util import log_exception_module

# Windows 常量
PROCESS_CREATE_THREAD = 0x0002
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_READ = 0x0010
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010


class InjectResult:
    def __init__(self, ok: bool, error: str = ""):
        self.ok = ok
        self.error = error


# ---------- ctypes 类型别名 ----------
LPVOID = ctypes.c_void_p
SIZE_T = ctypes.c_size_t
DWORD = ctypes.c_uint32
BOOL = ctypes.c_int
HANDLE = ctypes.c_void_p


class MODULEENTRY32W(ctypes.Structure):
    """MODULEENTRY32W 用于枚举目标进程的模块"""
    _fields_ = [
        ("dwSize",       DWORD),
        ("th32ModuleID", DWORD),
        ("th32ProcessID",DWORD),
        ("GlblcntUsage", DWORD),
        ("ProccntUsage", DWORD),
        ("modBaseAddr",  LPVOID),
        ("modBaseSize",  DWORD),
        ("hModule",      LPVOID),
        ("szModule",     ctypes.c_wchar * 256),
        ("szExePath",    ctypes.c_wchar * 260),
    ]


def _setup_kernel32(kernel32):
    """声明 kernel32 函数的 argtypes + restype（64位兼容）"""
    kernel32.OpenProcess.argtypes = [DWORD, BOOL, DWORD]
    kernel32.OpenProcess.restype = HANDLE

    kernel32.VirtualAllocEx.argtypes = [HANDLE, LPVOID, SIZE_T, DWORD, DWORD]
    kernel32.VirtualAllocEx.restype = LPVOID

    kernel32.WriteProcessMemory.argtypes = [HANDLE, LPVOID, LPVOID, SIZE_T, ctypes.POINTER(SIZE_T)]
    kernel32.WriteProcessMemory.restype = BOOL

    kernel32.VirtualFreeEx.argtypes = [HANDLE, LPVOID, SIZE_T, DWORD]
    kernel32.VirtualFreeEx.restype = BOOL

    kernel32.CreateRemoteThread.argtypes = [HANDLE, LPVOID, SIZE_T, LPVOID, LPVOID, DWORD, ctypes.POINTER(DWORD)]
    kernel32.CreateRemoteThread.restype = HANDLE

    kernel32.WaitForSingleObject.argtypes = [HANDLE, DWORD]
    kernel32.WaitForSingleObject.restype = DWORD

    kernel32.GetExitCodeThread.argtypes = [HANDLE, ctypes.POINTER(DWORD)]
    kernel32.GetExitCodeThread.restype = BOOL

    kernel32.CloseHandle.argtypes = [HANDLE]
    kernel32.CloseHandle.restype = BOOL

    kernel32.CreateToolhelp32Snapshot.argtypes = [DWORD, DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = HANDLE

    kernel32.Module32FirstW.argtypes = [HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    kernel32.Module32FirstW.restype = BOOL

    kernel32.Module32NextW.argtypes = [HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    kernel32.Module32NextW.restype = BOOL


def _get_remote_load_library_w(pid: int):
    """
    从32位目标进程中获取 LoadLibraryW 的正确地址。

    64位Python的 GetProcAddress 返回64位地址，不能直接用于32位进程。
    正确做法：
    1. 用 CreateToolhelp32Snapshot 枚举目标进程的模块，找到 kernel32.dll 基址
    2. 解析本地 SysWOW64/kernel32.dll 的PE导出表，找到 LoadLibraryW 的 RVA
    3. 目标地址 = 目标基址 + RVA
    """
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _setup_kernel32(kernel32)

    # Step 1: 枚举目标进程模块，找 kernel32.dll 基址
    snapshot = kernel32.CreateToolhelp32Snapshot(
        DWORD(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32), DWORD(pid))
    if not snapshot or snapshot == ctypes.c_void_p(-1).value:
        return None, f"CreateToolhelp32Snapshot failed err={ctypes.get_last_error()}"

    target_base = None
    me32 = MODULEENTRY32W()
    me32.dwSize = ctypes.sizeof(me32)

    if kernel32.Module32FirstW(snapshot, ctypes.byref(me32)):
        while True:
            if me32.szModule.lower() == "kernel32.dll":
                target_base = me32.modBaseAddr
                break
            if not kernel32.Module32NextW(snapshot, ctypes.byref(me32)):
                break
    kernel32.CloseHandle(snapshot)

    if not target_base:
        return None, "kernel32.dll not found in target process"

    # Step 2: 解析本地 32-bit kernel32.dll 的 PE 导出表
    syswow64_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "SysWOW64", "kernel32.dll")
    if not os.path.isfile(syswow64_path):
        return None, f"{syswow64_path} not found"

    try:
        with open(syswow64_path, "rb") as f:
            pe_data = f.read()
    except Exception as e:
        return None, f"read {syswow64_path} failed: {e}"

    # DOS header → e_lfanew
    if len(pe_data) < 0x40:
        return None, "kernel32.dll too small"
    e_lfanew = struct.unpack_from("<I", pe_data, 0x3C)[0]

    # PE32 optional header magic check
    opt_offset = e_lfanew + 24
    if len(pe_data) < opt_offset + 2:
        return None, "PE header truncated"
    magic = struct.unpack_from("<H", pe_data, opt_offset)[0]
    if magic != 0x10B:  # PE32
        return None, f"Expected PE32 magic=0x10B, got {hex(magic)}"

    # ---- RVA → FileOffset 转换表 ----
    # PE文件中节表紧跟在 optional header 之后
    num_sections_offset = e_lfanew + 6
    opt_header_size = struct.unpack_from("<H", pe_data, e_lfanew + 20)[0]
    sections_offset = opt_offset + opt_header_size
    num_sections = struct.unpack_from("<H", pe_data, num_sections_offset)[0]

    sections = []
    for i in range(num_sections):
        sec_off = sections_offset + i * 40
        if sec_off + 40 > len(pe_data):
            break
        sec_rva = struct.unpack_from("<I", pe_data, sec_off + 12)[0]
        sec_vsize = struct.unpack_from("<I", pe_data, sec_off + 8)[0]
        sec_rawsize = struct.unpack_from("<I", pe_data, sec_off + 16)[0]
        sec_rawoff = struct.unpack_from("<I", pe_data, sec_off + 20)[0]
        sections.append((sec_rva, sec_vsize, sec_rawoff, sec_rawsize))

    def rva_to_offset(rva):
        for sec_rva, sec_vsize, sec_rawoff, sec_rawsize in sections:
            if sec_rva <= rva < sec_rva + max(sec_vsize, sec_rawsize):
                return rva - sec_rva + sec_rawoff
        return rva  # fallback

    # Export directory RVA (PE32 optional header offset 96)
    if len(pe_data) < opt_offset + 100:
        return None, "Optional header truncated"
    export_dir_rva = struct.unpack_from("<I", pe_data, opt_offset + 96)[0]
    if not export_dir_rva:
        return None, "No export directory in kernel32.dll"

    # Export directory fields (用文件偏移读取)
    export_dir_off = rva_to_offset(export_dir_rva)
    if len(pe_data) < export_dir_off + 40:
        return None, "Export directory truncated"
    num_names = struct.unpack_from("<I", pe_data, export_dir_off + 24)[0]
    addr_of_functions_rva = struct.unpack_from("<I", pe_data, export_dir_off + 28)[0]
    addr_of_names_rva = struct.unpack_from("<I", pe_data, export_dir_off + 32)[0]
    addr_of_name_ordinals_rva = struct.unpack_from("<I", pe_data, export_dir_off + 36)[0]

    addr_of_functions_off = rva_to_offset(addr_of_functions_rva)
    addr_of_names_off = rva_to_offset(addr_of_names_rva)
    addr_of_name_ordinals_off = rva_to_offset(addr_of_name_ordinals_rva)

    # 搜索 LoadLibraryW
    for i in range(num_names):
        name_ptr_off = addr_of_names_off + i * 4
        if name_ptr_off + 4 > len(pe_data):
            break
        name_rva = struct.unpack_from("<I", pe_data, name_ptr_off)[0]
        name_off = rva_to_offset(name_rva)
        name_end = pe_data.find(b"\x00", name_off)
        if name_end < 0:
            continue
        name = pe_data[name_off:name_end]
        if name == b"LoadLibraryW":
            ordinal_off = addr_of_name_ordinals_off + i * 2
            ordinal_idx = struct.unpack_from("<H", pe_data, ordinal_off)[0]
            func_entry_off = addr_of_functions_off + ordinal_idx * 4
            func_rva = struct.unpack_from("<I", pe_data, func_entry_off)[0]
            result_addr = target_base + func_rva
            return result_addr, f"base={hex(target_base)} rva={hex(func_rva)} addr={hex(result_addr)}"

    return None, "LoadLibraryW not found in kernel32.dll exports"


def inject_dll(pid: int, dll_path: str | Path) -> InjectResult:
    """将 DLL 注入到目标32位进程中（从64位Python调用）。"""
    dll_path = Path(dll_path).resolve()
    if not dll_path.exists():
        return InjectResult(False, f"DLL not found: {dll_path}")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _setup_kernel32(kernel32)

    handle = None
    try:
        # 1. 打开目标进程
        access = PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ
        handle = kernel32.OpenProcess(DWORD(access), BOOL(0), DWORD(pid))
        if not handle:
            return InjectResult(False, f"OpenProcess failed pid={pid} err={ctypes.get_last_error()}")

        try:
            # 2. 获取目标进程中32位 LoadLibraryW 的正确地址
            load_library_addr, addr_info = _get_remote_load_library_w(pid)
            if not load_library_addr:
                return InjectResult(False, f"Cannot find LoadLibraryW: {addr_info}")

            # 3. 在目标进程中分配内存并写入 DLL 路径
            dll_path_bytes = str(dll_path).encode("utf-16-le") + b"\x00\x00"
            path_size = len(dll_path_bytes)

            remote_buf = kernel32.VirtualAllocEx(
                handle, LPVOID(0), SIZE_T(path_size),
                DWORD(MEM_COMMIT | MEM_RESERVE), DWORD(PAGE_READWRITE))
            if not remote_buf:
                return InjectResult(False, f"VirtualAllocEx failed err={ctypes.get_last_error()}")

            written = SIZE_T(0)
            ok = kernel32.WriteProcessMemory(
                handle, remote_buf,
                ctypes.cast(dll_path_bytes, LPVOID),
                SIZE_T(path_size), ctypes.byref(written))
            if not ok or written.value != path_size:
                err = ctypes.get_last_error()
                kernel32.VirtualFreeEx(handle, remote_buf, SIZE_T(0), DWORD(MEM_RELEASE))
                return InjectResult(False, f"WriteProcessMemory failed err={err} wrote={written.value}/{path_size}")

            # 4. 创建远程线程调用 LoadLibraryW
            tid = DWORD(0)
            thread = kernel32.CreateRemoteThread(
                handle, LPVOID(0), SIZE_T(0),
                LPVOID(load_library_addr),
                remote_buf,
                DWORD(0), ctypes.byref(tid))
            if not thread:
                err = ctypes.get_last_error()
                kernel32.VirtualFreeEx(handle, remote_buf, SIZE_T(0), DWORD(MEM_RELEASE))
                return InjectResult(False, f"CreateRemoteThread failed err={err}")

            # 5. 等待加载完成
            kernel32.WaitForSingleObject(thread, DWORD(10000))

            exit_code = DWORD(0)
            kernel32.GetExitCodeThread(thread, ctypes.byref(exit_code))

            # 6. 清理
            kernel32.VirtualFreeEx(handle, remote_buf, SIZE_T(0), DWORD(MEM_RELEASE))
            kernel32.CloseHandle(thread)

            if exit_code.value == 0:
                return InjectResult(False, f"LoadLibraryW returned NULL (DLL init failed?) addr_info={addr_info}")

            return InjectResult(True)

        except Exception as e:
            return InjectResult(False, f"exception: {e}\n{traceback.format_exc()}")
    except Exception as e:
        return InjectResult(False, f"exception(outer): {e}\n{traceback.format_exc()}")
    finally:
        if handle:
            try:
                kernel32.CloseHandle(handle)
            except Exception as exc:
                log_exception_module("[V2_INJECT] CloseHandle", exc, key="inj_close")


def is_dll_injected(pid: int) -> bool:
    """检查 DLL 是否已注入（通过尝试连接命名管道）。"""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileA.argtypes = [ctypes.c_char_p, DWORD, DWORD, LPVOID, DWORD, DWORD, HANDLE]
    kernel32.CreateFileA.restype = HANDLE
    kernel32.CloseHandle.argtypes = [HANDLE]
    kernel32.CloseHandle.restype = ctypes.c_int

    pipe_name = f"\\\\.\\pipe\\M2RunnerV2_Attack_{pid}"
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    pipe = kernel32.CreateFileA(
        pipe_name.encode("ascii"),
        DWORD(0x80000000), DWORD(0), LPVOID(0), DWORD(3), DWORD(0), HANDLE(0))
    if pipe is None or pipe == INVALID_HANDLE_VALUE:
        return False
    kernel32.CloseHandle(pipe)
    return True
