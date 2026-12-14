@echo off
call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 2
pushd "%~dp0"
cl.exe /nologo /MT /O2 /std:c17 /W3 bends.c diesel_mix.c engine.res /Fe:bends.exe /link /INCREMENTAL:NO user32.lib gdi32.lib winmm.lib && bends.exe
