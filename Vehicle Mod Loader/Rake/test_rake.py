"""Test the launcher Rake plugin against a mapped 0.1.4.10 game without running it.
python test_rake.py --plugin PATH --game PATH [--overlay]
Use a disposable plugin directory. Optional overlay checks use a fake game window.
"""
import tempfile, shutil, ctypes, ctypes.wintypes as wt, os, struct, sys, time

args = sys.argv[1:]


def arg(name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


sandbox = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
ROOT = sandbox.name
os.mkdir(os.path.join(ROOT, "bin"))
DLL = shutil.copyfile(arg("--plugin"), os.path.join(ROOT, "bin", "GroundworkRake.dll"))
GAME = arg("--game")
if not GAME or not os.path.isfile(GAME):
    sys.exit("Pass a Groundwork executable with --game")

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except OSError:
    pass
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.LoadLibraryExW.restype = ctypes.c_void_p
k32.LoadLibraryExW.argtypes = [wt.LPCWSTR, wt.HANDLE, wt.DWORD]
k32.GetProcAddress.restype = ctypes.c_void_p
k32.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
k32.GetModuleFileNameW.argtypes = [ctypes.c_void_p, wt.LPWSTR, wt.DWORD]
k32.GetModuleHandleExW.argtypes = [wt.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
failed = []


def check(name, cond, extra=""):
    print("%-4s %s %s" % ("OK" if cond else "FAIL", name, extra))
    if not cond:
        failed.append(name)


def f32(addr):
    return struct.unpack("<f", ctypes.string_at(addr, 4))[0]


import pefile

mod = ctypes.WinDLL(DLL)

# ------------------------------------------------------------------ 2. patch (mapped game.exe)
mod.RakeModPatch.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_float]
mod.RakeModRate.restype = mod.RakeModSize.restype = ctypes.c_float
mod.RakeModPage.restype = mod.RakeModTable.restype = ctypes.c_void_p
mod.RakeModOutline.argtypes = [ctypes.c_float, ctypes.c_float]
page = None
if not GAME:
    print("SKIP patch tests: game.exe not found (use --game PATH)")
else:
    base = k32.LoadLibraryExW(GAME, None, 0x1)  # DONT_RESOLVE_DLL_REFERENCES: map only, run nothing
    check("game.exe mapped", base, GAME)
    check("RakeModPatch(20x speed, 2x size)", mod.RakeModPatch(base, 20.0, 2.0) == 1)
    page = mod.RakeModPage()
    if not page:
        sys.exit("Game layout unsupported")
    # find the patched site: `call` into page+0x20
    import re
    data = open(GAME, "rb").read()
    m = re.search(rb"\x0f\x57\xc9\xf3\x0f\x5f\xce\xf3\x0f\x10\x05....\xf3\x0f\x5d\xc1\xf3\x0f\x59\x05(....)\xe8",
                  data, re.S)
    pef = pefile.PE(GAME, fast_load=True)
    assert pef.FILE_HEADER.TimeDateStamp == 0x6b11959b
    width_offset = 0x63
    moved_offset, cap_offset = (0x1130, 0x1db0)
    site = base + pef.get_rva_from_offset(m.start() + 0x13)
    const = site + 8 + struct.unpack("<i", m.group(1))[0]
    ins = ctypes.string_at(site, 8)
    stub_addr = site + 5 + struct.unpack("<i", ins[1:5])[0]
    check("rake instruction -> call stub; nop3", ins[0] == 0xE8 and ins[5:] == b"\x0f\x1f\x00", ins.hex())
    check("stub at page+0x20, page tagged GWRAKE02", stub_addr == page + 0x20 and ctypes.string_at(page, 8) == b"GWRAKE02")
    check("speed value -2.8 x 20", abs(f32(page + 8) + 56.0) < 1e-3)
    check("shared -2.8 constant untouched", abs(f32(const) + 2.8) < 1e-6)
    run = ctypes.CFUNCTYPE(ctypes.c_float, ctypes.c_float)(stub_addr)
    r1, r2 = run(0.5), run(0.25)
    check("stub multiplies like the original", abs(r1 + 28) < 1e-3 and abs(r2 + 14) < 1e-3, "%.2f %.2f" % (r1, r2))
    check("stub counts rake ticks", struct.unpack("<Q", ctypes.string_at(page + 0x10, 8))[0] == 2)
    check("size 0.75 -> 1.5", abs(f32(site + width_offset) - 1.5) < 1e-6)
    check("size getter reflects real width", mod.RakeModSize() == f32(site + width_offset))
    tab = mod.RakeModTable()
    vals = struct.unpack("<24f", ctypes.string_at(tab, 96)) if tab else ()
    check("outline table -> 2x", tab and abs(vals[2] + 0.75) < 1e-6 and abs(vals[3] - 1.5) < 1e-6
          and abs(vals[23] - 1.5) < 1e-6)

# ------------------------------------------------------------------ 3. outline bars in heap memory
STOCK = [(0, .012, -.375, .75, .014, .018), (0, .012, .375, .75, .014, .018),
         (-.375, .012, 0, .018, .014, .75), (.375, .012, 0, .018, .014, .75)]


def bar(i, s):
    x, y, z, sx, sy, sz = STOCK[i]
    return (0, 0, 0, 1, x * s, y, z * s, sx * s if sx > .5 else sx, sy, sz * s if sz > .5 else sz)


bars = ctypes.create_string_buffer(48 * 4 + 64)
for i in range(4):
    struct.pack_into("<10f", bars, 16 + 48 * i, *bar(i, 1.0))
n = mod.RakeModOutline(1.0, 3.0)
got = [struct.unpack_from("<10f", bars, 16 + 48 * i) for i in range(4)]
check("outline bars found and resized 1x -> 3x", n >= 4 and all(
    abs(a - b) < 1e-5 for i in range(4) for a, b in zip(got[i], bar(i, 3.0))), "%d rewritten" % n)

# ------------------------------------------------------------------ 4. overlay
if "--overlay" in args:
    import tkinter as tk
    from PIL import Image, ImageGrab, ImageTk
    u = ctypes.WinDLL("user32")
    u.FindWindowW.restype = ctypes.c_void_p
    u.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
    u.PostMessageW.argtypes = [ctypes.c_void_p, wt.UINT, wt.WPARAM, wt.LPARAM]
    u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetParent.restype = ctypes.c_void_p
    u.GetParent.argtypes = [ctypes.c_void_p]
    u.IsWindowVisible.argtypes = [ctypes.c_void_p]
    u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.RECT)]
    ini = os.path.join(ROOT, "bin", "rake_mod.ini")
    if os.path.exists(ini):
        os.remove(ini)
    media_bg = None
    player = ctypes.create_string_buffer(0x2000)  # fake player: moved_volume_m3 and the size cap
    struct.pack_into("<f", player, moved_offset, 0.42)
    struct.pack_into("<f", player, cap_offset, 20.0)
    if page is None:
        sys.exit("the overlay test needs the patch tests (game.exe)")
    run = ctypes.CFUNCTYPE(ctypes.c_float, ctypes.c_float)(page + 0x20)
    W, H = 1280, 720
    root = tk.Tk()
    root.title("stand-in game")
    root.geometry("%dx%d+60+60" % (W, H))
    root.overrideredirect(True)
    root.attributes("-topmost", True)  # stay above a running game so screenshots show this window
    if media_bg:
        img = Image.open(media_bg).convert("RGB").resize((W, H), Image.LANCZOS)
        photo = ImageTk.PhotoImage(img)
        tk.Label(root, image=photo, borderwidth=0).pack()
    else:
        root.configure(bg="#6b4a30")
    root.update()
    game = u.GetParent(root.winfo_id()) or root.winfo_id()
    front_before = u.GetForegroundWindow()
    mod.RakeModStartOverlay.argtypes = [ctypes.c_void_p]
    mod.RakeModStartOverlay(root.winfo_id() if not u.GetParent(root.winfo_id()) else game)
    res, t = {}, {"n": 0}
    os.makedirs(os.path.join(ROOT, "media"), exist_ok=True)

    def grab(name):
        r = wt.RECT()
        u.GetWindowRect(ctypes.c_void_p(game), ctypes.byref(r))
        im = ImageGrab.grab((r.left, r.top, r.right, r.bottom), all_screens=True)
        if media_bg and name in ("welcome", "menu_size", "raking"):  # the README's pictures
            im.save(os.path.join(ROOT, "media", name + ".png"))
        return im

    def own_overlay():
        """The overlay window of THIS process. Never FindWindow by class: a running game has one too,
        and keys posted there would change the player's real settings."""
        found = []
        cb_t = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

        def cb(h, _):
            name = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(h, name, 64)
            pid = wt.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if name.value == "GwRakeModOverlay" and pid.value == os.getpid():
                found.append(h)
            return True

        u.EnumWindows(cb_t(cb), 0)
        assert len(found) <= 1
        return found[0] if found else None

    def visible():
        o = own_overlay()
        return bool(o and u.IsWindowVisible(o))

    def hot(i):
        o = own_overlay()
        assert o, "test overlay window not found"
        u.PostMessageW(o, 0x0312, i, 0)

    def rake_tick():  # what the game does each rake tick; from Python rbx is junk, so set the player after
        run(0.01)
        ctypes.memmove(page + 0x18, struct.pack("<Q", ctypes.addressof(player)), 8)

    HOME, UP, DOWN, LEFT, RIGHT, ENTER, ESC = 1, 10, 11, 12, 13, 14, 15
    steps = [
        (3500, lambda: (res.__setitem__("welcome card 3 s after start", visible()), grab("welcome"))),
        (6500, lambda: res.__setitem__("welcome card gone after 6 s", not visible())),
        (0, lambda: hot(HOME)),
        (500, lambda: (res.__setitem__("menu opens", visible()), grab("menu"))),
        (0, lambda: hot(RIGHT)),                                    # speed 10 -> 20
        (300, lambda: res.__setitem__("speed after Right", mod.RakeModRate() / 2.8)),
        (0, lambda: hot(DOWN)), (0, lambda: hot(RIGHT)),            # size 1 -> 1.5
        (400, lambda: (res.__setitem__("size after Down, Right", mod.RakeModSize() / 0.75), grab("menu_size"))),
        (0, lambda: hot(DOWN)), (0, lambda: hot(RIGHT)),            # raking box -> Always
        (300, lambda: res.__setitem__("ini after changes", open(ini).read().replace("\n", " "))),
        (0, lambda: hot(LEFT)),                                     # back to While raking
        (0, lambda: hot(DOWN)), (300, lambda: grab("menu_reset")),
        (0, lambda: hot(ENTER)),                                    # reset to stock
        (400, lambda: res.__setitem__("reset -> speed, size", (round(mod.RakeModRate() / 2.8, 3),
                                                               round(mod.RakeModSize() / 0.75, 3)))),
        (0, lambda: hot(UP)), (0, lambda: hot(UP)), (0, lambda: hot(UP)),
        (0, lambda: hot(RIGHT)), (0, lambda: hot(RIGHT)), (0, lambda: hot(RIGHT)), (0, lambda: hot(RIGHT)),
        (0, lambda: hot(RIGHT)),                                    # speed back up to 20
        (0, lambda: hot(DOWN)), (0, lambda: hot(RIGHT)), (0, lambda: hot(RIGHT)),  # size 2
        (300, lambda: hot(ESC)),
        (400, lambda: res.__setitem__("menu closes on Esc", not visible())),
        (0, rake_tick),
    ] + [(100, rake_tick)] * 10 + [
        (100, lambda: (res.__setitem__("raking pill while raking", visible()), grab("raking"))),
        (3200, lambda: res.__setitem__("raking pill gone 2 s after", not visible())),
        (0, lambda: res.__setitem__("never took focus", u.GetForegroundWindow() == front_before)),
    ]

    def step():
        if t["n"] >= len(steps):
            root.quit()
            return
        delay, fn = steps[t["n"]]
        t["n"] += 1
        root.after(delay, lambda: (fn(), step()))

    step()
    root.mainloop()
    for k, v in res.items():
        print("     %s: %s" % (k, v))
    check("cards show and hide", all(res.get(k) for k in (
        "welcome card 3 s after start", "welcome card gone after 6 s", "menu opens", "menu closes on Esc",
        "raking pill while raking", "raking pill gone 2 s after", "never took focus")))
    ini_txt = res.get("ini after changes", "")
    check("menu changes speed, size, raking box and saves them",
          abs(res.get("speed after Right", 0) - 20) < 1e-3 and abs(res.get("size after Down, Right", 0) - 1.5) < 1e-3
          and "speed=20" in ini_txt and "size=1.5" in ini_txt and "hud=always" in ini_txt, ini_txt)
    check("live menu changes the actual width and outline together",
          f32(site + width_offset) == 1.5 and f32(tab + 12) == 1.5 and f32(tab + 92) == 1.5)
    check("reset to stock", res.get("reset -> speed, size") == (1.0, 1.0), str(res.get("reset -> speed, size")))
    os.remove(ini)

log = os.path.join(ROOT, "bin", "rake_mod.log")
if os.path.exists(log):
    os.remove(log)
print("ALL OK" if not failed else "FAILED: " + ", ".join(failed))
sys.exit(1 if failed else 0)
