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
rc.exe /nologo /I "%~dp0ewr_recordings" /fo ewr_recordings.res "%~dp0ewr_recordings\takes.rc"
if errorlevel 1 exit /b 1
cl.exe /nologo /LD /MT /O2 /W4 /std:c17 /D_CRT_SECURE_NO_WARNINGS "%~dp0ewr_wheels.c" "%~dp0ewr_mixer.c" ewr_recordings.res /Fe:EwrWheels.dll /link /INCREMENTAL:NO winmm.lib
set "build_result=%errorlevel%"
popd
exit /b %build_result%
