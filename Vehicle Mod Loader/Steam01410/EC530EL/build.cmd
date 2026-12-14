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
set "volvo_audio="
if exist "%~dp0audio_assets\ec950_tracks.pcm" set "volvo_audio=/d VOLVO_TRAVEL"
if exist "%~dp0audio_assets\ec950_exterior_idle.pcm" if exist "%~dp0audio_assets\ec950_exterior_work.pcm" set "volvo_audio=%volvo_audio% /d VOLVO_EXTERIOR"
rc.exe /nologo %volvo_audio% /I "%~dp0audio_assets" /fo ec950_audio.res "%~dp0audio_assets\ec950_audio.rc"
if errorlevel 1 exit /b 1
rc.exe /nologo /I "%~f1" /fo fellward.res "%~dp0audio_assets\fellward.rc"
if errorlevel 1 exit /b 1
cl.exe /nologo /LD /MT /O2 /W4 /std:c17 /DEC530_MIRRORS /DEC530_REAR /DGWS_Q52 ^
    "%~dp0ec530_levelling.c" "%~dp0cab_panel.c" "%~dp0ec530_mirrors.c" "%~dp0ec950_audio.c" "%~dp0q52.c" ^
    "%~dp0fw30_lines.c" "%~dp0fw46_lines.c" "%~dp0fw_fleet.c" ec950_audio.res fellward.res ^
    /Fe:ec530_levelling.dll /link /INCREMENTAL:NO user32.lib kernel32.lib gdi32.lib winmm.lib
set "build_result=%errorlevel%"
popd
exit /b %build_result%
