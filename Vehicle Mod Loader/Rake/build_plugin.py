"""Compile the x64 Groundwork rake plugin with MSVC, without an SDK dependency."""
import glob, os, subprocess, sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rake_mod.c")
BUILD = os.path.abspath(sys.argv[1])
OUT = os.path.join(BUILD, "GroundworkRake.dll")

IMPORTS = {
    "kernel32": "DisableThreadLibraryCalls CreateThread GetModuleHandleW GetModuleFileNameW GetPrivateProfileStringW "
                "WritePrivateProfileStringW VirtualQuery VirtualAlloc VirtualProtect FlushInstructionCache "
                "GetCurrentProcess GetCurrentProcessId CreateFileW WriteFile CloseHandle ReadProcessMemory "
                "WriteProcessMemory Sleep GetEnvironmentVariableW GetLocalTime",
    "user32": "RegisterClassExW CreateWindowExW DefWindowProcW GetMessageW TranslateMessage DispatchMessageW "
              "RegisterHotKey UnregisterHotKey SetTimer KillTimer GetForegroundWindow GetWindowThreadProcessId "
              "GetClientRect ClientToScreen SetWindowPos ShowWindow IsIconic FillRect DrawTextW GetDpiForWindow "
              "UpdateLayeredWindow",
    "gdi32": "CreateFontW SelectObject SetBkMode SetTextColor CreateSolidBrush DeleteObject CreateCompatibleDC "
             "DeleteDC CreateDIBSection",
}


def msvc_bin():
    pats = [r"C:\Program Files\Microsoft Visual Studio\*\*\VC\Tools\MSVC\*\bin\Hostx64\x64",
            r"C:\Program Files (x86)\Microsoft Visual Studio\*\*\VC\Tools\MSVC\*\bin\Hostx64\x64"]
    for p in pats:
        for h in sorted(glob.glob(p), reverse=True):
            if os.path.isfile(os.path.join(h, "cl.exe")):
                return h
    sys.exit("Visual Studio C++ build tools (cl.exe) not found. Install 'Desktop development with C++'.")


def run(args):
    r = subprocess.run(args, cwd=BUILD, capture_output=True, text=True)
    out = "\n".join(l for l in (r.stdout + r.stderr).splitlines()
                    if l.strip() and not l.strip().startswith("Creating library") and l.strip() != "rake_mod.c")
    if out:
        print(out)
    if r.returncode:
        sys.exit("build failed: %s" % os.path.basename(args[0]))


def main():
    os.makedirs(BUILD, exist_ok=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    b = msvc_bin()
    cl, link, lib = (os.path.join(b, x) for x in ("cl.exe", "link.exe", "lib.exe"))
    os.environ.pop("INCLUDE", None)  # no SDK headers wanted
    for dll, funcs in IMPORTS.items():
        with open(os.path.join(BUILD, dll + ".def"), "w") as f:
            f.write("LIBRARY %s.dll\nEXPORTS\n" % dll + "".join("  %s\n" % n for n in funcs.split()))
        run([lib, "/nologo", "/machine:x64", "/def:%s.def" % dll, "/out:%s.lib" % dll])
    run([cl, "/nologo", "/c", "/O1", "/GS-", "/Gs1000000", "/W3", "/WX", "/X", "/Zl", "/utf-8", SRC,
         "/Forake_mod.obj"])
    run([link, "/nologo", "/DLL", "/NODEFAULTLIB", "/ENTRY:DllMain", "/SUBSYSTEM:WINDOWS", "/MACHINE:X64",
         "/DYNAMICBASE", "/NXCOMPAT", "/IMPLIB:" + os.path.join(BUILD, "rake_mod.lib"), "/OUT:" + OUT,
         "rake_mod.obj", "kernel32.lib", "user32.lib", "gdi32.lib"])
    print("built", OUT)


if __name__ == "__main__":
    main()
