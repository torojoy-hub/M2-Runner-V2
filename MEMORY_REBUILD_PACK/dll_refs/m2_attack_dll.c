/**
 * m2_attack_dll.c  (V3 - SetTimer 版本)
 *
 * M2 Runner V2 - DLL 内部通道 (攻击 + 内存读取)
 *
 * 攻击调用: SetTimer 方式 (V3 重写)
 *   管道线程收到 ATTACK → 写共享内存 → SetTimer 确保 TimerProc
 *   在游戏主线程中执行 → TimerProc 检测 pending 并执行攻击 → 写回结果
 *
 *   优势: 不拦截任何消息，不修改消息流，游戏不会卡死
 *   原理: SetTimer(hwnd, id, interval, TimerProc) 注册后，
 *         每次游戏主线程 GetMessage/PeekMessage 时自然分发 WM_TIMER，
 *         TimerProc 在主线程上下文中执行，可以安全调用游戏函数
 *
 * 内存读取: 管道线程直接指针操作（零系统调用，无副作用）
 *
 * Compile (32-bit):
 *   cl /nologo /LD /MT /W3 /O2 /D_CRT_SECURE_NO_WARNINGS m2_attack_dll.c /Fe:m2_attack_dll3.dll /link /DEF:m2_attack_dll.def user32.lib
 */

#include "m2_attack_dll.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <tlhelp32.h>
#include <process.h>

/* ================================================================
 *  Memory Offsets (sync with MEMORY_MAP.md)
 * ================================================================ */

#define OFFSET_STAGE_STATIC      0x00E3DEB4
#define OFFSET_CLIENT_STATIC     0x00E438DC
#define OFFSET_PLAYER_X_STATIC   0x00DED268
#define OFFSET_PLAYER_Y_STATIC   0x00DED26C
#define OFFSET_STAGE_MONSTER_SYSTEM  0x44
#define OFFSET_CLIENT_PLAYER_ID  0xA4
#define OFFSET_MONSTER_MAP           0x94
#define OFFSET_MONSTER_MAP_HEAD      0x18
#define OFFSET_MONSTER_MAP_COUNT     0x1C
#define OFFSET_NODE_LEFT     0x00
#define OFFSET_NODE_RIGHT    0x08
#define OFFSET_NODE_ID       0x0C
#define OFFSET_NODE_OBJ      0x10
#define OFFSET_NODE_IS_NIL   0x15
#define OFFSET_OBJ_HP        0x564
#define OFFSET_OBJ_MAX_HP    0x940
#define OFFSET_OBJ_LEVEL     0xA00
#define OFFSET_OBJ_NAME_PTR  0x18C
#define OFFSET_OBJ_WORLD_X   0x2F08
#define OFFSET_OBJ_WORLD_Y   0x2F0C
#define OFFSET_OBJ_WORLD_Z   0x2F10

/* Stage 子系统偏移 (MEMORY_MAP v2) */
#define OFFSET_STAGE_PLAYER_SYSTEM  0x3C
#define OFFSET_STAGE_ACTION_SYSTEM  0x38
#define OFFSET_PLAYER_OBJ           0x10A4
#define OFFSET_PLAYER_HP            0x1838
#define OFFSET_PLAYER_MP            0x1868
#define OFFSET_PLAYER_BEAN          0x10EC
#define OFFSET_PLAYER_MODE          0x320

/* 攻击函数偏移 */
#define ATTACK_WRAPPER_OFFSET   0x00292F50  /* __stdcall wrapper */
#define ATTACK_DIRECT_OFFSET    0x002538B0  /* sub_6538B0 (RVA) */

/* Timer 配置 */
#define M2_TIMER_ID             0x4D325452  /* 'M2TR' */
#define M2_TIMER_INTERVAL_MS    50          /* 50ms 检查一次 pending */

/* ================================================================
 *  New Memory Offsets (MEMORY_MAP v3)
 * ================================================================ */

#define OFFSET_GAME_UI_SYSTEM       0x34   /* stage + 34 = GameUI */
#define OFFSET_ITEM_SYSTEM          0x48   /* stage + 48 = TCtItemSystem */

/* AntiCheat / Quiz */
#define OFFSET_ANTI_OBJECT          0x478  /* [gameui + 478] = anti object */
#define OFFSET_ANTI_COUNTDOWN       0x38C  /* anti + 38C = countdown seconds */
#define OFFSET_ANTI_RETRY           0x374  /* anti + 374 = retry count text object */

/* Ground Item List (itemSys + 118) */
#define OFFSET_GROUND_LIST          0x118
#define OFFSET_GROUND_SENTINEL      0x14   /* container + 14 = sentinel ptr */
#define OFFSET_GROUND_NODE_NEXT     0x00   /* node[0] = next node ptr */
#define OFFSET_GROUND_NODE_ENTRY    0x08   /* node + 8 = GroundItemEntry ptr */

/* GroundItemEntry */
#define OFFSET_GE_GROUND_ID         0x00   /* entry + 0 = server ground id */
#define OFFSET_GE_CONFIG_ID         0x04   /* entry + 4 = template id */
#define OFFSET_GE_VISUAL_HANDLE     0x70   /* entry + 0x70 = visual handle ptr */

/* Visual handle → position */
#define OFFSET_VISUAL_OBJ           0x30   /* handle + 0x30 = object (try first) */
#define OFFSET_VISUAL_OBJ_ALT       0x2C   /* handle + 0x2C = object (fallback) */
#define OFFSET_VISUAL_POS_X         0x88   /* obj + 0x88 = world X */
#define OFFSET_VISUAL_POS_Y         0x8C   /* obj + 0x8C = world Y */

/* Pickup function - direct thiscall (RVA) */
#define ITEM_PICKUP_FUNC            0x006219F0  /* ItemSystem_TakeGroundItem(this, ground_id) */

/* Inventory */
#define OFFSET_INV_VECTOR             0x0A4   /* itemSys + 0A4 = inventory vector */
#define OFFSET_VEC_BEGIN              0x0C    /* vector + 0C = begin ptr */
#define OFFSET_VEC_USED               0x10    /* vector + 10 = used/end ptr */
#define OFFSET_VEC_CAP                0x14    /* vector + 14 = capacity end ptr */
#define ITEM_STRIDE                   0xA8    /* each item is 0xA8 bytes */
#define OFFSET_ITEM_CONFIG_ID         0x08    /* item + 08 = config/template id */
#define OFFSET_ITEM_COUNT             0x12    /* item + 12 = stack count (WORD) */
#define OFFSET_ITEM_INSTANCE_ID       0x04    /* item + 04 = unique instance id */

/* Use item on self function */
#define USE_ITEM_SELF_FUNC            0x006210B0  /* sub_A210B0 (RVA) */
#define USE_ITEM_ACTION_FUNC          0x002538B0  /* sub_6538B0 (RVA) */
#define PF_DUMP_FUNC                  0x00996590  /* sub_D96590 (RVA) */
#define PF_DUMP_FUNC_V2               0x00996800  /* sub_D96800 (RVA) */

/* ================================================================
 *  Global State
 * ================================================================ */

static volatile BOOL  g_running       = FALSE;
static HANDLE         g_pipe_thread   = NULL;
static HMODULE        g_game_base     = NULL;
static DWORD          g_game_size     = 0;
static M2AttackFunc   g_attack_func   = NULL;
static M2AttackFunc2  g_attack_func2  = NULL;  /* thiscall direct */
static DWORD          g_attack_offset = ATTACK_WRAPPER_OFFSET;
static int            g_attack_mode   = M2_ATTACK_MODE_WRAPPER;  /* 0=wrapper, 1=direct */
static DWORD          g_pid           = 0;
static DWORD          g_call_count    = 0;

/* 前向声明 - 导出函数定义在文件末尾，但 handle_client() 中需要调用 */
__declspec(dllexport) BOOL  M2_SetAttackOffset(DWORD offset);
__declspec(dllexport) void  M2_SetAttackMode(int mode);
__declspec(dllexport) void  M2_SetRateLimit(DWORD min_interval_ms, DWORD max_per_minute);

/* Timer (替代 WH_GETMESSAGE hook) */
static HWND           g_game_hwnd     = NULL;
static DWORD          g_main_thread_id = 0;
static UINT_PTR       g_timer_id      = 0;

/* Shared memory for attack dispatch */
static HANDLE         g_shared_mem    = NULL;
static M2SharedMem*   g_shared        = NULL;

/* Rate limit */
static CRITICAL_SECTION g_rate_cs;
static DWORD          g_min_interval_ms  = 800;
static DWORD          g_max_per_minute   = 30;
static DWORD          g_last_attack_tick = 0;
static DWORD          g_minute_start     = 0;
static DWORD          g_minute_count     = 0;

/* Quiz hook state - DLL内直接hook 007498F0 (RVA: 0x003498F0) */
#define QUIZ_HOOK_ADDR          0x003498F0
static BOOL           g_quiz_hook_installed = FALSE;
static BYTE           g_quiz_hook_orig[5];     /* 原始5字节 */
static BYTE*          g_quiz_hook_trampoline = NULL;
static BYTE*          g_quiz_hook_code     = NULL;
static volatile DWORD g_quiz_a2   = 0;
static volatile DWORD g_quiz_a3   = 0;
static volatile DWORD g_quiz_op   = 0;
static volatile BOOL  g_quiz_new  = FALSE;
static volatile DWORD g_quiz_anti = 0;  /* ECX at hook time = anti object */

/* ================================================================
 *  Helpers
 * ================================================================ */

static BOOL find_game_module(void) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, GetCurrentProcessId());
    if (snap == INVALID_HANDLE_VALUE) return FALSE;
    MODULEENTRY32 me;
    me.dwSize = sizeof(MODULEENTRY32);
    if (Module32First(snap, &me)) {
        do {
            if (_stricmp(me.szModule, "game_m2.exe") == 0) {
                g_game_base = me.modBaseAddr;
                g_game_size = me.modBaseSize;
                CloseHandle(snap);
                return TRUE;
            }
        } while (Module32Next(snap, &me));
    }
    CloseHandle(snap);
    return FALSE;
}


static BOOL resolve_attack_func(void) {
    if (!g_game_base && !find_game_module()) return FALSE;
    if (g_attack_mode == M2_ATTACK_MODE_DIRECT) {
        g_attack_func2 = (M2AttackFunc2)((BYTE*)g_game_base + ATTACK_DIRECT_OFFSET);
        return (g_attack_func2 != NULL);
    } else {
        g_attack_func = (M2AttackFunc)((BYTE*)g_game_base + ATTACK_WRAPPER_OFFSET);
        return (g_attack_func != NULL);
    }
}

static BOOL check_rate_limit(void) {
    DWORD now = GetTickCount();
    EnterCriticalSection(&g_rate_cs);
    if (g_last_attack_tick > 0 && (now - g_last_attack_tick) < g_min_interval_ms) {
        LeaveCriticalSection(&g_rate_cs);
        return FALSE;
    }
    if (g_minute_start == 0 || (now - g_minute_start) > 60000) {
        g_minute_start = now;
        g_minute_count = 0;
    }
    if (g_minute_count >= g_max_per_minute) {
        LeaveCriticalSection(&g_rate_cs);
        return FALSE;
    }
    g_last_attack_tick = now;
    g_minute_count++;
    LeaveCriticalSection(&g_rate_cs);
    return TRUE;
}

/* EnumWindows callback to find game window */
static BOOL CALLBACK enum_game_window(HWND hwnd, LPARAM lParam) {
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (pid == g_pid && IsWindowVisible(hwnd)) {
        char title[256];
        title[0] = '\0';
        GetWindowTextA(hwnd, title, sizeof(title));
        if (title[0] != '\0') {
            g_game_hwnd = hwnd;
            return FALSE; /* stop */
        }
    }
    return TRUE; /* continue */
}

/* ================================================================
 *  Diagnostic Log
 * ================================================================ */

static CRITICAL_SECTION g_log_cs;
static FILE* g_log_file = NULL;

static void diag_init(void) {
    InitializeCriticalSection(&g_log_cs);
    char path[512];
    char temp_path[512];
    GetTempPathA(sizeof(temp_path), temp_path);
    _snprintf(path, sizeof(path), "%sm2_attack_diag_%lu.log", temp_path, (unsigned long)g_pid);
    g_log_file = fopen(path, "w");
    if (g_log_file) {
        fprintf(g_log_file, "[DIAG] M2 Attack DLL V3 (SetTimer) Diagnostic Log\n");
        fprintf(g_log_file, "[DIAG] log_path=%s\n", path);
        fprintf(g_log_file, "[DIAG] PID=%lu base=0x%08X attack_offset=0x%08X\n",
                (unsigned long)g_pid, (unsigned)(DWORD_PTR)g_game_base, g_attack_offset);
        fflush(g_log_file);
    } else {
        _snprintf(path, sizeof(path),
                  "C:\\Users\\pc\\Desktop\\GameBot_YOLO_Studio_V1_Full\\GameBot_M2_YOLO_Runner_V1\\RUNNER V2\\m2_attack_diag_%lu.log",
                  (unsigned long)g_pid);
        g_log_file = fopen(path, "w");
        if (g_log_file) {
            fprintf(g_log_file, "[DIAG] M2 Attack DLL V3 (SetTimer) Diagnostic Log (fallback path)\n");
            fprintf(g_log_file, "[DIAG] log_path=%s\n", path);
            fprintf(g_log_file, "[DIAG] PID=%lu base=0x%08X attack_offset=0x%08X\n",
                    (unsigned long)g_pid, (unsigned)(DWORD_PTR)g_game_base, g_attack_offset);
            fflush(g_log_file);
        }
    }
}

static void diag_close(void) {
    if (g_log_file) {
        fprintf(g_log_file, "[DIAG] DLL shutdown total_calls=%lu\n", (unsigned long)g_call_count);
        fclose(g_log_file);
        g_log_file = NULL;
    }
    DeleteCriticalSection(&g_log_cs);
}

static void diag_log(const char* fmt, ...) {
    if (!g_log_file) return;
    EnterCriticalSection(&g_log_cs);
    SYSTEMTIME st;
    GetLocalTime(&st);
    fprintf(g_log_file, "[%02d:%02d:%02d.%03d] ",
            st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    va_list args;
    va_start(args, fmt);
    vfprintf(g_log_file, fmt, args);
    va_end(args);
    fprintf(g_log_file, "\n");
    fflush(g_log_file);
    LeaveCriticalSection(&g_log_cs);
}

/* ================================================================
 *  Quiz Hook (DLL internal: direct JMP at 0x007498F0)
 * ================================================================ */

static void build_quiz_shellcode(BYTE* buf, DWORD trampoline_addr) {
    DWORD addr_a2 = (DWORD)(void*)&g_quiz_a2;
    DWORD addr_a3 = (DWORD)(void*)&g_quiz_a3;
    DWORD addr_op = (DWORD)(void*)&g_quiz_op;
    DWORD addr_new = (DWORD)(void*)&g_quiz_new;
    DWORD addr_anti = (DWORD)(void*)&g_quiz_anti;
    int i = 0;

    /* pushad */
    buf[i++] = 0x60;
    /* mov [g_quiz_anti], ecx */
    buf[i++] = 0x89; buf[i++] = 0x0D;
    *(DWORD*)(buf + i) = addr_anti; i += 4;
    /* mov eax, [esp+24] ; a2 */
    buf[i++] = 0x8B; buf[i++] = 0x44; buf[i++] = 0x24; buf[i++] = 0x24;
    /* mov [g_quiz_a2], eax */
    buf[i++] = 0xA3;
    *(DWORD*)(buf + i) = addr_a2; i += 4;
    /* mov eax, [esp+28] ; a3 */
    buf[i++] = 0x8B; buf[i++] = 0x44; buf[i++] = 0x24; buf[i++] = 0x28;
    /* mov [g_quiz_a3], eax */
    buf[i++] = 0xA3;
    *(DWORD*)(buf + i) = addr_a3; i += 4;
    /* mov eax, [esp+2C] ; op */
    buf[i++] = 0x8B; buf[i++] = 0x44; buf[i++] = 0x24; buf[i++] = 0x2C;
    /* mov [g_quiz_op], eax */
    buf[i++] = 0xA3;
    *(DWORD*)(buf + i) = addr_op; i += 4;
    /* mov byte [g_quiz_new], 1 */
    buf[i++] = 0xC6; buf[i++] = 0x05;
    *(DWORD*)(buf + i) = addr_new; i += 4;
    buf[i++] = 0x01;
    /* popad */
    buf[i++] = 0x61;
    /* jmp trampoline */
    DWORD jmp_off = trampoline_addr - ((DWORD)buf + i + 5);
    buf[i++] = 0xE9;
    *(DWORD*)(buf + i) = jmp_off; i += 4;
}

BOOL install_quiz_hook(void) {
    if (g_quiz_hook_installed) return TRUE;
    if (!g_game_base) return FALSE;

    DWORD target = (DWORD)g_game_base + QUIZ_HOOK_ADDR;
    diag_log("QUIZ_HOOK target=0x%08X", (unsigned int)target);

    __try {
        /* 1. Save original 5 bytes */
        memcpy(g_quiz_hook_orig, (void*)target, 5);

        /* 2. Allocate code (shellcode) */
        g_quiz_hook_code = (BYTE*)VirtualAlloc(NULL, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
        if (!g_quiz_hook_code) { diag_log("QUIZ_HOOK FAIL alloc code"); return FALSE; }

        /* 3. Allocate trampoline (5 bytes original + jmp back) */
        g_quiz_hook_trampoline = (BYTE*)VirtualAlloc(NULL, 16, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
        if (!g_quiz_hook_trampoline) {
            VirtualFree(g_quiz_hook_code, 0, MEM_RELEASE);
            g_quiz_hook_code = NULL;
            diag_log("QUIZ_HOOK FAIL alloc trampoline"); return FALSE;
        }

        /* 4. Build trampoline: original 5 bytes + jmp back to target+5 */
        memcpy(g_quiz_hook_trampoline, g_quiz_hook_orig, 5);
        DWORD jmp_back = (target + 5) - ((DWORD)g_quiz_hook_trampoline + 5 + 5);
        g_quiz_hook_trampoline[5] = 0xE9;
        *(DWORD*)(g_quiz_hook_trampoline + 6) = jmp_back;

        /* 5. Build shellcode at g_quiz_hook_code */
        build_quiz_shellcode(g_quiz_hook_code, (DWORD)g_quiz_hook_trampoline);

        /* 6. Make target page writable and write JMP */
        DWORD old_prot = 0;
        VirtualProtect((void*)target, 5, PAGE_EXECUTE_READWRITE, &old_prot);
        BYTE jmp_inst[5];
        jmp_inst[0] = 0xE9;
        *(DWORD*)(jmp_inst + 1) = (DWORD)g_quiz_hook_code - (target + 5);
        memcpy((void*)target, jmp_inst, 5);
        VirtualProtect((void*)target, 5, old_prot, &old_prot);

        g_quiz_hook_installed = TRUE;
        diag_log("QUIZ_HOOK installed code=0x%08X trampoline=0x%08X",
            (unsigned int)g_quiz_hook_code, (unsigned int)g_quiz_hook_trampoline);
        return TRUE;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("QUIZ_HOOK exception");
        if (g_quiz_hook_code) { VirtualFree(g_quiz_hook_code, 0, MEM_RELEASE); g_quiz_hook_code = NULL; }
        if (g_quiz_hook_trampoline) { VirtualFree(g_quiz_hook_trampoline, 0, MEM_RELEASE); g_quiz_hook_trampoline = NULL; }
        return FALSE;
    }
}

void cleanup_quiz_hook(void) {
    if (!g_quiz_hook_installed) return;
    DWORD target = (DWORD)g_game_base + QUIZ_HOOK_ADDR;
    __try {
        DWORD old_prot = 0;
        VirtualProtect((void*)target, 5, PAGE_EXECUTE_READWRITE, &old_prot);
        memcpy((void*)target, g_quiz_hook_orig, 5);
        VirtualProtect((void*)target, 5, old_prot, &old_prot);
    } __except(EXCEPTION_EXECUTE_HANDLER) {}
    if (g_quiz_hook_code) { VirtualFree(g_quiz_hook_code, 0, MEM_RELEASE); g_quiz_hook_code = NULL; }
    if (g_quiz_hook_trampoline) { VirtualFree(g_quiz_hook_trampoline, 0, MEM_RELEASE); g_quiz_hook_trampoline = NULL; }
    g_quiz_hook_installed = FALSE;
    g_quiz_a2 = 0; g_quiz_a3 = 0; g_quiz_op = 0; g_quiz_new = FALSE; g_quiz_anti = 0;
    diag_log("QUIZ_HOOK cleanup");
}

/* 写入答案到 GUiIMEEdit 缓冲区 + 提交
   参数: answer_int — 要填入的答案数字
   核心问题：GUiIMEEdit 用 IME 输入，键盘模拟写不进缓冲区。
   改为 DLL 直接写内存。 */
#define QUIZ_CONFIRM_FUNC 0x00349720  /* sub_749720 (RVA) */

/* 尝试写入 edit 控件文本缓冲区 */
static void write_edit_string(DWORD edit_obj, const wchar_t* text) {
    if (!edit_obj || !text) return;
    size_t len = wcslen(text);
    size_t bytes = (len + 1) * sizeof(wchar_t);
    __try {
        /* 尝试常见偏移: +8 (指针指向缓冲区), +0x30 (指针), +0x3C (内联) */
        BYTE* candidates[] = {
            (BYTE*)(edit_obj + 0x08),
            (BYTE*)(edit_obj + 0x30),
            (BYTE*)(edit_obj + 0x3C),
        };
        int tried;
        for (tried = 0; tried < 3; tried++) {
            DWORD ptr = *(DWORD*)candidates[tried];
            if (ptr && ptr > 0x10000 && ptr < 0x80000000) {
                /* 这是个指针——尝试写入指向的缓冲区 */
                memcpy((void*)(DWORD_PTR)ptr, text, bytes);
                diag_log("QUIZ_FILL write via offset+%02X ptr=0x%08X text=%S",
                    (unsigned int)(candidates[tried] - (BYTE*)edit_obj),
                    (unsigned int)ptr, text);
                return;
            }
        }
        /* 没有有效指针——尝试直接内联写 */
        memcpy((void*)(edit_obj + 0x08), text, bytes);
        diag_log("QUIZ_FILL inline write offset+0x08");
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("QUIZ_FILL write exception");
    }
}

static void call_quiz_fill_and_submit(DWORD answer_val) {
    if (!g_game_base || !g_quiz_anti) { diag_log("QUIZ_FILL no anti"); return; }
    DWORD anti = g_quiz_anti;
    DWORD edit_obj = 0;
    DWORD control_id = 0;
    __try {
        edit_obj = *(DWORD*)(anti + 0x384);
        control_id = *(DWORD*)(anti + 0x388);
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("QUIZ_FILL read fields exception"); return;
    }
    if (!edit_obj) { diag_log("QUIZ_FILL no edit_obj"); return; }

    /* 将答案数字转为宽字符串 */
    wchar_t answer_wstr[32];
    swprintf_s(answer_wstr, 32, L"%d", (int)answer_val);
    diag_log("QUIZ_FILL anti=0x%08X edit=0x%08X cid=0x%08X answer=%S",
        (unsigned int)anti, (unsigned int)edit_obj, (unsigned int)control_id, answer_wstr);

    /* 写入 edit 缓冲区 */
    write_edit_string(edit_obj, answer_wstr);

    /* 调用确认提交 */
    DWORD func_addr = (DWORD)g_game_base + QUIZ_CONFIRM_FUNC;
    __try {
        __asm {
            mov ecx, anti
            push control_id
            mov eax, func_addr
            call eax
        }
        diag_log("QUIZ_FILL submit ok");
        g_quiz_anti = 0;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("QUIZ_FILL submit exception");
    }
}

/* ================================================================
 *  SetTimer - TimerProc (替代 WH_GETMESSAGE hook)
 *
 *  原理:
 *    SetTimer(hwnd, id, interval, TimerProc) 注册定时器后，
 *    Windows 在消息循环中自动插入 WM_TIMER 消息。
 *    TimerProc 作为回调在主线程中被调用，与普通窗口过程一样。
 *    不会拦截/修改任何其他消息，不会导致卡死。
 *
 *    当没有 pending 攻击请求时，TimerProc 只是检查一下就返回，
 *    开销极小（每 50ms 一次 InterlockedCompareExchange）。
 * ================================================================ */

static void CALLBACK attack_timer_proc(HWND hwnd, UINT uMsg, UINT_PTR idEvent, DWORD dwTime) {
    (void)hwnd;
    (void)uMsg;
    (void)idEvent;
    (void)dwTime;

    if (!g_shared) return;
    if (!g_attack_func && !g_attack_func2) return;

    /* 原子检查是否有 pending 攻击请求 */
    LONG pending = InterlockedCompareExchange(&g_shared->pending, M2_PENDING_IDLE, M2_PENDING_REQUEST);
    if (pending == M2_PENDING_REQUEST) {
        /* 攻击请求 - 继续执行下面的攻击逻辑 */
    } else {
        /* 检查拾取请求 */
        pending = InterlockedCompareExchange(&g_shared->pending, M2_PENDING_IDLE, M2_PENDING_PICKUP_REQUEST);
        if (pending != M2_PENDING_PICKUP_REQUEST) goto check_use_item_request;

        DWORD gid = g_shared->pickup_ground_id;
        diag_log("TIMER_PICKUP_START gid=%08X shellcode=%p",
                 (unsigned long)gid, (void*)(ULONG_PTR)g_shared->pickup_shellcode);
        int ret = 0;
        if (g_shared->pickup_shellcode) {
            /* libmem 方案：调用由 Python 写入的 shellcode */
            __try {
                typedef int (__stdcall *PickupFunc)(DWORD gid);
                PickupFunc func = (PickupFunc)(ULONG_PTR)g_shared->pickup_shellcode;
                ret = func(gid);
                diag_log("TIMER_PICKUP_SHELLCODE gid=%08X ret=%d", (unsigned long)gid, ret);
            } __except(EXCEPTION_EXECUTE_HANDLER) {
                diag_log("TIMER_PICKUP_SHELLCODE_EXCEPTION gid=%08X code=%08X",
                         (unsigned long)gid, (unsigned long)GetExceptionCode());
            }
        } else {
            /* 旧方案：自行读取 stage/itemSys 并调用 */
            __try {
                DWORD itemSys = 0;
                DWORD stage = 0;
                if (g_game_base) {
                    stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
                    if (stage) itemSys = m2_read_ptr((BYTE*)(stage + OFFSET_ITEM_SYSTEM));
                }
                if (itemSys && g_game_base) {
                    DWORD func_addr = (DWORD)((BYTE*)g_game_base + ITEM_PICKUP_FUNC);
                    __asm {
                        mov ecx, itemSys
                        push gid
                        call func_addr
                        mov ret, eax
                    }
                    diag_log("TIMER_PICKUP_ASM gid=%08X ret=%d", (unsigned long)gid, ret);
                }
            } __except(EXCEPTION_EXECUTE_HANDLER) {
                diag_log("TIMER_PICKUP_ASM_EXCEPTION gid=%08X code=%08X",
                         (unsigned long)gid, (unsigned long)GetExceptionCode());
            }
        }
        g_shared->result = ret;
        InterlockedExchange(&g_shared->pending, M2_PENDING_PICKUP_DONE);
        return;
    }

    /* 检查使用物品请求 */
check_use_item_request:
    pending = InterlockedCompareExchange(&g_shared->pending, M2_PENDING_IDLE, M2_PENDING_USE_ITEM_REQUEST);
    if (pending == M2_PENDING_USE_ITEM_REQUEST) {
        DWORD iid = g_shared->use_item_instance_id;
        diag_log("TIMER_USE_ITEM_START instance_id=0x%08X", (unsigned long)iid);
        int ret = 0;
        __try {
            if (g_game_base) {
                /* thiscall: ecx=itemSys, push instance_id, call 0x00620920 */
                DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
                DWORD itemSys = 0;
                if (stage) itemSys = m2_read_ptr((BYTE*)(stage + 0x48));
                if (itemSys) {
                    DWORD func_addr = (DWORD)((BYTE*)g_game_base + 0x00620920);
                    __asm {
                        mov ecx, itemSys
                        push iid
                        call func_addr
                        mov ret, eax
                    }
                    diag_log("TIMER_USE_ITEM instance_id=0x%08X ret=%d", (unsigned long)iid, ret);
                }
            }
        } __except(EXCEPTION_EXECUTE_HANDLER) {
            diag_log("TIMER_USE_ITEM_EXCEPTION instance_id=0x%08X code=0x%08X",
                     (unsigned long)iid, (unsigned long)GetExceptionCode());
            ret = 0;
        }
        g_shared->result = ret;
        InterlockedExchange(&g_shared->pending, M2_PENDING_USE_ITEM_DONE);
        return;
    }

    /* 没有任何 pending 请求 → 直接返回，不执行攻击 */
    return;

    /* 有攻击请求 → 执行攻击 */
    DWORD tid = g_shared->target_id;
    DWORD sid = g_shared->skill_id;
    DWORD flg = g_shared->flag;
    DWORD tick_before = GetTickCount();
    DWORD main_tid = GetCurrentThreadId();

    diag_log("TIMER_ATTACK_START target=%lu skill=%lu flag=%lu timer_tid=%lu call#=%lu mode=%s",
             (unsigned long)tid, (unsigned long)sid, (unsigned long)flg,
             (unsigned long)main_tid, (unsigned long)g_call_count + 1,
             g_attack_mode == M2_ATTACK_MODE_DIRECT ? "DIRECT" : "WRAPPER");

    /*
     * 连点机制 (Rapid-Fire):
     * 当 skill_id=0 && flag=0 (普攻) 时，连续调用 3 次攻击函数，
     * 提高攻击触发成功率。
     */
    int rapid_fire = (sid == 0 && flg == 0) ? 3 : 1;
    int last_ret = 0;
    DWORD rapid_start = tick_before;

    __try {
        for (int i = 0; i < rapid_fire; i++) {
            int ret = 0;
            if (g_attack_mode == M2_ATTACK_MODE_DIRECT && g_attack_func2) {
                /* thiscall direct: need action_system as this pointer (ECX) */
                DWORD stage = 0;
                if (g_game_base) stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
                DWORD action_system = stage ? m2_read_ptr((BYTE*)(stage + OFFSET_STAGE_ACTION_SYSTEM)) : 0;
                if (!action_system) {
                    diag_log("DIRECT_ATTACK: action_system is NULL, fallback to WRAPPER");
                    ret = g_attack_func(tid, sid, flg);
                } else {
                    DWORD func_addr = (DWORD)g_attack_func2;
                    __asm {
                        mov ecx, action_system
                        push flg
                        push sid
                        push tid
                        call func_addr
                        mov ret, eax
                    }
                }
            } else {
                ret = g_attack_func(tid, sid, flg);
            }
            last_ret = ret;

            if (i < rapid_fire - 1) {
                /* 连点之间间隔 50ms，让游戏有时间处理 */
                Sleep(50);
            }
        }
        DWORD tick_after = GetTickCount();
        DWORD elapsed = tick_after - tick_before;

        g_shared->result = last_ret;
        InterlockedExchange(&g_shared->pending, M2_PENDING_DONE);

        if (rapid_fire > 1) {
            diag_log("TIMER_ATTACK_RAPID target=%lu ret=%d elapsed=%lums calls=%d call#=%lu",
                     (unsigned long)tid, last_ret, (unsigned long)elapsed, rapid_fire,
                     (unsigned long)g_call_count + 1);
        } else {
            diag_log("TIMER_ATTACK_OK target=%lu ret=%d elapsed=%lums call#=%lu",
                     (unsigned long)tid, last_ret, (unsigned long)elapsed,
                     (unsigned long)g_call_count + 1);
        }

        if (elapsed > 500) {
            diag_log("WARNING: attack took %lums (threshold 500ms)", (unsigned long)elapsed);
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        DWORD tick_after = GetTickCount();
        DWORD elapsed = tick_after - tick_before;
        DWORD exc_code = GetExceptionCode();

        g_shared->error_code = exc_code;
        InterlockedExchange(&g_shared->pending, M2_PENDING_ERROR);

        diag_log("TIMER_ATTACK_EXCEPTION target=%lu code=0x%08X elapsed=%lums call#=%lu",
                 (unsigned long)tid, (unsigned long)exc_code, (unsigned long)elapsed,
                 (unsigned long)g_call_count + 1);
    }

    InterlockedIncrement(&g_shared->call_count);
    InterlockedIncrement(&g_call_count);
}

/* 安装定时器 (替代 install_hook) */
static BOOL install_timer(void) {
    if (g_timer_id) return TRUE;

    /* 找游戏主窗口 */
    g_game_hwnd = NULL;
    EnumWindows(enum_game_window, 0);
    if (!g_game_hwnd) {
        diag_log("TIMER: failed to find game window");
        return FALSE;
    }

    g_main_thread_id = GetWindowThreadProcessId(g_game_hwnd, NULL);
    if (!g_main_thread_id) {
        diag_log("TIMER: failed to get main thread id");
        return FALSE;
    }

    /*
     * SetTimer(hwnd, id, interval, TimerProc)
     *
     * hwnd: 关联到游戏主窗口，确保 WM_TIMER 在主线程消息循环中分发
     * TimerProc: 直接指定回调函数，不经过窗口过程
     * interval: 50ms - 足够快响应攻击请求，又不会占用太多 CPU
     *
     * 关键: SetTimer 不修改消息流，只是在消息队列中插入 WM_TIMER。
     * 游戏原有消息处理完全不受影响。
     */
    g_timer_id = SetTimer(g_game_hwnd, M2_TIMER_ID, M2_TIMER_INTERVAL_MS, attack_timer_proc);

    if (g_timer_id) {
        diag_log("TIMER: installed hwnd=0x%08X main_tid=%lu timer_id=%lu interval=%dms",
                 (unsigned)(DWORD_PTR)g_game_hwnd, (unsigned long)g_main_thread_id,
                 (unsigned long)g_timer_id, M2_TIMER_INTERVAL_MS);
    } else {
        diag_log("TIMER: SetTimer FAILED err=%lu", (unsigned long)GetLastError());
    }

    return (g_timer_id != 0);
}

/* 移除定时器 (替代 remove_hook) */
static void remove_timer(void) {
    if (g_timer_id && g_game_hwnd) {
        KillTimer(g_game_hwnd, g_timer_id);
        diag_log("TIMER: removed timer_id=%lu", (unsigned long)g_timer_id);
        g_timer_id = 0;
    }
}

/* ================================================================
 *  Shared Memory
 * ================================================================ */

static BOOL create_shared_mem(void) {
    char name[128];
    _snprintf(name, sizeof(name), "%s%lu", M2_SHARED_MEM_NAME, (unsigned long)g_pid);

    g_shared_mem = CreateFileMappingA(
        INVALID_HANDLE_VALUE, NULL,
        PAGE_READWRITE,
        0, M2_SHARED_MEM_SIZE,
        name
    );

    if (!g_shared_mem) return FALSE;

    g_shared = (M2SharedMem*)MapViewOfFile(
        g_shared_mem,
        FILE_MAP_ALL_ACCESS,
        0, 0, M2_SHARED_MEM_SIZE
    );

    if (!g_shared) {
        CloseHandle(g_shared_mem);
        g_shared_mem = NULL;
        return FALSE;
    }

    memset(g_shared, 0, sizeof(M2SharedMem));
    return TRUE;
}

static void destroy_shared_mem(void) {
    if (g_shared) {
        UnmapViewOfFile(g_shared);
        g_shared = NULL;
    }
    if (g_shared_mem) {
        CloseHandle(g_shared_mem);
        g_shared_mem = NULL;
    }
}

/* ================================================================
 *  Memory Read Functions (direct pointer, zero syscalls)
 * ================================================================ */

static BOOL read_player_data(float* out_x, float* out_y, DWORD* out_id,
                              DWORD* out_hp, DWORD* out_mp, DWORD* out_bean, DWORD* out_mode) {
    if (!g_game_base) return FALSE;

    __try {
        float px = m2_read_float((BYTE*)g_game_base + OFFSET_PLAYER_X_STATIC);
        float py = m2_read_float((BYTE*)g_game_base + OFFSET_PLAYER_Y_STATIC);
        if (!isfinite(px) || !isfinite(py)) return FALSE;
        if (fabs(px) > 100000.0f || fabs(py) > 100000.0f) return FALSE;
        *out_x = px;
        *out_y = py;

        DWORD client_ptr = m2_read_ptr((BYTE*)g_game_base + OFFSET_CLIENT_STATIC);
        *out_id = client_ptr ? m2_read_u32((BYTE*)client_ptr + OFFSET_CLIENT_PLAYER_ID) : 0;

        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (stage) {
            DWORD player_system = m2_read_ptr((BYTE*)(stage + OFFSET_STAGE_PLAYER_SYSTEM));
            if (player_system) {
                DWORD player_obj = m2_read_ptr((BYTE*)(player_system + OFFSET_PLAYER_OBJ));
                if (player_obj) {
                    *out_hp   = m2_read_u32((BYTE*)(player_obj + OFFSET_PLAYER_HP));
                    *out_mp   = m2_read_u32((BYTE*)(player_obj + OFFSET_PLAYER_MP));
                    *out_bean = m2_read_u32((BYTE*)(player_obj + OFFSET_PLAYER_BEAN));
                    *out_mode = m2_read_u32((BYTE*)(player_obj + OFFSET_PLAYER_MODE));
                    return TRUE;
                }
            }
        }

        *out_hp = 0;
        *out_mp = 0;
        *out_bean = 0;
        *out_mode = 0;
        return TRUE;

    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return FALSE;
    }
}

static BOOL read_monster_node(DWORD node, M2MonsterData* out) {
    if (!node) return FALSE;
    __try {
        BYTE is_nil = *(BYTE*)(node + OFFSET_NODE_IS_NIL);
        if (is_nil != 0) return FALSE;
        DWORD monster_id = m2_read_u32((BYTE*)(node + OFFSET_NODE_ID));
        DWORD obj = m2_read_ptr((BYTE*)(node + OFFSET_NODE_OBJ));
        if (!monster_id || !obj) return FALSE;
        out->id = monster_id;
        out->obj = obj;
        out->hp = m2_read_u32((BYTE*)(obj + OFFSET_OBJ_HP));
        out->max_hp = m2_read_u32((BYTE*)(obj + OFFSET_OBJ_MAX_HP));
        out->level = m2_read_u32((BYTE*)(obj + OFFSET_OBJ_LEVEL));
        out->x = m2_read_float((BYTE*)(obj + OFFSET_OBJ_WORLD_X));
        out->y = m2_read_float((BYTE*)(obj + OFFSET_OBJ_WORLD_Y));
        out->z = m2_read_float((BYTE*)(obj + OFFSET_OBJ_WORLD_Z));
        if (!isfinite(out->x) || !isfinite(out->y)) return FALSE;
        if (fabs(out->x) > 100000.0f || fabs(out->y) > 100000.0f) return FALSE;
        out->name[0] = '\0';
        DWORD name_ptr = m2_read_ptr((BYTE*)(obj + OFFSET_OBJ_NAME_PTR));
        if (name_ptr) m2_read_string((BYTE*)name_ptr, out->name, M2_MONSTER_NAME_LEN);
        return TRUE;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return FALSE;
    }
}

typedef struct {
    M2MonsterData* items;
    DWORD count;
    DWORD max;
    DWORD* visited;
    DWORD visited_count;
    DWORD visited_max;
    int depth;  /* 当前递归深度，防栈溢出 */
} TreeWalkCtx;

static void walk_tree(DWORD node, TreeWalkCtx* ctx) {
    if (!node || ctx->count >= ctx->max) return;
    if (ctx->depth > 500) return;  /* 防止递归过深导致栈溢出 */
    DWORD i;
    for (i = 0; i < ctx->visited_count; i++) {
        if (ctx->visited[i] == node) return;
    }
    if (ctx->visited_count < ctx->visited_max)
        ctx->visited[ctx->visited_count++] = node;

    ctx->depth++;
    DWORD left = m2_read_ptr((BYTE*)(node + OFFSET_NODE_LEFT));
    if (left) walk_tree(left, ctx);

    M2MonsterData md;
    memset(&md, 0, sizeof(md));
    if (read_monster_node(node, &md)) {
        int dup = 0;
        DWORD j;
        for (j = 0; j < ctx->count; j++) {
            if (ctx->items[j].id == md.id && md.id != 0) { dup = 1; break; }
        }
        if (!dup && ctx->count < ctx->max)
            ctx->items[ctx->count++] = md;
    }

    DWORD right = m2_read_ptr((BYTE*)(node + OFFSET_NODE_RIGHT));
    if (right) walk_tree(right, ctx);
    ctx->depth--;
}

static DWORD scan_monster_tree(M2MonsterData* out_items, DWORD max_items) {
    if (!g_game_base) return 0;
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) return 0;
        DWORD monster_system = m2_read_ptr((BYTE*)(stage + OFFSET_STAGE_MONSTER_SYSTEM));
        if (!monster_system) return 0;
        DWORD monster_map = monster_system + OFFSET_MONSTER_MAP;
        DWORD head = m2_read_ptr((BYTE*)(monster_map + OFFSET_MONSTER_MAP_HEAD));
        if (!head) return 0;
        DWORD root = m2_read_ptr((BYTE*)(head + 4));
        if (!root) return 0;
        DWORD visited_buf[1024];
        TreeWalkCtx ctx;
        ctx.items = out_items;
        ctx.count = 0;
        ctx.max = max_items;
        ctx.visited = visited_buf;
        ctx.visited_count = 0;
        ctx.visited_max = 1024;
        ctx.depth = 0;
        walk_tree(root, &ctx);
        return ctx.count;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

/* ================================================================
 *  Attack via Timer (shared memory + SetTimer)
 *
 *  管道线程收到 ATTACK 命令后:
 *  1. 写参数到共享内存
 *  2. 设置 pending = REQUEST
 *  3. 轮询等待 TimerProc 在主线程中执行完毕
 *
 *  不需要 PostMessage 唤醒 - SetTimer 已经在消息循环中，
 *  最多 50ms 后 TimerProc 就会被调用。
 * ================================================================ */

static int attack_via_timer(DWORD target_id, DWORD skill_id, DWORD flag,
                            DWORD timeout_ms, int* result_out) {
    if (!g_shared || !g_game_hwnd) return M2_STATUS_NOT_READY;
    if (!g_attack_func && !resolve_attack_func()) return M2_STATUS_NOT_READY;
    if (!check_rate_limit()) return M2_STATUS_RATE_LIMITED;

    /* 写参数到共享内存 */
    g_shared->target_id = target_id;
    g_shared->skill_id = skill_id;
    g_shared->flag = flag;
    g_shared->result = 0;
    g_shared->error_code = 0;

    /* 内存屏障 */
    MemoryBarrier();

    /* 设置 pending 标志 → TimerProc 会检测到并执行 */
    InterlockedExchange(&g_shared->pending, M2_PENDING_REQUEST);

    diag_log("ATTACK_SUBMIT target=%lu skill=%lu flag=%lu (waiting for timer)",
             (unsigned long)target_id, (unsigned long)skill_id, (unsigned long)flag);

    /* 轮询等待结果 (最多 timeout_ms) */
    DWORD start = GetTickCount();
    while (1) {
        LONG state = InterlockedCompareExchange(&g_shared->pending, 0, 0);
        if (state == M2_PENDING_DONE) {
            *result_out = g_shared->result;
            return M2_STATUS_OK;
        }
        if (state == M2_PENDING_ERROR) {
            *result_out = 0;
            return M2_STATUS_ERROR;
        }
        if (GetTickCount() - start > timeout_ms) {
            /* 超时 - 重置 pending */
            InterlockedExchange(&g_shared->pending, M2_PENDING_IDLE);
            diag_log("ATTACK_TIMEOUT target=%lu after %lums", (unsigned long)target_id, (unsigned long)timeout_ms);
            return M2_STATUS_ERROR;
        }
        Sleep(1); /* 1ms 轮询 */
    }
}

/* ================================================================
 *  Quiz / AntiCheat State
 * ================================================================ */

static BOOL read_quiz_state(DWORD* out_active, DWORD* out_countdown, DWORD* out_retry) {
    if (!g_game_base) return FALSE;
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);  // 00E3DEB4
        if (!stage) return FALSE;
        DWORD gameui = m2_read_ptr((BYTE*)(stage + 0x34));                     // stage+34
        if (!gameui) return FALSE;
        DWORD anti = m2_read_ptr((BYTE*)(gameui + 0x478));                     // gameui+478
        if (!anti) return FALSE;
        DWORD cd = m2_read_u32((BYTE*)(anti + 0x38C));                         // anti+38C countdown
        *out_active = (cd > 0) ? 1 : 0;
        *out_countdown = cd;
        *out_retry = 0;
        return TRUE;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return FALSE;
    }
}

/* ================================================================
 *  Ground Item / Pickup
 * ================================================================ */

static BOOL read_item_system(DWORD* out_item_sys) {
    if (!g_game_base) return FALSE;
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) return FALSE;
        DWORD itemSys = m2_read_ptr((BYTE*)(stage + OFFSET_ITEM_SYSTEM));
        if (!itemSys) return FALSE;
        *out_item_sys = itemSys;
        return TRUE;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return FALSE;
    }
}

static DWORD scan_ground_items(M2GroundItemData* out_items, DWORD max_items) {
    DWORD itemSys = 0;
    if (!read_item_system(&itemSys)) {
        diag_log("SCAN_GROUND: read_item_system FAILED");
        return 0;
    }
    __try {
        BYTE* container = (BYTE*)(itemSys + OFFSET_GROUND_LIST);
        BYTE* sentinel = (BYTE*)m2_read_ptr(container + OFFSET_GROUND_SENTINEL);
        if (!sentinel) {
            diag_log("SCAN_GROUND: sentinel NULL itemSys=%p", (void*)itemSys);
            return 0;
        }

        /* 获取玩家世界坐标用于距离计算 */
        float px = m2_read_float((BYTE*)g_game_base + OFFSET_PLAYER_X_STATIC);
        float py = m2_read_float((BYTE*)g_game_base + OFFSET_PLAYER_Y_STATIC);

        BYTE* node = (BYTE*)m2_read_ptr(sentinel + OFFSET_GROUND_NODE_NEXT);
        DWORD count = 0;
        DWORD visit[1024];
        DWORD vc = 0;

        diag_log("SCAN_GROUND: sentinel=%p first_node=%p player=(%.1f,%.1f)",
                 (void*)sentinel, (void*)node, px, py);

        while (node && node != sentinel && count < max_items && vc < 1024) {
            /* cycle check */
            DWORD i;
            for (i = 0; i < vc; i++) {
                if (visit[i] == (DWORD)node) { node = NULL; break; }
            }
            if (!node) break;
            visit[vc++] = (DWORD)node;

            /* entry 在 node+8 内联存储，不是指针！ */
             BYTE* entry = (BYTE*)node + OFFSET_GROUND_NODE_ENTRY;
             if (entry) {
                 DWORD gid = 0;
                 __try { gid = m2_read_u32(entry + OFFSET_GE_GROUND_ID); }
                 __except(EXCEPTION_EXECUTE_HANDLER) {
                     diag_log("SCAN_GROUND: EXCEPTION reading entry+0 entry=%p SKIP", (void*)entry);
                     __try { node = (BYTE*)m2_read_ptr(node + OFFSET_GROUND_NODE_NEXT); }
                     __except(EXCEPTION_EXECUTE_HANDLER) { node = NULL; }
                     continue;
                 }
                if (gid) {
                    out_items[count].ground_id = gid;
                    __try { out_items[count].config_id = m2_read_u32(entry + OFFSET_GE_CONFIG_ID); }
                    __except(EXCEPTION_EXECUTE_HANDLER) { out_items[count].config_id = 0; }
                    /* 解析世界坐标 */
                    DWORD vh = 0;
                    __try { vh = m2_read_ptr(entry + OFFSET_GE_VISUAL_HANDLE); }
                    __except(EXCEPTION_EXECUTE_HANDLER) { vh = 0; }
                    float ix = 0, iy = 0;
                    if (vh) {
                        DWORD obj = 0;
                        __try { obj = m2_read_ptr((BYTE*)vh + OFFSET_VISUAL_OBJ); }
                        __except(EXCEPTION_EXECUTE_HANDLER) { obj = 0; }
                        if (!obj) {
                            __try { obj = m2_read_ptr((BYTE*)vh + OFFSET_VISUAL_OBJ_ALT); }
                            __except(EXCEPTION_EXECUTE_HANDLER) { obj = 0; }
                        }
                        if (obj) {
                            __try {
                                ix = m2_read_float((BYTE*)obj + OFFSET_VISUAL_POS_X);
                                iy = m2_read_float((BYTE*)obj + OFFSET_VISUAL_POS_Y);
                            } __except(EXCEPTION_EXECUTE_HANDLER) { }
                        }
                    }
                    out_items[count].world_x = ix;
                    out_items[count].world_y = iy;
                    if (count == 0) {
                        diag_log("SCAN_GROUND: first_item gid=%08X item_pos=(%.1f,%.1f) px=%.1f py=%.1f",
                                 gid, ix, iy, px, py);
                    }
                    float dx = ix - px;
                    float dy = iy - py;
                    out_items[count].dist_sq = (DWORD)(dx * dx + dy * dy);
                    out_items[count].unknown = 0;
                    count++;
                }
            }
            __try { node = (BYTE*)m2_read_ptr(node + OFFSET_GROUND_NODE_NEXT); }
            __except(EXCEPTION_EXECUTE_HANDLER) {
                diag_log("SCAN_GROUND: EXCEPTION reading next node=%p", (void*)node);
                node = NULL; break;
            }
        }
        diag_log("SCAN_GROUND: done count=%u", count);
        return count;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("SCAN_GROUND: EXCEPTION");
        return 0;
    }
}

/* 用 CreateThread 在工作线程中调用 SendGrabItem，而非 pipe 线程 */
#define ITEM_PICKUP_SEND_FUNC           0x00621ED0  /* sub_A21ED0 (RVA) */

struct PickupThreadParam {
    DWORD gid;
    DWORD base;
};

static DWORD WINAPI pickup_worker_thread(LPVOID param) {
    struct PickupThreadParam* p = (struct PickupThreadParam*)param;
    DWORD gid = p->gid;
    BYTE* game_base = (BYTE*)(DWORD_PTR)p->base;
    __try {
        DWORD stage = m2_read_ptr(game_base + OFFSET_STAGE_STATIC);
        if (!stage) return 0;
        DWORD itemSys = m2_read_ptr((BYTE*)(stage + 0x48));
        if (!itemSys) return 0;

        DWORD func_addr = (DWORD)(game_base + ITEM_PICKUP_SEND_FUNC);
        diag_log("PICKUP_WORKER gid=%08X itemSys=0x%08X func=0x%08X",
            (unsigned int)gid, (unsigned int)itemSys, (unsigned int)func_addr);
        int ret = 0;
        __asm {
            mov ecx, itemSys
            push gid
            mov eax, func_addr
            call eax
            mov ret, eax
        }
        diag_log("PICKUP_WORKER gid=%08X ret=%d", (unsigned int)gid, ret);
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("PICKUP_WORKER_EXCEPTION gid=%08X", (unsigned int)gid);
    }
    return 0;
}

static void call_ground_pickup(DWORD ground_id) {
    if (!g_game_base) { diag_log("PICKUP no base"); return; }
    struct PickupThreadParam p;
    p.gid = ground_id;
    p.base = (DWORD)(DWORD_PTR)g_game_base;
    HANDLE h = CreateThread(NULL, 0, pickup_worker_thread, &p, 0, NULL);
    if (h) {
        WaitForSingleObject(h, 5000);
        CloseHandle(h);
    } else {
        diag_log("PICKUP CreateThread FAIL");
    }
}

/* ================================================================
 *  Inventory / Supply
 * ================================================================ */

static DWORD scan_inventory(M2InvItemData* out_items, DWORD max_items) {
    DWORD itemSys = 0;
    if (!read_item_system(&itemSys)) return 0;
    __try {
        BYTE* vec = (BYTE*)(itemSys + OFFSET_INV_VECTOR);
        BYTE* begin = (BYTE*)m2_read_ptr(vec + OFFSET_VEC_BEGIN);
        BYTE* used  = (BYTE*)m2_read_ptr(vec + OFFSET_VEC_USED);
        if (!begin || !used || used <= begin) return 0;
        DWORD max_slots = (DWORD)((used - begin) / ITEM_STRIDE);
        if (max_slots > max_items) max_slots = max_items;
        DWORD count = 0;
        DWORD slot_index = 0;  /* 原始 vector index */
        BYTE* ptr = begin;
        while (ptr < used && count < max_slots) {
            DWORD cid = m2_read_u32(ptr + OFFSET_ITEM_CONFIG_ID);
            if (cid) {
                out_items[count].config_id = cid;
                out_items[count].instance_id = m2_read_u32(ptr + OFFSET_ITEM_INSTANCE_ID);
                /* count = WORD[item + 0x12]，非堆叠物为1 */
                WORD cnt = m2_read_u16(ptr + OFFSET_ITEM_COUNT);
                out_items[count].count = (cnt > 0) ? (DWORD)cnt : 1;
                out_items[count].slot_index = slot_index;  /* 原始索引 */
                /* 写文件供Python读取验证 */
                if (count < 5) {
                    FILE* f = fopen("C:\\Users\\pc\\Desktop\\m2_inv_dump.txt", "a");
                    if (f) {
                        fprintf(f, "slot=%u ptr=%p iid=0x%08X cid=0x%08X count=%u\n",
                            slot_index, ptr,
                            (unsigned int)out_items[count].instance_id,
                            (unsigned int)cid,
                            (unsigned int)out_items[count].count);
                        fclose(f);
                    }
                }
                count++;
            }
            ptr += ITEM_STRIDE;
            slot_index++;
        }
        return count;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

static int call_use_item_self(DWORD mode, DWORD slot, DWORD item_id) {
    if (!g_game_base) return 0;
    __try {
        typedef int (__stdcall *UseFunc)(DWORD mode, DWORD slot, DWORD item_id);
        UseFunc func = (UseFunc)((BYTE*)g_game_base + USE_ITEM_SELF_FUNC);
        if (!func) { diag_log("USE_ITEM_SELF func NULL"); return 0; }
        int ret = func(mode, slot, item_id);
        diag_log("USE_ITEM_SELF mode=%u slot=%u id=0x%04X ret=%d",
            (unsigned int)mode, (unsigned int)slot, (unsigned int)item_id, ret);
        return ret;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("USE_ITEM_SELF exception");
        return 0;
    }
}

/* sub_6538B0(action, target_id, item_id, flag) - thiscall
   action = [stage + 38]
   target_id = [game_m2.exe + 12438DC + A4] (player id)
   item_id = config_id of item to use
   flag = 0 */
static int call_use_item_action(DWORD item_id) {
    if (!g_game_base) return 0;
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) return 0;
        DWORD action = m2_read_ptr((BYTE*)(stage + OFFSET_STAGE_ACTION_SYSTEM));
        if (!action) return 0;
        DWORD client_ptr = m2_read_ptr((BYTE*)g_game_base + OFFSET_CLIENT_STATIC);
        if (!client_ptr) { diag_log("USE_ITEM_ACTION no client"); return 0; }
        DWORD target_id = m2_read_u32((BYTE*)client_ptr + OFFSET_CLIENT_PLAYER_ID);
        if (!target_id) { diag_log("USE_ITEM_ACTION no player id client=0x%08X", (unsigned int)client_ptr); return 0; }

        DWORD func_addr = (DWORD)((BYTE*)g_game_base + USE_ITEM_ACTION_FUNC);
        int ret = 0;
        __asm {
            mov ecx, action
            push 0            /* flag = 0 */
            push item_id      /* item config_id */
            push target_id    /* player id as target */
            mov eax, func_addr
            call eax
            mov ret, eax
        }
        diag_log("USE_ITEM_ACTION action=0x%08X target=%u item=0x%08X ret=%d",
            (unsigned int)action, (unsigned int)target_id, (unsigned int)item_id, ret);
        return ret;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

/* call_attack_direct_now - 在管道线程中直接调用 DIRECT thiscall 攻击函数
 * 不经过 SetTimer，立即执行攻击。
 *
 * sub_6538B0(action, target_id, skill_id, flag) - thiscall
 * action = [stage + 0x38] (action_system)
 *
 * 与 call_use_item_action 的区别: 使用 skill_id 而非 item_id
 */
static int call_attack_direct_now(DWORD target_id, DWORD skill_id, DWORD flag) {
    if (!g_game_base) return 0;
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) { diag_log("DIRECT_ATTACK_NOW: no stage"); return 0; }
        DWORD action = m2_read_ptr((BYTE*)(stage + OFFSET_STAGE_ACTION_SYSTEM));
        if (!action) { diag_log("DIRECT_ATTACK_NOW: no action_system"); return 0; }

        DWORD func_addr = (DWORD)((BYTE*)g_game_base + ATTACK_DIRECT_OFFSET);
        int ret = 0;
        __asm {
            mov ecx, action
            push flag
            push skill_id
            push target_id
            mov eax, func_addr
            call eax
            mov ret, eax
        }
        diag_log("DIRECT_ATTACK_NOW target=%lu skill=%lu flag=%lu ret=%d",
            (unsigned long)target_id, (unsigned long)skill_id, (unsigned long)flag, ret);
        return 1;  /* 统一返回 1（成功），与 WRAPPER 函数的行为一致。实际 EAX 值对 Python 端无意义 */
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        DWORD exc = GetExceptionCode();
        diag_log("DIRECT_ATTACK_NOW exception code=0x%08X", (unsigned int)exc);
        return 0;
    }
}

/* 0x00D96800(pathfind, filename) - thiscall
   pathfind = [stage + D0]
   filename = full path to write dump txt */
/* 0x00D96590(pathfind, FILE*) - thiscall
   DLL 自己 fopen → call dump → fclose */
static int call_pf_dump(DWORD scene_id) {
    if (!g_game_base) { diag_log("PF_DUMP no base"); return 0; }
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) { diag_log("PF_DUMP no stage"); return 0; }
        DWORD pathfind = m2_read_ptr((BYTE*)(stage + 0xD0));
        if (!pathfind) { diag_log("PF_DUMP no pathfind"); return 0; }

        char fname[MAX_PATH];
        sprintf_s(fname, sizeof(fname),
            "C:\\Users\\pc\\Desktop\\m2_pf_dump_scene%u.txt",
            (unsigned int)scene_id);

        FILE* fp = NULL;
        errno_t err = fopen_s(&fp, fname, "w");
        if (err != 0 || !fp) {
            diag_log("PF_DUMP fopen_s FAIL err=%d", err);
            return 0;
        }

        DWORD func_addr = (DWORD)((BYTE*)g_game_base + PF_DUMP_FUNC);
        int ret = 0;
        __asm {
            mov ecx, pathfind
            push fp
            mov eax, func_addr
            call eax
            mov ret, eax
        }
        fclose(fp);
        diag_log("PF_DUMP scene=%u path=%s ret=%d OK",
            (unsigned int)scene_id, fname, ret);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("PF_DUMP EXCEPTION scene=%u", (unsigned int)scene_id);
        return 0;
    }
}

/* ================================================================
 *  Read Fingerprint / Move To
 * ================================================================ */

static void call_read_fingerprint(char* out_a4, char* out_504) {
    size_t i;
    if (!g_game_base) {
        if (out_a4) out_a4[0] = '\0';
        if (out_504) out_504[0] = '\0';
        diag_log("READ_FINGERPRINT: no game_base");
        return;
    }
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) {
            diag_log("READ_FINGERPRINT: stage is NULL");
            if (out_a4) out_a4[0] = '\0';
            if (out_504) out_504[0] = '\0';
            return;
        }
        DWORD pathfind = m2_read_ptr((BYTE*)(stage + 0xD0));
        if (!pathfind) {
            diag_log("READ_FINGERPRINT: pathfind is NULL (stage+0xD0)");
            if (out_a4) out_a4[0] = '\0';
            if (out_504) out_504[0] = '\0';
            return;
        }
        /* 读取内联 ASCII 字符串 */
        for (i = 0; i < 31; i++) {
            out_a4[i] = *(char*)(pathfind + 0xA4 + i);
            if (out_a4[i] == '\0') break;
        }
        out_a4[31] = '\0';
        for (i = 0; i < 31; i++) {
            out_504[i] = *(char*)(pathfind + 0x504 + i);
            if (out_504[i] == '\0') break;
        }
        out_504[31] = '\0';
        diag_log("READ_FINGERPRINT: OK a4='%s' 504='%s'", out_a4, out_504);
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("READ_FINGERPRINT: EXCEPTION code=0x%08X", (unsigned long)GetExceptionCode());
        if (out_a4) out_a4[0] = '\0';
        if (out_504) out_504[0] = '\0';
    }
}

static void call_move_to(float x, float y, float z) {
    diag_log("MOVE_TO x=%.0f y=%.0f z=%.0f (stub)", x, y, z);
}

/* ================================================================
 *  NPC Trade (Auto-Sell / Auto-Buy)
 *  参考 MEMORY_MAP.md §NPC Trade
 * ================================================================ */

/* 交易系统指针: [stage + 0x6C] = TCtTradeSystem* */
/* SellItem: 0x00C78D60 → RVA = 0x00878D60 */
/* BuyItem:  0x00C78B00 → RVA = 0x00878B00 */
/* trade session handle dword: g_game_base + 0x00E429FC */
#define TRADE_SELL_FUNC         0x00878D60  /* SellItem(thiscall) */
#define TRADE_BUY_FUNC          0x00878B00  /* BuyItem(thiscall) */
#define TRADE_HANDLE_OFFSET     0x00E429FC  /* dword_12429FC (RVA) */

static DWORD call_trade_check(void) {
    /* 返回当前交易会话句柄(0=未打开) */
    if (!g_game_base) return 0;
    __try {
        DWORD handle = *(DWORD*)((BYTE*)g_game_base + TRADE_HANDLE_OFFSET);
        diag_log("TRADE_CHECK handle=0x%08X", (unsigned int)handle);
        return handle;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

static int call_trade_sell(DWORD slot_index, DWORD count) {
    /* 按背包槽位出售物品 */
    if (!g_game_base) { diag_log("TRADE_SELL no base"); return 0; }
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) { diag_log("TRADE_SELL no stage"); return 0; }
        DWORD trade = m2_read_ptr((BYTE*)(stage + 0x6C));
        if (!trade) { diag_log("TRADE_SELL no trade system"); return 0; }
        DWORD handle = *(DWORD*)((BYTE*)g_game_base + TRADE_HANDLE_OFFSET);
        if (!handle) { diag_log("TRADE_SELL no session handle"); return 0; }

        /* 通过 itemSys 获取背包起始地址 */
        DWORD itemSys = m2_read_ptr((BYTE*)(stage + 0x48));
        if (!itemSys) { diag_log("TRADE_SELL no itemSys"); return 0; }
        BYTE* vec = (BYTE*)(itemSys + 0x0A4);
        BYTE* begin = (BYTE*)m2_read_ptr(vec + 0x0C);
        if (!begin) { diag_log("TRADE_SELL no inv begin"); return 0; }

        /* 计算目标物品地址 */
        DWORD item_addr = (DWORD)(begin + slot_index * 0xA8);
        DWORD func = (DWORD)((BYTE*)g_game_base + TRADE_SELL_FUNC);

        diag_log("TRADE_SELL slot=%u addr=0x%08X count=%u trade=0x%08X",
            (unsigned int)slot_index, (unsigned int)item_addr,
            (unsigned int)count, (unsigned int)trade);

        int ret = 0;
        __asm {
            mov ecx, trade
            push count
            push item_addr
            mov eax, func
            call eax
            mov ret, eax
        }
        diag_log("TRADE_SELL ret=%d", ret);
        return ret;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("TRADE_SELL exception");
        return 0;
    }
}

static int call_trade_buy(DWORD item_no, DWORD count) {
    /* 从商店购买物品 */
    if (!g_game_base) { diag_log("TRADE_BUY no base"); return 0; }
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) return 0;
        DWORD trade = m2_read_ptr((BYTE*)(stage + 0x6C));
        if (!trade) return 0;

        DWORD func = (DWORD)((BYTE*)g_game_base + TRADE_BUY_FUNC);
        diag_log("TRADE_BUY item_no=%u count=%u trade=0x%08X",
            (unsigned int)item_no, (unsigned int)count, (unsigned int)trade);

        int ret = 0;
        __asm {
            mov ecx, trade
            push count
            push item_no
            mov eax, func
            call eax
            mov ret, eax
        }
        diag_log("TRADE_BUY ret=%d", ret);
        return ret;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("TRADE_BUY exception");
        return 0;
    }
}

static void call_npc_reply(DWORD reply_index) {
    /* 构造并发送 TAtsMsgReplyAns 消息
       msg id = 0x3107, reply_index = [msg+0x14]
       通过游戏网络管理器发送 (sub_4FBC20) */
    if (!g_game_base) { diag_log("NPC_REPLY no base"); return; }
    __try {
        DWORD func_618000 = (DWORD)((BYTE*)g_game_base + 0x00218000);
        DWORD func_5CBFC0 = (DWORD)((BYTE*)g_game_base + 0x001CBFC0);
        DWORD func_4FE7D0 = (DWORD)((BYTE*)g_game_base + 0x000FE7D0);
        DWORD func_4FBC20 = (DWORD)((BYTE*)g_game_base + 0x000FBC20);

        DWORD mgr2 = 0;
        __asm {
            mov eax, func_618000
            call eax
            mov ecx, eax
            mov eax, func_5CBFC0
            call eax
            mov ecx, eax
            mov eax, func_4FE7D0
            call eax
            mov mgr2, eax
        }

        if (!mgr2) { diag_log("NPC_REPLY mgr chain failed"); return; }

        BYTE msg[0x40];
        memset(msg, 0, sizeof(msg));
        *(DWORD*)(msg + 0x14) = reply_index;

        diag_log("NPC_REPLY idx=%u mgr=0x%08X", (unsigned int)reply_index, (unsigned int)mgr2);

        __asm {
            push 1
            lea eax, dword ptr [msg]
            push eax
            mov ecx, mgr2
            mov eax, func_4FBC20
            call eax
        }
        diag_log("NPC_REPLY sent ok");
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("NPC_REPLY exception code=0x%08X", (unsigned long)GetExceptionCode());
    }
}

/* ================================================================
 *  Pipe I/O
 * ================================================================ */

static BOOL pipe_write_all(HANDLE pipe, const void* data, DWORD size) {
    const BYTE* ptr = (const BYTE*)data;
    DWORD total = 0;
    while (total < size) {
        DWORD written = 0;
        if (!WriteFile(pipe, ptr + total, size - total, &written, NULL) || written == 0)
            return FALSE;
        total += written;
    }
    return TRUE;
}

static BOOL pipe_read_all(HANDLE pipe, void* data, DWORD size) {
    BYTE* ptr = (BYTE*)data;
    DWORD total = 0;
    while (total < size) {
        DWORD got = 0;
        if (!ReadFile(pipe, ptr + total, size - total, &got, NULL) || got == 0)
            return FALSE;
        total += got;
    }
    return TRUE;
}

/* ================================================================
 *  Pipe Server - Handle Client
 * ================================================================ */

static void handle_client(HANDLE pipe) {
    M2Request req;

    while (g_running) {
        if (!pipe_read_all(pipe, &req, M2_REQ_SIZE)) break;
        if (req.magic != M2_PIPE_MAGIC) break;

        switch (req.cmd) {

        case M2_CMD_PING: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.status = M2_STATUS_OK;
            rsp.result = 0;
            rsp.call_count = g_call_count;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SHUTDOWN: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.status = M2_STATUS_OK;
            rsp.result = 0;
            rsp.call_count = g_call_count;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            g_running = FALSE;
            return;
        }

        case M2_CMD_ATTACK: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;

            int result = 0;
            int status = attack_via_timer(req.param1, req.param2, req.param3, 2000, &result);

            rsp.status = status;
            rsp.result = (DWORD)result;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        /* M2_CMD_ATTACK_DIRECT_NOW - 直接在管道线程中调用 DIRECT thiscall 攻击函数 */
        case M2_CMD_ATTACK_DIRECT_NOW: {
            diag_log("M2_CMD_ATTACK_DIRECT_NOW received: target=%lu skill=%lu flag=%lu",
                (unsigned long)req.param1, (unsigned long)req.param2, (unsigned long)req.param3);
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;

            int result = call_attack_direct_now(
                (DWORD)req.param1,
                (DWORD)req.param2,
                (DWORD)req.param3
            );

            rsp.status = M2_STATUS_OK;
            rsp.result = (DWORD)result;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SCAN_MONSTERS: {
            DWORD buf_size = sizeof(M2ScanResponse) + M2_MAX_MONSTERS * M2_MONSTER_DATA_SIZE;
            BYTE* buf = (BYTE*)LocalAlloc(LPTR, buf_size);
            if (!buf) {
                M2ScanResponse err;
                err.magic = M2_PIPE_MAGIC;
                err.status = M2_STATUS_ERROR;
                err.monster_count = 0;
                err.call_count = g_call_count;
                pipe_write_all(pipe, &err, sizeof(err));
                break;
            }
            M2ScanResponse* srsp = (M2ScanResponse*)buf;
            srsp->magic = M2_PIPE_MAGIC;
            srsp->call_count = g_call_count;
            DWORD count = scan_monster_tree((M2MonsterData*)(buf + sizeof(M2ScanResponse)), M2_MAX_MONSTERS);
            srsp->monster_count = count;
            srsp->status = (count > 0) ? M2_STATUS_OK : M2_STATUS_ERROR;
            pipe_write_all(pipe, buf, sizeof(M2ScanResponse) + count * M2_MONSTER_DATA_SIZE);
            LocalFree(buf);
            break;
        }

        case M2_CMD_READ_PLAYER: {
            M2PlayerResponse prsp;
            prsp.magic = M2_PIPE_MAGIC;
            prsp.call_count = g_call_count;
            float px, py;
            DWORD pid, hp, mp, bean, mode;
            if (read_player_data(&px, &py, &pid, &hp, &mp, &bean, &mode)) {
                prsp.status = M2_STATUS_OK;
                prsp.player_x = px;
                prsp.player_y = py;
                prsp.player_id = pid;
                prsp.hp = hp;
                prsp.mp = mp;
                prsp.bean = bean;
                prsp.player_mode = mode;
            } else {
                prsp.status = M2_STATUS_ERROR;
                prsp.player_x = 0.0f;
                prsp.player_y = 0.0f;
                prsp.player_id = 0;
                prsp.hp = 0;
                prsp.mp = 0;
                prsp.bean = 0;
                prsp.player_mode = 0;
            }
            pipe_write_all(pipe, &prsp, sizeof(prsp));
            break;
        }

        case M2_CMD_QUIZ_STATE: {
            M2QuizResponse qrsp;
            qrsp.magic = M2_PIPE_MAGIC;
            qrsp.call_count = g_call_count;
            DWORD active = 0, cd = 0, retry = 0;
            if (read_quiz_state(&active, &cd, &retry)) {
                qrsp.status = active ? M2_STATUS_OK : M2_STATUS_NO_QUIZ;
                qrsp.active = active;
                qrsp.countdown = cd;
                qrsp.retry_count = retry;
            } else {
                qrsp.status = M2_STATUS_ERROR;
                qrsp.active = 0;
                qrsp.countdown = 0;
                qrsp.retry_count = 0;
            }
            pipe_write_all(pipe, &qrsp, sizeof(qrsp));
            break;
        }

        case M2_CMD_READ_QUIZ_CAPTURE: {
            M2QuizCaptureResponse qcrsp;
            qcrsp.magic = M2_PIPE_MAGIC;
            qcrsp.call_count = g_call_count;
            if (g_quiz_new) {
                qcrsp.status = M2_STATUS_OK;
                qcrsp.a2 = g_quiz_a2;
                qcrsp.a3 = g_quiz_a3;
                qcrsp.op = g_quiz_op;
                g_quiz_new = FALSE;
            } else {
                qcrsp.status = M2_STATUS_NO_QUIZ;
                qcrsp.a2 = 0;
                qcrsp.a3 = 0;
                qcrsp.op = 0;
            }
            pipe_write_all(pipe, &qcrsp, sizeof(qcrsp));
            break;
        }

        case M2_CMD_QUIZ_SUBMIT:
        case M2_CMD_QUIZ_FILL_AND_SUBMIT: {
            call_quiz_fill_and_submit(req.param1);
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.status = M2_STATUS_OK;
            rsp.call_count = g_call_count;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_READ_FINGERPRINT: {
            M2FingerprintResponse rsp;
            memset(&rsp, 0, sizeof(rsp));
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            call_read_fingerprint(rsp.fp_a4, rsp.fp_504);
            rsp.status = M2_STATUS_OK;
            pipe_write_all(pipe, &rsp, sizeof(rsp));
            break;
        }

        case M2_CMD_MOVE_TO: {
            float x = (float)req.param1 / 1000.0f;
            float y = (float)req.param2 / 1000.0f;
            float z = (float)req.param3 / 1000.0f;
            call_move_to(x, y, z);
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.status = M2_STATUS_OK;
            rsp.result = 1;
            rsp.call_count = g_call_count;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_TRADE_CHECK: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.result = call_trade_check();
            rsp.status = (rsp.result != 0) ? M2_STATUS_OK : M2_STATUS_ERROR;
            diag_log("TRADE_CHECK status=%u handle=0x%08X", rsp.status, (unsigned int)rsp.result);
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_TRADE_SELL: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            int ret = call_trade_sell(req.param1, req.param2);
            rsp.status = (ret != 0) ? M2_STATUS_OK : M2_STATUS_ERROR;
            rsp.result = (DWORD)ret;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_TRADE_BUY: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            int ret = call_trade_buy(req.param1, req.param2);
            rsp.status = (ret != 0) ? M2_STATUS_OK : M2_STATUS_ERROR;
            rsp.result = (DWORD)ret;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_NPC_REPLY: {
            call_npc_reply(req.param1);
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.status = M2_STATUS_OK;
            rsp.call_count = g_call_count;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SCAN_GROUND: {
            DWORD buf_size = sizeof(M2GroundScanResponse) + M2_MAX_GROUND_ITEMS * M2_GROUND_ITEM_SIZE;
            BYTE* buf = (BYTE*)LocalAlloc(LPTR, buf_size);
            if (!buf) {
                M2GroundScanResponse err;
                err.magic = M2_PIPE_MAGIC;
                err.status = M2_STATUS_ERROR;
                err.item_count = 0;
                err.call_count = g_call_count;
                pipe_write_all(pipe, &err, sizeof(err));
                break;
            }
            M2GroundScanResponse* gsrsp = (M2GroundScanResponse*)buf;
            gsrsp->magic = M2_PIPE_MAGIC;
            gsrsp->call_count = g_call_count;
            DWORD count = scan_ground_items((M2GroundItemData*)(buf + sizeof(M2GroundScanResponse)), M2_MAX_GROUND_ITEMS);
            gsrsp->item_count = count;
            gsrsp->status = (count > 0) ? M2_STATUS_OK : M2_STATUS_ERROR;
            diag_log("SCAN_GROUND_SEND: magic=%08X status=%u count=%u cc=%u",
                     gsrsp->magic, gsrsp->status, gsrsp->item_count, gsrsp->call_count);
            pipe_write_all(pipe, buf, sizeof(M2GroundScanResponse) + count * M2_GROUND_ITEM_SIZE);
            LocalFree(buf);
            break;
        }

        case M2_CMD_GROUND_PICKUP: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            call_ground_pickup(req.param1);
            rsp.status = M2_STATUS_OK;
            rsp.result = 1;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SCAN_INVENTORY: {
            DWORD buf_size = sizeof(M2InvScanResponse) + 256 * sizeof(M2InvItemData);
            BYTE* buf = (BYTE*)LocalAlloc(LPTR, buf_size);
            if (!buf) {
                M2InvScanResponse err;
                err.magic = M2_PIPE_MAGIC;
                err.status = M2_STATUS_ERROR;
                err.item_count = 0;
                err.call_count = g_call_count;
                pipe_write_all(pipe, &err, sizeof(err));
                break;
            }
            M2InvScanResponse* irsp = (M2InvScanResponse*)buf;
            irsp->magic = M2_PIPE_MAGIC;
            irsp->call_count = g_call_count;
            DWORD count = scan_inventory((M2InvItemData*)(buf + sizeof(M2InvScanResponse)), 256);
            irsp->item_count = count;
            irsp->status = (count > 0) ? M2_STATUS_OK : M2_STATUS_ERROR;
            pipe_write_all(pipe, buf, sizeof(M2InvScanResponse) + count * sizeof(M2InvItemData));
            LocalFree(buf);
            break;
        }

        case M2_CMD_USE_ITEM_SELF: {
            /* 通过 TimerProc 在主线程执行 0x00A20920(instance_id) */
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            if (!g_shared || !g_game_hwnd) {
                rsp.status = M2_STATUS_NOT_READY;
                rsp.result = 0;
                pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
                break;
            }
            /* 写参数到共享内存 */
            g_shared->use_item_instance_id = req.param1;
            g_shared->result = 0;
            g_shared->error_code = 0;
            MemoryBarrier();
            /* 设置 pending → TimerProc 会在主线程执行 */
            InterlockedExchange(&g_shared->pending, M2_PENDING_USE_ITEM_REQUEST);
            diag_log("USE_ITEM_SUBMIT instance_id=0x%08X (waiting for timer)", (unsigned long)req.param1);
            /* 轮询等待结果 */
            DWORD start = GetTickCount();
            while (1) {
                LONG state = InterlockedCompareExchange(&g_shared->pending, 0, 0);
                if (state == M2_PENDING_USE_ITEM_DONE) {
                    rsp.status = M2_STATUS_OK;
                    rsp.result = g_shared->result;
                    pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
                    break;
                }
                if (GetTickCount() - start > 3000) {
                    InterlockedExchange(&g_shared->pending, M2_PENDING_IDLE);
                    rsp.status = M2_STATUS_ERROR;
                    rsp.result = 0;
                    pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
                    diag_log("USE_ITEM_TIMEOUT instance_id=0x%08X", (unsigned long)req.param1);
                    break;
                }
                Sleep(1);
            }
            break;
        }

        case M2_CMD_SET_PICKUP_SHELL: {
            g_shared->pickup_shellcode = req.param1;
            diag_log("PICKUP_SHELLCODE set to %p", (void*)(ULONG_PTR)req.param1);
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = M2_STATUS_OK;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_USE_ITEM_ACTION: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            int ret = call_use_item_action(req.param1);
            rsp.status = (ret != 0) ? M2_STATUS_OK : M2_STATUS_ERROR;
            rsp.result = (DWORD)ret;
            diag_log("USE_ITEM_ACTION id=0x%08X ret=%d", (unsigned long)req.param1, ret);
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_PF_DUMP: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            call_pf_dump(req.param1);
            rsp.status = M2_STATUS_OK;
            rsp.result = 1;
            diag_log("CMD_PF_DUMP scene=%lu done", (unsigned long)req.param1);
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SET_ATTACK_MODE: {
            /* param1 = mode (0=wrapper, 1=direct) */
            int mode = (int)req.param1;
            if (mode != M2_ATTACK_MODE_WRAPPER && mode != M2_ATTACK_MODE_DIRECT)
                mode = M2_ATTACK_MODE_WRAPPER;
            M2_SetAttackMode(mode);
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = M2_STATUS_OK;
            rsp.result = (DWORD)g_attack_mode;
            diag_log("CMD_SET_ATTACK_MODE mode=%s",
                     g_attack_mode == M2_ATTACK_MODE_DIRECT ? "DIRECT" : "WRAPPER");
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SET_ATTACK_OFFSET: {
            /* param1 = offset (hex), 0 = auto-select based on current mode */
            DWORD offset = req.param1;
            BOOL ok = M2_SetAttackOffset(offset);
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = ok ? M2_STATUS_OK : M2_STATUS_ERROR;
            rsp.result = g_attack_offset;
            diag_log("CMD_SET_ATTACK_OFFSET offset=0x%08X ok=%d", (unsigned long)g_attack_offset, ok);
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SET_RATE_LIMIT: {
            /* param1 = min_interval_ms, param2 = max_per_minute */
            DWORD min_ms = req.param1;
            DWORD max_min = req.param2;
            if (min_ms == 0) min_ms = 800;
            if (max_min == 0) max_min = 30;
            M2_SetRateLimit(min_ms, max_min);
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = M2_STATUS_OK;
            rsp.result = 1;
            diag_log("CMD_SET_RATE_LIMIT min_ms=%lu max_min=%lu",
                     (unsigned long)min_ms, (unsigned long)max_min);
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        default: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.status = M2_STATUS_ERROR;
            rsp.result = 0;
            rsp.call_count = g_call_count;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }
        }
    }

    FlushFileBuffers(pipe);
    DisconnectNamedPipe(pipe);
}

/* ================================================================
 *  Pipe Server Thread
 * ================================================================ */

static unsigned __stdcall pipe_server_thread(void* param) {
    char pipe_name[128];
    _snprintf(pipe_name, sizeof(pipe_name),
              "\\\\.\\pipe\\M2RunnerV2_Attack_%lu", (unsigned long)g_pid);

    diag_log("PIPE_THREAD: starting pipe_name=%s", pipe_name);

    while (g_running) {
        HANDLE pipe = CreateNamedPipeA(
            pipe_name,
            PIPE_ACCESS_DUPLEX,
            PIPE_TYPE_BYTE | PIPE_WAIT,
            PIPE_UNLIMITED_INSTANCES,
            65536, 65536, 0, NULL
        );
        if (pipe == INVALID_HANDLE_VALUE) {
            DWORD err = GetLastError();
            diag_log("PIPE_THREAD: CreateNamedPipe failed err=%lu, retry in 1s", (unsigned long)err);
            Sleep(1000);
            continue;
        }
        diag_log("PIPE_THREAD: CreatedNamedPipe OK, waiting for client...");
        BOOL connected = ConnectNamedPipe(pipe, NULL);
        if (!connected && GetLastError() != ERROR_PIPE_CONNECTED) {
            DWORD err = GetLastError();
            diag_log("PIPE_THREAD: ConnectNamedPipe failed err=%lu", (unsigned long)err);
            CloseHandle(pipe);
            continue;
        }
        diag_log("PIPE_THREAD: client connected, entering handle_client");
        handle_client(pipe);
        CloseHandle(pipe);
        diag_log("PIPE_THREAD: client disconnected, restarting");
    }
    diag_log("PIPE_THREAD: exiting (g_running=FALSE)");
    return 0;
}

/* ================================================================
 *  Exports
 * ================================================================ */

__declspec(dllexport) BOOL M2_StartPipeServer(DWORD pid) {
    if (g_running) return TRUE;
    g_pid = pid;
    g_running = TRUE;
    InitializeCriticalSection(&g_rate_cs);
    find_game_module();
    resolve_attack_func();
    create_shared_mem();
    diag_init();
    diag_log("DLL V3 (SetTimer) starting timer install...");
    install_timer();
    diag_log("timer %s hwnd=0x%08X main_tid=%lu",
             g_timer_id ? "OK" : "FAILED",
             (unsigned)(DWORD_PTR)g_game_hwnd, (unsigned long)g_main_thread_id);
    g_pipe_thread = (HANDLE)_beginthreadex(NULL, 0, pipe_server_thread, NULL, 0, NULL);
    diag_log("pipe_thread=%s", g_pipe_thread ? "OK" : "FAILED");
    return (g_pipe_thread != NULL);
}

__declspec(dllexport) void M2_StopPipeServer(void) {
    g_running = FALSE;
    if (g_pipe_thread) {
        char pipe_name[128];
        _snprintf(pipe_name, sizeof(pipe_name),
                  "\\\\.\\pipe\\M2RunnerV2_Attack_%lu", (unsigned long)g_pid);
        HANDLE pipe = CreateFileA(pipe_name, GENERIC_READ | GENERIC_WRITE,
                                   0, NULL, OPEN_EXISTING, 0, NULL);
        if (pipe != INVALID_HANDLE_VALUE) {
            M2Request req;
            M2Response rsp;
            DWORD bytes;
            memset(&req, 0, sizeof(req));
            req.magic = M2_PIPE_MAGIC;
            req.version = M2_PIPE_VERSION;
            req.cmd = M2_CMD_SHUTDOWN;
            ReadFile(pipe, &rsp, M2_RSP_SIZE, &bytes, NULL);
            CloseHandle(pipe);
        }
        WaitForSingleObject(g_pipe_thread, 3000);
        CloseHandle(g_pipe_thread);
        g_pipe_thread = NULL;
    }
    remove_timer();
    destroy_shared_mem();
    diag_close();
    DeleteCriticalSection(&g_rate_cs);
}

__declspec(dllexport) BOOL M2_IsRunning(void) { return g_running; }

__declspec(dllexport) BOOL M2_SetAttackOffset(DWORD offset) {
    if (offset == 0) offset = (g_attack_mode == M2_ATTACK_MODE_DIRECT) ? ATTACK_DIRECT_OFFSET : ATTACK_WRAPPER_OFFSET;
    g_attack_offset = offset;
    g_attack_func = NULL;
    g_attack_func2 = NULL;
    return resolve_attack_func();
}

__declspec(dllexport) void M2_SetAttackMode(int mode) {
    g_attack_mode = mode;
    g_attack_func = NULL;
    g_attack_func2 = NULL;
    resolve_attack_func();
    diag_log("attack mode changed to %s", mode == M2_ATTACK_MODE_DIRECT ? "DIRECT(006538B0)" : "WRAPPER(00292F50)");
}

__declspec(dllexport) void M2_SetRateLimit(DWORD min_interval_ms, DWORD max_per_minute) {
    EnterCriticalSection(&g_rate_cs);
    g_min_interval_ms = min_interval_ms;
    g_max_per_minute = max_per_minute;
    LeaveCriticalSection(&g_rate_cs);
}

/* ================================================================
 *  DLL Entry
 * ================================================================ */

/* 延迟启动线程 - 避免在 DllMain 中调用 EnumWindows 导致死锁 */
static unsigned __stdcall delayed_start_thread(void* param) {
    (void)param;
    Sleep(500);  /* 等待 DllMain 完全返回，释放 loader lock */
    M2_StartPipeServer(g_pid);
    /* 安装答题 Hook */
    install_quiz_hook();
    return 0;
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID lpReserved) {
    (void)hModule;
    (void)lpReserved;
    switch (reason) {
    case DLL_PROCESS_ATTACH:
        DisableThreadLibraryCalls(hModule);
        g_pid = GetCurrentProcessId();
        find_game_module();
        /* 不在 DllMain 中直接启动管道/timer，用延迟线程避免 loader lock 死锁 */
        _beginthreadex(NULL, 0, delayed_start_thread, NULL, 0, NULL);
        break;
    case DLL_PROCESS_DETACH:
        cleanup_quiz_hook();
        M2_StopPipeServer();
        break;
    }
    return TRUE;
}
