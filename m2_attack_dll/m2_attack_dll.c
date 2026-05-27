/**
 * m2_attack_dll.c  (V3 - SetTimer 版本)
 *
 * M2 Runner V2 - DLL 内部通道 (攻击 + 内存读取)
 *
 * 攻击双路径 (C-006A A/B):
 *   M2_CMD_ATTACK            -> TimerProc 主线程 wrapper 0x292F50 (0522)
 *   M2_CMD_ATTACK_DIRECT_NOW -> 管道线程 inline sub_6538B0
 * 拾取/药水/交易/NPC: SetTimer → TimerProc 主线程队列。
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
#include <sddl.h>

#pragma comment(lib, "advapi32.lib")

#define M2_DLL_BUILD_DATE __DATE__
#define M2_DLL_BUILD_TIME __TIME__
#define M2_DLL_ROUTE "attack=dual_path;direct=pipe_thread;timer=M2_CMD_ATTACK+wrapper"

/* sizeof() is not valid in #if — array size trick for MSVC C */
typedef char m2_shared_mem_size_ok[(M2_SHARED_MEM_SIZE >= sizeof(M2SharedMem)) ? 1 : -1];

/* Memory offsets — generated from runner_v2/core/offsets.py */
#include "offsets_from_python.h"

/* Timer 配置 */
#define M2_TIMER_ID             0x4D325452  /* 'M2TR' */
#define M2_TIMER_INTERVAL_MS    50          /* 50ms 检查一次 pending */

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
static DWORD          g_pid           = 0;
static DWORD          g_call_count    = 0;

/* 前向声明 - 导出函数定义在文件末尾 */
__declspec(dllexport) void  M2_SetRateLimit(DWORD min_interval_ms, DWORD max_per_minute);

/* Timer (替代 WH_GETMESSAGE hook) */
static HWND           g_game_hwnd     = NULL;
static DWORD          g_main_thread_id = 0;
static UINT_PTR       g_timer_id      = 0;

/* Shared memory for TimerProc command queue (not used by M2_CMD_ATTACK) */
static HANDLE         g_shared_mem    = NULL;
static M2SharedMem*   g_shared        = NULL;

/* Rate limit */
static CRITICAL_SECTION g_rate_cs;
static BOOL           g_rate_cs_initialized = FALSE;
static DWORD          g_min_interval_ms  = 800;
static DWORD          g_max_per_minute   = 30;
static DWORD          g_last_attack_tick = 0;
static DWORD          g_minute_start     = 0;
static DWORD          g_minute_count     = 0;

/* 0522 timer-wrapper attack (M2_CMD_ATTACK only) */
typedef int (__stdcall *M2AttackWrapperFunc)(DWORD target_id, DWORD skill_id, DWORD flag);
static M2AttackWrapperFunc g_attack_wrapper = NULL;
static int                  g_attack_mode     = 0; /* 0=wrapper */
static DWORD                g_attack_offset   = ATTACK_WRAPPER_OFFSET;

/* Quiz hook state — QUIZ_HOOK_ADDR from offsets_from_python.h */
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

/* RW allocate then RX — avoid permanent RWX pages */
static BYTE* m2_alloc_code_buffer(SIZE_T size) {
    BYTE* p = (BYTE*)VirtualAlloc(NULL, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    return p;
}

static BOOL m2_protect_code_rx(BYTE* p, SIZE_T size) {
    DWORD old = 0;
    if (!p || size == 0) return FALSE;
    if (!VirtualProtect(p, size, PAGE_EXECUTE_READ, &old)) return FALSE;
    FlushInstructionCache(GetCurrentProcess(), p, size);
    return TRUE;
}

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


static BOOL ensure_game_module(void) {
    return g_game_base != NULL || find_game_module();
}

static void diag_log(const char* fmt, ...);

/* In-process inject: main exe base is always GetModuleHandle(NULL). */
static BOOL resolve_game_base_for_hook(void) {
    char path[MAX_PATH];
    if (g_game_base) return TRUE;
    if (find_game_module()) {
        path[0] = '\0';
        if (GetModuleFileNameA(g_game_base, path, MAX_PATH) > 0) {
            diag_log("QUIZ_HOOK resolve base=0x%08X via snapshot path=%s",
                     (unsigned)(DWORD_PTR)g_game_base, path);
        }
        return TRUE;
    }
    {
        HMODULE hm = GetModuleHandleA(NULL);
        if (hm) {
            path[0] = '\0';
            if (GetModuleFileNameA(hm, path, MAX_PATH) > 0) {
                g_game_base = hm;
                diag_log("QUIZ_HOOK resolve base=0x%08X via GetModuleHandle(NULL) path=%s",
                         (unsigned)(DWORD_PTR)g_game_base, path);
                return TRUE;
            }
        }
    }
    {
        HMODULE hm = GetModuleHandleA("game_m2.exe");
        if (hm) {
            g_game_base = hm;
            diag_log("QUIZ_HOOK resolve base=0x%08X via GetModuleHandle(game_m2.exe)",
                     (unsigned)(DWORD_PTR)g_game_base);
            return TRUE;
        }
    }
    return FALSE;
}

static void quiz_hook_log_bytes(const char* label, const BYTE* p, int n) {
    int i;
    if (!p || n <= 0) return;
    diag_log("%s (%d bytes):", label, n);
    for (i = 0; i < n; i += 8) {
        if (i + 7 < n)
            diag_log("  +%02d: %02X %02X %02X %02X %02X %02X %02X %02X",
                     i, p[i], p[i+1], p[i+2], p[i+3], p[i+4], p[i+5], p[i+6], p[i+7]);
        else {
            char line[128];
            int pos = 0;
            int j;
            pos += _snprintf(line + pos, sizeof(line) - pos, "  +%02d:", i);
            for (j = i; j < n && pos < (int)sizeof(line) - 4; j++)
                pos += _snprintf(line + pos, sizeof(line) - pos, " %02X", p[j]);
            diag_log("%s", line);
        }
    }
}

static BOOL resolve_attack_wrapper(void) {
    if (!ensure_game_module()) return FALSE;
    if (!g_attack_offset) g_attack_offset = ATTACK_WRAPPER_OFFSET;
    g_attack_wrapper = (M2AttackWrapperFunc)((BYTE*)g_game_base + g_attack_offset);
    return g_attack_wrapper != NULL;
}

/* ================================================================
 *  Diagnostic Log (forward decl — used by timer wrapper above)
 * ================================================================ */
static void diag_log(const char* fmt, ...);

static int timer_do_attack_wrapper(DWORD target_id, DWORD skill_id, DWORD flag) {
    if (!resolve_attack_wrapper()) return 0;
    __try {
        return g_attack_wrapper(target_id, skill_id, flag);
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("TIMER_MAIN_THREAD: ATTACK_WRAPPER exception target=%lu",
                 (unsigned long)target_id);
        return 0;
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

static void m2_temp_file_path(const char* leaf, char* out, size_t out_sz) {
    char temp[512];
    if (!out || out_sz == 0) return;
    out[0] = '\0';
    if (GetTempPathA(sizeof(temp), temp) == 0) return;
    _snprintf(out, out_sz, "%sm2_%s", temp, leaf ? leaf : "out.dat");
}

static void diag_init(void) {
    char path[512];
    char leaf[64];
    InitializeCriticalSection(&g_log_cs);
    _snprintf(leaf, sizeof(leaf), "attack_diag_%lu.log", (unsigned long)g_pid);
    m2_temp_file_path(leaf, path, sizeof(path));
    g_log_file = path[0] ? fopen(path, "w") : NULL;
    if (g_log_file) {
        fprintf(g_log_file, "[DIAG] M2 Attack DLL V3 (SetTimer) Diagnostic Log\n");
        fprintf(g_log_file, "[DIAG] log_path=%s\n", path);
        fprintf(g_log_file, "[DIAG] PID=%lu base=0x%08X attack_rva=0x%08X\n",
                (unsigned long)g_pid, (unsigned)(DWORD_PTR)g_game_base,
                (unsigned)ATTACK_DIRECT_OFFSET);
        fflush(g_log_file);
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
    /* mov eax, [esp+36] ; a2 (after pushad: ret+32+4) */
    buf[i++] = 0x8B; buf[i++] = 0x44; buf[i++] = 0x24; buf[i++] = 0x24;
    /* mov [g_quiz_a2], eax */
    buf[i++] = 0xA3;
    *(DWORD*)(buf + i) = addr_a2; i += 4;
    /* mov eax, [esp+40] ; a3 */
    buf[i++] = 0x8B; buf[i++] = 0x44; buf[i++] = 0x24; buf[i++] = 0x28;
    /* mov [g_quiz_a3], eax */
    buf[i++] = 0xA3;
    *(DWORD*)(buf + i) = addr_a3; i += 4;
    /* mov eax, [esp+44] ; op */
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
    BYTE* target = NULL;
    BYTE orig10[10];
    BYTE after5[5];
    BYTE jmp_inst[5];
    DWORD old_prot = 0;
    BOOL vp_ok = FALSE;
    BOOL vp_restore_ok = FALSE;
    SYSTEM_INFO si;
    BYTE* page_base = NULL;
    DWORD page_size = 0;
    int attempt;

    if (g_quiz_hook_installed) {
        diag_log("QUIZ_HOOK already installed=1");
        return TRUE;
    }

    for (attempt = 0; attempt < 10 && !g_game_base; attempt++) {
        if (!resolve_game_base_for_hook()) {
            Sleep(100);
        }
    }

    diag_log("QUIZ_HOOK install begin attempt=%d g_game_base=0x%08X size=0x%08X",
             attempt, (unsigned)(DWORD_PTR)g_game_base, (unsigned)g_game_size);
    diag_log("QUIZ_HOOK QUIZ_HOOK_ADDR=0x%08X", (unsigned)QUIZ_HOOK_ADDR);

    if (!g_game_base) {
        diag_log("QUIZ_HOOK install FAILED reason=no_game_base err=%lu",
                 (unsigned long)GetLastError());
        diag_log("QUIZ_HOOK g_quiz_hook_installed=%d", (int)g_quiz_hook_installed);
        return FALSE;
    }

    target = (BYTE*)g_game_base + QUIZ_HOOK_ADDR;
    diag_log("QUIZ_HOOK target absolute=0x%08X (base+RVA)",
             (unsigned)(DWORD_PTR)target);

    memset(orig10, 0, sizeof(orig10));
    __try {
        memcpy(orig10, (void*)target, 10);
        quiz_hook_log_bytes("QUIZ_HOOK orig10", orig10, 10);
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("QUIZ_HOOK install FAILED reason=read_orig exception=0x%08X",
                 (unsigned)GetExceptionCode());
        diag_log("QUIZ_HOOK g_quiz_hook_installed=%d", (int)g_quiz_hook_installed);
        return FALSE;
    }

    if (orig10[0] == 0xE9) {
        diag_log("QUIZ_HOOK install FAILED reason=already_jmp at target");
        diag_log("QUIZ_HOOK g_quiz_hook_installed=%d", (int)g_quiz_hook_installed);
        return FALSE;
    }

    __try {
        /* 1. Save original 5 bytes */
        memcpy(g_quiz_hook_orig, (void*)target, 5);

        /* 2. Allocate code (shellcode) */
        g_quiz_hook_code = m2_alloc_code_buffer(64);
        if (!g_quiz_hook_code) {
            diag_log("QUIZ_HOOK install FAILED reason=alloc_code err=%lu",
                     (unsigned long)GetLastError());
            goto fail_cleanup;
        }

        /* 3. Allocate trampoline (5 bytes original + jmp back) */
        g_quiz_hook_trampoline = m2_alloc_code_buffer(16);
        if (!g_quiz_hook_trampoline) {
            diag_log("QUIZ_HOOK install FAILED reason=alloc_trampoline err=%lu",
                     (unsigned long)GetLastError());
            goto fail_cleanup;
        }

        /* 4. Build trampoline: original 5 bytes + jmp back to target+5 */
        memcpy(g_quiz_hook_trampoline, g_quiz_hook_orig, 5);
        {
            DWORD tramp_addr = (DWORD)(DWORD_PTR)g_quiz_hook_trampoline;
            DWORD tgt_addr = (DWORD)(DWORD_PTR)target;
            DWORD jmp_back = (tgt_addr + 5) - (tramp_addr + 5 + 5);
            g_quiz_hook_trampoline[5] = 0xE9;
            *(DWORD*)(g_quiz_hook_trampoline + 6) = jmp_back;
            diag_log("QUIZ_HOOK trampoline=0x%08X jmp_back=0x%08X",
                     (unsigned)tramp_addr, (unsigned)jmp_back);
        }

        /* 5. Build shellcode at g_quiz_hook_code */
        build_quiz_shellcode(g_quiz_hook_code, (DWORD)(DWORD_PTR)g_quiz_hook_trampoline);
        diag_log("QUIZ_HOOK shellcode=0x%08X", (unsigned)(DWORD_PTR)g_quiz_hook_code);

        if (!m2_protect_code_rx(g_quiz_hook_trampoline, 16)) {
            diag_log("QUIZ_HOOK install FAILED reason=protect_trampoline_rx err=%lu",
                     (unsigned long)GetLastError());
            goto fail_cleanup;
        }
        if (!m2_protect_code_rx(g_quiz_hook_code, 64)) {
            diag_log("QUIZ_HOOK install FAILED reason=protect_code_rx err=%lu",
                     (unsigned long)GetLastError());
            goto fail_cleanup;
        }

        /* 6. VirtualProtect full page, write JMP, restore */
        GetSystemInfo(&si);
        page_size = si.dwPageSize ? si.dwPageSize : 4096;
        page_base = (BYTE*)((DWORD_PTR)target & ~((DWORD_PTR)page_size - 1));

        SetLastError(0);
        vp_ok = VirtualProtect(page_base, page_size, PAGE_EXECUTE_READWRITE, &old_prot);
        diag_log("QUIZ_HOOK VirtualProtect page=0x%08X size=%lu ok=%d old_prot=0x%08X err=%lu",
                 (unsigned)(DWORD_PTR)page_base, (unsigned long)page_size,
                 (int)vp_ok, (unsigned)old_prot, (unsigned long)GetLastError());
        if (!vp_ok) {
            diag_log("QUIZ_HOOK install FAILED reason=virtual_protect");
            goto fail_cleanup;
        }

        jmp_inst[0] = 0xE9;
        *(DWORD*)(jmp_inst + 1) = (DWORD)((DWORD_PTR)g_quiz_hook_code - ((DWORD_PTR)target + 5));
        diag_log("QUIZ_HOOK jmp rel32=0x%08X", (unsigned)*(DWORD*)(jmp_inst + 1));

        memcpy((void*)target, jmp_inst, 5);
        FlushInstructionCache(GetCurrentProcess(), (void*)target, 5);

        memcpy(after5, (void*)target, 5);
        quiz_hook_log_bytes("QUIZ_HOOK after5", after5, 5);

        vp_restore_ok = VirtualProtect(page_base, page_size, old_prot, &old_prot);
        diag_log("QUIZ_HOOK VirtualProtect restore ok=%d err=%lu",
                 (int)vp_restore_ok, (unsigned long)GetLastError());

        if (after5[0] != 0xE9) {
            diag_log("QUIZ_HOOK install FAILED reason=jmp_verify mismatch");
            if (vp_ok) {
                VirtualProtect(page_base, page_size, PAGE_EXECUTE_READWRITE, &old_prot);
                memcpy((void*)target, g_quiz_hook_orig, 5);
                FlushInstructionCache(GetCurrentProcess(), (void*)target, 5);
                VirtualProtect(page_base, page_size, old_prot, &old_prot);
            }
            goto fail_cleanup;
        }

        g_quiz_hook_installed = TRUE;
        diag_log("QUIZ_HOOK enabled target=0x%08X code=0x%08X trampoline=0x%08X",
                 (unsigned)(DWORD_PTR)target,
                 (unsigned)(DWORD_PTR)g_quiz_hook_code,
                 (unsigned)(DWORD_PTR)g_quiz_hook_trampoline);
        diag_log("QUIZ_HOOK g_quiz_hook_installed=%d", (int)g_quiz_hook_installed);
        return TRUE;

fail_cleanup:
        if (g_quiz_hook_code) { VirtualFree(g_quiz_hook_code, 0, MEM_RELEASE); g_quiz_hook_code = NULL; }
        if (g_quiz_hook_trampoline) { VirtualFree(g_quiz_hook_trampoline, 0, MEM_RELEASE); g_quiz_hook_trampoline = NULL; }
        g_quiz_hook_installed = FALSE;
        diag_log("QUIZ_HOOK g_quiz_hook_installed=%d", (int)g_quiz_hook_installed);
        return FALSE;

    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("QUIZ_HOOK install FAILED reason=exception code=0x%08X",
                 (unsigned)GetExceptionCode());
        if (g_quiz_hook_code) { VirtualFree(g_quiz_hook_code, 0, MEM_RELEASE); g_quiz_hook_code = NULL; }
        if (g_quiz_hook_trampoline) { VirtualFree(g_quiz_hook_trampoline, 0, MEM_RELEASE); g_quiz_hook_trampoline = NULL; }
        g_quiz_hook_installed = FALSE;
        diag_log("QUIZ_HOOK g_quiz_hook_installed=%d", (int)g_quiz_hook_installed);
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

static BOOL m2_region_writable(void* addr, SIZE_T need_bytes) {
    MEMORY_BASIC_INFORMATION mbi;
    if (!addr || need_bytes == 0) return FALSE;
    if (VirtualQuery(addr, &mbi, sizeof(mbi)) == 0) return FALSE;
    if (mbi.State != MEM_COMMIT) return FALSE;
    if (mbi.Protect & (PAGE_GUARD | PAGE_NOACCESS)) return FALSE;
    if (!(mbi.Protect & (PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY)))
        return FALSE;
    if (need_bytes > mbi.RegionSize) return FALSE;
    return TRUE;
}

/* 仅在 VirtualQuery 确认为可写区域后写入（禁止盲写） */
static BOOL m2_try_write_wstr(void* dest, const wchar_t* text, size_t bytes) {
    DWORD old_prot = 0;
    if (!dest || !text || bytes == 0) return FALSE;
    if (m2_region_writable(dest, bytes)) {
        memcpy(dest, text, bytes);
        return TRUE;
    }
    if (VirtualProtect(dest, bytes, PAGE_READWRITE, &old_prot)) {
        memcpy(dest, text, bytes);
        VirtualProtect(dest, bytes, old_prot, &old_prot);
        return TRUE;
    }
    return FALSE;
}

static BOOL write_edit_string(DWORD edit_obj, const wchar_t* text) {
    if (!edit_obj || !text) return FALSE;
    size_t len = wcslen(text);
    if (len > 31) len = 31;
    size_t bytes = (len + 1) * sizeof(wchar_t);
    __try {
        DWORD ptr = *(DWORD*)(edit_obj + 0x08);
        if (ptr > 0x10000 && ptr < 0x7FFF0000) {
            void* dest = (void*)(DWORD_PTR)ptr;
            if (m2_try_write_wstr(dest, text, bytes)) {
                diag_log("QUIZ_FILL write ptr=0x%08X text=%S", (unsigned int)ptr, text);
                return TRUE;
            }
        }
        void* inline_dest = (void*)(edit_obj + 0x08);
        if (m2_try_write_wstr(inline_dest, text, bytes)) {
            diag_log("QUIZ_FILL inline write offset+0x08 text=%S", text);
            return TRUE;
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("QUIZ_FILL write exception");
    }
    return FALSE;
}

static BOOL validate_pickup_shellcode(DWORD addr) {
    void* p;
    MEMORY_BASIC_INFORMATION mbi;
    if (!addr || addr < 0x10000) return FALSE;
    p = (void*)(ULONG_PTR)addr;
    if (VirtualQuery(p, &mbi, sizeof(mbi)) == 0) return FALSE;
    if (mbi.State != MEM_COMMIT) return FALSE;
    if (!(mbi.Protect & (PAGE_EXECUTE | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY)))
        return FALSE;
    if (mbi.RegionSize < 32) return FALSE;
    return TRUE;
}

static BOOL init_pipe_security_attributes(SECURITY_ATTRIBUTES* out_sa) {
    PSECURITY_DESCRIPTOR psd = NULL;
    if (!out_sa) return FALSE;
    if (!ConvertStringSecurityDescriptorToSecurityDescriptorA(
            "D:(A;;GA;;;OW)", SDDL_REVISION_1, &psd, NULL)) {
        return FALSE;
    }
    out_sa->nLength = sizeof(SECURITY_ATTRIBUTES);
    out_sa->lpSecurityDescriptor = psd;
    out_sa->bInheritHandle = FALSE;
    return TRUE;
}

/* 1=ok, 0=no base, 2=no anti, 3=no edit, 4=write fail, 5=confirm exception */
static int call_quiz_fill_and_submit(DWORD answer_val) {
    if (!g_game_base) { diag_log("QUIZ_FILL no game_base"); return 0; }
    DWORD anti = g_quiz_anti;
    if (!anti) anti = resolve_anti_ptr();
    if (!anti) { diag_log("QUIZ_FILL no anti"); return 2; }
    g_quiz_anti = anti;
    DWORD edit_obj = 0;
    DWORD control_id = 0;
    __try {
        edit_obj = *(DWORD*)(anti + 0x384);
        control_id = *(DWORD*)(anti + 0x388);
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("QUIZ_FILL read fields exception"); return 3;
    }
    if (!edit_obj) { diag_log("QUIZ_FILL no edit_obj"); return 3; }

    wchar_t answer_wstr[32];
    swprintf_s(answer_wstr, 32, L"%d", (int)answer_val);
    diag_log("QUIZ_FILL anti=0x%08X edit=0x%08X cid=0x%08X answer=%S",
        (unsigned int)anti, (unsigned int)edit_obj, (unsigned int)control_id, answer_wstr);

    if (!write_edit_string(edit_obj, answer_wstr)) {
        diag_log("QUIZ_FILL write_edit_string failed");
        return 4;
    }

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
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("QUIZ_FILL submit exception");
        return 5;
    }
}

/* ================================================================
 *  Main-thread command queue (shared mem + TimerProc)
 *  PIPE_THREAD: submit only. TIMER_MAIN_THREAD: execute one cmd/tick.
 * ================================================================ */

#define M2_MAIN_CMD_DEFAULT_TIMEOUT_MS  3500

/* 定义在文件后部，供 TimerProc 队列调用 */
static int call_use_item_action(DWORD item_id);
static int call_trade_sell(DWORD slot_index, DWORD count);
static int call_trade_buy(DWORD item_no, DWORD count);
static void call_npc_reply(DWORD reply_index);
static int call_quiz_fill_and_submit(DWORD answer_val);
static int call_move_to(float x, float y, float z);
static int call_pf_dump(DWORD scene_id);

static int pipe_submit_main_cmd(DWORD cmd, DWORD p1, DWORD p2, DWORD p3,
                                DWORD timeout_ms, int* result_out);

static BOOL main_cmd_needs_timer(DWORD cmd) {
    switch (cmd) {
    case M2_CMD_GROUND_PICKUP:
    case M2_CMD_USE_ITEM_SELF:
    case M2_CMD_USE_ITEM_ACTION:
    case M2_CMD_TRADE_SELL:
    case M2_CMD_TRADE_BUY:
    case M2_CMD_NPC_REPLY:
    case M2_CMD_QUIZ_SUBMIT:
    case M2_CMD_QUIZ_FILL_AND_SUBMIT:
    case M2_CMD_MOVE_TO:
    case M2_CMD_PF_DUMP:
        return TRUE;
    default:
        return FALSE;
    }
}

static void main_cmd_ack_idle_if_stale(void) {
    LONG cur = InterlockedCompareExchange(&g_shared->pending, 0, 0);
    if (cur == M2_PENDING_DONE || cur == M2_PENDING_ERROR) {
        InterlockedExchange(&g_shared->pending, M2_PENDING_IDLE);
    }
}

/* M2_CMD_ATTACK / M2_CMD_ATTACK_DIRECT_NOW: pipe-thread inline thiscall sub_6538B0 (never TimerProc). */
static int pipe_thread_attack_sub_6538B0(DWORD target_id, DWORD skill_id, DWORD flag) {
    if (!g_game_base && !find_game_module()) return 0;
    DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
    if (!stage) return 0;
    DWORD action = m2_read_ptr((BYTE*)(stage + OFFSET_STAGE_ACTION_SYSTEM));
    if (!action) return 0;
    DWORD func_addr = (DWORD)((BYTE*)g_game_base + ATTACK_DIRECT_OFFSET);
    int ret = 0;
    __try {
        __asm {
            mov ecx, action
            push flag
            push skill_id
            push target_id
            mov eax, func_addr
            call eax
            mov ret, eax
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        ret = 0;
    }
    return ret;
}

static int timer_do_pickup(DWORD ground_id) {
    int ret = 0;
    /* Never call Python-injected pickup shellcode on the game main thread (freeze risk). */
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
                push ground_id
                call func_addr
                mov ret, eax
            }
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("TIMER_MAIN_THREAD: PICKUP asm exception gid=%08X",
                 (unsigned long)ground_id);
        return 0;
    }
    return ret;
}

static int timer_do_use_item_instance(DWORD instance_id) {
    int ret = 0;
    __try {
        if (g_game_base) {
            DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
            DWORD itemSys = 0;
            if (stage) itemSys = m2_read_ptr((BYTE*)(stage + 0x48));
            if (itemSys) {
                DWORD func_addr = (DWORD)((BYTE*)g_game_base + 0x00620920);
                __asm {
                    mov ecx, itemSys
                    push instance_id
                    call func_addr
                    mov ret, eax
                }
            }
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
    return ret;
}

static void timer_execute_busy_request(void) {
    DWORD cmd = (DWORD)g_shared->command_type;
    DWORD p1 = g_shared->target_id;
    DWORD p2 = g_shared->skill_id;
    DWORD p3 = g_shared->flag;
    int ret = 0;
    DWORD err = M2_ERR_NONE;

    diag_log("TIMER_MAIN_THREAD: exec cmd=%lu p1=%lu p2=%lu p3=%lu tid=%lu",
             (unsigned long)cmd, (unsigned long)p1, (unsigned long)p2, (unsigned long)p3,
             (unsigned long)GetCurrentThreadId());

    __try {
        switch (cmd) {
        case M2_CMD_ATTACK:
            ret = timer_do_attack_wrapper(p1, p2, p3);
            diag_log("TIMER_MAIN_THREAD: ATTACK_WRAPPER target=%lu ret=%d mode=%d off=0x%08lX",
                     (unsigned long)p1, ret, g_attack_mode, (unsigned long)g_attack_offset);
            break;
        case M2_CMD_GROUND_PICKUP:
            ret = timer_do_pickup(g_shared->pickup_ground_id ? g_shared->pickup_ground_id : p1);
            break;
        case M2_CMD_USE_ITEM_SELF:
            ret = timer_do_use_item_instance(
                g_shared->use_item_instance_id ? g_shared->use_item_instance_id : p1);
            break;
        case M2_CMD_USE_ITEM_ACTION:
            ret = call_use_item_action(p1);
            break;
        case M2_CMD_TRADE_SELL:
            ret = call_trade_sell(p1, p2);
            break;
        case M2_CMD_TRADE_BUY:
            ret = call_trade_buy(p1, p2);
            break;
        case M2_CMD_NPC_REPLY:
            call_npc_reply(p1);
            ret = 1;
            break;
        case M2_CMD_QUIZ_SUBMIT:
        case M2_CMD_QUIZ_FILL_AND_SUBMIT:
            /* P0: quiz confirm via DLL disabled — keyboard-only in Runner */
            ret = 0;
            diag_log("TIMER_MAIN_THREAD: quiz submit disabled cmd=%lu",
                     (unsigned long)cmd);
            break;
        case M2_CMD_MOVE_TO: {
            /* Wire params are DWORD bit patterns; cast to int before /1000 for negative coords. */
            float mx = (float)(int)p1 / 1000.0f;
            float my = (float)(int)p2 / 1000.0f;
            float mz = (float)(int)p3 / 1000.0f;
            ret = call_move_to(mx, my, mz);
            break;
        }
        case M2_CMD_PF_DUMP:
            ret = call_pf_dump(p1);
            break;
        default:
            err = 0x0BADC0DE;
            ret = 0;
            diag_log("TIMER_MAIN_THREAD: unknown cmd=%lu", (unsigned long)cmd);
            break;
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        err = GetExceptionCode();
        ret = 0;
        diag_log("TIMER_MAIN_THREAD: exception cmd=%lu code=0x%08lX",
                 (unsigned long)cmd, (unsigned long)err);
    }

    g_shared->result = ret;
    g_shared->error_code = err;
    InterlockedExchange(
        &g_shared->pending,
        (err && err != M2_ERR_BUSY) ? M2_PENDING_ERROR : M2_PENDING_DONE);
    InterlockedIncrement(&g_shared->call_count);
    InterlockedIncrement(&g_call_count);
    diag_log("TIMER_MAIN_THREAD: done cmd=%lu ret=%d err=%lu pending=%ld",
             (unsigned long)cmd, ret, (unsigned long)err,
             (long)InterlockedCompareExchange(&g_shared->pending, 0, 0));
}

static int pipe_submit_main_cmd(DWORD cmd, DWORD p1, DWORD p2, DWORD p3,
                                DWORD timeout_ms, int* result_out) {
    if (!g_shared || !g_timer_id) {
        diag_log("PIPE_THREAD: submit cmd=%lu NOT_READY", (unsigned long)cmd);
        return M2_STATUS_NOT_READY;
    }
    LONG cur = InterlockedCompareExchange(&g_shared->pending, 0, 0);
    if (cur == M2_PENDING_BUSY) {
        diag_log("PIPE_THREAD: BUSY reject cmd=%lu", (unsigned long)cmd);
        return M2_STATUS_BUSY;
    }
    if (cur != M2_PENDING_IDLE) {
        main_cmd_ack_idle_if_stale();
        cur = InterlockedCompareExchange(&g_shared->pending, 0, 0);
        if (cur == M2_PENDING_BUSY) {
            diag_log("PIPE_THREAD: BUSY after ack cmd=%lu", (unsigned long)cmd);
            return M2_STATUS_BUSY;
        }
    }

    g_shared->command_type = (LONG)cmd;
    g_shared->target_id = p1;
    g_shared->skill_id = p2;
    g_shared->flag = p3;
    g_shared->result = 0;
    g_shared->error_code = M2_ERR_NONE;
    MemoryBarrier();
    InterlockedExchange(&g_shared->pending, M2_PENDING_BUSY);

    diag_log("PIPE_THREAD: submit cmd=%lu p1=%lu p2=%lu p3=%lu timeout=%lums",
             (unsigned long)cmd, (unsigned long)p1, (unsigned long)p2, (unsigned long)p3,
             (unsigned long)timeout_ms);

    DWORD start = GetTickCount();
    for (;;) {
        LONG state = InterlockedCompareExchange(&g_shared->pending, 0, 0);
        if (state == M2_PENDING_DONE) {
            if (result_out) *result_out = g_shared->result;
            InterlockedExchange(&g_shared->pending, M2_PENDING_IDLE);
            diag_log("PIPE_THREAD: completed cmd=%lu result=%d",
                     (unsigned long)cmd, g_shared->result);
            return M2_STATUS_OK;
        }
        if (state == M2_PENDING_ERROR) {
            if (result_out) *result_out = g_shared->result;
            InterlockedExchange(&g_shared->pending, M2_PENDING_IDLE);
            diag_log("PIPE_THREAD: error cmd=%lu err_code=%lu result=%d",
                     (unsigned long)cmd, (unsigned long)g_shared->error_code, g_shared->result);
            return M2_STATUS_ERROR;
        }
        if (GetTickCount() - start > timeout_ms) {
            g_shared->error_code = M2_ERR_TIMEOUT;
            /* Timeout: restore pending so later cmds are not stuck BUSY */
            InterlockedExchange(&g_shared->pending, M2_PENDING_IDLE);
            diag_log("PIPE_THREAD: TIMEOUT cmd=%lu after %lums",
                     (unsigned long)cmd, (unsigned long)timeout_ms);
            return M2_STATUS_ERROR;
        }
        Sleep(1);
    }
}

/* ================================================================
 *  SetTimer - TimerProc (主线程唯一执行入口)
 * ================================================================ */

static void CALLBACK attack_timer_proc(HWND hwnd, UINT uMsg, UINT_PTR idEvent, DWORD dwTime) {
    (void)hwnd;
    (void)uMsg;
    (void)idEvent;
    (void)dwTime;

    if (!g_shared) return;

    if (InterlockedCompareExchange(&g_shared->pending, 0, 0) != M2_PENDING_BUSY)
        return;

    timer_execute_busy_request();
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
    SECURITY_ATTRIBUTES sa;
    PSECURITY_DESCRIPTOR psd_to_free = NULL;
    _snprintf(name, sizeof(name), "%s%lu", M2_SHARED_MEM_NAME, (unsigned long)g_pid);

    if (init_pipe_security_attributes(&sa)) {
        psd_to_free = sa.lpSecurityDescriptor;
    } else {
        memset(&sa, 0, sizeof(sa));
        sa.nLength = sizeof(sa);
        sa.bInheritHandle = FALSE;
        sa.lpSecurityDescriptor = NULL;
    }

    g_shared_mem = CreateFileMappingA(
        INVALID_HANDLE_VALUE, &sa,
        PAGE_READWRITE,
        0, M2_SHARED_MEM_SIZE,
        name
    );
    if (psd_to_free) LocalFree(psd_to_free);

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

static BOOL read_player_world_from_obj(DWORD player_obj, float* out_x, float* out_y) {
    float x, y;
    if (!player_obj || !out_x || !out_y) return FALSE;
    /* CE 2026-05-26: player world xy at +0x10D88+0x50; +0x2F08 is monster layout only */
    x = m2_read_float((BYTE*)(player_obj + OFFSET_PLAYER_ACTOR_UNIT + OFFSET_PLAYER_UNIT_X));
    y = m2_read_float((BYTE*)(player_obj + OFFSET_PLAYER_ACTOR_UNIT + OFFSET_PLAYER_UNIT_Y));
    if (isfinite(x) && isfinite(y) && fabs(x) <= 100000.0f && fabs(y) <= 100000.0f
        && (fabs(x) > 1e-6f || fabs(y) > 1e-6f)) {
        *out_x = x;
        *out_y = y;
        return TRUE;
    }
    return FALSE;
}

static BOOL read_player_data(float* out_x, float* out_y, DWORD* out_id,
                              DWORD* out_hp, DWORD* out_mp, DWORD* out_bean, DWORD* out_mode) {
    if (!g_game_base) return FALSE;

    __try {
        *out_x = 0.0f;
        *out_y = 0.0f;
        DWORD client_ptr = m2_read_ptr((BYTE*)g_game_base + OFFSET_CLIENT_STATIC);
        *out_id = client_ptr ? m2_read_u32((BYTE*)client_ptr + OFFSET_CLIENT_PLAYER_ID) : 0;

        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        DWORD player_obj = 0;
        if (stage) {
            DWORD player_system = m2_read_ptr((BYTE*)(stage + OFFSET_STAGE_PLAYER_SYSTEM));
            if (player_system) {
                player_obj = m2_read_ptr((BYTE*)(player_system + OFFSET_PLAYER_OBJ));
                if (player_obj) {
                    *out_hp   = m2_read_u32((BYTE*)(player_obj + OFFSET_PLAYER_HP));
                    *out_mp   = m2_read_u32((BYTE*)(player_obj + OFFSET_PLAYER_MP));
                    *out_bean = m2_read_u32((BYTE*)(player_obj + OFFSET_PLAYER_BEAN));
                    *out_mode = m2_read_u32((BYTE*)(player_obj + OFFSET_PLAYER_MODE));
                    if (read_player_world_from_obj(player_obj, out_x, out_y))
                        return TRUE;
                }
            }
        }

        {
            float px = m2_read_float((BYTE*)g_game_base + OFFSET_PLAYER_X_STATIC);
            float py = m2_read_float((BYTE*)g_game_base + OFFSET_PLAYER_Y_STATIC);
            if (isfinite(px) && isfinite(py) && fabs(px) <= 100000.0f && fabs(py) <= 100000.0f) {
                *out_x = px;
                *out_y = py;
            }
        }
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
 *  Quiz / AntiCheat State
 * ================================================================ */

static DWORD resolve_anti_ptr(void) {
    if (!g_game_base) return 0;
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) return 0;
        DWORD gameui = m2_read_ptr((BYTE*)(stage + 0x34));
        if (!gameui) return 0;
        return m2_read_ptr((BYTE*)(gameui + 0x478));
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

static BOOL read_quiz_state(DWORD* out_active, DWORD* out_countdown, DWORD* out_retry) {
    if (!g_game_base) return FALSE;
    __try {
        DWORD anti = resolve_anti_ptr();
        if (!anti) return FALSE;
        DWORD cd = m2_read_u32((BYTE*)(anti + 0x38C));
        *out_active = (cd > 0) ? 1 : 0;
        *out_countdown = cd;
        *out_retry = 0;
        if (cd > 0) {
            g_quiz_anti = anti;
        } else {
            g_quiz_a2 = 0;
            g_quiz_a3 = 0;
            g_quiz_op = 0;
            g_quiz_new = FALSE;
            g_quiz_anti = 0;
        }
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

/* 0x00D96800(pathfind, filename) - thiscall — game opens file + writes Portal= lines */
/* 0x00D96590(pathfind, FILE*) - thiscall — low-level dump to an open FILE* */
static int pf_dump_file_nonempty(const char* path) {
    WIN32_FILE_ATTRIBUTE_DATA fad;
    ULONGLONG sz;
    if (!path || !path[0]) return 0;
    if (!GetFileAttributesExA(path, GetFileExInfoStandard, &fad)) return 0;
    if (fad.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) return 0;
    sz = ((ULONGLONG)fad.nFileSizeHigh << 32) | fad.nFileSizeLow;
    return (sz > 0) ? 1 : 0;
}

static int call_pf_dump_via_file(DWORD pathfind, const char* fname) {
    DWORD func_addr = (DWORD)((BYTE*)g_game_base + PF_DUMP_FUNC_V2);
    int ret = 0;
    __try {
        __asm {
            lea eax, fname
            push eax
            mov ecx, pathfind
            mov eax, func_addr
            call eax
            add esp, 4
            mov ret, eax
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("PF_DUMP V2 EXCEPTION code=0x%08X", (unsigned long)GetExceptionCode());
        return 0;
    }
    if (!pf_dump_file_nonempty(fname)) {
        diag_log("PF_DUMP V2 empty/missing path=%s ret=%d", fname, ret);
        return 0;
    }
    diag_log("PF_DUMP V2 OK path=%s ret=%d", fname, ret);
    return 1;
}

static int call_pf_dump_via_stream(DWORD pathfind, const char* fname) {
    FILE* fp = NULL;
    errno_t err;
    DWORD func_addr;
    int ret = 0;
    err = fopen_s(&fp, fname, "w");
    if (err != 0 || !fp) {
        diag_log("PF_DUMP V1 fopen_s FAIL err=%d path=%s", err, fname);
        return 0;
    }
    func_addr = (DWORD)((BYTE*)g_game_base + PF_DUMP_FUNC);
    __try {
        __asm {
            mov ecx, pathfind
            push fp
            mov eax, func_addr
            call eax
            mov ret, eax
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("PF_DUMP V1 EXCEPTION code=0x%08X", (unsigned long)GetExceptionCode());
        ret = 0;
    }
    fflush(fp);
    fclose(fp);
    if (!pf_dump_file_nonempty(fname)) {
        diag_log("PF_DUMP V1 empty path=%s ret=%d", fname, ret);
        return 0;
    }
    diag_log("PF_DUMP V1 OK path=%s ret=%d", fname, ret);
    return 1;
}

static int call_pf_dump(DWORD scene_id) {
    if (!g_game_base) { diag_log("PF_DUMP no base"); return 0; }
    __try {
        DWORD stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
        if (!stage) { diag_log("PF_DUMP no stage"); return 0; }
        DWORD pathfind = m2_read_ptr((BYTE*)(stage + 0xD0));
        if (!pathfind) { diag_log("PF_DUMP no pathfind"); return 0; }

        char fname[MAX_PATH];
        char leaf[96];
        sprintf_s(leaf, sizeof(leaf), "pf_dump_scene%u_%lu_%lu.txt",
                  (unsigned int)scene_id, (unsigned long)g_pid, (unsigned long)GetTickCount());
        m2_temp_file_path(leaf, fname, sizeof(fname));

        if (call_pf_dump_via_file(pathfind, fname))
            return 1;
        diag_log("PF_DUMP V2 failed, trying V1 FILE*");
        return call_pf_dump_via_stream(pathfind, fname);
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

/* TCtCreature::SetPathfindDest — same as ground click (sub_701140 → sub_672420). */
static BOOL resolve_player_actor_unit(DWORD* out_unit) {
    DWORD stage;
    DWORD player_system;
    DWORD player_obj;
    if (!out_unit || !g_game_base) return FALSE;
    *out_unit = 0;
    stage = m2_read_ptr((BYTE*)g_game_base + OFFSET_STAGE_STATIC);
    if (!stage) return FALSE;
    player_system = m2_read_ptr((BYTE*)(stage + OFFSET_STAGE_PLAYER_SYSTEM));
    if (!player_system) return FALSE;
    player_obj = m2_read_ptr((BYTE*)(player_system + OFFSET_PLAYER_OBJ));
    if (!player_obj) return FALSE;
    *out_unit = player_obj + OFFSET_PLAYER_ACTOR_UNIT;
    return TRUE;
}

static int call_move_to(float x, float y, float z) {
    DWORD unit = 0;
    float xyz[3];
    DWORD func_addr;
    int call_ret = 0;
    DWORD pf832 = 0;
    DWORD pf904 = 0;
    const float aux = 0.0f;
    const int mode = 0;
    float aux_bits;

    if (!g_game_base) {
        diag_log("MOVE_TO no game_base");
        return 0;
    }
    if (!resolve_player_actor_unit(&unit)) {
        diag_log("MOVE_TO no player actor unit");
        return 0;
    }

    xyz[0] = x;
    xyz[1] = y;
    xyz[2] = z;
    if (xyz[2] == 0.0f) {
        float cz = m2_read_float((BYTE*)(unit + OFFSET_PLAYER_UNIT_Z));
        if (cz != 0.0f) xyz[2] = cz;
    }

    pf832 = m2_read_u32((BYTE*)(unit + 832));
    pf904 = m2_read_ptr((BYTE*)(unit + 904));
    func_addr = (DWORD)((BYTE*)g_game_base + SET_PATHFIND_DEST_RVA);
    aux_bits = aux;
    diag_log("MOVE_TO func=0x%08X (base+0x%08X) expected_va~0x00672420",
             (unsigned)func_addr, (unsigned)SET_PATHFIND_DEST_RVA);

    if (pf832 != 1 || pf904 == 0) {
        diag_log("MOVE_TO precond pf832=%lu (want 1) pf904=0x%08X (want nonzero)",
                 (unsigned long)pf832, (unsigned int)pf904);
    }

    __try {
        /* __thiscall SetPathfindDest(this, float* xyz, float aux, int mode)
         * Stack args pushed right-to-left: mode, aux, xyz. */
        __asm {
            mov ecx, unit
            push mode
            push dword ptr aux_bits
            lea eax, xyz
            push eax
            mov eax, func_addr
            call eax
            mov call_ret, eax
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        diag_log("MOVE_TO exception code=0x%08lX unit=0x%08X pf832=%lu pf904=0x%08X",
                 (unsigned long)GetExceptionCode(), (unsigned int)unit,
                 (unsigned long)pf832, (unsigned int)pf904);
        return 0;
    }

    diag_log("MOVE_TO unit=0x%08X pf832=%lu pf904=0x%08X dest=(%.1f,%.1f,%.1f) aux=%.1f mode=%d call_ret=%d",
             (unsigned int)unit, (unsigned long)pf832, (unsigned int)pf904,
             xyz[0], xyz[1], xyz[2], aux, mode, call_ret);
    return 1;
}

/* ================================================================
 *  NPC Trade (Auto-Sell / Auto-Buy)
 *  参考 MEMORY_MAP.md §NPC Trade
 * ================================================================ */

/* 交易系统指针: [stage + 0x6C] = TCtTradeSystem* */
/* SellItem: 0x00C78D60 → RVA = 0x00878D60 */
/* BuyItem:  0x00C78B00 → RVA = 0x00878B00 */
/* TRADE_* from offsets_from_python.h */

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

        case M2_CMD_BUILD_INFO: {
            M2BuildInfoResponse rsp;
            memset(&rsp, 0, sizeof(rsp));
            rsp.magic = M2_PIPE_MAGIC;
            rsp.status = M2_STATUS_OK;
            rsp.call_count = g_call_count;
            strncpy(rsp.build_date, M2_DLL_BUILD_DATE, sizeof(rsp.build_date) - 1);
            strncpy(rsp.build_time, M2_DLL_BUILD_TIME, sizeof(rsp.build_time) - 1);
            strncpy(rsp.build_file, "m2_attack_dll.c", sizeof(rsp.build_file) - 1);
            strncpy(rsp.route, M2_DLL_ROUTE, sizeof(rsp.route) - 1);
            pipe_write_all(pipe, &rsp, sizeof(rsp));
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
            memset(&rsp, 0, sizeof(rsp));
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            if (!check_rate_limit()) {
                rsp.status = M2_STATUS_RATE_LIMITED;
                rsp.result = 0;
                diag_log("PIPE_THREAD: rate limited ATTACK timer_wrapper target=%lu",
                         (unsigned long)req.param1);
                pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
                break;
            }
            int result = 0;
            int status = pipe_submit_main_cmd(
                M2_CMD_ATTACK, (DWORD)req.param1, (DWORD)req.param2, (DWORD)req.param3,
                2000, &result);
            rsp.status = status;
            rsp.result = (DWORD)result;
            if (status == M2_STATUS_OK) {
                InterlockedIncrement(&g_call_count);
            }
            diag_log("PIPE_THREAD: ATTACK timer_wrapper_0522 target=%lu status=%d result=%d",
                     (unsigned long)req.param1, status, result);
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_ATTACK_DIRECT_NOW: {
            M2Response rsp;
            memset(&rsp, 0, sizeof(rsp));
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            if (!check_rate_limit()) {
                rsp.status = M2_STATUS_RATE_LIMITED;
                rsp.result = 0;
                diag_log("PIPE_THREAD: rate limited ATTACK cmd=%lu target=%lu",
                         (unsigned long)req.cmd, (unsigned long)req.param1);
                pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
                break;
            }
            diag_log("PIPE_THREAD: ATTACK pipe_thread_direct_legacy cmd=%lu target=%lu skill=%lu flag=%lu",
                     (unsigned long)req.cmd, (unsigned long)req.param1, (unsigned long)req.param2,
                     (unsigned long)req.param3);
            rsp.result = (DWORD)pipe_thread_attack_sub_6538B0(
                (DWORD)req.param1, (DWORD)req.param2, (DWORD)req.param3);
            rsp.status = M2_STATUS_OK;
            InterlockedIncrement(&g_call_count);
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SET_ATTACK_MODE: {
            M2Response rsp;
            memset(&rsp, 0, sizeof(rsp));
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            g_attack_mode = (int)req.param1;
            g_attack_wrapper = NULL;
            rsp.status = M2_STATUS_OK;
            rsp.result = 1;
            diag_log("PIPE_THREAD: SET_ATTACK_MODE mode=%d", g_attack_mode);
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SET_ATTACK_OFFSET: {
            M2Response rsp;
            memset(&rsp, 0, sizeof(rsp));
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            g_attack_offset = req.param1 ? (DWORD)req.param1 : ATTACK_WRAPPER_OFFSET;
            g_attack_wrapper = NULL;
            rsp.status = M2_STATUS_OK;
            rsp.result = resolve_attack_wrapper() ? 1 : 0;
            diag_log("PIPE_THREAD: SET_ATTACK_OFFSET off=0x%08lX ok=%lu",
                     (unsigned long)g_attack_offset, (unsigned long)rsp.result);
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
            memset(&qrsp, 0, sizeof(qrsp));
            qrsp.magic = M2_PIPE_MAGIC;
            qrsp.call_count = g_call_count;
            qrsp.hook_installed = g_quiz_hook_installed ? 1u : 0u;
            DWORD active = 0, cd = 0, retry = 0;
            if (read_quiz_state(&active, &cd, &retry)) {
                qrsp.status = active ? M2_STATUS_OK : M2_STATUS_NO_QUIZ;
                qrsp.active = active;
                qrsp.countdown = cd;
                qrsp.retry_count = retry;
                if (active && cd > 0) {
                    qrsp.a2 = g_quiz_a2;
                    qrsp.a3 = g_quiz_a3;
                    qrsp.op = g_quiz_op;
                    qrsp.anti_ptr = g_quiz_anti ? g_quiz_anti : resolve_anti_ptr();
                    if ((qrsp.a2 == 0 || qrsp.op == 0) && g_quiz_hook_installed) {
                        diag_log("QUIZ_STATE active operands=0/%lu/%lu hook=1 new=%d cd=%lu",
                                 (unsigned long)qrsp.a3, (unsigned long)qrsp.op,
                                 (int)g_quiz_new, (unsigned long)cd);
                    }
                } else {
                    qrsp.a2 = 0;
                    qrsp.a3 = 0;
                    qrsp.op = 0;
                    qrsp.anti_ptr = 0;
                    g_quiz_anti = 0;
                }
            } else {
                qrsp.status = M2_STATUS_ERROR;
            }
            pipe_write_all(pipe, &qrsp, sizeof(qrsp));
            break;
        }

        case M2_CMD_READ_QUIZ_CAPTURE: {
            /* One-shot g_quiz_new; operands stay until quiz inactive (read_quiz_state clears). */
            M2QuizCaptureResponse qcrsp;
            memset(&qcrsp, 0, sizeof(qcrsp));
            qcrsp.magic = M2_PIPE_MAGIC;
            qcrsp.call_count = g_call_count;
            qcrsp.hook_installed = g_quiz_hook_installed ? 1u : 0u;
            DWORD active = 0, cd = 0, retry = 0;
            read_quiz_state(&active, &cd, &retry);
            qcrsp.a2 = g_quiz_a2;
            qcrsp.a3 = g_quiz_a3;
            qcrsp.op = g_quiz_op;
            if (!g_quiz_hook_installed) {
                qcrsp.status = M2_STATUS_NO_QUIZ;
                qcrsp.diag_reason = M2_QUIZ_CAP_NO_HOOK;
                diag_log("READ_QUIZ_CAPTURE NO_HOOK active=%lu cd=%lu",
                         (unsigned long)active, (unsigned long)cd);
            } else if (!active || cd == 0) {
                qcrsp.status = M2_STATUS_NO_QUIZ;
                qcrsp.diag_reason = M2_QUIZ_CAP_INACTIVE;
            } else if (!g_quiz_new) {
                qcrsp.status = M2_STATUS_NO_QUIZ;
                qcrsp.diag_reason = M2_QUIZ_CAP_NO_NEW;
                if (qcrsp.a2 > 0 && qcrsp.op > 0) {
                    diag_log("READ_QUIZ_CAPTURE NO_NEW (operands retained) a2=%lu a3=%lu op=%lu",
                             (unsigned long)qcrsp.a2, (unsigned long)qcrsp.a3,
                             (unsigned long)qcrsp.op);
                } else {
                    diag_log("READ_QUIZ_CAPTURE NO_NEW hook not fired yet cd=%lu",
                             (unsigned long)cd);
                }
            } else if (qcrsp.a2 == 0 || qcrsp.op == 0) {
                qcrsp.status = M2_STATUS_NO_QUIZ;
                qcrsp.diag_reason = M2_QUIZ_CAP_ZERO_OPS;
                g_quiz_new = FALSE;
                diag_log("READ_QUIZ_CAPTURE ZERO_OPS new=1 a2=%lu op=%lu cd=%lu",
                         (unsigned long)qcrsp.a2, (unsigned long)qcrsp.op,
                         (unsigned long)cd);
            } else {
                qcrsp.status = M2_STATUS_OK;
                qcrsp.diag_reason = M2_QUIZ_CAP_OK;
                g_quiz_new = FALSE;
                diag_log("READ_QUIZ_CAPTURE OK a2=%lu a3=%lu op=%lu cd=%lu",
                         (unsigned long)qcrsp.a2, (unsigned long)qcrsp.a3,
                         (unsigned long)qcrsp.op, (unsigned long)cd);
            }
            if (!active || cd == 0) {
                g_quiz_new = FALSE;
                g_quiz_anti = 0;
            }
            pipe_write_all(pipe, &qcrsp, sizeof(qcrsp));
            break;
        }

        case M2_CMD_QUIZ_SUBMIT:
        case M2_CMD_QUIZ_FILL_AND_SUBMIT: {
            M2Response rsp;
            memset(&rsp, 0, sizeof(rsp));
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = M2_STATUS_NOT_READY;
            rsp.result = 0;
            diag_log("PIPE_THREAD: quiz submit disabled cmd=%lu (use keyboard)",
                     (unsigned long)req.cmd);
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
            M2Response rsp;
            memset(&rsp, 0, sizeof(rsp));
            int result = 0;
            int st = pipe_submit_main_cmd(
                M2_CMD_MOVE_TO,
                (DWORD)req.param1, (DWORD)req.param2, (DWORD)req.param3,
                M2_MAIN_CMD_DEFAULT_TIMEOUT_MS, &result);
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = st;
            rsp.result = (DWORD)result;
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

        case M2_CMD_TRADE_SELL:
        case M2_CMD_TRADE_BUY:
        case M2_CMD_NPC_REPLY: {
            M2Response rsp;
            memset(&rsp, 0, sizeof(rsp));
            int result = 0;
            int st = pipe_submit_main_cmd(
                req.cmd,
                (DWORD)req.param1, (DWORD)req.param2, (DWORD)req.param3,
                M2_MAIN_CMD_DEFAULT_TIMEOUT_MS, &result);
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = st;
            rsp.result = (DWORD)result;
            if (st == M2_STATUS_OK && req.cmd == M2_CMD_NPC_REPLY)
                rsp.result = 1;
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
            memset(&rsp, 0, sizeof(rsp));
            int result = 0;
            if (g_shared) g_shared->pickup_ground_id = (DWORD)req.param1;
            int st = pipe_submit_main_cmd(
                M2_CMD_GROUND_PICKUP,
                (DWORD)req.param1, 0, 0,
                M2_MAIN_CMD_DEFAULT_TIMEOUT_MS, &result);
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = st;
            rsp.result = (st == M2_STATUS_OK) ? 1 : (DWORD)result;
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
            M2Response rsp;
            memset(&rsp, 0, sizeof(rsp));
            int result = 0;
            if (g_shared) g_shared->use_item_instance_id = (DWORD)req.param1;
            int st = pipe_submit_main_cmd(
                M2_CMD_USE_ITEM_SELF,
                (DWORD)req.param1, 0, 0, 3000, &result);
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = st;
            rsp.result = (DWORD)result;
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_SET_PICKUP_SHELL: {
            M2Response rsp;
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            g_shared->pickup_shellcode = 0;
            if (req.param1 == 0) {
                rsp.status = M2_STATUS_OK;
                rsp.result = 0;
            } else {
                rsp.status = M2_STATUS_OK;
                rsp.result = 0;
                diag_log("PIPE_THREAD: SET_PICKUP_SHELL ignored addr=%p (use DLL internal pickup)",
                         (void*)(ULONG_PTR)req.param1);
            }
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_USE_ITEM_ACTION: {
            M2Response rsp;
            memset(&rsp, 0, sizeof(rsp));
            int result = 0;
            int st = pipe_submit_main_cmd(
                M2_CMD_USE_ITEM_ACTION,
                (DWORD)req.param1, 0, 0, 3000, &result);
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = st;
            rsp.result = (DWORD)result;
            diag_log("PIPE_THREAD: USE_ITEM_ACTION id=0x%08X st=%u ret=%d",
                     (unsigned long)req.param1, (unsigned)st, result);
            pipe_write_all(pipe, &rsp, M2_RSP_SIZE);
            break;
        }

        case M2_CMD_PF_DUMP: {
            M2Response rsp;
            memset(&rsp, 0, sizeof(rsp));
            int result = 0;
            int st = pipe_submit_main_cmd(
                M2_CMD_PF_DUMP,
                (DWORD)req.param1, 0, 0,
                M2_MAIN_CMD_DEFAULT_TIMEOUT_MS, &result);
            rsp.magic = M2_PIPE_MAGIC;
            rsp.call_count = g_call_count;
            rsp.status = st;
            rsp.result = (DWORD)result;
            diag_log("CMD_PF_DUMP scene=%lu st=%d ret=%d (main thread)",
                     (unsigned long)req.param1, st, result);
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
        SECURITY_ATTRIBUTES sa;
        PSECURITY_DESCRIPTOR psd_to_free = NULL;
        if (init_pipe_security_attributes(&sa)) {
            psd_to_free = sa.lpSecurityDescriptor;
        } else {
            memset(&sa, 0, sizeof(sa));
            sa.nLength = sizeof(sa);
            sa.bInheritHandle = FALSE;
            sa.lpSecurityDescriptor = NULL;
        }
        HANDLE pipe = CreateNamedPipeA(
            pipe_name,
            PIPE_ACCESS_DUPLEX,
            PIPE_TYPE_BYTE | PIPE_WAIT,
            PIPE_UNLIMITED_INSTANCES,
            65536, 65536, 0, &sa
        );
        if (psd_to_free) LocalFree(psd_to_free);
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
    g_rate_cs_initialized = TRUE;
    find_game_module();
    create_shared_mem();
    diag_init();
    diag_log("DLL_BUILD date=%s time=%s file=m2_attack_dll.c route=%s",
             M2_DLL_BUILD_DATE, M2_DLL_BUILD_TIME, M2_DLL_ROUTE);
    diag_log("DLL V3 (SetTimer) starting timer install...");
    install_timer();
    diag_log("timer %s hwnd=0x%08X main_tid=%lu",
             g_timer_id ? "OK" : "FAILED",
             (unsigned)(DWORD_PTR)g_game_hwnd, (unsigned long)g_main_thread_id);
    g_pipe_thread = (HANDLE)_beginthreadex(NULL, 0, pipe_server_thread, NULL, 0, NULL);
    diag_log("pipe_thread=%s", g_pipe_thread ? "OK" : "FAILED");
    return (g_pipe_thread != NULL);
}

static void wake_pipe_shutdown(void) {
    char pipe_name[128];
    _snprintf(pipe_name, sizeof(pipe_name),
              "\\\\.\\pipe\\M2RunnerV2_Attack_%lu", (unsigned long)g_pid);
    HANDLE pipe = CreateFileA(pipe_name, GENERIC_READ | GENERIC_WRITE,
                               0, NULL, OPEN_EXISTING, 0, NULL);
    if (pipe == INVALID_HANDLE_VALUE) return;
    M2Request req;
    M2Response rsp;
    DWORD bytes = 0;
    memset(&req, 0, sizeof(req));
    req.magic = M2_PIPE_MAGIC;
    req.version = M2_PIPE_VERSION;
    req.cmd = M2_CMD_SHUTDOWN;
    if (WriteFile(pipe, &req, sizeof(req), &bytes, NULL)) {
        ReadFile(pipe, &rsp, M2_RSP_SIZE, &bytes, NULL);
    }
    CloseHandle(pipe);
}

__declspec(dllexport) void M2_StopPipeServer(void) {
    g_running = FALSE;
    wake_pipe_shutdown();
    if (g_pipe_thread) {
        WaitForSingleObject(g_pipe_thread, 3000);
        CloseHandle(g_pipe_thread);
        g_pipe_thread = NULL;
    }
    cleanup_quiz_hook();
    remove_timer();
    destroy_shared_mem();
    diag_close();
    if (g_rate_cs_initialized) {
        DeleteCriticalSection(&g_rate_cs);
        g_rate_cs_initialized = FALSE;
    }
}

__declspec(dllexport) BOOL M2_IsRunning(void) { return g_running; }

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
    {
        int i;
        BOOL hooked = FALSE;
        for (i = 0; i < 5 && !hooked; i++) {
            if (i > 0) Sleep(200);
            hooked = install_quiz_hook();
        }
        if (!hooked) {
            diag_log("QUIZ_HOOK install FAILED reason=exhausted_retries base=0x%08X",
                     (unsigned)(DWORD_PTR)g_game_base);
        }
    }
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
        g_running = FALSE;
        wake_pipe_shutdown();
        remove_timer();
        /* Do not WaitForSingleObject/CloseHandle here — loader lock may deadlock */
        g_pipe_thread = NULL;
        destroy_shared_mem();
        if (g_rate_cs_initialized) {
            DeleteCriticalSection(&g_rate_cs);
            g_rate_cs_initialized = FALSE;
        }
        break;
    }
    return TRUE;
}
