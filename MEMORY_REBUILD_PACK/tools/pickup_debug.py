"""
pickup_debug.py — 调试拾取：扫描地上物品 + 测试拾取
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "runner_v2"))
from m2_pipe_client import M2PipeClient

log = lambda m: print(f"[PICKUP_DEBUG] {m}")

def main():
    pid = int(input("游戏 PID: ").strip())
    log(f"Connecting PID={pid}...")
    pipe = M2PipeClient(pid, log)

    # 1. 扫描地上物品
    log("Scanning ground items...")
    scan = pipe.scan_ground_items()
    log(f"Found {scan.item_count} items")
    for item in scan.items:
        log(f"  gid={item.ground_id} cfg=0x{item.config_id:04X} pos=({item.x:.0f},{item.y:.0f}) dist={item.dist:.0f}")

    # 2. 测试拾取第一个物品
    if scan.item_count > 0:
        item = scan.items[0]
        confirm = input(f"\nPickup gid={item.ground_id} cfg=0x{item.config_id:04X}? (y/N): ").strip().lower()
        if confirm == 'y':
            log(f"Sending pickup for gid={item.ground_id}...")
            ok = pipe.ground_pickup(item.ground_id)
            log(f"Pickup result: {'OK' if ok else 'FAIL'}")

    # 3. 再扫一次确认物品是否还在
    if confirm == 'y':
        import time
        time.sleep(1)
        log("Re-scanning...")
        scan2 = pipe.scan_ground_items()
        log(f"After pickup: {scan2.item_count} items remaining")

if __name__ == "__main__":
    main()
