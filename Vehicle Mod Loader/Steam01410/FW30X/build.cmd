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
rc.exe /nologo /d VOLVO_TRAVEL /d VOLVO_EXTERIOR /I "%~f1" /fo ec950_audio.res "%~dp0audio_assets\ec950_audio.rc"
if errorlevel 1 exit /b 1
cl.exe /nologo /LD /MT /O2 /W4 /std:c17 /DEC530_MIRRORS /DEC530_REAR /I "%~dp0..\EC530EL" ^
    "%~dp0ec530_levelling.c" "%~dp0fw_flex.c" "%~dp0cab_panel.c" "%~dp0ec530_mirrors.c" "%~dp0ec950_audio.c" ec950_audio.res ^
    /Fe:ec530_levelling.dll /link /INCREMENTAL:NO user32.lib kernel32.lib gdi32.lib winmm.lib
if errorlevel 1 exit /b 1
cl.exe /nologo /LD /MT /O2 /W4 /WX /std:c++17 /EHsc /utf-8 "%~dp0cab_camera.cpp" ^
    /Fe:GroundworkCabCamera.dll /link /INCREMENTAL:NO user32.lib gdi32.lib
set "build_result=%errorlevel%"
popd
exit /b %build_result%
