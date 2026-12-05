@echo off
setlocal
if not defined VCToolsInstallDir call "%ProgramFiles(x86)%\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b %errorlevel%
if not exist "%~dp0..\NativePTO\build\mod-api" mkdir "%~dp0..\NativePTO\build\mod-api"
pushd "%~dp0..\NativePTO\build\mod-api"
cl.exe /nologo /LD /MT /O2 /W4 /WX /std:c17 /Fe:GroundworkModApi.dll "%~dp0groundwork_mod_api.c"
if errorlevel 1 goto done
cl.exe /nologo /MT /W4 /WX /std:c17 /Fe:TestGroundworkModApi.exe "%~dp0test_groundwork_mod_api.c" GroundworkModApi.lib
if errorlevel 1 goto done
".\TestGroundworkModApi.exe"
:done
set "result=%errorlevel%"
popd
exit /b %result%
