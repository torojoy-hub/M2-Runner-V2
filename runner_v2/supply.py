# -*- coding: utf-8 -*-
"""
supply.py — 完整回城补给 + 自动购买/出售状态机

States:
  IDLE               → 无动作
  RETURN_TOWN        → 使用回城卷轴, 等待地图切换
  WALK_TO_SHOP       → 走到道具店NPC
  NPC_INTERACT       → 右键NPC→键盘选菜单
  BUY_SUPPLIES       → 购买补给品 (跳过—需知道商店槽位)
  SELL_ITEMS         → DLL trade_sell 出售垃圾
  RETURN_TO_FARM     → 走回挂机点
  RESUME_FIGHT       → 恢复战斗
"""
import time
import ctypes
import ctypes.wintypes
from dataclasses import dataclass
from typing import Callable

from .log_util import log_exception, log_exception_throttled

# ================================================================
#  常量
# ================================================================
STATE_IDLE = "IDLE"
STATE_RETURN = "RETURN_TOWN"
STATE_WALK_NPC = "WALK_TO_SHOP"
STATE_INTERACT = "NPC_INTERACT"
STATE_BUY = "BUY_SUPPLIES"
STATE_SELL = "SELL_ITEMS"
STATE_RETURN_FARM = "RETURN_TO_FARM"
STATE_RESUME = "RESUME_FIGHT"

# 保持不卖的关键物品 config_id
KEEP_ITEM_IDS = {20158, 20162, 21481}  # 红药丸, 蓝香丸, 回城卷轴

@dataclass
class SupplyState:
    state: str = STATE_IDLE
    last_run_at: float = 0.0
    state_started_at: float = 0.0
    trigger_reason: str = ""
    return_scroll_used: bool = False
    transition_confirmed: bool = False
    npc_reached: bool = False
    shop_opened: bool = False
    buy_done: bool = False
    sell_done: bool = False


class SupplyManager:
    def __init__(self, log_fn: Callable, get_cfg_fn: Callable, mem, win, combat, bus=None, writer=None):
        self.log = log_fn
        self.get_cfg = get_cfg_fn
        self.mem = mem
        self.win = win
        self.combat = combat
        self.bus = bus
        self.writer = writer
        self.state = SupplyState()
        self._paused_combat = False
        self._latest_snap = None
        self._exc_log_state: dict = {}

    def _run_pipe(self, fn, timeout: float = 4.0):
        if self.writer and self.writer.gateway:
            return self.writer.run_pipe(fn, timeout=timeout)
        return None

    @property
    def cfg(self):
        return self.get_cfg()

    # ================================================================
    #  检查是否需要补给
    # ================================================================
    def check_need_supply(self) -> str:
        now = time.time()
        cd = self.cfg.get("supply_cooldown_sec", 120)
        if now - self.state.last_run_at < cd:
            return ""
        inv = None
        libmem_items = []
        prefer_pipe = bool(self.cfg.get("supply_inventory_prefer_pipe", True))
        if self.writer and self.writer.gateway and prefer_pipe:
            try:
                inv = self._run_pipe(self.writer.gateway.scan_inventory, timeout=5.0)
            except Exception as exc:
                log_exception_throttled(
                    self.log, "[V2_SUPPLY] pipe scan_inventory", exc, self._exc_log_state, "inv_pipe"
                )
                inv = None
        if (inv is None or not getattr(inv, "ok", False) or not getattr(inv, "items", None)) and self.mem and hasattr(
            self.mem, "scan_inventory_rpm"
        ):
            if not prefer_pipe or bool(self.cfg.get("supply_inventory_rpm_fallback", False)):
                try:
                    libmem_items = self.mem.scan_inventory_rpm()
                except Exception as exc:
                    log_exception_throttled(
                        self.log, "[V2_SUPPLY] rpm inventory", exc, self._exc_log_state, "inv_rpm"
                    )
                    libmem_items = []
        if not libmem_items and (inv is None or not getattr(inv, "ok", False) or not getattr(inv, "items", None)):
            return ""
        hp_id = int(self.cfg.get("supply_hp_item_id", 20158))
        mp_id = int(self.cfg.get("supply_mp_item_id", 20162))
        hp_th = int(self.cfg.get("supply_hp_threshold", 5))
        mp_th = int(self.cfg.get("supply_mp_threshold", 5))
        bp_pct = int(self.cfg.get("supply_backpack_full_pct", 85))
        hp_count = mp_count = 0
        if libmem_items:
            for item in libmem_items:
                if item.get("config_id") == hp_id: hp_count += int(item.get("count", 0))
                if item.get("config_id") == mp_id: mp_count += int(item.get("count", 0))
            inv_slots = len(libmem_items)
            source = "libmem"
        else:
            for item in inv.items:
                if item.config_id == hp_id: hp_count += item.count
                if item.config_id == mp_id: mp_count += item.count
            inv_slots = len(inv.items)
            source = "pipe"
        now = time.time()
        if now - getattr(self, "_last_supply_log_at", 0) >= float(self.cfg.get("supply_log_interval_sec", 25.0)):
            self._last_supply_log_at = now
            self.log(f"[V2_SUPPLY] hp={hp_count} mp={mp_count} inv_slots={inv_slots} source={source}")
        if hp_count < hp_th: return "hp_low"
        if mp_count < mp_th: return "mp_low"
        if inv_slots > 255 * bp_pct // 100: return "backpack"
        return ""

    # ================================================================
    #  主 tick
    # ================================================================
    def tick(self, snap=None):
        self._latest_snap = snap
        if not self.cfg.get("supply_enabled", False):
            return False
        now = time.time()
        if self.state.state == STATE_IDLE:
            iv = float(self.cfg.get("supply_check_interval_sec", 20.0))
            if now - getattr(self, "_last_supply_check_at", 0) < iv:
                return False
            self._last_supply_check_at = now
        need = self.check_need_supply()
        if need and self.state.state == STATE_IDLE:
            self._start_supply(need)
            return False
        if self.state.state == STATE_IDLE:
            return False
        max_sec = float(self.cfg.get("supply_max_duration_sec", 300.0))
        if max_sec > 0 and now - self.state.last_run_at > max_sec:
            self.log(f"[V2_SUPPLY] abort: exceeded {max_sec:.0f}s total")
            self._abort_supply()
            return False
        # 执行当前状态
        {
            STATE_RETURN: self._tick_return,
            STATE_WALK_NPC: self._tick_walk_npc,
            STATE_INTERACT: self._tick_interact,
            STATE_BUY: self._tick_buy,
            STATE_SELL: self._tick_sell,
            STATE_RETURN_FARM: self._tick_return_farm,
            STATE_RESUME: self._tick_resume,
        }[self.state.state]()
        return self.state.state != STATE_IDLE

    def _start_supply(self, reason: str):
        self.state = SupplyState(state=STATE_RETURN, last_run_at=time.time(),
                                  state_started_at=time.time(), trigger_reason=reason)
        self.log(f"[V2_SUPPLY] START reason={reason}")
        if self.bus:
            try:
                from .event_bus import RunnerState
                self.bus.set_runner_state(RunnerState.PAUSED_SUPPLY, reason)
            except Exception as exc:
                log_exception(self.log, "[V2_SUPPLY] bus PAUSED_SUPPLY", exc)
        if self.cfg.get("supply_pause_combat", True) and self.combat:
            self.combat.pause_for_dialog("supply")
            self._paused_combat = True

    # ================================================================
    #  回城
    # ================================================================
    def _read_pos(self):
        """读取玩家位置——兼容多种API"""
        snap = self._latest_snap
        if snap is not None:
            try:
                px = float(snap.player.x)
                py = float(snap.player.y)
                if abs(px) < 100000 and abs(py) < 100000 and (px != 0 or py != 0):
                    return (px, py)
            except Exception as exc:
                log_exception_throttled(self.log, "[V2_SUPPLY] snap player", exc, self._exc_log_state, "pos_snap")
        if not self.mem:
            return None
        if self.writer and self.writer.gateway:
            try:
                pd = self._run_pipe(self.writer.gateway.read_player, timeout=2.0)
                if pd and hasattr(pd, "x"):
                    return (pd.x, pd.y)
            except Exception as exc:
                log_exception_throttled(self.log, "[V2_SUPPLY] pipe player", exc, self._exc_log_state, "pos_pipe")
        # 尝试 memory.read_player_xy
        try:
            xy = self.mem.read_player_xy()
            if xy:
                return xy
        except Exception as exc:
            log_exception_throttled(self.log, "[V2_SUPPLY] rpm player_xy", exc, self._exc_log_state, "pos_rpm")
        return None

    def _tick_return(self):
        if not self.state.return_scroll_used:
            scroll_id = int(self.cfg.get("supply_return_scroll_id", 21481))
            self.log(f"[V2_SUPPLY] using scroll 0x{scroll_id:04X} via USE_ITEM_SELF...")
            if self.writer and self.writer.gateway:
                time.sleep(0.3)
                gw = self.writer.gateway
                ok = bool(
                    self._run_pipe(lambda: gw.use_item_action(int(scroll_id)), timeout=3.0)
                )
                self.log(f"[V2_SUPPLY] use_item_self ok={ok}")
                time.sleep(0.3)
            self.state.return_scroll_used = True
            self.state.state_started_at = time.time()
            return

        elapsed = time.time() - self.state.state_started_at
        if elapsed < 3.0: return
        fp = None
        pos = None
        if self.mem:
            try:
                pos = self._read_pos()
                fp = self.mem.read_fingerprint()
            except Exception as exc:
                log_exception(self.log, "[V2_SUPPLY] fingerprint", exc)
        if fp and fp.ok:
            self.log(f"[V2_SUPPLY] fp a4='{fp.fp_a4[:12]}' 504='{fp.fp_504[:12]}'")
            is_m17 = fp.fp_a4 and fp.fp_a4.startswith("m17")
            is_d02 = fp.fp_a4 and fp.fp_a4.startswith("d02")
            is_town = fp.fp_a4 and not fp.fp_a4.startswith("d05")
            if is_m17 or is_d02 or (elapsed > 5.0 and is_town):
                self.log(f"[V2_SUPPLY] confirmed! fp={fp.fp_a4[:8]}")
                self.state.transition_confirmed = True
                self.state.state = STATE_WALK_NPC
                self.state.state_started_at = time.time()
                return
            else:
                self.log(f"[V2_SUPPLY] fp not town yet: m17={is_m17} d02={is_d02} town={is_town}")
        if pos:
            px, py = abs(pos[0]), abs(pos[1])
            self.log(f"[V2_SUPPLY] coords abs=({px:.0f},{py:.0f})")
            # 放宽到 12000 单位覆盖几乎所有城镇
            if px < 12000 and py < 12000:
                self.log(f"[V2_SUPPLY] by coords pos=({pos[0]:.0f},{pos[1]:.0f})")
                self.state.state = STATE_WALK_NPC
                self.state.state_started_at = time.time()
                return
        if elapsed > 25.0:
            self.log("[V2_SUPPLY] timeout")
            self._abort()
            return
        self.log(f"[V2_SUPPLY] wait... ({elapsed:.0f}s)")

    # ================================================================
    #  走到NPC
    # ================================================================
    def _tick_walk_npc(self):
        elapsed = time.time() - self.state.state_started_at
        pos = self._read_pos()
        npc_x = float(self.cfg.get("supply_npc_x", 4129.45))
        npc_y = float(self.cfg.get("supply_npc_y", 1105.18))
        npc_z = float(self.cfg.get("supply_npc_z", 65.95))
        if pos:
            dist = ((pos[0] - npc_x)**2 + (pos[1] - npc_y)**2) ** 0.5
            self.log(f"[V2_SUPPLY] dist to NPC={dist:.0f} pos=({pos[0]:.0f},{pos[1]:.0f})")
            if dist < 250.0:
                self.log(f"[V2_SUPPLY] arrived dist={dist:.0f} (<250)")
                self.state.state = STATE_INTERACT
                self.state.state_started_at = time.time()
                return
            if elapsed > 1.0:
                self._click_ground(npc_x, npc_y, npc_z)
                self.state.state_started_at = time.time()
        if elapsed > 30.0:
            self._abort()

    # ================================================================
    #  NPC交互 → DLL发送TAtsMsgReplyAns(reply_index=3)
    # ================================================================
    def _shop_item_no(self, config_id: int, kind: str) -> int:
        """DLL BuyItem 使用商店列表序号 shop_item_no，不是背包 config_id。"""
        key = f"supply_{kind}_shop_item_no"
        if self.cfg.get(key) is not None:
            return int(self.cfg[key])
        mapping = self.cfg.get("supply_shop_item_map") or {}
        if str(config_id) in mapping:
            return int(mapping[str(config_id)])
        if int(config_id) in mapping:
            return int(mapping[int(config_id)])
        return int(config_id)

    def _tick_interact(self):
        elapsed = time.time() - self.state.state_started_at
        if self.state.shop_opened:
            if not self.state.buy_done and bool(self.cfg.get("supply_buy_enabled", True)):
                self.state.state = STATE_BUY
            else:
                self.state.state = STATE_SELL
            self.state.state_started_at = time.time()
            return
        hwnd, cx, cy, lp = self._get_center_lparam()
        if not hwnd:
            self.state.state = (
                STATE_BUY if bool(self.cfg.get("supply_buy_enabled", True)) else STATE_SELL
            )
            self.state.state_started_at = time.time()
            return

        # 步骤: 左键选中人物(中心) → Enter激活 → 右键开菜单 → DLL npc_reply(3)
        self.log("[V2_SUPPLY] left-click center...")
        self._post_click(hwnd, cx, cy, right=False)
        time.sleep(0.3)

        self.log("[V2_SUPPLY] Enter key...")
        ctypes.windll.user32.PostMessageW(hwnd, 0x0100, 0x0D, 0x00040001)
        time.sleep(0.05)
        ctypes.windll.user32.PostMessageW(hwnd, 0x0101, 0x0D, 0xC0040001)
        time.sleep(0.5)

        self.log("[V2_SUPPLY] right-click center...")
        self._post_click(hwnd, cx, cy, right=True)
        time.sleep(1.0)

        # DLL 发 TAtsMsgReplyAns(3)
        if self.writer and self.writer.gateway:
            self.log("[V2_SUPPLY] DLL npc_reply(3)")
            self._run_pipe(lambda: self.writer.gateway.npc_reply(3), timeout=3.0)
            time.sleep(0.6)

        # 检查
        ok_h, h = self._trade_ok()
        if ok_h:
            self.log(f"[V2_SUPPLY] TRADE OPEN handle=0x{h:08X}")
            self.state.shop_opened = True
            self.state.state = (
                STATE_BUY if bool(self.cfg.get("supply_buy_enabled", True)) else STATE_SELL
            )
            self.state.state_started_at = time.time()
            return

        # 备选: 键盘 3/2
        self.log("[V2_SUPPLY] keyboard fallback...")
        for key in [0x33, 0x32]:  # '3', '2'
            ctypes.windll.user32.PostMessageW(hwnd, 0x0100, key, 0x00040001)
            time.sleep(0.05)
            ctypes.windll.user32.PostMessageW(hwnd, 0x0101, key, 0xC0040001)
            time.sleep(0.4)
            ok2, h2 = self._trade_ok()
            if ok2:
                self.log(f"[V2_SUPPLY] KEY trade open handle=0x{h2:08X}")
                self.state.shop_opened = True
                self.state.state = (
                    STATE_BUY if bool(self.cfg.get("supply_buy_enabled", True)) else STATE_SELL
                )
                self.state.state_started_at = time.time()
                return

        if elapsed > 15.0:
            self.state.state = (
                STATE_BUY if bool(self.cfg.get("supply_buy_enabled", True)) else STATE_SELL
            )
            self.state.state_started_at = time.time()

    # ================================================================
    #  购买——跳过(不知道商店槽位)
    # ================================================================
    def _tick_buy(self):
        """购买补给：DLL trade_buy(shop_item_no, count)，非 config_id。"""
        if self.state.buy_done:
            self.state.state = STATE_SELL
            self.state.state_started_at = time.time()
            return
        if not bool(self.cfg.get("supply_buy_enabled", True)):
            self.log("[V2_SUPPLY] buy disabled in config")
            self.state.buy_done = True
            self.state.state = STATE_SELL
            self.state.state_started_at = time.time()
            return

        hp_cfg = int(self.cfg.get("supply_hp_item_id", 20158))
        mp_cfg = int(self.cfg.get("supply_mp_item_id", 20162))
        buy_count = max(1, int(self.cfg.get("supply_buy_count", 50)))
        buys = (
            ("hp", hp_cfg, self._shop_item_no(hp_cfg, "hp")),
            ("mp", mp_cfg, self._shop_item_no(mp_cfg, "mp")),
        )
        bought = 0
        if self.writer and self.writer.gateway:
            gw = self.writer.gateway
            try:
                for kind, cfg_id, shop_no in buys:
                    result = self._run_pipe(
                        lambda sn=int(shop_no), c=buy_count: gw.trade_buy(sn, c),
                        timeout=3.0,
                    )
                    if result:
                        self.log(
                            f"[V2_SUPPLY] trade_buy {kind} shop_no={shop_no} "
                            f"(cfg_id={cfg_id}) x{buy_count}"
                        )
                        bought += 1
                    else:
                        self.log(
                            f"[V2_SUPPLY] trade_buy FAIL {kind} shop_no={shop_no} "
                            f"(cfg_id={cfg_id}) — run tools/buy_probe.py to calibrate"
                        )
                    time.sleep(0.35)
            except Exception as exc:
                log_exception(self.log, "[V2_SUPPLY] buy", exc)
        else:
            self.log("[V2_SUPPLY] no writer, skip buy")
        if bought == 0:
            self.log("[V2_SUPPLY] WARN: no buy succeeded (check supply_*_shop_item_no)")
        self.state.buy_done = True
        self.state.state = STATE_SELL
        self.state.state_started_at = time.time()

    # ================================================================
    #  出售——DLL直接发包
    # ================================================================
    def _tick_sell(self):
        if self.state.sell_done:
            return
        ok, handle = self._trade_ok()
        if not ok:
            self.log("[V2_SUPPLY] trade closed, retry open...")
            hwnd, cx, cy, lp = self._get_center_lparam()
            if hwnd and self.mem:
                self._post_click(hwnd, cx, cy, right=True)
                time.sleep(0.8)
                if self.writer and self.writer.gateway:
                    self._run_pipe(lambda: self.writer.gateway.npc_reply(3), timeout=3.0)
                time.sleep(0.8)
                ok2, h2 = self._trade_ok()
                if ok2:
                    self.log(f"[V2_SUPPLY] retry opened handle=0x{h2:08X}")
                else:
                    self.log("[V2_SUPPLY] still closed, skip sell")
                    self.state.sell_done = True
                    self.state.state = STATE_RETURN_FARM
                    self.state.state_started_at = time.time()
                    return
            else:
                self.log("[V2_SUPPLY] no hwnd/mem, skip sell")
                self.state.sell_done = True
                self.state.state = STATE_RETURN_FARM
                self.state.state_started_at = time.time()
                return
        items: list[dict] = []
        prefer_pipe = bool(self.cfg.get("supply_inventory_prefer_pipe", True))
        if self.writer and self.writer.gateway and prefer_pipe:
            inv = self._run_pipe(self.writer.gateway.scan_inventory, timeout=5.0)
            if inv and getattr(inv, "ok", False) and inv.items:
                items = [
                    {
                        "config_id": int(it.config_id),
                        "slot_index": int(it.slot_index),
                        "count": int(it.count),
                    }
                    for it in inv.items
                ]
        if not items and self.mem and not prefer_pipe:
            try:
                items = list(self.mem.scan_inventory_rpm() or [])
            except Exception as exc:
                log_exception_throttled(
                    self.log, "[V2_SUPPLY] sell inv rpm", exc, self._exc_log_state, "sell_rpm1"
                )
                items = []
        if not items and self.writer and self.writer.gateway and not prefer_pipe:
            inv = self._run_pipe(self.writer.gateway.scan_inventory, timeout=5.0)
            if inv and getattr(inv, "ok", False) and inv.items:
                items = [
                    {
                        "config_id": int(it.config_id),
                        "slot_index": int(it.slot_index),
                        "count": int(it.count),
                    }
                    for it in inv.items
                ]
        if not items and self.mem and bool(self.cfg.get("supply_inventory_rpm_fallback", False)):
            try:
                items = list(self.mem.scan_inventory_rpm() or [])
            except Exception as exc:
                log_exception_throttled(
                    self.log, "[V2_SUPPLY] sell inv rpm2", exc, self._exc_log_state, "sell_rpm2"
                )
                items = []
        if not items:
            self.log("[V2_SUPPLY] inventory empty")
            self.state.sell_done = True
            self.state.state = STATE_RETURN_FARM
            self.state.state_started_at = time.time()
            return
        if not self.writer or not self.writer.gateway:
            self.log("[V2_SUPPLY] no writer, cannot trade_sell via pipe")
            self.state.sell_done = True
            self.state.state = STATE_RETURN_FARM
            self.state.state_started_at = time.time()
            return
        hp_id = int(self.cfg.get("supply_hp_item_id", 20158))
        mp_id = int(self.cfg.get("supply_mp_item_id", 20162))
        scroll_id = int(self.cfg.get("supply_return_scroll_id", 21481))
        keep = {hp_id, mp_id, scroll_id}
        sold = 0
        gw = self.writer.gateway
        for item in items:
            if int(item.get("config_id", 0)) in keep:
                continue
            sell_count = max(1, int(item.get("count", 1)))
            slot = int(item.get("slot_index", 0))
            self.log(
                f"[V2_SUPPLY] pipe sell slot={slot} cfg=0x{int(item.get('config_id', 0)):04X} x{sell_count}"
            )
            ok_sell = bool(
                self._run_pipe(lambda s=slot, c=sell_count: gw.trade_sell(s, c), timeout=3.0)
            )
            self.log(f"[V2_SUPPLY] sell {'OK' if ok_sell else 'FAIL'}")
            if ok_sell:
                sold += 1
            time.sleep(0.15)
            if sold >= 20:
                break
        self.log(f"[V2_SUPPLY] sold {sold} items")
        self.state.sell_done = True
        self.state.state = STATE_RETURN_FARM
        self.state.state_started_at = time.time()

    # ================================================================
    #  返回挂机点
    # ================================================================
    def _tick_return_farm(self):
        """
        返回挂机点——支持 NavigationEngine 集成
        优先使用 NavigationEngine（如果可用），否则直接点击地面移动
        """
        elapsed = time.time() - self.state.state_started_at
        fx = float(self.cfg.get("supply_farm_x", 0))
        fy = float(self.cfg.get("supply_farm_y", 0))
        fz = float(self.cfg.get("supply_farm_z", 0))

        # NavigationEngine 集成：如果有 nav 实例且未完成，使用导航
        nav = getattr(self, 'nav', None)
        if nav is not None:
            if not nav.is_completed():
                nav.step_tick()
                return
            else:
                # 导航完成，重置状态
                nav.reset()
                self.state.state = STATE_RESUME
                self.state.state_started_at = time.time()
                return

        # 无 NavigationEngine：直接点击地面移动
        if fx == 0 and fy == 0:
            self.state.state = STATE_RESUME
            self.state.state_started_at = time.time()
            return
        pos = self._read_pos()
        if pos:
            dist = ((pos[0] - fx)**2 + (pos[1] - fy)**2) ** 0.5
            if dist < 8.0:
                self.state.state = STATE_RESUME
                self.state.state_started_at = time.time()
                return
            if elapsed > 1.0:
                self._click_ground(fx, fy, fz)
                self.state.state_started_at = time.time()
        if elapsed > 60.0:
            self.state.state = STATE_RESUME
            self.state.state_started_at = time.time()

    # ================================================================
    #  恢复战斗
    # ================================================================
    def _tick_resume(self):
        self.log("[V2_SUPPLY] resume")
        if self._paused_combat and self.combat:
            self.combat.resume_from_dialog()
            self._paused_combat = False
        self.state.state = STATE_IDLE

    def _abort_supply(self):
        if self._paused_combat and self.combat:
            try:
                self.combat.resume_from_dialog()
            except Exception as exc:
                log_exception(self.log, "[V2_SUPPLY] abort resume", exc)
            self._paused_combat = False
        self.state = SupplyState(state=STATE_IDLE, last_run_at=time.time())

    # ================================================================
    #  辅助
    # ================================================================
    def _trade_ok(self):
        try:
            if self.writer and self.writer.gateway:
                got = self._run_pipe(self.writer.gateway.trade_check, timeout=2.0)
                if got is not None:
                    return got
        except Exception as exc:
            log_exception_throttled(self.log, "[V2_SUPPLY] trade_check", exc, self._exc_log_state, "trade_chk")
        return False, 0

    def _click_ground(self, x, y, z=0):
        if self.writer and self.writer.gateway:
            self._run_pipe(lambda: self.writer.gateway.move_to(x, y, z), timeout=4.0)

    def _get_center_lparam(self):
        """获取窗口中心的 lParam (PostMessage 用)"""
        try:
            hwnd = int(self.win.hwnd)
            rect = ctypes.wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
            cx = (rect.left + rect.right) // 2
            cy = (rect.top + rect.bottom) // 2
            return hwnd, cx, cy, (cy << 16) | cx
        except Exception as exc:
            log_exception(self.log, "[V2_SUPPLY] GetWindowRect", exc)
            return 0, 0, 0, 0

    def _post_click(self, hwnd, x, y, right=False):
        """通过 PostMessage 发送鼠标点击(不崩溃)"""
        try:
            lp = (y << 16) | (x & 0xFFFF)
            if right:
                ctypes.windll.user32.PostMessageW(hwnd, 0x0204, 0x0002, lp)  # WM_RBUTTONDOWN
                time.sleep(0.03)
                ctypes.windll.user32.PostMessageW(hwnd, 0x0205, 0, lp)        # WM_RBUTTONUP
            else:
                ctypes.windll.user32.PostMessageW(hwnd, 0x0201, 0x0001, lp)  # WM_LBUTTONDOWN
                time.sleep(0.03)
                ctypes.windll.user32.PostMessageW(hwnd, 0x0202, 0, lp)        # WM_LBUTTONUP
        except Exception as exc:
            log_exception(self.log, "[V2_SUPPLY] PostMessage click", exc)

    def _right_click_npc_screen(self):
        """右键窗口中心(玩家处)—安全版PostMessage"""
        hwnd, cx, cy, lp = self._get_center_lparam()
        if hwnd:
            self.log(f"[V2_SUPPLY] right-click center ({cx},{cy})")
            self._post_click(hwnd, cx, cy, right=True)

    def _left_click_center(self):
        """左键窗口中心"""
        hwnd, cx, cy, lp = self._get_center_lparam()
        if hwnd:
            self._post_click(hwnd, cx, cy, right=False)

    def _click_shop_menu(self):
        """点击NPC菜单(废弃—已用DLL替代)"""
        pass

    def _abort(self):
        self.log("[V2_SUPPLY] ABORT")
        self.state.state = STATE_RESUME
        self.state.state_started_at = time.time()
