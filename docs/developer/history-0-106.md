# 0.106 — Nui GPU renderer

GLX/OpenGL presentation of the pure-Nox framebuffer as a
textured quad (std/nui/gpu.nx, opt-in, -lGL), software
fallback, readback pixel-diff. Executed under Xvfb on Mesa
llvmpipe (LLVM 20.1.2), GLX 1.4; readback pixel-identical
(diff 0, max channel diff 0); frame upload+draw+finish
measured in gates. Fixed-function only; paint remains CPU.
Gates 12,020 PASS, 3 skipped (real-gRPC interop, live MySQL x2; LLVM 19.1.1); selfhost byte-identical; parity vs 0.105 and upgrade+recovery from 0.105 verified (see release report).
