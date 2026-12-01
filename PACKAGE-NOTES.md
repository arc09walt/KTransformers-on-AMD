# PACKAGE NOTES - KTransformers-on-AMD, stone 5

How the package is put together, what the audit found, and every
change made to a proven stage script. The stage scripts in this
folder are copies; the originals in the campaign folder were not
touched.

## Stage map

The master, build-kt-app.cmd, checks prerequisites, then runs the
stages in order. After each stage it greps the stage's own report
for the stage's PASS marker (exact strings, quoted from the stage
scripts) and stops at the first stage that does not leave one.

| Stage | Scripts | What it builds | Report | PASS marker |
|---|---|---|---|---|
| 1 | kt-foundation.cmd + kt-repair-rocm.cmd | venv (Python 3.12 via uv), TheRock torch wheels, ROCm devel line, the KTransformers clone | kt-repair-report.txt | `matmul on gpu ok` (the repair's own proof print: torch imports, the card answers, a GPU matmul completes) |
| 2 | kt-stone2-build.cmd + kt-stone2-mend.py | kt-kernel, CPU-only AVX2, MSVC build; hwloc 2.12.2 fetched by the stage itself | kt-stone2-report.txt | `=== KT STONE 2: ALL STEPS DONE ===` |
| 3 | kt-stone3-build.cmd + kt-stone3-mend.py | sglang-kt server: 30 mends + 96 shim files, editable install, deps line, --help knock, tiny-model boot knock | kt-stone3-report.txt | `=== KT STONE 3: ALL STEPS DONE ===` |
| 4 | kt-stone4-build.cmd | the 30B's two halves (HF checkpoint + Q4_K_M GGUF) with a completeness check, KT-availability probe, the boot knock | kt-stone4-report.txt | `=== KT STONE 4: ALL STEPS DONE ===` |

Notes on the map:

- Stage 1 has no ALL STEPS DONE line in either of its scripts;
  the pair's proof is the repair report's GPU-matmul line, which
  is what the master greps. Stone 1's desk name for its scripts
  is the foundation/repair pair - there is no kt-stone1-build.cmd;
  the pair is the stage.
- The foundation's step 3 installs a ROCm 7.14.1 line that the
  repair then replaces with the 10.0.0 line the TheRock torch is
  built against. That two-step is the proven desk sequence
  (foundation run, then repair run, 2026-11-30) and the package
  keeps it in that order rather than rewriting the foundation.
- Stages 2 and 3 find their mend patcher beside themselves
  (%~dp0), and stage 4 takes its install root from its own
  location (%~dp0). So the master stages those scripts INTO the
  install root and runs them from there - the same drop the desk
  road used by hand, automated. Stage 1's pair runs from the
  package folder; it creates the root itself.

## Self-containment audit

Every stage script was read end to end. What each assumes, and
what the package does about it:

- Prerequisites no script can install for itself: Visual Studio
  Build Tools 2022 (stage 2 drives vcvars64.bat and the bundled
  cmake/ninja at the standard BuildTools path), Git for Windows
  (stage 1 clones with it; stage 2 puts C:\Program Files\Git\bin
  on PATH itself for sh.exe), uv (every stage's installer),
  curl.exe (stage 2's hwloc download; ships inside Windows
  10/11). The master checks all four up front - the vcvars path
  exactly as stage 2 will call it, git and curl on PATH, uv by
  resolution below - and stops with a plain message naming what
  is missing and where to get it. Python is NOT a prerequisite:
  uv creates the Python 3.12 venv.
- uv's address: the desk scripts hardcode one user's uv path
  (C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe).
  On any other machine that path does not exist. Closed in the
  copies (see changes): each script now takes uv from KT_UV when
  the master sets it, else the proven path when it exists, else
  uv.exe on PATH. The master resolves uv the same way and stops
  if there is none.
- Install root: stages 1-3 hardcode D:\ktransformers-amd-interface.
  Closed in the copies: a KT_ROOT override line directly under
  the default, so the master's first argument steers every stage.
  Stage 4 already derives its root from its own location.
- hwloc: stage 2 downloads and verifies the official 2.12.2
  Windows binaries itself. No gap.
- Stage 3's dependency line is inside its script (including
  transformers==5.6.2 and tornado, both won at the desk). No gap.
- Stage 4 downloads both model halves itself and verifies the
  HF folder file by file (config, tokenizer set, every shard in
  the safetensors index) before the knock. No gap.
- GAP FOUND AND CLOSED - stage 2's runtime deps: kt-kernel is
  installed --no-deps (deliberately, so pip can never replace
  the TheRock torch), which leaves its declared small deps out;
  at the desk, stone 2 was closed with a hand-typed uv line
  (safetensors first named by the import failure). The package
  copy of kt-stone2-build.cmd installs them itself as step 5b,
  between the build and the proofs: safetensors>=0.4.0, numpy,
  gguf>=0.17.0, typer, rich, pyyaml, httpx, packaging (the
  package's pyproject declarations, core plus CLI; triton
  deliberately excluded - there is no triton on this road and
  the import chain never reaches it).
- Manual pauses: every stage script ended in a `pause` (stage 4
  had two). A called stage would have stopped the one-press
  build at each one. Removed in the copies; the master keeps
  its own pauses on its stop screens, where a human is meant
  to read them.
- Cosmetic, left alone: kt-stone3-build.cmd's header comment
  lists its steps in an older order than the script body runs
  them (the patcher moved ahead of the install during the
  campaign). The body is the proven order; the comment was not
  worth a byte change.

## Changes to the stage copies (complete list)

Hashes (sha256). The two patchers are byte-identical to the
proven originals; the .cmd copies differ only as listed.

| File | Original | Package copy | Changes |
|---|---|---|---|
| kt-foundation.cmd | e94b05b5e369 | 750e81890542 | KT_ROOT override line; KT_GFX_TARGET default line; uv 3-line resolution chain; `device-gfx1030` -> `device-%KT_GFX_TARGET%` (3 sites: torch extra, torchvision extra, ROCm devel line) and the step-2 echo now names %KT_GFX_TARGET%; `pause` removed |
| kt-repair-rocm.cmd | 474ad578c655 | e49bb5e0f25b | KT_ROOT override line; KT_GFX_TARGET default line; uv chain; `device-gfx1030` -> `device-%KT_GFX_TARGET%` (1 site: the ROCm 10.0.0 line); `pause` removed |
| kt-stone2-build.cmd | 068bf28d277a | 3b680bb023d1 | KT_ROOT override line; uv chain; NEW step 5b installing the kt-kernel runtime deps + its :fail_deps label; `pause` removed |
| kt-stone2-mend.py | bda6b9ccbc51 | bda6b9ccbc51 | none - byte-identical (37 mends) |
| kt-stone3-build.cmd | a2bd787e5662 | 499a9fe36cde | KT_ROOT override line; uv chain; `pause` removed |
| kt-stone3-mend.py | 52c8d62d6667 | 52c8d62d6667 | none - byte-identical (BUILD 2026-12-01-C, 30 mends + 96 shim files) |
| kt-stone4-build.cmd | 7790f6a9b8ac | 04af44a1d814 | `pause` removed (2 sites: success exit and failure exit). Nothing else - its root logic is %~dp0 by design |

## The gfx target is a variable (owner's addition)

The road must not be welded to the RX 6800. In the stage-1
pair, the target now lives in one named variable,
KT_GFX_TARGET, default gfx1030 (the proven one). The master
sets it from its second argument for the whole build:

    build-kt-app.cmd D:\ktransformers-amd-interface gfx1201

Where the target was pinned, and what the variable drives:

- kt-foundation.cmd: the TheRock wheel specs
  `torch[device-%KT_GFX_TARGET%]==2.13.0+rocm10.0.0` and
  `torchvision[device-%KT_GFX_TARGET%]==0.28.0+rocm10.0.0`
  from https://stable.repo.amd.com/rocm/whl-next/ (the index
  URL itself is target-free; the target rides in the wheel's
  device- extra), and the ROCm devel line's device- extra.
- kt-repair-rocm.cmd: the ROCm 10.0.0 line's device- extra -
  the line that decides the end state.

No other stage pins a gfx target: stages 2-4 are CPU-side
(AVX2) or target-free. Another target stands or falls on
TheRock publishing wheels for it - the README says so, in
those words, and calls every unproven target unproven.

## The launcher

Files: KTransformers-AMD.bat (opens the window, no console
left standing, no admin - the server is a user process),
kt-launcher.ps1 (the window), kt-app.ico.

- The window is ours over their engine: title, Start Server /
  Stop Server, a status line (stopped / starting / ready), and
  an ask box that POSTs to
  http://127.0.0.1:30000/v1/chat/completions with the served
  model name and shows the reply text as it comes. The send
  runs as a background job so the window stays alive during a
  long answer; readiness is polled on /v1/models every 2 s.
- Start uses the run-9 knock's exact configuration:
  env TORCHDYNAMO_DISABLE=1, KT_KERNEL_CPU_VARIANT=avx2,
  KT_FORCE_SYNC_SUBMIT=1, SGLANG_KT_BYPASS_GPU_MOE=1;
  <root>\.venv\Scripts\python.exe -m sglang.launch_server with
  --model-path <root>\models\Qwen3-30B-A3B-Instruct-2507,
  --served-model-name Qwen3-30B-A3B-Instruct-2507,
  --kt-weight-path <root>\models\qwen3-30b-gguf,
  --kt-method LLAMAFILE, --kt-cpuinfer 8, --kt-threadpool-count 1,
  --kt-num-gpu-experts 0, --kt-expert-placement-strategy uniform,
  --attention-backend torch_native, --disable-cuda-graph,
  --host 127.0.0.1, --port 30000. Server output goes to
  kt-launcher-server.log in the root.
- Stop kills the started process tree (taskkill /T /F, the
  same tool the campaign's knocks used). Closing the window
  stops the server too.
- Root resolution: kt-app-root.txt beside the launcher when
  present (the master build writes it), else
  D:\ktransformers-amd-interface.
- The launcher is target-free, confirmed by grep: the string
  "gfx" appears nowhere in kt-launcher.ps1 or
  KTransformers-AMD.bat. It just starts the server; the target
  was a build-time fact.
- The icon was generated for this package (no existing house
  icon fits - the Edge0 and Muzzle icons are those apps' own
  faces): a dark rounded square in the house palette, teal
  ring, gold KT, 16-256 px, 7 sizes.
- STATIC VERIFICATION ONLY: there is no PowerShell runtime in
  the workshop, so the launcher was verified by static checks,
  not by running it - pure ASCII (13,151 bytes); brace balance
  61/61, parens 103/103, brackets 22/22; every string of the
  proven configuration present (the four env switches, all
  fourteen server arguments, both endpoints, the root file,
  the default root, taskkill). The desk run is the proof, as
  with every stage of this campaign.

## Line endings and encoding

Every .cmd and .bat in this folder is CRLF and pure ASCII
(verified with file and a non-ASCII scan). The .py patchers
are the proven originals, byte for byte. README.md and this
file are plain markdown.
