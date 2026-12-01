#!/usr/bin/env python
# KT stone 2 mend patcher - Windows port of KTransformers (kt-kernel).
#
# The ONE patcher for stone 2: all mend rounds consolidated into this
# single file (37 mends). Applies the mend set to the kt-kernel sources in
# a KTransformers checkout so the CPU-only AVX2 extension can build under
# MSVC on Windows. Every mend is anchored on exact source text (asserted
# to occur exactly once), every file is backed up to <file>.bak-kt before
# its first patch, already-applied mends print SKIP, and any anchor
# failure aborts with a nonzero exit WITHOUT writing the file whose
# anchors failed (files already patched are reported as landed - nothing
# is silent).
#
# Usage:
#   python kt-stone2-mend.py [path-to-ktransformers-checkout]
# Default checkout: D:\ktransformers-amd-interface\ktransformers

import sys
from pathlib import Path

DEFAULT_ROOT = r"D:\ktransformers-amd-interface\ktransformers"
BACKUP_SUFFIX = ".bak-kt"

# ---------------------------------------------------------------------------
# Mend definitions. Each mend is a dict:
#   id, file (relative to kt-kernel/), kind ("replace" | "wrap"),
#   anchor / replacement          (kind=replace)
#   start_line / before_line      (kind=wrap: guard a line range)
# A mend counts as already applied when its `applied_probe` text is present.
# ---------------------------------------------------------------------------

CMAKE_NUMA_OLD = """find_library(NUMA_LIBRARY NAMES numa)
if(NUMA_LIBRARY)
    message(STATUS "NUMA library found: ${NUMA_LIBRARY} - enabling NUMA support")
    target_link_libraries(${PROJECT_NAME} PRIVATE ${NUMA_LIBRARY})
else()
    message(FATAL_ERROR "NUMA library not found, please install NUMA, sudo apt install libnuma-dev")
endif()"""

CMAKE_NUMA_NEW = """find_library(NUMA_LIBRARY NAMES numa)
if(NUMA_LIBRARY)
    message(STATUS "NUMA library found: ${NUMA_LIBRARY} - enabling NUMA support")
    target_link_libraries(${PROJECT_NAME} PRIVATE ${NUMA_LIBRARY})
elseif(WIN32)
    # KT-WIN32 mend: Windows has no libnuma. The kt-kernel sources treat the
    # machine as a single NUMA node under _WIN32, so there is nothing to link.
    message(STATUS "KT-WIN32: no NUMA library on Windows - continuing without it")
else()
    message(FATAL_ERROR "NUMA library not found, please install NUMA, sudo apt install libnuma-dev")
endif()"""

CMAKE_HWLOC_OLD = """include(FindPkgConfig)
if(PKG_CONFIG_FOUND)
    pkg_search_module(HWLOC REQUIRED IMPORTED_TARGET hwloc)
else(PKG_CONFIG_FOUND)
    message(FATAL_ERROR "FindHWLOC needs pkg-config program and PKG_CONFIG_PATH must contain the path to hwloc.pc file.")
endif(PKG_CONFIG_FOUND)"""

CMAKE_HWLOC_NEW = """include(FindPkgConfig)
if(WIN32 AND DEFINED ENV{HWLOC_ROOT})
    # KT-WIN32 mend: Windows has no pkg-config. Take hwloc from the official
    # Windows binary zip rooted at $ENV{HWLOC_ROOT} (include/hwloc.h and
    # lib/libhwloc.lib under it) and provide the PkgConfig::HWLOC imported
    # target that the extension's link line further down expects.
    find_path(KT_HWLOC_INCLUDE_DIR NAMES hwloc.h HINTS "$ENV{HWLOC_ROOT}/include" NO_DEFAULT_PATH)
    find_library(KT_HWLOC_LIBRARY NAMES libhwloc hwloc HINTS "$ENV{HWLOC_ROOT}/lib" NO_DEFAULT_PATH)
    if(NOT KT_HWLOC_INCLUDE_DIR OR NOT KT_HWLOC_LIBRARY)
        message(FATAL_ERROR "KT-WIN32: HWLOC_ROOT is set to '$ENV{HWLOC_ROOT}' but hwloc.h / libhwloc.lib were not found under it")
    endif()
    if(NOT TARGET PkgConfig::HWLOC)
        add_library(PkgConfig::HWLOC UNKNOWN IMPORTED)
        set_target_properties(PkgConfig::HWLOC PROPERTIES
            IMPORTED_LOCATION "${KT_HWLOC_LIBRARY}"
            INTERFACE_INCLUDE_DIRECTORIES "${KT_HWLOC_INCLUDE_DIR}")
    endif()
    message(STATUS "KT-WIN32: using hwloc from $ENV{HWLOC_ROOT} (${KT_HWLOC_LIBRARY})")
elseif(PKG_CONFIG_FOUND)
    pkg_search_module(HWLOC REQUIRED IMPORTED_TARGET hwloc)
else(PKG_CONFIG_FOUND)
    message(FATAL_ERROR "FindHWLOC needs pkg-config program and PKG_CONFIG_PATH must contain the path to hwloc.pc file.")
endif(PKG_CONFIG_FOUND)"""

EXT_BINDINGS_OLD = """// Python bindings
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>"""

EXT_BINDINGS_NEW = """// Python bindings
#include <sys/types.h>
#ifndef _WIN32
#include <sys/wait.h>
#include <unistd.h>
#endif"""

TASK_QUEUE_OLD = """#include <pthread.h>
#include <sched.h>"""

TASK_QUEUE_NEW = """#ifndef _WIN32
#include <pthread.h>
#include <sched.h>
#endif"""

WPOOL_H_INCLUDE_OLD = """#include <hwloc.h>
#include <numa.h>"""

WPOOL_H_INCLUDE_NEW = """#include <hwloc.h>
#ifndef _WIN32
#include <numa.h>
#endif"""

WPOOL_H_SET_TO_NUMA_OLD = """inline void set_to_numa(int this_numa) {
  struct bitmask* mask = numa_bitmask_alloc(numa_num_configured_nodes());
  numa_bitmask_setbit(mask, this_numa);
  numa_bind(mask);
  numa_bitmask_free(mask);
}"""

WPOOL_H_SET_TO_NUMA_NEW = """inline void set_to_numa(int this_numa) {
#ifdef _WIN32
  // KT-WIN32 mend: no libnuma on Windows; single-node machine, nothing to bind.
  (void)this_numa;
#else
  struct bitmask* mask = numa_bitmask_alloc(numa_num_configured_nodes());
  numa_bitmask_setbit(mask, this_numa);
  numa_bind(mask);
  numa_bitmask_free(mask);
#endif
}"""

WPOOL_CPP_INCLUDE_OLD = """#include <numa.h>
#include <numaif.h>"""

WPOOL_CPP_INCLUDE_NEW = """#ifndef _WIN32
#include <numa.h>
#include <numaif.h>
#else
// KT-WIN32 mend: libnuma does not exist on Windows. The desk machine has a
// single NUMA node, so the current node is always 0 and there is exactly 1
// configured node. The macro discards its argument, so the Linux-only
// sched_getcpu() call inside it is never evaluated.
#define numa_node_of_cpu(cpu) 0
static inline int numa_num_configured_nodes() { return 1; }
#endif"""

WPOOL_CPP_PTHREAD2_OLD = """    pthread_t native_handle = workers[i].native_handle();
    pthread_setname_np(native_handle, thread_name.c_str());"""

WPOOL_CPP_PTHREAD2_NEW = """#ifndef _WIN32
    pthread_t native_handle = workers[i].native_handle();
    pthread_setname_np(native_handle, thread_name.c_str());
#endif"""

SMB_INCLUDE_OLD = """#include <errno.h>
#include <numa.h>"""

SMB_INCLUDE_NEW = """#include <errno.h>
#ifndef _WIN32
#include <numa.h>
#else
// KT-WIN32 mend: no libnuma on Windows; single NUMA node (see worker_pool.cpp).
#define numa_node_of_cpu(cpu) 0
#include <malloc.h>
#endif"""

SMB_DTOR_OLD = """SharedMemBuffer::~SharedMemBuffer() {
  if (buffer) {
    free(buffer);
  }
}"""

SMB_DTOR_NEW = """SharedMemBuffer::~SharedMemBuffer() {
  if (buffer) {
#ifdef _WIN32
    _aligned_free(buffer);  // KT-WIN32: pairs with _aligned_malloc in alloc()
#else
    free(buffer);
#endif
  }
}"""

SMB_ALLOC_OLD = """  if (total_size > size) {
    if (buffer) {
      free(buffer);
    }
    void* newbuf = nullptr;
    int rc = posix_memalign(&newbuf, 64, total_size);
    if (rc != 0 || !newbuf) {"""

SMB_ALLOC_NEW = """  if (total_size > size) {
    if (buffer) {
#ifdef _WIN32
      _aligned_free(buffer);  // KT-WIN32: pairs with _aligned_malloc below
#else
      free(buffer);
#endif
    }
    void* newbuf = nullptr;
#ifdef _WIN32
    // KT-WIN32 mend: MSVC has no posix_memalign; _aligned_malloc is the
    // equivalent, and its memory must be released with _aligned_free.
    newbuf = _aligned_malloc(total_size, 64);
    int rc = newbuf ? 0 : ENOMEM;
#else
    int rc = posix_memalign(&newbuf, 64, total_size);
#endif
    if (rc != 0 || !newbuf) {"""

SETUP_RGLOB_OLD = """        built_candidates = list(build_temp.rglob(f"{ext.name}*.so"))"""

SETUP_RGLOB_NEW = """        built_candidates = list(build_temp.rglob(f"{ext.name}*.so")) + list(
            build_temp.rglob(f"{ext.name}*.pyd")  # KT-WIN32: Windows builds produce .pyd, not .so
        )"""

LOADER_MULTI_OLD = """        pattern = os.path.join(kt_kernel_dir, f"_kt_kernel_ext_{variant}.*.so")
        so_files = glob.glob(pattern)"""

LOADER_MULTI_NEW = """        pattern = os.path.join(kt_kernel_dir, f"_kt_kernel_ext_{variant}.*.so")
        so_files = glob.glob(pattern)
        if not so_files:  # KT-WIN32: Windows builds produce .pyd, not .so
            so_files = glob.glob(os.path.join(kt_kernel_dir, f"_kt_kernel_ext_{variant}.*.pyd"))"""

LOADER_SINGLE_OLD = """            pattern = os.path.join(kt_kernel_dir, "kt_kernel_ext.*.so")
            so_files = glob.glob(pattern)"""

LOADER_SINGLE_NEW = """            pattern = os.path.join(kt_kernel_dir, "kt_kernel_ext.*.so")
            so_files = glob.glob(pattern)
            if not so_files:  # KT-WIN32: Windows builds produce .pyd, not .so
                so_files = glob.glob(os.path.join(kt_kernel_dir, "kt_kernel_ext.*.pyd"))"""


# --- consolidated mend constants (former rounds 2 and 3) ---

CMAKE_NOMINMAX_OLD = """add_compile_definitions(FMT_HEADER_ONLY)"""

CMAKE_NOMINMAX_NEW = """add_compile_definitions(FMT_HEADER_ONLY)
if(WIN32)
    # KT-WIN32 mend (round 2): windows.h (pulled in via hwloc and the Win32
    # headers) defines min/max macros that eat std::min / std::max across
    # the kt-kernel sources (operators/common.hpp, operators/avx2/
    # moe_base.hpp, cpu_backend/worker_pool.cpp, the llamafile operators).
    # NOMINMAX is the standard one-definition cure.
    add_compile_definitions(NOMINMAX)
endif()"""

MOE_HPP_INCLUDES_OLD = """#include <numa.h>
#include <numaif.h>
#include <sys/mman.h>  // madvise / MADV_WILLNEED (warm the aliased GGUF mmap into page cache)
#include <unistd.h>    // sysconf(_SC_PAGESIZE)"""

MOE_HPP_INCLUDES_NEW = """#ifndef _WIN32
// KT-WIN32 mend (round 2): none of these POSIX headers exist under MSVC.
// This header uses no libnuma symbols at all (grep-verified - "numa" here
// is only in local names); its only POSIX calls are sysconf/madvise,
// mended at their use site below.
#include <numa.h>
#include <numaif.h>
#include <sys/mman.h>  // madvise / MADV_WILLNEED (warm the aliased GGUF mmap into page cache)
#include <unistd.h>    // sysconf(_SC_PAGESIZE)
#endif"""

MOE_HPP_WARM_OLD = """      const long pg = sysconf(_SC_PAGESIZE);
      auto warm = [pg](void* p, size_t n) {
        if (!p || !n || pg <= 0) return;
        uintptr_t a = (uintptr_t)p, start = a & ~((uintptr_t)pg - 1);
        madvise((void*)start, n + (a - start), MADV_WILLNEED);  // best-effort readahead
      };"""

MOE_HPP_WARM_NEW = """#ifdef _WIN32
      // KT-WIN32 mend (round 2): no sysconf/madvise under MSVC. The warm
      // step is best-effort readahead only, so on Windows it is a no-op;
      // the first long prefill pays the one-time cold read instead.
      auto warm = [](void* p, size_t n) { (void)p; (void)n; };
#else
      const long pg = sysconf(_SC_PAGESIZE);
      auto warm = [pg](void* p, size_t n) {
        if (!p || !n || pg <= 0) return;
        uintptr_t a = (uintptr_t)p, start = a & ~((uintptr_t)pg - 1);
        madvise((void*)start, n + (a - start), MADV_WILLNEED);  // best-effort readahead
      };
#endif"""

FP8_SHIM_OLD = """#if defined(KTRANSFORMERS_USE_CUDA) || defined(USE_CUDA)
#include <cuda_runtime_api.h>
#define KT_FP8_LAYERWISE_HAS_CUDA 1
#else
#define KT_FP8_LAYERWISE_HAS_CUDA 0
#endif"""

FP8_SHIM_NEW = """#if defined(KTRANSFORMERS_USE_CUDA) || defined(USE_CUDA)
#include <cuda_runtime_api.h>
#define KT_FP8_LAYERWISE_HAS_CUDA 1
#else
#define KT_FP8_LAYERWISE_HAS_CUDA 0
#endif

#ifdef _WIN32
// KT-WIN32 mend (round 2): MSVC has no GCC __atomic builtins. Every
// __atomic use in this file operates on a std::uint64_t cell (AtomicCell
// values and the control header magic), so under _WIN32 the used builtins
// are mapped onto std::atomic_ref<std::uint64_t> (the build is C++20)
// with the GCC memory-order constants translated one to one. __ATOMIC_
// CONSUME is strengthened to acquire, which is always safe. The transport
// class is bound into the Python module by ext_bindings.cpp, so this file
// must compile and link - it cannot simply be excluded.
#define __ATOMIC_RELAXED 0
#define __ATOMIC_CONSUME 1
#define __ATOMIC_ACQUIRE 2
#define __ATOMIC_RELEASE 3
#define __ATOMIC_ACQ_REL 4
#define __ATOMIC_SEQ_CST 5
namespace kt_atomic_win32 {
inline std::memory_order to_order(int order) {
  switch (order) {
    case 0:
      return std::memory_order_relaxed;
    case 2:
      return std::memory_order_acquire;
    case 3:
      return std::memory_order_release;
    case 4:
      return std::memory_order_acq_rel;
    case 5:
      return std::memory_order_seq_cst;
    default:
      return std::memory_order_acquire;  // __ATOMIC_CONSUME (1) and anything unexpected
  }
}
template <typename T>
inline std::atomic_ref<T> ref_of(T* ptr) {
  return std::atomic_ref<T>(*ptr);
}
}  // namespace kt_atomic_win32
#define __atomic_load_n(ptr, order) kt_atomic_win32::ref_of(ptr).load(kt_atomic_win32::to_order(order))
#define __atomic_store_n(ptr, value, order) \\
  kt_atomic_win32::ref_of(ptr).store((value), kt_atomic_win32::to_order(order))
#define __atomic_fetch_add(ptr, value, order) \\
  kt_atomic_win32::ref_of(ptr).fetch_add((value), kt_atomic_win32::to_order(order))
#define __atomic_compare_exchange_n(ptr, expected, desired, weak, success, failure)                \\
  kt_atomic_win32::ref_of(ptr).compare_exchange_strong(*(expected), (desired),                      \\
                                                       kt_atomic_win32::to_order(success),          \\
                                                       kt_atomic_win32::to_order(failure))
#define __atomic_thread_fence(order) std::atomic_thread_fence(kt_atomic_win32::to_order(order))
#endif  // _WIN32"""

MOE_BASE_INCLUDE_OLD = """#include <cstdlib>"""

MOE_BASE_INCLUDE_NEW = """#include <cstdlib>
#ifdef _WIN32
#include <malloc.h>  // KT-WIN32 (round 2): _aligned_malloc / _aligned_free
#endif"""

MOE_BASE_GATE_OLD = """      void* gate_bb_ptr = std::aligned_alloc(
          64, (buffer_b_required_size(config_.intermediate_size, config_.hidden_size) + 63) & ~63ULL);"""

MOE_BASE_GATE_NEW = """#ifdef _WIN32
      // KT-WIN32 mend (round 2): MSVC has no std::aligned_alloc. Note the
      // swapped argument order: _aligned_malloc(size, alignment).
      void* gate_bb_ptr = _aligned_malloc(
          (buffer_b_required_size(config_.intermediate_size, config_.hidden_size) + 63) & ~63ULL, 64);
#else
      void* gate_bb_ptr = std::aligned_alloc(
          64, (buffer_b_required_size(config_.intermediate_size, config_.hidden_size) + 63) & ~63ULL);
#endif"""

MOE_BASE_UP_OLD = """      void* up_bb_ptr = std::aligned_alloc(
          64, (buffer_b_required_size(config_.intermediate_size, config_.hidden_size) + 63) & ~63ULL);"""

MOE_BASE_UP_NEW = """#ifdef _WIN32
      // KT-WIN32 mend (round 2): _aligned_malloc(size, alignment), as above.
      void* up_bb_ptr = _aligned_malloc(
          (buffer_b_required_size(config_.intermediate_size, config_.hidden_size) + 63) & ~63ULL, 64);
#else
      void* up_bb_ptr = std::aligned_alloc(
          64, (buffer_b_required_size(config_.intermediate_size, config_.hidden_size) + 63) & ~63ULL);
#endif"""

MOE_BASE_DOWN_OLD = """      void* down_bb_ptr = std::aligned_alloc(
          64, (buffer_b_required_size(config_.hidden_size, config_.intermediate_size) + 63) & ~63ULL);"""

MOE_BASE_DOWN_NEW = """#ifdef _WIN32
      // KT-WIN32 mend (round 2): _aligned_malloc(size, alignment), as above.
      void* down_bb_ptr = _aligned_malloc(
          (buffer_b_required_size(config_.hidden_size, config_.intermediate_size) + 63) & ~63ULL, 64);
#else
      void* down_bb_ptr = std::aligned_alloc(
          64, (buffer_b_required_size(config_.hidden_size, config_.intermediate_size) + 63) & ~63ULL);
#endif"""

MOE_BASE_FREE_OLD = """    for (void* p : owned_aligned_allocs_) std::free(p);"""

MOE_BASE_FREE_NEW = """#ifdef _WIN32
    for (void* p : owned_aligned_allocs_) _aligned_free(p);  // KT-WIN32 (round 2): pairs with _aligned_malloc
#else
    for (void* p : owned_aligned_allocs_) std::free(p);
#endif"""

# worker_pool.cpp anchors are written against the POST-round-1 text: the
# round-1 wrap guard close line (InNumaPool) and the round-1 replacement
# block (NumaJobDistributor) respectively.
WPOOL_HANDLE1_OLD = """#endif  // !_WIN32 (KT-WIN32: no pthread thread naming under MSVC)
    // Set the thread affinity to the specified NUMA node's CPU"""

WPOOL_HANDLE1_NEW = """#endif  // !_WIN32 (KT-WIN32: no pthread thread naming under MSVC)
#ifdef _WIN32
    // KT-WIN32 mend (round 2): the naming block above is Linux-only, but
    // the hwloc affinity call below still needs a thread handle. MSVC's
    // std::thread::native_handle() returns the HANDLE that hwloc's
    // Windows API expects, so declare it here and affinity works as-is.
    auto native_handle = workers_[i].native_handle();
#endif
    // Set the thread affinity to the specified NUMA node's CPU"""

WPOOL_HANDLE2_OLD = """#ifndef _WIN32
    pthread_t native_handle = workers[i].native_handle();
    pthread_setname_np(native_handle, thread_name.c_str());
#endif
    // Set the thread affinity to the specified NUMA node's CPU (0)"""

WPOOL_HANDLE2_NEW = """#ifndef _WIN32
    pthread_t native_handle = workers[i].native_handle();
    pthread_setname_np(native_handle, thread_name.c_str());
#endif
#ifdef _WIN32
    // KT-WIN32 mend (round 2): the naming lines above are Linux-only, but
    // the hwloc affinity calls below still need a thread handle - declare
    // the HANDLE here exactly as in InNumaPool above.
    auto native_handle = workers[i].native_handle();
#endif
    // Set the thread affinity to the specified NUMA node's CPU (0)"""

WPOOL_H_COMPAT_OLD = """#include <hwloc.h>
#ifndef _WIN32
#include <numa.h>
#endif"""

WPOOL_H_COMPAT_NEW = """#include <hwloc.h>
#ifndef _WIN32
#include <numa.h>
#endif
#ifdef _WIN32
// KT-WIN32 mend (round 3): the guarded <numa.h> above is also where the
// AVX2 operator headers (operators/avx2/*-moe.hpp, reached via
// moe_base.hpp -> this header) get numa_node_of_cpu() and sched_getcpu()
// on Linux. Both are absent under MSVC and both appear in those headers'
// constructor printf logging (numa_node_of_cpu(sched_getcpu())). The
// port treats the desk machine as a single NUMA node, so the node of any
// cpu is 0; sched_getcpu() itself maps to GetCurrentProcessorNumber(),
// the true Windows equivalent. The function is declared here by hand so
// <windows.h> stays out of this widely-included header.
extern "C" __declspec(dllimport) unsigned long __stdcall GetCurrentProcessorNumber(void);
static inline int sched_getcpu() { return (int)GetCurrentProcessorNumber(); }
static inline int numa_node_of_cpu(int cpu) {
  (void)cpu;
  return 0;
}
#endif"""

MXFP4_INCLUDE_OLD = """#include <cstdlib>"""

MXFP4_INCLUDE_NEW = """#include <cstdlib>
#ifdef _WIN32
#include <malloc.h>  // KT-WIN32 (round 3): _aligned_malloc / _aligned_free
#endif"""

MXFP4_INLINE_OLD = """  __attribute__((always_inline)) static inline __m256 fp4x8_to_fp32(const uint8_t* packed, __m128i lut_lo,
                                                                    __m128i lut_hi) {"""

MXFP4_INLINE_NEW = """#ifdef _WIN32
  // KT-WIN32 mend (round 3): __attribute__((always_inline)) does not
  // exist under MSVC; __forceinline is the equivalent spelling.
  static __forceinline __m256 fp4x8_to_fp32(const uint8_t* packed, __m128i lut_lo, __m128i lut_hi) {
#else
  __attribute__((always_inline)) static inline __m256 fp4x8_to_fp32(const uint8_t* packed, __m128i lut_lo,
                                                                    __m128i lut_hi) {
#endif"""

MXFP4_ALLOC_GATE_UP_OLD = """        uint8_t* gate_buf = (uint8_t*)std::aligned_alloc(64, gate_up_alloc);
        uint8_t* up_buf = (uint8_t*)std::aligned_alloc(64, gate_up_alloc);"""

MXFP4_ALLOC_GATE_UP_NEW = """#ifdef _WIN32
        // KT-WIN32 mend (round 3): MSVC has no std::aligned_alloc. Note
        // the swapped argument order: _aligned_malloc(size, alignment).
        // gate_up_alloc was rounded up to a multiple of 64 just above,
        // which _aligned_malloc requires of the size.
        uint8_t* gate_buf = (uint8_t*)_aligned_malloc(gate_up_alloc, 64);
        uint8_t* up_buf = (uint8_t*)_aligned_malloc(gate_up_alloc, 64);
#else
        uint8_t* gate_buf = (uint8_t*)std::aligned_alloc(64, gate_up_alloc);
        uint8_t* up_buf = (uint8_t*)std::aligned_alloc(64, gate_up_alloc);
#endif"""

MXFP4_ALLOC_DOWN_OLD = """        uint8_t* down_buf = (uint8_t*)std::aligned_alloc(64, alloc_size);"""

MXFP4_ALLOC_DOWN_NEW = """#ifdef _WIN32
        // KT-WIN32 mend (round 3): _aligned_malloc(size, alignment), as
        // above; alloc_size was likewise rounded up to a multiple of 64.
        uint8_t* down_buf = (uint8_t*)_aligned_malloc(alloc_size, 64);
#else
        uint8_t* down_buf = (uint8_t*)std::aligned_alloc(64, alloc_size);
#endif"""

MXFP4_FREE_OLD = """  ~TP_MOE() {
    for (void* p : tp_owned_down_bufs_)
      if (p) std::free(p);
    for (void* p : tp_owned_gate_bufs_)
      if (p) std::free(p);
    for (void* p : tp_owned_up_bufs_)
      if (p) std::free(p);
  }"""

MXFP4_FREE_NEW = """  ~TP_MOE() {
#ifdef _WIN32
    // KT-WIN32 mend (round 3): these buffers come from _aligned_malloc
    // (see load_weights below), so they must be released with
    // _aligned_free, not std::free.
    for (void* p : tp_owned_down_bufs_)
      if (p) _aligned_free(p);
    for (void* p : tp_owned_gate_bufs_)
      if (p) _aligned_free(p);
    for (void* p : tp_owned_up_bufs_)
      if (p) _aligned_free(p);
#else
    for (void* p : tp_owned_down_bufs_)
      if (p) std::free(p);
    for (void* p : tp_owned_gate_bufs_)
      if (p) std::free(p);
    for (void* p : tp_owned_up_bufs_)
      if (p) std::free(p);
#endif
  }"""

SFT_TP_INCLUDE_OLD = """#include <cstdlib>"""

SFT_TP_INCLUDE_NEW = """#include <cstdlib>
#ifdef _WIN32
#include <malloc.h>  // KT-WIN32 (round 3): _aligned_malloc / _aligned_free
#endif"""

SFT_TP_ACQUIRE_OLD = """    if (ptr) {
      free(ptr);
      ptr = nullptr;
      cur_bytes = 0;
    }
    void* new_ptr = nullptr;
    int rc = posix_memalign(&new_ptr, align, required);"""

SFT_TP_ACQUIRE_NEW = """    if (ptr) {
#ifdef _WIN32
      _aligned_free(ptr);  // KT-WIN32 (round 3): pairs with _aligned_malloc below
#else
      free(ptr);
#endif
      ptr = nullptr;
      cur_bytes = 0;
    }
    void* new_ptr = nullptr;
#ifdef _WIN32
    // KT-WIN32 mend (round 3): MSVC has no posix_memalign; _aligned_malloc
    // is the equivalent. `required` was rounded up to a multiple of
    // `align` at the top of this function, as _aligned_malloc requires.
    new_ptr = _aligned_malloc(required, align);
    int rc = new_ptr ? 0 : ENOMEM;
#else
    int rc = posix_memalign(&new_ptr, align, required);
#endif"""

SFT_TP_DTOR_OLD = """      if (p.work) {
        free(p.work);
        p.work = nullptr;
      }"""

SFT_TP_DTOR_NEW = """      if (p.work) {
#ifdef _WIN32
        _aligned_free(p.work);  // KT-WIN32 (round 3): p.work comes from acquire() above
#else
        free(p.work);
#endif
        p.work = nullptr;
      }"""

SFT_TP_SAVE_OLD = "      tps[i]->save_backward_weights(prefix);"

SFT_TP_SAVE_NEW = "      tps[i]->save_backward_weights(prefix.string());"

SETUP_LIFT_OLD = """        # On some systems LTO + CMake + pybind may place the built .so inside build tree; move if needed
        built_candidates = list(build_temp.rglob(f"{ext.name}*.so")) + list(
            build_temp.rglob(f"{ext.name}*.pyd")  # KT-WIN32: Windows builds produce .pyd, not .so
        )
        for cand in built_candidates:
            if cand.parent != extdir:
                target = extdir / cand.name
                target.parent.mkdir(parents=True, exist_ok=True)
                # Overwrite stale
                if not target.exists() or target.stat().st_mtime < cand.stat().st_mtime:
                    print(f"-- Copying {cand} -> {target}")
                    target.write_bytes(cand.read_bytes())"""

SETUP_LIFT_NEW = """        # On some systems LTO + CMake + pybind may place the built .so inside build tree; move if needed
        built_candidates = list(build_temp.rglob(f"{ext.name}*.so")) + list(
            build_temp.rglob(f"{ext.name}*.pyd")  # KT-WIN32: Windows builds produce .pyd, not .so
        )
        for cand in built_candidates:
            if cand.parent != extdir:
                target = extdir / cand.name
                target.parent.mkdir(parents=True, exist_ok=True)
                # Overwrite stale
                if not target.exists() or target.stat().st_mtime < cand.stat().st_mtime:
                    print(f"-- Copying {cand} -> {target}")
                    target.write_bytes(cand.read_bytes())
        # KT-WIN32: lift the .pyd out of the config subfolder - the MSVC
        # multi-config generator appends the config name (Release) under
        # the output dir, stranding the built .pyd one level below the
        # package dir where the loader looks.
        for cand in list(extdir.rglob(f"{ext.name.split('.')[-1]}.*.pyd")):
            if cand.parent != extdir:
                target = extdir / cand.name
                if not target.exists() or target.stat().st_mtime < cand.stat().st_mtime:
                    print(f"-- Copying {cand} -> {target}")
                    target.write_bytes(cand.read_bytes())"""

MENDS = [
    # (a) CMakeLists: libnuma FATAL_ERROR -> non-fatal on WIN32
    dict(id="cmake-numa", file="CMakeLists.txt", kind="replace",
         anchor=CMAKE_NUMA_OLD, replacement=CMAKE_NUMA_NEW,
         applied_probe="KT-WIN32: no NUMA library on Windows"),
    # (b) CMakeLists: hwloc via HWLOC_ROOT on WIN32, PkgConfig::HWLOC target
    dict(id="cmake-hwloc", file="CMakeLists.txt", kind="replace",
         anchor=CMAKE_HWLOC_OLD, replacement=CMAKE_HWLOC_NEW,
         applied_probe="KT-WIN32: using hwloc from"),
    # (c) ext_bindings.cpp: POSIX-only includes guarded
    dict(id="ext-bindings-includes", file="ext_bindings.cpp", kind="replace",
         anchor=EXT_BINDINGS_OLD, replacement=EXT_BINDINGS_NEW,
         applied_probe="#ifndef _WIN32\n#include <sys/wait.h>"),
    # (d) task_queue.cpp: pthread.h (and sched.h, equally absent under MSVC)
    dict(id="task-queue-includes", file="cpu_backend/task_queue.cpp", kind="replace",
         anchor=TASK_QUEUE_OLD, replacement=TASK_QUEUE_NEW,
         applied_probe="#ifndef _WIN32\n#include <pthread.h>"),
    # (e1) worker_pool.h: numa.h include guarded
    dict(id="worker-pool-h-include", file="cpu_backend/worker_pool.h", kind="replace",
         anchor=WPOOL_H_INCLUDE_OLD, replacement=WPOOL_H_INCLUDE_NEW,
         applied_probe="#ifndef _WIN32\n#include <numa.h>\n#endif"),
    # (e2) worker_pool.h: set_to_numa() libnuma body guarded out on _WIN32
    dict(id="worker-pool-h-set-to-numa", file="cpu_backend/worker_pool.h", kind="replace",
         anchor=WPOOL_H_SET_TO_NUMA_OLD, replacement=WPOOL_H_SET_TO_NUMA_NEW,
         applied_probe="KT-WIN32 mend: no libnuma on Windows"),
    # (e3) worker_pool.cpp: numa includes guarded + single-node shims
    dict(id="worker-pool-cpp-includes", file="cpu_backend/worker_pool.cpp", kind="replace",
         anchor=WPOOL_CPP_INCLUDE_OLD, replacement=WPOOL_CPP_INCLUDE_NEW,
         applied_probe="KT-WIN32 mend: libnuma does not exist on Windows"),
    # (e4) worker_pool.cpp: pthread thread-naming block #1 (InNumaPool ctor) -
    # wrap the range from the pthread_t declaration up to (not including) the
    # thread-affinity comment that follows the getname check.
    dict(id="worker-pool-cpp-pthread-1", file="cpu_backend/worker_pool.cpp", kind="wrap",
         start_line="    pthread_t native_handle = workers_[i].native_handle();",
         before_line="    // Set the thread affinity to the specified NUMA node's CPU",
         guard_open="#ifndef _WIN32",
         guard_close="#endif  // !_WIN32 (KT-WIN32: no pthread thread naming under MSVC)",
         applied_probe="#endif  // !_WIN32 (KT-WIN32: no pthread thread naming under MSVC)"),
    # (e5) worker_pool.cpp: pthread thread-naming statement #2 (NumaJobDistributor)
    dict(id="worker-pool-cpp-pthread-2", file="cpu_backend/worker_pool.cpp", kind="replace",
         anchor=WPOOL_CPP_PTHREAD2_OLD, replacement=WPOOL_CPP_PTHREAD2_NEW,
         applied_probe="#ifndef _WIN32\n    pthread_t native_handle = workers[i].native_handle();"),
    # (f1) shared_mem_buffer.cpp: numa.h guarded + node shim + <malloc.h>
    dict(id="shared-mem-include", file="cpu_backend/shared_mem_buffer.cpp", kind="replace",
         anchor=SMB_INCLUDE_OLD, replacement=SMB_INCLUDE_NEW,
         applied_probe="KT-WIN32 mend: no libnuma on Windows; single NUMA node"),
    # (f2) shared_mem_buffer.cpp: destructor free -> _aligned_free on _WIN32
    dict(id="shared-mem-dtor-free", file="cpu_backend/shared_mem_buffer.cpp", kind="replace",
         anchor=SMB_DTOR_OLD, replacement=SMB_DTOR_NEW,
         applied_probe="_aligned_free(buffer);  // KT-WIN32: pairs with _aligned_malloc in alloc()"),
    # (f3) shared_mem_buffer.cpp: realloc free + posix_memalign -> _aligned_malloc
    dict(id="shared-mem-alloc", file="cpu_backend/shared_mem_buffer.cpp", kind="replace",
         anchor=SMB_ALLOC_OLD, replacement=SMB_ALLOC_NEW,
         applied_probe="newbuf = _aligned_malloc(total_size, 64);"),
    # (g1) setup.py: post-build copy step learns .pyd
    dict(id="setup-py-rglob-pyd", file="setup.py", kind="replace",
         anchor=SETUP_RGLOB_OLD, replacement=SETUP_RGLOB_NEW,
         applied_probe='build_temp.rglob(f"{ext.name}*.pyd")'),
    # (g2) _cpu_detect.py loader: multi-variant glob learns .pyd
    dict(id="loader-multi-pyd", file="python/_cpu_detect.py", kind="replace",
         anchor=LOADER_MULTI_OLD, replacement=LOADER_MULTI_NEW,
         applied_probe='_kt_kernel_ext_{variant}.*.pyd'),
    # (g3) _cpu_detect.py loader: single-variant glob learns .pyd
    dict(id="loader-single-pyd", file="python/_cpu_detect.py", kind="replace",
         anchor=LOADER_SINGLE_OLD, replacement=LOADER_SINGLE_NEW,
         applied_probe='"kt_kernel_ext.*.pyd"'),

    # --- consolidated mends (former round 2) ---
    # (1) CMakeLists: NOMINMAX on WIN32 - the min/max macro cure for
    # common.hpp:339, linear.cpp:86, mlp.cpp:169, avx2_bf16_gemm.hpp:37/58,
    # moe_base.hpp:569-577, worker_pool.cpp:47/184 (all std::min/std::max).
    dict(kind="replace", id="cmake-nominmax", file="CMakeLists.txt",
         anchor=CMAKE_NOMINMAX_OLD, replacement=CMAKE_NOMINMAX_NEW,
         applied_probe="add_compile_definitions(NOMINMAX)"),
    # (2a) moe.hpp: POSIX includes guarded (no libnuma symbols used here)
    dict(kind="replace", id="moe-hpp-posix-includes", file="operators/llamafile/moe.hpp",
         anchor=MOE_HPP_INCLUDES_OLD, replacement=MOE_HPP_INCLUDES_NEW,
         applied_probe="KT-WIN32 mend (round 2): none of these POSIX headers exist under MSVC"),
    # (2b) moe.hpp: sysconf/madvise warm step is a no-op on _WIN32
    dict(kind="replace", id="moe-hpp-warm-noop", file="operators/llamafile/moe.hpp",
         anchor=MOE_HPP_WARM_OLD, replacement=MOE_HPP_WARM_NEW,
         applied_probe="KT-WIN32 mend (round 2): no sysconf/madvise under MSVC"),
    # (3) fp8_layerwise_transport.cpp: __atomic builtins shimmed via
    # std::atomic_ref (the class is Python-bound; exclusion would not link)
    dict(kind="replace", id="fp8-atomic-shim", file="fp8_layerwise_transport.cpp",
         anchor=FP8_SHIM_OLD, replacement=FP8_SHIM_NEW,
         applied_probe="namespace kt_atomic_win32"),
    # (4a) moe_base.hpp: <malloc.h> for the _aligned pair
    dict(kind="replace", id="moe-base-include-malloc", file="operators/avx2/moe_base.hpp",
         anchor=MOE_BASE_INCLUDE_OLD, replacement=MOE_BASE_INCLUDE_NEW,
         applied_probe="KT-WIN32 (round 2): _aligned_malloc / _aligned_free"),
    # (4b-d) moe_base.hpp: the three std::aligned_alloc sites
    dict(kind="replace", id="moe-base-alloc-gate", file="operators/avx2/moe_base.hpp",
         anchor=MOE_BASE_GATE_OLD, replacement=MOE_BASE_GATE_NEW,
         applied_probe="void* gate_bb_ptr = _aligned_malloc("),
    dict(kind="replace", id="moe-base-alloc-up", file="operators/avx2/moe_base.hpp",
         anchor=MOE_BASE_UP_OLD, replacement=MOE_BASE_UP_NEW,
         applied_probe="void* up_bb_ptr = _aligned_malloc("),
    dict(kind="replace", id="moe-base-alloc-down", file="operators/avx2/moe_base.hpp",
         anchor=MOE_BASE_DOWN_OLD, replacement=MOE_BASE_DOWN_NEW,
         applied_probe="void* down_bb_ptr = _aligned_malloc("),
    # (4e) moe_base.hpp: destructor free pairs with _aligned_malloc
    dict(kind="replace", id="moe-base-free", file="operators/avx2/moe_base.hpp",
         anchor=MOE_BASE_FREE_OLD, replacement=MOE_BASE_FREE_NEW,
         applied_probe="_aligned_free(p);  // KT-WIN32 (round 2): pairs with _aligned_malloc"),
    # (5a) worker_pool.cpp (post-round-1): declare the HANDLE the hwloc
    # affinity call in InNumaPool consumes
    dict(kind="replace", id="worker-pool-handle-1", file="cpu_backend/worker_pool.cpp",
         anchor=WPOOL_HANDLE1_OLD, replacement=WPOOL_HANDLE1_NEW,
         applied_probe="KT-WIN32 mend (round 2): the naming block above is Linux-only"),
    # (5b) worker_pool.cpp (post-round-1): same for NumaJobDistributor,
    # whose two hwloc cpubind calls consume the handle
    dict(kind="replace", id="worker-pool-handle-2", file="cpu_backend/worker_pool.cpp",
         anchor=WPOOL_HANDLE2_OLD, replacement=WPOOL_HANDLE2_NEW,
         applied_probe="KT-WIN32 mend (round 2): the naming lines above are Linux-only"),
    # --- consolidated mends (former round 3) ---
    # (1) worker_pool.h (post-round-1): sched_getcpu / numa_node_of_cpu
    # compat for the nine AVX2 operator headers' constructor logging -
    # bf16-moe.hpp:43, fp8-moe.hpp:250, gptq_int4-moe.hpp:231,
    # gptq_int4_avxvnni-moe.hpp:280, gptq_int4_avxvnni_packed-moe.hpp:524,
    # mxfp4-moe.hpp:715, mxfp8-moe.hpp:335, rawint4-moe.hpp:255,
    # rawint4_avxvnni-moe.hpp:287. All nine include moe_base.hpp, which
    # includes this header, so one definition here covers every site.
    dict(kind="replace", id="wpool-h-sched-compat", file="cpu_backend/worker_pool.h",
         anchor=WPOOL_H_COMPAT_OLD, replacement=WPOOL_H_COMPAT_NEW,
         applied_probe="KT-WIN32 mend (round 3): the guarded <numa.h> above is also where the"),
    # (2a) mxfp4-moe.hpp: <malloc.h> for the _aligned pair
    dict(kind="replace", id="mxfp4-include-malloc", file="operators/avx2/mxfp4-moe.hpp",
         anchor=MXFP4_INCLUDE_OLD, replacement=MXFP4_INCLUDE_NEW,
         applied_probe="KT-WIN32 (round 3): _aligned_malloc / _aligned_free"),
    # (2b) mxfp4-moe.hpp:67: __attribute__((always_inline)) -> __forceinline
    dict(kind="replace", id="mxfp4-forceinline", file="operators/avx2/mxfp4-moe.hpp",
         anchor=MXFP4_INLINE_OLD, replacement=MXFP4_INLINE_NEW,
         applied_probe="KT-WIN32 mend (round 3): __attribute__((always_inline)) does not"),
    # (2c) mxfp4-moe.hpp:1028-1029: gate/up std::aligned_alloc sites
    dict(kind="replace", id="mxfp4-alloc-gate-up", file="operators/avx2/mxfp4-moe.hpp",
         anchor=MXFP4_ALLOC_GATE_UP_OLD, replacement=MXFP4_ALLOC_GATE_UP_NEW,
         applied_probe="uint8_t* gate_buf = (uint8_t*)_aligned_malloc(gate_up_alloc, 64);"),
    # (2d) mxfp4-moe.hpp:1036: down std::aligned_alloc site
    dict(kind="replace", id="mxfp4-alloc-down", file="operators/avx2/mxfp4-moe.hpp",
         anchor=MXFP4_ALLOC_DOWN_OLD, replacement=MXFP4_ALLOC_DOWN_NEW,
         applied_probe="uint8_t* down_buf = (uint8_t*)_aligned_malloc(alloc_size, 64);"),
    # (2e) mxfp4-moe.hpp:989-996: destructor frees pair with _aligned_malloc
    dict(kind="replace", id="mxfp4-free", file="operators/avx2/mxfp4-moe.hpp",
         anchor=MXFP4_FREE_OLD, replacement=MXFP4_FREE_NEW,
         applied_probe="KT-WIN32 mend (round 3): these buffers come from _aligned_malloc"),
    # (3a) moe-sft-tp.hpp: <malloc.h> for the _aligned pair
    dict(kind="replace", id="sft-tp-include-malloc", file="operators/moe-sft-tp.hpp",
         anchor=SFT_TP_INCLUDE_OLD, replacement=SFT_TP_INCLUDE_NEW,
         applied_probe="KT-WIN32 (round 3): _aligned_malloc / _aligned_free"),
    # (3b) moe-sft-tp.hpp: acquire() - realloc free + posix_memalign:124
    dict(kind="replace", id="sft-tp-acquire", file="operators/moe-sft-tp.hpp",
         anchor=SFT_TP_ACQUIRE_OLD, replacement=SFT_TP_ACQUIRE_NEW,
         applied_probe="new_ptr = _aligned_malloc(required, align);"),
    # (3c) moe-sft-tp.hpp: destructor free of the acquire()d work buffer
    dict(kind="replace", id="sft-tp-dtor-free", file="operators/moe-sft-tp.hpp",
         anchor=SFT_TP_DTOR_OLD, replacement=SFT_TP_DTOR_NEW,
         applied_probe="_aligned_free(p.work);  // KT-WIN32 (round 3): p.work comes from acquire() above"),
    # (36) moe-sft-tp.hpp: filesystem::path does not implicitly convert to
    # const std::string& under MSVC (C2664 at the desk, build round 3) -
    # pass prefix.string(), the same text the Linux implicit conversion made.
    dict(id="sft-tp-save-path-string", file="operators/moe-sft-tp.hpp", kind="replace",
         anchor=SFT_TP_SAVE_OLD, replacement=SFT_TP_SAVE_NEW,
         applied_probe="save_backward_weights(prefix.string())"),
    # (37) setup.py: after the build, lift the .pyd out of the MSVC config
    # subfolder (extdir/Release) into the package dir itself - the desk
    # build stranded kt_kernel_ext.cp312-win_amd64.pyd one level down,
    # where the loader's top-level glob never looks.
    dict(id="setup-extdir-lift", file="setup.py", kind="replace",
         anchor=SETUP_LIFT_OLD, replacement=SETUP_LIFT_NEW,
         applied_probe="KT-WIN32: lift the .pyd out of the config subfolder"),
]


def read_source(path: Path):
    """Read a source file, returning (text_with_LF, newline_to_restore)."""
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    if "\r\n" in text:
        return text.replace("\r\n", "\n"), "\r\n"
    return text, "\n"


def write_source(path: Path, text_lf: str, newline: str):
    if newline == "\r\n":
        text_lf = text_lf.replace("\n", "\r\n")
    path.write_bytes(text_lf.encode("utf-8"))


def check_replace_mend(text: str, mend: dict):
    """Return 'applied', 'ready', or an error string."""
    if mend["applied_probe"] in text:
        return "applied"
    count = text.count(mend["anchor"])
    if count == 0:
        return "ANCHOR NOT FOUND"
    if count > 1:
        return f"ANCHOR FOUND {count} TIMES (expected exactly 1)"
    return "ready"


def check_wrap_mend(text: str, mend: dict):
    if mend["applied_probe"] in text:
        return "applied"
    lines = text.split("\n")
    starts = [i for i, ln in enumerate(lines) if ln == mend["start_line"]]
    befores = [i for i, ln in enumerate(lines) if ln == mend["before_line"]]
    if len(starts) == 0:
        return "WRAP START LINE NOT FOUND"
    if len(starts) > 1:
        return f"WRAP START LINE FOUND {len(starts)} TIMES (expected exactly 1)"
    if len(befores) == 0:
        return "WRAP END MARKER LINE NOT FOUND"
    if len(befores) > 1:
        return f"WRAP END MARKER LINE FOUND {len(befores)} TIMES (expected exactly 1)"
    if befores[0] <= starts[0]:
        return "WRAP END MARKER IS NOT AFTER THE START LINE"
    return "ready"


def apply_wrap_mend(text: str, mend: dict) -> str:
    lines = text.split("\n")
    start = next(i for i, ln in enumerate(lines) if ln == mend["start_line"])
    before = next(i for i, ln in enumerate(lines) if ln == mend["before_line"])
    lines.insert(before, mend["guard_close"])
    lines.insert(start, mend["guard_open"])
    return "\n".join(lines)


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(DEFAULT_ROOT)
    kk = root / "kt-kernel"
    if not kk.is_dir():
        print(f"FAIL: kt-kernel directory not found under checkout: {root}")
        return 2

    # Group mends by file, preserving order.
    by_file = {}
    for mend in MENDS:
        by_file.setdefault(mend["file"], []).append(mend)

    landed, skipped = [], []
    for rel, file_mends in by_file.items():
        path = kk / rel
        if not path.is_file():
            print(f"FAIL [{rel}]: file not found in checkout - no mends applied to it")
            print(f"  mends landed so far: {', '.join(landed) if landed else '(none)'}")
            return 2
        text, newline = read_source(path)

        # Pass 1: verify every mend for this file before touching it.
        states = {}
        for mend in file_mends:
            state = (check_replace_mend(text, mend) if mend["kind"] == "replace"
                     else check_wrap_mend(text, mend))
            states[mend["id"]] = state
            if state not in ("applied", "ready"):
                print(f"FAIL [{rel}] mend '{mend['id']}': {state}")
                print(f"  file left UNPATCHED. Mends landed in earlier files: "
                      f"{', '.join(landed) if landed else '(none)'}")
                return 2

        # Pass 2: back up once, then apply the ready mends.
        todo = [m for m in file_mends if states[m["id"]] == "ready"]
        if todo:
            backup = path.with_name(path.name + BACKUP_SUFFIX)
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
                print(f"BACKUP [{rel}] -> {backup.name}")
            for mend in todo:
                if mend["kind"] == "replace":
                    text = text.replace(mend["anchor"], mend["replacement"], 1)
                else:
                    text = apply_wrap_mend(text, mend)
                landed.append(mend["id"])
                print(f"APPLIED [{rel}] {mend['id']}")
            write_source(path, text, newline)
        for mend in file_mends:
            if states[mend["id"]] == "applied":
                skipped.append(mend["id"])
                print(f"SKIP [{rel}] {mend['id']} (already applied)")

    print(f"DONE: {len(landed)} mend(s) applied, {len(skipped)} already present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
