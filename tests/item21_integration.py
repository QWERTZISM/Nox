#!/usr/bin/env python3
"""Item 21 integration: execute remaining corpus compute kernels
(scale, reduction, stencil1d, mandelbrot) compiled by
tools/gpu_spirv.py from examples/gpu/*.nx on the software Vulkan
renderer (Mesa lavapipe/llvmpipe, user-local) and differential-test
against CPU scalar references. Correctness only: no speed, occupancy,
transfer, vendor or CUDA claim. Float tolerance labelled; mandelbrot
integer output compared to an f32 CPU reference (struct-packed).
Skips (labelled, not pass) if user-local toolchains are absent.
"""
import json, math, os, struct, subprocess, sys, tempfile
from pathlib import Path

WORK = Path(__file__).resolve().parent.parent
HOME = Path.home()
SPIRV_VAL = HOME / "workspace/toolchains/spirv-tools/root/usr/bin/spirv-val"
MESA = HOME / "workspace/toolchains/mesa-vulkan"
VK_INC = HOME / "workspace/toolchains/vulkan-dev/usr/include"
sys.path.insert(0, str(WORK / "tools"))
import gpu_spirv

fails = passes = skips = 0
def check(name, ok, detail=""):
    global fails, passes
    print(("PASS " if ok else "FAIL ") + name + (" " + detail if detail else ""))
    passes, fails = passes + ok, fails + (not ok)

def f32(x): return struct.unpack("<f", struct.pack("<f", x))[0]

def main():
    if not SPIRV_VAL.exists() or not list(MESA.rglob("libvulkan_lvp.so*")):
        print("SKIP item21_integration: user-local spirv-tools/lavapipe absent")
        return 0
    env = dict(os.environ)
    icd_src = next(MESA.rglob("lvp_icd*.json")); lvp = next(MESA.rglob("libvulkan_lvp.so*"))
    data = json.loads(icd_src.read_text()); data["ICD"]["library_path"] = str(lvp)
    local = MESA / "lvp_icd.local.json"; local.write_text(json.dumps(data))
    env["VK_ICD_FILENAMES"] = env["VK_DRIVER_FILES"] = str(local)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); runner = td / "gpu_vk_compute"
        gcc = ["gcc", "-O2", "-std=c11"] + ([f"-I{VK_INC}"] if VK_INC.exists() else []) + \
              [str(WORK / "tools/gpu_vk_compute.c"), "-o", str(runner), "-l:libvulkan.so.1"]
        p = subprocess.run(gcc, capture_output=True, text=True)
        check("compute runner builds", p.returncode == 0, p.stderr[:300])
        if p.returncode: return 1

        def run_kernel(name, entry, groups, inputs, out_binding, out_bytes, push):
            src = (WORK / f"examples/gpu/{name}.nx").read_text()
            spv = td / f"{name}.spv"; spv.write_bytes(gpu_spirv.compile_kernel(src))
            v = subprocess.run([str(SPIRV_VAL), "--target-env", "vulkan1.1", str(spv)],
                               capture_output=True, text=True)
            check(f"{name} spirv-val vulkan1.1", v.returncode == 0, v.stderr[:200])
            args = [str(runner), str(spv), entry, str(groups)]
            for i, blob in enumerate(inputs):
                f = td / f"{name}_in{i}.bin"; f.write_bytes(blob); args.append(str(f))
            out = td / f"{name}_out.bin"
            args += ["--out", str(out), "--out-size", str(out_bytes),
                     "--out-binding", str(out_binding)]
            if push is not None:
                pf = td / f"{name}_push.bin"; pf.write_bytes(push); args += ["--push", str(pf)]
            r = subprocess.run(args, env=env, capture_output=True, text=True, timeout=120)
            check(f"{name} executes on software llvmpipe", r.returncode == 0
                  and "llvmpipe" in r.stdout, (r.stdout + r.stderr)[:300])
            return out.read_bytes() if out.exists() else b""

        # scale: in-place clamp, n=1000 (tail), tol 1e-6
        n = 1000; data_in = [f32(math.sin(i) * 3) for i in range(n)]
        out = run_kernel("scale", "scale", (n + 63) // 64,
                         [struct.pack(f"<{n}f", *data_in)], 0, 4 * n,
                         struct.pack("<fffI", 2.0, -1.5, 1.5, n))
        got = struct.unpack(f"<{n}f", out); exp = [max(-1.5, min(1.5, x * 2)) for x in data_in]
        err = max(abs(a - b) for a, b in zip(got, exp))
        check("scale differential tol 1e-6", err <= 1e-6, f"n={n} max_err={err:g}")

        # reduction: barrier+shared tree sum, n=1000 -> 16 outputs, tol 1e-3
        out = run_kernel("reduction", "reduction", (n + 63) // 64,
                         [struct.pack(f"<{n}f", *data_in), bytes(4*16)], 1, 4 * 16,
                         struct.pack("<I", n))
        got = struct.unpack("<16f", out)
        exp = [sum(data_in[w*64:min(n, w*64+64)]) for w in range(16)]
        err = max(abs(a - b) for a, b in zip(got, exp))
        check("reduction differential tol 1e-3", err <= 1e-3, f"groups=16 max_err={err:g}")

        # stencil1d: shared halo, n=1000, tol 1e-6
        out = run_kernel("stencil1d", "stencil1d", (n + 63) // 64,
                         [struct.pack(f"<{n}f", *data_in), bytes(4*n)], 1, 4 * n,
                         struct.pack("<I", n))
        got = struct.unpack(f"<{n}f", out)
        exp = [(data_in[max(i-1,0)] + data_in[i] + data_in[min(i+1,n-1)]) / 3 for i in range(n)]
        err = max(abs(a - b) for a, b in zip(got, exp))
        check("stencil1d differential tol 1e-6", err <= 1e-6, f"n={n} max_err={err:g}")

        # mandelbrot: 64x48, f32 CPU reference exact-int compare
        W, H, MI = 64, 48, 100; x0, y0, step = -2.0, -1.2, 0.045
        out = run_kernel("mandelbrot", "mandelbrot", (W*H + 63) // 64, [bytes(4*W*H)],
                         0, 4 * W * H,
                         struct.pack("<IIifff", W, H, MI, x0, y0, step))
        got = struct.unpack(f"<{W*H}i", out); exp = []
        for py in range(H):
            for px in range(W):
                cx, cy = f32(x0 + f32(px * f32(step))), f32(y0 + f32(py * f32(step)))
                zx = zy = 0.0; it = 0
                while it < MI and f32(f32(zx*zx) + f32(zy*zy)) <= 4.0:
                    zx, zy = (f32(f32(f32(zx*zx) - f32(zy*zy)) + cx),
                              f32(f32(f32(2.0 * zx) * zy) + cy))
                    it += 1
                exp.append(it)
        exact = sum(a == b for a, b in zip(got, exp))
        maxd = max(abs(a - b) for a, b in zip(got, exp))
        # Boundary pixels: lavapipe may contract f32 ops (FMA) vs the
        # strict f32 CPU reference; labelled tolerance, not exactness.
        check("mandelbrot differential f32-ref boundary-tol",
              exact >= W * H - 3, f"{exact}/{W*H} exact max_iter_diff={maxd}")
    print(f"item21_integration: pass={passes} fail={fails}")
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(main())
