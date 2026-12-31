# GPU software-correctness (item 21)

Correctness and API only. **No speed, occupancy, transfer, vendor, or
CUDA claim is made anywhere in this work.** Everything executed ran on
a software renderer (Mesa lavapipe, device name
`llvmpipe (LLVM 20.1.2, 256 bits)`, type CPU). Software-renderer
correctness says nothing about hardware GPU behaviour.

## What exists

- `tools/gpu_spirv.py` (+ `tools/gpu_spirv_front.py`): translates a
  documented restricted Nox kernel subset to SPIR-V 1.3 for the
  Vulkan 1.1 environment. No syntax was added to the Nox language;
  the subset is a source convention (directive comments such as
  `// gpu-kernel workgroup=64`, `buffer<float|int|uint>` parameters)
  consumed only by this tool. API: `compile_kernel(source) -> bytes`,
  `compile_shader(source, kind)` for `vertex`/`fragment`,
  `GpuKernelError` with located messages, CLI
  `python3 tools/gpu_spirv.py INPUT.nx -o OUT.spv [--kind ...]`.
  Storage buffers are descriptor set 0, binding = parameter ordinal;
  scalar parameters are push constants. `barrier()` lowers to
  `OpControlBarrier` (workgroup scope) and is rejected in shaders and
  inside conditionals. Anything outside the subset (recursion,
  strings, classes, textures, atomics, subgroups, helper functions,
  implicit conversions, …) is rejected, never silently miscompiled.
- `examples/gpu/*.nx`: saxpy, vector_add_int, scale, reduction
  (shared memory + barrier), stencil1d (shared halo), mandelbrot,
  fullscreen_vertex, gradient_fragment. Each header documents
  bindings, push-constant offsets, dispatch, and the CPU reference.
- `tools/gpu_vk_compute.c`: minimal Vulkan compute runner (storage
  buffers, push constants, prints the device name/type and the
  software label, nonzero exit on any error, no timing).
- `tools/gpu_vk_graphics.c`: offscreen Vulkan graphics runner
  (vertex+fragment, RGBA8 image to raw file; no window/swapchain).

## Validation and execution (measured)

- Official validator: `spirv-val --target-env vulkan1.1` from
  spirv-tools `2025.1~rc1-1~ubuntu0.24.04.2`, provisioned user-local
  (`apt-get download` + `dpkg-deb -x`, no sudo) under
  `~/workspace/toolchains/spirv-tools/`. All corpus and inline modules
  pass (15/15 in `tests/item21_spirv_gen.py`, 9/9 graphics modules).
- Execution: Mesa lavapipe from mesa-vulkan-drivers
  `25.2.8-0ubuntu0.24.04.5`, user-local under
  `~/workspace/toolchains/mesa-vulkan/`, ICD pinned via
  `VK_ICD_FILENAMES`. SwiftShader and pocl were not needed; lavapipe
  was obtainable and is the renderer used, labelled exactly.
- Compute differential vs CPU scalar: vector_add_int exact
  1024/1024 and tail 257/257; saxpy 1000/1000 within abs tol 1e-4
  (max err 0); scale max err 0 (tol 1e-6); reduction (barrier+shared)
  max err 1.19e-6 (tol 1e-3); stencil1d max err 2.38e-7 (tol 1e-6);
  mandelbrot 3069/3072 exact vs strict-f32 CPU reference, 3 boundary
  pixels differ (max iter diff 9; f32 contraction on the software
  renderer vs strict f32 reference, labelled tolerance).
- Graphics: fullscreen-triangle gradient and checker scenes at
  64×64, pixel-diff exact vs CPU reference (max diff 0, 4096/4096
  pixels), including the corpus vertex/fragment pair and a
  push-constant fragment.
- Negative controls: 22 invalid-kernel rejections in the generator
  suite; corrupted/truncated/wrong-entry `.spv` rejected by both
  spirv-val and the runners.

Suites: `tests/item21_spirv_gen.py` (173 pass),
`tests/item21_compute.py` (38 pass), `tests/item21_graphics.py`
(40 pass), `tests/item21_integration.py` (13 pass). Execution suites
skip, labelled, when the user-local toolchains are absent.

## Labelled divergences and remainders

Wrapping overflow; SPIR-V division/remainder semantics; division by
zero is undefined (no trap, unlike CPU Nox); no short-circuit
`&&`/`||`; no bounds checks; 1-D dispatch; workgroup-scope barrier
only. No textures, atomics, subgroups, vertex attributes/buffers,
depth/MSAA/blending, window/swapchain/presentation, WGSL/MSL/HLSL
emission, or WebGPU host API. Native compiler, frontend, std, and
hello/native paths are unchanged.
