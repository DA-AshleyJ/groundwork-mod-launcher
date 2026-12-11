@echo off
setlocal
if "%~1"=="" exit /b 2
if not defined VCToolsInstallDir (
    if "%~2"=="" exit /b 2
    call "%~2" >nul
    if errorlevel 1 exit /b 1
)
pushd "%~f1"
if errorlevel 1 exit /b 1
cl.exe /nologo /LD /MT /O2 /W4 /WX /std:c17 /DGROUNDWORK_CRANE_CONTROLS ^
    "%~dp0crane_panel_01410.c" "%~dp0crane_input_01410.c" "%~dp0crane_controls_01410.c" ^
    "%~dp0crane_mechanics_01410.c" "%~dp0crane_render_01410.c" ^
    "%~dp0crane_operator_cab_01410.c" "%~dp0crane_rigging_01410.c" ^
    /Fe:GroundworkCranePanel.dll /link /INCREMENTAL:NO user32.lib kernel32.lib gdi32.lib xinput.lib
set "build_result=%errorlevel%"
popd
exit /b %build_result%
