/* Groundwork launcher adaptation of veilednet/groundwork-rake-mod (MIT).
 * See LICENSE.txt. This named plug-in is loaded only by the private Rake session.
 * Steam 0.1.4.10 uses the updated size argument, volume and terrain fields.
 */
#define RAKEMOD_VERSION L"1.0.1"
#define RAKEMOD_VERSION_A "1.0.1"

typedef unsigned long long u64;
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef unsigned short WCHAR; /* wchar_t is not a C keyword without headers */
typedef void *HANDLE, *HWND, *HINSTANCE, *HMODULE, *HDC, *HFONT, *HBRUSH, *HGDIOBJ, *HICON, *HCURSOR, *HMENU,
    *HBITMAP;
typedef int BOOL;
typedef unsigned long DWORD;
typedef unsigned int UINT;
typedef long LONG;
typedef u64 WPARAM, SIZE_T, UINT_PTR;
typedef long long LPARAM, LRESULT;
typedef LRESULT (*WNDPROC)(HWND, UINT, WPARAM, LPARAM);
#define IMP __declspec(dllimport)

typedef struct { LONG left, top, right, bottom; } RECT;
typedef struct { LONG x, y; } POINT;
typedef struct { LONG cx, cy; } SIZE;
typedef struct { HWND hwnd; UINT message; WPARAM wParam; LPARAM lParam; DWORD time; POINT pt; DWORD priv; } MSG;
typedef struct {
    UINT cbSize, style; WNDPROC lpfnWndProc; int cbClsExtra, cbWndExtra; HINSTANCE hInstance; HICON hIcon;
    HCURSOR hCursor; HBRUSH hbrBackground; const WCHAR *lpszMenuName, *lpszClassName; HICON hIconSm;
} WNDCLASSEXW;
typedef struct {
    void *BaseAddress, *AllocationBase; DWORD AllocationProtect; u16 PartitionId; SIZE_T RegionSize;
    DWORD State, Protect, Type;
} MEMORY_BASIC_INFORMATION;
typedef struct {
    DWORD biSize; LONG biWidth, biHeight; u16 biPlanes, biBitCount; DWORD biCompression, biSizeImage;
    LONG biXPelsPerMeter, biYPelsPerMeter; DWORD biClrUsed, biClrImportant;
} BITMAPINFOHEADER;
typedef struct { BITMAPINFOHEADER h; DWORD colors[1]; } BITMAPINFO;
typedef struct { u8 op, flags, alpha, format; } BLENDFUNCTION;
typedef struct { u16 year, month, dow, day, hour, minute, second, ms; } SYSTEMTIME;

/* kernel32 */
IMP BOOL DisableThreadLibraryCalls(HMODULE);
IMP HANDLE CreateThread(void *, SIZE_T, DWORD (*)(void *), void *, DWORD, DWORD *);
IMP HMODULE GetModuleHandleW(const WCHAR *);
IMP DWORD GetEnvironmentVariableW(const WCHAR *, WCHAR *, DWORD);
IMP DWORD GetModuleFileNameW(HMODULE, WCHAR *, DWORD);
IMP DWORD GetPrivateProfileStringW(const WCHAR *, const WCHAR *, const WCHAR *, WCHAR *, DWORD, const WCHAR *);
IMP BOOL WritePrivateProfileStringW(const WCHAR *, const WCHAR *, const WCHAR *, const WCHAR *);
IMP SIZE_T VirtualQuery(const void *, MEMORY_BASIC_INFORMATION *, SIZE_T);
IMP void *VirtualAlloc(void *, SIZE_T, DWORD, DWORD);
IMP BOOL VirtualProtect(void *, SIZE_T, DWORD, DWORD *);
IMP BOOL FlushInstructionCache(HANDLE, const void *, SIZE_T);
IMP HANDLE GetCurrentProcess(void);
IMP DWORD GetCurrentProcessId(void);
IMP HANDLE CreateFileW(const WCHAR *, DWORD, DWORD, void *, DWORD, DWORD, HANDLE);
IMP BOOL WriteFile(HANDLE, const void *, DWORD, DWORD *, void *);
IMP BOOL CloseHandle(HANDLE);
IMP BOOL ReadProcessMemory(HANDLE, const void *, void *, SIZE_T, SIZE_T *);
IMP BOOL WriteProcessMemory(HANDLE, void *, const void *, SIZE_T, SIZE_T *);
IMP void Sleep(DWORD);
IMP void GetLocalTime(SYSTEMTIME *);
/* user32 */
IMP unsigned short RegisterClassExW(const WNDCLASSEXW *);
IMP HWND CreateWindowExW(DWORD, const WCHAR *, const WCHAR *, DWORD, int, int, int, int, HWND, HMENU, HINSTANCE, void *);
IMP LRESULT DefWindowProcW(HWND, UINT, WPARAM, LPARAM);
IMP BOOL GetMessageW(MSG *, HWND, UINT, UINT);
IMP BOOL TranslateMessage(const MSG *);
IMP LRESULT DispatchMessageW(const MSG *);
IMP BOOL RegisterHotKey(HWND, int, UINT, UINT);
IMP BOOL UnregisterHotKey(HWND, int);
IMP UINT_PTR SetTimer(HWND, UINT_PTR, UINT, void *);
IMP BOOL KillTimer(HWND, UINT_PTR);
IMP HWND GetForegroundWindow(void);
IMP DWORD GetWindowThreadProcessId(HWND, DWORD *);
IMP BOOL GetClientRect(HWND, RECT *);
IMP BOOL ClientToScreen(HWND, POINT *);
IMP BOOL SetWindowPos(HWND, HWND, int, int, int, int, UINT);
IMP BOOL ShowWindow(HWND, int);
IMP BOOL IsIconic(HWND);
IMP int FillRect(HDC, const RECT *, HBRUSH);
IMP int DrawTextW(HDC, const WCHAR *, int, RECT *, UINT);
IMP UINT GetDpiForWindow(HWND);
IMP BOOL UpdateLayeredWindow(HWND, HDC, POINT *, SIZE *, HDC, POINT *, DWORD, BLENDFUNCTION *, DWORD);
/* gdi32 */
IMP HFONT CreateFontW(int, int, int, int, int, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, const WCHAR *);
IMP HGDIOBJ SelectObject(HDC, HGDIOBJ);
IMP int SetBkMode(HDC, int);
IMP DWORD SetTextColor(HDC, DWORD);
IMP HBRUSH CreateSolidBrush(DWORD);
IMP BOOL DeleteObject(HGDIOBJ);
IMP HDC CreateCompatibleDC(HDC);
IMP BOOL DeleteDC(HDC);
IMP HBITMAP CreateDIBSection(HDC, const BITMAPINFO *, UINT, void **, HANDLE, DWORD);

int _fltused = 1; /* floats without the C runtime */

void *memset(void *, int, SIZE_T);
void *memcpy(void *, const void *, SIZE_T);
#pragma function(memset)
void *memset(void *d, int c, SIZE_T n)
{
    volatile u8 *p = (volatile u8 *)d;
    while (n--) *p++ = (u8)c;
    return d;
}
#pragma function(memcpy)
void *memcpy(void *d, const void *s, SIZE_T n)
{
    volatile u8 *p = (volatile u8 *)d;
    const u8 *q = (const u8 *)s;
    while (n--) *p++ = *q++;
    return d;
}

#define STOCK_RATE 2.8f
#define STOCK_SIZE 0.75f
#define GAME_MAX_SIZE 6.0f
/* Offsets relative to the speed instruction and to the player context (rbx). */
typedef struct { u32 size_op, moved, terrain_limit; } RakeLayout;
static const RakeLayout steam_01410 = {0x5f, 0x1130, 0x1db0};
static const RakeLayout *g_layout;

static const float SPEEDS[] = {1, 2, 3, 5, 10, 20, 30};
#define NSPEEDS 7
static const float SIZES[] = {1, 1.5f, 2, 3, 4, 6, 8};
#define NSIZES 7
enum { HUD_RAKING, HUD_ALWAYS, HUD_OFF, NHUD };
static const WCHAR *const HUD_NAMES[NHUD] = {L"While raking", L"Always", L"Off"};
static const WCHAR *const HUD_INI[NHUD] = {L"raking", L"always", L"off"};

/* colours: GDI wants 0x00BBGGRR */
#define RGB(r, g, b) ((DWORD)(r) | ((DWORD)(g) << 8) | ((DWORD)(b) << 16))
#define C_CARD RGB(0x15, 0x17, 0x1c)
#define C_ROW RGB(0x23, 0x27, 0x31)
#define C_TRACK RGB(0x2e, 0x33, 0x3e)
#define C_ACCENT RGB(0xf2, 0xa9, 0x3b)
#define C_TEXT RGB(0xec, 0xee, 0xf2)
#define C_MUTED RGB(0x8b, 0x91, 0xa0)
#define C_FILL RGB(0x6b, 0x71, 0x80)
#define C_GOOD RGB(0x5b, 0xd6, 0x8a)
#define C_ERR RGB(0xf0, 0x6a, 0x6a)
#define CARD_ALPHA 242

/* ======================================================================================= state */
static HINSTANCE g_inst;
static WCHAR g_dir[600], g_ini[640], g_log[640], g_keyname[24] = L"Home";
static float g_mult = 10.0f, g_size = 1.0f;
static int g_hud = HUD_RAKING, g_welcome = 1, g_menu_vk = 0x24; /* Home; 0 = no menu */
static u8 *g_page;                     /* our page: magic, value, counter, player, stub */
static volatile float *g_cave;         /* page + 8 */
static volatile u64 *g_count;          /* page + 0x10 */
static volatile u64 *g_player;         /* page + 0x18 */
static u8 *g_site, *g_base, *g_size_imm;
static WCHAR g_err[200];

/* ======================================================================================= helpers */
static int wlen(const WCHAR *s) { int n = 0; while (s[n]) n++; return n; }
static WCHAR *wcat(WCHAR *d, const WCHAR *s) { WCHAR *e = d + wlen(d); while ((*e++ = *s++)) ; return d; }
static WCHAR *wcpy(WCHAR *d, const WCHAR *s) { d[0] = 0; return wcat(d, s); }
static WCHAR up(WCHAR c) { return (c >= 'a' && c <= 'z') ? (WCHAR)(c - 32) : c; }
static int wieq(const WCHAR *a, const WCHAR *b)
{
    while (*a && *b && up(*a) == up(*b)) a++, b++;
    return *a == 0 && *b == 0;
}
static void wint(WCHAR *d, u64 v, int base, int width)
{
    WCHAR t[24]; int n = 0;
    do { int k = (int)(v % base); t[n++] = (WCHAR)(k < 10 ? '0' + k : 'a' + k - 10); v /= base; } while (v);
    while (n < width) t[n++] = '0';
    d += wlen(d);
    while (n) *d++ = t[--n];
    *d = 0;
}
static void wnum(WCHAR *d, float v, int decimals) /* appends v with up to `decimals`, trailing zeros cut */
{
    int scale = 1, i;
    for (i = 0; i < decimals; i++) scale *= 10;
    if (v < 0) { wcat(d, L"-"); v = -v; }
    u64 x = (u64)(v * scale + 0.5f);
    wint(d, x / scale, 10, 1);
    u64 frac = x % scale;
    if (frac) {
        WCHAR f[8]; int n = decimals;
        f[0] = '.';
        for (i = decimals; i >= 1; i--) { f[i] = (WCHAR)('0' + frac % 10); frac /= 10; }
        while (n > 0 && f[n] == '0') n--;
        f[n + 1] = 0;
        wcat(d, f);
    }
}
static void wmult(WCHAR *d, float m) { wnum(d, m, 1); wcat(d, L"\x00D7"); } /* 2.5x */
static float wtof(const WCHAR *s)
{
    float v = 0, scale = 0;
    for (; *s; s++) {
        if (*s >= '0' && *s <= '9') {
            if (scale) { v += (*s - '0') * scale; scale *= 0.1f; }
            else v = v * 10 + (*s - '0');
        } else if ((*s == '.' || *s == ',') && !scale) scale = 0.1f;
        else if (*s != ' ') break;
    }
    return v;
}
static int vk_of(const WCHAR *k)
{
    if (up(k[0]) == 'F' && k[1] >= '1' && k[1] <= '9') {
        int n = k[1] - '0';
        if (k[2] >= '0' && k[2] <= '9' && !k[3]) n = n * 10 + k[2] - '0';
        else if (k[2]) return -1;
        return (n >= 1 && n <= 24) ? 0x6F + n : -1;
    }
    if (wieq(k, L"INSERT")) return 0x2D;
    if (wieq(k, L"HOME")) return 0x24;
    if (wieq(k, L"END")) return 0x23;
    if (wieq(k, L"PAGEUP")) return 0x21;
    if (wieq(k, L"PAGEDOWN")) return 0x22;
    if (wieq(k, L"PAUSE")) return 0x13;
    if (wieq(k, L"SCROLLLOCK")) return 0x91;
    if (wieq(k, L"NONE") || wieq(k, L"OFF")) return 0;
    return -1;
}
static float fsqrt(float x) /* Newton, good to ~1e-6 for our corner maths */
{
    if (x <= 0) return 0;
    float r = x > 1 ? x : 1;
    for (int i = 0; i < 12; i++) r = 0.5f * (r + x / r);
    return r;
}

/* ======================================================================================= log */
/* rake_mod.log next to the game, rewritten every game start: the first thing to attach to a bug report */
static void logw(const WCHAR *s)
{
    char buf[480]; int n = 0;
    WCHAR ts[32] = {0};
    SYSTEMTIME t;
    GetLocalTime(&t);
    wint(ts, t.hour, 10, 2); wcat(ts, L":"); wint(ts, t.minute, 10, 2); wcat(ts, L":"); wint(ts, t.second, 10, 2);
    wcat(ts, L"  ");
    HANDLE f = CreateFileW(g_log, 4 /*FILE_APPEND_DATA*/, 1 | 2, 0, 4 /*OPEN_ALWAYS*/, 0x80, 0);
    if (f == (HANDLE)-1) return;
    for (const WCHAR *p = ts; *p; p++) buf[n++] = (char)*p;
    while (*s && n < 476) { WCHAR c = *s++; buf[n++] = (char)(c < 128 ? c : c == 0xD7 ? 'x' : '?'); }
    buf[n++] = '\r'; buf[n++] = '\n';
    DWORD w; WriteFile(f, buf, (DWORD)n, &w, 0);
    CloseHandle(f);
}

static int has_stock_size(const u8 *op)
{
    /* mov dword ptr [rsp+0x20], 0.75f */
    return op[0] == 0xc7 && op[1] == 0x44 && op[2] == 0x24 && op[3] == 0x20 &&
           *(const float *)(op + 4) == STOCK_SIZE;
}

static u8 *find_site(u8 *base)
{
    u32 pe = *(u32 *)(base + 0x3C);
    u16 nsec = *(u16 *)(base + pe + 6), optsz = *(u16 *)(base + pe + 20);
    u32 stamp = *(u32 *)(base + pe + 8);
    if (stamp != 0x6b11959b) return 0;
    g_layout = &steam_01410;
    u8 *sec = base + pe + 24 + optsz;
    for (int i = 0; i < nsec; i++, sec += 40) {
        if (!(sec[0] == '.' && sec[1] == 't' && sec[2] == 'e' && sec[3] == 'x' && sec[4] == 't')) continue;
        u8 *p = base + *(u32 *)(sec + 12), *end = p + *(u32 *)(sec + 8) - 0x80;
        for (; p < end; p++) {
            /* xorps xmm1,xmm1 ; maxss xmm1,xmm6 ; movss xmm0,[rip+?] ; minss xmm0,xmm1 ; mulss xmm0,[rip+?] ; call */
            if (p[0] != 0x0f || p[1] != 0x57 || p[2] != 0xc9 || p[3] != 0xf3 || p[4] != 0x0f || p[5] != 0x5f ||
                p[6] != 0xce || p[7] != 0xf3 || p[8] != 0x0f || p[9] != 0x10 || p[10] != 0x05 || p[15] != 0xf3 ||
                p[16] != 0x0f || p[17] != 0x5d || p[18] != 0xc1 || p[19] != 0xf3 || p[20] != 0x0f ||
                p[21] != 0x59 || p[22] != 0x05 || p[27] != 0xe8)
                continue;
            u8 *ins = p + 0x13;
            float *t = (float *)(ins + 8 + *(int *)(ins + 4));
            if (*t != -STOCK_RATE || !has_stock_size(ins + g_layout->size_op)) continue;
            /* The newer call loads the terrain from rbx+0x1958. Its limit is at +0x458. */
            if (ins[0x2c] != 0x4c || ins[0x2d] != 0x8d || ins[0x2e] != 0xbb || *(u32 *)(ins + 0x2f) != 0x1958 ||
                 ins[0x77] != 0xe8) continue;
            return ins;
        }
    }
    return 0;
}

static u8 *alloc_near(u8 *site, u8 *base)
{
    MEMORY_BASIC_INFORMATION mbi;
    u64 lo = (u64)site - 0x7FF00000ull, hi = (u64)site + 0x7FF00000ull, addr;
    addr = ((u64)base - 0x10000) & ~0xFFFFull; /* free regions below the image, nearest first */
    for (int i = 0; i < 20000 && addr >= lo; i++) {
        if (!VirtualQuery((void *)addr, &mbi, sizeof mbi)) break;
        u64 b = (u64)mbi.BaseAddress, e = b + mbi.RegionSize;
        if (mbi.State == 0x10000 /*MEM_FREE*/) {
            u64 cand = (e - 0x1000) & ~0xFFFFull;
            if (cand >= b && cand >= lo) {
                void *p = VirtualAlloc((void *)cand, 0x1000, 0x3000, 0x40 /*PAGE_EXECUTE_READWRITE*/);
                if (p) return (u8 *)p;
            }
        }
        u64 ab = mbi.AllocationBase ? (u64)mbi.AllocationBase : b;
        if (ab < 0x20000) break;
        addr = (ab - 0x10000) & ~0xFFFFull;
    }
    addr = (u64)base; /* then above it */
    for (int i = 0; i < 20000 && addr <= hi; i++) {
        if (!VirtualQuery((void *)addr, &mbi, sizeof mbi)) break;
        u64 b = (u64)mbi.BaseAddress, e = b + mbi.RegionSize;
        if (mbi.State == 0x10000) {
            u64 cand = (b + 0xFFFF) & ~0xFFFFull;
            if (cand + 0x1000 <= e && cand <= hi) {
                void *p = VirtualAlloc((void *)cand, 0x1000, 0x3000, 0x40);
                if (p) return (u8 *)p;
            }
        }
        addr = e;
    }
    return 0;
}

static int code_write(u8 *at, const u8 *bytes, int n)
{
    DWORD old;
    if (!VirtualProtect(at, (SIZE_T)n, 0x40, &old)) return 0;
    memcpy(at, bytes, (SIZE_T)n);
    VirtualProtect(at, (SIZE_T)n, old, &old);
    FlushInstructionCache(GetCurrentProcess(), at, (SIZE_T)n);
    return 1;
}
static void put32(u8 *p, int v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); p[2] = (u8)(v >> 16); p[3] = (u8)(v >> 24); }

/* ---------------------------------------------------------------- the green rake square outline
 * 4 thin boxes (child entities). Their local position + scale come from a table in .rdata:
 * per bar {x, y, z, scale x, scale y, scale z}, built for the stock 0.75 m square.
 *  - at load the table is rewritten, so every outline the game spawns has our size;
 *  - after a size change a background thread finds the existing bars' Transforms in memory
 *    (rotation 0,0,0,1 + position + scale = 40 bytes, an exact match) and rewrites them, through
 *    Read/WriteProcessMemory on itself so memory the game frees meanwhile can't crash it.
 *    Patterns live in static (image) memory so the scan never matches its own copies. */
static const float BAR_STOCK[4][6] = {
    {0.0f, 0.012f, -0.375f, 0.75f, 0.014f, 0.018f},
    {0.0f, 0.012f, 0.375f, 0.75f, 0.014f, 0.018f},
    {-0.375f, 0.012f, 0.0f, 0.018f, 0.014f, 0.75f},
    {0.375f, 0.012f, 0.0f, 0.018f, 0.014f, 0.75f},
};
static float *g_table;
static volatile float g_outline_s = 1.0f, g_want_s = 1.0f;
static float g_pat_old[4][10], g_pat_new[4][10];
static u8 g_scanbuf[(1 << 20) + 64];

static void bar_vals(int i, float s, float *out6)
{
    for (int k = 0; k < 6; k++) out6[k] = BAR_STOCK[i][k];
    out6[0] *= s;
    out6[2] *= s;
    if (out6[3] > 0.5f) out6[3] *= s;
    if (out6[5] > 0.5f) out6[5] *= s;
}

static float *find_table(u8 *base)
{
    u32 pe = *(u32 *)(base + 0x3C);
    u16 nsec = *(u16 *)(base + pe + 6), optsz = *(u16 *)(base + pe + 20);
    u8 *sec = base + pe + 24 + optsz;
    for (int i = 0; i < nsec; i++, sec += 40) {
        if (!(sec[0] == '.' && sec[1] == 'r' && sec[2] == 'd' && sec[3] == 'a' && sec[4] == 't')) continue;
        u32 *p = (u32 *)(base + *(u32 *)(sec + 12));
        u32 *end = p + (*(u32 *)(sec + 8) - 96) / 4;
        const u32 *want = (const u32 *)BAR_STOCK;
        for (; p < end; p++) {
            if (p[2] != want[2] || p[3] != want[3]) continue;
            int k = 0;
            while (k < 24 && p[k] == want[k]) k++;
            if (k == 24) return (float *)p;
        }
    }
    return 0;
}

static void write_table(float s)
{
    if (!g_table) return;
    for (int i = 0; i < 4; i++) bar_vals(i, s, g_table + 6 * i);
}

static int scan_replace(float from, float to)
{
    MEMORY_BASIC_INFORMATION mbi;
    HANDLE me = GetCurrentProcess();
    int found = 0;
    for (int i = 0; i < 4; i++) {
        g_pat_old[i][0] = g_pat_old[i][1] = g_pat_old[i][2] = 0.0f; g_pat_old[i][3] = 1.0f;
        g_pat_new[i][0] = g_pat_new[i][1] = g_pat_new[i][2] = 0.0f; g_pat_new[i][3] = 1.0f;
        bar_vals(i, from, &g_pat_old[i][4]);
        bar_vals(i, to, &g_pat_new[i][4]);
    }
    u32 key = *(u32 *)&g_pat_old[0][8]; /* scale y 0.014, the same in all four */
    u64 addr = 0x10000;
    while (addr < 0x7FFFFFFF0000ull) {
        if (!VirtualQuery((void *)addr, &mbi, sizeof mbi)) break;
        u64 b = (u64)mbi.BaseAddress, size = mbi.RegionSize;
        if (mbi.State == 0x1000 && mbi.Type == 0x20000 && mbi.Protect == 0x04 && size < (1ull << 33)) {
            for (u64 off = 0; off < size; off += (1 << 20)) {
                SIZE_T n = (SIZE_T)(size - off < (1 << 20) + 40 ? size - off : (1 << 20) + 40), got = 0;
                if (!ReadProcessMemory(me, (void *)(b + off), g_scanbuf, n, &got) || got < 40) continue;
                u32 *w = (u32 *)g_scanbuf;
                SIZE_T nw = got / 4;
                for (SIZE_T j = 8; j + 2 <= nw; j++) {
                    if (w[j] != key) continue;
                    if (j - 8 >= (1 << 20) / 4) break; /* belongs to the next chunk */
                    u32 *t = w + j - 8;
                    for (int i = 0; i < 4; i++) {
                        const u32 *p = (const u32 *)g_pat_old[i];
                        int k = 0;
                        while (k < 10 && t[k] == p[k]) k++;
                        if (k == 10) {
                            SIZE_T put = 0;
                            if (WriteProcessMemory(me, (void *)(b + off + (u64)(j - 8) * 4), g_pat_new[i], 40, &put))
                                found++;
                            break;
                        }
                    }
                }
            }
        }
        addr = b + size;
    }
    return found;
}

static DWORD outline_thread(void *arg)
{
    (void)arg;
    for (;;) {
        Sleep(150);
        float want = g_want_s, have = g_outline_s;
        if (want == have) continue;
        int n = scan_replace(have, want);
        g_outline_s = want;
        WCHAR s[120];
        wcpy(s, L"outline ");
        wmult(s, have);
        wcat(s, L" -> ");
        wmult(s, want);
        wcat(s, L": ");
        wint(s, (u64)n, 10, 1);
        wcat(s, L" edges resized");
        logw(s);
    }
}

static void set_mult(float m)
{
    if (m < 0.05f) m = 0.05f;
    if (m > 1000.0f) m = 1000.0f;
    g_mult = m;
    if (g_cave) *g_cave = -STOCK_RATE * m;
}

static void set_size(float s)
{
    if (s < 0.25f) s = 0.25f;
    if (s > GAME_MAX_SIZE / STOCK_SIZE) s = GAME_MAX_SIZE / STOCK_SIZE;
    g_size = s;
    if (g_size_imm) {
        float v = STOCK_SIZE * s;
        *(volatile u32 *)g_size_imm = *(u32 *)&v; /* one 4-byte store inside one cache line: atomic */
        FlushInstructionCache(GetCurrentProcess(), g_size_imm, 4);
        write_table(s); /* outlines spawned from now on */
        g_want_s = s;   /* outlines that already exist: outline_thread */
    }
}

/* Patches the module at `base`. Returns 1 on success, else sets g_err. Exported for tests. */
__declspec(dllexport) int RakeModPatch(u8 *base, float mult, float size)
{
    WCHAR s[240];
    g_base = base;
    g_site = find_site(base);
    if (!g_site) {
        wcpy(g_err, L"This game version isn't supported yet - the rake is unchanged.");
        logw(L"rake code not found (game updated?) - nothing patched");
        return 0;
    }
    u8 *page = alloc_near(g_site, base);
    if (!page) {
        wcpy(g_err, L"Couldn't reserve memory next to the game - the rake is unchanged.");
        logw(L"could not allocate memory near game.exe - nothing patched");
        return 0;
    }
    memcpy(page, "GWRAKE02", 8);
    g_cave = (volatile float *)(page + 8);
    g_count = (volatile u64 *)(page + 0x10);
    g_player = (volatile u64 *)(page + 0x18);
    *g_count = 0;
    *g_player = 0;
    set_mult(mult);
    /* stub: mov [rip->player], rbx ; inc qword [rip->count] ; mulss xmm0,[rip->value] ; ret */
    u8 *c = page + 0x20;
    c[0] = 0x48; c[1] = 0x89; c[2] = 0x1d; put32(c + 3, (int)((page + 0x18) - (c + 7)));
    c[7] = 0x48; c[8] = 0xff; c[9] = 0x05; put32(c + 10, (int)((page + 0x10) - (c + 14)));
    c[14] = 0xf3; c[15] = 0x0f; c[16] = 0x59; c[17] = 0x05; put32(c + 18, (int)((page + 8) - (c + 22)));
    c[22] = 0xc3;
    FlushInstructionCache(GetCurrentProcess(), c, 23);
    u8 site[8] = {0xe8, 0, 0, 0, 0, 0x0f, 0x1f, 0x00}; /* call stub ; nop dword [rax] */
    put32(site + 1, (int)(c - (g_site + 5)));
    if (!code_write(g_site, site, 8)) {
        g_cave = 0;
        wcpy(g_err, L"Windows refused the patch - the rake is unchanged.");
        logw(L"could not unprotect the rake code - nothing patched");
        return 0;
    }
    g_page = page;
    u8 *sz = g_site + g_layout->size_op;
    DWORD old;
    float *tab = find_table(base);
    if (tab && VirtualProtect(tab, 96, 0x04 /*PAGE_READWRITE*/, &old)) g_table = tab;
    if (VirtualProtect(sz + 4, 4, 0x40, &old)) {
        g_size_imm = sz + 4;
        set_size(size);
        g_outline_s = g_want_s = g_size;
    } else logw(L"size setting is read-only: rake size stays stock");
    if (!g_table) logw(L"outline table not found: the green square keeps the stock size");
    wcpy(s, L"patched rake at +0x");
    wint(s, (u64)(g_site - base), 16, 1);
    wcat(s, L"  speed ");
    wmult(s, g_mult);
    wcat(s, L"  size ");
    if (g_size_imm) wmult(s, g_size);
    else wcat(s, L"stock");
    logw(s);
    return 1;
}

__declspec(dllexport) float RakeModRate(void) { return g_cave ? -*g_cave : STOCK_RATE; }
__declspec(dllexport) float RakeModSize(void) { return g_size_imm ? *(float *)g_size_imm : STOCK_SIZE; }
__declspec(dllexport) u8 *RakeModPage(void) { return g_page; }
__declspec(dllexport) float *RakeModTable(void) { return g_table; }
__declspec(dllexport) int RakeModOutline(float from, float to) { return scan_replace(from, to); }

/* ======================================================================================= settings */
static void save_ini(void)
{
    WCHAR v[32];
    v[0] = 0; wnum(v, g_mult, 2);
    WritePrivateProfileStringW(L"rake", L"speed", v, g_ini);
    v[0] = 0; wnum(v, g_size, 2);
    WritePrivateProfileStringW(L"rake", L"size", v, g_ini);
    WritePrivateProfileStringW(L"rake", L"hud", HUD_INI[g_hud], g_ini);
}

static void load_ini(void)
{
    WCHAR v[64];
    GetPrivateProfileStringW(L"rake", L"speed", L"", v, 64, g_ini);
    if (!v[0]) GetPrivateProfileStringW(L"rake", L"multiplier", L"", v, 64, g_ini); /* pre-1.0 name */
    if (!v[0]) {
        /* first start: write the defaults so the file is there to edit */
        WritePrivateProfileStringW(L"rake", L"speed", L"10", g_ini);
        WritePrivateProfileStringW(L"rake", L"size", L"1", g_ini);
        WritePrivateProfileStringW(L"rake", L"menu_key", L"Home", g_ini);
        WritePrivateProfileStringW(L"rake", L"hud", L"raking", g_ini);
        WritePrivateProfileStringW(L"rake", L"welcome", L"on", g_ini);
        wcpy(v, L"10");
    }
    float m = wtof(v);
    g_mult = (m >= 0.05f && m <= 1000.0f) ? m : 10.0f;
    GetPrivateProfileStringW(L"rake", L"size", L"1", v, 64, g_ini);
    m = wtof(v);
    g_size = (m >= 0.25f && m <= GAME_MAX_SIZE / STOCK_SIZE) ? m : 1.0f;
    GetPrivateProfileStringW(L"rake", L"menu_key", L"Home", v, 24, g_ini);
    int vk = vk_of(v);
    if (vk < 0) { vk = 0x24; wcpy(v, L"Home"); }
    g_menu_vk = vk;
    wcpy(g_keyname, v);
    GetPrivateProfileStringW(L"rake", L"hud", L"raking", v, 24, g_ini);
    g_hud = HUD_RAKING;
    for (int i = 0; i < NHUD; i++) if (wieq(v, HUD_INI[i])) g_hud = i;
    GetPrivateProfileStringW(L"rake", L"welcome", L"on", v, 24, g_ini);
    g_welcome = !(wieq(v, L"off") || wieq(v, L"0") || wieq(v, L"no") || wieq(v, L"false"));
}

/* ======================================================================================= drawing */
/* Everything on screen is one layered window with per-pixel alpha: drawn with GDI into a 32-bit DIB,
   then given anti-aliased rounded corners and translucency, and handed to UpdateLayeredWindow.
   The window is click-through and never takes focus, so the game keeps mouse and keyboard. */
enum { F_TITLE, F_LABEL, F_VALUE, F_SMALL, F_BADGE, NFONTS };
static const int FONT_PT10[NFONTS] = {105, 110, 120, 90, 110}; /* tenths of a point */
static const int FONT_W[NFONTS] = {700, 400, 600, 400, 600};
static HFONT g_fonts[NFONTS];
static int g_font_dpi, g_dpi = 96;
static HDC g_mdc; /* for measuring text */

static int dp(int v) { return v * g_dpi / 96; }
static void fonts(void)
{
    if (g_font_dpi == g_dpi && g_fonts[0]) return;
    for (int i = 0; i < NFONTS; i++) {
        if (g_fonts[i]) DeleteObject(g_fonts[i]);
        g_fonts[i] = CreateFontW(-(FONT_PT10[i] * g_dpi / 720), 0, 0, 0, FONT_W[i], 0, 0, 0, 1, 0, 0,
                                 5 /*CLEARTYPE*/, 0, L"Segoe UI");
    }
    g_font_dpi = g_dpi;
    if (!g_mdc) g_mdc = CreateCompatibleDC(0);
}
static int text_w(int f, const WCHAR *s)
{
    RECT r = {0, 0, 4000, 400};
    HGDIOBJ old = SelectObject(g_mdc, g_fonts[f]);
    DrawTextW(g_mdc, s, -1, &r, 0x400 /*CALCRECT*/ | 0x20 /*SINGLELINE*/ | 0x800 /*NOPREFIX*/);
    SelectObject(g_mdc, old);
    return r.right;
}

typedef struct { HDC dc; HBITMAP bmp; HGDIOBJ old; u32 *px; int w, h; } CANVAS;
static CANVAS g_cv;

static int canvas_begin(int w, int h)
{
    BITMAPINFO bi = {0};
    bi.h.biSize = sizeof bi.h;
    bi.h.biWidth = w;
    bi.h.biHeight = -h; /* top-down */
    bi.h.biPlanes = 1;
    bi.h.biBitCount = 32;
    g_cv.dc = CreateCompatibleDC(0);
    g_cv.bmp = CreateDIBSection(g_cv.dc, &bi, 0, (void **)&g_cv.px, 0, 0);
    if (!g_cv.bmp) { DeleteDC(g_cv.dc); return 0; }
    g_cv.old = SelectObject(g_cv.dc, g_cv.bmp);
    g_cv.w = w; g_cv.h = h;
    SetBkMode(g_cv.dc, 1 /*TRANSPARENT*/);
    return 1;
}
static void fill(int l, int t, int r, int b, DWORD c)
{
    RECT rc = {l, t, r, b};
    HBRUSH br = CreateSolidBrush(c);
    FillRect(g_cv.dc, &rc, br);
    DeleteObject(br);
}
/* align: 0 left, 1 right, 2 centre; vertically centred in [y, y+h) */
static void text(int f, DWORD c, int x, int y, int w, int h, const WCHAR *s, int align)
{
    RECT r = {x, y, x + w, y + h};
    HGDIOBJ old = SelectObject(g_cv.dc, g_fonts[f]);
    SetTextColor(g_cv.dc, c);
    DrawTextW(g_cv.dc, s, -1, &r, 0x20 | 0x4 /*VCENTER*/ | 0x800 | (align == 1 ? 0x2 : align == 2 ? 0x1 : 0));
    SelectObject(g_cv.dc, old);
}
/* rounded card: anti-aliased corners, translucent, premultiplied alpha */
static void canvas_shape(int radius, int alpha)
{
    float R = (float)radius;
    for (int y = 0; y < g_cv.h; y++) {
        for (int x = 0; x < g_cv.w; x++) {
            float px = x + 0.5f, py = y + 0.5f, cx = px, cy = py, cov = 1.0f;
            if (px < R) cx = R; else if (px > g_cv.w - R) cx = g_cv.w - R;
            if (py < R) cy = R; else if (py > g_cv.h - R) cy = g_cv.h - R;
            if (cx != px || cy != py) {
                float dx = px - cx, dy = py - cy, d = fsqrt(dx * dx + dy * dy);
                cov = R - d + 0.5f;
                if (cov < 0) cov = 0;
                if (cov > 1) cov = 1;
            }
            u32 a = (u32)(alpha * cov + 0.5f), p = g_cv.px[y * g_cv.w + x];
            u32 bl = (p & 0xFF) * a / 255, gr = ((p >> 8) & 0xFF) * a / 255, rd = ((p >> 16) & 0xFF) * a / 255;
            g_cv.px[y * g_cv.w + x] = (a << 24) | (rd << 16) | (gr << 8) | bl;
        }
    }
}
static void canvas_end(void)
{
    SelectObject(g_cv.dc, g_cv.old);
    DeleteObject(g_cv.bmp);
    DeleteDC(g_cv.dc);
    g_cv.dc = 0;
}

/* ======================================================================================= overlay */
enum { M_HIDDEN, M_MENU, M_TOAST, M_BADGE };
enum { T_POLL = 1, T_CLOSE = 2 };
enum { HK_MENU = 1, HK_UP = 10, HK_DOWN, HK_LEFT, HK_RIGHT, HK_ENTER, HK_ESC };
enum { ROW_SPEED, ROW_SIZE, ROW_HUD, ROW_RESET, NROWS };

static HWND g_ovl, g_game, g_test_front;
static int g_mode, g_row, g_menu_hk, g_nav_hk, g_greeted, g_front_polls;
static WCHAR g_note[200];
static int g_note_err;
static u64 g_last_count;
static int g_idle_polls = 1000;

static float size_cap(void)
{
    float cap = GAME_MAX_SIZE, t;
    SIZE_T got = 0;
    if (g_player && *g_player &&
        ReadProcessMemory(GetCurrentProcess(), (void *)(*g_player + g_layout->terrain_limit), &t, 4, &got) && got == 4 &&
        t == t && t > 0 && t < cap)
        cap = t;
    return cap;
}
static int read_moved(float *out)
{
    SIZE_T got = 0;
    if (!g_player || !*g_player) return 0;
    if (!ReadProcessMemory(GetCurrentProcess(), (void *)(*g_player + g_layout->moved), out, 4, &got) || got != 4)
        return 0;
    return *out == *out && *out >= 0 && *out < 1e7f;
}
/* menu: 1x reads "Stock"; elsewhere just the number */
static void speed_text(WCHAR *d, int menu)
{
    if (!g_cave) { wcat(d, L"Off"); return; }
    if (menu && g_mult > 0.999f && g_mult < 1.001f) wcat(d, L"Stock");
    else wmult(d, g_mult);
}
static void size_text(WCHAR *d, int with_m)
{
    if (!g_size_imm) { wcat(d, with_m ? L"Stock" : L"1\x00D7"); return; }
    if (with_m && g_size > 0.999f && g_size < 1.001f) wcat(d, L"Stock");
    else wmult(d, g_size);
    if (with_m) {
        float m = STOCK_SIZE * g_size, cap = size_cap();
        wcat(d, L"  \x00B7  ");
        wnum(d, m > cap ? cap : m, 2);
        wcat(d, L" m");
    }
}
static int index_of(const float *v, int n, float x)
{
    int best = 0;
    float bd = 1e9f;
    for (int i = 0; i < n; i++) {
        float d = v[i] - x;
        if (d < 0) d = -d;
        if (d < bd) bd = d, best = i;
    }
    return best;
}
static float step_in(const float *v, int n, float x, int dir) /* next preset above/below x */
{
    if (dir > 0) { for (int i = 0; i < n; i++) if (v[i] > x + 0.001f) return v[i]; return v[n - 1]; }
    for (int i = n - 1; i >= 0; i--) if (v[i] < x - 0.001f) return v[i];
    return v[0];
}

static void place(int w, int h, int where, POINT *pt)
{
    pt->x = 60; pt->y = 200;
    if (g_game && !IsIconic(g_game)) {
        RECT rc; POINT o = {0, 0};
        GetClientRect(g_game, &rc);
        ClientToScreen(g_game, &o);
        if (where == M_BADGE) { pt->x = o.x + (rc.right - w) / 2; pt->y = o.y + rc.bottom * 80 / 100; }
        else { pt->x = o.x + rc.right * 3 / 100; pt->y = o.y + rc.bottom * 22 / 100; }
    }
    (void)h;
}

static void present(int mode, int radius)
{
    POINT pos, src = {0, 0};
    SIZE sz = {g_cv.w, g_cv.h};
    BLENDFUNCTION bf = {0 /*AC_SRC_OVER*/, 0, 255, 1 /*AC_SRC_ALPHA*/};
    canvas_shape(radius, CARD_ALPHA);
    place(g_cv.w, g_cv.h, mode, &pos);
    UpdateLayeredWindow(g_ovl, 0, &pos, &sz, g_cv.dc, &src, 0, &bf, 2 /*ULW_ALPHA*/);
    canvas_end();
    SetWindowPos(g_ovl, (HWND)-1 /*TOPMOST*/, 0, 0, 0, 0, 0x10 | 0x1 | 0x2 | 0x40 /*NOACTIVATE|NOSIZE|NOMOVE|SHOW*/);
}

static void dpi_update(void)
{
    g_dpi = g_game ? (int)GetDpiForWindow(g_game) : 96;
    if (g_dpi < 96) g_dpi = 96;
    fonts();
}

/* ---------- the menu card ---------- */
static void draw_menu(void)
{
    WCHAR v[96];
    dpi_update();
    int W = dp(330), pad = dp(18), rowh_bar = dp(54), rowh = dp(40);
    int H = pad + dp(26) + dp(8) + 2 * rowh_bar + 2 * rowh + 3 * dp(4) + dp(10) + (g_note[0] ? dp(22) : 0) +
            dp(1) + dp(10) + dp(18) + pad;
    if (!canvas_begin(W, H)) return;
    fill(0, 0, W, H, C_CARD);
    int y = pad;
    text(F_TITLE, C_ACCENT, pad, y, W, dp(26), L"RAKE MOD", 0);
    text(F_SMALL, C_MUTED, pad, y, W - 2 * pad, dp(26), L"v" RAKEMOD_VERSION, 1);
    y += dp(26) + dp(8);
    for (int r = 0; r < NROWS; r++) {
        int sel = r == g_row, has_bar = r == ROW_SPEED || r == ROW_SIZE, rh = has_bar ? rowh_bar : rowh;
        int x0 = dp(8), x1 = W - dp(8), lx = pad + dp(4), rx = W - pad - dp(4);
        if (sel) {
            fill(x0, y, x1, y + rh, C_ROW);
            fill(x0, y + dp(9), x0 + dp(3), y + rh - dp(9), C_ACCENT);
        }
        const WCHAR *label = r == ROW_SPEED ? L"Speed" : r == ROW_SIZE ? L"Size" : r == ROW_HUD ? L"Raking box" : L"Reset to stock";
        text(F_LABEL, sel ? C_TEXT : C_MUTED, lx, y + dp(4), dp(200), dp(30), label, 0);
        v[0] = 0;
        if (r == ROW_SPEED) speed_text(v, 1);
        else if (r == ROW_SIZE) size_text(v, 1);
        else if (r == ROW_HUD) wcat(v, HUD_NAMES[g_hud]);
        else wcat(v, sel ? L"press \x2192" : L"");
        int vw = text_w(F_VALUE, v), aw = text_w(F_LABEL, L"\x25B6");
        if (sel && r != ROW_RESET) { /* ◀ value ▶, right-aligned */
            int e = rx;
            text(F_LABEL, C_ACCENT, e - aw, y + dp(4), aw + dp(2), dp(30), L"\x25B6", 0);
            e -= aw + dp(10);
            text(F_VALUE, C_TEXT, e - vw, y + dp(4), vw + dp(2), dp(30), v, 0);
            e -= vw + dp(10);
            text(F_LABEL, C_ACCENT, e - aw, y + dp(4), aw + dp(2), dp(30), L"\x25C0", 0);
        } else
            text(F_VALUE, sel ? C_ACCENT : C_TEXT, rx - vw, y + dp(4), vw + dp(2), dp(30), v, 0);
        if (has_bar) { /* segmented position bar */
            const float *vals = r == ROW_SPEED ? SPEEDS : SIZES;
            int n = r == ROW_SPEED ? NSPEEDS : NSIZES;
            int idx = index_of(vals, n, r == ROW_SPEED ? g_mult : g_size);
            int gap = dp(3), bx = lx, bw = rx - lx, by = y + dp(38), bh = dp(5);
            for (int i = 0; i < n; i++) {
                int s0 = bx + (bw + gap) * i / n, s1 = bx + (bw + gap) * (i + 1) / n - gap;
                fill(s0, by, s1, by + bh, i <= idx ? (sel ? C_ACCENT : C_FILL) : C_TRACK);
            }
        }
        y += rh + dp(4);
    }
    y += dp(6);
    if (g_note[0]) {
        text(F_SMALL, g_note_err ? C_ERR : C_GOOD, pad, y, W - 2 * pad, dp(22), g_note, 0);
        y += dp(22);
    }
    fill(pad, y, W - pad, y + dp(1), C_TRACK);
    y += dp(1) + dp(10);
    wcpy(v, L"\x2191\x2193 select    \x2190\x2192 change    ");
    wcat(v, g_keyname);
    wcat(v, L" / Esc close");
    text(F_SMALL, C_MUTED, pad, y, W - 2 * pad, dp(18), v, 0);
    present(M_MENU, dp(14));
}

/* ---------- the raking pill ---------- */
static void draw_badge(int raking)
{
    WCHAR a[48], b[48], c[64];
    float moved;
    dpi_update();
    a[0] = b[0] = c[0] = 0;
    wcat(a, L"Speed "); speed_text(a, 0);
    wcat(b, L"Size "); size_text(b, 0);
    if (read_moved(&moved)) { wnum(c, moved, moved < 10 ? 2 : 1); wcat(c, L" m\x00B3 this stroke"); }
    else wcat(c, raking ? L"raking" : L"ready");
    int h = dp(36), pad = dp(16), dot = dp(14), gap = dp(14);
    int wt = text_w(F_SMALL, L"RAKE"), wa = text_w(F_BADGE, a), wb = text_w(F_BADGE, b), wc = text_w(F_BADGE, c);
    int sep = text_w(F_BADGE, L"\x00B7");
    int W = pad + dot + dp(4) + wt + gap + wa + gap + sep + gap + wb + gap + sep + gap + wc + pad;
    if (!canvas_begin(W, h)) return;
    fill(0, 0, W, h, C_CARD);
    int x = pad;
    text(F_BADGE, raking ? C_GOOD : C_FILL, x, 0, dot, h, L"\x25CF", 0); x += dot + dp(4);
    text(F_SMALL, C_ACCENT, x, 0, wt, h, L"RAKE", 0); x += wt + gap;
    text(F_BADGE, C_TEXT, x, 0, wa, h, a, 0); x += wa + gap;
    text(F_BADGE, C_FILL, x, 0, sep, h, L"\x00B7", 0); x += sep + gap;
    text(F_BADGE, C_TEXT, x, 0, wb, h, b, 0); x += wb + gap;
    text(F_BADGE, C_FILL, x, 0, sep, h, L"\x00B7", 0); x += sep + gap;
    text(F_BADGE, raking ? C_GOOD : C_MUTED, x, 0, wc, h, c, 0);
    present(M_BADGE, h / 2);
}

/* ---------- the toast (welcome / errors) ---------- */
static void draw_toast(const WCHAR *line2, int err)
{
    WCHAR l1[64], l3[64];
    dpi_update();
    wcpy(l1, L"Rake Mod " RAKEMOD_VERSION);
    if (g_menu_vk) { wcpy(l3, L"Press "); wcat(l3, g_keyname); wcat(l3, L" for the rake menu"); }
    else wcpy(l3, L"Menu key is off (rake_mod.ini)");
    int pad = dp(18), w2 = text_w(F_LABEL, line2), w3 = text_w(F_SMALL, l3), w1 = text_w(F_TITLE, l1);
    int W = (w2 > w3 ? w2 : w3);
    if (w1 > W) W = w1;
    W += 2 * pad + dp(6);
    int H = pad + dp(24) + dp(24) + dp(20) + pad - dp(4);
    if (!canvas_begin(W, H)) return;
    fill(0, 0, W, H, C_CARD);
    fill(0, dp(14), dp(3), H - dp(14), err ? C_ERR : C_ACCENT);
    int y = pad - dp(2);
    text(F_TITLE, C_ACCENT, pad, y, W, dp(24), l1, 0); y += dp(24);
    text(F_LABEL, err ? C_ERR : C_TEXT, pad, y, W, dp(24), line2, 0); y += dp(24);
    text(F_SMALL, C_MUTED, pad, y, W, dp(20), l3, 0);
    present(M_TOAST, dp(14));
}

static void nav_keys(int on)
{
    static const UINT vks[] = {0x26, 0x28, 0x25, 0x27, 0x0D, 0x1B}; /* up down left right enter esc */
    if (g_test_front) return; /* tests post WM_HOTKEY directly: never take real keys from the desktop */
    if (on && !g_nav_hk) {
        for (int i = 0; i < 6; i++) RegisterHotKey(g_ovl, HK_UP + i, 0, vks[i]);
        g_nav_hk = 1;
    } else if (!on && g_nav_hk) {
        for (int i = 0; i < 6; i++) UnregisterHotKey(g_ovl, HK_UP + i);
        g_nav_hk = 0;
    }
}
static void hide(void)
{
    KillTimer(g_ovl, T_CLOSE);
    nav_keys(0);
    ShowWindow(g_ovl, 0 /*SW_HIDE*/);
    g_mode = M_HIDDEN;
}
static void timed(int ms)
{
    KillTimer(g_ovl, T_CLOSE);
    if (ms) SetTimer(g_ovl, T_CLOSE, (UINT)ms, 0);
}
static void show_menu(void)
{
    g_mode = M_MENU;
    nav_keys(1);
    draw_menu();
    timed(10000);
}
static void toast(const WCHAR *line2, int err, int ms)
{
    nav_keys(0);
    g_mode = M_TOAST;
    draw_toast(line2, err);
    timed(ms);
}

static void open_menu(void)
{
    if (g_cave) g_mult = -*g_cave / STOCK_RATE; /* another tool may have changed it */
    g_note[0] = 0;
    g_note_err = 0;
    g_row = ROW_SPEED;
    show_menu();
}
static void confirm(const WCHAR *what, float v, int is_mult)
{
    save_ini();
    wcpy(g_note, L"\x2714  ");
    wcat(g_note, what);
    if (is_mult) wmult(g_note, v);
    g_note_err = 0;
    show_menu();
}
static void change(int dir)
{
    if (g_row == ROW_SPEED && g_cave) {
        set_mult(step_in(SPEEDS, NSPEEDS, g_mult, dir));
        confirm(L"Speed set to ", g_mult, 1);
    } else if (g_row == ROW_SIZE && g_size_imm) {
        set_size(step_in(SIZES, NSIZES, g_size, dir));
        confirm(g_table ? L"Size set to " : L"Size set (green square can't follow) ", g_size, 1);
    } else if (g_row == ROW_HUD) {
        g_hud = (g_hud + (dir > 0 ? 1 : NHUD - 1)) % NHUD;
        confirm(L"Raking box: ", 0, 0);
        wcat(g_note, HUD_NAMES[g_hud]);
        show_menu();
    } else if (g_row == ROW_RESET && dir > 0) {
        set_mult(1.0f);
        set_size(1.0f);
        confirm(L"Back to stock: the rake works like the unmodded game", 0, 0);
    } else if (!g_cave) {
        wcpy(g_note, g_err);
        g_note_err = 1;
        show_menu();
    }
}

/* ---------- 10x a second: raking? game in front? ---------- */
static void poll(void)
{
    HWND fg = g_test_front ? g_test_front : GetForegroundWindow();
    DWORD pid = 0;
    GetWindowThreadProcessId(fg, &pid);
    int front = fg && fg != g_ovl && pid == GetCurrentProcessId();

    if (g_count) { /* the stub counts every rake tick */
        u64 c = *g_count;
        if (c != g_last_count) { g_last_count = c; g_idle_polls = 0; }
        else if (g_idle_polls < 1000) g_idle_polls++;
    }
    int raking = g_idle_polls <= 2; /* ran within the last ~0.3 s */

    if (!front) { /* game not in front: give every key back, hide */
        g_front_polls = 0;
        if (g_menu_hk) { UnregisterHotKey(g_ovl, HK_MENU); g_menu_hk = 0; }
        if (g_mode != M_HIDDEN) hide();
        return;
    }
    g_game = fg;
    if (g_menu_vk && !g_menu_hk && !g_test_front) {
        g_menu_hk = RegisterHotKey(g_ovl, HK_MENU, 0x4000 /*NOREPEAT*/, (UINT)g_menu_vk);
        if (!g_menu_hk && !g_note[0]) {
            wcpy(g_note, g_keyname);
            wcat(g_note, L" is used by another program - set menu_key in rake_mod.ini");
            g_note_err = 1;
        }
    }
    if (!g_greeted && ++g_front_polls >= 30 && g_mode == M_HIDDEN) { /* 3 s after the game is up */
        g_greeted = 1;
        if (!g_cave) { toast(g_err, 1, 12000); return; }
        if (g_note_err) { toast(g_note, 1, 12000); return; }
        if (g_welcome) {
            WCHAR s[96] = {0};
            wcat(s, L"Speed "); speed_text(s, 0);
            wcat(s, L"   \x00B7   Size "); size_text(s, 0);
            toast(s, 0, 6000);
            return;
        }
    }
    if (g_mode == M_HIDDEN || g_mode == M_BADGE) {
        int want = g_cave && (g_hud == HUD_ALWAYS || (g_hud == HUD_RAKING && g_idle_polls <= 20));
        if (want) { g_mode = M_BADGE; draw_badge(raking); }
        else if (g_mode == M_BADGE) hide();
    }
}

static LRESULT wndproc(HWND hw, UINT msg, WPARAM wp, LPARAM lp)
{
    switch (msg) {
    case 0x0084: /* WM_NCHITTEST */ return -1; /* HTTRANSPARENT */
    case 0x0021: /* WM_MOUSEACTIVATE */ return 3; /* MA_NOACTIVATE */
    case 0x0113: /* WM_TIMER */
        if (wp == T_POLL) poll();
        else if (wp == T_CLOSE) hide();
        return 0;
    case 0x0312: /* WM_HOTKEY */
        if (wp == HK_MENU) {
            if (g_mode == M_MENU) hide();
            else if (!g_cave) toast(g_err, 1, 8000);
            else open_menu();
        } else if (g_mode == M_MENU) {
            if (wp == HK_UP) { g_row = (g_row + NROWS - 1) % NROWS; g_note[0] = 0; show_menu(); }
            else if (wp == HK_DOWN) { g_row = (g_row + 1) % NROWS; g_note[0] = 0; show_menu(); }
            else if (wp == HK_LEFT) change(-1);
            else if (wp == HK_RIGHT) change(1);
            else if (wp == HK_ENTER) { if (g_row == ROW_RESET) change(1); else hide(); }
            else if (wp == HK_ESC) hide();
        }
        return 0;
    }
    return DefWindowProcW(hw, msg, wp, lp);
}

static DWORD overlay_loop(void *arg)
{
    (void)arg;
    WNDCLASSEXW wc = {0};
    wc.cbSize = sizeof wc;
    wc.lpfnWndProc = wndproc;
    wc.hInstance = g_inst;
    wc.lpszClassName = L"GwRakeModOverlay";
    RegisterClassExW(&wc);
    /* LAYERED | TRANSPARENT | TOOLWINDOW | NOACTIVATE | TOPMOST, WS_POPUP */
    g_ovl = CreateWindowExW(0x80000 | 0x20 | 0x80 | 0x8000000 | 0x8, wc.lpszClassName, L"Rake Mod", 0x80000000,
                            0, 0, 10, 10, 0, 0, g_inst, 0);
    if (!g_ovl) { logw(L"could not create the overlay window"); return 0; }
    SetTimer(g_ovl, T_POLL, 100, 0);
    MSG m;
    while (GetMessageW(&m, 0, 0, 0) > 0) {
        TranslateMessage(&m);
        DispatchMessageW(&m);
    }
    return 0;
}

static DWORD worker(void *arg)
{
    load_ini();
    u8 *base = (u8 *)GetModuleHandleW(0);
    {
        WCHAR s[160];
        u32 pe = *(u32 *)(base + 0x3C);
        wcpy(s, L"Rake Mod " RAKEMOD_VERSION L" loaded, game build ");
        wint(s, *(u32 *)(base + pe + 8), 16, 8); /* PE timestamp identifies the game build */
        logw(s);
    }
    if (RakeModPatch(base, g_mult, g_size) && g_size_imm && g_table) {
        HANDLE t = CreateThread(0, 0, outline_thread, 0, 0, 0);
        if (t) CloseHandle(t);
    }
    return overlay_loop(arg);
}

/* Tests only (tests/mod_test.py): run the overlay in a non-game process. */
__declspec(dllexport) int RakeModStartOverlay(HWND pretend_front)
{
    g_test_front = pretend_front;
    load_ini();
    set_mult(g_mult);
    set_size(g_size);
    HANDLE t = CreateThread(0, 0, overlay_loop, 0, 0, 0);
    if (t) CloseHandle(t);
    return t != 0;
}

BOOL DllMain(HINSTANCE inst, DWORD reason, void *reserved)
{
    (void)reserved;
    if (reason != 1 /*PROCESS_ATTACH*/) return 1;
    g_inst = inst;
    DisableThreadLibraryCalls(inst);
    GetModuleFileNameW(inst, g_dir, 600);
    int n = wlen(g_dir);
    while (n > 0 && g_dir[n - 1] != 0x5C && g_dir[n - 1] != '/') n--;
    g_dir[n] = 0;
    DWORD count = GetEnvironmentVariableW(L"GWS_RAKE_INI", g_ini, 640);
    if (!count || count >= 640) { wcpy(g_ini, g_dir); wcat(g_ini, L"rake_mod.ini"); }
    wcpy(g_log, g_dir); wcat(g_log, L"rake_mod.log");
    /* Only initialise for the launcher-created session. */
    WCHAR exe[600];
    GetModuleFileNameW(0, exe, 600);
    int k = wlen(exe);
    while (k > 0 && exe[k - 1] != 0x5C && exe[k - 1] != '/') k--;
    if (wieq(exe + k, L"Groundwork Rake.exe")) {
        HANDLE f = CreateFileW(g_log, 0x40000000, 1 | 2, 0, 2 /*CREATE_ALWAYS*/, 0x80, 0);
        if (f != (HANDLE)-1) CloseHandle(f);
        HANDLE t = CreateThread(0, 0, worker, 0, 0, 0);
        if (t) CloseHandle(t);
    }
    return 1;
}
