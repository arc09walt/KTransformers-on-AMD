# KTransformers-on-AMD

KTransformers serving a 30B MoE on a single AMD RX 6800 under native Windows - a road that does not exist upstream - packaged as a one-press build and a launcher window.

Proofed by Songwright

## What this is

Upstream KTransformers (kvcache-ai/ktransformers, v0.7.2) is Linux-only: its wheels are manylinux-only, its ROCm support is a beta tested on an RX 7900 XTX under Linux, and its own install doc calls native Windows "temporarily deprecated, please try WSL". This repo is the Windows port: the same kt-kernel + sglang-kt stack, stood up on Windows on a consumer RDNA 2 card, with the receipts.

## The proof

Machine:

- GPU: AMD RX 6800, 16 GB (gfx1030 / RDNA 2)
- CPU: Ryzen 7 3700X (Zen 2, AVX2)
- RAM: 64 GB
- OS: Windows

Software:

- KTransformers v0.7.2 - kt-kernel built from source (AVX2 CPU backend), sglang-kt server from the fork's pinned submodule
- PyTorch 2.13.0+rocm10.0.0 (AMD TheRock stable wheels for Windows)
- Model: Qwen3-30B-A3B-Instruct-2507 - 30B MoE, about 3B active per token; HF checkpoint for the GPU side, Q4_K_M GGUF for the CPU experts

Proven on the machine, 2026-12-01:

- The server boots on the card and answers the OpenAI API at 127.0.0.1:30000.
- The proof knock greps the server log for real KT activity (LlamafileMoEWrapper, GGUFLoader) before it accepts an answer - a boot that silently skips the KT path does not pass. It passed.
- The knock's chat completion came back in 22.6 s. The model reasons out loud at default settings; that clock includes its thinking.
- The experts run on the CPU through the AVX2 kt-kernel (LLAMAFILE method). The card carries the attention, the embedding and the output head.

## The road

One paragraph, the whole trick: the TheRock PyTorch build reports itself as CUDA, so the fork's CUDA-shaped code paths run on the AMD card; where the fork reaches for things Windows or this stack does not have, the road goes around - gloo instead of NCCL for the (single-card) process group, TCP loopback instead of ipc sockets, the fork's own torch_native attention instead of compiled kernels, torch.compile switched off, kt-kernel's own sync-submit switch (KT_FORCE_SYNC_SUBMIT=1) instead of its CUDA-stream submit, and a patcher of 30 source mends plus 96 small shim files standing where triton, sgl_kernel and aiter would be imported. The mends are the port; the patcher (kt-stone3-mend.py) applies them to the fork tree and proves its own work before the build continues.

## Install

Prerequisites:

- Windows 10 or 11
- Visual Studio Build Tools 2022, with the "Desktop development with C++" workload (stage 2 compiles kt-kernel with MSVC)
- Git for Windows (stage 1 pulls the source)
- uv (every stage installs Python packages with it; it also makes the Python 3.12 venv - no separate Python install is needed)
- An AMD card with a current driver, and about 90 GB of free disk (the model's two halves are about 61 GB and 18.6 GB, plus the source tree and venv)

Then one press:

    build-kt-app.cmd

Optional arguments: `build-kt-app.cmd D:\somewhere-else gfx1030` - the install root first (default `D:\ktransformers-amd-interface`), the gfx target second (default gfx1030).

The build checks the prerequisites first and stops with a plain message naming what is missing. It then runs the four stages in order - foundation (torch seat), kt-kernel, the sglang-kt server, and the 30B proof knock - and after each stage it greps that stage's own report for its PASS marker. The first stage that does not leave its marker stops the build, naming the stage and the report to read. A full first build downloads about 80 GB of model and takes a while; every stage skips work that is already done, so re-running is cheap.

## Launch

Double-click **KTransformers-AMD.bat**. Press **Start Server**, wait for the status to read "ready" (the first start loads the model and can take some minutes), type in the ask box, press **Send**. **Stop Server** puts it down, and closing the window stops the server too - nothing is left running hidden. The launcher reads its install root from `kt-app-root.txt` beside it, which the build writes; delete that file and it falls back to the default root.

## Other AMD cards

Proven on gfx1030 (RX 6800) only. The road itself is card-light: the experts run on the CPU (the AVX2 kt-kernel), and the GPU carries attention, embedding and the output head through the TheRock PyTorch wheels. Another card needs TheRock to publish a torch wheel for its gfx target - a workstation example is the Radeon AI PRO R9700 32 GB, gfx1201. Check TheRock's index for your target; if a wheel exists for it, pass the target as the build's second argument:

    build-kt-app.cmd D:\ktransformers-amd-interface gfx1201

Other targets are UNPROVEN until someone runs the knock on them. The build will walk the same road, and stage 4's knock is the judge: it only passes if the KT path genuinely engages and the model answers.

## Honest limits

- GPU experts are bypassed: the build runs with `--kt-num-gpu-experts 0` and `SGLANG_KT_BYPASS_GPU_MOE=1`, so the CPU provides 100% of the routed experts. In this sglang every GPU MoE runner is a compiled-kernel runner, and there is no triton on this road; the wrapper's own short-circuit is the honest way through, and CPU experts are KTransformers' core design in the first place.
- Single card, single local user. The server binds 127.0.0.1 only.
- gfx1030 is proven; every other target is a maybe until its knock passes (see above).
- This package proves the 30B. The 80B headline (Qwen3-Next-80B-A3B) is a separate, larger job and is not in this package.

## Files

- build-kt-app.cmd - THE BUILD. One press: checks, four stages, PASS-marker gates.
- kt-foundation.cmd, kt-repair-rocm.cmd - stage 1: the TheRock torch seat and the ROCm line the torch is built against.
- kt-stone2-build.cmd, kt-stone2-mend.py - stage 2: the kt-kernel AVX2 build and its 37 source mends.
- kt-stone3-build.cmd, kt-stone3-mend.py - stage 3: the sglang-kt server; the patcher carries 30 mends and 96 shim files.
- kt-stone4-build.cmd - stage 4: the 30B downloads and the proof knock.
- KTransformers-AMD.bat, kt-launcher.ps1, kt-app.ico - the app: our window over their engine.
- PACKAGE-NOTES.md - the stage map, the self-containment audit, and every change made to the stage scripts for packaging.

## Licenses

KTransformers and SGLang are Apache 2.0 upstream (kvcache-ai). The model, Qwen/Qwen3-30B-A3B-Instruct-2507, is under its own license terms. This repo is only the proof and the packaging.
