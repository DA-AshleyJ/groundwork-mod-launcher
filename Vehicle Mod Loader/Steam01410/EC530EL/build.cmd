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
cl.exe /nologo /LD /MT /O2 /W4 /std:c17 /DEC530_MIRRORS /DEC530_REAR ^
    "%~dp0ec530_levelling.c" "%~dp0cab_panel.c" "%~dp0ec530_mirrors.c" "%~dp0ec950_audio.c" ^
    /Fe:ec530_levelling.dll /link /INCREMENTAL:NO user32.lib kernel32.lib gdi32.lib winmm.lib
set "build_result=%errorlevel%"
popd
exit /b %build_result%
