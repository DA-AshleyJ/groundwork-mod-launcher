@echo off
setlocal
if "%~1"=="" exit /b 2
if not defined VCToolsInstallDir call "%ProgramFiles(x86)%\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b %errorlevel%
pushd "%~f1"
if errorlevel 1 exit /b 1
cl.exe /nologo /LD /MT /O2 /W4 /WX /std:c11 /Fe:GroundworkHookliftPTO.dll "%~dp0hooklift_pto_panel_host.c" "%~dp0tipper_pto_panel.c" user32.lib gdi32.lib winmm.lib
set "build_status=%errorlevel%"
popd
exit /b %build_status%
