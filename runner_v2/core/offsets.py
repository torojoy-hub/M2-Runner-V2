# -*- coding: utf-8 -*-
"""
Confirmed memory constants for M2 Runner V2 rebuild.

Source of truth (only):
  - MEMORY_REBUILD_PACK/AUTO_REVERSE_REPORT_20260524.md
  - MEMORY_REBUILD_PACK/docs/MEMORY_BASELINE_REBUILD.md
  - AI_WORKFLOW.md §3

No runtime logic in this module.
"""

from __future__ import annotations

GAME_MODULE = "game_m2.exe"

# Remote-injected shellcode blobs assume default PE base (ASLR may differ).
DEFAULT_GAME_IMAGE_BASE = 0x00400000


class StaticRVA:
    """Module-base-relative static slots."""

    STAGE = 0x00E3DEB4
    CLIENT_PTR_SLOT = 0x00E438DC
    TRADE_SESSION_HANDLE = 0x00E429FC
    PLAYER_WORLD_X_FALLBACK = 0x00DED268
    PLAYER_WORLD_Y_FALLBACK = 0x00DED26C


class StageChild:
    """DWORD offsets from resolved stage pointer."""

    ACTION = 0x38
    PLAYER_SYSTEM = 0x3C
    MONSTER_SYSTEM = 0x44
    ITEM_SYSTEM = 0x48
    SKILL_SYSTEM = 0x68
    TRADE_SYSTEM = 0x6C
    PATHFIND = 0xD0


class PlayerLayout:
    """Offsets from player_system / player_obj."""

    PLAYER_OBJ_FROM_SYSTEM = 0x10A4
    MODE = 0x320
    HP_MODE0 = 0x1838
    MP_MODE0 = 0x1868
    HP_MODE_ALT = 0x1AD8
    MP_MODE_ALT = 0x1B08
    CLIENT_PLAYER_ID = 0xA4
    CURRENT_TARGET_FROM_ACTION = 0x534
    # Actor unit block (CONTRACT_BOARD READY_RT): same world space as monster obj+0x2F08.
    ACTOR_UNIT = 0x10D88
    UNIT_WORLD_X = 0x50
    UNIT_WORLD_Y = 0x54
    UNIT_WORLD_Z = 0x58
    # Direct world floats on player_obj (try first — mirrors MonsterObject layout).
    WORLD_X = 0x2F08
    WORLD_Y = 0x2F0C
    WORLD_Z = 0x2F10


class MonsterTree:
    MONSTER_MAP_FROM_SYSTEM = 0x94
    MAP_HEAD = 0x18
    MAP_COUNT = 0x1C
    NODE_LEFT = 0x00
    NODE_RIGHT = 0x08
    NODE_ID = 0x0C
    NODE_OBJ = 0x10
    NODE_IS_NIL = 0x15
    ROOT_FROM_HEAD = 0x04


class MonsterObject:
    HP = 0x564
    MAX_HP = 0x940
    LEVEL = 0xA00
    NAME_PTR = 0x18C
    MODEL_PTR = 0x1C8
    WORLD_X = 0x2F08
    WORLD_Y = 0x2F0C
    WORLD_Z = 0x2F10

    # Signature-scan fallback only — do not use on RPM tree path.
    MARKER_00 = 0x00
    TYPE_10 = 0x10
    MARKER_28 = 0x28
    VALUE_ALIVE_00 = 0x00FF050C
    VALUE_DEAD_00 = 0x00FB8F90
    VALUE_ALIVE_28 = 0x00FF047C
    VALUE_DEAD_28 = 0x00FA9D54
    VALUE_TYPE_10 = 0x40A00000


class InventoryLayout:
    """Backpack vector under item_system."""

    VEC_FROM_ITEM_SYSTEM = 0xA4
    VEC_BEGIN = 0x0C
    VEC_USED = 0x10
    VEC_CAPACITY = 0x14
    SLOT_STRIDE = 0xA8
    SLOT_INSTANCE_ID = 0x04
    SLOT_CONFIG_ID = 0x08
    SLOT_COUNT = 0x12


class ItemFilterIds:
    """config_id for scan/filter only — never pass to use-item calls."""

    RED_POTION = 0x4EBE  # 20158
    BLUE_POTION = 0x4EC2  # 20162


class QuizCall:
    """Quiz question builder — hook target absolute 0x007498F0 @ default base."""

    CAPTURE_RVA = 0x003498F0


class PathfindProbe:
    """Inline scene fingerprint offsets from pathfind object (detect_scene dev tool)."""

    INLINE_CANDIDATES = (0x0A4, 0x0F4, 0x194, 0x504, 0x508)
    PRIMARY_SCENE_FINGERPRINT = 0x0A4


class AttackCall:
    """
    Primary attack contract (AUTO_REVERSE_REPORT §3).

    addr:     game_m2.exe + CORE_RVA  -> 0x006538B0
    call:     thiscall
    ecx:      action = [stage + StageChild.ACTION]
    args:     target_id, skill_id_or_0, flag
    proof:    monster HP decreases (current_target alone is NOT proof)
    """

    CORE_RVA = 0x002538B0

    # 0x00692F50 — thiscall wrapper; internally calls CORE. Do NOT use as
    # stdcall(target_id, skill_id, flag). Kept for DLL legacy mode labels only.
    WRAPPER_RVA_LEGACY = 0x00292F50

    CONVENTION = "thiscall"
    ECX_REGISTER = "action"
    ARG_NAMES = ("target_id", "skill_id", "flag")


class RouteCall:
    """
    Walk / pathfind — TCtCreature::SetPathfindDest (R-014B).

    IDA: sub_672420 @ VA 0x00672420 (base 0x00400000) -> RVA 0x00272420 (thiscall).
    Ground click (sub_701140): ECX = player_obj + ACTOR_UNIT, mode=0, aux=0.
    """

    SET_PATHFIND_DEST_RVA = 0x00272420
    MODE_CLICK_GROUND = 0
    MODE_INIT_PATHFIND = 1
    CONVENTION = "thiscall"
    ECX_ACTOR_UNIT = "player_obj + PlayerLayout.ACTOR_UNIT (+0x10D88)"


class GroundPickupCall:
    """
    Ground pickup — ItemSystem_TakeGroundItem (MEMORY_MAP / CE).

    NOT the same as UseItemCall.INSTANCE_LOOKUP_RVA (0x00A20920 potion/use-item).
    """

    TAKE_GROUND_ITEM_RVA = 0x006219F0
    PICKUP_SEND_RVA = 0x00621ED0


class UseItemCall:
    """
    Use-item contract (AUTO_REVERSE_REPORT §4).

    instance_id is the lookup key in backpack iteration.
    config_id is filter-only (see ItemFilterIds).

    0x00A20920 — requires valid ECX; pending full ECX owner in rebuild.
    Prefer DLL pipe in-process path until ECX is documented.
    """

    INSTANCE_LOOKUP_RVA = 0x00A20920  # pending: ECX precondition
    CONVENTION = "thiscall"
    LOOKUP_KEY = "instance_id"
    FILTER_KEY = "config_id"
    PROOF = "HP/MP rises and slot count decreases"


class TradeCall:
    """
    NPC trade (AUTO_REVERSE_REPORT §5).

    precondition: DWORD[game_m2.exe + StaticRVA.TRADE_SESSION_HANDLE] != 0
    ecx: trade = [stage + StageChild.TRADE_SYSTEM]
    """

    SELL_RVA = 0x00878D60  # absolute 0x00C78D60 @ base 0x00400000
    BUY_RVA = 0x00878B00
    CONVENTION = "thiscall"
    ECX_REGISTER = "trade"
    SELL_ARGS = ("item_addr", "count")
    BUY_ARGS = ("shop_item_no_or_idx", "count")
    PROOF_SELL = "item count decreases or slot cleared"
    PROOF_BUY = "item count increases"


def hex_rva(rva: int) -> str:
    return f"{int(rva):08X}"


def image_abs(rva: int, base: int | None = None) -> int:
    """Default PE image base + module RVA → absolute VA (dev tools / shellcode)."""
    return int(base if base is not None else DEFAULT_GAME_IMAGE_BASE) + int(rva)


def legacy_offset_dict() -> dict[str, int]:
    """ProcessMemory._offset() keys — derived from this module (single source)."""
    return {
        "stage_static": StaticRVA.STAGE,
        "client_static": StaticRVA.CLIENT_PTR_SLOT,
        "trade_handle_static": StaticRVA.TRADE_SESSION_HANDLE,
        "stage_player_system": StageChild.PLAYER_SYSTEM,
        "stage_action_system": StageChild.ACTION,
        "stage_item_system": StageChild.ITEM_SYSTEM,
        "stage_trade_system": StageChild.TRADE_SYSTEM,
        "player_obj": PlayerLayout.PLAYER_OBJ_FROM_SYSTEM,
        "player_mode": PlayerLayout.MODE,
        "player_hp": PlayerLayout.HP_MODE0,
        "player_mp": PlayerLayout.MP_MODE0,
        "player_hp_alt": PlayerLayout.HP_MODE_ALT,
        "player_mp_alt": PlayerLayout.MP_MODE_ALT,
        "inventory_vec": InventoryLayout.VEC_FROM_ITEM_SYSTEM,
        "inventory_begin": InventoryLayout.VEC_BEGIN,
        "inventory_used": InventoryLayout.VEC_USED,
        "inventory_stride": InventoryLayout.SLOT_STRIDE,
        "item_instance_id": InventoryLayout.SLOT_INSTANCE_ID,
        "item_config_id": InventoryLayout.SLOT_CONFIG_ID,
        "item_count": InventoryLayout.SLOT_COUNT,
        "trade_sell_func": TradeCall.SELL_RVA,
    }
