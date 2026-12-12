@echo off
setlocal
if "%~1"=="" exit /b 2
if not defined VCToolsInstallDir (
    if "%~2"=="" (
        >&2 echo Run from the Visual Studio x64 Developer Command Prompt or provide vcvars64.bat.
        exit /b 2
    )
    call "%~2" >nul
    if errorlevel 1 exit /b 1
)
pushd "%~f1"
if errorlevel 1 exit /b 1
cl.exe /nologo /LD /O2 /GS- /Zl /W4 /WX /std:c11 /I"%~dp0..\NativePTO" ^
    "%~dp0tipper_walk.c" /Fe:tipper_walk.dll /link /NOENTRY /NODEFAULTLIB /INCREMENTAL:NO
if errorlevel 1 (
    popd
    exit /b 1
)
cl.exe /nologo /LD /O2 /GS- /Zl /W4 /WX /std:c11 /I"%~dp0..\NativePTO" ^
    "%~dp0tipper_bed.c" /Fe:tipper_bed.dll /link /NOENTRY /NODEFAULTLIB /INCREMENTAL:NO
if errorlevel 1 (
    popd
    exit /b 1
)
cl.exe /nologo /LD /O2 /GS- /Zl /W4 /WX /std:c11 "%~dp0tipper_visual.c" ^
    /Fe:tipper_visual.dll /link /NOENTRY /NODEFAULTLIB /INCREMENTAL:NO
if errorlevel 1 (
    popd
    exit /b 1
)
cl.exe /nologo /LD /O2 /GS- /Zl /W4 /WX /std:c11 "%~dp0man_tipper_visual.c" ^
    /Fe:man_tipper_visual.dll /link /NOENTRY /NODEFAULTLIB /INCREMENTAL:NO
if errorlevel 1 (
    popd
    exit /b 1
)
cl.exe /nologo /LD /O2 /GS- /Zl /W4 /WX /std:c11 "%~dp0dada.c" ^
    /Fe:dada.dll /link /NOENTRY /NODEFAULTLIB /INCREMENTAL:NO
if errorlevel 1 (
    popd
    exit /b 1
)
cl.exe /nologo /LD /O2 /GS- /Zl /W4 /WX /std:c11 "%~dp0man_drag_actuator.c" ^
    /Fe:man_drag_actuator.dll /link /NOENTRY /NODEFAULTLIB /INCREMENTAL:NO
set "build_status=%errorlevel%"
popd
exit /b %build_status%
