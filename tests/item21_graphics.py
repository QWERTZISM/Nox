#!/usr/bin/env python3
"""Item 21 group C: Vulkan graphics pipeline, software render + pixel-diff.

CORRECTNESS ONLY: no speed, vendor, or CUDA claim is made or measured.
Rendering runs offscreen (no window, no swapchain) on a CPU-type Vulkan
device -- Mesa lavapipe, a software renderer -- and every scene is
pixel-diffed against a CPU reference implementation of the same image.

Scenes:
  1. Hand-written SPIR-V assembly (spirv-as, labelled as such -- NOT
     produced by the Nox shader compiler): fullscreen-triangle vertex +
     gradient fragment, then a checker fragment.  spirv-val on both.
  2. Group A tools/gpu_spirv.py compile_shader, if present: gradient,
     checker (frag_coord), and a push-constant fragment rendered via the
     runner's --push.  Sources are inline in this test (labelled) unless
     examples/gpu vertex/fragment sources exist, in which case those are
     also compiled, validated, rendered, and pixel-diffed against the CPU
     reference documented in the example fragment header.
  3. Negatives: truncated / bad-magic fragment SPIR-V rejected by
     spirv-val and by the runner with nonzero exit.

Provisioning (user-local, no sudo): spirv-tools and mesa-vulkan-drivers
extracted under ~/workspace/toolchains/{spirv-tools,mesa-vulkan}, Vulkan
headers under ~/workspace/toolchains/vulkan-dev, system libvulkan loader.
Run: python3 tests/item21_graphics.py
"""
import hashlib
import importlib.util
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
SPIRV_BIN = HOME / "workspace/toolchains/spirv-tools/usr/bin"
MESA_LIB = HOME / "workspace/toolchains/mesa-vulkan/usr/lib/x86_64-linux-gnu"
VK_INCLUDE = HOME / "workspace/toolchains/vulkan-dev/usr/include"
W = H = 64

CHECKS = []  # (name, ok, detail)


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'} {name} {detail}".rstrip())


def run(cmd, env=None):
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


# --- hand-written SPIR-V assembly (labelled: not Nox-compiled) -------------
VERT_ASM = """
OpCapability Shader
OpMemoryModel Logical GLSL450
OpEntryPoint Vertex %main "main" %vid %uv %pos
OpDecorate %vid BuiltIn VertexIndex
OpDecorate %uv Location 0
OpDecorate %pos BuiltIn Position
%void = OpTypeVoid
%fn = OpTypeFunction %void
%int = OpTypeInt 32 1
%float = OpTypeFloat 32
%vec2 = OpTypeVector %float 2
%vec4 = OpTypeVector %float 4
%ptr_in_int = OpTypePointer Input %int
%ptr_out_vec2 = OpTypePointer Output %vec2
%ptr_out_vec4 = OpTypePointer Output %vec4
%vid = OpVariable %ptr_in_int Input
%uv = OpVariable %ptr_out_vec2 Output
%pos = OpVariable %ptr_out_vec4 Output
%f0 = OpConstant %float 0.0
%f1 = OpConstant %float 1.0
%f2 = OpConstant %float 2.0
%fm1 = OpConstant %float -1.0
%half = OpConstant %float 0.5
%i1 = OpConstant %int 1
%i2 = OpConstant %int 2
%main = OpFunction %void None %fn
%entry = OpLabel
%id = OpLoad %int %vid
%sh = OpShiftLeftLogical %int %id %i1
%mx = OpBitwiseAnd %int %sh %i2
%my = OpBitwiseAnd %int %id %i2
%fxi = OpConvertSToF %float %mx
%fyi = OpConvertSToF %float %my
%fx2 = OpFMul %float %fxi %f2
%fy2 = OpFMul %float %fyi %f2
%x = OpFAdd %float %fx2 %fm1
%y = OpFAdd %float %fy2 %fm1
%posv = OpCompositeConstruct %vec4 %x %y %f0 %f1
OpStore %pos %posv
%x1 = OpFAdd %float %x %f1
%y1 = OpFAdd %float %y %f1
%u = OpFMul %float %x1 %half
%v = OpFMul %float %y1 %half
%uvv = OpCompositeConstruct %vec2 %u %v
OpStore %uv %uvv
OpReturn
OpFunctionEnd
"""

GRADIENT_FRAG_ASM = """
OpCapability Shader
OpMemoryModel Logical GLSL450
OpEntryPoint Fragment %main "main" %uv %color
OpExecutionMode %main OriginUpperLeft
OpDecorate %uv Location 0
OpDecorate %color Location 0
%void = OpTypeVoid
%fn = OpTypeFunction %void
%float = OpTypeFloat 32
%vec2 = OpTypeVector %float 2
%vec4 = OpTypeVector %float 4
%ptr_in_vec2 = OpTypePointer Input %vec2
%ptr_out_vec4 = OpTypePointer Output %vec4
%uv = OpVariable %ptr_in_vec2 Input
%color = OpVariable %ptr_out_vec4 Output
%half = OpConstant %float 0.5
%one = OpConstant %float 1.0
%main = OpFunction %void None %fn
%entry = OpLabel
%uvv = OpLoad %vec2 %uv
%u = OpCompositeExtract %float %uvv 0
%v = OpCompositeExtract %float %uvv 1
%col = OpCompositeConstruct %vec4 %u %v %half %one
OpStore %color %col
OpReturn
OpFunctionEnd
"""

CHECKER_FRAG_ASM = """
OpCapability Shader
%glsl = OpExtInstImport "GLSL.std.450"
OpMemoryModel Logical GLSL450
OpEntryPoint Fragment %main "main" %uv %color
OpExecutionMode %main OriginUpperLeft
OpDecorate %uv Location 0
OpDecorate %color Location 0
%void = OpTypeVoid
%fn = OpTypeFunction %void
%float = OpTypeFloat 32
%bool = OpTypeBool
%vec2 = OpTypeVector %float 2
%vec4 = OpTypeVector %float 4
%ptr_in_vec2 = OpTypePointer Input %vec2
%ptr_out_vec4 = OpTypePointer Output %vec4
%uv = OpVariable %ptr_in_vec2 Input
%color = OpVariable %ptr_out_vec4 Output
%f0 = OpConstant %float 0.0
%f1 = OpConstant %float 1.0
%f2 = OpConstant %float 2.0
%f8 = OpConstant %float 8.0
%white = OpConstant %float 1.0
%black = OpConstant %float 0.0
%main = OpFunction %void None %fn
%entry = OpLabel
%uvv = OpLoad %vec2 %uv
%u = OpCompositeExtract %float %uvv 0
%v = OpCompositeExtract %float %uvv 1
%sx = OpFMul %float %u %f8
%sy = OpFMul %float %v %f8
%fx = OpExtInst %float %glsl Floor %sx
%fy = OpExtInst %float %glsl Floor %sy
%cell = OpFAdd %float %fx %fy
%m = OpFMod %float %cell %f2
%cond = OpFOrdLessThan %bool %m %f1
%grey = OpSelect %float %cond %white %black
%col = OpCompositeConstruct %vec4 %grey %grey %grey %f1
OpStore %color %col
OpReturn
OpFunctionEnd
"""

# --- group A inline Nox shader sources (labelled inline; see docstring) ----
A_VERTEX = """// gpu-vertex
function main(out position: vec4, out uv: vec2) {
    let id: int = vertex_id();
    let x: float = float((id << 1) & 2) * 2.0 - 1.0;
    let y: float = float(id & 2) * 2.0 - 1.0;
    position = vec4(x, y, 0.0, 1.0);
    uv = vec2((x + 1.0) * 0.5, (y + 1.0) * 0.5);
}
"""
A_GRADIENT = """// gpu-fragment
function main(in uv: vec2, out color: vec4) {
    color = vec4(uv.x, uv.y, 0.5, 1.0);
}
"""
A_CHECKER = """// gpu-fragment
function main(out color: vec4) {
    let c: vec4 = frag_coord();
    let cell: float = floor(c.x / 8.0) + floor(c.y / 8.0);
    let m: float = cell - floor(cell / 2.0) * 2.0;
    if m < 1.0 {
        color = vec4(1.0, 1.0, 1.0, 1.0);
    } else {
        color = vec4(0.0, 0.0, 0.0, 1.0);
    }
}
"""
A_PUSH = """// gpu-fragment
function main(in uv: vec2, blue: float, out color: vec4) {
    color = vec4(uv.x, uv.y, blue, 1.0);
}
"""


def unorm(v):
    return max(0, min(255, int(math.floor(v * 255.0 + 0.5))))


def cpu_gradient(blue=0.5):
    """CPU reference: uv at pixel centres, R=uv.x G=uv.y B=blue A=1."""
    out = bytearray()
    for j in range(H):
        for i in range(W):
            out += bytes([unorm((i + 0.5) / W), unorm((j + 0.5) / H),
                          unorm(blue), 255])
    return bytes(out)


def cpu_checker():
    """CPU reference: 8x8 cells over 64x64, white where (cx+cy) even."""
    out = bytearray()
    for j in range(H):
        for i in range(W):
            v = 255 if ((i // 8) + (j // 8)) % 2 == 0 else 0
            out += bytes([v, v, v, 255])
    return bytes(out)


def pixel_diff(name, got, want, tol):
    """Exact counts: differing channels/pixels, max and mean abs diff."""
    if len(got) != len(want):
        check(name, False, f"size got={len(got)} want={len(want)}")
        return
    diffs = [abs(a - b) for a, b in zip(got, want)]
    maxd = max(diffs) if diffs else 0
    mean = sum(diffs) / len(diffs) if diffs else 0.0
    bad_ch = sum(1 for d in diffs if d > tol)
    bad_px = sum(1 for p in range(W * H)
                 if any(diffs[p * 4 + c] > tol for c in range(4)))
    exact_px = sum(1 for p in range(W * H)
                   if all(diffs[p * 4 + c] == 0 for c in range(4)))
    sha = hashlib.sha256(got).hexdigest()
    check(name, bad_ch == 0,
          f"tol<={tol} max_diff={maxd} mean_diff={mean:.4f} "
          f"channels_over_tol={bad_ch}/{len(diffs)} "
          f"pixels_over_tol={bad_px}/{W*H} exact_pixels={exact_px}/{W*H} "
          f"sha256={sha}")


def main():
    spirv_as = SPIRV_BIN / "spirv-as"
    spirv_val = SPIRV_BIN / "spirv-val"
    lvp = MESA_LIB / "libvulkan_lvp.so"
    for label, p in [("spirv-as", spirv_as), ("spirv-val", spirv_val),
                     ("lavapipe libvulkan_lvp.so", lvp),
                     ("vulkan.h", VK_INCLUDE / "vulkan/vulkan.h")]:
        check(f"provisioned {label}", p.exists(), str(p))
    if not all(ok for _, ok, _ in CHECKS):
        print("provisioning missing; see evidence/item21-group-c.md")
        return 1
    ver = run([str(spirv_as), "--version"]).stdout.strip().splitlines()[0]
    print(f"spirv-tools: {ver}")

    tmp = Path(tempfile.mkdtemp(prefix="item21-graphics-"))
    # Patched lavapipe ICD with absolute library path (extract is user-local).
    icd = tmp / "lvp_icd.json"
    icd.write_text(json.dumps({
        "ICD": {"api_version": "1.4.318", "library_path": str(lvp)},
        "file_format_version": "1.0.1"}))
    env = dict(os.environ)
    env["VK_ICD_FILENAMES"] = str(icd)
    env["VK_DRIVER_FILES"] = str(icd)
    env["LD_LIBRARY_PATH"] = str(MESA_LIB) + os.pathsep + env.get(
        "LD_LIBRARY_PATH", "")

    # Build the runner.
    runner = tmp / "gpu_vk_graphics"
    loader = "/usr/lib/x86_64-linux-gnu/libvulkan.so.1"
    r = run(["cc", "-O2", "-Wall", "-Wextra", f"-I{VK_INCLUDE}",
             str(ROOT / "tools/gpu_vk_graphics.c"), loader,
             "-o", str(runner)])
    check("runner builds", r.returncode == 0, r.stderr.strip()[:400])
    if r.returncode != 0:
        return 1

    def validate(name, spv):
        r = run([str(spirv_val), "--target-env", "vulkan1.1", str(spv)])
        check(f"spirv-val {name}", r.returncode == 0,
              (r.stdout + r.stderr).strip()[:200])
        return r.returncode == 0

    def render(name, vert, frag, extra=()):
        out = tmp / f"{name}.rgba"
        r = run([str(runner), str(vert), str(frag), str(W), str(H),
                 str(out), *extra], env=env)
        line = r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""
        check(f"render {name}", r.returncode == 0 and out.exists(),
              f"{line} {r.stderr.strip()[:200]}".strip())
        if "software_renderer=yes" not in line or "device_type=CPU" not in line:
            check(f"render {name} is labelled software CPU device", False, line)
        return out.read_bytes() if out.exists() else b""

    # Scene 1: hand-written assembly (labelled).
    def assemble(name, asm):
        src, spv = tmp / f"{name}.spvasm", tmp / f"{name}.spv"
        src.write_text(asm)
        r = run([str(spirv_as), "--target-env", "vulkan1.1",
                 str(src), "-o", str(spv)])
        check(f"spirv-as {name} (hand-written assembly)", r.returncode == 0,
              r.stderr.strip()[:200])
        validate(name, spv)
        return spv

    h_vert = assemble("hand_vertex", VERT_ASM)
    h_grad = assemble("hand_gradient", GRADIENT_FRAG_ASM)
    h_chk = assemble("hand_checker", CHECKER_FRAG_ASM)
    pixel_diff("hand gradient pixel-diff vs CPU",
               render("hand_gradient", h_vert, h_grad), cpu_gradient(), tol=1)
    pixel_diff("hand checker pixel-diff vs CPU",
               render("hand_checker", h_vert, h_chk), cpu_checker(), tol=0)

    # Scene 2: group A compile_shader if present.
    a_path = ROOT / "tools/gpu_spirv.py"
    examples = sorted((ROOT / "examples/gpu").glob("*.nx")) \
        if (ROOT / "examples/gpu").is_dir() else []
    if a_path.exists():
        spec = importlib.util.spec_from_file_location("gpu_spirv", a_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        check("group A compile_shader present",
              hasattr(mod, "compile_shader"), str(a_path))

        def compile_a(name, source, kind):
            spv = tmp / f"{name}.spv"
            try:
                spv.write_bytes(mod.compile_shader(source, kind))
            except Exception as e:  # GpuKernelError or other: a real failure
                check(f"group A compile {name}", False, repr(e)[:200])
                return None
            check(f"group A compile {name}", True,
                  f"{spv.stat().st_size} bytes "
                  f"sha256={hashlib.sha256(spv.read_bytes()).hexdigest()}")
            validate(name, spv)
            return spv

        a_vert = compile_a("a_vertex", A_VERTEX, "vertex")
        a_grad = compile_a("a_gradient", A_GRADIENT, "fragment")
        a_chk = compile_a("a_checker", A_CHECKER, "fragment")
        a_push = compile_a("a_push", A_PUSH, "fragment")
        if a_vert and a_grad:
            pixel_diff("group A gradient pixel-diff vs CPU",
                       render("a_gradient", a_vert, a_grad),
                       cpu_gradient(), tol=1)
        if a_vert and a_chk:
            pixel_diff("group A checker pixel-diff vs CPU",
                       render("a_checker", a_vert, a_chk),
                       cpu_checker(), tol=0)
        if a_vert and a_push:
            push_bin = tmp / "push.bin"
            push_bin.write_bytes(struct.pack("<f", 0.25))
            pixel_diff("group A push-constant gradient pixel-diff vs CPU",
                       render("a_push", a_vert, a_push,
                              ["--push", str(push_bin)]),
                       cpu_gradient(blue=0.25), tol=1)

        # examples/gpu: compile/render/hash if present; CPU reference for an
        # arbitrary example image is coordinator integration (labelled).
        ex_vert = ex_frag = None
        for p in examples:
            text = p.read_text(errors="replace")
            if "gpu-vertex" in text:
                ex_vert = (p, text)
            if "gpu-fragment" in text:
                ex_frag = (p, text)
        if ex_vert and ex_frag:
            print(f"examples/gpu present: {ex_vert[0].name} + "
                  f"{ex_frag[0].name}")
            ev = compile_a("example_vertex", ex_vert[1], "vertex")
            ef = compile_a("example_fragment", ex_frag[1], "fragment")
            if ev and ef:
                def entry(text):
                    m = re.search(r"function\s+(\w+)\s*\(", text)
                    return m.group(1) if m else "main"
                img = render("example", ev, ef,
                             ["--entry-vertex", entry(ex_vert[1]),
                              "--entry-fragment", entry(ex_frag[1])])
                # CPU reference documented in gradient_fragment.nx:
                # color=(uv.x, uv.y, 0.25+0.5*checker, 1), checker from
                # floor(uv*8) cell parity (uv at pixel centres).
                want = bytearray()
                for j in range(H):
                    for i in range(W):
                        cell = (i // 8) + (j // 8)
                        want += bytes([unorm((i + 0.5) / W),
                                       unorm((j + 0.5) / H),
                                       unorm(0.25 + 0.5 * (cell % 2)), 255])
                pixel_diff("example gradient+checker pixel-diff vs CPU",
                           img, bytes(want), tol=1)
        else:
            print("examples/gpu vertex/fragment not present at test time: "
                  "coordinator integration (labelled); inline group A "
                  "sources above cover compile_shader rendering")
    else:
        print("tools/gpu_spirv.py not present: coordinator integration "
              "(labelled)")

    # Scene 3: negatives.
    good = h_grad.read_bytes()
    trunc = tmp / "trunc.spv"
    trunc.write_bytes(good[:len(good) // 2])
    badmagic = tmp / "badmagic.spv"
    badmagic.write_bytes(b"\x00\x00\x00\x00" + good[4:])
    for name, spv in [("truncated", trunc), ("bad-magic", badmagic)]:
        r = run([str(spirv_val), "--target-env", "vulkan1.1", str(spv)])
        check(f"negative spirv-val rejects {name} fragment",
              r.returncode != 0, f"exit={r.returncode}")
        r = run([str(runner), str(h_vert), str(spv), str(W), str(H),
                 str(tmp / "neg.rgba")], env=env)
        check(f"negative runner rejects {name} fragment",
              r.returncode != 0,
              f"exit={r.returncode} {r.stderr.strip()[:160]}")

    passed = sum(1 for _, ok, _ in CHECKS if ok)
    print(f"item21_graphics: {passed}/{len(CHECKS)} checks passed")
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
