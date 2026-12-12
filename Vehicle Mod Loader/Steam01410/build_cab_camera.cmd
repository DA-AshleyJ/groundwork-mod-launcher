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
cl.exe /nologo /LD /MT /O2 /W4 /WX /std:c++17 /EHsc /utf-8 "%~dp0cab_camera.cpp" ^
    /Fe:GroundworkCabCamera.dll /link /INCREMENTAL:NO user32.lib gdi32.lib
set "build_result=%errorlevel%"
popd
exit /b %build_result%
