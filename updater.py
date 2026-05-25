"""
Runner V2 自动更新器

工作流程:
  1. 读取本地 version.json
  2. 请求 GitHub Releases API 获取最新版本
  3. 比较版本号，判断是否需要更新
  4. 需要更新 → 下载 zip → 解压到 temp → 执行覆盖 → 重启

使用方法:
  python updater.py           检查并更新（静默模式）
  python updater.py --check   仅检查版本，提示有无更新
  python updater.py --force   强制下载最新版并覆盖

配置:
  打开本文件底部，修改 GITHUB_OWNER / GITHUB_REPO 为你自己的仓库
"""

import os
import sys
import json
import shutil
import tempfile
import zipfile
import argparse
import subprocess
from pathlib import Path
from datetime import datetime

# 默认仓库（version.json 未配置时的回退）
GITHUB_OWNER = "YOUR_GITHUB_USERNAME"
GITHUB_REPO = "M2-Runner-V2"

# 项目根目录
ROOT = Path(__file__).parent.resolve()
VERSION_FILE = ROOT / "version.json"
LOG_FILE = ROOT / "logs" / "updater.log"
BACKUP_DIR = ROOT / ".update_backup"

# 更新时保留的用户数据目录（不覆盖）
KEEP_DIRS = {"configs", "logs", "exports"}

# 更新时保留的文件（不覆盖）
KEEP_FILES = {"version.json", "configs/runner_v2_config.json"}


def log(msg):
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:12]
    line = f"[UPDATER][{timestamp}] {msg}"
    print(line)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def read_version_json() -> dict:
    if not VERSION_FILE.exists():
        return {}
    try:
        return json.loads(VERSION_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"读取 version.json 失败: {e}")
        return {}


def github_repo_config() -> tuple[str, str]:
    """优先 version.json；与 PS 脚本（GameBot_M2_YOLO_Runner/raw updates）是不同通道。"""
    data = read_version_json()
    owner = str(data.get("github_owner") or GITHUB_OWNER).strip()
    repo = str(data.get("github_repo") or GITHUB_REPO).strip()
    return owner, repo


def read_local_version() -> str | None:
    """读取本地 version.json 里的版本号"""
    if not VERSION_FILE.exists():
        log(f"version.json 不存在 ({VERSION_FILE})")
        return None
    return read_version_json().get("version")


def parse_version(v: str) -> tuple:
    """'2026.05.22.001' → (2026, 5, 22, 1) 供比较"""
    parts = v.strip().split(".")
    return tuple(int(p) for p in parts)


def fetch_latest_version() -> dict | None:
    """从 GitHub Releases API 获取最新版本信息"""
    import urllib.request
    import urllib.error

    owner, repo = github_repo_config()
    if owner.startswith("YOUR_"):
        log("请在 version.json 设置 github_owner / github_repo（或修改 updater.py 默认值）")
        return None
    api_url = f"https://api.github.com/repos/{owner}/{repo}/releases/latest"
    log(f"请求: {api_url}")

    try:
        req = urllib.request.Request(api_url, headers={
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "M2-Runner-V2-Updater",
        })
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            tag = data.get("tag_name", "").lstrip("v")
            assets = data.get("assets", [])
            log(f"最新版本: {tag}")
            log(f"发布说明: {data.get('body', '')[:200]}")

            # 找 .zip asset
            zip_url = None
            zip_name = None
            for a in assets:
                name = a.get("name", "")
                if name.endswith(".zip"):
                    zip_url = a.get("browser_download_url")
                    zip_name = name
                    break

            if not zip_url:
                log("发布版中找不到 .zip 文件")
                return None

            return {
                "tag": tag,
                "zip_url": zip_url,
                "zip_name": zip_name,
                "release_url": data.get("html_url", ""),
                "body": data.get("body", ""),
            }
    except urllib.error.HTTPError as e:
        log(f"HTTP {e.code}: {e.reason}")
        if e.code == 404:
            log("仓库或 Release 不存在，请检查 GITHUB_OWNER / GITHUB_REPO")
        if e.code == 403:
            log("API 限流，稍后再试")
        return None
    except urllib.error.URLError as e:
        log(f"网络错误: {e.reason}")
        return None
    except Exception as e:
        log(f"获取版本失败: {e}")
        return None


def download_file(url: str, dest: Path) -> bool:
    """下载文件到指定路径，显示进度"""
    import urllib.request
    import urllib.error

    log(f"下载: {url}")
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "M2-Runner-V2-Updater",
        })
        with urllib.request.urlopen(req, timeout=120) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            downloaded = 0
            chunk_size = 65536
            with open(dest, "wb") as f:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = downloaded * 100 // total
                        sys.stdout.write(f"\r  下载进度: {pct}% ({downloaded//1024}KB/{total//1024}KB)")
                        sys.stdout.flush()
            print()
        log(f"下载完成: {dest.name} ({dest.stat().st_size // 1024}KB)")
        return True
    except Exception as e:
        log(f"下载失败: {e}")
        return False


def safe_copy(src: Path, dst: Path):
    """安全复制文件，先创建目标目录"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def apply_update(zip_path: Path) -> bool:
    """解压 zip 并覆盖文件，保留用户数据"""
    log("开始应用更新...")

    # 1. 创建备份目录
    if BACKUP_DIR.exists():
        shutil.rmtree(BACKUP_DIR)
    BACKUP_DIR.mkdir(parents=True)

    # 2. 备份要覆盖的旧文件
    log("备份旧文件...")

    # 3. 解压到临时目录
    extract_dir = Path(tempfile.mkdtemp(prefix="m2_runner_update_"))
    log(f"解压到: {extract_dir}")

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            # 检查 zip 内是否嵌套了顶层目录
            names = zf.namelist()
            # 通常 zip 里有个顶层目录，比如 M2-Runner-V2/
            top_dirs = set()
            for n in names:
                parts = n.replace("\\", "/").split("/")
                if len(parts) > 1 and parts[0]:
                    top_dirs.add(parts[0])

            has_topdir = len(top_dirs) == 1 and all(
                not Path(name).suffix for name in top_dirs
            )

            strip_level = 1 if has_topdir else 0

            for name in names:
                # 跳过顶层目录本身
                parts = name.replace("\\", "/").split("/")
                if strip_level > 0 and len(parts) <= strip_level:
                    continue

                if strip_level > 0:
                    rel_path = "/".join(parts[strip_level:])
                else:
                    rel_path = name

                target = extract_dir / rel_path

                if name.endswith("/") or name.endswith("\\"):
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with open(target, "wb") as f:
                        f.write(zf.read(name))

        log("解压完成")

        # 4. 复制文件到项目目录（保留用户数据）
        copy_count = 0
        skip_count = 0
        for item in extract_dir.rglob("*"):
            if item.is_dir():
                continue
            rel = item.relative_to(extract_dir)
            rel_str = str(rel).replace("\\", "/")

            # 检查是否在保留列表中
            should_skip = False
            for keep in KEEP_FILES:
                if rel_str == keep or rel_str.endswith("/" + keep):
                    should_skip = True
                    break
            for keep_dir in KEEP_DIRS:
                if rel_str.startswith(keep_dir + "/") or rel_str == keep_dir:
                    should_skip = True
                    break

            if should_skip:
                skip_count += 1
                continue

            dst = ROOT / rel
            safe_copy(item, dst)
            copy_count += 1

        log(f"覆盖: {copy_count} 个文件, 跳过: {skip_count} 个 (用户数据)")

        # 5. 清理
        shutil.rmtree(extract_dir, ignore_errors=True)
        zip_path.unlink(missing_ok=True)

        log("更新完成！")
        return True

    except Exception as e:
        log(f"应用更新失败: {e}")
        shutil.rmtree(extract_dir, ignore_errors=True)
        return False


def restart_app():
    """重启 Runner V2"""
    log("重启 Runner V2...")
    bat_path = ROOT / "Start_RUNNER_V2.bat"
    if bat_path.exists():
        subprocess.Popen(["cmd", "/c", str(bat_path)], cwd=str(ROOT))
    else:
        log(f"找不到 Start_RUNNER_V2.bat，请手动启动")


def main():
    parser = argparse.ArgumentParser(description="M2 Runner V2 自动更新器")
    parser.add_argument("--check", action="store_true", help="仅检查版本，不更新")
    parser.add_argument("--force", action="store_true", help="强制覆盖更新")
    args = parser.parse_args()

    log("=" * 50)
    log("Runner V2 更新器启动")
    log(f"项目目录: {ROOT}")

    # 1. 读取本地版本
    local_ver = read_local_version()
    if local_ver:
        log(f"本地版本: {local_ver}")
    else:
        log("未检测到本地版本，跳过更新检查")
        return

    # 2. 检查 GitHub 版本
    log(f"仓库: {GITHUB_OWNER}/{GITHUB_REPO}")
    remote = fetch_latest_version()
    if not remote:
        log("获取远程版本失败，跳过更新")
        return

    remote_ver = remote["tag"]
    log(f"远程最新: {remote_ver}")

    # 3. 比较版本
    need_update = False
    try:
        if parse_version(remote_ver) > parse_version(local_ver):
            need_update = True
    except Exception:
        # 版本格式不同时按字符串比较
        need_update = remote_ver != local_ver

    if not need_update:
        log(f"已是最新版本 ({local_ver})")
        if args.force:
            log("--force 模式: 强制更新")
            need_update = True
        else:
            return

    if args.check:
        log(f"可更新: {local_ver} → {remote_ver}")
        log(f"下载地址: {remote.get('release_url')}")
        if remote.get("body"):
            log(f"更新说明:\n{remote['body'][:500]}")
        return

    # 4. 下载
    log(f"开始更新: {local_ver} → {remote_ver}")
    zip_dest = ROOT / f"update_{remote_ver}.zip"
    if not download_file(remote["zip_url"], zip_dest):
        return

    # 5. 应用更新
    if not apply_update(zip_dest):
        log("更新失败")
        return

    # 6. 重启
    restart_app()


if __name__ == "__main__":
    main()
