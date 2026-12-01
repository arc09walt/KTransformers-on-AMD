@echo off
setlocal
rem ==========================================================================
rem KT STONE 3 - stand the sglang-kt server on Windows (KTransformers port)
rem
rem What this does, in order:
rem   1. Checks the fork checkout against the pinned commit (report only).
rem   2. Installs sglang-kt from the clone's submodule source, editable,
rem      with --no-deps --no-build-isolation. Torch is never touched.
rem   3. Adds one sanctioned line of pure-Python dependencies.
rem   4. Runs kt-stone3-mend.py (the Windows source mends) on the fork tree.
rem   5. Knock 1: the server's own --help must print clean.
rem   6. Knock 2: boots the server on the card with a tiny model
rem      (Qwen2.5-0.5B-Instruct, pure-torch attention), answers /v1/models
rem      and one chat completion, then shuts the server down.
rem Everything is written to kt-stone3-report.txt.
rem ==========================================================================

set "ROOT=D:\ktransformers-amd-interface"
if defined KT_ROOT set "ROOT=%KT_ROOT%"
set "VPY=%ROOT%\.venv\Scripts\python.exe"
if defined KT_UV set "UVEXE=%KT_UV%"
if not defined UVEXE if exist "C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe" set "UVEXE=C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe"
if not defined UVEXE set "UVEXE=uv.exe"
set "GITEXE=C:\Program Files\Git\cmd\git.exe"
set "SGLDIR=%ROOT%\ktransformers\third_party\sglang"
set "SGPY=%SGLDIR%\python"
set "MEND=%~dp0kt-stone3-mend.py"
set "REPORT=%ROOT%\kt-stone3-report.txt"
set "BUILDLOG=%ROOT%\kt-stone3-build.log"
set "SERVERLOG=%ROOT%\kt-stone3-server.log"
set "KNOCK=%ROOT%\kt-stone3-knock.py"
set "HELPTXT=%ROOT%\kt-stone3-help.txt"
set "PIN=2c4085a01cf75cde927d35a259b4adaa7b07b3ab"
set "FAIL=0"

echo KT STONE 3 BUILD - sglang-kt server on Windows> "%REPORT%"
echo Started: %DATE% %TIME%>> "%REPORT%"
echo.>> "%REPORT%"

echo [KT] Step 0 - sanity checks
echo === STEP 0: sanity checks ===>> "%REPORT%"
if not exist "%VPY%" goto :fail_sanity
if not exist "%UVEXE%" goto :fail_sanity
if not exist "%SGPY%\pyproject.toml" goto :fail_sanity
if not exist "%SGPY%\sglang\launch_server.py" goto :fail_sanity
if not exist "%MEND%" goto :fail_sanity
echo venv python, uv, sglang fork tree and mend patcher all present.>> "%REPORT%"

echo [KT] Step 1 - source commit check (report only)
echo.>> "%REPORT%"
echo === STEP 1: source commit check ===>> "%REPORT%"
if exist "%GITEXE%" (
  "%GITEXE%" -C "%SGLDIR%" rev-parse HEAD >> "%REPORT%" 2>&1
) else (
  git -C "%SGLDIR%" rev-parse HEAD >> "%REPORT%" 2>&1
)
echo Pinned commit for KT 0.7.2: %PIN%>> "%REPORT%"

echo [KT] Step 2 - kt-stone3-mend.py (mends + shims)
echo.>> "%REPORT%"
echo === STEP 2: kt-stone3-mend.py ===>> "%REPORT%"
"%VPY%" "%MEND%" "%SGPY%" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_mend

echo [KT] Step 3 - install sglang-kt (editable, no deps)
echo.>> "%REPORT%"
echo === STEP 3: install sglang-kt editable ===>> "%REPORT%"
set "SGLANG_KT_VERSION=0.7.2"
"%UVEXE%" pip install --python "%VPY%" wheel setuptools >> "%REPORT%" 2>&1
"%UVEXE%" pip install --python "%VPY%" --no-deps --no-build-isolation -e "%SGPY%" > "%BUILDLOG%" 2>&1
if errorlevel 1 goto :fail_install
echo sglang-kt installed editable from the submodule source.>> "%REPORT%"

echo [KT] Step 4 - sanctioned deps line
echo.>> "%REPORT%"
echo === STEP 4: sanctioned deps line ===>> "%REPORT%"
"%UVEXE%" pip install --python "%VPY%" fastapi uvicorn aiohttp pydantic pyzmq orjson msgspec psutil setproctitle prometheus-client python-multipart requests tqdm pillow tornado transformers==5.6.2 einops sentencepiece tiktoken interegular partial_json_parser pybase64 hf_transfer huggingface_hub datasets modelscope IPython openai anthropic outlines==0.1.11 llguidance loguru scipy blobfile==3.0.0 soundfile >> "%BUILDLOG%" 2>&1
if errorlevel 1 goto :fail_deps
echo deps line installed.>> "%REPORT%"

echo [KT] Step 5 - knock 1: --help
echo.>> "%REPORT%"
echo === STEP 5: knock 1 - launch_server --help ===>> "%REPORT%"
"%VPY%" -m sglang.launch_server --help > "%HELPTXT%" 2>&1
if errorlevel 1 goto :fail_knock1
findstr /C:"--kt-cpuinfer" "%HELPTXT%" >nul
if errorlevel 1 goto :fail_knock1_flags
echo KNOCK1 OK - help printed clean and the KT flags are in it.>> "%REPORT%"

echo [KT] Step 6 - knock 2: tiny-model boot
echo.>> "%REPORT%"
echo === STEP 6: knock 2 - tiny model boot on the card ===>> "%REPORT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$c = Get-Content -LiteralPath '%~f0'; $i = [Array]::IndexOf($c, '::KT_KNOCK_PY'); if ($i -lt 0) { exit 3 }; $c[($i + 1)..($c.Length - 1)] | Set-Content -LiteralPath '%KNOCK%' -Encoding ASCII" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_knock_extract
if not exist "%KNOCK%" goto :fail_knock_extract
set "TORCHDYNAMO_DISABLE=1"
"%VPY%" "%KNOCK%" "%SERVERLOG%" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_knock2
echo KNOCK2 OK>> "%REPORT%"
goto :finish

:fail_sanity
echo FAIL: sanity check failed - venv, uv, fork tree or patcher missing.>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_install
echo FAIL: sglang-kt editable install failed - see build log.>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_deps
echo FAIL: sanctioned deps line failed - see build log.>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_mend
echo FAIL: mend patcher stopped - see report above.>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_knock1
echo FAIL: KNOCK 1 - --help did not print clean. Full output in kt-stone3-help.txt>> "%REPORT%"
type "%HELPTXT%" >> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_knock1_flags
echo FAIL: KNOCK 1 - help printed but the KT flags are missing from it.>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_knock_extract
echo FAIL: could not extract the embedded knock script from this .cmd>> "%REPORT%"
set "FAIL=1"
goto :finish
:fail_knock2
echo FAIL: KNOCK 2 - boot knock failed - see report above and kt-stone3-server.log>> "%REPORT%"
set "FAIL=1"
goto :finish

:finish
echo.>> "%REPORT%"
if "%FAIL%"=="0" echo === KT STONE 3: ALL STEPS DONE ===>> "%REPORT%"
if not "%FAIL%"=="0" echo === KT STONE 3: STOPPED WITH A FAILURE - see above ===>> "%REPORT%"
echo.
echo ==========================================================================
findstr /C:"KNOCK" /C:"FAIL" /C:"DONE" "%REPORT%"
echo ==========================================================================
echo Full report: %REPORT%
echo Full build log: %BUILDLOG%
exit /b %FAIL%

::KT_KNOCK_PY
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 30000
MODEL = "Qwen/Qwen2.5-0.5B-Instruct"
BASE = "http://127.0.0.1:%d" % PORT
LOG = sys.argv[1] if len(sys.argv) > 1 else "kt-stone3-server.log"


def get(path, timeout=10):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post(path, payload, timeout=180):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def dump_tail():
    try:
        lines = open(LOG, "rb").read().decode("utf-8", "replace").splitlines()
        print("--- last 40 lines of the server log ---")
        for line in lines[-40:]:
            print(line)
    except Exception as e:
        print("could not read server log:", e)


env = dict(os.environ)
env["PYTHONUNBUFFERED"] = "1"
env["TORCHDYNAMO_DISABLE"] = "1"
print("KNOCK2 env: TORCHDYNAMO_DISABLE=1", flush=True)
logf = open(LOG, "wb")
proc = subprocess.Popen(
    [
        sys.executable, "-m", "sglang.launch_server",
        "--model-path", MODEL,
        "--attention-backend", "torch_native",
        "--disable-cuda-graph",
        "--host", "127.0.0.1", "--port", str(PORT),
    ],
    stdout=logf, stderr=subprocess.STDOUT, env=env,
)
print("KNOCK2 server pid:", proc.pid)
try:
    deadline = time.time() + 900
    model_id = None
    while time.time() < deadline:
        if proc.poll() is not None:
            print("KNOCK2 FAIL: server exited early, code", proc.returncode)
            dump_tail()
            sys.exit(1)
        try:
            models = get("/v1/models", timeout=5)
            model_id = models["data"][0]["id"]
            break
        except Exception:
            time.sleep(5)
    if model_id is None:
        print("KNOCK2 FAIL: server did not answer /v1/models within 900s")
        dump_tail()
        sys.exit(1)
    print("KNOCK2 /v1/models answered:", model_id)
    resp = post(
        "/v1/chat/completions",
        {
            "model": model_id,
            "messages": [{"role": "user", "content": "Say the word ready."}],
            "max_tokens": 16,
            "temperature": 0,
        },
    )
    text = resp["choices"][0]["message"]["content"]
    print("KNOCK2 completion:", text)
    print("KNOCK2 PASS")
finally:
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    try:
        proc.wait(timeout=30)
    except Exception:
        pass
    logf.close()
