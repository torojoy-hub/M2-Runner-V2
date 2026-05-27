/**
 * m2_attack_dll.h
 *
 * M2 Runner V2 - DLL 内部通道 (攻击 + 内存读取)
 *
 * 攻击 (M2_CMD_ATTACK): 管道线程 inline asm 直调 sub_6538B0，不进 TimerProc。
 * 其它低频改状态命令: 管道线程投递共享内存，TimerProc 在主线程执行。
 *
 * 共享内存 (M2SharedMem):
 *   pending       IDLE | BUSY | DONE | ERROR
 *   command_type  M2_CMD_* (BUSY 时有效)
 *   param1..3     target_id / skill_id / flag 等
 *   result, error_code, call_count
 *   pickup_shellcode, quiz_answer 等辅助字段
 *
 * BUSY 时禁止覆盖未完成请求。超时返回 ERROR 但不重置 BUSY (Timer 完成后变 DONE)。
 *
 * 纯读命令 (SCAN/READ/QUIZ_STATE 等) 仍在 PIPE_THREAD 执行。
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
#define M2_CMD_SET_ATTACK_MODE     23  /* legacy protocol: no-op compatibility */
#define M2_CMD_SET_ATTACK_OFFSET   24  /* legacy protocol: no-op compatibility */
#define M2_CMD_SET_RATE_LIMIT      25
#define M2_CMD_ATTACK_DIRECT_NOW   26  /* legacy combat path: pipe-thread direct */
#define M2_CMD_BUILD_INFO          27  /* read DLL compile/build identity */

#define M2_STATUS_OK              0
#define M2_STATUS_ERROR           1
#define M2_STATUS_RATE_LIMITED    2
#define M2_STATUS_NOT_READY       3
#define M2_STATUS_NO_QUIZ         4
#define M2_STATUS_BUSY            5

#define M2_ERR_NONE               0
#define M2_ERR_TIMEOUT            1
#define M2_ERR_BUSY               2
#define M2_ERR_EXCEPTION          3

#define M2_REQ_SIZE          24
#define M2_RSP_SIZE          16
#define M2_MONSTER_DATA_SIZE 68
#define M2_MAX_MONSTERS      256
#define M2_MONSTER_NAME_LEN  36
#define M2_GROUND_ITEM_SIZE  24
#define M2_MAX_GROUND_ITEMS  128

/* 共享内存状态 (统一队列) */
#define M2_PENDING_IDLE             0
#define M2_PENDING_BUSY             1
#define M2_PENDING_DONE             2
#define M2_PENDING_ERROR            3
/* 兼容旧名 */
#define M2_PENDING_REQUEST          M2_PENDING_BUSY
#define M2_PENDING_PICKUP_REQUEST   M2_PENDING_BUSY
#define M2_PENDING_PICKUP_DONE      M2_PENDING_DONE
#define M2_PENDING_USE_ITEM_REQUEST M2_PENDING_BUSY
#define M2_PENDING_USE_ITEM_DONE    M2_PENDING_DONE
#define M2_PENDING_QUIZ_REQUEST     M2_PENDING_BUSY
#define M2_PENDING_QUIZ_DONE        M2_PENDING_DONE

/* 共享内存名 */
#define M2_SHARED_MEM_NAME  "M2RunnerV2_SharedMem_"
#define M2_SHARED_MEM_SIZE  128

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

/* READ_QUIZ_CAPTURE diag_reason */
#define M2_QUIZ_CAP_OK           0
#define M2_QUIZ_CAP_NO_HOOK      1
#define M2_QUIZ_CAP_NO_NEW       2
#define M2_QUIZ_CAP_INACTIVE     3
#define M2_QUIZ_CAP_ZERO_OPS     4

/* 答题 Hook 捕获响应 (32 bytes) */
typedef struct {
    DWORD magic;
    DWORD status;
    DWORD a2;
    DWORD a3;
    DWORD op;
    DWORD call_count;
    DWORD hook_installed;
    DWORD diag_reason;
} M2QuizCaptureResponse;

/* READ_FINGERPRINT 响应 */
typedef struct {
    DWORD magic;
    DWORD status;
    char  fp_a4[32];
    char  fp_504[32];
    DWORD call_count;
} M2FingerprintResponse;

/* BUILD_INFO response (140 bytes) */
typedef struct {
    DWORD magic;
    DWORD status;
    DWORD call_count;
    char  build_date[16];
    char  build_time[16];
    char  build_file[32];
    char  route[64];
} M2BuildInfoResponse;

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
    volatile LONG pending;       /* M2_PENDING_* */
    DWORD target_id;             /* param1 */
    DWORD skill_id;              /* param2 */
    DWORD flag;                  /* param3 */
    int   result;
    DWORD error_code;
    volatile LONG call_count;
    volatile LONG command_type;  /* M2_CMD_* while BUSY */
    DWORD pickup_ground_id;
    DWORD pickup_shellcode;
    DWORD use_item_instance_id;
    DWORD quiz_answer;
} M2SharedMem;

/* QUIZ_STATE 响应 (44 bytes) */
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
    DWORD hook_installed;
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
__declspec(dllexport) void M2_SetRateLimit(DWORD min_interval_ms, DWORD max_per_minute);

#ifdef __cplusplus
}
#endif

#endif /* M2_ATTACK_DLL_H */
