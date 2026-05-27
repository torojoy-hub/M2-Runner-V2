# R-012 · ChatService Memory Contract

**Status:** `PARTIAL` — **CE RT**：自发/收队友 **队伍** 消息均走 **`+0x3231A0` UI 加行**；`OnChatMsg` **自发+队友均为 0 命中**  
**Date:** 2026-05-26 · RT update same day (PID **19432**)  
**Scope:** 逆向资料 only — **不改** Python runtime、DLL、hook；**不调用**发送函数做破坏性测试  
**Consumer:** 脚本 `listen_chat` / `send_chat`（`runner_v2/script/commands.py`）  
**Prerequisite:** [R-011 需求审计](chat_team_contract_requirements.md)

---

## 0. 场景验收（脚本要什么）

队长发：`祭祀,跟我来[-3717,3320]`

| # | 能力 | 合同字段 |
|---|------|----------|
| 1 | 最新一行正文 | `text` |
| 2 | 发送者名 / ID | `sender_name`, `sender_player_id` |
| 3 | 频道 | `channel` = team / nearby / system |
| 4 | 是否队长 | `sender_player_id == leader_id`（TeamService，另见 R-011-B1） |
| 5 | 不重复处理 | `seq` 或 `message_id` 单调递增 |
| 6 | 发送回复 | `send_chat(channel, text)` — **游戏内调用**，非键鼠主线 |

---

## 1. 总览表

| 主题 | 状态 | 说明 |
|------|------|------|
| 聊天消息结构 `ChatMsg` | **PARTIAL** | `OnChatMsg` 反编译见 §3；缺 `seq`/全长 |
| 消息列表 / 缓冲区基址 | **UNKNOWN** | 未见 `TCtChatSystem` 队列字段；UI `GUiMessageBoardEx` 为候选 |
| 最新 index / count | **UNKNOWN** | **NEED_CE** |
| 字符编码 | **UNKNOWN** | 玩家名 Big5 **READY**（扫描链）；聊天 `GUtString` **NEED_CE** |
| 频道枚举 | **PARTIAL** | 运行时 `ChatMsg+0x14` 仅见 `1`/`2`；UI 有 General/Group/Guild **NEED_CE** 对齐 |
| 历史残留 | **UNKNOWN** | **NEED_CE** |
| 切图 / 重登清空 | **UNKNOWN** | **NEED_CE** |
| 接收处理函数 | **NOT_READY** (RT) | `OnChatMsg` @ `+0x8130C0` static 有；**自发+队友队伍 0 命中** → `listen_chat` **改盯** `+0x3231A0` |
| UI 显示加行 | **READY** (RT) | `sub_7231A0` @ `+0x3231A0` — 发 1 条命中 **4 次**（多行/折行） |
| 发送函数 | **NEED_IDA** | 网络 `MsgCliSendTalkToRgn`；UI `GUiIMEEdit` + 提交 **NEED_CE** |
| 自己 vs 他人 | **PARTIAL** | `ChatMsg+0x28` → `player_obj`；本地 id `player_obj+0x11C` **READY** |
| `CONTRACT_BOARD` ChatApi | **UNKNOWN** | 板上尚无条目 |

**结论：** 可做 **CE 只读验证** 和 **IDA 继续挖发送/队列**；**不可** 标 ChatService `READY` 给 Runner 接线。

---

## 2. 架构（静态）

```text
[Server]
    MsgRgnSendTalkToCli  ──deserialize──►  ChatMsg (network/UI message object)
                                              │
                                              ▼
                    TCtChatSystem::OnChatMsg (sub_C130C0)  [game_m2.exe+0x008130C0]
                         │ parse sender id (+0x28) → sub_61A290 → player_obj
                         │ read text GUtString (+0x18)
                         │ switch(channel +0x14): 1 | 2 | else ERROR
                         ▼
                    sub_875F90 / unit vfunc  →  GUiMessageBoardEx (聊天窗滚动区)
                         │
[Client send]            │
    UI: GUiIMEEdit (TUI_MSG_EDIT) ──?──► MsgCliSendTalkToRgn
```

| 组件 | 证据 |
|------|------|
| `TCtChatSystem` | RTTI `.?AVTCtChatSystem@@`；源文件串 `TakeThat\TCtChatSystem.cpp` |
| `ChatMsg` | RTTI `.?AUChatMsg@@`；`GUtMsgT@UChatMsg@@` |
| 收包类型名 | `MsgRgnSendTalkToCli` |
| 发包类型名 | `MsgCliSendTalkToRgn` |
| 主 UI | `GUiMessageBoardEx` + `GUiIMEEdit( TUI_MSG_EDIT_* )`；频道切换 `General` / `Group` / `Guild` |
| Stage 访问器 | 导出串 `TCtGameStage_GetChatSystem`（**stage 内偏移未钉**） |

---

## 3. 消息结构体草案 — `ChatMsg`（`OnChatMsg` 第一参数 `a2`）

> 来源：IDA 反编译 `sub_C130C0` @ `0x00C130C0`（2026-05-26）。偏移为 **32-bit DWORD 视图**。

| 偏移 | 类型（候选） | 状态 | 用途 |
|------|--------------|------|------|
| `+0x14` (`+20`) | `DWORD channel_kind` | **PARTIAL** | `==1` → 显示/气泡路径 A；`==2` → `sub_875F90(..., 2)`；其它 → `"unknown channel message"` |
| `+0x18` (`+24`) | `GUtString` 正文 | **PARTIAL** | `sub_4AEE50(v10+24)`；脚本 regex 匹配此字段 |
| `+0x28` (`+40`) | `DWORD sender_lookup_id` | **PARTIAL** | 非 0 时 `sub_61A290(id)` → `player_obj`；再 `sub_62B280` 拼 `"name:"` 前缀 |
| `+0x??` | `seq` / `timestamp` | **UNKNOWN** | 反编译未引用 — **NEED_CE** 扫 `sizeof(ChatMsg)` 与多包对比 |
| `+0x??` | `wchar_t*` 裸指针 | **UNKNOWN** | 若 `GUtString` 为间接串，**NEED_CE** dump `+0x18` 内层 |

### 3.1 建议逻辑名（实现用）

```c
// DRAFT — not RT-proven beyond listed offsets
struct ChatMsg {
    /* +0x00 .. +0x13  UNKNOWN */
    uint32_t channel_kind;     // +0x14  NEED_CE: map to team/nearby/system
    GUtString text;            // +0x18
    /* +0x1C .. +0x27  UNKNOWN */
    uint32_t sender_lookup_id; // +0x28  -> sub_61A290
};
```

### 3.2 频道 `channel_kind` 与脚本频道（待对齐）

| 脚本 `listen_chat.channel` | UI 字符串 (IDA) | `ChatMsg+0x14` | 状态 |
|----------------------------|-----------------|----------------|------|
| `team` / 队伍 | **Group Channel** | **?** | **NEED_CE** |
| `nearby` / 附近 | **General Channel** | **?** | **NEED_CE** |
| `system` | （系统提示可能走 `TCtGameStage_AddMessage`） | **?** | **NEED_CE** |
| — | **Guild Channel** | **?** | **NEED_CE** |

UI 约束串：`(iChannelNum < 3)&&(iChannelNum >= 0)` → 当前 UI 频道索引 **0..2**（与 `Setup/General/Group/Guild` 触摸区并存，需对照表）。

**静态已知：** `channel_kind==1` 与 `==2` 为两条合法分支；**不等于** UI 索引 0/1/2 的直接证明。

---

## 4. `GUtString` 与编码

| 项 | 状态 | 说明 |
|----|------|------|
| 玩家名（扫描链） | **READY** | `player_obj+0x158` / `0x150` len — CONTRACT_BOARD 记 **Big5/ASCII** |
| 聊天 `GUtString` 布局 | **READY** (RT) | `+0` cap，`+4` len，`+8` → Big5 `char*`；`sub_4AEE50` 一致 |
| 聊天正文编码 | **READY** (RT) | **Big5**；裸内存搜中文仍 **0 命中** |
| IME 输入框 | **PARTIAL** | Quiz 契约：`GUiIMEEdit` 写入 `*(edit+0x08)` **wchar**（`current_memory_contracts.md` §9）；聊天框同为 `GUiIMEEdit`，**不宜假设**与 `ChatMsg.text` 相同布局 |
| UTF-8 脚本 | **PARTIAL** | Service 层需 **Big5 → UTF-8**（布局已确认，转码待封装） |

**CE 样本（`r012_addmsg2`）：**

| 轮次 | `GUtString*` | len | data | 备注 |
|------|--------------|-----|------|------|
| RT2 | `0x291B684A` | 38 | `0x290847FA` | hex 以 `B5 4C AA 6B`（祭祀）起 |
| RT3 | `0x291B343A` | 34 | `0x290845EA` | **`[-3717,3320]` 为 ASCII 明文**；前缀 `2003` + Big5 昵称/正文 |

RT3 全行 hex：`32303033 A67E… 5B2D333731372C333332305D` → 脚本 regex 可扫 **坐标 ASCII 子串**（中文仍不宜裸扫全进程）。

`+0x3231A0` 入口 **`[ESP+4]=1` 为行号**；串在栈 **`[ESP+0x30]`** 一带（`stack[12]`）。

**验证（只读）：** 队友发一句 → `OnChatMsg` 打印 `ChatMsg+0x18`；自发显示继续用 `+0x3231A0` 扫栈 `GUtString`。

---

## 5. 接收路径 — 函数 / 地址候选

| 符号（建议名） | VA | RVA | 状态 | 依据 |
|----------------|-----|-----|------|------|
| `TCtChatSystem::OnChatMsg` | `0x00C130C0` | `0x008130C0` | **READY** (static) | 错误串 `TCtChatSystem::OnChatMsg() unknown channel message!!!`；xref @ `0x10c7c90` |
| `sub_61A290` | （已有） | — | **READY** | TeamApi 玩家解析 |
| `sub_62B280` | （已有） | — | **READY** | 玩家名字串 |
| `sub_875F90` | `0x00875F90` | `0x00475F90` | **NEED_IDA** | `channel_kind==2` 时调用；内部 `GUiMessageBoardEx` 追加 |
| `MsgRgnSendTalkToCli` 反序列化入口 | **UNKNOWN** | — | **NEED_IDA** | 类型名 + factory；找调用 `OnChatMsg` 的上层 |
| `TCtGameStage_AddMessage` | **UNKNOWN** | — | **NEED_IDA** | 本地系统提示 `GUtString` + `TUI_MSG_TYPE_ID`；可能 **非** 队伍聊天 |

### 5.1 `TCtChatSystem` 对象（草案）

| 偏移 | 状态 | 用途 |
|------|------|------|
| `+0x118` (`+70*4`) | **PARTIAL** | `OnChatMsg` 入口：`if (*(this+70))` — 系统启用/已初始化标志 |
| 消息队列 / 最新指针 | **UNKNOWN** | **NEED_IDA** 结构体 `TCtChatSystem` 全字段 |

### 5.2 Stage 指针链（与全项目一致）

```text
stage = [game_m2.exe + 0x00E3DEB4]     # READY (StaticRVA.STAGE)
chat_system = [stage + ???]            # UNKNOWN — 需 IDA/CE 跟 TCtGameStage_GetChatSystem
```

**禁止** 在未验证前写死 `stage+offset` 进 `offsets.py`。

---

## 6. 发送路径 — 函数候选（主线：游戏调用，非键鼠）

| 路径 | 状态 | 说明 |
|------|------|------|
| **A. 网络消息** `MsgCliSendTalkToRgn` | **NEED_IDA** | 客户端「对区域说话」；serialize 工厂 @ `sub_5CCED0` 仅返回类型名 |
| **B. UI 提交** `GUiIMEEdit` + 聊天窗逻辑 | **NEED_IDA** + **NEED_CE** | 输入框构造串 `TUI_MSG_EDIT_*`；找「发送」按钮处理 **内部** 调 A |
| **C. `TCtGameStage_AddMessage`** | **NEED_IDA** | 更像 **本地显示** 系统/公告，**不能** 当作发到队伍频道 |
| **D. 键鼠 / PostMessage / SendInput** | **禁止主线** | 项目约束；仅作最后手段 |

### 6.1 发送合同（目标形态，未证实）

```text
send_chat(channel, text):
  channel_param  # map from team/nearby → UI index or MsgCliSendTalkToRgn field
  text_gut       # GUtString or wchar buffer per game convention
  → call MsgCliSendTalkToRgn builder OR UI submit handler
```

| 参数 | 状态 |
|------|------|
| 函数地址 | **NEED_IDA** |
| 调用约定 | **UNKNOWN**（预计 thiscall / 消息对象，同其它 `TTdMsg*`） |
| 频道参数 | **NEED_CE**（与 `ChatMsg+0x14` / UI `iChannelNum` 对齐） |
| 文本编码 | **NEED_CE** |

---

## 7. 最新消息 / 去重 / 残留

| 问题 | 状态 | 验证思路（只读 CE） |
|------|------|---------------------|
| 最新一条在哪读 | **UNKNOWN** | 断点 `0x00C130C0`，仅记录 **最后一次** `a2`；或找 `TCtChatSystem` 环形缓冲 |
| `index` / `count` | **UNKNOWN** | 对比连发 3 条后内存；搜 `+0x14` 以外 DWORD 单调增 |
| 历史残留 | **UNKNOWN** | 关聊天窗后是否仍能用旧 `a2` 文本触发；UI 清空 vs 内存清空（参考 quiz `38C` 课） |
| 切图 / 换线 / 重登 | **UNKNOWN** | 记录 `ChatMsg` 指针与 `GUiMessageBoardEx` 内容在 portal 前后 |
| 去重策略（实现建议） | **READY** (design) | `(sender_id, channel, text_hash, seq)`；无 `seq` 时用 **首次见到时间 + 单调 seq 代理** |

---

## 8. 判断是否自己发的

| 方法 | 状态 |
|------|------|
| `sender_lookup_id` → `player_obj` → `DWORD[player_obj+0x11C]` vs 本地玩家 | **PARTIAL** — 本地 id 偏移 **READY**；聊天 sender 字段 **NEED_CE** |
| 对比 `sub_62B280` 名字与本地名 | **NEED_CE** |

脚本应 **忽略 `is_self==true`** 的 `listen_chat` 匹配，避免「祭祀已到位」回环。

---

## 9. 与队长判断的边界

| 能力 | 归属 | 状态 |
|------|------|------|
| `sender_player_id` | ChatService | **PARTIAL**（`+0x28`） |
| `leader_id` / `is_leader` | TeamService (R-011-B1) | **UNKNOWN** |
| `listen_chat.sender: leader` | Chat + Team | **NOT_READY** |

---

## 10. 验证计划（不打挂机、不调发送）

### 10.1 CE — 收包（推荐先做）

1. Attach `game_m2.exe`，进图。
2. 断点：`game_m2.exe+0x8130C0`（= VA `0x00C130C0`）。
3. 队长号 **手动** 发队伍：`祭祀,跟我来[-3717,3320]`。
4. 记录：`ECX`（`TCtChatSystem*`）、`[ESP+4]` 或寄存器中的 `ChatMsg*`、`[msg+0x14]`、`[msg+0x28]`、dump `msg+0x18`。
5. 再发 **附近** 同文 — 对比 `+0x14` 变化。
6. **不要** 用 CE 主动 call 发送函数。

### 10.2 CE — 残留 / 生命周期

| 步骤 | 观察 |
|------|------|
| 发一条后立即关聊天 UI | `+0x18` 文本是否仍在 |
| 等待 60s 无新消息 | 旧指针是否仍被 `OnChatMsg` 使用 |
| 过图 / 小退重进 | 缓冲区是否清零 |

### 10.3 IDA — 下一步

| 任务 | 产出 |
|------|------|
| xrefs → `sub_C130C0` / vtable | 谁构造 `ChatMsg` |
| `MsgRgnSendTalkToCli` deserialize | 完整 `ChatMsg` 字段表 |
| `MsgCliSendTalkToRgn` 发送链 | `send_chat` 调用目标 |
| `TCtGameStage_GetChatSystem` | `stage + offset` |
| `TCtChatSystem` 类布局 | 队列 / last_message 指针 |

### 10.4 可选 GM 串（调试客户端）

| 串 | 地址（数据） | 用途 |
|----|--------------|------|
| `CHATLOGLIST` | `0x10cc4c4` | 客户端聊天日志列表？**NEED_CE** |
| `ENABLECHATLOG` | `0x10cc498` | 开关 |

仅在隔离环境使用；**本轮不要求调用**。

---

## 11. 风险

| ID | 风险 | 严重度 | 缓解 |
|----|------|--------|------|
| R1 | 只读 UI 字符串、不读 `ChatMsg` → 漏消息 / 编码错 | 高 | 以 `OnChatMsg` 为金标准 |
| R2 | `channel_kind` 与脚本 enum 不一致 | 高 | CE 双频道对照表 |
| R3 | 无 `seq`，旧「跟我来」重复触发 | 高 | 去重 + 可选时间窗 |
| R4 | Big5 vs UTF-8，`祭祀` 匹配失败 | 中 | 字节级 regex 或转码 |
| R5 | 把自己发的当指令 | 中 | `is_self` 过滤 |
| R6 | `AddMessage` 误用为发送 | 中 | 静态区分系统提示 vs `MsgCliSendTalkToRgn` |
| R7 | 键鼠发聊天 — 焦点/IME 卡死 | 中 | 合同禁止为主线 |
| R8 | 破坏性 send 测试污染队伍 | 低 | 本轮禁止 call 发送 |

---

## 12. ChatSnapshot — 目标只读合同（实现对齐用）

```text
ChatSnapshot:
  seq: int                 # UNKNOWN until CE; use 0 if absent
  channel: enum            # team | nearby | system | guild | unknown
  sender_name: str         # NEED_CE via sub_62B280 path
  sender_player_id: int    # PARTIAL via +0x28 → player_obj+0x11C
  text: str                # PARTIAL via ChatMsg+0x18
  is_self: bool            # PARTIAL compare local id
  received_at: float       # host clock at poll
```

**Poll 建议：** 仅在 `OnChatMsg` 同源数据可读时更新；不要单独扫 UI 控件字符串作为主源。

---

## 13. 交付检查（R-012）

| 交付项 | 状态 |
|--------|------|
| 消息列表/缓冲地址 | **UNKNOWN**（§5–7） |
| 消息结构 field 表 | **PARTIAL**（§3） |
| 编码 | **UNKNOWN**（§4） |
| 最新 index/count | **UNKNOWN**（§7） |
| 残留 / 切图 | **UNKNOWN**（§7） |
| 发送函数/参数/频道/编码 | **NEED_IDA**（§6） |
| UI 输入主线 | **NEED_IDA**（§6，禁止键鼠主线） |
| 文档 `chat_service_contract.md` | **READY** |

---

## 14. 相关文件

| 文件 | 关系 |
|------|------|
| [chat_team_contract_requirements.md](chat_team_contract_requirements.md) | R-011 总需求 |
| [player_world_coords.md](player_world_coords.md) | 本地玩家（非聊天） |
| `CONTRACT_BOARD.md` `TeamApi.scan_players` | `sub_61A290` / 名字 |
| `examples/scripts/team_priest_follow.yaml` | 脚本样例 |
| `docs/SCRIPT_COMMANDS.md` | `listen_chat` / `send_chat` |

---

## 15. CE 实机记录

### 15.1 自发（PID 19432，队伍频道，用户自发自显）

**操作：** 用户确认可见 `祭祀,跟我来[-3717,3320]`，队伍频道，角色在图。  
**调试：** CE Windows 原生调试器 + 硬件执行断点。  
**日志：** `logs/r012_chat_onchatmsg.log`

| 断点 | RVA | 命中次数 | 结论 |
|------|-----|----------|------|
| `TCtChatSystem::OnChatMsg` | `0x008130C0` | **0** | 自己发队伍聊天 **不经过** 收包处理 |
| `sub_875F90` (UI 包装) | `0x00475F90` | **0** | 本次未走该包装（可能直连下层） |
| **`sub_7231A0`** (`GUiMessageBoardEx` 加行) | **`0x003231A0`** | **4** | **显示路径确认**；`ECX=this≈0x162195AA` 稳定 |

**`sub_7231A0` 原型（IDA）：**

```c
int __thiscall append_line(char *this /*GUiMessageBoardEx*/, int a2 /*GUtString?*/, int a3, int a4);
// 内部 → sub_41FE80(this, a2, …, a6, a7) 按行写入 message board
```

### 15.2 队友发（PID **39568**，你收，队伍频道）

| 断点 | 命中 | 结论 |
|------|------|------|
| `OnChatMsg` `+8130C0` | **0** | 收队友队伍消息 **仍不经过** `OnChatMsg` |
| `+3231A0` UI 加行 | **2** | **收包显示仍走 UI**；`ECX≈0x1629A60A`（消息板 this） |

**主串（`stack[12]` → `GUtString` @ `0x17320ACA`）：**

| 字段 | 值 |
|------|-----|
| len | **46** |
| data | `0x25B08052` |
| 编码 | **Big5** 整行（含频道/昵称前缀 + 正文，非裸 UTF-16） |

**对 `listen_chat`：** 祭祀/队长监听应 hook **`game_m2.exe+3231A0`**，在栈上找 `GUtString`（`len` 1–128，`data` 可读），再 Big5→UTF-8 + regex；**不要** 只等 `OnChatMsg`。

**待查（IDA）：** 谁在网络层构造 `ChatMsg`；`OnChatMsg` 是否 `*(this+70)==0` 整段跳过，或队伍走 `sub_875F90`→`7231A0` 旁路。

---

## 16. 变更记录

| 日期 | 变更 |
|------|------|
| 2026-05-26 | 初版：IDA 字符串 + `OnChatMsg` 反编译；无 CE RT |
| 2026-05-26 | CE RT：自发队伍 → `+0x3231A0` ×4；`OnChatMsg` 未命中；明文扫描失败 |
| 2026-05-26 | CE RT2：`r012_addmsg2` ×1；`GUtString` @ `291B684A` len=38 data=`290847FA` Big5；`[ESP+4]=1` 为行号 |
| 2026-05-26 | CE RT3：len=34 含 ASCII `[-3717,3320]`；`OnChatMsg` 仍 0 |
| 2026-05-26 | CE RT4 队友发（pid=39568）：`+3231A0`×2；`OnChatMsg`×0；GUt@17320ACA len=46 Big5 整行 |
