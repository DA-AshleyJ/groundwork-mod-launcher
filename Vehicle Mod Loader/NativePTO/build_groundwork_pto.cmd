@echo off
setlocal
if "%~1"=="" exit /b 2
if not defined VCToolsInstallDir (
    if "%~2"=="" (
        >&2 echo Open the Visual Studio x64 Developer Command Prompt or run build.ps1.
        exit /b 1
    )
    call "%~f2" >nul
    if errorlevel 1 exit /b 1
)
pushd "%~f1"
if errorlevel 1 exit /b 1
set "groundwork_layout="
if /i "%~3"=="0.1.4.10" set "groundwork_layout=/DGROUNDWORK_STEAM_01410"
if not "%~3"=="" if not defined groundwork_layout (
    >&2 echo Unsupported Groundwork PTO layout: "%~3"
    exit /b 2
)
cl.exe /nologo /LD /MT /O2 /W4 /WX /std:c11 /DGROUNDWORK_UNIFIED_PTO /DTIPPER_STANDALONE %groundwork_layout% ^
    /Fe:GroundworkPTO.dll "%~dp0tipper_pto.c" "%~dp0hooklift_pto_panel_host.c" "%~dp0tipper_pto_panel.c" ^
    user32.lib gdi32.lib winmm.lib
set "build_status=%errorlevel%"
popd
exit /b %build_status%
