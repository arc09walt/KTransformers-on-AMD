@echo off
setlocal
rem ==========================================================================
rem KT STONE 2 - build kt-kernel CPU-only AVX2 on Windows (KTransformers port)
rem
rem What this does, in order:
rem   1. Loads the Visual Studio 2022 build environment (MSVC).
rem   2. Puts the VS-bundled cmake/ninja and Git (sh.exe) on PATH.
rem   3. Fetches the official hwloc Windows binaries if they are missing.
rem   4. Runs kt-stone2-mend.py (the Windows source mends) on the checkout.
rem   5. Builds and installs kt-kernel into the venv with uv.
rem   6. Runs the proofs and writes everything to kt-stone2-report.txt.
rem Nothing here reinstalls or downgrades torch / rocm.
rem ==========================================================================

set "ROOT=D:\ktransformers-amd-interface"
if defined KT_ROOT set "ROOT=%KT_ROOT%"
set "VPY=%ROOT%\.venv\Scripts\python.exe"
if defined KT_UV set "UVEXE=%KT_UV%"
if not defined UVEXE if exist "C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe" set "UVEXE=C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe"
if not defined UVEXE set "UVEXE=uv.exe"
set "KTDIR=%ROOT%\ktransformers\kt-kernel"
set "MEND=%~dp0kt-stone2-mend.py"
set "REPORT=%ROOT%\kt-stone2-report.txt"
set "BUILDLOG=%ROOT%\kt-stone2-build.log"
set "PROOF=%ROOT%\kt-stone2-proof.py"
set "HWLOC_VER=2.12.2"
set "HWLOC_ZIP=hwloc-win64-build-%HWLOC_VER%.zip"
set "HWLOC_URL=https://download.open-mpi.org/release/hwloc/v2.12/%HWLOC_ZIP%"
set "HWLOC_ROOT=%ROOT%\hwloc\hwloc-win64-build-%HWLOC_VER%"
set "FAIL=0"

echo KT STONE 2 BUILD - kt-kernel CPU-only AVX2> "%REPORT%"
echo Started: %DATE% %TIME%>> "%REPORT%"
echo.>> "%REPORT%"

echo [KT] Step 0 - sanity checks
echo === STEP 0: sanity checks ===>> "%REPORT%"
if not exist "%VPY%" goto :fail_venv
if not exist "%UVEXE%" goto :fail_uv
if not exist "%KTDIR%\setup.py" goto :fail_ktdir
if not exist "%MEND%" goto :fail_mend
echo venv python, uv, kt-kernel tree and mend patcher all present.>> "%REPORT%"
goto :step1

:fail_venv
echo FAIL: venv python not found at %VPY%>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_uv
echo FAIL: uv not found at %UVEXE%>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_ktdir
echo FAIL: kt-kernel tree not found at %KTDIR%>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_mend
echo FAIL: mend patcher not found next to this script: %MEND%>> "%REPORT%"
set "FAIL=1"
goto :finish

:step1
echo [KT] Step 1 - Visual Studio 2022 build environment
echo.>> "%REPORT%"
echo === STEP 1: vcvars64 ===>> "%REPORT%"
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
echo vcvars64 returned, errorlevel %ERRORLEVEL%>> "%REPORT%"
if errorlevel 1 goto :fail_vcvars
set "PATH=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin;%PATH%"
set "PATH=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%PATH%"
set "PATH=C:\Program Files\Git\bin;%PATH%"
echo toolchain paths set>> "%REPORT%"
where cl >> "%REPORT%" 2>&1
where cmake >> "%REPORT%" 2>&1
where ninja >> "%REPORT%" 2>&1
where sh >> "%REPORT%" 2>&1
echo toolchain probes done>> "%REPORT%"
goto :step2

:fail_vcvars
echo FAIL: vcvars64.bat returned an error - see report above.>> "%REPORT%"
set "FAIL=1"
goto :finish

:step2
echo [KT] Step 2 - hwloc Windows binaries
echo.>> "%REPORT%"
echo === STEP 2: hwloc %HWLOC_VER% ===>> "%REPORT%"
if exist "%HWLOC_ROOT%\include\hwloc.h" goto :hwloc_present
echo Downloading %HWLOC_URL%>> "%REPORT%"
if not exist "%ROOT%\hwloc" mkdir "%ROOT%\hwloc"
curl.exe -L -o "%ROOT%\hwloc\%HWLOC_ZIP%" "%HWLOC_URL%" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_hwloc_dl
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ROOT%\hwloc\%HWLOC_ZIP%' -DestinationPath '%ROOT%\hwloc' -Force" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_hwloc_unzip
if not exist "%HWLOC_ROOT%\include\hwloc.h" goto :fail_hwloc_layout
if not exist "%HWLOC_ROOT%\lib\libhwloc.lib" goto :fail_hwloc_layout
echo hwloc expanded and layout verified:>> "%REPORT%"
dir "%HWLOC_ROOT%\lib" >> "%REPORT%" 2>&1
goto :step3

:hwloc_present
echo hwloc already present at %HWLOC_ROOT% - download skipped.>> "%REPORT%"
goto :step3

:fail_hwloc_dl
echo FAIL: hwloc download failed - see report above.>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_hwloc_unzip
echo FAIL: hwloc zip would not expand - see report above.>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_hwloc_layout
echo FAIL: hwloc layout unexpected - hwloc.h or libhwloc.lib missing under %HWLOC_ROOT%>> "%REPORT%"
set "FAIL=1"
goto :finish

:step3
echo [KT] Step 3 - build environment variables
echo.>> "%REPORT%"
echo === STEP 3: build environment ===>> "%REPORT%"
set "CPUINFER_CPU_INSTRUCT=AVX2"
set "CPUINFER_USE_CUDA=0"
set "CPUINFER_USE_SYCL=0"
set "CPUINFER_USE_ROCM=0"
set "CPUINFER_USE_MUSA=0"
set "CPUINFER_USE_MACA=0"
set "CPUINFER_USE_ASCEND_NPU=0"
set "CPUINFER_BUILD_ALL_VARIANTS=0"
set "KT_KERNEL_CPU_VARIANT=avx2"
echo CPUINFER_CPU_INSTRUCT=%CPUINFER_CPU_INSTRUCT%>> "%REPORT%"
echo CPUINFER_USE_CUDA=%CPUINFER_USE_CUDA% - backends SYCL/ROCM/MUSA/MACA/ASCEND_NPU all 0>> "%REPORT%"
echo HWLOC_ROOT=%HWLOC_ROOT%>> "%REPORT%"

echo [KT] Step 4 - source mends
echo.>> "%REPORT%"
echo === STEP 4: kt-stone2-mend.py ===>> "%REPORT%"
"%VPY%" "%MEND%" "%ROOT%\ktransformers" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_mend_run
goto :step5

:fail_mend_run
echo FAIL: the mend patcher stopped - read its lines in the report above.>> "%REPORT%"
set "FAIL=1"
goto :finish

:step5
echo [KT] Step 5 - build kt-kernel (this is the long step)
echo.>> "%REPORT%"
echo === STEP 5: uv build of kt-kernel ===>> "%REPORT%"
"%UVEXE%" pip install --python "%VPY%" wheel >> "%REPORT%" 2>&1
echo wheel guard install exit code: %ERRORLEVEL%>> "%REPORT%"
"%UVEXE%" pip install --python "%VPY%" --no-deps --no-build-isolation "%KTDIR%" > "%BUILDLOG%" 2>&1
set "BUILD_RC=%ERRORLEVEL%"
echo uv build exit code: %BUILD_RC%>> "%REPORT%"
echo --- last 40 lines of the build log --- >> "%REPORT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-Content -LiteralPath '%BUILDLOG%' -Tail 40" >> "%REPORT%" 2>&1
echo --- end of build log tail --- >> "%REPORT%"
if not "%BUILD_RC%"=="0" goto :fail_build
if exist "%HWLOC_ROOT%\bin\libhwloc-15.dll" copy /Y "%HWLOC_ROOT%\bin\libhwloc-15.dll" "%ROOT%\.venv\Lib\site-packages\kt_kernel\libhwloc-15.dll" >> "%REPORT%" 2>&1
echo [KT] Step 5b - kt-kernel runtime deps (the --no-deps build leaves these out)
echo.>> "%REPORT%"
echo === STEP 5B: kt-kernel runtime deps ===>> "%REPORT%"
"%UVEXE%" pip install --python "%VPY%" "safetensors>=0.4.0" numpy "gguf>=0.17.0" typer rich pyyaml httpx packaging >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_deps
echo runtime deps installed.>> "%REPORT%"
goto :step6

:fail_build
echo FAIL: kt-kernel build failed - full log at %BUILDLOG%>> "%REPORT%"
set "FAIL=1"
goto :finish

:fail_deps
echo FAIL: kt-kernel runtime deps install failed - see report above.>> "%REPORT%"
set "FAIL=1"
goto :finish

:step6
echo [KT] Step 6 - proofs
echo.>> "%REPORT%"
echo === STEP 6: proofs ===>> "%REPORT%"
set "PATH=%HWLOC_ROOT%\bin;%PATH%"
echo --- PROOF 1: import and CPU variant --- >> "%REPORT%"
"%VPY%" -c "import kt_kernel; print('PROOF1 cpu_variant =', kt_kernel.__cpu_variant__)" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_proof1
echo PROOF1 OK>> "%REPORT%"
echo --- PROOF 2: tiny CPUInfer MoE forward vs torch reference --- >> "%REPORT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$c = Get-Content -LiteralPath '%~f0'; $i = [Array]::IndexOf($c, '::KT_PROOF_PY'); if ($i -lt 0) { exit 3 }; $c[($i + 1)..($c.Length - 1)] | Set-Content -LiteralPath '%PROOF%' -Encoding ASCII" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_proof_extract
if not exist "%PROOF%" goto :fail_proof_extract
"%VPY%" "%PROOF%" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_proof2
echo PROOF2 OK>> "%REPORT%"
goto :finish

:fail_proof1
echo FAIL: PROOF 1 import test failed - see report above.>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_proof_extract
echo FAIL: could not extract the embedded proof script from this .cmd>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_proof2
echo FAIL: PROOF 2 MoE call failed - see report above.>> "%REPORT%"
set "FAIL=1"
goto :finish

:finish
echo.>> "%REPORT%"
if "%FAIL%"=="0" echo === KT STONE 2: ALL STEPS DONE ===>> "%REPORT%"
if not "%FAIL%"=="0" echo === KT STONE 2: STOPPED WITH A FAILURE - see above ===>> "%REPORT%"
echo.
echo ==========================================================================
findstr /C:"PROOF" /C:"FAIL" /C:"DONE" /C:"exit code" "%REPORT%"
echo ==========================================================================
echo Full report: %REPORT%
echo Full build log: %BUILDLOG%
exit /b %FAIL%

::KT_PROOF_PY
import torch
import kt_kernel
from kt_kernel import kt_kernel_ext

# Proof 2 mirrors the project's own AVX2 BF16 accuracy test
# (kt-kernel/test/per_commit/test_moe_avx2_accuracy_bf16.py):
# same weight/input scales, same float32 reference, same
# mean relative L1 metric, same 0.02 threshold.

expert_num = 8
hidden = 256
inter = 512
topk = 2
threads = 8

torch.manual_seed(42)
cpu = kt_kernel_ext.CPUInfer(threads)

gate = (torch.randn((expert_num, inter, hidden), dtype=torch.float32) / 10.0).to(torch.bfloat16).contiguous()
up = (torch.randn((expert_num, inter, hidden), dtype=torch.float32) / 10.0).to(torch.bfloat16).contiguous()
down = (torch.randn((expert_num, hidden, inter), dtype=torch.float32) / 10.0).to(torch.bfloat16).contiguous()

config = kt_kernel_ext.moe.MOEConfig(expert_num, topk, hidden, inter, 0)
config.max_len = 128
config.gate_proj = gate.data_ptr()
config.up_proj = up.data_ptr()
config.down_proj = down.data_ptr()
config.gate_scale = 0
config.up_scale = 0
config.down_scale = 0
config.pool = cpu.backend_

moe = kt_kernel_ext.moe.AVX2BF16_MOE(config)
physical_to_logical = torch.arange(expert_num, dtype=torch.int64).contiguous()
cpu.submit(moe.load_weights_task(physical_to_logical.data_ptr()))
cpu.sync()


def mlp_ref(x, g, u, d):
    gate_buf = torch.mm(x, g.t())
    up_buf = torch.mm(x, u.t())
    silu = gate_buf / (1.0 + torch.exp(-gate_buf))
    return torch.mm(silu * up_buf, d.t())


def moe_ref(x, expert_ids, weights):
    out = torch.zeros(x.shape[0], hidden)
    for row in range(x.shape[0]):
        for slot in range(topk):
            e = int(expert_ids[row, slot])
            out[row] += float(weights[row, slot]) * mlp_ref(x[row:row + 1], gate[e].float(), up[e].float(), down[e].float())[0]
    return out


for qlen in (1, 16):
    for it in range(3):
        torch.manual_seed(1000 + qlen * 10 + it)
        expert_ids = torch.stack([torch.randperm(expert_num)[:topk] for _ in range(qlen)]).contiguous()
        weights = torch.rand((qlen, topk), dtype=torch.float32).contiguous()
        x = (torch.randn((qlen, hidden), dtype=torch.float32) / 100.0).to(torch.bfloat16).contiguous()
        out = torch.empty((qlen, hidden), dtype=torch.bfloat16).contiguous()
        bsz = torch.tensor([qlen], dtype=torch.int32)
        cpu.submit(moe.forward_task(bsz.data_ptr(), topk, expert_ids.data_ptr(), weights.data_ptr(), x.data_ptr(), out.data_ptr(), False))
        cpu.sync()
        ref = moe_ref(x.float(), expert_ids, weights)
        diff = (torch.mean(torch.abs(out.float() - ref)) / (torch.mean(torch.abs(ref)) + 1e-8)).item()
        print("PROOF2 qlen=%d iter=%d mean rel diff = %.6f" % (qlen, it, diff))
        assert diff < 0.02, "MoE output does not match the torch reference"

print("PROOF2 PASS")
