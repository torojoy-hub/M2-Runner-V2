"""pickup_debug — 扫描地上物品并测试单次拾取"""
from __future__ import annotations

try:
    from tools._dev_bootstrap import ensure_project_root
except ImportError:
    from _dev_bootstrap import ensure_project_root

ensure_project_root()

from runner_v2.m2_pipe_client import M2PipeClient

log = lambda m: print(f"[PICKUP_DEBUG] {m}")


def main() -> None:
    pid = int(input("游戏 PID: ").strip())
    log(f"Connecting PID={pid}...")
    pipe = M2PipeClient(pid, log)

    log("Scanning ground items...")
    scan = pipe.scan_ground_items()
    log(f"Found {scan.item_count} items")
    for item in scan.items:
        log(
            f"  gid={item.ground_id} cfg=0x{item.config_id:04X} "
            f"pos=({item.x:.0f},{item.y:.0f}) dist={item.dist:.0f}"
        )

    if scan.item_count <= 0:
        return

    item = scan.items[0]
    confirm = input(
        f"\nPickup gid={item.ground_id} cfg=0x{item.config_id:04X}? (y/N): "
    ).strip().lower()
    if confirm != "y":
        return

    log(f"Sending pickup for gid={item.ground_id}...")
    ok = pipe.ground_pickup(item.ground_id)
    log(f"Pickup result: {'OK' if ok else 'FAIL'}")

    import time

    time.sleep(1)
    log("Re-scanning...")
    scan2 = pipe.scan_ground_items()
    log(f"After pickup: {scan2.item_count} items remaining")


if __name__ == "__main__":
    main()
