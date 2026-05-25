# -*- coding: utf-8 -*-
"""
m2_memory_scanner.py - 游戏内存扫描工具

使用 libmem 扫描游戏进程内存，探索物品系统结构、寻找拾取函数。
需要游戏正在运行。

用法:
    python m2_memory_scanner.py
"""

import sys
import struct
import time

try:
    import libmem
    from libmem import (
        find_process, find_module_ex,
        read_memory_ex, write_memory_ex,
        sig_scan_ex, deep_pointer_ex,
    )
except ImportError as e:
    print(f"[ERROR] libmem not installed: {e}")
    print("  Run: pip install libmem")
    sys.exit(1)

# ============================================================
# 已知的内存偏移
# ============================================================
GAME_MODULE = "game_m2.exe"
STAGE_STATIC_OFFSET = 0xE3DEB4

STAGE_SUBSYSTEMS = {
    "Game UI":      0x34,
    "Fighting":     0x38,
    "Player":       0x3C,
    "House":        0x40,
    "Monster":      0x44,
    "Item":         0x48,
    "NPC":          0x4C,
    "Skill":        0x68,
    "PathFind":     0xD0,
}

KNOWN_FUNCTIONS = {
    "attack_wrapper":  0x00292F50,
    "attack_direct":   0x006538B0,
    "self_use_item":   0x00A210B0,
    "shortcut_dispatch": 0x00C65010,
    "non_self_action": 0x00654A70,
}


def hexdump(data, base_addr, max_bytes=128):
    """格式化内存转储"""
    lines = []
    for i in range(0, min(len(data), max_bytes), 16):
        chunk = data[i:i+16]
        hex_part = " ".join(f"{b:02X}" for b in chunk)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"  {base_addr+i:08X}: {hex_part:<48s} {ascii_part}")
    return "\n".join(lines)


def read_u32(process, addr):
    """读取4字节无符号整数"""
    data = read_memory_ex(process, addr, 4)
    if not data or len(data) < 4:
        return None
    return struct.unpack_from("<I", data, 0)[0]


def read_u16(process, addr):
    data = read_memory_ex(process, addr, 2)
    if not data or len(data) < 2:
        return None
    return struct.unpack_from("<H", data, 0)[0]


def read_float(process, addr):
    data = read_memory_ex(process, addr, 4)
    if not data or len(data) < 4:
        return None
    return struct.unpack_from("<f", data, 0)[0]


def read_cstring(process, addr, max_len=64):
    """读取C风格字符串"""
    data = read_memory_ex(process, addr, max_len)
    if not data:
        return ""
    null_pos = data.find(b"\x00")
    if null_pos >= 0:
        data = data[:null_pos]
    try:
        return data.decode("big5", errors="ignore").strip()
    except Exception:
        return data.decode("ascii", errors="ignore").strip()


def scan_stage_subsystems(process, stage_addr):
    """扫描 Stage 子系统入口"""
    print("\n" + "=" * 60)
    print("[SCAN] Stage 子系统入口")
    print("=" * 60)

    for name, offset in STAGE_SUBSYSTEMS.items():
        ptr = read_u32(process, stage_addr + offset)
        if ptr and ptr > 0x10000 and ptr < 0x7FFFFFFF:
            # 读取子系统对象的前64字节
            data = read_memory_ex(process, ptr, 64)
            print(f"  {name:12s} [+{offset:02X}] = {ptr:08X}")
            if data and len(data) >= 64:
                # 显示前几个dword，看看有没有vtable指针
                dwords = [struct.unpack_from("<I", data, i*4)[0] for i in range(16)]
                vtable = dwords[0]
                print(f"    vtable={vtable:08X}  first_bytes: {' '.join(f'{d:08X}' for d in dwords[:8])}")
        else:
            print(f"  {name:12s} [+{offset:02X}] = NULL or invalid ({ptr})")


def explore_item_system(process, stage_addr):
    """深入探索物品系统"""
    print("\n" + "=" * 60)
    print("[SCAN] 物品系统深入探索 (Stage+48)")
    print("=" * 60)

    item_sys_ptr = read_u32(process, stage_addr + 0x48)
    if not item_sys_ptr or item_sys_ptr < 0x10000:
        print("  [!] Item system pointer is NULL or invalid")
        return

    print(f"  TCtItemSystem addr = {item_sys_ptr:08X}")

    # 读取前256字节
    data = read_memory_ex(process, item_sys_ptr, 256)
    if not data:
        print("  [!] Cannot read item system memory")
        return

    print(f"\n  前256字节内存转储:")
    print(hexdump(data, item_sys_ptr, 256))

    # 分析可能的指针字段
    print(f"\n  可能的指针字段 (指向有效内存区域的dword):")
    for i in range(64):
        val = struct.unpack_from("<I", data, i*4)[0]
        if 0x10000 < val < 0x7FFFFFFF:
            # 检查这个地址是否可读
            test = read_memory_ex(process, val, 4)
            if test and len(test) == 4:
                test_val = struct.unpack_from("<I", test, 0)[0]
                print(f"    +{i*4:03X} ({i*4:3d}): {val:08X} -> [{test_val:08X}]")


def scan_nearby_functions(process, game_base, game_size):
    """扫描已知函数附近的代码，寻找相关函数"""
    print("\n" + "=" * 60)
    print("[SCAN] 已知函数附近代码分析")
    print("=" * 60)

    for name, offset in KNOWN_FUNCTIONS.items():
        func_addr = game_base + offset
        # 读取函数前16字节和后64字节
        before = read_memory_ex(process, func_addr - 16, 16)
        code = read_memory_ex(process, func_addr, 64)

        if code:
            print(f"\n  {name} @ {func_addr:08X} (offset {offset:08X}):")
            if before:
                print(f"    前16字节: {' '.join(f'{b:02X}' for b in before)}")
            print(f"    函数开头: {' '.join(f'{b:02X}' for b in code[:32])}")

            # 检查是否是有效的函数开头
            if code[0] in (0x55, 0x53, 0x56, 0x8B):  # push ebp/ebx/esi, mov
                print(f"    -> 看起来是有效函数入口")


def scan_for_pickup_patterns(process, game_base, game_size):
    """搜索可能的拾取函数特征码"""
    print("\n" + "=" * 60)
    print("[SCAN] 拾取函数特征码搜索")
    print("=" * 60)

    # 常见的拾取/拾取相关函数特征
    # 这些是猜测的特征码，需要根据实际游戏调整
    patterns = [
        # 可能的拾取函数：引用了物品系统偏移0x48
        ("item_system_ref_48", b"\x8B\x81\x48\x00\x00\x00"),  # mov eax, [ecx+48]
        ("item_system_ref_48_2", b"\x8B\x83\x48\x00\x00\x00"),  # mov eax, [ebx+48]
        ("item_system_ref_48_3", b"\x83\xB9\x48\x00\x00\x00"),  # cmp dword ptr [ecx+48], ...
        ("item_system_ref_48_4", b"\x8B\x8B\x48\x00\x00\x00"),  # mov ecx, [ebx+48]
        # 可能的拾取：调用攻击函数附近
        ("call_attack_wrapper", b"\xE8"),  # call rel32 (太泛了，需要过滤)
    ]

    found_count = 0
    for name, pattern in patterns:
        if name == "call_attack_wrapper":
            continue  # 太泛了，跳过
        try:
            addr = sig_scan_ex(process, pattern, game_base, game_size)
            if addr:
                offset = addr - game_base
                print(f"  [FOUND] {name}: addr={addr:08X} offset={offset:08X}")
                # 读取前后代码
                code = read_memory_ex(process, addr - 8, 32)
                if code:
                    print(f"    上下文: {' '.join(f'{b:02X}' for b in code)}")
                found_count += 1
            else:
                print(f"  [---] {name}: 未找到")
        except Exception as e:
            print(f"  [ERR] {name}: {e}")

    if found_count == 0:
        print("\n  没有找到匹配的特征码。需要更精确的特征码。")
        print("  建议：用IDA Pro分析游戏，找到拾取函数后提取特征码。")


def scan_for_drop_item_structures(process, stage_addr):
    """尝试寻找地面掉落物相关的内存结构"""
    print("\n" + "=" * 60)
    print("[SCAN] 地面掉落物结构探索")
    print("=" * 60)

    # 怪物系统偏移 +94 是 monster_map
    monster_sys_ptr = read_u32(process, stage_addr + 0x44)
    if not monster_sys_ptr or monster_sys_ptr < 0x10000:
        print("  [!] Monster system not available")
        return

    # 读取怪物系统前512字节，寻找可能的掉落物列表指针
    data = read_memory_ex(process, monster_sys_ptr, 512)
    if not data:
        print("  [!] Cannot read monster system")
        return

    print(f"  Monster system @ {monster_sys_ptr:08X}")
    print(f"  前256字节:")
    print(hexdump(data, monster_sys_ptr, 256))

    # 检查 monster_map (offset +94)
    monster_map_ptr = read_u32(process, monster_sys_ptr + 0x94)
    if monster_map_ptr and 0x10000 < monster_map_ptr < 0x7FFFFFFF:
        map_data = read_memory_ex(process, monster_map_ptr, 32)
        if map_data:
            head = struct.unpack_from("<I", map_data, 0x18)[0]  # +18 = head
            count = struct.unpack_from("<I", map_data, 0x1C)[0]  # +1C = count
            print(f"\n  Monster Map @ {monster_map_ptr:08X}")
            print(f"    head={head:08X} count={count}")


def scan_player_data(process, stage_addr):
    """读取玩家数据（HP/MP/BEAN/Mode）"""
    print("\n" + "=" * 60)
    print("[SCAN] 玩家数据")
    print("=" * 60)

    # Stage+3C -> player_system -> +10A4 -> player_obj
    player_sys = read_u32(process, stage_addr + 0x3C)
    if not player_sys or player_sys < 0x10000:
        print("  [!] Player system not available")
        return

    player_obj = read_u32(process, player_sys + 0x10A4)
    if not player_obj or player_obj < 0x10000:
        print("  [!] Player object not available")
        return

    print(f"  Player system @ {player_sys:08X}")
    print(f"  Player object @ {player_obj:08X}")

    hp = read_u32(process, player_obj + 0x1838)
    mp = read_u32(process, player_obj + 0x1868)
    bean = read_u32(process, player_obj + 0x10EC)
    mode = read_u32(process, player_obj + 0x320)
    player_id = read_u32(process, player_obj + 0x11C)

    print(f"  Player ID: {player_id:08X}")
    print(f"  HP: {hp}  MP: {mp}  BEAN: {bean}  Mode: {mode}")

    # 读取静态坐标
    x = read_float(process, 0x00DED268)
    y = read_float(process, 0x00DED26C)
    print(f"  Static X: {x:.1f}  Y: {y:.1f}" if x is not None else "  Static coords: N/A")


def main():
    print("=" * 60)
    print("  M2 内存扫描工具 (libmem)")
    print("=" * 60)

    # 1. 查找游戏进程
    print("\n[1] 查找游戏进程...")
    process = find_process(GAME_MODULE)
    if not process:
        # 尝试不带扩展名
        process = find_process("game_m2")
    if not process:
        print(f"[ERROR] 找不到游戏进程 '{GAME_MODULE}'")
        print("  请确保游戏正在运行")
        sys.exit(1)

    pid = process.pid if hasattr(process, 'pid') else process
    print(f"  找到游戏进程: PID={pid}")

    # 2. 获取游戏模块
    print("\n[2] 获取游戏模块信息...")
    game_mod = find_module_ex(process, GAME_MODULE)
    if not game_mod:
        print(f"[ERROR] 找不到模块 '{GAME_MODULE}'")
        sys.exit(1)

    base = game_mod.base
    size = game_mod.size
    print(f"  模块: {GAME_MODULE}")
    print(f"  基址: {hex(base)}")
    print(f"  大小: {hex(size)} ({size:,} bytes)")

    # 3. 读取 Stage 入口
    print("\n[3] 读取 Stage 入口...")
    stage_ptr = read_u32(process, base + STAGE_STATIC_OFFSET)
    if not stage_ptr or stage_ptr < 0x10000:
        print(f"[ERROR] Stage 指针无效: {stage_ptr}")
        sys.exit(1)
    print(f"  Stage @ {stage_ptr:08X}")

    # 4. 执行各项扫描
    scan_stage_subsystems(process, stage_ptr)
    scan_player_data(process, stage_ptr)
    explore_item_system(process, stage_ptr)
    scan_nearby_functions(process, base, size)
    scan_for_pickup_patterns(process, base, size)
    scan_for_drop_item_structures(process, stage_ptr)

    print("\n" + "=" * 60)
    print("  扫描完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()
