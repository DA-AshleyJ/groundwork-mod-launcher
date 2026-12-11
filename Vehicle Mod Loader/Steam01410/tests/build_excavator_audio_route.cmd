@echo off
setlocal
if "%~1"=="" exit /b 2
if "%~2"=="" exit /b 2
call "%~2" >nul
if errorlevel 1 exit /b 1
pushd "%~f1"
if errorlevel 1 exit /b 1
cl.exe /nologo /MT /O2 /W4 /std:c17 "%~dp0verify_excavator_audio_route.c" /Fe:verify_excavator_audio_route.exe /link /INCREMENTAL:NO kernel32.lib winmm.lib
set "result=%errorlevel%"
popd
exit /b %result%
