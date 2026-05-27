# -*- coding: utf-8 -*-
from __future__ import annotations

import ctypes
import math
import struct
import time

from ..log_util import log_exception, log_exception_throttled
from ..win_process import (
    MEM_RELEASE,
    PROCESS_ACCESS_INJECT,
    PROCESS_ACCESS_SCAN,
    alloc_remote_executable,
)
from .types import M2_OFFSETS, MonsterRow, ProcessMemoryBase, psutil


class ProcessMemoryIO(ProcessMemoryBase):
    def open(self, pid: int) -> bool:
        if self.handle and self.pid == int(pid):
            return True
        self.close()
        h = self.kernel32.OpenProcess(PROCESS_ACCESS_INJECT, False, int(pid))
        self.can_execute = bool(h)
        if not h:
            err = ctypes.get_last_error()
            self.log(f"[V2_MEM] open inject access failed pid={pid} err={err}")
            h = self.kernel32.OpenProcess(PROCESS_ACCESS_SCAN, False, int(pid))
            self.can_execute = False
        if not h:
            err = ctypes.get_last_error()
            self.log(f"[V2_MEM] open failed pid={pid} err={err}")
            return False
        self.handle = h
        self.pid = int(pid)
        self.module_cache.clear()
        if not self.can_execute:
            self.log("[V2_MEM] opened read-only; attack calls require administrator/full access")
        self._closing = False
        if bool(self.cfg.get("dll_attack_enabled", False)) and bool(self.cfg.get("dll_attack_auto_inject", True)):
            attach_timeout = float(
                self.cfg.get(
                    "dll_attach_timeout_sec",
                    self.cfg.get("dll_connect_timeout_sec", 12.0),
                )
            )
            ready = self.ensure_dll_ready(timeout_sec=min(attach_timeout, 2.5))
            if not ready:
                self.log(
                    "[V2_DLL] pipe not ready at start (error 231=pipe busy: "
                    "先完全退出 Runner/游戏再开，或以管理员运行)"
                )
        return True

    def is_dll_pipe_ready(self) -> bool:
        return bool(self.dll_injected and self.pipe_client and not self._closing)

    def ensure_dll_ready(self, timeout_sec: float = 10.0) -> bool:
        """阻塞等待 DLL 注入 + 管道连通（启动时调用，避免未连上就选怪攻击）。"""
        if self._closing:
            return False
        if self.is_dll_pipe_ready():
            return True
        if not bool(self.cfg.get("dll_attack_enabled", False)):
            return False
        deadline = time.time() + max(0.0, float(timeout_sec))
        self.last_inject_attempt_at = 0.0
        while not self._closing:
            if self._try_inject_dll():
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.5)
        return False

    def close(self) -> None:
        """安全关闭 ProcessMemory，不抛出任何异常"""
        self._closing = True
        # 清理 Python 端管道客户端引用，但不关闭 DLL 的管道服务器
        # DLL 持续运行直到游戏进程退出，避免重新注入/重连
        try:
            if self.pipe_client is not None:
                try:
                    if hasattr(self.pipe_client, "close"):
                        self.pipe_client.close()
                except Exception as exc:
                    log_exception(self.log, "[V2_MEM] pipe_client.close", exc)
        except AttributeError:
            pass
        self.pipe_client = None
        self.dll_injected = False
        if self.handle is not None:
            try:
                k32 = getattr(self, "kernel32", None)
                if k32 is not None:
                    k32.CloseHandle(self.handle)
            except Exception as exc:
                log_exception(self.log, "[V2_MEM] CloseHandle", exc)
        self.handle = None
        self.pid = 0
        self.can_execute = False

    def module_base(self, name: str) -> tuple[int, int]:
        key = name.lower()
        if key in self.module_cache:
            return self.module_cache[key]
        if not psutil:
            return (0, 0)
        try:
            p = psutil.Process(self.pid)
            for m in p.memory_maps(grouped=False):
                path = getattr(m, "path", "") or ""
                if path.lower().endswith(key):
                    base_s = getattr(m, "addr", "0-0").split("-")[0]
                    base = int(base_s, 16)
                    size = int(getattr(m, "rss", 0) or 0)
                    self.module_cache[key] = (base, size)
                    return base, size
        except Exception as exc:
            log_exception_throttled(
                self.log, "[V2_MEM] module_base psutil", exc, self._exc_log_state, "mod_psutil"
            )
        # Fallback: 用 CreateToolhelp32Snapshot 枚举模块（跨架构兼容）
        try:
            TH32CS_SNAPMODULE = 0x00000008
            TH32CS_SNAPMODULE32 = 0x00000010

            # MODULEENTRY32W 结构 (64位Python调用)
            class _MODULEENTRY32W(ctypes.Structure):
                _fields_ = [
                    ("dwSize", ctypes.c_uint32),
                    ("th32ModuleID", ctypes.c_uint32),
                    ("th32ProcessID", ctypes.c_uint32),
                    ("GlblcntUsage", ctypes.c_uint32),
                    ("ProccntUsage", ctypes.c_uint32),
                    ("modBaseAddr", ctypes.c_void_p),
                    ("modBaseSize", ctypes.c_uint32),
                    ("hModule", ctypes.c_void_p),
                    ("szModule", ctypes.c_wchar * 256),
                    ("szExePath", ctypes.c_wchar * 260),
                ]

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
            k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
            k32.Module32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MODULEENTRY32W)]
            k32.Module32FirstW.restype = ctypes.c_int
            k32.Module32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MODULEENTRY32W)]
            k32.Module32NextW.restype = ctypes.c_int
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            k32.CloseHandle.restype = ctypes.c_int

            snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, self.pid)
            if snap and snap != ctypes.c_void_p(-1).value:
                me = _MODULEENTRY32W()
                me.dwSize = ctypes.sizeof(me)
                if k32.Module32FirstW(snap, ctypes.byref(me)):
                    while True:
                        if me.szModule.lower().endswith(key):
                            base = int(me.modBaseAddr)
                            size = int(me.modBaseSize)
                            self.module_cache[key] = (base, size)
                            k32.CloseHandle(snap)
                            return base, size
                        if not k32.Module32NextW(snap, ctypes.byref(me)):
                            break
                k32.CloseHandle(snap)
        except Exception as exc:
            log_exception_throttled(
                self.log, "[V2_MEM] module_base snapshot", exc, self._exc_log_state, "mod_snap"
            )
        return (0, 0)

    def read(self, addr: int, size: int) -> bytes | None:
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t()
        ok = self.kernel32.ReadProcessMemory(self.handle, ctypes.c_void_p(int(addr)), buf, size, ctypes.byref(got))
        if not ok or got.value != size:
            return None
        return buf.raw

    def write(self, addr: int, data: bytes) -> bool:
        buf = ctypes.create_string_buffer(data)
        wrote = ctypes.c_size_t()
        ok = self.kernel32.WriteProcessMemory(
            self.handle,
            ctypes.c_void_p(int(addr)),
            buf,
            len(data),
            ctypes.byref(wrote),
        )
        return bool(ok and wrote.value == len(data))

    def read_i32(self, addr: int) -> int | None:
        b = self.read(addr, 4)
        return struct.unpack("<i", b)[0] if b else None

    def read_u32(self, addr: int) -> int | None:
        b = self.read(addr, 4)
        return struct.unpack("<I", b)[0] if b else None

    def read_u16(self, addr: int) -> int | None:
        b = self.read(addr, 2)
        return struct.unpack("<H", b)[0] if b else None

    def read_float(self, addr: int) -> float | None:
        b = self.read(addr, 4)
        if not b:
            return None
        v = struct.unpack("<f", b)[0]
        if not math.isfinite(v):
            return None
        return float(v)

    def read_ptr(self, addr: int, size: int = 4) -> int | None:
        b = self.read(addr, int(size))
        if not b:
            return None
        return struct.unpack("<I" if int(size) == 4 else "<Q", b)[0]

    def read_c_string(self, addr: int, max_len: int = 96, encoding: str = "ascii") -> str:
        if not addr:
            return ""
        data = self.read(addr, int(max_len))
        if not data:
            return ""
        data = data.split(b"\x00", 1)[0]
        if not data:
            return ""
        for enc in (encoding, "cp950", "big5", "utf-8", "ascii"):
            try:
                return data.decode(enc, errors="ignore").strip()
            except Exception as exc:
                log_exception_throttled(
                    self.log,
                    f"[V2_MEM] decode_ansi({enc})",
                    exc,
                    self._exc_log_state,
                    f"dec_a_{enc}",
                    interval_sec=120.0,
                )
                continue
        return ""

    def read_wstring(self, addr: int, max_chars: int = 96) -> str:
        if not addr:
            return ""
        nbytes = int(max_chars) * 2
        data = self.read(addr, nbytes)
        if not data:
            return ""
        end = len(data)
        for i in range(0, len(data) - 1, 2):
            if data[i] == 0 and data[i + 1] == 0:
                end = i
                break
        if end <= 0:
            return ""
        for enc in ("utf-16-le", "utf-16"):
            try:
                return data[:end].decode(enc, errors="ignore").strip()
            except Exception as exc:
                log_exception_throttled(
                    self.log,
                    f"[V2_MEM] decode_wide({enc})",
                    exc,
                    self._exc_log_state,
                    f"dec_w_{enc}",
                    interval_sec=120.0,
                )
                continue
        return ""

    def read_quiz_anti_ptr(self) -> int | None:
        stage = self._stage_ptr()
        if not stage:
            return None
        gameui = self.read_ptr(stage + 0x34)
        if not gameui:
            return None
        return self.read_ptr(gameui + 0x478)

    def _read_gui_text_object(self, text_obj: int) -> str:
        if not text_obj:
            return ""
        for off in (0x08, 0x30, 0x3C, 0x10, 0x14, 0x18, 0x20, 0x24):
            ptr = self.read_ptr(text_obj + off)
            if ptr and 0x10000 < ptr < 0x7FFFFFFF:
                s = self.read_wstring(ptr, 96)
                if s and any(ch.isdigit() for ch in s):
                    return s
        inline = self.read_wstring(text_obj + 0x08, 96)
        if inline and any(ch.isdigit() for ch in inline):
            return inline
        return ""

    def _scan_bytes_for_math_expr(self, data: bytes) -> str:
        import re
        if not data:
            return ""
        patterns = (
            rb"(\d{1,8})\s*([+\-])\s*(\d{1,8})",
            rb"(\d{1,8})\s*([xX\*])\s*(\d{1,8})",
        )
        for pat in patterns:
            m = re.search(pat, data)
            if m:
                try:
                    return m.group(0).decode("ascii", errors="ignore")
                except Exception as exc:
                    log_exception_throttled(
                        self.log,
                        "[V2_MEM] quiz_expr_ascii",
                        exc,
                        self._exc_log_state,
                        "quiz_ascii",
                        interval_sec=120.0,
                    )
        for enc in ("utf-16-le", "gbk", "cp950", "big5"):
            try:
                s = data.decode(enc, errors="ignore")
            except Exception as exc:
                log_exception_throttled(
                    self.log,
                    f"[V2_MEM] quiz_expr({enc})",
                    exc,
                    self._exc_log_state,
                    f"quiz_{enc}",
                    interval_sec=120.0,
                )
                continue
            m = re.search(
                r"(\d{1,8})\s*([+\-\u2212\u2013\u00d7xX*])\s*(\d{1,8})",
                s,
            )
            if m:
                return m.group(0)
        return ""

    def scan_ptr_for_math_expr(self, ptr: int, size: int = 512) -> str:
        if not ptr:
            return ""
        data = self.read(ptr, int(size))
        if not data:
            return ""
        return self._scan_bytes_for_math_expr(data)

    def read_quiz_question_text(self) -> str:
        anti = self.read_quiz_anti_ptr()
        if not anti:
            return ""
        chunks: list[str] = []
        text_obj = self.read_ptr(anti + 0x378)
        if text_obj:
            s = self._read_gui_text_object(int(text_obj))
            if s:
                chunks.append(s)
            scanned = self.scan_ptr_for_math_expr(int(text_obj), 512)
            if scanned:
                chunks.append(scanned)
            for off in (0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x30, 0x3C):
                p = self.read_ptr(int(text_obj) + off)
                if p and 0x10000 < p < 0x7FFFFFFF:
                    scanned = self.scan_ptr_for_math_expr(int(p), 256)
                    if scanned:
                        chunks.append(scanned)
        scanned_anti = self.scan_ptr_for_math_expr(int(anti), 1024)
        if scanned_anti:
            chunks.append(scanned_anti)
        edit_obj = self.read_ptr(anti + 0x384)
        if edit_obj:
            s = self._read_gui_text_object(int(edit_obj))
            if s:
                chunks.append(s)
        seen = set()
        out: list[str] = []
        for c in chunks:
            c = str(c).strip()
            if c and c not in seen:
                seen.add(c)
                out.append(c)
        return " | ".join(out)

    def parse_hex(self, value) -> int:
        if isinstance(value, int):
            return value
        s = str(value).strip().replace("0x", "").replace("+", "")
        return int(s, 16)

    def static_addr(self, module: str, offset) -> int:
        base, _ = self.module_base(module)
        return base + self.parse_hex(offset) if base else 0

    def game_base(self) -> int:
        return self._game_base()

    def offset(self, name: str) -> int:
        return self._offset(name)

    def ensure_dll_injected(self) -> bool:
        return bool(self._try_inject_dll())

    def _game_base(self) -> int:
        base, _ = self.module_base(self.cfg.get("game_module", "game_m2.exe"))
        return int(base or 0)

    def _offset(self, name: str) -> int:
        return int(M2_OFFSETS[name])

    def _stage_ptr(self) -> int | None:
        base = self._game_base()
        if not base:
            return None
        return self.read_ptr(base + self._offset("stage_static"))

    def _stage_child_ptr(self, name: str) -> int | None:
        stage = self._stage_ptr()
        if not stage:
            return None
        return self.read_ptr(stage + self._offset(name))

    def read_stage(self) -> int | None:
        return self._stage_ptr()

    def read_client(self) -> int | None:
        base = self._game_base()
        addr = base + self._offset("client_static") if base else 0
        return self.read_ptr(addr) if addr else None

    def read_action_manager(self) -> int | None:
        return self._stage_child_ptr("stage_action_system")

    def read_current_target_id(self) -> int:
        action = self.read_action_manager()
        if not action:
            return 0
        return self.read_u32(action + self.parse_hex(self.cfg.get("action_current_target_offset", "534"))) or 0

    def write_current_target_id(self, target_id: int) -> bool:
        """通过 WriteProcessMemory 安全写入 current_target 字段。
        
        原本在 DLL TimerProc 中用 m2_write_u32 直接指针写入，
        但直接写入只读内存页会导致游戏进程崩溃。
        改用 WriteProcessMemory 由内核处理页保护，安全可靠。
        """
        action = self.read_action_manager()
        if not action:
            return False
        addr = action + self.parse_hex(self.cfg.get("action_current_target_offset", "534"))
        data = struct.pack("<I", int(target_id) & 0xFFFFFFFF)
        with self._io_lock:
            ok = self.write(addr, data)
        tid = int(target_id) & 0xFFFFFFFF
        if ok and tid != self._last_write_target_id:
            self._last_write_target_id = tid
            self.log(f"[V2_MEM] write_current_target_id id=0x{tid:08X} addr=0x{addr:08X}")
        return ok

    def read_player_id(self) -> int:
        client = self.read_client()
        if not client:
            return 0
        return self.read_u32(client + self.parse_hex(self.cfg.get("client_player_id_offset", "A4"))) or 0

    def read_hp_mp(self) -> tuple[int, int] | None:
        """Read player HP/MP through the shared stage/player offset chain."""
        try:
            player_system = self._stage_child_ptr("stage_player_system")
            if not player_system:
                return None
            player_obj = self.read_ptr(player_system + self._offset("player_obj"))
            if not player_obj:
                return None
            mode = self.read_u32(player_obj + self._offset("player_mode")) or 0
            if int(mode) == 0:
                hp_off, mp_off = self._offset("player_hp"), self._offset("player_mp")
            else:
                hp_off, mp_off = self._offset("player_hp_alt"), self._offset("player_mp_alt")
            hp = self.read_u32(player_obj + hp_off)
            mp = self.read_u32(player_obj + mp_off)
            if hp is None or mp is None:
                return None
            return int(hp), int(mp)
        except Exception as exc:
            log_exception_throttled(self.log, "[V2_MEM] read_hp_mp", exc, self._exc_log_state, "hp_mp")
            return None

    def _accept_player_xy(self, xy: tuple[float, float] | None) -> tuple[float, float] | None:
        if xy is None:
            return self._last_good_player_xy
        x, y = float(xy[0]), float(xy[1])
        if not math.isfinite(x) or not math.isfinite(y) or abs(x) > 100000 or abs(y) > 100000:
            return self._last_good_player_xy
        last = self._last_good_player_xy
        if last is not None:
            jump = math.hypot(x - last[0], y - last[1])
            max_jump = float(self.cfg.get("memory_player_max_jump_dist", 1200.0))
            if jump > max_jump:
                return last
        self._last_good_player_xy = (x, y)
        return (x, y)

    def read_player_xy(self) -> tuple[float, float] | None:
        prefer_rpm = bool(self.cfg.get("memory_player_prefer_rpm", False))
        if prefer_rpm:
            xy = self._read_player_xy_rpm()
            if xy:
                return xy
        # 默认：DLL 管道读坐标（与攻击抢同一条管道）
        if bool(self.cfg.get("dll_attack_enabled", False)) and self.dll_injected and self.pipe_client:
            piped = self._read_player_via_pipe()
            if piped:
                return self._accept_player_xy(piped)
        return self._read_player_xy_rpm()

    def _read_player_xy_rpm(self) -> tuple[float, float] | None:
        """PlayerReader: player_obj+0x10D88+0x50 primary; static_ded268 fallback."""
        failures = []

        try:
            from ..core.player import PlayerReader

            got = PlayerReader(self).read_world_xy()
            if got:
                self._log_player_result(
                    f"ok source={got.source} xy=({got.x:.1f},{got.y:.1f})"
                )
                return self._accept_player_xy((got.x, got.y))
        except Exception as exc:
            log_exception_throttled(
                self.log,
                "[V2_MEM] PlayerReader.read_world_xy",
                exc,
                self._exc_log_state,
                "pobj_xy",
            )
            failures.append("player_reader:exception")

        for item in self.cfg.get("player_static_coord_pairs", []) or []:
            if item.get("name") == "static_ded268":
                continue
            name = str(item.get("name") or "static")
            try:
                module = item.get("module", "game_m2.exe")
                x_addr = self.static_addr(module, item.get("x_offset", 0))
                y_addr = self.static_addr(module, item.get("y_offset", 0))
                if not x_addr or not y_addr:
                    failures.append(f"{name}:no_static_addr module={module}")
                    continue
                x = self.read_float(x_addr)
                y = self.read_float(y_addr)
                if x is not None and y is not None and abs(x) < 100000 and abs(y) < 100000:
                    self._log_player_result(
                        f"ok source={name} x_addr={x_addr:08X} y_addr={y_addr:08X} xy=({x:.1f},{y:.1f})"
                    )
                    return self._accept_player_xy((x, y))
                failures.append(f"{name}:bad_static_xy x_addr={x_addr:08X} y_addr={y_addr:08X} x={x} y={y}")
            except Exception as exc:
                log_exception_throttled(
                    self.log,
                    f"[V2_MEM] player_static({name})",
                    exc,
                    self._exc_log_state,
                    f"pst_{name}",
                )
                failures.append(f"{name}:static_exception")

        for chain in self.cfg.get("player_coord_chains", []) or []:
            name = str(chain.get("name") or "unnamed")
            try:
                module = chain.get("module", "game_m2.exe")
                base_offset = chain.get("base_offset", 0)
                base = self.static_addr(module, base_offset)
                if not base:
                    failures.append(f"{name}:no_module_base module={module} off={base_offset}")
                    continue
                ptr = self.read_ptr(base, int(chain.get("pointer_size", 4) or 4))
                if not ptr:
                    failures.append(f"{name}:base_read_zero addr={base:08X}")
                    continue
                offsets = [self.parse_hex(x) for x in chain.get("offsets", [])]
                trace = [f"base={base:08X}", f"p0={ptr:08X}"]
                for idx, off in enumerate(offsets[:-1]):
                    addr = ptr + off
                    ptr = self.read_ptr(addr, int(chain.get("pointer_size", 4) or 4))
                    if not ptr:
                        failures.append(f"{name}:null_at[{idx}] addr={addr:08X} off={off:X} trace={'/'.join(trace)}")
                        break
                    trace.append(f"+{off:X}->{ptr:08X}")
                if not ptr:
                    continue
                final = ptr + (offsets[-1] if offsets else 0)
                x = self.read_float(final + self.parse_hex(chain.get("x_offset", "0")))
                y = self.read_float(final + self.parse_hex(chain.get("y_offset", "4")))
                if x is not None and y is not None and abs(x) < 100000 and abs(y) < 100000:
                    self._log_player_result(
                        f"ok chain={name} final={final:08X} xy=({x:.1f},{y:.1f}) trace={'/'.join(trace)}"
                    )
                    return self._accept_player_xy((x, y))
                failures.append(
                    f"{name}:bad_xy final={final:08X} x={x} y={y} trace={'/'.join(trace)}"
                )
            except Exception as exc:
                log_exception_throttled(
                    self.log,
                    f"[V2_MEM] player_chain({name})",
                    exc,
                    self._exc_log_state,
                    f"pch_{name}",
                )
                failures.append(f"{name}:exception")
                continue
        if failures:
            self._log_player_result("fail " + " | ".join(failures[:4]), success=False)
        return self._last_good_player_xy

    def _log_player_result(self, detail: str, success: bool = True) -> None:
        now = time.time()
        interval = float(self.cfg.get("memory_player_log_interval_sec", 2.0))
        if now - self.last_player_log_at < interval:
            return
        self.last_player_log_at = now
        tag = "OK" if success else "FAIL"
        self.log(f"[V2_PLAYER_{tag}] {detail}")

    def read_hover_sample(self) -> dict | None:
        try:
            module = self.cfg.get("hover_module", "game_m2.exe")
            wx = self.read_float(self.static_addr(module, self.cfg.get("hover_world_x_offset")))
            wy = self.read_float(self.static_addr(module, self.cfg.get("hover_world_y_offset")))
            wz = self.read_float(self.static_addr(module, self.cfg.get("hover_world_z_offset")))
            sx = self.read_i32(self.static_addr(module, self.cfg.get("hover_screen_x_offset")))
            sy = self.read_i32(self.static_addr(module, self.cfg.get("hover_screen_y_offset")))
            if wx is None or wy is None or sx is None or sy is None:
                return None
            return {"wx": wx, "wy": wy, "wz": wz or 0.0, "sx": int(sx), "sy": int(sy)}
        except Exception as exc:
            log_exception_throttled(self.log, "[V2_MEM] read_hover", exc, self._exc_log_state, "hover")
            return None

    def execute_stdcall3(self, func_addr: int, arg1: int, arg2: int = 0, arg3: int = 0, timeout_ms: int = 1200) -> int | None:
        if not self.handle or not func_addr:
            return None
        # 32-bit target shellcode:
        # push arg3; push arg2; push arg1; mov eax, func; call eax; xor eax,eax; ret 4
        # ret 4: 清理 CreateRemoteThread 压入的 lpParameter (NULL, 4 bytes)
        code = (
            b"\x68" + struct.pack("<I", int(arg3) & 0xFFFFFFFF)
            + b"\x68" + struct.pack("<I", int(arg2) & 0xFFFFFFFF)
            + b"\x68" + struct.pack("<I", int(arg1) & 0xFFFFFFFF)
            + b"\xB8" + struct.pack("<I", int(func_addr) & 0xFFFFFFFF)
            + b"\xFF\xD0"
            + b"\x33\xC0"
            + b"\xC2\x04\x00"
        )
        remote = alloc_remote_executable(int(self.handle), code, log=self.log)
        if not remote:
            self.log("[V2_MEM] remote alloc failed")
            return None
        thread = None
        try:
            tid = ctypes.c_uint32()
            thread = self.kernel32.CreateRemoteThread(
                self.handle,
                None,
                0,
                ctypes.c_void_p(int(remote)),
                None,
                0,
                ctypes.byref(tid),
            )
            if not thread:
                self.log("[V2_MEM] remote thread failed")
                return None
            wait = self.kernel32.WaitForSingleObject(thread, int(timeout_ms))
            if wait != WAIT_OBJECT_0:
                self.log(f"[V2_MEM] remote call timeout wait={wait}")
                return None
            exit_code = ctypes.c_uint32()
            if not self.kernel32.GetExitCodeThread(thread, ctypes.byref(exit_code)):
                return None
            return int(exit_code.value)
        finally:
            if thread:
                self.kernel32.CloseHandle(thread)
            if remote:
                self.kernel32.VirtualFreeEx(self.handle, ctypes.c_void_p(int(remote)), 0, MEM_RELEASE)

    def execute_thiscall3(self, func_addr: int, this_ptr: int, arg1: int, arg2: int = 0, arg3: int = 0, timeout_ms: int = 1200) -> int | None:
        """thiscall 调用: ecx = this_ptr, push arg3, push arg2, push arg1, call func"""
        if not self.handle or not func_addr:
            return None
        # 32-bit target shellcode:
        # mov ecx, this_ptr; push arg3; push arg2; push arg1; mov eax, func; call eax; xor eax,eax; ret 4
        code = (
            b"\xB9" + struct.pack("<I", int(this_ptr) & 0xFFFFFFFF)  # mov ecx, this_ptr
            + b"\x68" + struct.pack("<I", int(arg3) & 0xFFFFFFFF)   # push arg3
            + b"\x68" + struct.pack("<I", int(arg2) & 0xFFFFFFFF)   # push arg2
            + b"\x68" + struct.pack("<I", int(arg1) & 0xFFFFFFFF)   # push arg1
            + b"\xB8" + struct.pack("<I", int(func_addr) & 0xFFFFFFFF)  # mov eax, func
            + b"\xFF\xD0"  # call eax
            + b"\x33\xC0"  # xor eax, eax
            + b"\xC2\x04\x00"  # ret 4 (清理 CreateRemoteThread 的 lpParameter)
        )
        remote = alloc_remote_executable(int(self.handle), code, log=self.log)
        if not remote:
            self.log("[V2_MEM] thiscall remote alloc failed")
            return None
        thread = None
        try:
            tid = ctypes.c_uint32()
            thread = self.kernel32.CreateRemoteThread(
                self.handle,
                None,
                0,
                ctypes.c_void_p(int(remote)),
                None,
                0,
                ctypes.byref(tid),
            )
            if not thread:
                self.log("[V2_MEM] thiscall remote thread failed")
                return None
            wait = self.kernel32.WaitForSingleObject(thread, int(timeout_ms))
            if wait != WAIT_OBJECT_0:
                self.log(f"[V2_MEM] thiscall remote call timeout wait={wait}")
                return None
            exit_code = ctypes.c_uint32()
            if not self.kernel32.GetExitCodeThread(thread, ctypes.byref(exit_code)):
                return None
            return int(exit_code.value)
        finally:
            if thread:
                self.kernel32.CloseHandle(thread)
            if remote:
                self.kernel32.VirtualFreeEx(self.handle, ctypes.c_void_p(int(remote)), 0, MEM_RELEASE)

    def scan_inventory_rpm(self) -> list[dict]:
        """扫描背包（RPM item_system 向量）。"""
        items = []
        try:
            item_sys = self._stage_child_ptr("stage_item_system")
            if not item_sys:
                return items
            vec = item_sys + self._offset("inventory_vec")
            begin = self.read_ptr(vec + self._offset("inventory_begin"))
            used = self.read_ptr(vec + self._offset("inventory_used"))
            if not begin or not used or used <= begin:
                return items
            stride = self._offset("inventory_stride")
            max_slots = (used - begin) // stride
            slot_index = 0
            ptr = begin
            while ptr < used and slot_index < max_slots:
                config_id = self.read_u32(ptr + self._offset("item_config_id"))
                if config_id:
                    instance_id = self.read_u32(ptr + self._offset("item_instance_id"))
                    count = self.read_u16(ptr + self._offset("item_count"))
                    if count == 0:
                        count = 1
                    items.append({
                        "slot_index": slot_index,
                        "config_id": config_id,
                        "count": count,
                        "instance_id": instance_id,
                        "item_addr": ptr
                    })
                ptr += stride
                slot_index += 1
        except Exception as exc:
            log_exception(self.log, "[V2_MEM] scan_inventory_rpm", exc)
        return items

    def scan_inventory_libmem(self) -> list[dict]:
        """Deprecated alias — use scan_inventory_rpm()."""
        return self.scan_inventory_rpm()

    def trade_sell_libmem(self, item_addr: int, count: int) -> bool:
        """
        Libmem 远程调用 SellItem (0x00878D60)
        thiscall: trade->SellItem(item_addr, count)
        """
        if not self.can_execute or not self.handle:
            return False
        try:
            game_base = self._game_base()
            if not game_base:
                return False
            trade_ptr = self._stage_child_ptr("stage_trade_system")
            if not trade_ptr:
                return False
            handle = self.read_u32(game_base + self._offset("trade_handle_static"))
            if not handle:
                return False
            func_addr = game_base + self._offset("trade_sell_func")
            result = self.execute_thiscall3(func_addr, trade_ptr, int(item_addr), int(count), 0, timeout_ms=2000)
            return result is not None and result != 0
        except Exception as exc:
            log_exception(self.log, "[V2_MEM] trade_sell_libmem", exc)
            return False

