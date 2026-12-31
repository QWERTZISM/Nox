# Nui GPU renderer

## The problem

Painting is pure Nox into an ARGB framebuffer; presenting
that framebuffer through X11 run-length rectangles costs CPU
on every frame and cannot use the display hardware.

## Why this feature exists

Since 0.106 `std/nui/gpu.nx` presents the framebuffer as an
OpenGL textured quad via GLX: FBConfig selection, direct
context, texture upload of the ARGB pixels (BGRA byte order
matches the framebuffer layout), fixed-function quad,
swap, and readback for verification. It is an opt-in import
(`import "std/nui/gpu.nx";`, link `-lGL`) so programs that
do not want GL do not link it. When no GL context is
available, `nui_gpu_present` falls back to the software X11
presenter and returns false — the app always draws.

Honest labels: under Xvfb the GL path executes on Mesa
llvmpipe (software GL, LLVM 20.1.2 here), not a discrete
GPU; `nui_gpu_renderer()` reports the actual renderer so
apps and tests can tell. Scene build and paint remain pure
Nox CPU work; the GPU accelerates presentation, not layout
or rasterization of widgets. Fixed-function pipeline only:
no shader authoring surface yet.

## What breaks without it

Every frame goes through the CPU presenter: correct, but
presentation cost scales with pixels on the CPU and the
display hardware sits idle. The fallback keeps that path
available everywhere; the GPU path is an accelerator, not a
requirement.

## Example

```Nox
import "std/nui/nui.nx";
let a=Vector<int>();
a.push(-16777216);
a.push(-65536);
let b=a.clone();
print(nui_pixel_diff_count(move a,move b));
let c=Vector<int>();
c.push(-16777215);
let d=Vector<int>();
d.push(-16777216);
print(nui_pixel_diff_max(move c,move d));
```

This prints 0 then 1. The full GPU flow (window, context,
present, readback) needs `-lX11 -lGL` at link time, so it
lives in the gate (`tests/nui_os.py`) rather than a handbook
example the driver links alone: under Xvfb it prints the
renderer string, frame microseconds, and diff count / max
channel difference both 0 — readback pixel-identical to the
software framebuffer.

## Exercise

Present 60 frames and average `nui_gpu_last_frame_us()`;
compare with the software gallery frame time printed by
`tests/nui.py`. Note which parts each number includes.

## Common mistake

Importing the facade and expecting GPU present: `gpu.nx` is
opt-in because it adds a `-lGL` link dependency. Import it
explicitly and link GL, or stay on the software presenter.
