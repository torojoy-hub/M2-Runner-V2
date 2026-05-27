# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

from .core.offsets import (
    AttackCall,
    MonsterObject,
    MonsterTree,
    PlayerLayout,
    StaticRVA,
    StageChild,
    hex_rva,
)


ROOT = Path(__file__).resolve().parents[1]
V1_ROOT = ROOT.parent
CONFIG_PATH = ROOT / "configs" / "runner_v2_config.json"

# Memory/DLL contract: single production DLL (must match configs/runner_v2_config.json).
PRODUCTION_DLL_REL_PATH = "m2_attack_dll/m2_attack_dll2.dll"

_FORBIDDEN_DLL_PATH_FRAGMENTS = (
    "m2_attack_dll3",
    "m2_attack_dll4",
    "m2_attack_dll5",
    "m2_attack_dll6",
    "m2_attack_dll_v2",
    "m2_attack_dll.dll",
    "_tmp",
    ".tmp",
    "direct_legacy",
)


DEFAULT_CONFIG = {
    "window_keyword": "M2",
    "combat_tick_sec": 0.15,
    "combat_attack_pipe_timeout_sec": 2.5,
    "bus_v2_block_legacy_pipe_attack": True,
    "dll_block_start_if_not_ready": True,
    "dialog_keyboard_submit_enabled": False,
    "dialog_keyboard_fallback_on_pipe_fail": True,
    "radar_hz": 10.0,
    "radar_background_enabled": True,
    "radar_background_hz": 15.0,
    "radar_background_hz_idle": 5.0,
    "radar_monster_scan_sec": 0.2,
    "radar_monster_scan_sec_combat": 0.08,
    "radar_player_scan_sec": 0.12,
    "radar_dialog_scan_sec": 2.0,
    "radar_use_rpm_tree_only": True,
    "memory_prefer_rpm_tree": True,
    "memory_pipe_scan_monsters_enabled": False,
    "memory_pipe_scan_every_sec": 5.0,
    "pipe_scan_monsters_timeout_ms": 2000,
    "suppressed_log_prefixes": [
        "[V2_TARGET]",
        "[V2_ATTACK]",
    ],
    # ── 纯内存模式：Bus V2 + DLL 管道 ──
    "memory_enabled": True,
    "dll_attack_enabled": True,
    # Mainline attack: timer_wrapper_0522 -> M2_CMD_ATTACK -> TimerProc wrapper 0x292F50.
    # Direct pipe-thread attack is deprecated and must not be used by Python runtime.
    "external_attack_enabled": False,
    "remote_attack_enabled": False,
    "remote_attack_danger_ack": False,
    # ── 自动吃药 ──
    "auto_potion_enabled": True,
    "auto_potion_check_interval_sec": 1.5,
    "auto_potion_use_cooldown_sec": 2.0,
    "auto_potion_status_log_sec": 10.0,
    "auto_potion_verify_delay_sec": 0.5,
    "auto_potion_use_action_first": False,
    "hp_potion_config_ids": [20158, 20159, 20157],
    # ── 答题 ──
    "dialog_p0_enabled": True,
    "dialog_p0_pause_on_detect": True,
    "dialog_p0_log_interval_sec": 1.5,
    "dialog_auto_answer_enabled": True,
    "dialog_post_submit_clear_sec": 1.2,
    "dialog_answer_cooldown_sec": 2.0,
    "dialog_math_roi": [0, 570, 360, 675],
    "dialog_input_point": None,
    "dialog_ok_point": None,
    "dialog_send_enter": True,
    "dialog_clear_input_before_answer": True,
    "dialog_clear_backspaces": 32,
    "dialog_numeric_use_keypress": True,
    "dialog_numeric_key_interval_sec": 0.05,
    "dialog_ocr_log_raw": False,
    "question_class_names": ["Question", "question", "QuestionDialog", "question_dialog", "答题", "题目"],
    "question_confirm_class_names": ["Question confirm", "question_confirm", "QuestionConfirm", "答题确认", "question confirm"],
    "monster_class_names": ["monster", "dblnr"],
    "battle_class_names": ["in_battle", "In battle", "inbattle", "battle"],
    "death_class_names": ["Monster death", "Monster Death", "monster death", "monster_death", "death", "Death", "MonsterDeath"],
    "item_class_names": ["Item1", "item1", "Item"],
    # ── 内存偏移 ──
    "memory_object_tree_enabled": True,
    "game_module": "game_m2.exe",
    "stage_static_offset": hex_rva(StaticRVA.STAGE),
    "client_static_offset": hex_rva(StaticRVA.CLIENT_PTR_SLOT),
    "client_player_id_offset": "A4",
    "stage_action_mgr_offset": f"{StageChild.ACTION:X}",
    "stage_monster_system_offset": f"{StageChild.MONSTER_SYSTEM:X}",
    "action_current_target_offset": f"{PlayerLayout.CURRENT_TARGET_FROM_ACTION:X}",
    "attack_function_offset": hex_rva(AttackCall.CORE_RVA),
    "attack_call_timeout_ms": 1200,
    "memory_tree_scan_interval_sec": 0.08,
    "memory_tree_log_interval_sec": 1.0,
    "memory_tree_fail_log_interval_sec": 1.5,
    "memory_tree_fallback_full_scan_enabled": False,
    "memory_full_scan_on_pipe_fail": False,
    "memory_use_cached_rows_on_pipe_fail_sec": 8.0,
    "memory_player_max_jump_dist": 1200.0,
    "memory_player_log_interval_sec": 2.0,
    "memory_lost_confirm_sec": 0.25,
    "memory_death_confirm_sec": 0.45,
    "memory_missing_confirm_sec": 0.55,
    "memory_battle_hold_max_sec": 18.0,
    "memory_battle_hold_distance": 700.0,
    "memory_nearer_switch_enabled": True,
    "memory_nearer_switch_min_lock_sec": 0.8,
    "memory_nearer_switch_keep_current_dist": 70.0,
    "memory_nearer_switch_urgent_dist": 80.0,
    "memory_nearer_switch_only_when_current_over": 160.0,
    "memory_nearer_switch_margin": 120.0,
    "memory_nearer_switch_ratio": 0.55,
    "memory_single_click_until_death": True,
    "combat_rest_every_kills": 6,
    "combat_rest_seconds": 3.0,
    "memory_reattack_interval_sec": 0.45,
    "memory_retarget_current_mismatch_confirm_sec": 1.25,
    "attack_max_calls_per_target": 999,
    "memory_attack_retry_no_damage_sec": 10.0,
    "memory_attack_retry_no_damage_max": 1,
    "attack_no_damage_blacklist_sec": 8.0,
    "dll_attack_use_settimer": False,
    "auto_pickup_enabled": False,
    "pickup_trigger_mode": "on_monster_death",
    "pickup_death_radius": 100.0,
    "pickup_drop_delay_sec": 0.5,
    "pickup_event_ttl_sec": 5.0,
    "pickup_max_items_per_death": 5,
    "pickup_global_scan_enabled": False,
    "pickup_scan_interval_sec": 2.5,
    "pickup_max_attempts": 3,
    "pickup_fail_blacklist_sec": 600.0,
    "pickup_verify_delay_sec": 0.25,
    "pickup_inventory_capacity": 256,
    "pickup_min_free_slots": 6,
    "attack_rate_window_sec": 60.0,
    "attack_max_remote_calls_per_window": 12,
    "attack_max_remote_calls_per_run": 45,
    "attack_fail_blacklist_sec": 1.2,
    # ── 怪物树偏移 ──
    "monster_map_offset": f"{MonsterTree.MONSTER_MAP_FROM_SYSTEM:X}",
    "monster_map_head_offset": f"{MonsterTree.MAP_HEAD:X}",
    "monster_map_count_offset": f"{MonsterTree.MAP_COUNT:X}",
    "monster_node_left_offset": f"{MonsterTree.NODE_LEFT:X}",
    "monster_node_right_offset": f"{MonsterTree.NODE_RIGHT:X}",
    "monster_node_id_offset": f"{MonsterTree.NODE_ID:X}",
    "monster_node_obj_offset": f"{MonsterTree.NODE_OBJ:X}",
    "monster_node_is_nil_offset": f"{MonsterTree.NODE_IS_NIL:X}",
    "monster_tree_max_nodes": 512,
    "monster_hp_offset": f"{MonsterObject.HP:X}",
    "monster_max_hp_offset": f"{MonsterObject.MAX_HP:X}",
    "monster_level_offset": f"{MonsterObject.LEVEL:X}",
    "monster_name_ptr_offset": f"{MonsterObject.NAME_PTR:X}",
    "monster_model_ptr_offset": f"{MonsterObject.MODEL_PTR:X}",
    "monster_world_x_offset": f"{MonsterObject.WORLD_X:X}",
    "monster_world_y_offset": f"{MonsterObject.WORLD_Y:X}",
    "monster_world_z_offset": f"{MonsterObject.WORLD_Z:X}",
    "monster_name_max_len": 96,
    "monster_name_encoding": "big5",
    "monster_model_max_len": 96,
    "target_max_world_distance": 1200.0,
    "max_attack_distance": 1200,
    "target_use_priority_tiers": True,
    "target_tier_p0_max_dist": 1200,
    "target_tier_p1_aggressive_dist": 300,
    "target_tier_p2_dist": 400,
    "target_tier_p3_dist": 800,
    "target_tier_p4_dist": 1200,
    "monster_aggressive_table_csv": "MONSTER_MAP_AGGRESSIVE_TABLE.csv",
    "combat_hp_stall_enabled": False,
    "combat_hp_stall_switch_dist": 200,
    "combat_hp_stall_switch_sec": 8.0,
    "combat_hp_stall_min_attacks": 2,
    "combat_kill_stale_hp_sec": 1.5,
    "combat_kill_stale_min_attacks": 2,
    "combat_kill_blacklist_sec": 3.0,
    "memory_player_prefer_rpm": True,
    "combat_m2_auto_attack_mode": True,
    "combat_post_kill_delay_sec": 0.55,
    "combat_m2_dead_confirm_sec": 0.6,
    "combat_m2_max_wait_death_sec": 8.0,
    "combat_m2_stale_hp_sec": 4.0,
    "combat_max_attacks_per_target": 1,
    "combat_approach_enabled": False,
    "combat_attack_range": 120.0,
    "combat_move_interval_sec": 0.8,
    "combat_write_target_before_attack": True,
    "pickup_only_when_idle": True,
    "pickup_pipe_timeout_sec": 3.0,
    "combat_death_confirm_sec": 0.0,
    "combat_missing_confirm_sec": 0.0,
    "combat_preempt_higher_tier": True,
    "combat_stall_blacklist_sec": 8.0,
    "target_prefer_nearest": True,
    "target_strict_max_distance": True,
    # ── DLL 攻击管道 ──
    "dll_attack_path": PRODUCTION_DLL_REL_PATH,
    "dll_attack_auto_inject": True,
    "dll_attack_mode": 0,
    "dll_attack_rate_min_interval_ms": 280,
    "dll_attack_rate_max_per_minute": 240,
    "dll_attack_pipe_timeout_ms": 2000,
    "dll_connect_timeout_sec": 12.0,
    "dll_attach_timeout_sec": 2.5,
    # ── 鼠标点击 ──
    "focus_before_click": False,
    "click_twice": False,
    # ── 内存扫描 ──
    "memory_scan_start": "00000000",
    "memory_scan_end": "40000000",
    "memory_max_scan_mb": 96,
    "memory_full_scan_interval_sec": 120.0,
    "supply_check_interval_sec": 20.0,
    "supply_log_interval_sec": 25.0,
    "memory_refresh_interval_sec": 0.20,
    "navigation_move_pipe_timeout_sec": 0.8,
    "memory_max_results": 96,
    "monster_alive_00": MonsterObject.VALUE_ALIVE_00,
    "monster_dead_00": MonsterObject.VALUE_DEAD_00,
    "monster_alive_28": MonsterObject.VALUE_ALIVE_28,
    "monster_dead_28": MonsterObject.VALUE_DEAD_28,
    "monster_type_10": MonsterObject.VALUE_TYPE_10,
    "monster_x_offset": "B0",
    "monster_y_offset": "B4",
    "monster_z_offset": "B8",
    # ── 补给 / 自动回城 ──
    "supply_enabled": False,
    "supply_hp_item_id": 20158,
    "supply_mp_item_id": 20162,
    "supply_hp_shop_item_no": 10,
    "supply_mp_shop_item_no": 12,
    "supply_buy_count": 50,
    "supply_buy_enabled": True,
    "supply_return_scroll_id": 21481,
    "supply_hp_threshold": 5,
    "supply_mp_threshold": 5,
    "supply_backpack_full_pct": 85,
    "supply_buy_hp_count": 50,
    "supply_buy_mp_count": 50,
    "supply_buy_scroll_count": 2,
    "supply_sell_enabled": True,
    "supply_npc_scene_id": 28,
    "supply_npc_local_idx": 30,
    "supply_npc_x": 4129.45,
    "supply_npc_y": 1105.18,
    "supply_npc_z": 65.95,
    "supply_farm_scene_id": 17,
    "supply_farm_x": 0.0,
    "supply_farm_y": 0.0,
    "supply_farm_z": 0.0,
    "supply_cooldown_sec": 120,
    "supply_pause_combat": True,
    "supply_max_duration_sec": 300.0,
    "supply_inventory_prefer_pipe": True,
    "supply_inventory_rpm_fallback": False,
    # ── 玩家坐标链 ──
    "player_static_coord_pairs": [
        {
            "name": "static_ded268",
            "module": "game_m2.exe",
            "x_offset": "00DED268",
            "y_offset": "00DED26C",
        },
    ],
    "player_coord_chains": [
        {
            "name": "main_default",
            "module": "game_m2.exe",
            "base_offset": "00E3DEB4",
            "offsets": ["88", "154", "1C", "64", "CC"],
            "pointer_size": 4,
            "x_offset": "0",
            "y_offset": "4",
        },
        {
            "name": "alt_e438d8",
            "module": "game_m2.exe",
            "base_offset": "00E438D8",
            "offsets": ["88", "154", "1C", "64", "CC"],
            "pointer_size": 4,
            "x_offset": "0",
            "y_offset": "4",
        },
    ],
}


# Canonical keys only; legacy names are migrated on load and stripped on save.
_CONFIG_LEGACY_ALIASES = {
    "dll_attack_offset": "attack_function_offset",
    "memory_player_max_jump": "memory_player_max_jump_dist",
}


def _normalize_config_aliases(cfg: dict) -> dict:
    """Merge legacy / duplicate semantic keys into canonical names."""
    for legacy, canonical in _CONFIG_LEGACY_ALIASES.items():
        leg_val = cfg.get(legacy)
        if leg_val is None:
            continue
        if cfg.get(canonical) is None:
            cfg[canonical] = leg_val
        cfg.pop(legacy, None)
    if cfg.get("memory_use_stale_rows_on_scan_fail_sec") and not cfg.get(
        "memory_use_cached_rows_on_pipe_fail_sec"
    ):
        cfg["memory_use_cached_rows_on_pipe_fail_sec"] = cfg["memory_use_stale_rows_on_scan_fail_sec"]
    if cfg.get("dll_connect_timeout_sec") and not cfg.get("dll_attach_timeout_sec"):
        cfg["dll_attach_timeout_sec"] = cfg["dll_connect_timeout_sec"]
    if cfg.get("combat_death_confirm_sec") and not cfg.get("memory_death_confirm_sec"):
        cfg["memory_death_confirm_sec"] = cfg["combat_death_confirm_sec"]
    if cfg.get("combat_missing_confirm_sec") and not cfg.get("memory_missing_confirm_sec"):
        cfg["memory_missing_confirm_sec"] = cfg["combat_missing_confirm_sec"]
    if cfg.get("supply_buy_hp_count") and not cfg.get("supply_buy_count"):
        cfg["supply_buy_count"] = cfg["supply_buy_hp_count"]
    if cfg.get("pipe_gateway_attack_timeout_sec") and not cfg.get("combat_attack_pipe_timeout_sec"):
        cfg["combat_attack_pipe_timeout_sec"] = float(cfg["pipe_gateway_attack_timeout_sec"])
    if cfg.get("combat_attack_pipe_timeout_sec") and not cfg.get("dll_attack_pipe_timeout_ms"):
        try:
            cfg["dll_attack_pipe_timeout_ms"] = int(float(cfg["combat_attack_pipe_timeout_sec"]) * 1000)
        except (TypeError, ValueError):
            pass
    if not cfg.get("supply_buy_count"):
        cfg["supply_buy_count"] = cfg.get("supply_buy_hp_count") or cfg.get("supply_buy_mp_count") or 50
    return cfg


def normalize_config_aliases(cfg: dict) -> dict:
    return _normalize_config_aliases(cfg)


def resolve_path(value: str) -> Path:
    p = Path(value)
    if p.is_absolute():
        return p
    return (ROOT / p).resolve()


def audit_production_dll_path(cfg: dict | None = None) -> list[str]:
    """Return errors if dll_attack_path is not the single production DLL."""
    cfg = cfg if cfg is not None else load_config()
    raw = str(cfg.get("dll_attack_path", "") or "").strip().replace("\\", "/")
    errors: list[str] = []
    if not raw:
        return ["dll_attack_path is empty"]
    if raw != PRODUCTION_DLL_REL_PATH:
        errors.append(f"dll_attack_path must be {PRODUCTION_DLL_REL_PATH!r}, got {raw!r}")
    low = raw.lower()
    for frag in _FORBIDDEN_DLL_PATH_FRAGMENTS:
        if frag in low:
            errors.append(f"dll_attack_path contains forbidden fragment {frag!r}")
    return errors


def load_config(log=None) -> dict:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        save_config(DEFAULT_CONFIG)
        return dict(DEFAULT_CONFIG)
    data = {}
    try:
        raw = CONFIG_PATH.read_text(encoding="utf-8")
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        msg = f"[V2_CONFIG] invalid JSON in {CONFIG_PATH}: {exc} (using defaults)"
        if log:
            log(msg)
        else:
            print(msg)
    except OSError as exc:
        msg = f"[V2_CONFIG] cannot read {CONFIG_PATH}: {exc}"
        if log:
            log(msg)
        else:
            print(msg)
    cfg = dict(DEFAULT_CONFIG)
    if isinstance(data, dict):
        cfg.update(data)
    return normalize_config_aliases(cfg)


_OBSOLETE_CONFIG_KEYS = (
    "combat_attack_via_writer",
    "potion_via_writer",
    "core_combat_live_monster_scan",
    "core_combat_use_radar_monsters",
    "pickup_via_writer",
    "pipe_gateway_attack_timeout_sec",
    "bus_architecture_enabled",
    "core_combat_enabled",
    "memory_internal_combat_enabled",
    *tuple(_CONFIG_LEGACY_ALIASES.keys()),
)


def save_config(cfg: dict) -> None:
    cfg = normalize_config_aliases(dict(cfg))
    for key in _OBSOLETE_CONFIG_KEYS:
        cfg.pop(key, None)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def ensure_import_root() -> None:
    root = str(V1_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
