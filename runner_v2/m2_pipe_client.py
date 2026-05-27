# -*- coding: utf-8 -*-
"""
m2_pipe_client.py - DLL 管道 IPC 客户端

通过命名管道与注入到游戏进程中的 m2_attack_dll.dll 通信。
支持攻击调用、怪物树扫描、玩家坐标读取。

协议:
  请求 24 bytes: magic(4) + version(4) + param1(4) + param2(4) + param3(4) + cmd(4)
  通用响应 16 bytes: magic(4) + status(4) + result(4) + call_count(4)
  扫描响应 变长: header(16) + monster_count * 68 bytes
  玩家响应 24 bytes: magic(4) + status(4) + player_x(4f) + player_y(4f) + player_id(4) + call_count(4)
"""

import ctypes
import struct
import math
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from .log_util import log_exception, log_exception_throttled

# 协议常量
PIPE_MAGIC = 0x4D32524E  # "M2RN"
PIPE_VERSION = 0x00000001

CMD_ATTACK = 1
CMD_PING = 2
CMD_SHUTDOWN = 3
CMD_SCAN_MONSTERS = 4
CMD_READ_PLAYER = 5
CMD_QUIZ_STATE = 6
CMD_SCAN_GROUND = 7
CMD_GROUND_PICKUP = 8
CMD_SCAN_INVENTORY = 9
CMD_USE_ITEM_SELF = 10
CMD_SET_PICKUP_SHELL = 11
CMD_USE_ITEM_ACTION = 12
CMD_PF_DUMP = 13
CMD_READ_QUIZ_CAPTURE = 14
CMD_QUIZ_SUBMIT = 15
CMD_QUIZ_FILL_AND_SUBMIT = 16
CMD_READ_FINGERPRINT = 17
CMD_MOVE_TO = 18
CMD_TRADE_SELL = 19
CMD_TRADE_BUY = 20
CMD_TRADE_CHECK = 21
CMD_NPC_REPLY = 22
CMD_SET_ATTACK_MODE = 23
CMD_SET_ATTACK_OFFSET = 24
CMD_SET_RATE_LIMIT = 25
CMD_ATTACK_DIRECT_NOW = 26
CMD_BUILD_INFO = 27

STATUS_OK = 0
STATUS_ERROR = 1
STATUS_RATE_LIMITED = 2
STATUS_NOT_READY = 3
STATUS_NO_QUIZ = 4
STATUS_BUSY = 5

REQ_SIZE = 24
RSP_SIZE = 16
MONSTER_DATA_SIZE = 68
MONSTER_NAME_LEN = 36
MAX_PIPE_MONSTER_COUNT = 256
MAX_MONSTERS = 256
GROUND_ITEM_SIZE = 24
MAX_GROUND_ITEMS = 128
BUILD_INFO_SIZE = struct.calcsize("<III16s16s32s64s")


@dataclass
class PipeResponse:
    status: int
    result: int
    call_count: int
    ok: bool = False
    rate_limited: bool = False
    not_ready: bool = False
    busy: bool = False


@dataclass
class MonsterData:
    obj: int = 0
    id: int = 0
    hp: int = 0
    max_hp: int = 0
    level: int = 0
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    name: str = ""


@dataclass
class PlayerData:
    x: float = 0.0
    y: float = 0.0
    player_id: int = 0
    hp: int = 0
    mp: int = 0
    bean: int = 0
    mode: int = 0


@dataclass
class QuizData:
    active: bool = False
    countdown: int = 0
    retry_count: int = 0
    a2: int = 0
    a3: int = 0
    op: int = 0
    anti_ptr: int = 0
    hook_installed: bool = False


@dataclass
class QuizCaptureData:
    a2: int = 0
    a3: int = 0
    op: int = 0
    ok: bool = False
    hook_installed: bool = False
    diag_reason: int = -1
    parse_ok: bool = True


@dataclass
class FingerprintData:
    fp_a4: str = ""
    fp_504: str = ""
    ok: bool = False


@dataclass
class BuildInfoData:
    build_date: str = ""
    build_time: str = ""
    build_file: str = ""
    route: str = ""
    call_count: int = 0
    ok: bool = False


@dataclass
class GroundItemData:
    ground_id: int = 0
    config_id: int = 0
    x: float = 0.0
    y: float = 0.0
    dist_sq: int = 0


@dataclass
class GroundScanResponse:
    status: int = STATUS_ERROR
    items: list[GroundItemData] = field(default_factory=list)
    call_count: int = 0
    ok: bool = False


@dataclass
class InvItemData:
    instance_id: int = 0
    config_id: int = 0
    count: int = 0
    slot_index: int = 0  # 原始 vector 索引，用于 trade_sell


@dataclass
class InvScanResponse:
    status: int = STATUS_ERROR
    items: list[InvItemData] = field(default_factory=list)
    call_count: int = 0
    ok: bool = False


@dataclass
class ScanResponse:
    status: int
    monsters: list[MonsterData] = field(default_factory=list)
    call_count: int = 0
    ok: bool = False


class M2PipeClient:
    """命名管道客户端，与注入的 DLL 通信"""

    def __init__(self, pid: int, log: Callable | None = None, timeout_ms: int = 2000, scan_timeout_ms: int = 2000):
        self.pid = int(pid)
        self.log = log or (lambda msg: None)
        self.timeout_ms = int(timeout_ms)
        self._scan_timeout_ms = int(scan_timeout_ms)
        self.pipe_name = f"\\\\.\\pipe\\M2RunnerV2_Attack_{self.pid}"
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._connected = False
        self._pipe_handle: int | None = None
        self._pipe_lock = threading.RLock()
        self._last_pipe_busy_log = 0.0
        self._exc_log_state: dict = {}
        # 64位Python兼容
        self._kernel32.CreateFileA.argtypes = [ctypes.c_char_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        self._kernel32.CreateFileA.restype = ctypes.c_void_p
        self._kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        self._kernel32.CloseHandle.restype = ctypes.c_int
        self._kernel32.WriteFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
        self._kernel32.WriteFile.restype = ctypes.c_int
        self._kernel32.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
        self._kernel32.ReadFile.restype = ctypes.c_int
        self._kernel32.PeekNamedPipe.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong)]
        self._kernel32.PeekNamedPipe.restype = ctypes.c_int
        if hasattr(self._kernel32, "WaitNamedPipeA"):
            self._kernel32.WaitNamedPipeA.argtypes = [ctypes.c_char_p, ctypes.c_uint32]
            self._kernel32.WaitNamedPipeA.restype = ctypes.c_int

    # Pipe access is serialized because worker and potion threads may share
    # this client, while the DLL protocol expects one in-flight request.
    # All public methods and internal transact helpers acquire _pipe_lock
    # to guarantee serialized send/recv on the same pipe handle.
    def _debug_log(self, key: str, msg: str, interval_sec: float = 10.0) -> None:
        now = time.time()
        attr = f"_last_debug_{key}"
        if now - getattr(self, attr, 0.0) >= float(interval_sec):
            setattr(self, attr, now)
            self.log(msg)

    def _build_req(self, cmd: int, param1: int = 0, param2: int = 0, param3: int = 0) -> bytes:
        return struct.pack(
            "<IIIIII",
            PIPE_MAGIC, PIPE_VERSION,
            param1, param2, param3,
            cmd,
        )

    def _parse_rsp(self, data: bytes) -> PipeResponse | None:
        if len(data) < RSP_SIZE:
            return None
        magic, status, result, call_count = struct.unpack_from("<IIII", data, 0)
        if magic != PIPE_MAGIC:
            return None
        return PipeResponse(
            status=status,
            result=result,
            call_count=call_count,
            ok=(status == STATUS_OK),
            rate_limited=(status == STATUS_RATE_LIMITED),
            not_ready=(status == STATUS_NOT_READY),
            busy=(status == STATUS_BUSY),
        )

    def _open_pipe(self) -> int | None:
        """每次请求新建连接；DLL 在 handle_client 后会 DisconnectNamedPipe。"""
        GENERIC_READ_WRITE = 0xC0000000
        OPEN_EXISTING = 3

        if self._pipe_handle:
            self._drop_pipe()

        pipe_name_b = self.pipe_name.encode("ascii")
        for attempt in range(6):
            if hasattr(self._kernel32, "WaitNamedPipeA"):
                try:
                    self._kernel32.WaitNamedPipeA(pipe_name_b, 2000)
                except Exception as exc:
                    log_exception_throttled(
                        self.log, "[V2_PIPE] WaitNamedPipeA", exc, self._exc_log_state, "wait_pipe"
                    )
            h = self._kernel32.CreateFileA(
                pipe_name_b,
                ctypes.c_uint32(GENERIC_READ_WRITE),
                ctypes.c_uint32(0), ctypes.c_void_p(0), ctypes.c_uint32(OPEN_EXISTING),
                ctypes.c_uint32(0), ctypes.c_void_p(0),
            )
            INVALID = ctypes.c_void_p(-1).value
            if h and h != INVALID:
                self._connected = True
                self._pipe_handle = int(h)
                return self._pipe_handle
            err = ctypes.get_last_error()
            if err == 231:
                self._drop_pipe()
                if attempt < 5:
                    time.sleep(0.25 * (attempt + 1))
                    continue
            elif attempt < 5:
                time.sleep(0.08)
        err = ctypes.get_last_error()
        now = time.time()
        if now - self._last_pipe_busy_log >= 8.0:
            self._last_pipe_busy_log = now
            hint = " (pipe busy: 关掉旧 Runner 窗口/重启游戏后再开)" if err == 231 else ""
            self.log(f"[V2_PIPE] CreateFileA failed after 6 attempts, error={err}{hint}")
        return None

    def _drop_pipe(self) -> None:
        pipe = self._pipe_handle
        self._pipe_handle = None
        self._connected = False
        if pipe:
            try:
                self._kernel32.CloseHandle(pipe)
            except Exception as exc:
                log_exception(self.log, "[V2_PIPE] CloseHandle", exc)

    def _close_pipe(self, pipe: int | None = None, force: bool = True) -> None:
        """DLL 单次会话：每次 transact 结束必须释放客户端句柄。"""
        _ = pipe
        self._drop_pipe()

    def _write_all(self, pipe: int, data: bytes) -> bool:
        total = 0
        while total < len(data):
            written = ctypes.c_ulong(0)
            ok = self._kernel32.WriteFile(
                pipe,
                ctypes.create_string_buffer(data[total:], len(data) - total),
                len(data) - total,
                ctypes.byref(written),
                None,
            )
            if not ok or written.value == 0:
                if pipe == self._pipe_handle:
                    self._drop_pipe()
                return False
            total += written.value
        return True

    def _read_all(self, pipe: int, size: int, timeout_ms: int = 0) -> bytes | None:
        buf = ctypes.create_string_buffer(size)
        total = 0
        deadline = 0.0
        if timeout_ms > 0:
            deadline = time.time() + timeout_ms / 1000.0
        while total < size:
            if deadline > 0:
                # 用 PeekNamedPipe 轮询直到数据到达或超时
                while time.time() < deadline:
                    avail = ctypes.c_ulong(0)
                    ok = self._kernel32.PeekNamedPipe(pipe, None, 0, None, ctypes.byref(avail), None)
                    if ok and avail.value > 0:
                        break
                    if not ok and pipe == self._pipe_handle:
                        self._drop_pipe()
                        return None
                    time.sleep(0.02)  # 20ms 轮询间隔
                if time.time() >= deadline:
                    if pipe == self._pipe_handle:
                        self._drop_pipe()
                    return None  # 超时
            got = ctypes.c_ulong(0)
            ok = self._kernel32.ReadFile(
                pipe,
                ctypes.byref(buf, total),
                size - total,
                ctypes.byref(got),
                None,
            )
            if not ok or got.value == 0:
                if pipe == self._pipe_handle:
                    self._drop_pipe()
                return None
            total += got.value
        return buf.raw[:size]

    def _transact(self, req: bytes, timeout_ms: int = 5000) -> PipeResponse | None:
        with self._pipe_lock:
            for attempt in range(2):
                pipe = self._open_pipe()
                if not pipe:
                    return None
                try:
                    if not self._write_all(pipe, req):
                        continue
                    data = self._read_all(pipe, RSP_SIZE, timeout_ms)
                    if not data:
                        continue
                    return self._parse_rsp(data)
                except Exception as exc:
                    self._drop_pipe()
                    log_exception(self.log, "[V2_PIPE] transact", exc)
                finally:
                    self._close_pipe(pipe)
            return None

    def _transact_read(self, req: bytes, read_size: int, timeout_ms: int = 5000) -> bytes | None:
        """发送请求并读取指定长度的响应"""
        with self._pipe_lock:
            for attempt in range(2):
                pipe = self._open_pipe()
                if not pipe:
                    return None
                try:
                    if not self._write_all(pipe, req):
                        continue
                    data = self._read_all(pipe, read_size, timeout_ms)
                    if not data:
                        continue
                    return data
                except Exception as exc:
                    self._drop_pipe()
                    log_exception(self.log, "[V2_PIPE] transact_read", exc)
                finally:
                    self._close_pipe(pipe)
            return None

    def ping(self) -> PipeResponse | None:
        req = self._build_req(CMD_PING)
        return self._transact(req)

    def attack(self, target_id: int, skill_id: int = 0, flag: int = 0) -> PipeResponse | None:
        """M2_CMD_ATTACK: TimerProc wrapper path when attack_path=timer_wrapper_0522."""
        req = self._build_req(CMD_ATTACK, target_id, skill_id, flag)
        return self._transact(req)

    def attack_direct_now(self, target_id: int, skill_id: int = 0, flag: int = 0) -> PipeResponse | None:
        """M2_CMD_ATTACK_DIRECT_NOW: pipe-thread direct sub_6538B0 (attack_path=direct_now)."""
        req = self._build_req(CMD_ATTACK_DIRECT_NOW, target_id, skill_id, flag)
        return self._transact(req)

    def set_attack_mode(self, mode: int) -> PipeResponse | None:
        """Set DLL attack mode: 0=wrapper(0x292F50), 1=direct(0x6538B0)."""
        req = self._build_req(CMD_SET_ATTACK_MODE, int(mode))
        return self._transact(req)

    def set_attack_offset(self, offset: int) -> PipeResponse | None:
        """Set DLL attack wrapper/direct RVA offset."""
        req = self._build_req(CMD_SET_ATTACK_OFFSET, int(offset))
        return self._transact(req)

    def _transact_busy_retry(
        self,
        req: bytes,
        *,
        timeout_ms: int = 5000,
        max_attempts: int = 8,
        sleep_sec: float = 0.05,
    ) -> PipeResponse | None:
        """Retry when DLL returns M2_STATUS_BUSY (main-thread queue still busy)."""
        deadline = time.time() + max(0.15, sleep_sec * max(1, max_attempts - 1))
        rsp: PipeResponse | None = None
        for attempt in range(max_attempts):
            rsp = self._transact(req, timeout_ms)
            if rsp is None:
                break
            if not rsp.busy and int(rsp.status) != STATUS_BUSY:
                break
            if attempt + 1 >= max_attempts or time.time() >= deadline:
                break
            time.sleep(sleep_sec)
        return rsp

    def shutdown(self) -> PipeResponse | None:
        req = self._build_req(CMD_SHUTDOWN)
        rsp = self._transact(req)
        self._drop_pipe()
        return rsp

    def set_rate_limit(self, min_interval_ms: int, max_per_minute: int) -> PipeResponse | None:
        """设置攻击频率限制: min_interval_ms(最小间隔), max_per_minute(每分钟最大次数)"""
        req = self._build_req(CMD_SET_RATE_LIMIT, int(min_interval_ms), int(max_per_minute))
        return self._transact(req)

    def close(self) -> None:
        self._drop_pipe()

    def scan_monsters(self) -> ScanResponse:
        """
        通过 DLL 内部通道扫描怪物树。
        返回 ScanResponse，包含怪物列表。
        内部有 5 秒超时，防止 DLL 端死循环卡死 Python 线程。
        """
        SCAN_TIMEOUT = int(getattr(self, "_scan_timeout_ms", 0) or 2000)
        req = self._build_req(CMD_SCAN_MONSTERS)
        with self._pipe_lock:
            pipe = self._open_pipe()
            if not pipe:
                return ScanResponse(status=STATUS_ERROR)

            try:
                if not self._write_all(pipe, req):
                    return ScanResponse(status=STATUS_ERROR)

                # 先读 16 字节头部（带超时）
                header = self._read_all(pipe, 16, SCAN_TIMEOUT)
                if not header:
                    return ScanResponse(status=STATUS_ERROR)

                magic, status, monster_count, call_count = struct.unpack_from("<IIII", header, 0)
                if magic != PIPE_MAGIC:
                    return ScanResponse(status=STATUS_ERROR)

                if monster_count == 0 or status != STATUS_OK:
                    return ScanResponse(status=status, call_count=call_count, ok=(status == STATUS_OK))

                if monster_count > MAX_PIPE_MONSTER_COUNT:
                    self.log(
                        f"[V2_PIPE] scan_monsters count={monster_count} "
                        f"> max={MAX_PIPE_MONSTER_COUNT}, reject"
                    )
                    return ScanResponse(status=STATUS_ERROR, call_count=call_count)

                # 读取怪物数据（带超时）
                data_size = monster_count * MONSTER_DATA_SIZE
                data = self._read_all(pipe, data_size, SCAN_TIMEOUT)
                if not data:
                    return ScanResponse(status=STATUS_ERROR, call_count=call_count)

                # 解析怪物
                monsters = []
                for i in range(monster_count):
                    offset = i * MONSTER_DATA_SIZE
                    obj, mid, hp, max_hp, level = struct.unpack_from("<IIIII", data, offset)
                    x, y, z = struct.unpack_from("<fff", data, offset + 20)
                    name_raw = data[offset + 32: offset + 32 + MONSTER_NAME_LEN]
                    name = name_raw.split(b"\x00", 1)[0]
                    # 尝试 big5 解码
                    try:
                        name_str = name.decode("big5", errors="ignore").strip()
                    except Exception as exc:
                        log_exception_throttled(
                            self.log,
                            "[V2_PIPE] monster_name big5",
                            exc,
                            self._exc_log_state,
                            "nm_big5",
                            interval_sec=120.0,
                        )
                        try:
                            name_str = name.decode("cp950", errors="ignore").strip()
                        except Exception as exc2:
                            log_exception_throttled(
                                self.log,
                                "[V2_PIPE] monster_name cp950",
                                exc2,
                                self._exc_log_state,
                                "nm_cp950",
                                interval_sec=120.0,
                            )
                            name_str = name.decode("ascii", errors="ignore").strip()

                    monsters.append(MonsterData(
                        obj=obj, id=mid, hp=hp, max_hp=max_hp, level=level,
                        x=float(x), y=float(y), z=float(z), name=name_str,
                    ))

                return ScanResponse(
                    status=STATUS_OK,
                    monsters=monsters,
                    call_count=call_count,
                    ok=True,
                )

            except Exception as exc:
                log_exception(self.log, "[V2_PIPE] scan_monsters", exc)
                return ScanResponse(status=STATUS_ERROR)
            finally:
                self._close_pipe(pipe)

    def read_player(self) -> PlayerData | None:
        """
        通过 DLL 内部通道读取玩家坐标、HP、MP、BEAN、Mode。
        响应 40 bytes (#pragma pack(1) 紧凑排列): magic(4) + status(4) + player_x(4f) + player_y(4f) + player_id(4) + hp(4) + mp(4) + bean(4) + mode(4) + call_count(4)
        """
        req = self._build_req(CMD_READ_PLAYER)
        data = self._transact_read(req, 40)  # M2PlayerResponse is 40 bytes (#pragma pack(1))
        if not data:
            return None

        magic, status = struct.unpack_from("<II", data, 0)
        if magic != PIPE_MAGIC or status != STATUS_OK:
            return None

        px, py = struct.unpack_from("<ff", data, 8)
        player_id = struct.unpack_from("<I", data, 16)[0]
        hp, mp, bean, mode = struct.unpack_from("<IIII", data, 20)

        if not math.isfinite(px) or not math.isfinite(py):
            return None
        if abs(px) > 100000 or abs(py) > 100000:
            return None

        return PlayerData(x=float(px), y=float(py), player_id=player_id,
                          hp=int(hp), mp=int(mp), bean=int(bean), mode=int(mode))

    def quiz_state(self) -> QuizData | None:
        """查询答题状态（读取内存，不依赖 OCR）"""
        req = self._build_req(CMD_QUIZ_STATE)
        data = self._transact_read(req, 44)
        if not data:
            return None
        if len(data) < 40:
            return None
        magic, status, active, cd, retry, cc = struct.unpack_from("<IIIIII", data, 0)
        if magic != PIPE_MAGIC:
            return None
        a2, a3, op, anti = struct.unpack_from("<IIII", data, 24)
        hook_installed = False
        if len(data) >= 44:
            hook_installed = bool(struct.unpack_from("<I", data, 40)[0])
        return QuizData(
            active=bool(active),
            countdown=int(cd),
            retry_count=int(retry),
            a2=int(a2),
            a3=int(a3),
            op=int(op),
            anti_ptr=int(anti),
            hook_installed=hook_installed,
        )

    def read_quiz_capture(self) -> QuizCaptureData:
        """读取答题 Hook 捕获的 a2/a3/op（DLL 内直接 hook 007498F0）"""
        req = self._build_req(CMD_READ_QUIZ_CAPTURE)
        data = self._transact_read(req, 32)
        if not data or len(data) < 24:
            return QuizCaptureData(ok=False, parse_ok=False)
        magic, status, a2, a3, op, cc = struct.unpack_from("<IIIIII", data, 0)
        if magic != PIPE_MAGIC:
            return QuizCaptureData(ok=False, parse_ok=False)
        hook_installed = False
        diag_reason = -1
        if len(data) >= 32:
            hook_installed = bool(struct.unpack_from("<I", data, 24)[0])
            diag_reason = int(struct.unpack_from("<I", data, 28)[0])
        return QuizCaptureData(
            a2=int(a2),
            a3=int(a3),
            op=int(op),
            ok=(status == STATUS_OK),
            hook_installed=hook_installed,
            diag_reason=diag_reason,
            parse_ok=True,
        )

    def quiz_submit(self, answer: int = 0) -> bool:
        """主线程 Timer 填答案 + 确认；rsp.result=1 成功，其它为 DLL 错误码(2~5)"""
        req = self._build_req(CMD_QUIZ_FILL_AND_SUBMIT, int(answer))
        rsp = self._transact(req)
        if rsp is None or not rsp.ok:
            return False
        return int(getattr(rsp, "result", 0) or 0) == 1

    def read_fingerprint(self) -> FingerprintData:
        """读取 PathFind 地图指纹字符串"""
        req = self._build_req(CMD_READ_FINGERPRINT)
        data = self._transact_read(req, 4 + 4 + 32 + 32 + 4)
        if not data or len(data) < 76:
            return FingerprintData(ok=False)
        magic, status = struct.unpack_from("<II", data, 0)
        if magic != PIPE_MAGIC:
            return FingerprintData(ok=False)
        fp_a4 = data[8:40].split(b'\x00')[0].decode('ascii', errors='replace')
        fp_504 = data[40:72].split(b'\x00')[0].decode('ascii', errors='replace')
        return FingerprintData(fp_a4=fp_a4, fp_504=fp_504, ok=(status == STATUS_OK))

    def build_info(self) -> BuildInfoData:
        """Read compile identity from the loaded DLL. Old DLLs return ok=False."""
        req = self._build_req(CMD_BUILD_INFO)
        data = self._transact_read(req, BUILD_INFO_SIZE, timeout_ms=1500)
        if not data or len(data) < BUILD_INFO_SIZE:
            return BuildInfoData(ok=False)
        magic, status, call_count = struct.unpack_from("<III", data, 0)
        if magic != PIPE_MAGIC:
            return BuildInfoData(ok=False)

        def _s(start: int, size: int) -> str:
            return data[start:start + size].split(b"\x00", 1)[0].decode("ascii", errors="replace")

        return BuildInfoData(
            build_date=_s(12, 16),
            build_time=_s(28, 16),
            build_file=_s(44, 32),
            route=_s(76, 64),
            call_count=int(call_count),
            ok=(status == STATUS_OK),
        )

    def move_to(self, x: float, y: float, z: float = 0) -> bool:
        """DLL调用游戏移动函数走到坐标"""
        # Wire DWORD bit pattern; DLL casts (int)pN before /1000 (world coords may be negative).
        px = int(round(float(x) * 1000.0)) & 0xFFFFFFFF
        py = int(round(float(y) * 1000.0)) & 0xFFFFFFFF
        pz = int(round(float(z) * 1000.0)) & 0xFFFFFFFF
        req = self._build_req(CMD_MOVE_TO, px, py, pz)
        rsp = self._transact(req)
        return rsp is not None and rsp.ok

    def trade_check(self) -> tuple:
        """检查NPC交易会话是否已打开。返回(ok, handle)"""
        req = self._build_req(CMD_TRADE_CHECK)
        rsp = self._transact(req)
        if rsp and rsp.ok:
            return True, rsp.result
        return False, 0

    def trade_sell(self, slot_index: int, count: int = 1) -> bool:
        """按背包槽位出售物品（需先打开NPC交易）"""
        req = self._build_req(CMD_TRADE_SELL, int(slot_index), int(count))
        rsp = self._transact(req)
        return rsp is not None and rsp.ok

    def trade_buy(self, item_no: int, count: int = 1) -> bool:
        """从商店购买物品（item_no为商店列表中的序号）"""
        req = self._build_req(CMD_TRADE_BUY, int(item_no), int(count))
        rsp = self._transact(req)
        return rsp is not None and rsp.ok

    def npc_reply(self, reply_index: int) -> bool:
        """向NPC对话框发送回复索引 (3=贩卖物品)"""
        req = self._build_req(CMD_NPC_REPLY, int(reply_index))
        rsp = self._transact(req)
        return rsp is not None and rsp.ok

    def scan_ground_items(self) -> GroundScanResponse:
        """通过DLL扫描地上物品列表"""
        req = self._build_req(CMD_SCAN_GROUND)
        with self._pipe_lock:
            pipe = self._open_pipe()
            if not pipe:
                self._debug_log("scan_ground_open", "[V2_SCAN_GROUND] open_pipe FAILED")
                return GroundScanResponse(status=STATUS_ERROR)
            try:
                if not self._write_all(pipe, req):
                    self._debug_log("scan_ground_write", "[V2_SCAN_GROUND] write_all FAILED")
                    return GroundScanResponse(status=STATUS_ERROR)
                self._debug_log("scan_ground_req", "[V2_SCAN_GROUND] wrote req, reading header...", 30.0)
                header = self._read_all(pipe, 16, 5000)
                if not header:
                    self._debug_log("scan_ground_header_fail", "[V2_SCAN_GROUND] read header TIMEOUT/FAILED")
                    return GroundScanResponse(status=STATUS_ERROR)
                self._debug_log("scan_ground_header", f"[V2_SCAN_GROUND] header={header.hex()}", 30.0)
                magic, status, count, cc = struct.unpack_from("<IIII", header, 0)
                if magic != PIPE_MAGIC:
                    self._debug_log("scan_ground_magic", f"[V2_SCAN_GROUND] bad magic={magic:08X}")
                    return GroundScanResponse(status=STATUS_ERROR)
                if count == 0 or status != STATUS_OK:
                    return GroundScanResponse(status=status, call_count=cc, ok=(status == STATUS_OK))
                if count > MAX_GROUND_ITEMS:
                    self.log(
                        f"[V2_SCAN_GROUND] count={count} > max={MAX_GROUND_ITEMS}, reject"
                    )
                    return GroundScanResponse(status=STATUS_ERROR, call_count=cc)
                data = self._read_all(pipe, count * GROUND_ITEM_SIZE, 5000)
                if not data:
                    self._debug_log("scan_ground_data_fail", f"[V2_SCAN_GROUND] read item data TIMEOUT (expected {count * GROUND_ITEM_SIZE} bytes)")
                    return GroundScanResponse(status=STATUS_ERROR, call_count=cc)
                self._debug_log(
                    "scan_ground_raw",
                    f"[V2_SCAN_GROUND] raw_items ({len(data)} bytes): {data[:64].hex()}",
                    30.0,
                )
                items = []
                for i in range(count):
                    off = i * GROUND_ITEM_SIZE
                    gid, cid = struct.unpack_from("<II", data, off)
                    ix, iy = struct.unpack_from("<ff", data, off + 8)
                    dsq = struct.unpack_from("<I", data, off + 16)[0]
                    items.append(GroundItemData(ground_id=gid, config_id=cid, x=float(ix), y=float(iy), dist_sq=int(dsq)))
                self._debug_log(
                    "scan_ground_parsed",
                    f"[V2_SCAN_GROUND] parsed {len(items)} items first_dsq={items[0].dist_sq if items else 'N/A'}",
                    30.0,
                )
                return GroundScanResponse(status=STATUS_OK, items=items, call_count=cc, ok=True)
            finally:
                self._close_pipe(pipe)

    def ground_pickup(self, ground_id: int) -> bool:
        """通过DLL拾取指定地上物品"""
        req = self._build_req(CMD_GROUND_PICKUP, int(ground_id))
        rsp = self._transact(req)
        return rsp is not None and rsp.ok

    def set_pickup_shellcode(self, shellcode_addr: int) -> int:
        """告诉DLL拾取shellcode地址。返回 1=DLL已接受，0=拒绝，-1=管道失败。"""
        req = self._build_req(CMD_SET_PICKUP_SHELL, int(shellcode_addr))
        rsp = self._transact(req)
        if rsp is None:
            return -1
        if rsp.ok:
            return int(rsp.result)
        return 0

    def use_item_action(self, item_config_id: int) -> bool:
        """通过 Action system 对自身使用物品（sub_6538B0）"""
        req = self._build_req(CMD_USE_ITEM_ACTION, int(item_config_id))
        rsp = self._transact(req)
        return rsp is not None and rsp.ok

    def pf_dump(self, scene_id: int) -> bool:
        """主线程 PathFind dump → %TEMP%\\m2_pf_dump_scene*.txt (pipe result must be 1)."""
        req = self._build_req(CMD_PF_DUMP, int(scene_id))
        rsp = self._transact(req, timeout_ms=12000)
        if rsp is None:
            self.log("[V2_PIPE] pf_dump FAIL: no response")
            return False
        if not rsp.ok:
            self.log(f"[V2_PIPE] pf_dump FAIL: status={rsp.status}")
            return False
        if int(rsp.result) != 1:
            self.log(
                f"[V2_PIPE] pf_dump FAIL: result={rsp.result} "
                f"(see %TEMP%\\attack_diag_{self.pid}.log PF_DUMP lines)"
            )
            return False
        return True

    def scan_inventory(self) -> InvScanResponse:
        """通过DLL扫描背包物品"""
        req = self._build_req(CMD_SCAN_INVENTORY)
        with self._pipe_lock:
            pipe = self._open_pipe()
            if not pipe:
                return InvScanResponse(status=STATUS_ERROR)
            try:
                if not self._write_all(pipe, req):
                    return InvScanResponse(status=STATUS_ERROR)
                header = self._read_all(pipe, 16, 5000)
                if not header:
                    return InvScanResponse(status=STATUS_ERROR)
                magic, status, count, cc = struct.unpack_from("<IIII", header, 0)
                if magic != PIPE_MAGIC:
                    return InvScanResponse(status=STATUS_ERROR)
                if count == 0 or status != STATUS_OK:
                    return InvScanResponse(status=status, call_count=cc, ok=(status == STATUS_OK))
                # M2InvItemData 现在是 16 bytes (instance_id, config_id, count, slot_index)
                data = self._read_all(pipe, count * 16, 5000)
                if not data:
                    return InvScanResponse(status=STATUS_ERROR, call_count=cc)
                items = []
                for i in range(count):
                    off = i * 16
                    iid, cid, cnt, slot = struct.unpack_from("<IIII", data, off)
                    items.append(InvItemData(instance_id=iid, config_id=cid, count=cnt, slot_index=slot))
                return InvScanResponse(status=STATUS_OK, items=items, call_count=cc, ok=True)
            finally:
                self._close_pipe(pipe)

    def use_item_self(self, mode: int, slot: int, item_id: int) -> bool:
        """通过DLL对自身使用物品/技能
        DLL 读取 req.param1 作为 instance_id，所以 item_id 必须放 param1
        """
        req = self._build_req(CMD_USE_ITEM_SELF, int(item_id), int(mode), int(slot))
        rsp = self._transact(req)
        return rsp is not None and rsp.ok

    def is_connected(self) -> bool:
        return self._connected

    def ensure_connected(self) -> bool:
        rsp = self.ping()
        return rsp is not None and rsp.ok
