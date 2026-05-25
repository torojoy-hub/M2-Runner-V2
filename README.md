# M2 Runner V2 — 神甲奇兵自動掛機（純記憶體版）

基於記憶體讀取的 M2 神甲奇兵自動掛機輔助工具。**不依賴 YOLO、VU、ultralytics、vux64.dll**。

## 架構說明 · 純記憶體

本版本為純記憶體掛機，所有功能均透過 DLL pipe 或 RPM (ReadProcessMemory) 實現：

### 能力矩陣

| 功能 | 實現方式 | 說明 |
| --- | --- | --- |
| 掃怪 | 記憶體怪物樹掃描 | Libmem / DLL pipe |
| 攻擊 | DLL 遠程呼叫 | 0x00292F50 |
| 拾取 | DLL pipe | 物品白名單/黑名單過濾 |
| 用藥 | DLL pipe | HP/MP 閾值自動使用 |
| 答題 | DLL Hook | Hook 007498F0，直接讀取算式 |
| 移動 | DLL pipe / Libmem | move_to(x,y,z) |
| 交易 | DLL pipe / Libmem | SellItem, NPC交互 |

### 廢棄文件

以下文件已標記為 **DEPRECATED**，計劃刪除：

- `runner_v2/vision.py` — YOLO 視覺辨識（已廢棄）
- `runner_v2/vu.py` — VU 模擬框架（已廢棄）
- `runner_v2/auto_answer.py` — OCR 答題（已被 DLL Hook 取代）

### PotionManager 獨立線程

`PotionManager` 在獨立後台線程運行，與戰鬥、答題、補給狀態機解耦：
- 不依賴 CoreCombat 主循環；獨立線程 + PipeWriter
- 僅依賴 `ProcessMemory` + 配置

### 路線圖

靜態表已就緒：
- `ROUTE_GRAPH_SEED.csv` — 圖節點和邊
- `ROUTE_FROM_START.csv` — 大梁出發可達目標
- `ROUTE_SCENE_TABLE.csv` — 地圖 ID / 座標
- `ROUTE_EXECUTION_EDGE_CANDIDATES.csv` — 地圖門執行候選

**Portal 綁定為跑圖阻塞項**（見 DOC_INDEX.md 原結論）。

## 功能

- ✅ **自動打怪** — 記憶體怪物樹掃描 + DLL 攻擊
- ✅ **自動拾取** — 物品白名單/黑名單過濾，支援中文名稱
- ✅ **自動答題** — DLL 內部 Hook 007498F0，直接讀取算式 + 點擊確認
- ✅ **自動吃藥** — HP/MP 低於閾值自動使用藥品（獨立線程）
- ✅ **物品過濾** — 支援繁簡體中文物品名稱
- ✅ **自動補給** — 回城買藥/賣垃圾（supply.py 狀態機）
- ✅ **自動更新** — 內建 Updater，一鍵更新

## 快速開始

### 依賴安裝

```
INSTALL_RUNNER_V2_ENV.bat
```

### 啟動

以**管理員權限**執行：

```
Start_RUNNER_V2.bat
```

1. 點擊「鎖定窗口」
2. 點擊「啟動」

## 使用

### 怪物過濾

- 白名單：只打列表中的怪物（留空則打所有）
- 黑名單：不打列表中的怪物
- 填寫：中文名稱（支援繁簡體），如 `黑嘴狗`、`雪球王`

### 物品過濾

- 白名單：只撿列表中的物品（留空則撿所有，黑名單仍生效）
- 黑名單：不撿列表中的物品
- 填寫：中文名稱（支援繁簡體），如 `紅藥丸`、`鐵箭`

### 更新

```
python updater.py       # 檢查並更新
python updater.py --check  # 僅檢查
```

## 配置

打開 `Start_RUNNER_V2.bat` 可修改視窗關鍵字。

進階設定在 `configs/runner_v2_config.json`。

## 項目結構

```
RUNNER V2/
├── runner_v2/              # Python 核心包
│   ├── app.py              # 主程式 UI
│   ├── core_combat_plugin.py  # Bus V2 戰鬥 (FSM)
│   ├── runner_loop.py         # 主循環
│   ├── memory_radar.py        # 雷達快照
│   ├── pipe_writer.py         # 管道寫隊列
│   ├── memory.py           # 記憶體讀取
│   ├── m2_pipe_client.py   # DLL 管道通訊
│   ├── m2_dll_injector.py  # DLL 注入器
│   ├── potion.py           # 自動用藥（獨立線程）
│   ├── supply.py           # 回城補給狀態機
│   ├── navigation.py       # 路線導航引擎（NEW）
│   ├── item_table.py       # 物品名稱查表
│   ├── vision.py           # [DEPRECATED] YOLO 視覺
│   ├── vu.py               # [DEPRECATED] VU 模擬
│   └── auto_answer.py      # [DEPRECATED] OCR 答題
├── m2_attack_dll/          # C++ DLL 原始碼
│   ├── m2_attack_dll.c
│   ├── m2_attack_dll.h
│   └── build.bat
├── configs/                # 使用者配置
├── tools/                  # 開發工具腳本
├── updater.py              # 自動更新器
├── version.json            # 版本資訊
├── libmem.dll              # libmem 運行時
└── ITEM_ID_TABLE.csv       # 物品 ID 對照表
```

## 自行編譯 DLL

需要 Visual Studio 2022 或 MinGW (32-bit)：

```
cd m2_attack_dll
build.bat
```

**审计修复版**（输出 `m2_attack_dll2.dll`，与 `configs/runner_v2_config.json` 默认路径一致）：

已有 MSVC 时，双击根目录 **`一键编译DLL.bat`**（会自动 `vcvarsall x86` 再编译）。

或：

```
powershell -ExecutionPolicy Bypass -File tools/build_dll_easy.ps1
```

详细步骤见 `docs/编译DLL-三步.md`。

编译成功后请完全退出游戏与 Runner 再启动。

## 免責聲明

本工具僅供學習與研究用途。使用者需自行承擔使用風險。
