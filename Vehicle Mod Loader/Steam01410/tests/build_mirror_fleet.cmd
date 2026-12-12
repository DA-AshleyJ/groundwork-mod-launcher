@echo off
setlocal
if "%~1"=="" exit /b 2
if "%~2"=="" exit /b 2
call "%~2" >nul
if errorlevel 1 exit /b 1
pushd "%~f1"
if errorlevel 1 exit /b 1
set "headers=%~dp0..\EC530EL"
if not "%~3"=="" set "headers=%~f3"
cl.exe /nologo /MT /O2 /W4 /std:c17 /I "%~dp0..\EC530EL" /I "%headers%" "%~dp0verify_mirror_fleet.c" /Fe:verify_mirror_fleet.exe /link /INCREMENTAL:NO /STACK:4194304 kernel32.lib user32.lib gdi32.lib
if errorlevel 1 exit /b 1
verify_mirror_fleet.exe
set "result=%errorlevel%"
popd
exit /b %result%
