# -*- coding: utf-8 -*-
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

from .core_combat_plugin import CoreCombatEngine
from .config import CONFIG_PATH, ROOT, load_config, save_config
from .build_info import build_label
from .event_bus import EventBus, RunnerState
from .logger import build_logger
from .memory import ProcessMemory
from .memory_radar import MemoryRadar
from .pipe_writer import PipeWriter
from .manager import ServiceManager
from .services.combat_service import CombatService
from .services.potion_service import PotionService
from .services.quiz_service import QuizService
from .services.pickup_service import PickupService
from .services.skill_service import SkillService
from .services.supply_service import SupplyService
from .log_util import log_exception
from .windows import WINDOW_IMPORT_ERROR, WindowInfo, list_windows

# ------------------------------------------------------------
#  补给物品/地点预设下拉表
# ------------------------------------------------------------
HP_ITEM_PRESETS = [
    ("紅藥丸 (20158)", 20158),
    ("紅藥水 (20159)", 20159),
    ("紅藥粉 (20157)", 20157),
    ("龍虎丸 (20166)", 20166),
    ("玩家自定义", 0),
]

MP_ITEM_PRESETS = [
    ("藍香丸 (20162)", 20162),
    ("藍香粉 (20161)", 20161),
    ("玩家自定义", 0),
]

RETURN_SCROLL_PRESETS = [
    ("回歸大梁捲軸 (21481)", 21481),
    ("玩家自定义", 0),
]

FARM_POINT_PRESETS = [
    ("大梁城下 (scene 17)", {"scene": 17, "x": 0, "y": 0}),
    ("大梁商店街 (scene 28)", {"scene": 28, "x": 4129, "y": 1105}),
    ("雲夢湖 (scene 16)", {"scene": 16, "x": 0, "y": 0}),
    ("豐作丘 (scene 17)", {"scene": 17, "x": 2449, "y": 5160}),
    ("玩家自定义", {"scene": 0, "x": 0, "y": 0}),
]
# ------------------------------------------------------------

class RunnerV2App:
    def __init__(self):
        self.cfg = load_config()
        self.logger = build_logger(ROOT)
        self.log_q: queue.Queue[str] = queue.Queue()
        self.root = tk.Tk()
        self.build_label_var = tk.StringVar(value=build_label())
        self.root.title(f"M2 Runner V2 - {self.build_label_var.get()}")
        self.root.geometry("960x660")
        self.root.minsize(840, 540)
        self.win: WindowInfo | None = None
        self.mem: ProcessMemory | None = None
        self.combat: CoreCombatEngine | None = None
        self.supply = None
        self._supply_service: SupplyService | None = None
        self.manager: ServiceManager | None = None
        self.bus: EventBus | None = None
        self.radar: MemoryRadar | None = None
        self.writer: PipeWriter | None = None
        self.session = None
        self.worker: threading.Thread | None = None
        self.stop_event = threading.Event()
        self._build_ui()
        self.root.after(100, self._drain_logs)

    def _build_ui(self):
        self._setup_style()
        outer = ttk.Frame(self.root, padding=8)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)

        self.keyword_var = tk.StringVar(value=str(self.cfg.get("window_keyword", "M2")))
        self.status_var = tk.StringVar(value="\u26A1 未锁定窗口")
        self.count_var = tk.StringVar(value="怪:0 攻:0 杀:0 切:0 目标:00000000 状态:IDLE")

        # ---- 顶栏 ----
        top = ttk.Frame(outer)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        top.columnconfigure(3, weight=1)
        top.columnconfigure(7, weight=1)

        ttk.Label(top, text="窗口", font=("Segoe UI", 9)).grid(row=0, column=0, padx=(0, 2))
        e = ttk.Entry(top, textvariable=self.keyword_var, width=16)
        e.grid(row=0, column=1, padx=(0, 4))
        ttk.Button(top, text="扫描", width=8, command=self.scan_window).grid(row=0, column=2, padx=1)
        ttk.Button(top, text="锁定", width=8, command=self.lock_window).grid(row=0, column=3, padx=1)
        ttk.Button(top, text="启动", width=8, command=self.start, style="Green.TButton").grid(row=0, column=4, padx=1)
        ttk.Button(top, text="停止", width=8, command=self.stop, style="Red.TButton").grid(row=0, column=5, padx=1)
        ttk.Button(top, text="保存", width=8, command=self.save).grid(row=0, column=6, padx=(1, 0))
        ttk.Label(top, textvariable=self.build_label_var, style="Build.TLabel").grid(
            row=0, column=7, sticky="e", padx=(10, 4)
        )

        ttk.Label(top, textvariable=self.status_var, style="Status.TLabel").grid(
            row=2, column=0, columnspan=8, sticky="w", padx=4, pady=(2, 0))
        ttk.Label(top, textvariable=self.count_var, style="Count.TLabel").grid(
            row=3, column=0, columnspan=8, sticky="w", padx=4, pady=(0, 2))

        # ---- 标签页 ----
        nb = ttk.Notebook(outer)
        nb.grid(row=2, column=0, sticky="nsew", pady=(4, 0))

        # Tab 1: 主控（日志）
        m = ttk.Frame(nb, padding=8)
        nb.add(m, text="  主控  ")
        m.columnconfigure(0, weight=1)
        m.rowconfigure(1, weight=1)
        self._build_stat_bar(m)
        self.log_text = tk.Text(m, height=18, wrap="none", font=("Consolas", 9),
                                bg="#1E1E1E", fg="#D4D4D4")
        self.log_text.grid(row=1, column=0, sticky="nsew")
        sc = ttk.Scrollbar(m, command=self.log_text.yview)
        sc.grid(row=1, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=sc.set)

        # Tab 2-6
        self._build_combat_tab(nb)
        self._build_pickup_tab(nb)
        self._build_supply_tab(nb)
        self._build_quiz_tab(nb)
        self._build_dashboard_tab(nb)

    def _setup_style(self):
        s = ttk.Style()
        s.theme_use("vista")
        s.configure("Green.TButton", foreground="#006400")
        s.configure("Red.TButton", foreground="#CC0000")
        s.configure("Section.TLabel", font=("Segoe UI", 10, "bold"), foreground="#0078D4")
        s.configure("Status.TLabel", font=("Segoe UI", 9), foreground="#064f9e")
        s.configure("Count.TLabel", font=("Segoe UI", 9, "bold"), foreground="#006400")
        s.configure("Hint.TLabel", font=("Segoe UI", 8), foreground="#999")
        s.configure("Build.TLabel", font=("Segoe UI", 8), foreground="#666")

    def _build_stat_bar(self, parent):
        bar = ttk.Frame(parent, padding=4)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        self._stat_labels = {}
        for i, label in enumerate(["怪物", "攻击", "击杀", "切换", "拾取"]):
            f = ttk.LabelFrame(bar, text=label, width=70, padding=2)
            f.grid(row=0, column=i, padx=4, sticky="nsew")
            f.columnconfigure(0, weight=1)
            val = ttk.Label(f, text="0", font=("Segoe UI", 13, "bold"),
                      foreground="#0078D4", anchor="center")
            val.grid(row=0, column=0)
            self._stat_labels[label] = val

    def _build_combat_tab(self, nb):
        tab = ttk.Frame(nb, padding=8)
        nb.add(tab, text="  战斗  ")
        tab.columnconfigure(1, weight=1)

        def sec(text, row):
            ttk.Label(tab, text=f"\u25B8 {text}", style="Section.TLabel").grid(
                row=row, column=0, columnspan=3, sticky="w", pady=(8, 2))
            ttk.Separator(tab, orient="horizontal").grid(
                row=row + 1, column=0, columnspan=3, sticky="ew", pady=(0, 4))
            return row + 2

        r = sec("怪物名单", 0)
        ttk.Label(tab, text="只打（白名单）").grid(row=r, column=0, sticky="w", padx=(0, 4))
        self.allow_listbox = tk.Listbox(tab, height=3, width=28)
        self.allow_listbox.grid(row=r + 1, column=0, padx=(0, 4), sticky="ew")
        self._refresh_listbox(self.allow_listbox, self.cfg.get("monster_allow_names", []))
        bf = ttk.Frame(tab)
        bf.grid(row=r + 1, column=1, sticky="n")
        self.allow_entry = ttk.Entry(bf, width=14)
        self.allow_entry.pack(pady=(0, 2))
        ttk.Button(bf, text="添加", width=10, command=lambda: self._add_name("allow")).pack(pady=1)
        ttk.Button(bf, text="删除", width=10, command=lambda: self._del_name("allow")).pack(pady=1)
        ttk.Button(bf, text="清空", width=10, command=lambda: self._clear_names("allow")).pack(pady=1)
        ttk.Label(bf, text="(中文名称, 如黑嘴狗)", foreground="#999", font=("Segoe UI", 8)).pack(pady=(2, 0))
        r += 3
        ttk.Label(tab, text="不打（黑名单）").grid(row=r, column=0, sticky="w", padx=(0, 4))
        self.block_listbox = tk.Listbox(tab, height=3, width=28)
        self.block_listbox.grid(row=r + 1, column=0, padx=(0, 4), sticky="ew")
        self._refresh_listbox(self.block_listbox, self.cfg.get("monster_block_names", []))
        bf2 = ttk.Frame(tab)
        bf2.grid(row=r + 1, column=1, sticky="n")
        self.block_entry = ttk.Entry(bf2, width=14)
        self.block_entry.pack(pady=(0, 2))
        ttk.Button(bf2, text="添加", width=10, command=lambda: self._add_name("block")).pack(pady=1)
        ttk.Button(bf2, text="删除", width=10, command=lambda: self._del_name("block")).pack(pady=1)
        ttk.Button(bf2, text="清空", width=10, command=lambda: self._clear_names("block")).pack(pady=1)
        ttk.Label(bf2, text="(中文名称, 如雪球王)", foreground="#999", font=("Segoe UI", 8)).pack(pady=(2, 0))

        r += 3
        r = sec("目标过滤", r)
        self.max_dist_var = tk.StringVar(value=str(self.cfg.get("max_attack_distance", 200)))
        ttk.Label(tab, text="最大距离:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(tab, textvariable=self.max_dist_var, width=10).grid(row=r, column=1, sticky="w")
        ttk.Label(tab, text="(游戏单位, 200≈半屏)", style="Hint.TLabel").grid(row=r, column=2, sticky="w", padx=4)
        r += 1
        self.attack_interval_var = tk.StringVar(value=str(self.cfg.get("attack_interval_sec", 0.45)))
        ttk.Label(tab, text="攻击间隔:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(tab, textvariable=self.attack_interval_var, width=10).grid(row=r, column=1, sticky="w")

        r += 2
        r = sec("自动吃药 \u267B", r)
        self.hp_threshold_var = tk.StringVar(value=str(self.cfg.get("hp_threshold", 150)))
        ttk.Label(tab, text="HP低于:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(tab, textvariable=self.hp_threshold_var, width=8).grid(row=r, column=1, sticky="w")
        ttk.Label(tab, text="(绝对HP值, 角色通常300~2000)", style="Hint.TLabel").grid(row=r, column=2, sticky="w", padx=4)
        r += 1
        self.mp_threshold_var = tk.StringVar(value=str(self.cfg.get("mp_threshold", 50)))
        ttk.Label(tab, text="MP低于:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(tab, textvariable=self.mp_threshold_var, width=8).grid(row=r, column=1, sticky="w")
        ttk.Label(tab, text="(绝对MP值)", style="Hint.TLabel").grid(row=r, column=2, sticky="w", padx=4)
        r += 1
        self.hp_potion_cfg_var = tk.StringVar(value=str(self.cfg.get("hp_potion_config_id", "20158")))
        ttk.Label(tab, text="HP药 config_id:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(tab, textvariable=self.hp_potion_cfg_var, width=10).grid(row=r, column=1, sticky="w")
        ttk.Label(tab, text="紅藥丸=20158 紅藥水=20159", style="Hint.TLabel").grid(row=r, column=2, sticky="w", padx=4)
        r += 1
        self.mp_potion_cfg_var = tk.StringVar(value=str(self.cfg.get("mp_potion_config_id", "20162")))
        ttk.Label(tab, text="MP药 config_id:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(tab, textvariable=self.mp_potion_cfg_var, width=10).grid(row=r, column=1, sticky="w")
        ttk.Label(tab, text="藍香丸=20162", style="Hint.TLabel").grid(row=r, column=2, sticky="w", padx=4)

        r += 2
        r = sec("自动回城 \u23F3", r)
        self.recall_hp_var = tk.StringVar(value=str(self.cfg.get("recall_hp_threshold", 20)))
        ttk.Label(tab, text="HP过低回城(%):").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(tab, textvariable=self.recall_hp_var, width=8).grid(row=r, column=1, sticky="w")
        ttk.Label(tab, text="HP低于此值自动传送回城", style="Hint.TLabel").grid(row=r, column=2, sticky="w", padx=4)
        r += 1
        self.recall_point_var = tk.StringVar(value=str(self.cfg.get("recall_home_point", "")))
        ttk.Label(tab, text="回城传送点ID:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Entry(tab, textvariable=self.recall_point_var, width=10).grid(row=r, column=1, sticky="w")
        ttk.Label(tab, text="PathFind系统+CE确认", style="Hint.TLabel").grid(row=r, column=2, sticky="w", padx=4)
        r += 1
        ttk.Label(tab, text="\u23F3 DLL就绪, 需CE确认传送函数", foreground="#aaa").grid(
            row=r, column=0, columnspan=3, sticky="w")

        r += 1
        r = sec("开发中", r)
        for t in ["技能自动循环", "自动Buff", "怪物优先级排序"]:
            ttk.Label(tab, text=f"  \u23F3 {t}", foreground="#aaa").grid(
                row=r, column=0, columnspan=3, sticky="w")
            r += 1

    def _build_pickup_tab(self, nb):
        tab = ttk.Frame(nb, padding=8)
        nb.add(tab, text="  拾取  ")
        tab.columnconfigure(2, weight=1)

        def hdr(text, row):
            ttk.Label(tab, text=f"\u25B8 {text}", style="Section.TLabel").grid(
                row=row, column=0, columnspan=3, sticky="w", pady=(8, 2))
            ttk.Separator(tab, orient="horizontal").grid(
                row=row + 1, column=0, columnspan=3, sticky="ew", pady=(0, 4))
            return row + 2

        r = hdr("自动拾取 \u2705", 0)
        self.pickup_var = tk.BooleanVar(value=bool(self.cfg.get("auto_pickup_enabled", True)))
        ttk.Checkbutton(tab, text="启用自动拾取", variable=self.pickup_var,
                        command=lambda: self.cfg.update(auto_pickup_enabled=self.pickup_var.get())
                        ).grid(row=r, column=0, sticky="w")

        r += 1
        ttk.Label(tab, text="拾取最大距离:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        self.pickup_dist_var = tk.StringVar(value=str(self.cfg.get("pickup_max_dist_sq", 250000)))
        d = ttk.Entry(tab, textvariable=self.pickup_dist_var, width=10)
        d.grid(row=r, column=1, sticky="w")
        ttk.Label(tab, text="(距离平方面积)", style="Hint.TLabel").grid(row=r, column=2, sticky="w", padx=4)
        r += 1
        default_dsq = 250000
        dist_frame = ttk.Frame(tab)
        dist_frame.grid(row=r, column=0, columnspan=3, sticky="w", padx=4, pady=(0, 4))
        ttk.Label(dist_frame, text=(
            f"参考值: 250000≈{int(250000**0.5)}单位(约1屏)  "
            f"100000≈{int(100000**0.5)}单位(半屏)  "
            f"50000≈{int(50000**0.5)}单位(贴身)"
        ), foreground="#888", font=("Segoe UI", 8)).pack(anchor="w")
        r += 1
        ttk.Label(tab, text="每2秒自动扫描, 每个物品只捡一次", foreground="#777").grid(
            row=r, column=0, columnspan=3, sticky="w")

        r = hdr("背包扫描", r + 1)
        ttk.Label(tab, text="DLL命令SCAN_INVENTORY就绪, 可扫描背包物品数量和config_id", foreground="#777").grid(
            row=r, column=0, columnspan=3, sticky="w")

        r = hdr("物品过滤", r + 1)
        ttk.Label(tab, text="只捡（白名单）").grid(row=r, column=0, sticky="w", padx=(0, 4))
        self.item_allow_listbox = tk.Listbox(tab, height=4, width=28)
        self.item_allow_listbox.grid(row=r + 1, column=0, padx=(0, 4), sticky="ew")
        self._refresh_listbox(self.item_allow_listbox, self.cfg.get("item_allow_names", []))
        bf = ttk.Frame(tab)
        bf.grid(row=r + 1, column=1, sticky="n")
        self.item_allow_entry = ttk.Entry(bf, width=14)
        self.item_allow_entry.pack(pady=(0, 2))
        ttk.Button(bf, text="添加", width=10, command=lambda: self._add_item_name("allow")).pack(pady=1)
        ttk.Button(bf, text="删除", width=10, command=lambda: self._del_item_name("allow")).pack(pady=1)
        ttk.Button(bf, text="清空", width=10, command=lambda: self._clear_item_names("allow")).pack(pady=1)
        ttk.Label(bf, text="(中文名称, 如紅藥丸)", foreground="#999", font=("Segoe UI", 8)).pack(pady=(2, 0))
        r += 3
        ttk.Label(tab, text="不捡（黑名单）").grid(row=r, column=0, sticky="w", padx=(0, 4))
        self.item_block_listbox = tk.Listbox(tab, height=4, width=28)
        self.item_block_listbox.grid(row=r + 1, column=0, padx=(0, 4), sticky="ew")
        self._refresh_listbox(self.item_block_listbox, self.cfg.get("item_block_names", []))
        bf2 = ttk.Frame(tab)
        bf2.grid(row=r + 1, column=1, sticky="n")
        self.item_block_entry = ttk.Entry(bf2, width=14)
        self.item_block_entry.pack(pady=(0, 2))
        ttk.Button(bf2, text="添加", width=10, command=lambda: self._add_item_name("block")).pack(pady=1)
        ttk.Button(bf2, text="删除", width=10, command=lambda: self._del_item_name("block")).pack(pady=1)
        ttk.Button(bf2, text="清空", width=10, command=lambda: self._clear_item_names("block")).pack(pady=1)
        ttk.Label(bf2, text="(中文名称, 如木箭)", foreground="#999", font=("Segoe UI", 8)).pack(pady=(2, 0))
        r += 2
        ttk.Label(tab, text=(
            "白名单为空则捡所有(黑名单仍生效), 有白名单则只捡白名单内的"
        ), foreground="#888", font=("Segoe UI", 8)).grid(row=r, column=0, columnspan=3, sticky="w", padx=4)

    def _build_supply_tab(self, nb):
        tab = ttk.Frame(nb, padding=8)
        nb.add(tab, text="  补给  ")
        tab.columnconfigure(2, weight=1)

        def hdr(text, row):
            ttk.Label(tab, text=f"\u25B8 {text}", style="Section.TLabel").grid(
                row=row, column=0, columnspan=3, sticky="w", pady=(8, 2))
            ttk.Separator(tab, orient="horizontal").grid(
                row=row + 1, column=0, columnspan=3, sticky="ew", pady=(0, 4))
            return row + 2

        r = hdr("自动回城补给 \u26A1", 0)
        self.supply_var_big = tk.BooleanVar(value=bool(self.cfg.get("supply_enabled", False)))
        cb = ttk.Checkbutton(tab, text="启用自动回城补给（红药用完/背包满 → 回城 → 卖垃圾 → 买补给 → 回挂机点）",
                             variable=self.supply_var_big,
                             command=lambda: self.cfg.update(supply_enabled=self.supply_var_big.get()))
        cb.grid(row=r, column=0, columnspan=3, sticky="w")
        r += 2

        # ---- 下拉回调 ----
        def _hp_cb_changed(*_):
            sel = self.hp_cb_var.get()
            for label, val in HP_ITEM_PRESETS:
                if label == sel and val != 0:
                    self.cfg["supply_hp_item_id"] = val
        def _mp_cb_changed(*_):
            sel = self.mp_cb_var.get()
            for label, val in MP_ITEM_PRESETS:
                if label == sel and val != 0:
                    self.cfg["supply_mp_item_id"] = val
        def _scroll_cb_changed(*_):
            sel = self.scroll_cb_var.get()
            for label, val in RETURN_SCROLL_PRESETS:
                if label == sel and val != 0:
                    self.cfg["supply_return_scroll_id"] = val
        def _farm_cb_changed(*_):
            sel = self.farm_cb_var.get()
            for label, data in FARM_POINT_PRESETS:
                if label == sel and data["scene"] != 0:
                    self.cfg["supply_farm_scene_id"] = data["scene"]
                    self.cfg["supply_farm_x"] = float(data["x"])
                    self.cfg["supply_farm_y"] = float(data["y"])

        # 药品配置
        f_med = ttk.LabelFrame(tab, text="药品配置", padding=6)
        f_med.grid(row=r, column=0, columnspan=3, sticky="ew", pady=4)
        f_med.columnconfigure(1, weight=1)

        row2 = 0
        ttk.Label(f_med, text="红药:").grid(row=row2, column=0, sticky="w", padx=(0, 4))
        hp_default = "紅藥丸 (20158)"
        for label, val in HP_ITEM_PRESETS:
            if val == int(self.cfg.get("supply_hp_item_id", 20158)):
                hp_default = label; break
        self.hp_cb_var = tk.StringVar(value=hp_default)
        self.hp_cb_var.trace("w", _hp_cb_changed)
        ttk.Combobox(f_med, textvariable=self.hp_cb_var, width=18,
                     values=[l for l, v in HP_ITEM_PRESETS], state="readonly").grid(row=row2, column=1, sticky="w")
        ttk.Label(f_med, text="低于").grid(row=row2, column=2, padx=(12, 4))
        self.hp_th_var = tk.StringVar(value=str(self.cfg.get("supply_hp_threshold", 5)))
        ttk.Entry(f_med, textvariable=self.hp_th_var, width=5).grid(row=row2, column=3, sticky="w")
        ttk.Label(f_med, text="个触发回城").grid(row=row2, column=4, padx=4)

        row2 += 1
        ttk.Label(f_med, text="蓝药:").grid(row=row2, column=0, sticky="w", padx=(0, 4))
        mp_default = "藍香丸 (20162)"
        for label, val in MP_ITEM_PRESETS:
            if val == int(self.cfg.get("supply_mp_item_id", 20162)):
                mp_default = label; break
        self.mp_cb_var = tk.StringVar(value=mp_default)
        self.mp_cb_var.trace("w", _mp_cb_changed)
        ttk.Combobox(f_med, textvariable=self.mp_cb_var, width=18,
                     values=[l for l, v in MP_ITEM_PRESETS], state="readonly").grid(row=row2, column=1, sticky="w")
        ttk.Label(f_med, text="低于").grid(row=row2, column=2, padx=(12, 4))
        self.mp_th_var = tk.StringVar(value=str(self.cfg.get("supply_mp_threshold", 5)))
        ttk.Entry(f_med, textvariable=self.mp_th_var, width=5).grid(row=row2, column=3, sticky="w")
        ttk.Label(f_med, text="个触发回城").grid(row=row2, column=4, padx=4)

        # 回城配置
        r += 1
        f_town = ttk.LabelFrame(tab, text="回城配置", padding=6)
        f_town.grid(row=r, column=0, columnspan=3, sticky="ew", pady=4)
        f_town.columnconfigure(1, weight=1)

        row2 = 0
        ttk.Label(f_town, text="回城卷轴:").grid(row=row2, column=0, sticky="w", padx=(0, 4))
        scroll_default = "回歸大梁捲軸 (21481)"
        for label, val in RETURN_SCROLL_PRESETS:
            if val == int(self.cfg.get("supply_return_scroll_id", 21481)):
                scroll_default = label; break
        self.scroll_cb_var = tk.StringVar(value=scroll_default)
        self.scroll_cb_var.trace("w", _scroll_cb_changed)
        ttk.Combobox(f_town, textvariable=self.scroll_cb_var, width=20,
                     values=[l for l, v in RETURN_SCROLL_PRESETS], state="readonly").grid(row=row2, column=1, sticky="w")

        row2 += 1
        ttk.Label(f_town, text="挂机点:").grid(row=row2, column=0, sticky="w", padx=(0, 4))
        farm_default = "大梁商店街 (scene 28)"
        for label, data in FARM_POINT_PRESETS:
            d = data
            sx = int(self.cfg.get("supply_farm_scene_id", 28))
            fx = float(self.cfg.get("supply_farm_x", 4129))
            fy = float(self.cfg.get("supply_farm_y", 1105))
            if d["scene"] == sx and int(d["x"]) == int(fx) and int(d["y"]) == int(fy):
                farm_default = label; break
        self.farm_cb_var = tk.StringVar(value=farm_default)
        self.farm_cb_var.trace("w", _farm_cb_changed)
        ttk.Combobox(f_town, textvariable=self.farm_cb_var, width=20,
                     values=[l for l, d in FARM_POINT_PRESETS], state="readonly").grid(row=row2, column=1, sticky="w")
        ttk.Label(f_town, text="(补给完后传回这里继续打怪)", foreground="#777",
                  font=("Segoe UI", 8)).grid(row=row2, column=2, columnspan=3, sticky="w", padx=4)

    def _build_quiz_tab(self, nb):
        tab = ttk.Frame(nb, padding=8)
        nb.add(tab, text="  答题  ")
        tab.columnconfigure(1, weight=1)
        r = 0
        ttk.Label(tab, text="\u25B8 答题检测 \u2705", style="Section.TLabel").grid(
            row=r, column=0, columnspan=3, sticky="w", pady=(0, 4))
        r += 1
        ttk.Label(tab, text="检测方式:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Label(tab, text="DLL内存 (anti+38C) + libmem Hook (007498F0)").grid(row=r, column=1, sticky="w")
        r += 1
        ttk.Label(tab, text="答题方式:").grid(row=r, column=0, sticky="w", padx=(0, 4))
        ttk.Label(tab, text="libmem Hook → 直接计算答案 → PostMessage输入", foreground="#006400").grid(row=r, column=1, sticky="w")
        r += 1
        ttk.Label(tab, text=f"答案规则: 1=加法 2=减法 3=连接 4=取位数", foreground="#888").grid(
            row=r, column=0, columnspan=3, sticky="w", padx=4)
        r += 1
        ttk.Separator(tab, orient="horizontal").grid(row=r, column=0, columnspan=3, sticky="ew", pady=8)
        r += 1
        ttk.Label(tab, text="\u25B8 开发中", style="Section.TLabel").grid(
            row=r, column=0, columnspan=3, sticky="w", pady=(0, 4))
        r += 1
        for t in ["答题历史记录", "答题统计追踪", "答题超时自动恢复"]:
            ttk.Label(tab, text=f"  \u23F3 {t}", foreground="#aaa").grid(
                row=r, column=0, columnspan=3, sticky="w")
            r += 1

    def _build_dashboard_tab(self, nb):
        tab = ttk.Frame(nb, padding=8)
        nb.add(tab, text="  面板  ")
        for i in range(3):
            tab.columnconfigure(i, weight=1)
        r = 0
        ttk.Label(tab, text="\u25B8 实时状态", style="Section.TLabel").grid(
            row=r, column=0, columnspan=3, sticky="w", pady=(0, 4))
        r = 1
        for col, title, items in [
            (0, "玩家", [("坐标:", "--"), ("PID:", "--"), ("HP:", "--"), ("MP:", "--")]),
            (1, "战斗", [("状态:", "IDLE"), ("攻击:", "0"), ("击杀:", "0"), ("拾取:", "0")]),
            (2, "DLL通道", [("注入:", "--"), ("调用:", "0"), ("管道:", "--")]),
        ]:
            f = ttk.LabelFrame(tab, text=title, padding=6)
            f.grid(row=r, column=col, sticky="nsew", padx=(0, 4) if col < 2 else 0)
            for j, (lbl, val) in enumerate(items):
                ttk.Label(f, text=lbl).grid(row=j, column=0, sticky="w")
                ttk.Label(f, text=val).grid(row=j, column=1, sticky="w")
        r = 3
        ttk.Separator(tab, orient="horizontal").grid(row=r, column=0, columnspan=3, sticky="ew", pady=8)
        r = 4
        ttk.Label(tab, text="\u25B8 扩展面板", style="Section.TLabel").grid(
            row=r, column=0, columnspan=3, sticky="w", pady=(0, 4))
        r = 5
        for t in ["背包物品列表", "地上物品列表", "答题记录", "杀怪统计", "技能CD追踪"]:
            ttk.Label(tab, text=f"  \u23F3 {t}", foreground="#aaa").grid(
                row=r, column=0, columnspan=3, sticky="w")
            r += 1

    def log(self, msg: str):
        line = str(msg)
        if self._is_suppressed_log(line):
            return
        self.logger.info(line)
        self.log_q.put(line)

    def _refresh_listbox(self, listbox, names):
        listbox.delete(0, "end")
        for n in (names or []):
            if isinstance(n, str) and n.strip():
                listbox.insert("end", n.strip())

    @staticmethod
    def _listbox_names(listbox) -> list[str]:
        out: list[str] = []
        for i in range(listbox.size()):
            s = str(listbox.get(i) or "").strip()
            if s:
                out.append(s)
        return out

    def _add_name(self, kind):
        entry = self.allow_entry if kind == "allow" else self.block_entry
        listbox = self.allow_listbox if kind == "allow" else self.block_listbox
        key = f"monster_{kind}_names"
        name = entry.get().strip()
        if not name:
            return
        names = self.cfg.get(key, []) or []
        if name not in names:
            names.append(name)
            self.cfg[key] = names
            self._refresh_listbox(listbox, names)
        entry.delete(0, "end")

    def _del_name(self, kind):
        listbox = self.allow_listbox if kind == "allow" else self.block_listbox
        key = f"monster_{kind}_names"
        sel = listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        names = self.cfg.get(key, []) or []
        if 0 <= idx < len(names):
            names.pop(idx)
            self.cfg[key] = names
            self._refresh_listbox(listbox, names)

    def _clear_names(self, kind):
        listbox = self.allow_listbox if kind == "allow" else self.block_listbox
        key = f"monster_{kind}_names"
        self.cfg[key] = []
        self._refresh_listbox(listbox, [])

    # 物品名单（中文名称，通过 item_table 匹配 config_id）

    def _add_item_name(self, kind):
        entry = self.item_allow_entry if kind == "allow" else self.item_block_entry
        listbox = self.item_allow_listbox if kind == "allow" else self.item_block_listbox
        key = f"item_{kind}_names"
        name = entry.get().strip()
        if not name:
            return
        names = self.cfg.get(key, []) or []
        if name not in names:
            names.append(name)
            self.cfg[key] = names
            self._refresh_listbox(listbox, names)
        entry.delete(0, "end")

    def _del_item_name(self, kind):
        listbox = self.item_allow_listbox if kind == "allow" else self.item_block_listbox
        key = f"item_{kind}_names"
        sel = listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        names = self.cfg.get(key, []) or []
        if 0 <= idx < len(names):
            names.pop(idx)
            self.cfg[key] = names
            self._refresh_listbox(listbox, names)

    def _clear_item_names(self, kind):
        key = f"item_{kind}_names"
        listbox = self.item_allow_listbox if kind == "allow" else self.item_block_listbox
        self.cfg[key] = []
        self._refresh_listbox(listbox, [])

    def _is_suppressed_log(self, line: str) -> bool:
        prefixes = self.cfg.get("suppressed_log_prefixes", [])
        if not isinstance(prefixes, list):
            return False
        for prefix in prefixes:
            prefix = str(prefix or "").strip()
            if prefix and line.startswith(prefix):
                return True
        return False

    def _drain_logs(self):
        try:
            while True:
                line = self.log_q.get_nowait()
                self.log_text.insert("end", line + "\n")
                self.log_text.see("end")
        except queue.Empty:
            pass
        if self.combat:
            s = self.combat.stats
            self._stat_labels["怪物"].configure(text=str(s.get("mem_rows", 0)))
            self._stat_labels["攻击"].configure(text=str(s.get("attacks", 0)))
            self._stat_labels["击杀"].configure(text=str(s.get("kills", 0)))
            self._stat_labels["切换"].configure(text=str(s.get("switches", 0)))
            self._stat_labels["拾取"].configure(text=str(s.get("pickups", 0)))
            self.count_var.set(
                f"怪:{s.get('mem_rows', 0)} 攻:{s.get('attacks', 0)} "
                f"杀:{s.get('kills', 0)} 切:{s.get('switches', 0)} "
                f"目标:{int(s.get('current_target', 0) or 0):08X} 状态:{self.combat.state}"
            )
        self.root.after(100, self._drain_logs)

    def scan_window(self):
        self.cfg["window_keyword"] = self.keyword_var.get().strip() or "M2"
        if WINDOW_IMPORT_ERROR:
            self.log(f"[V2_UI] window scan unavailable: {WINDOW_IMPORT_ERROR}")
            return
        wins = list_windows(self.cfg["window_keyword"])
        self.log(f"[V2_UI] scan keyword={self.cfg['window_keyword']} count={len(wins)}")
        if not wins and self.cfg["window_keyword"]:
            all_wins = list_windows("")
            preview = " | ".join(f"{w.pid}:{w.title}" for w in all_wins[:12])
            self.log(f"[V2_UI] scan fallback all_visible={len(all_wins)} preview={preview}")
        if wins:
            self.win = wins[0]
            self.status_var.set(f"候选 hwnd={self.win.hwnd} pid={self.win.pid} {self.win.client_size} {self.win.title}")

    def lock_window(self):
        if not self.win:
            self.scan_window()
        if not self.win:
            self.status_var.set("没有找到 M2 窗口")
            return
        title = str(self.win.title or "")
        if int(self.win.pid) == os.getpid() or "runner v2" in title.lower():
            self.log(f"[V2_LOCK_BLOCKED] refused self/window pid={self.win.pid}")
            self.win = None
            self.status_var.set("拒绝锁定 RUNNER V2 自身窗口")
            return
        self.status_var.set(f"已锁定 hwnd={self.win.hwnd} pid={self.win.pid} {self.win.title}")
        self.log(f"[V2_LOCK] hwnd={self.win.hwnd} pid={self.win.pid} title={self.win.title}")

    def save(self):
        self.cfg["window_keyword"] = self.keyword_var.get().strip() or "M2"
        self.cfg["memory_object_tree_enabled"] = True
        self.cfg["pickup_max_dist_sq"] = int(self.pickup_dist_var.get().strip() or 250000)
        self.cfg["hp_threshold"] = int(self.hp_threshold_var.get().strip() or 150)
        self.cfg["mp_threshold"] = int(self.mp_threshold_var.get().strip() or 50)
        self.cfg["hp_potion_config_id"] = self.hp_potion_cfg_var.get().strip()
        self.cfg["mp_potion_config_id"] = self.mp_potion_cfg_var.get().strip()
        self.cfg["recall_hp_threshold"] = int(self.recall_hp_var.get().strip() or 20)
        self.cfg["recall_home_point"] = self.recall_point_var.get().strip()
        max_dist = int(self.max_dist_var.get().strip() or 200)
        self.cfg["max_attack_distance"] = max_dist
        self.cfg["target_max_world_distance"] = max_dist
        self.cfg["attack_interval_sec"] = float(self.attack_interval_var.get().strip() or 0.45)
        self.cfg["monster_allow_names"] = self._listbox_names(self.allow_listbox)
        self.cfg["monster_block_names"] = self._listbox_names(self.block_listbox)
        save_config(self.cfg)
        self.log(f"[V2_UI] saved {CONFIG_PATH}")

    def start(self):
        if self.worker and self.worker.is_alive():
            self.log("[V2_START] stopping previous run...")
            self.stop()
            if self.worker and self.worker.is_alive():
                self.log("[V2_START] old worker did not die, cannot restart")
                return
        self._reset_run_log()
        self.save()
        self.lock_window()
        if not self.win:
            return
        self.stop_event.clear()
        self.mem = None
        if self.cfg.get("memory_enabled", True):
            self.mem = ProcessMemory(self.cfg, self.log)
            if not self.mem.open(self.win.pid):
                self.mem = None
        self.log("[V2_BUILD] bus_v2 (radar + writer + core combat FSM)")
        self.bus = EventBus()
        self.bus.set_runner_state(RunnerState.STARTING, "start")
        self.writer = PipeWriter(self.mem, self.log)
        self.writer.start()
        if self.mem and self.win:
            from .core.session import session_from_config

            self.session = session_from_config(
                self.win.pid,
                self.cfg,
                hwnd=int(getattr(self.win, "hwnd", 0) or 0),
                title=str(getattr(self.win, "title", "") or ""),
                log_fn=self.log,
            )
            self.session.bind_memory(self.mem)
        if self.mem and self.cfg.get("dll_attack_enabled", True):
            if not self.mem.ensure_dll_ready(timeout_sec=float(self.cfg.get("dll_attach_timeout_sec", 12.0))):
                self.log("[V2_START] DLL pipe not ready")
                if bool(self.cfg.get("dll_block_start_if_not_ready", True)):
                    self.log("[V2_START] abort: dll_block_start_if_not_ready=true")
                    self.stop()
                    return
            elif self.mem.is_dll_pipe_ready():
                self.mem.flush_dll_config(self.writer)
        self.radar = MemoryRadar(self.cfg, self.mem, self.log, writer=self.writer)
        if bool(self.cfg.get("radar_background_enabled", True)):
            self.radar.start_background()
        self.combat = CoreCombatEngine(self.cfg, self.mem, self.log, writer=self.writer)
        self.combat.start()
        self.bus.set_runner_state(RunnerState.RUNNING, "combat_started")
        self.manager = ServiceManager(
            self.cfg,
            bus=self.bus,
            writer=self.writer,
            mem=self.mem,
            combat=self.combat,
            log=self.log,
            services=[],
        )
        self._supply_service = SupplyService(
            cfg_getter=lambda: self.cfg,
            mem=self.mem,
            win=self.win,
            combat=self.combat,
            bus=self.bus,
            writer=self.writer,
            log=self.log,
            pause_tokens=self.manager.pause_tokens,
        )
        self.manager.services = [
            QuizService(
                cfg=self.cfg,
                pause_tokens=self.manager.pause_tokens,
                bus=self.bus,
                mem=self.mem,
                writer=self.writer,
                log=self.log,
            ),
            PotionService(cfg_getter=lambda: self.cfg, mem=self.mem, writer=self.writer, log=self.log),
            PickupService(cfg=self.cfg, combat=self.combat, bus=self.bus, writer=self.writer, log=self.log),
            SkillService(),
            self._supply_service,
            CombatService(combat=self.combat, bus=self.bus, pause_tokens=self.manager.pause_tokens),
        ]
        self.supply = self._supply_service.manager
        self.manager.start()
        self.worker = threading.Thread(target=self._loop, name="RunnerV2Combat", daemon=True)
        self.worker.start()

    def _reset_run_log(self):
        self.logger = build_logger(ROOT, truncate=True)
        while True:
            try:
                self.log_q.get_nowait()
            except queue.Empty:
                break
        try:
            self.log_text.delete("1.0", "end")
        except Exception as exc:
            log_exception(self.log, "[V2_UI] clear log_text", exc)
        self.log("[V2_UI] cleared log for new combat run")

    def stop(self):
        self.stop_event.set()
        if self.bus:
            self.bus.set_runner_state(RunnerState.STOPPING, "user_stop")
        if self.radar and hasattr(self.radar, "stop_background"):
            self.radar.stop_background()
        if self.combat:
            self.combat.stop()
        if self.worker:
            self.worker.join(timeout=3.0)
            if self.worker.is_alive():
                self.log("[V2_STOP] worker join timeout (daemon will exit with process)")
            self.worker = None
        if self.writer:
            self.writer.stop()
            self.writer = None
        if getattr(self, "manager", None):
            try:
                self.manager.stop()
            except Exception:
                pass
            self.manager = None
        self._supply_service = None
        self.supply = None
        self.radar = None
        self.combat = None
        if self.bus:
            self.bus.set_runner_state(RunnerState.STOPPED, "stopped")
        self.bus = None
        if self.mem:
            try:
                self.mem.close()
            except Exception as exc:
                log_exception(self.log, "[V2_UI] mem.close", exc)
            self.mem = None

    def _loop(self):
        from .runner_loop import BusRunnerLoop

        if not self.bus or not self.radar or not self.writer or not self.combat:
            self.log("[V2_ERROR] bus_v2 not initialized")
            return
        bus_loop = BusRunnerLoop(
            self.cfg,
            self.bus,
            self.radar,
            self.combat,
            self.writer,
            self.mem,
            self.log,
            manager=self.manager,
            stop_event=self.stop_event,
        )
        tick = float(self.cfg.get("combat_tick_sec", 0.08))

        while not self.stop_event.is_set():
            try:
                bus_loop.run_once()
            except Exception as exc:
                log_exception(self.log, "[V2_ERROR] loop", exc)
            end = time.time() + tick
            while time.time() < end and not self.stop_event.is_set():
                time.sleep(min(0.02, max(0.001, end - time.time())))

    def supply_active(self) -> bool:
        """返回补给状态机是否正在运行"""
        if self._supply_service:
            return self._supply_service.is_active()
        return bool(self.supply and self.supply.state.state != "IDLE")

    def run(self):
        self.root.mainloop()


def main():
    RunnerV2App().run()
