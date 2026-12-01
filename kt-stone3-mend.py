#!/usr/bin/env python3
"""KT STONE 3 - Windows mends for the sglang-kt fork tree (KTransformers port).

Applies the small, named source mends that let the kvcache-ai sglang fork
(pinned commit 2c4085a, version 0.7.2) import and boot on Windows:

  - `resource` is a Unix-only stdlib module; common.py imports it bare and
    set_ulimit() uses it. Guard both (Windows has no rlimits to raise).
  - server_args.py imports a constant from a Triton module at module level;
    there is no Triton wheel for Windows, so the import gets a fallback
    carrying the constant's true value (64, read from the source).
  - uvloop has no Windows wheel at all; its three import sites, three
    event-loop-policy calls and two uvicorn loop arguments are guarded /
    switched to the standard asyncio loop.

Every mend is anchored on exact source text, asserted to occur exactly
once. Already-applied mends report SKIP. A missing or ambiguous anchor
stops the run loud. First application backs the file up to <name>.bak-kt
(never overwritten).

Usage: python kt-stone3-mend.py [path-to-sglang-python-dir]
Default root: <this script's folder>\\ktransformers\\third_party\\sglang\\python
"""

import shutil
import sys
from pathlib import Path

# Each mend: (relative file, name, anchor, replacement).
# Anchors use \n; the runner re-maps them to the file's own newline.
MENDS = [
    (
        "sglang/srt/utils/common.py",
        "resource-import-guard",
        "import re\nimport resource\nimport shutil",
        "import re\ntry:\n    import resource\nexcept ImportError:\n    resource = None\nimport shutil",
    ),
    (
        "sglang/srt/utils/common.py",
        "set-ulimit-guard",
        "def set_ulimit(target_soft_limit=65535):\n    # number of open files\n    resource_type = resource.RLIMIT_NOFILE",
        "def set_ulimit(target_soft_limit=65535):\n    if resource is None:\n        return\n    # number of open files\n    resource_type = resource.RLIMIT_NOFILE",
    ),
    (
        "sglang/srt/utils/common.py",
        "triton-import-guard",
        "import torch.distributed as dist\nimport triton\nimport zmq",
        "import torch.distributed as dist\ntry:\n    import triton\nexcept ImportError:\n    triton = None\nimport zmq",
    ),
    (
        "sglang/srt/utils/common.py",
        "triton-setattr-guard",
        'setattr(triton, "next_power_of_2", next_power_of_2)',
        'if triton is not None:\n    setattr(triton, "next_power_of_2", next_power_of_2)',
    ),
    (
        "sglang/srt/utils/common.py",
        "amdgpu-mem-capacity-win32",
        "def get_amdgpu_memory_capacity():\n    try:",
        "def get_amdgpu_memory_capacity():\n    if sys.platform == \"win32\":\n        return torch.cuda.get_device_properties(0).total_memory / 1024**2\n    try:",
    ),
    (
        "sglang/srt/utils/cuda_ipc_transport_utils.py",
        "fcntl-import-guard",
        "import fcntl\nimport logging",
        "try:\n    import fcntl\nexcept ImportError:\n    fcntl = None\nimport logging",
    ),
    (
        "sglang/srt/utils/cuda_ipc_transport_utils.py",
        "fcntl-flock-guard",
        '                    with open(SHM_LOCK_FILE, "w+") as f:\n                        fcntl.flock(f, fcntl.LOCK_EX)\n                        sync_flag = self.get_sync_flag\n                        sync_flag += 1\n                        fcntl.flock(f, fcntl.LOCK_UN)',
        '                    with open(SHM_LOCK_FILE, "w+") as f:\n                        if fcntl is not None:\n                            fcntl.flock(f, fcntl.LOCK_EX)\n                        sync_flag = self.get_sync_flag\n                        sync_flag += 1\n                        if fcntl is not None:\n                            fcntl.flock(f, fcntl.LOCK_UN)',
    ),
    (
        "sglang/srt/entrypoints/engine.py",
        "sigquit-launch-guard",
        "            signal.signal(signal.SIGQUIT, launch_phase_sigquit_handler)",
        '            if hasattr(signal, "SIGQUIT"):\n                signal.signal(signal.SIGQUIT, launch_phase_sigquit_handler)',
    ),
    (
        "sglang/srt/entrypoints/engine.py",
        "sigquit-custom-guard",
        "            signal.signal(signal.SIGQUIT, server_args.custom_sigquit_handler)",
        '            if hasattr(signal, "SIGQUIT"):\n                signal.signal(signal.SIGQUIT, server_args.custom_sigquit_handler)',
    ),
    (
        "sglang/srt/managers/tokenizer_manager.py",
        "tm-signal-handler-guard",
        "            signal_handler = self.signal_handler_class(self)\n            loop.add_signal_handler(signal.SIGTERM, signal_handler.sigterm_handler)\n            # Update the signal handler for the process. It overrides the sigquit handler in the launch phase.\n            loop.add_signal_handler(\n                signal.SIGQUIT, signal_handler.running_phase_sigquit_handler\n            )",
        '            signal_handler = self.signal_handler_class(self)\n            if hasattr(signal, "SIGQUIT"):\n                loop.add_signal_handler(signal.SIGTERM, signal_handler.sigterm_handler)\n                # Update the signal handler for the process. It overrides the sigquit handler in the launch phase.\n                loop.add_signal_handler(\n                    signal.SIGQUIT, signal_handler.running_phase_sigquit_handler\n                )',
    ),
    (
        "sglang/srt/server_args.py",
        "portargs-worker-ipc-win32",
        '            tokenizer_worker_ipc_name = (\n                f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}"\n            )',
        '            tokenizer_worker_ipc_name = (\n                f"tcp://127.0.0.1:{get_free_port()}"\n                if os.name == "nt"\n                else f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}"\n            )',
    ),
    (
        "sglang/srt/server_args.py",
        "portargs-ipc-win32",
        '            return PortArgs(\n                tokenizer_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                scheduler_input_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                detokenizer_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                nccl_port=nccl_port,\n                rpc_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                metrics_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                tokenizer_worker_ipc_name=tokenizer_worker_ipc_name,\n            )',
        '            if os.name == "nt":\n                # libzmq on Windows has no ipc transport; use loopback TCP\n                return PortArgs(\n                    tokenizer_ipc_name=f"tcp://127.0.0.1:{get_free_port()}",\n                    scheduler_input_ipc_name=f"tcp://127.0.0.1:{get_free_port()}",\n                    detokenizer_ipc_name=f"tcp://127.0.0.1:{get_free_port()}",\n                    nccl_port=nccl_port,\n                    rpc_ipc_name=f"tcp://127.0.0.1:{get_free_port()}",\n                    metrics_ipc_name=f"tcp://127.0.0.1:{get_free_port()}",\n                    tokenizer_worker_ipc_name=tokenizer_worker_ipc_name,\n                )\n            return PortArgs(\n                tokenizer_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                scheduler_input_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                detokenizer_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                nccl_port=nccl_port,\n                rpc_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                metrics_ipc_name=f"ipc://{tempfile.NamedTemporaryFile(delete=False).name}",\n                tokenizer_worker_ipc_name=tokenizer_worker_ipc_name,\n            )',
    ),
    (
        "sglang/srt/distributed/parallel_state.py",
        "dist-backend-gloo-fallback",
        'def get_default_distributed_backend(device: str) -> str:\n    return _DEVICE_TO_DISTRIBUTED_BACKEND.get(device, "gloo")',
        'def get_default_distributed_backend(device: str) -> str:\n    backend = _DEVICE_TO_DISTRIBUTED_BACKEND.get(device, "gloo")\n    if backend == "nccl" and not torch.distributed.is_nccl_available():\n        # No NCCL/RCCL in this torch build (e.g. ROCm torch on Windows);\n        # gloo covers the process groups this road creates.\n        backend = "gloo"\n    return backend',
    ),
    (
        "sglang/srt/managers/scheduler.py",
        "scheduler-sigquit-send-guard",
        "        parent_process.send_signal(signal.SIGQUIT)",
        '        if hasattr(signal, "SIGQUIT"):\n            parent_process.send_signal(signal.SIGQUIT)',
    ),
    (
        "sglang/srt/managers/data_parallel_controller.py",
        "dpc-sigquit-send-guard",
        "        parent_process.send_signal(signal.SIGQUIT)",
        '        if hasattr(signal, "SIGQUIT"):\n            parent_process.send_signal(signal.SIGQUIT)',
    ),
    (
        "sglang/srt/managers/detokenizer_manager.py",
        "detok-sigquit-send-guard",
        "        parent_process.send_signal(signal.SIGQUIT)",
        '        if hasattr(signal, "SIGQUIT"):\n            parent_process.send_signal(signal.SIGQUIT)',
    ),
    (
        "sglang/srt/utils/common.py",
        "kill-tree-sigquit-send-guard",
        "            itself.send_signal(signal.SIGQUIT)",
        '            if hasattr(signal, "SIGQUIT"):\n                itself.send_signal(signal.SIGQUIT)',
    ),
    (
        "sglang/srt/server_args.py",
        "fla-chunk-size-guard",
        "from sglang.srt.layers.attention.fla.chunk_delta_h import CHUNK_SIZE as FLA_CHUNK_SIZE",
        "try:\n    from sglang.srt.layers.attention.fla.chunk_delta_h import CHUNK_SIZE as FLA_CHUNK_SIZE\nexcept ImportError:\n    FLA_CHUNK_SIZE = 64",
    ),
    (
        "sglang/srt/managers/tokenizer_manager.py",
        "tm-uvloop-import-guard",
        "import fastapi\nimport uvloop\nimport zmq",
        "import fastapi\ntry:\n    import uvloop\nexcept ImportError:\n    uvloop = None\nimport zmq",
    ),
    (
        "sglang/srt/managers/tokenizer_manager.py",
        "tm-uvloop-policy-guard",
        "asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())",
        "if uvloop is not None:\n    asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())",
    ),
    (
        "sglang/srt/entrypoints/http_server.py",
        "http-uvloop-import-guard",
        "import uvicorn\nimport uvloop\nfrom fastapi import (",
        "import uvicorn\ntry:\n    import uvloop\nexcept ImportError:\n    uvloop = None\nfrom fastapi import (",
    ),
    (
        "sglang/srt/entrypoints/http_server.py",
        "http-uvloop-policy-guard",
        "asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())",
        "if uvloop is not None:\n    asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())",
    ),
    (
        "sglang/srt/entrypoints/http_server.py",
        "http-uvicorn-loop-single",
        '                timeout_keep_alive=5,\n                loop="uvloop",\n            )',
        '                timeout_keep_alive=5,\n                loop="asyncio",\n            )',
    ),
    (
        "sglang/srt/entrypoints/http_server.py",
        "http-uvicorn-loop-multi",
        '                timeout_keep_alive=5,\n                loop="uvloop",\n                workers=server_args.tokenizer_worker_num,',
        '                timeout_keep_alive=5,\n                loop="asyncio",\n                workers=server_args.tokenizer_worker_num,',
    ),
    (
        "sglang/srt/entrypoints/engine.py",
        "engine-uvloop-import-guard",
        "import torch\nimport uvloop\nimport zmq",
        "import torch\ntry:\n    import uvloop\nexcept ImportError:\n    uvloop = None\nimport zmq",
    ),
    (
        "sglang/srt/entrypoints/engine.py",
        "engine-uvloop-policy-guard",
        "asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())",
        "if uvloop is not None:\n    asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())",
    ),
    (
        "sglang/srt/layers/rotary_embedding/base.py",
        "rotary-hip-native",
        "    def forward_cuda(\n        self,\n        positions: torch.Tensor,\n        query: torch.Tensor,\n        key: torch.Tensor,\n        offsets: Optional[torch.Tensor] = None,\n        fused_set_kv_buffer_arg: Optional[FusedSetKVBufferArg] = None,\n    ) -> Tuple[torch.Tensor, torch.Tensor]:",
        "    def forward_hip(\n        self,\n        positions: torch.Tensor,\n        query: torch.Tensor,\n        key: torch.Tensor,\n        offsets: Optional[torch.Tensor] = None,\n        fused_set_kv_buffer_arg: Optional[FusedSetKVBufferArg] = None,\n    ) -> Tuple[torch.Tensor, torch.Tensor]:\n        # No triton/sgl_kernel rope kernel on this road (ROCm torch on\n        # Windows); the native implementation below is the project's own\n        # reference path, same math without the compiled kernel.\n        return self.forward_native(\n            positions, query, key, offsets, fused_set_kv_buffer_arg\n        )\n\n    def forward_cuda(\n        self,\n        positions: torch.Tensor,\n        query: torch.Tensor,\n        key: torch.Tensor,\n        offsets: Optional[torch.Tensor] = None,\n        fused_set_kv_buffer_arg: Optional[FusedSetKVBufferArg] = None,\n    ) -> Tuple[torch.Tensor, torch.Tensor]:",
    ),
    (
        "sglang/srt/layers/activation.py",
        "siluandmul-hip-native",
        "    def forward_cuda(self, x: torch.Tensor) -> torch.Tensor:\n        d = x.shape[-1] // 2\n        output_shape = x.shape[:-1] + (d,)",
        "    def forward_hip(self, x: torch.Tensor) -> torch.Tensor:\n        # No sgl_kernel on this road (ROCm torch on Windows); native is\n        # the same fallback forward_cpu takes without AMX.\n        return self.forward_native(x)\n\n    def forward_cuda(self, x: torch.Tensor) -> torch.Tensor:\n        d = x.shape[-1] // 2\n        output_shape = x.shape[:-1] + (d,)",
    ),
    (
        "sglang/srt/models/qwen3_moe.py",
        "qwen3moe-kt-registration",
        "from sglang.srt.layers.moe.fused_moe_triton.layer import FusedMoE",
        "from sglang.srt.layers.moe.fused_moe_triton.layer import FusedMoE\n\n# KTransformers EP wrapper registration: importing kt_ep_wrapper\n# registers the KT wrapper with the MoE quant-method registry.\n# Upstream relies on the deepseek_v4 model module importing it as\n# a side effect; on this road that module may fail to import (its\n# chain touches the triton driver), which would leave Qwen3-MoE\n# building as a plain GPU MoE and OOM at construction. The model\n# that needs the wrapper pulls it in itself, guarded - the same\n# shape as upstream's own side-effect import.\ntry:\n    import sglang.srt.layers.moe.kt_ep_wrapper  # noqa: F401\nexcept Exception:\n    pass",
    ),
    (
        "sglang/srt/layers/moe/topk.py",
        "topk-hip-native",
        "    def forward_cuda(\n        self,\n        hidden_states: torch.Tensor,\n        router_logits: torch.Tensor,\n        *,\n        num_token_non_padded: Optional[torch.Tensor] = None,\n        expert_location_dispatch_info: Optional[ExpertLocationDispatchInfo] = None,\n    ) -> TopKOutput:",
        "    def forward_hip(\n        self,\n        hidden_states: torch.Tensor,\n        router_logits: torch.Tensor,\n        *,\n        num_token_non_padded: Optional[torch.Tensor] = None,\n        expert_location_dispatch_info: Optional[ExpertLocationDispatchInfo] = None,\n    ) -> TopKOutput:\n        # No sgl_kernel on this road (ROCm torch on Windows); the\n        # native path computes the same topk in plain torch instead\n        # of the compiled topk_softmax kernel.\n        return self.forward_native(\n            hidden_states,\n            router_logits,\n            num_token_non_padded=num_token_non_padded,\n            expert_location_dispatch_info=expert_location_dispatch_info,\n        )\n\n    def forward_cuda(\n        self,\n        hidden_states: torch.Tensor,\n        router_logits: torch.Tensor,\n        *,\n        num_token_non_padded: Optional[torch.Tensor] = None,\n        expert_location_dispatch_info: Optional[ExpertLocationDispatchInfo] = None,\n    ) -> TopKOutput:",
    ),
]



SHIM_FILES = {
 "triton/__init__.py": "# Windows no-triton shim for the sglang-kt road (KT stone 3).\n# No official Triton wheel exists for Windows/ROCm, and this road runs\n# attention on torch SDPA, so no triton kernel is ever launched. This\n# package exists so the fork's module-level \"import triton\" lines and\n# @triton.jit decorations succeed. Code that actually tries to launch\n# a triton kernel through this shim fails loudly at call time, which\n# is the honest outcome. A real triton installed into the venv's\n# site-packages takes precedence over this folder.\n__version__ = \"3.0.0\"\n\n\ndef next_power_of_2(n):\n    return 1 << (n - 1).bit_length() if n > 0 else 1\n\n\ndef cdiv(x, y):\n    return (x + y - 1) // y\n\n\nclass constexpr:\n    def __init__(self, value=None, *args, **kwargs):\n        self.value = value\n\n\nclass Config:\n    def __init__(self, *args, **kwargs):\n        self.kwargs = kwargs\n\n\ndef jit(*args, **kwargs):\n    if len(args) == 1 and callable(args[0]) and not kwargs:\n        return args[0]\n\n    def wrap(fn):\n        return fn\n\n    return wrap\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        if len(args) == 1 and callable(args[0]) and not kwargs:\n            return args[0]\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\nimport importlib as _importlib\n\n_SUBMODULES = (\"backends\", \"compiler\", \"language\", \"runtime\", \"testing\", \"tools\")\n\n\ndef __getattr__(name):\n    if name in _SUBMODULES:\n        return _importlib.import_module(f\".{name}\", __name__)\n    return _Stub()\n\n\nfrom . import backends, compiler, language, runtime, testing, tools  # noqa: E402,F401\n",
 "triton/backends/__init__.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/backends/compiler.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/compiler/__init__.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n\n\nclass CompiledKernel:\n    pass\n",
 "triton/compiler/compiler.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef triton_key():\n    return \"3.0.0\"\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/knobs.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/language/__init__.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass constexpr:\n    def __init__(self, value=None, *args, **kwargs):\n        self.value = value\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        if len(args) == 1 and callable(args[0]) and not kwargs:\n            return args[0]\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/language/core.py": "# Shim submodule - see triton/__init__.py.\n\n\ndef view(input, shape):\n    raise RuntimeError(\"triton shim: language.core.view called\")\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/language/extra/__init__.py": "# Shim submodule - see triton/__init__.py.\n",
 "triton/language/extra/libdevice.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/language/standard.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/runtime/__init__.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\nimport importlib as _importlib\n\n_SUBMODULES = (\"cache\", \"driver\", \"jit\")\n\n\ndef __getattr__(name):\n    if name in _SUBMODULES:\n        return _importlib.import_module(f\".{name}\", __name__)\n    return _Stub()\n\n\nfrom . import driver, jit  # noqa: E402,F401\n",
 "triton/runtime/autotuner.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass OutOfResources(Exception):\n    pass\n\n\nclass PTXASError(Exception):\n    pass\n\n\nclass Autotuner:\n    def __init__(self, *args, **kwargs):\n        pass\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/runtime/cache.py": "# Shim submodule - see triton/__init__.py.\n# triton_key is real: torch's inductor hashes its return value into\n# compile cache keys, so it must be a plain string.\n\n\ndef triton_key():\n    return \"3.0.0\"\n",
 "triton/runtime/driver.py": "# Shim submodule - see triton/__init__.py.\n# The driver is hardware truth, so the shim refuses to fake it: any\n# touch of \"active\" raises, and callers with a designed fallback\n# (fla's get_available_device, for one) take their own \"cpu\" road.\n\n\nclass _Active:\n    def __getattr__(self, name):\n        raise RuntimeError(\"triton shim: no GPU driver on this road\")\n\n\nactive = _Active()\n",
 "triton/runtime/jit.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass JITFunction:\n    pass\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n\n\nclass KernelInterface:\n    pass\n",
 "triton/testing/__init__.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "triton/tools/__init__.py": "# Shim submodule - see triton/__init__.py.\n",
 "triton/tools/tensor_descriptor.py": "# Shim submodule - see triton/__init__.py.\n\n\nclass TensorDescriptor:\n    def __init__(self, *args, **kwargs):\n        pass\n\n\nclass _Stub:\n    def __call__(self, *args, **kwargs):\n        return _Stub()\n\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _Stub()\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _Stub()\n",
 "sgl_kernel/__init__.py": "# Windows no-sgl_kernel shim for the sglang-kt road (KT stone 3).\n# sgl_kernel is a compiled kernel package with no Windows/ROCm build.\n# This shim satisfies the fork's module-level imports of its function\n# names; every function raises if actually called, so nothing fails\n# silently. This road runs attention on torch SDPA and MoE through\n# kt-kernel, so no sgl_kernel function should ever be called.\n\n\ndef __getattr__(name):\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/allreduce.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/biased_grouped_topk_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/bmm_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/causal_conv.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/convert_weight_packed.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/decode_attention_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/elementwise.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/extend_attention_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/flash_attn.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: flash_attn '{name}' was called, but \"\n            \"sgl_kernel is not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/flash_mla.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/fp.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/fused_add_rmsnorm_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/fused_experts_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/fused_gdn_gating_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/fused_linear_sigmoid_mul.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/fused_qkvzba_split_reshape_cat_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/fused_rmsnorm_gated_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/fused_sigmoid_gating_delta_rule_update_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/gelu_and_mul_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/gelu_tanh_and_mul_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/gemma.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/gemma_fused_add_rmsnorm_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/gemma_rmsnorm_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/grouped_topk_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/init_cpu_threads_env.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/initialize.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/int.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/kvcacheio.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/mamba.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/moe.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/moe_wna.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/qkv_proj_with_rope_fused_weight.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/quantization.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/rmsnorm_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/rotary_embedding.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/rotary_embedding_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/scalar_type.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\nclass ScalarType:\n    def __init__(self, *args, **kwargs):\n        pass\n\n\nclass _DataStub:\n    def __getattr__(self, name):\n        return _DataStub()\n\n    def __iter__(self):\n        return iter(())\n\n    def __call__(self, *args, **kwargs):\n        raise RuntimeError(\"sgl_kernel shim: scalar_types called\")\n\n\nscalar_types = _DataStub()\n",
 "sgl_kernel/shared_expert_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/shm_allgather.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/shm_allreduce.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/silu_and_mul_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/sparse_flash_attn.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/speculative.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/test_utils.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/testing.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/topk_sigmoid.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/topk_softmax_cpu.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "sgl_kernel/weight_packed_linear.py": "# Shim submodule - see sgl_kernel/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"sgl_kernel shim: '{name}' was called, but sgl_kernel is \"\n            \"not installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/__init__.py": "# Windows no-aiter shim for the sglang-kt road (KT stone 3).\n# aiter is AMD's ROCm kernel library; it has no Windows build. The\n# fork imports it on HIP branches for quant schemes this road never\n# runs. This shim satisfies those imports; anything actually called\n# raises, so nothing fails silently.\n\n\nclass _DataStub:\n    def __getattr__(self, name):\n        if name.startswith(\"__\") and name.endswith(\"__\"):\n            raise AttributeError(name)\n        return _DataStub()\n\n    def __call__(self, *args, **kwargs):\n        raise RuntimeError(\"aiter shim: called, but aiter is not installed on this road\")\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n    return _DataStub()\n",
 "aiter/dist/__init__.py": "# Shim package marker - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/dist/device_communicators/__init__.py": "# Shim package marker - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/dist/device_communicators/custom_all_reduce.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/fused_moe.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/fused_moe_bf16_asm.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/mla.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/__init__.py": "# Shim package marker - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/shuffle.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/__init__.py": "# Shim package marker - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/batched_gemm_a8w8_a_per_token_group_prequant_w_per_batched_tensor_quant.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/batched_gemm_afp4wfp4_pre_quant.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/fp8_mqa_logits.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/fused_fp8_quant.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/fused_kv_cache.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/fused_mxfp4_quant.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/fused_qk_concat.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/gemm_a16w16.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/gemm_a16w16_atomic.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/gemm_a8w8_blockscale.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/gemm_afp4wfp4.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/gemm_afp4wfp4_pre_quant_atomic.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/pa_mqa_logits.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/ops/triton/quant.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/rotary_embedding.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/utility/__init__.py": "# Shim package marker - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n",
 "aiter/utility/fp4_utils.py": "# Shim submodule - see aiter/__init__.py.\n\n\ndef __getattr__(name):\n    if name.startswith(\"__\") and name.endswith(\"__\"):\n        raise AttributeError(name)\n\n    def _refused(*args, **kwargs):\n        raise RuntimeError(\n            f\"aiter shim: '{name}' was called, but aiter is not \"\n            \"installed on this road\"\n        )\n\n    _refused.__name__ = name\n    return _refused\n"
}


def write_shims(root):
    written = 0
    for rel, content in SHIM_FILES.items():
        dest = root / rel
        if dest.exists() and dest.read_text(encoding="utf-8") == content:
            print(f"SHIM OK   {rel}")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")
        written += 1
        print(f"SHIM WROTE {rel}")
    print(f"SHIMS DONE: {written} written, {len(SHIM_FILES) - written} already present.")

def main() -> int:
    print("KT-MEND-PATCHER BUILD 2026-12-01-C - 30 MENDS")
    if len(sys.argv) > 1:
        root = Path(sys.argv[1])
    else:
        root = Path(__file__).resolve().parent / "ktransformers" / "third_party" / "sglang" / "python"
    if not root.is_dir():
        print(f"FAIL: sglang python dir not found: {root}")
        return 1

    applied = 0
    skipped = 0
    for rel, name, anchor_n, repl_n in MENDS:
        path = root / rel
        if not path.is_file():
            print(f"FAIL [{rel}] {name}: file not found")
            return 1
        raw = path.read_bytes()
        nl = "\r\n" if b"\r\n" in raw else "\n"
        text = raw.decode("utf-8")
        anchor = anchor_n.replace("\n", nl)
        repl = repl_n.replace("\n", nl)
        if repl in text:
            print(f"SKIP [{rel}] {name} (already applied)")
            skipped += 1
            continue
        count = text.count(anchor)
        if count != 1:
            if name == "qwen3moe-kt-registration":
                print(f"NOTE [{rel}] {name}: anchor found {count} times; the line fallback after the mend loop will handle it")
                continue
            print(f"FAIL [{rel}] {name}: anchor found {count} times (need exactly 1)")
            return 1
        backup = path.with_name(path.name + ".bak-kt")
        if not backup.exists():
            shutil.copy2(path, backup)
        path.write_bytes(text.replace(anchor, repl).encode("utf-8"))
        print(f"APPLIED [{rel}] {name}")
        applied += 1

    print(f"DONE: {applied} mend(s) applied, {skipped} already present.")
    write_shims(root)

    # --- KT registration enforcement (mend 29 safety net) ---
    # The stone-4 boot dies if qwen3_moe.py carries no kt_ep_wrapper
    # registration, so this patcher does not report success until the
    # registration is PROVEN in the file on disk. If the exact-anchor
    # mend above did not land it, insert the block after the FusedMoE
    # import line directly. If even that line cannot be found, dump
    # the file's import region into this output and fail loudly.
    q3 = root / "sglang/srt/models/qwen3_moe.py"
    raw = q3.read_bytes()
    nl = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8")
    if "sglang.srt.layers.moe.kt_ep_wrapper" not in text:
        block = (
            "\n# KTransformers EP wrapper registration: importing kt_ep_wrapper\n"
            "# registers the KT wrapper with the MoE quant-method registry.\n"
            "# Upstream relies on the deepseek_v4 model module importing it as\n"
            "# a side effect; on this road that module may fail to import (its\n"
            "# chain touches the triton driver), which would leave Qwen3-MoE\n"
            "# building as a plain GPU MoE and OOM at construction. The model\n"
            "# that needs the wrapper pulls it in itself, guarded - the same\n"
            "# shape as upstream's own side-effect import.\n"
            "try:\n"
            "    import sglang.srt.layers.moe.kt_ep_wrapper  # noqa: F401\n"
            "except Exception:\n"
            "    pass"
        ).replace("\n", nl)
        lines = text.split(nl)
        idx = None
        for i, ln in enumerate(lines):
            if "fused_moe_triton.layer" in ln and "import FusedMoE" in ln:
                idx = i
                break
        if idx is None:
            print("FAIL [sglang/srt/models/qwen3_moe.py] qwen3moe-kt-registration: no FusedMoE import line found; the file's first 90 lines follow")
            for ln in lines[:90]:
                print("Q3| " + ln)
            return 1
        backup = q3.with_name(q3.name + ".bak-kt")
        if not backup.exists():
            shutil.copy2(q3, backup)
        lines.insert(idx + 1, block)
        q3.write_bytes(nl.join(lines).encode("utf-8"))
        print("APPLIED [sglang/srt/models/qwen3_moe.py] qwen3moe-kt-registration (line fallback)")
        text = q3.read_bytes().decode("utf-8")
    if "sglang.srt.layers.moe.kt_ep_wrapper" in text:
        print("KT-REGISTRATION: PRESENT")
    else:
        print("FAIL: KT registration still missing after every strategy")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
