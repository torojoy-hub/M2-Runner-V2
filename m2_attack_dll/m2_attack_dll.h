/**
 * m2_attack_dll.h
 *
 * M2 Runner V2 - DLL 内部通道 (攻击 + 内存读取)
 *
 * 攻击调用方式: SetTimer (V3)
 *   1. 管道线程收到 ATTACK 命令后，将参数写入共享内存
 *   2. 设置 pending = REQUEST
 *   3. SetTimer 注册的 TimerProc 在游戏主线程消息循环中自然执行
 *   4. TimerProc 检测到 pending 后，在主线程上下文中调用攻击函数
 *   5. 结果写回共享内存，管道线程轮询检测到完成
 *
 *   优势: 不拦截任何消息，不修改消息流，不会导致游戏卡死
 *
 * 内存读取: 直接在管道线程中执行（无副作用，不需要主线程上下文）
 *
 * 共享内存布局 (M2SharedMem = 44 bytes; file mapping M2_SHARED_MEM_SIZE = 128):
 *   [0:4]   pending           (volatile LONG) attack/quiz/pickup state machine
 *   [4:8]   target_id         (DWORD)
 *   [8:12]  skill_id          (DWORD)
 *   [12:16] flag              (DWORD)
 *   [16:20] result            (int)  attack return value
 *   [20:24] error_code        (DWORD)
 *   [24:28] call_count        (volatile LONG)
 *   [28:32] reserved          (DWORD)
 *   [32:36] pickup_ground_id  (DWORD)
 *   [36:40] pickup_shellcode  (DWORD)
 *   [40:44] use_item_instance (DWORD)
 *   [44:48] quiz_answer       (DWORD)
 *   (bytes 48..127 reserved in mapping)
 */

#ifndef M2_ATTACK_DLL_H
#define M2_ATTACK_DLL_H

#include <windows.h>

/* ---- 协议常量 ---- */

#define M2_PIPE_MAGIC       0x4D32524E
#define M2_PIPE_VERSION     0x00000001

#define M2_CMD_ATTACK           1
#define M2_CMD_PING             2
#define M2_CMD_SHUTDOWN         3
#define M2_CMD_SCAN_MONSTERS    4
#define M2_CMD_READ_PLAYER      5
#define M2_CMD_QUIZ_STATE       6
#define M2_CMD_SCAN_GROUND      7
#define M2_CMD_GROUND_PICKUP    8
#define M2_CMD_SCAN_INVENTORY   9
#define M2_CMD_USE_ITEM_SELF    10
#define M2_CMD_SET_PICKUP_SHELL  11
#define M2_CMD_USE_ITEM_ACTION  12
#define M2_CMD_PF_DUMP          13
#define M2_CMD_READ_QUIZ_CAPTURE 14
#define M2_CMD_QUIZ_SUBMIT      15
#define M2_CMD_QUIZ_FILL_AND_SUBMIT 16
#define M2_CMD_READ_FINGERPRINT    17
#define M2_CMD_MOVE_TO             18
#define M2_CMD_TRADE_SELL          19
#define M2_CMD_TRADE_BUY           20
#define M2_CMD_TRADE_CHECK         21
#define M2_CMD_NPC_REPLY           22
#define M2_CMD_SET_ATTACK_MODE     23
#define M2_CMD_SET_ATTACK_OFFSET   24
#define M2_CMD_SET_RATE_LIMIT      25
#define M2_CMD_ATTACK_DIRECT_NOW   26  /* 直接调用攻击函数（不经过 SetTimer） */

#define M2_STATUS_OK              0
#define M2_STATUS_ERROR           1
#define M2_STATUS_RATE_LIMITED    2
#define M2_STATUS_NOT_READY       3
#define M2_STATUS_NO_QUIZ         4

#define M2_REQ_SIZE          24
#define M2_RSP_SIZE          16
#define M2_MONSTER_DATA_SIZE 68
#define M2_MAX_MONSTERS      256
#define M2_MONSTER_NAME_LEN  36
#define M2_GROUND_ITEM_SIZE  24
#define M2_MAX_GROUND_ITEMS  128

/* 共享内存状态 */
#define M2_PENDING_IDLE             0
#define M2_PENDING_REQUEST          1
#define M2_PENDING_DONE             2
#define M2_PENDING_ERROR            3
#define M2_PENDING_PICKUP_REQUEST   4
#define M2_PENDING_PICKUP_DONE      5
#define M2_PENDING_USE_ITEM_REQUEST 6
#define M2_PENDING_USE_ITEM_DONE    7
#define M2_PENDING_QUIZ_REQUEST     8
#define M2_PENDING_QUIZ_DONE        9

/* 共享内存名 */
#define M2_SHARED_MEM_NAME  "M2RunnerV2_SharedMem_"
#define M2_SHARED_MEM_SIZE  128

/* 攻击函数模式 */
#define M2_ATTACK_MODE_WRAPPER  0  /* 00292F50 __stdcall wrapper (default) */
#define M2_ATTACK_MODE_DIRECT   1  /* 006538B0 thiscall direct (bypass wrapper) */

/* ---- 请求结构 (24 bytes) ---- */

#pragma pack(push, 1)

typedef struct {
    DWORD magic;
    DWORD version;
    DWORD param1;
    DWORD param2;
    DWORD param3;
    DWORD cmd;
} M2Request;

typedef struct {
    DWORD magic;
    DWORD status;
    DWORD result;
    DWORD call_count;
} M2Response;

typedef struct {
    DWORD obj;
    DWORD id;
    DWORD hp;
    DWORD max_hp;
    DWORD level;
    float x;
    float y;
    float z;
    char  name[M2_MONSTER_NAME_LEN];
} M2MonsterData;

/* 答题 Hook 捕获响应 (20 bytes) */
typedef struct {
    DWORD magic;
    DWORD status;
    DWORD a2;
    DWORD a3;
    DWORD op;
    DWORD call_count;
} M2QuizCaptureResponse;

/* READ_FINGERPRINT 响应 */
typedef struct {
    DWORD magic;
    DWORD status;
    char  fp_a4[32];
    char  fp_504[32];
    DWORD call_count;
} M2FingerprintResponse;

typedef struct {
    DWORD magic;
    DWORD status;
    DWORD monster_count;
    DWORD call_count;
} M2ScanResponse;

/* READ_PLAYER 响应 (40 bytes) - #pragma pack(1) 紧凑排列 */
typedef struct {
    DWORD magic;
    DWORD status;
    float player_x;
    float player_y;
    DWORD player_id;
    DWORD hp;          /* 当前 HP */
    DWORD mp;          /* 当前 MP */
    DWORD bean;        /* BEAN 资源 */
    DWORD player_mode; /* 玩家模式 */
    DWORD call_count;
} M2PlayerResponse;

/* 共享内存结构 */
typedef struct {
    volatile LONG pending;    /* 0=idle, 1=pending, 2=done, 3=error, 4=pickup_req, 5=pickup_done, 6=use_item_req, 7=use_item_done */
    DWORD target_id;
    DWORD skill_id;
    DWORD flag;
    int   result;
    DWORD error_code;
    volatile LONG call_count;
    DWORD reserved;
    DWORD pickup_ground_id;   /* 拾取请求的物品ID */
    DWORD pickup_shellcode;   /* 由 Python 用 libmem 写入的 shellcode 地址（0=禁用） */
    DWORD use_item_instance_id; /* 使用物品请求的 instance_id */
    DWORD quiz_answer;          /* 答题提交：要填入的数字 */
} M2SharedMem;

/* QUIZ_STATE 响应 (40 bytes) */
typedef struct {
    DWORD magic;
    DWORD status;
    DWORD active;        /* 1=答题中, 0=无答题 */
    DWORD countdown;     /* 剩余时间秒数 (anti+38C) */
    DWORD retry_count;   /* 剩余次数 */
    DWORD call_count;
    DWORD a2;            /* 最近一次 hook 捕获的 a2 */
    DWORD a3;
    DWORD op;
    DWORD anti_ptr;      /* anti 对象指针 (stage->gameui+478) */
} M2QuizResponse;

/* 地上物品数据 (24 bytes) */
typedef struct {
    DWORD ground_id;
    DWORD config_id;
    float world_x;
    float world_y;
    DWORD dist_sq;       /* 到玩家的距离平方 */
    DWORD unknown;
} M2GroundItemData;

/* SCAN_GROUND 响应 */
typedef struct {
    DWORD magic;
    DWORD status;
    DWORD item_count;
    DWORD call_count;
} M2GroundScanResponse;

/* 背包物品数据 (16 bytes) */
typedef struct {
    DWORD instance_id;
    DWORD config_id;     /* 物品模板ID */
    DWORD count;
    DWORD slot_index;    /* 原始 vector 索引，用于 trade_sell */
} M2InvItemData;

/* SCAN_INVENTORY 响应 */
typedef struct {
    DWORD magic;
    DWORD status;
    DWORD item_count;
    DWORD call_count;
} M2InvScanResponse;

#pragma pack(pop)

/* ---- 攻击函数类型 ---- */
/* Mode 0: wrapper __stdcall(target_id, skill_id, flag) */
typedef int (__stdcall *M2AttackFunc)(DWORD target_id, DWORD skill_id, DWORD flag);
/* Mode 1: direct __stdcall(this, target_id, skill_id, flag)
   Note: game uses thiscall but we call via inline asm to set ECX correctly */
typedef int (__stdcall *M2AttackFunc2)(DWORD target_id, DWORD skill_id, DWORD flag);

/* ---- 内存读取辅助 ---- */

static __inline WORD m2_read_u16(BYTE* addr) {
    return *(WORD*)addr;
}

static __inline DWORD m2_read_u32(BYTE* addr) {
    return *(DWORD*)addr;
}

static __inline float m2_read_float(BYTE* addr) {
    return *(float*)addr;
}

static __inline DWORD m2_read_ptr(BYTE* addr) {
    return *(DWORD*)addr;
}

static __inline void m2_write_u32(BYTE* addr, DWORD value) {
    *(DWORD*)addr = value;
}

static __inline void m2_read_string(BYTE* addr, char* buf, int max_len) {
    memcpy(buf, addr, max_len - 1);
    buf[max_len - 1] = '\0';
    int i;
    for (i = 0; i < max_len - 1; i++) {
        if (buf[i] == '\0') break;
    }
}

/* ---- DLL 导出 ---- */

#ifdef __cplusplus
extern "C" {
#endif

__declspec(dllexport) BOOL M2_StartPipeServer(DWORD pid);
__declspec(dllexport) void M2_StopPipeServer(void);
__declspec(dllexport) BOOL M2_IsRunning(void);
__declspec(dllexport) BOOL M2_SetAttackOffset(DWORD offset);
__declspec(dllexport) void M2_SetRateLimit(DWORD min_interval_ms, DWORD max_per_minute);

#ifdef __cplusplus
}
#endif

#endif /* M2_ATTACK_DLL_H */
