# 更新通道说明

本项目存在 **两条独立的更新路径**，不要混用：

## 1. Python — `updater.py`（Runner V2 全量 Release）

- 读取 `version.json` 的 `version`、`github_owner`、`github_repo`
- 调用 GitHub **Releases API**，下载 `.zip` 全量覆盖
- 打包产物：`python build_release.py` → `M2-Runner-V2_v{version}.zip`
- 配置：在 `version.json` 填写真实仓库，勿保留 `YOUR_GITHUB_USERNAME`

## 2. PowerShell — 父仓库 `scripts/`（增量 patch）

- `scripts/update_from_github.ps1`
- `scripts/make_runner_v2_update.ps1`
- 默认 URL：`https://raw.githubusercontent.com/torojoy-hub/GameBot_M2_YOLO_Runner/main/updates/...`

这是 **GameBot 主仓库的 raw 补丁流**，与 `M2-Runner-V2` Releases 不是同一上游。

## 建议

- 对外发布 Runner V2：只维护 **一种**（推荐 Releases + `updater.py`）
- 若仍用 PS patch：在文档/批处理里标明「旧通道」，避免用户以为 `updater.py` 会自动走 raw patch

## 版本文件

| 文件 | 用途 |
|------|------|
| `version.json` | 权威：版本号 + GitHub 元数据 |
| `version_v2.txt` | 单行版本，供旧脚本读取；`build_release.py` 从 json 同步 |
