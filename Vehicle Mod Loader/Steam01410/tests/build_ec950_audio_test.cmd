@echo off
setlocal
if "%~1"=="" exit /b 2
if "%~2"=="" exit /b 2
call "%~2" >nul
if errorlevel 1 exit /b 1
pushd "%~f1"
if errorlevel 1 exit /b 1
cl.exe /nologo /LD /MT /O2 /W4 /std:c17 /DEC950_AUDIO_TEST ^
    "%~dp0..\EC530EL\ec950_audio.c" /Fe:ec950_audio_test.dll ^
    /link /INCREMENTAL:NO kernel32.lib winmm.lib
set "result=%errorlevel%"
popd
exit /b %result%
