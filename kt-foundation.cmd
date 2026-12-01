@echo off
setlocal
rem KT FOUNDATION - stone one for the KTransformers Windows port.
rem Builds the KT seat on D:, lays the AMD torch wheels and the ROCm
rem developer headers, pulls the KT source, and reports what Center
rem actually has. It builds nothing of KT itself. Safe to re-run:
rem every step skips work that is already done.
set "ROOT=D:\ktransformers-amd-interface"
if defined KT_ROOT set "ROOT=%KT_ROOT%"
if not defined KT_GFX_TARGET set "KT_GFX_TARGET=gfx1030"
if defined KT_UV set "UV=%KT_UV%"
if not defined UV if exist "C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe" set "UV=C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe"
if not defined UV set "UV=uv.exe"
set "VENV=%ROOT%\.venv"
set "VPY=%VENV%\Scripts\python.exe"
set "REPORT=%ROOT%\kt-foundation-report.txt"

if not exist "%ROOT%" mkdir "%ROOT%"
echo KT FOUNDATION - %DATE% %TIME% > "%REPORT%"
echo Machine: %COMPUTERNAME% >> "%REPORT%"

echo.
echo [1/6] The seat: %ROOT%
if exist "%VPY%" (
    echo venv already stands, skipping its making.
    echo venv: already stands >> "%REPORT%"
) else (
    "%UV%" venv --python 3.12 "%VENV%"
    echo venv: made fresh >> "%REPORT%"
)

echo.
echo [2/6] The torch wheels (AMD TheRock stable, %KT_GFX_TARGET%)
"%UV%" pip install --python "%VPY%" "torch[device-%KT_GFX_TARGET%]==2.13.0+rocm10.0.0" "torchvision[device-%KT_GFX_TARGET%]==0.28.0+rocm10.0.0" "torchaudio==2.11.0.2+rocm10.0.0" --index-url https://stable.repo.amd.com/rocm/whl-next/ >> "%REPORT%" 2>&1
echo torch install step done, full output in the report.

echo.
echo [3/6] The ROCm developer headers (Maya road, multi-arch index)
"%UV%" pip install --python "%VPY%" "rocm[libraries,devel,device-%KT_GFX_TARGET%]==7.14.1" --index-url https://repo.amd.com/rocm/whl-multi-arch/ >> "%REPORT%" 2>&1
echo rocm devel install step done, full output in the report.

echo.
echo [4/6] The KT source
if exist "%ROOT%\ktransformers\kt-kernel" (
    echo source already stands, skipping the pull.
    echo source: already stands >> "%REPORT%"
) else (
    where git >nul 2>&1
    if errorlevel 1 (
        echo GIT NOT FOUND - source pull skipped, see report.
        echo source: SKIPPED, git not on PATH >> "%REPORT%"
    ) else (
        git clone --recursive --depth 1 https://github.com/kvcache-ai/ktransformers "%ROOT%\ktransformers" >> "%REPORT%" 2>&1
        echo source: pulled with submodules >> "%REPORT%"
    )
)

echo.
echo [5/6] The foundation proof - torch, HIP, the card
"%VPY%" -c "import torch; print('torch', torch.__version__); print('hip', torch.version.hip); print('gpu available', torch.cuda.is_available()); print('card', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NONE'); a=torch.randn((1024,1024), device='cuda'); b=a@a; print('matmul on gpu ok', float(b[0,0]))" >> "%REPORT%" 2>&1
type "%REPORT%" | findstr /C:"torch" /C:"hip" /C:"gpu available" /C:"card" /C:"matmul"

echo.
echo [6/6] The toolbox inventory
echo --- toolbox --- >> "%REPORT%"
where git >> "%REPORT%" 2>&1
git --version >> "%REPORT%" 2>&1
where cmake >> "%REPORT%" 2>&1
cmake --version >> "%REPORT%" 2>&1
where ninja >> "%REPORT%" 2>&1
where clang >> "%REPORT%" 2>&1
clang --version >> "%REPORT%" 2>&1
if exist "%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" (
    "%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -property installationPath >> "%REPORT%" 2>&1
    "%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -property displayName >> "%REPORT%" 2>&1
) else (
    echo vswhere: not found, no Visual Studio installer present >> "%REPORT%"
)
echo --- rocm devel pieces inside the venv --- >> "%REPORT%"
dir /s /b "%VENV%\hipcc.exe" >> "%REPORT%" 2>&1
dir /s /b "%VENV%\amdhip64.lib" >> "%REPORT%" 2>&1
dir /s /b "%VENV%\hip_runtime_api.h" >> "%REPORT%" 2>&1
"%VPY%" -m pip list 2>nul | findstr /C:"torch" /C:"rocm" >> "%REPORT%"

echo.
echo DONE. The report is at:
echo %REPORT%
echo Send that file back and the next stone is built from what it says.
endlocal
