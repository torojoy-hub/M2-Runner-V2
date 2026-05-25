"""
item_table.py — ITEM_ID_TABLE.csv 加载和查询
提供 config_id ↔ name 双向映射（支持繁简匹配）
"""
from __future__ import annotations

import csv
import os
import threading
from typing import Dict, List

_CFG_TO_NAME: Dict[int, str] = {}
_NAME_TO_CFG: Dict[str, list[int]] = {}
_LOADED = False
_LOAD_ERROR: str = ""
_LOCK = threading.Lock()

_TABLE_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "ITEM_ID_TABLE.csv"))

# ============================================================
#  繁简转换表（游戏数据用繁体，用户输入简体）
# ============================================================
_S2T_MAP = {
    '红':'紅', '药':'藥', '丸':'丸', '蓝':'藍', '香':'香',
    '铁':'鐵', '箭':'箭', '木':'木', '火':'火', '枪':'槍', '弹':'彈',
    '制':'製', '弩':'弩', '质':'質', '巨':'巨', '炮':'砲',
    '神':'神', '仙':'仙', '水':'水', '太':'太', '阳':'陽', '能':'能',
    '电':'電', '池':'池', '回':'回', '归':'歸', '大':'大', '梁':'梁',
    '卷':'捲', '轴':'軸', '头':'頭', '巾':'巾', '男':'男', '用':'用',
    '圣':'聖', '者':'者', '冠':'冠', '靛':'靛', '青':'青', '苍':'蒼',
    '羽':'羽', '盼':'盼', '湖':'湖', '绿':'綠', '鑲':'鑲', '珠':'珠',
    '带':'帶', '黄':'黃', '綢':'綢', '饰':'飾', '紫':'紫',
    '烈':'烈', '风':'風', '轻':'輕', '飞':'飛', '机':'機', '甲':'甲',
    '体':'體', '剑':'劍', '弓':'弓', '刀':'刀', '杖':'杖',
    '装':'裝', '备':'備', '链':'鍊', '练':'練', '矿':'礦',
    '击':'擊', '动':'動', '关':'關', '门':'門', '盐':'鹽',
    '饼':'餅', '干':'乾', '龟':'龜', '斗':'鬥', '验':'驗',
    '经':'經', '龙':'龍', '国':'國',
}


def s2t(text: str) -> str:
    """简体 → 繁体（逐字映射）"""
    return ''.join(_S2T_MAP.get(c, c) for c in text)


def _load_table() -> bool:
    global _LOADED, _CFG_TO_NAME, _NAME_TO_CFG, _LOAD_ERROR
    if not os.path.exists(_TABLE_PATH):
        _LOAD_ERROR = f"missing: {_TABLE_PATH}"
        _CFG_TO_NAME = {}
        _NAME_TO_CFG = {}
        return False
    cfg_to_name: Dict[int, str] = {}
    name_to_cfg: Dict[str, list[int]] = {}
    try:
        with open(_TABLE_PATH, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                dec_str = row.get('dec', '').strip()
                name = row.get('name', '').strip()
                if not dec_str or not name:
                    continue
                try:
                    cfg_id = int(dec_str)
                except ValueError:
                    continue
                cfg_to_name[cfg_id] = name
                for key in {name.lower(), s2t(name).lower()}:
                    if key not in name_to_cfg:
                        name_to_cfg[key] = []
                    name_to_cfg[key].append(cfg_id)
    except Exception as exc:
        from .log_util import log_exception_module

        log_exception_module("[V2_ITEM] load_csv", exc, key="item_csv")
        _LOAD_ERROR = str(exc)
        return False
    _CFG_TO_NAME = cfg_to_name
    _NAME_TO_CFG = name_to_cfg
    _LOAD_ERROR = ""
    return bool(_CFG_TO_NAME)


_WARNED_LOAD_FAIL = False


def _ensure_loaded() -> None:
    global _LOADED, _WARNED_LOAD_FAIL
    if _LOADED:
        return
    with _LOCK:
        if _LOADED:
            return
        ok = _load_table()
        if ok:
            _LOADED = True
            _WARNED_LOAD_FAIL = False
        else:
            if not _WARNED_LOAD_FAIL and _LOAD_ERROR:
                _WARNED_LOAD_FAIL = True
                print(f"[V2_ITEM_TABLE] load failed (will retry): {_LOAD_ERROR}")


def reload_item_table() -> bool:
    """强制重载（文件修复后可调用）。"""
    global _LOADED
    with _LOCK:
        _LOADED = False
    _ensure_loaded()
    return bool(_CFG_TO_NAME)


def config_id_to_name(cfg_id: int) -> str | None:
    """config_id → 物品中文名（繁体，数据表原始格式）"""
    _ensure_loaded()
    with _LOCK:
        return _CFG_TO_NAME.get(cfg_id)


def name_to_config_ids(name: str) -> list[int]:
    """物品中文名 → 所有匹配的 config_id（支持繁简体输入）"""
    _ensure_loaded()
    key = name.strip().lower()
    with _LOCK:
        hits = _NAME_TO_CFG.get(key) or _NAME_TO_CFG.get(s2t(name).strip().lower(), [])
    return list(hits)


def match_blocked(cfg_id: int, block_names: list[str]) -> bool:
    """检查 config_id 是否在黑名单中（支持繁简体）"""
    if not block_names:
        return False
    name = config_id_to_name(cfg_id)
    if not name:
        return False
    name_key = name.lower()
    for bn in block_names:
        bn = bn.strip()
        if not bn:
            continue
        bn_key = s2t(bn).lower()
        if bn_key == name_key:
            return True
    return False


def is_allowed(cfg_id: int, allow_names: list[str]) -> bool:
    """白名单检查（支持繁简体）"""
    if not allow_names:
        return True
    name = config_id_to_name(cfg_id)
    if not name:
        return False
    name_key = name.lower()
    for an in allow_names:
        an = an.strip()
        if not an:
            continue
        an_key = s2t(an).lower()
        if an_key == name_key:
            return True
    return False
