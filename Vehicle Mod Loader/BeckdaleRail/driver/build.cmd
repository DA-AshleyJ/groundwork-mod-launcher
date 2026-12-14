@echo off
call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 2
pushd "%~dp0"
rc.exe /nologo engine.rc || exit /b 3
cl.exe /nologo /MT /LD /O2 /std:c17 /W3 diesel_rail.c diesel_mix.c engine.res /Fe:RailDriver.dll /link /INCREMENTAL:NO user32.lib gdi32.lib winmm.lib
exit /b %errorlevel%

