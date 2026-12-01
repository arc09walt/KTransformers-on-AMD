@echo off
setlocal EnableExtensions
rem KT stone 4 - the 30B smoke: a KTransformers MoE run through the KT flags.
rem Downloads the GGUF (CPU experts) and the HF checkpoint (config, tokenizer,
rem GPU-side weights) if absent, probes KTRANSFORMERS_AVAILABLE, then boots
rem the server with --kt-method LLAMAFILE and demands KT lines in the log
rem plus one real completion. Nothing here reinstalls or re-mends stone 3.
set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"
set "VPY=%ROOT%\.venv\Scripts\python.exe"
set "SGPY=%ROOT%\ktransformers\third_party\sglang\python"
set "MODELS=%ROOT%\models"
set "HFDIR=%MODELS%\Qwen3-30B-A3B-Instruct-2507"
set "GGUFDIR=%MODELS%\qwen3-30b-gguf"
set "REPORT=%ROOT%\kt-stone4-report.txt"
set "SERVERLOG=%ROOT%\kt-stone4-server.log"
set "DL=%ROOT%\kt-stone4-download.py"
set "PROBE=%ROOT%\kt-stone4-probe.py"
set "KNOCK=%ROOT%\kt-stone4-knock.py"

echo KT STONE 4 - 30B smoke (KT flags, LLAMAFILE)> "%REPORT%"
echo Started: %DATE% %TIME%>> "%REPORT%"
echo Root: %ROOT%>> "%REPORT%"

echo [KT] Step 0 - sanity
echo.>> "%REPORT%"
echo === STEP 0: sanity ===>> "%REPORT%"
if not exist "%VPY%" goto :fail_sanity
if not exist "%SGPY%\sglang\launch_server.py" goto :fail_sanity
if not exist "%SGPY%\triton\__init__.py" goto :fail_sanity
echo SANITY OK - venv, fork tree and stone-3 shims are in place.>> "%REPORT%"

echo [KT] Step 1 - model downloads (skips anything already on disk; this can take a while)
echo.>> "%REPORT%"
echo === STEP 1: downloads ===>> "%REPORT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$c = Get-Content -LiteralPath '%~f0'; $i1 = [Array]::IndexOf($c, '::KT_DL_PY'); $i2 = [Array]::IndexOf($c, '::KT_PROBE_PY'); $i3 = [Array]::IndexOf($c, '::KT_KNOCK_PY'); if ($i1 -lt 0 -or $i2 -lt 0 -or $i3 -lt 0) { exit 3 }; $c[($i1 + 1)..($i2 - 1)] | Set-Content -LiteralPath '%DL%' -Encoding ASCII; $c[($i2 + 1)..($i3 - 1)] | Set-Content -LiteralPath '%PROBE%' -Encoding ASCII; $c[($i3 + 1)..($c.Length - 1)] | Set-Content -LiteralPath '%KNOCK%' -Encoding ASCII" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_extract
if not exist "%DL%" goto :fail_extract
if not exist "%PROBE%" goto :fail_extract
if not exist "%KNOCK%" goto :fail_extract
"%VPY%" "%DL%" "%MODELS%" "%HFDIR%" "%GGUFDIR%" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_download
echo DOWNLOADS OK>> "%REPORT%"

echo [KT] Step 2 - pre-flight probe: KTRANSFORMERS_AVAILABLE
echo.>> "%REPORT%"
echo === STEP 2: KT availability probe ===>> "%REPORT%"
"%VPY%" "%PROBE%" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_probe
echo PROBE OK>> "%REPORT%"

echo [KT] Step 3 - knock: boot the 30B on the KT path
echo.>> "%REPORT%"
echo === STEP 3: KT boot knock ===>> "%REPORT%"
"%VPY%" "%KNOCK%" "%SERVERLOG%" "%HFDIR%" "%GGUFDIR%" >> "%REPORT%" 2>&1
if errorlevel 1 goto :fail_knock
echo KNOCK OK>> "%REPORT%"

echo.>> "%REPORT%"
echo === KT STONE 4: ALL STEPS DONE ===>> "%REPORT%"
echo.
echo KT STONE 4: ALL STEPS DONE - see kt-stone4-report.txt
exit /b 0

:fail_sanity
echo FAIL: sanity check failed - venv, fork tree or stone-3 shims missing.>> "%REPORT%"
goto :finish_fail
:fail_extract
echo FAIL: could not extract an embedded script from this file.>> "%REPORT%"
goto :finish_fail
:fail_download
echo FAIL: a model download failed - see report above.>> "%REPORT%"
goto :finish_fail
:fail_probe
echo FAIL: KTRANSFORMERS_AVAILABLE probe failed - see report above.>> "%REPORT%"
goto :finish_fail
:fail_knock
echo FAIL: KT boot knock failed - see report above and kt-stone4-server.log>> "%REPORT%"
goto :finish_fail
:finish_fail
echo.>> "%REPORT%"
echo === KT STONE 4: STOPPED WITH A FAILURE - see above ===>> "%REPORT%"
echo.
echo KT STONE 4: STOPPED WITH A FAILURE - see kt-stone4-report.txt
exit /b 1

::KT_DL_PY
import os
import sys

models_dir, hf_dir, gguf_dir = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(hf_dir, exist_ok=True)
os.makedirs(gguf_dir, exist_ok=True)
os.environ.setdefault("HF_HUB_ENABLE_HF_TRANSFER", "0")

from huggingface_hub import HfApi, hf_hub_download, snapshot_download

# --- GGUF: the CPU experts (unsloth Qwen3-30B-A3B-GGUF, Q4_K_M) ---
existing = [f for f in os.listdir(gguf_dir) if f.endswith(".gguf")]
if existing:
    print("DL GGUF already present:", existing, flush=True)
else:
    api = HfApi()
    files = api.list_repo_files("unsloth/Qwen3-30B-A3B-GGUF")
    cands = [f for f in files if f.endswith(".gguf") and "Q4_K_M" in f]
    if not cands:
        print("DL FAIL: no Q4_K_M gguf in unsloth/Qwen3-30B-A3B-GGUF:", files)
        sys.exit(1)
    name = "Qwen3-30B-A3B-Q4_K_M.gguf" if "Qwen3-30B-A3B-Q4_K_M.gguf" in cands else sorted(cands)[0]
    print("DL GGUF downloading:", name, flush=True)
    hf_hub_download("unsloth/Qwen3-30B-A3B-GGUF", name, local_dir=gguf_dir)
    print("DL GGUF done:", name, flush=True)
gguf_files = [f for f in os.listdir(gguf_dir) if f.endswith(".gguf")]
gguf_path = os.path.join(gguf_dir, sorted(gguf_files)[0])
size_gb = os.path.getsize(gguf_path) / 1e9
print(f"DL GGUF on disk: {gguf_path} ({size_gb:.2f} GB)", flush=True)
if size_gb < 17:
    print("DL FAIL: GGUF looks short - expected about 18.56 GB")
    sys.exit(1)

# --- HF checkpoint: config, tokenizer, GPU-side weights ---
import json as _json

HF_REPO = "Qwen/Qwen3-30B-A3B-Instruct-2507"
HF_REQUIRED = ["config.json", "tokenizer.json", "tokenizer_config.json",
               "vocab.json", "merges.txt"]


def hf_missing():
    miss = [f for f in HF_REQUIRED
            if not os.path.exists(os.path.join(hf_dir, f))]
    idx = os.path.join(hf_dir, "model.safetensors.index.json")
    if os.path.exists(idx):
        try:
            shards = set(_json.load(open(idx))["weight_map"].values())
            miss += [s for s in sorted(shards)
                     if not os.path.exists(os.path.join(hf_dir, s))]
        except Exception as e:
            miss.append(f"<index unreadable: {e}>")
    return miss


print("DL HF folder listing:", flush=True)
for f in sorted(os.listdir(hf_dir)):
    fp = os.path.join(hf_dir, f)
    if os.path.isfile(fp):
        print(f"  {f}  {os.path.getsize(fp)}", flush=True)
missing = hf_missing()
if missing:
    print("DL HF incomplete, missing:", missing, flush=True)
    print("DL HF downloading (fetches only what is missing)...", flush=True)
    snapshot_download(HF_REPO, local_dir=hf_dir)
    print("DL HF download call done", flush=True)
    missing = hf_missing()
    if missing:
        print("DL FAIL: HF files still missing after download:", missing)
        sys.exit(1)
else:
    print("DL HF already present and complete:", hf_dir, flush=True)
print("DL ALL DONE", flush=True)

::KT_PROBE_PY
import sys

try:
    from sglang.srt.layers.moe.kt_ep_wrapper import KTRANSFORMERS_AVAILABLE
except Exception as e:
    print("PROBE FAIL: kt_ep_wrapper import raised:", repr(e))
    sys.exit(1)
print("PROBE KTRANSFORMERS_AVAILABLE =", KTRANSFORMERS_AVAILABLE, flush=True)
if not KTRANSFORMERS_AVAILABLE:
    print("PROBE FAIL: kt_kernel did not import - the KT path is closed.")
    sys.exit(1)
from kt_kernel import KTMoEWrapper, generate_gpu_experts_masks

print("PROBE kt_kernel exports OK", flush=True)

::KT_KNOCK_PY
import json
import os
import subprocess
import sys
import time
import urllib.request

server_log, hf_dir, gguf_dir = sys.argv[1], sys.argv[2], sys.argv[3]
env = dict(os.environ)
env["PYTHONUNBUFFERED"] = "1"
env["TORCHDYNAMO_DISABLE"] = "1"
env["KT_KERNEL_CPU_VARIANT"] = "avx2"
env["KT_FORCE_SYNC_SUBMIT"] = "1"
env["SGLANG_KT_BYPASS_GPU_MOE"] = "1"
print("KNOCK env: TORCHDYNAMO_DISABLE=1, KT_KERNEL_CPU_VARIANT=avx2, KT_FORCE_SYNC_SUBMIT=1, SGLANG_KT_BYPASS_GPU_MOE=1", flush=True)

cmd = [
    sys.executable, "-m", "sglang.launch_server",
    "--model-path", hf_dir,
    "--served-model-name", "Qwen3-30B-A3B-Instruct-2507",
    "--kt-weight-path", gguf_dir,
    "--kt-method", "LLAMAFILE",
    "--kt-cpuinfer", "8",
    "--kt-threadpool-count", "1",
    "--kt-num-gpu-experts", "0",
    "--kt-expert-placement-strategy", "uniform",
    "--attention-backend", "torch_native",
    "--disable-cuda-graph",
    "--host", "127.0.0.1", "--port", "30000",
]
print("KNOCK launching:", " ".join(cmd), flush=True)
logf = open(server_log, "wb")
proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, env=env)
print("KNOCK server pid:", proc.pid, flush=True)


def get_json(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


try:
    deadline = time.time() + 1800
    model_id = None
    while time.time() < deadline:
        if proc.poll() is not None:
            print(f"KNOCK FAIL: server exited early with code {proc.returncode}")
            logf.flush()
            tail = open(server_log, "rb").read().decode("utf-8", "replace").splitlines()
            print("--- last 40 server log lines ---")
            print("\n".join(tail[-40:]))
            sys.exit(1)
        try:
            data = get_json("http://127.0.0.1:30000/v1/models")
            model_id = data["data"][0]["id"]
            break
        except Exception:
            time.sleep(5)
    if model_id is None:
        print("KNOCK FAIL: /v1/models never answered within 1800s")
        sys.exit(1)
    print("KNOCK /v1/models answered:", model_id, flush=True)

    logf.flush()
    log_text = open(server_log, "rb").read().decode("utf-8", "replace")
    markers = ["LlamafileMoEWrapper", "GGUFLoader", "KTMoEWrapper", "kt-mask", "[KT]"]
    found = [m for m in markers if m in log_text]
    print("KNOCK KT log markers found:", found, flush=True)
    if not found:
        print("KNOCK FAIL: server booted but no KT activity in the log -")
        print("the KT path never engaged (silent-off trap). Not a pass.")
        sys.exit(1)

    body = json.dumps({
        "model": model_id,
        "messages": [{"role": "user", "content": "Say the word ready."}],
        "max_tokens": 16,
        "temperature": 0,
    }).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:30000/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=1200) as r:
        resp = json.loads(r.read().decode("utf-8"))
    elapsed = time.time() - t0
    text = resp["choices"][0]["message"]["content"]
    print(f"KNOCK completion ({elapsed:.1f}s):", text, flush=True)
    if not text or not text.strip():
        print("KNOCK FAIL: completion came back empty")
        sys.exit(1)
    print("KNOCK PASS", flush=True)
finally:
    subprocess.run(
        ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    logf.close()
