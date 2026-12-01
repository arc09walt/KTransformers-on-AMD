@echo off
setlocal EnableExtensions
rem ==========================================================================
rem KTRANSFORMERS ON AMD - the one-press build.
rem
rem Runs the four proven stones in order:
rem   stage 1  kt-foundation.cmd + kt-repair-rocm.cmd (TheRock torch seat)
rem   stage 2  kt-stone2-build.cmd                    (kt-kernel, AVX2)
rem   stage 3  kt-stone3-build.cmd                    (sglang-kt server)
rem   stage 4  kt-stone4-build.cmd                    (the 30B proof knock)
rem After each stage, this script greps the stage's own report for the
rem stage's PASS marker. A stage that does not leave its marker stops
rem the whole build, naming the stage and the report to read.
rem
rem   build-kt-app.cmd [install-root] [gfx-target]
rem     install-root   default: D:\ktransformers-amd-interface
rem     gfx-target     default: gfx1030 (the proven one - RX 6800)
rem ==========================================================================

set "PKG=%~dp0"
set "ROOT=%~1"
if not defined ROOT set "ROOT=D:\ktransformers-amd-interface"
set "KT_ROOT=%ROOT%"
set "KT_GFX_TARGET=%~2"
if not defined KT_GFX_TARGET set "KT_GFX_TARGET=gfx1030"

echo.
echo KTRANSFORMERS ON AMD - one-press build
echo   Install root: %ROOT%
echo   GFX target:   %KT_GFX_TARGET%
echo.

rem ------------------------------------------------------------------
rem Prerequisite checks. Anything missing stops the build here, with
rem a plain name and a place to get it - before any stage runs.
rem ------------------------------------------------------------------
echo [check] prerequisites
set "VCVARS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if not exist "%VCVARS%" goto :missing_vs
where git >nul 2>&1
if errorlevel 1 goto :missing_git
where curl.exe >nul 2>&1
if errorlevel 1 goto :missing_curl
set "KT_UV="
if exist "C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe" set "KT_UV=C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe"
if not defined KT_UV for /f "delims=" %%U in ('where uv 2^>nul') do if not defined KT_UV set "KT_UV=%%U"
if not defined KT_UV goto :missing_uv
echo   Visual Studio Build Tools 2022: found
echo   git: found
echo   curl: found
echo   uv: %KT_UV%
echo.

rem ------------------------------------------------------------------
rem Stage 1 - the seat: foundation lays the torch wheels and pulls
rem the source; the repair puts the ROCm 10.0.0 line (the one the
rem TheRock torch is built against) in place and re-proves the card.
rem The repair report carries the proof line.
rem ------------------------------------------------------------------
echo === STAGE 1 of 4: foundation (TheRock torch + ROCm seat) ===
call "%PKG%kt-foundation.cmd"
call "%PKG%kt-repair-rocm.cmd"
set "RPT=%ROOT%\kt-repair-report.txt"
if not exist "%RPT%" goto :stage1_fail
findstr /C:"matmul on gpu ok" "%RPT%" >nul
if errorlevel 1 goto :stage1_fail
echo Stage 1 OK - torch imports and the card answers.
echo.

rem ------------------------------------------------------------------
rem Stage 2 - kt-kernel (AVX2 CPU backend). The stage script finds
rem its mend patcher beside itself, so the pair is staged into the
rem install root first - the same drop the desk road used by hand.
rem ------------------------------------------------------------------
echo === STAGE 2 of 4: kt-kernel (AVX2 CPU backend) ===
copy /Y "%PKG%kt-stone2-build.cmd" "%ROOT%\kt-stone2-build.cmd" >nul
if errorlevel 1 goto :copy_fail
copy /Y "%PKG%kt-stone2-mend.py" "%ROOT%\kt-stone2-mend.py" >nul
if errorlevel 1 goto :copy_fail
call "%ROOT%\kt-stone2-build.cmd"
if errorlevel 1 goto :stage2_fail
set "RPT=%ROOT%\kt-stone2-report.txt"
findstr /C:"=== KT STONE 2: ALL STEPS DONE ===" "%RPT%" >nul
if errorlevel 1 goto :stage2_fail
echo Stage 2 OK - kt-kernel built and both proofs passed.
echo.

rem ------------------------------------------------------------------
rem Stage 3 - the sglang-kt server (mends + shims, editable install,
rem the --help knock and the tiny-model boot knock).
rem ------------------------------------------------------------------
echo === STAGE 3 of 4: sglang-kt server ===
copy /Y "%PKG%kt-stone3-build.cmd" "%ROOT%\kt-stone3-build.cmd" >nul
if errorlevel 1 goto :copy_fail
copy /Y "%PKG%kt-stone3-mend.py" "%ROOT%\kt-stone3-mend.py" >nul
if errorlevel 1 goto :copy_fail
call "%ROOT%\kt-stone3-build.cmd"
if errorlevel 1 goto :stage3_fail
set "RPT=%ROOT%\kt-stone3-report.txt"
findstr /C:"=== KT STONE 3: ALL STEPS DONE ===" "%RPT%" >nul
if errorlevel 1 goto :stage3_fail
echo Stage 3 OK - the server boots on the card and answers.
echo.

rem ------------------------------------------------------------------
rem Stage 4 - the 30B proof knock. Stone 4 takes its root from its
rem own location, so it is staged into the install root and run
rem from there.
rem ------------------------------------------------------------------
echo === STAGE 4 of 4: the 30B proof knock ===
copy /Y "%PKG%kt-stone4-build.cmd" "%ROOT%\kt-stone4-build.cmd" >nul
if errorlevel 1 goto :copy_fail
call "%ROOT%\kt-stone4-build.cmd"
if errorlevel 1 goto :stage4_fail
set "RPT=%ROOT%\kt-stone4-report.txt"
findstr /C:"=== KT STONE 4: ALL STEPS DONE ===" "%RPT%" >nul
if errorlevel 1 goto :stage4_fail
echo Stage 4 OK - the 30B answered through the KT path.
echo.

rem ------------------------------------------------------------------
rem Done. Leave the root where the launcher can find it.
rem ------------------------------------------------------------------
echo %ROOT%> "%PKG%kt-app-root.txt"
echo ==========================================================================
echo BUILD COMPLETE - all four stages left their PASS markers.
echo.
echo   The server seat lives at:  %ROOT%
echo   This package lives at:     %PKG%
echo.
echo To run the 30B:
echo   1. Double-click KTransformers-AMD.bat in this package folder.
echo   2. Press Start Server and wait for the status to read "ready".
echo      The first start loads the model and can take some minutes.
echo   3. Type in the ask box and press Send.
echo ==========================================================================
pause
exit /b 0

rem ------------------------------------------------------------------
rem Stops. Each names what is missing or which stage failed, and the
rem file to read.
rem ------------------------------------------------------------------
:missing_vs
echo.
echo STOPPED - a prerequisite is missing:
echo   Visual Studio Build Tools 2022 was not found at
echo   %VCVARS%
echo   Stage 2 compiles the kt-kernel with MSVC; the toolchain is
echo   not optional. Get "Build Tools for Visual Studio 2022" from
echo   https://visualstudio.microsoft.com/downloads/
echo   tick the "Desktop development with C++" workload, install,
echo   then run this build again.
pause
exit /b 1

:missing_git
echo.
echo STOPPED - a prerequisite is missing:
echo   git was not found on PATH. Stage 1 pulls the KTransformers
echo   source with it. Get Git for Windows from
echo   https://git-scm.com/download/win
echo   (the standard install, C:\Program Files\Git), then run this
echo   build again.
pause
exit /b 1

:missing_curl
echo.
echo STOPPED - a prerequisite is missing:
echo   curl.exe was not found on PATH. Stage 2 downloads the hwloc
echo   binaries with it. curl.exe ships inside Windows 10 and 11;
echo   if it is missing, this Windows is too old or too stripped
echo   for the road.
pause
exit /b 1

:missing_uv
echo.
echo STOPPED - a prerequisite is missing:
echo   uv was not found (not on PATH, and not at the path the first
echo   desk used). Every stage installs Python packages with it.
echo   Get uv from
echo   https://docs.astral.sh/uv/getting-started/installation/
echo   then run this build again.
pause
exit /b 1

:copy_fail
echo.
echo STOPPED - this build could not stage a stone script into
echo   %ROOT%
echo Check that the install root exists and is writable, then run
echo this build again.
pause
exit /b 1

:stage1_fail
echo.
echo STOPPED at stage 1 (foundation).
echo The card proof line is missing from the stage report:
echo   %ROOT%\kt-repair-report.txt
echo The foundation's own step log is beside it:
echo   %ROOT%\kt-foundation-report.txt
pause
exit /b 1

:stage2_fail
echo.
echo STOPPED at stage 2 (kt-kernel).
echo Read the stage report:
echo   %ROOT%\kt-stone2-report.txt
echo The full compile log is beside it: kt-stone2-build.log
pause
exit /b 1

:stage3_fail
echo.
echo STOPPED at stage 3 (sglang-kt server).
echo Read the stage report:
echo   %ROOT%\kt-stone3-report.txt
echo The install log is kt-stone3-build.log and the boot log is
echo kt-stone3-server.log, both beside it.
pause
exit /b 1

:stage4_fail
echo.
echo STOPPED at stage 4 (the 30B proof knock).
echo Read the stage report:
echo   %ROOT%\kt-stone4-report.txt
echo The server log is beside it: kt-stone4-server.log
pause
exit /b 1
