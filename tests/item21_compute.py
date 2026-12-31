#!/usr/bin/env python3
"""Item 21 group B: Vulkan compute execution differential (correctness only).

Builds tools/gpu_vk_compute.c, generates runner-validation SPIR-V
INDEPENDENTLY of group A (hand-written assembly below, assembled with the
provisioned spirv-as -- labelled runner-validation only, not Nox-compiled
kernels), validates each module with spirv-val --target-env vulkan1.1,
executes on Mesa lavapipe (software renderer, llvmpipe), and compares
against a CPU scalar reference: exact for int, labelled tolerance for
float. Negative cases: a corrupted .spv must be rejected by spirv-val
and by the runner; a wrong entry-point name must make the runner fail.

If group A's tools/gpu_spirv.py + examples/gpu are present, corpus
kernels are also compiled, validated, and (saxpy / vector_add_int at
least) executed differentially. If absent, that part is labelled
coordinator-integration and counted as a skip, not a pass.

No speed / occupancy / transfer / vendor / CUDA claims are made or
measured. The renderer is software (lavapipe/llvmpipe) and is labelled
as such in every run via the runner's device printout.

Provisioning (user-local, no sudo) is expected under
~/workspace/toolchains/{spirv-tools,mesa-vulkan}/ (dpkg-deb -x trees);
see evidence/item21-group-b.md for versions and deb hashes.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

WORK = Path(__file__).resolve().parent.parent
TOOLCHAINS = Path.home() / "workspace" / "toolchains"
SPIRV_DIR = TOOLCHAINS / "spirv-tools"
MESA_DIR = TOOLCHAINS / "mesa-vulkan"

PASS = 0
FAIL = 0
SKIP = 0
FAILURES = []


def check(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"PASS {name} {detail}".rstrip())
    else:
        FAIL += 1
        FAILURES.append(name)
        print(f"FAIL {name} {detail}".rstrip())


def find_one(base, pattern):
    hits = sorted(base.rglob(pattern)) if base.exists() else []
    # Prefer real files over symlinks-to-missing, shortest path first.
    hits = [h for h in hits if h.exists()]
    return hits[0] if hits else None


def lib_dirs(base):
    dirs = []
    if base.exists():
        for d in sorted(base.rglob("lib")) + sorted(base.rglob("x86_64-linux-gnu")):
            if d.is_dir():
                dirs.append(str(d))
    return dirs


def make_env(spirv_val):
    env = dict(os.environ)
    ld = lib_dirs(SPIRV_DIR) + lib_dirs(MESA_DIR)
    if env.get("LD_LIBRARY_PATH"):
        ld.append(env["LD_LIBRARY_PATH"])
    env["LD_LIBRARY_PATH"] = ":".join(ld)

    # Lavapipe ICD: rewrite library_path to the extracted user-local .so.
    icd_src = find_one(MESA_DIR, "lvp_icd*.json")
    lvp_so = find_one(MESA_DIR, "libvulkan_lvp.so*")
    if icd_src and lvp_so:
        data = json.loads(icd_src.read_text())
        data.setdefault("ICD", {})["library_path"] = str(lvp_so)
        local_icd = MESA_DIR / "lvp_icd.local.json"
        local_icd.write_text(json.dumps(data, indent=2) + "\n")
        env["VK_ICD_FILENAMES"] = str(local_icd)
        env["VK_DRIVER_FILES"] = str(local_icd)
        print(f"lavapipe ICD (software): {local_icd} -> {lvp_so}")
    else:
        print("WARNING: lavapipe ICD/.so not found under", MESA_DIR)
    if spirv_val:
        print(f"spirv-val: {spirv_val}")
    return env


def run(cmd, env, expect=0):
    p = subprocess.run(cmd, env=env, capture_output=True, text=True,
                       timeout=120)
    if expect is not None and p.returncode != expect:
        print(f"  cmd rc={p.returncode} (expected {expect}): "
              f"{' '.join(str(c) for c in cmd)}")
        if p.stdout.strip():
            print("  stdout:", p.stdout.strip()[:2000])
        if p.stderr.strip():
            print("  stderr:", p.stderr.strip()[:2000])
    return p


# ---------------------------------------------------------------------------
# Hand-written SPIR-V assembly (runner-validation only, independent of
# group A's compiler). LocalSize 64; push constant n guards the tail.
# ---------------------------------------------------------------------------

INT_ADD_ASM = """
OpCapability Shader
OpMemoryModel Logical GLSL450
OpEntryPoint GLCompute %main "main" %gid
OpExecutionMode %main LocalSize 64 1 1
OpDecorate %buf_a DescriptorSet 0
OpDecorate %buf_a Binding 0
OpDecorate %buf_b DescriptorSet 0
OpDecorate %buf_b Binding 1
OpDecorate %buf_out DescriptorSet 0
OpDecorate %buf_out Binding 2
OpDecorate %gid BuiltIn GlobalInvocationId
OpDecorate %arr ArrayStride 4
OpMemberDecorate %block 0 Offset 0
OpDecorate %block Block
OpMemberDecorate %push_block 0 Offset 0
OpDecorate %push_block Block
%void = OpTypeVoid
%bool = OpTypeBool
%uint = OpTypeInt 32 0
%int = OpTypeInt 32 1
%v3uint = OpTypeVector %uint 3
%arr = OpTypeRuntimeArray %int
%block = OpTypeStruct %arr
%ptr_sb_block = OpTypePointer StorageBuffer %block
%ptr_sb_int = OpTypePointer StorageBuffer %int
%push_block = OpTypeStruct %uint
%ptr_push_block = OpTypePointer PushConstant %push_block
%ptr_push_uint = OpTypePointer PushConstant %uint
%ptr_input_v3uint = OpTypePointer Input %v3uint
%ptr_func_uint = OpTypePointer Function %uint
%uint_0 = OpConstant %uint 0
%buf_a = OpVariable %ptr_sb_block StorageBuffer
%buf_b = OpVariable %ptr_sb_block StorageBuffer
%buf_out = OpVariable %ptr_sb_block StorageBuffer
%push = OpVariable %ptr_push_block PushConstant
%gid = OpVariable %ptr_input_v3uint Input
%func_type = OpTypeFunction %void
%main = OpFunction %void None %func_type
%entry = OpLabel
%gid_val = OpLoad %v3uint %gid
%idx = OpCompositeExtract %uint %gid_val 0
%n_ptr = OpAccessChain %ptr_push_uint %push %uint_0
%n = OpLoad %uint %n_ptr
%in_range = OpULessThan %bool %idx %n
OpSelectionMerge %merge None
OpBranchConditional %in_range %body %merge
%body = OpLabel
%a_ptr = OpAccessChain %ptr_sb_int %buf_a %uint_0 %idx
%a_val = OpLoad %int %a_ptr
%b_ptr = OpAccessChain %ptr_sb_int %buf_b %uint_0 %idx
%b_val = OpLoad %int %b_ptr
%sum = OpIAdd %int %a_val %b_val
%out_ptr = OpAccessChain %ptr_sb_int %buf_out %uint_0 %idx
OpStore %out_ptr %sum
OpBranch %merge
%merge = OpLabel
OpReturn
OpFunctionEnd
"""

SAXPY_ASM = """
OpCapability Shader
OpMemoryModel Logical GLSL450
OpEntryPoint GLCompute %main "main" %gid
OpExecutionMode %main LocalSize 64 1 1
OpDecorate %buf_x DescriptorSet 0
OpDecorate %buf_x Binding 0
OpDecorate %buf_y DescriptorSet 0
OpDecorate %buf_y Binding 1
OpDecorate %gid BuiltIn GlobalInvocationId
OpDecorate %arr ArrayStride 4
OpMemberDecorate %block 0 Offset 0
OpDecorate %block Block
OpMemberDecorate %push_block 0 Offset 0
OpMemberDecorate %push_block 1 Offset 4
OpDecorate %push_block Block
%void = OpTypeVoid
%bool = OpTypeBool
%uint = OpTypeInt 32 0
%float = OpTypeFloat 32
%v3uint = OpTypeVector %uint 3
%arr = OpTypeRuntimeArray %float
%block = OpTypeStruct %arr
%ptr_sb_block = OpTypePointer StorageBuffer %block
%ptr_sb_float = OpTypePointer StorageBuffer %float
%push_block = OpTypeStruct %float %uint
%ptr_push_block = OpTypePointer PushConstant %push_block
%ptr_push_float = OpTypePointer PushConstant %float
%ptr_push_uint = OpTypePointer PushConstant %uint
%ptr_input_v3uint = OpTypePointer Input %v3uint
%uint_0 = OpConstant %uint 0
%uint_1 = OpConstant %uint 1
%buf_x = OpVariable %ptr_sb_block StorageBuffer
%buf_y = OpVariable %ptr_sb_block StorageBuffer
%push = OpVariable %ptr_push_block PushConstant
%gid = OpVariable %ptr_input_v3uint Input
%func_type = OpTypeFunction %void
%main = OpFunction %void None %func_type
%entry = OpLabel
%gid_val = OpLoad %v3uint %gid
%idx = OpCompositeExtract %uint %gid_val 0
%n_ptr = OpAccessChain %ptr_push_uint %push %uint_1
%n = OpLoad %uint %n_ptr
%in_range = OpULessThan %bool %idx %n
OpSelectionMerge %merge None
OpBranchConditional %in_range %body %merge
%body = OpLabel
%alpha_ptr = OpAccessChain %ptr_push_float %push %uint_0
%alpha = OpLoad %float %alpha_ptr
%x_ptr = OpAccessChain %ptr_sb_float %buf_x %uint_0 %idx
%x_val = OpLoad %float %x_ptr
%y_ptr = OpAccessChain %ptr_sb_float %buf_y %uint_0 %idx
%y_val = OpLoad %float %y_ptr
%ax = OpFMul %float %alpha %x_val
%res = OpFAdd %float %ax %y_val
OpStore %y_ptr %res
OpBranch %merge
%merge = OpLabel
OpReturn
OpFunctionEnd
"""


def assemble(spirv_as, spirv_val, asm, name, tmp, env):
    src = tmp / f"{name}.spvasm"
    spv = tmp / f"{name}.spv"
    src.write_text(asm)
    p = run([str(spirv_as), "--target-env", "vulkan1.1",
             str(src), "-o", str(spv)], env)
    check(f"{name}: spirv-as (runner-validation assembly)", p.returncode == 0)
    if p.returncode != 0:
        return None
    p = run([str(spirv_val), "--target-env", "vulkan1.1", str(spv)], env)
    check(f"{name}: spirv-val --target-env vulkan1.1", p.returncode == 0)
    return spv if p.returncode == 0 else None


def main():
    global SKIP
    spirv_val = find_one(SPIRV_DIR, "spirv-val")
    spirv_as = find_one(SPIRV_DIR, "spirv-as")
    check("provisioning: spirv-val present", spirv_val is not None,
          str(spirv_val or ""))
    check("provisioning: spirv-as present", spirv_as is not None,
          str(spirv_as or ""))
    if not spirv_val or not spirv_as:
        print(f"item21_compute: pass={PASS} fail={FAIL} skip={SKIP}")
        return 1
    env = make_env(spirv_val)
    p = run([str(spirv_val), "--version"], env)
    print("spirv-val --version:", (p.stdout + p.stderr).strip().splitlines()[:2])

    tmp = Path(tempfile.mkdtemp(prefix="item21-compute-"))
    print("workdir:", tmp)

    # Build the runner.
    runner = tmp / "gpu_vk_compute"
    include = find_one(MESA_DIR, "vulkan.h")
    gcc = ["gcc", "-O2", "-Wall", "-Wextra", "-std=c11"]
    if include and include.parent.name == "vulkan":
        gcc.append(f"-I{include.parent.parent}")
        print("vulkan headers:", include.parent.parent)
    gcc += [str(WORK / "tools" / "gpu_vk_compute.c"), "-o", str(runner),
            "-l:libvulkan.so.1"]
    p = run(gcc, env)
    check("runner builds with gcc", p.returncode == 0)
    if p.returncode != 0:
        print(f"item21_compute: pass={PASS} fail={FAIL} skip={SKIP}")
        return 1

    # --- int vector add: 3 buffers (out = new binding 2), exact -------
    int_spv = assemble(spirv_as, spirv_val, INT_ADD_ASM,
                       "vector_add_int_runner_validation", tmp, env)
    if int_spv:
        n = 1024
        a = [i * 3 - 500 for i in range(n)]
        b = [1000 - i * 7 for i in range(n)]
        (tmp / "a.bin").write_bytes(struct.pack(f"<{n}i", *a))
        (tmp / "b.bin").write_bytes(struct.pack(f"<{n}i", *b))
        (tmp / "push_int.bin").write_bytes(struct.pack("<I", n))
        p = run([str(runner), str(int_spv), "main", str((n + 63) // 64),
                 str(tmp / "a.bin"), str(tmp / "b.bin"),
                 "--out", str(tmp / "out_int.bin"),
                 "--out-size", str(n * 4),
                 "--push", str(tmp / "push_int.bin")], env)
        print(p.stdout.strip())
        check("vector_add_int: runner exit 0 on software renderer",
              p.returncode == 0)
        check("vector_add_int: device labelled software/lavapipe/llvmpipe",
              any(s in p.stdout.lower()
                  for s in ("software", "lavapipe", "llvmpipe")),
              p.stdout.strip().splitlines()[0] if p.stdout.strip() else "")
        if p.returncode == 0:
            got = list(struct.unpack(f"<{n}i",
                                     (tmp / "out_int.bin").read_bytes()))
            want = [x + y for x, y in zip(a, b)]
            exact = sum(1 for g, w in zip(got, want) if g == w)
            check("vector_add_int: differential vs CPU scalar (exact int)",
                  got == want, f"{exact}/{n} exact")

        # Tail guard: n not a multiple of the workgroup size.
        n2 = 257
        a2 = a[:n2]
        b2 = b[:n2]
        (tmp / "a2.bin").write_bytes(struct.pack(f"<{n2}i", *a2))
        (tmp / "b2.bin").write_bytes(struct.pack(f"<{n2}i", *b2))
        (tmp / "push_int2.bin").write_bytes(struct.pack("<I", n2))
        p = run([str(runner), str(int_spv), "main", str((n2 + 63) // 64),
                 str(tmp / "a2.bin"), str(tmp / "b2.bin"),
                 "--out", str(tmp / "out_int2.bin"),
                 "--out-size", str(n2 * 4),
                 "--push", str(tmp / "push_int2.bin")], env)
        if p.returncode == 0:
            got = list(struct.unpack(f"<{n2}i",
                                     (tmp / "out_int2.bin").read_bytes()))
            want = [x + y for x, y in zip(a2, b2)]
            exact = sum(1 for g, w in zip(got, want) if g == w)
            check("vector_add_int tail n=257: differential (exact int)",
                  got == want, f"{exact}/{n2} exact")
        else:
            check("vector_add_int tail n=257: runner exit 0", False)

    # --- float saxpy: 2 buffers, y in-place (--out-binding last) ------
    saxpy_spv = assemble(spirv_as, spirv_val, SAXPY_ASM,
                         "saxpy_runner_validation", tmp, env)
    if saxpy_spv:
        n = 1000
        alpha = 2.5
        x = [i * 0.25 - 100.0 for i in range(n)]
        y = [500.0 - i * 0.5 for i in range(n)]
        (tmp / "x.bin").write_bytes(struct.pack(f"<{n}f", *x))
        (tmp / "y.bin").write_bytes(struct.pack(f"<{n}f", *y))
        (tmp / "push_saxpy.bin").write_bytes(struct.pack("<fI", alpha, n))
        p = run([str(runner), str(saxpy_spv), "main", str((n + 63) // 64),
                 str(tmp / "x.bin"), str(tmp / "y.bin"),
                 "--out", str(tmp / "out_saxpy.bin"),
                 "--out-size", str(n * 4),
                 "--out-binding", "last",
                 "--push", str(tmp / "push_saxpy.bin")], env)
        print(p.stdout.strip())
        check("saxpy: runner exit 0 on software renderer",
              p.returncode == 0)
        if p.returncode == 0:
            got = list(struct.unpack(f"<{n}f",
                                     (tmp / "out_saxpy.bin").read_bytes()))
            want = [alpha * xi + yi for xi, yi in zip(x, y)]
            tol = 1e-4  # labelled absolute tolerance for float32 saxpy
            within = sum(1 for g, w in zip(got, want) if abs(g - w) <= tol)
            max_err = max(abs(g - w) for g, w in zip(got, want))
            check("saxpy: differential vs CPU scalar (float, abs tol 1e-4)",
                  within == n,
                  f"{within}/{n} within tol, max_abs_err={max_err:.3g}")

    # --- negatives ------------------------------------------------------
    if int_spv:
        bad = tmp / "corrupted.spv"
        data = bytearray(int_spv.read_bytes())
        data[0:4] = b"\xde\xad\xbe\xef"  # corrupt SPIR-V magic
        bad.write_bytes(bytes(data))
        p = run([str(spirv_val), "--target-env", "vulkan1.1", str(bad)],
                env, expect=None)
        check("negative: corrupted .spv rejected by spirv-val",
              p.returncode != 0, f"rc={p.returncode}")
        p = run([str(runner), str(bad), "main", "1",
                 str(tmp / "a.bin"), str(tmp / "b.bin"),
                 "--out", str(tmp / "out_bad.bin"), "--out-size", "16",
                 "--push", str(tmp / "push_int.bin")], env, expect=None)
        check("negative: corrupted .spv runner exit nonzero",
              p.returncode != 0, f"rc={p.returncode}")

        trunc = tmp / "truncated.spv"
        trunc.write_bytes(int_spv.read_bytes()[:40])
        p = run([str(spirv_val), "--target-env", "vulkan1.1", str(trunc)],
                env, expect=None)
        check("negative: truncated .spv rejected by spirv-val",
              p.returncode != 0, f"rc={p.returncode}")

        p = run([str(runner), str(int_spv), "no_such_entry", "1",
                 str(tmp / "a.bin"), str(tmp / "b.bin"),
                 "--out", str(tmp / "out_bad2.bin"), "--out-size", "16",
                 "--push", str(tmp / "push_int.bin")], env, expect=None)
        check("negative: wrong entry point runner exit nonzero",
              p.returncode != 0, f"rc={p.returncode}")

    # --- group A integration -------------------------------------------
    gpu_spirv = WORK / "tools" / "gpu_spirv.py"
    gpu_examples = WORK / "examples" / "gpu"
    if gpu_spirv.exists() and gpu_examples.exists():
        group_a_integration(runner, spirv_val, tmp, env)
    else:
        SKIP += 1
        print("SKIP group-A integration: tools/gpu_spirv.py and/or "
              "examples/gpu not present yet -- coordinator-integration "
              "(compile corpus kernels, spirv-val each, execute "
              "saxpy/vector_add_int differentially once group A lands)")

    print(f"item21_compute: pass={PASS} fail={FAIL} skip={SKIP}")
    if FAILURES:
        print("failures:", ", ".join(FAILURES))
    return 1 if FAIL else 0


def group_a_integration(runner, spirv_val, tmp, env):
    """Group A corpus: compile every examples/gpu/*.nx with
    tools/gpu_spirv.py (CLI: gpu_spirv.py INPUT -o OUTPUT.spv),
    spirv-val --target-env vulkan1.1 each module, then execute the
    saxpy and vector_add_int compute kernels on lavapipe (software)
    differentially vs CPU scalar. Kernel shapes per the corpus source
    headers: saxpy bindings x=0, y=1 (in-place), push {float a, uint n},
    entry "saxpy"; vector_add_int bindings a=0, b=1, out=2, push
    {uint n}, entry "vector_add_int"; both workgroup=64."""
    corpus = sorted((WORK / "examples" / "gpu").glob("*.nx"))
    check("group A corpus present", len(corpus) > 0,
          f"{len(corpus)} .nx files")
    spv = {}
    for src in corpus:
        out = tmp / f"corpus_{src.stem}.spv"
        p = run([sys.executable, str(WORK / "tools" / "gpu_spirv.py"),
                 str(src), "-o", str(out)], env, expect=None)
        check(f"group A compile {src.name}", p.returncode == 0,
              f"rc={p.returncode}")
        if p.returncode != 0:
            print(" ", (p.stdout + p.stderr).strip()[:500])
            continue
        p = run([str(spirv_val), "--target-env", "vulkan1.1", str(out)],
                env, expect=None)
        check(f"group A spirv-val vulkan1.1 {src.name}",
              p.returncode == 0, f"rc={p.returncode}")
        if p.returncode != 0:
            print(" ", (p.stdout + p.stderr).strip()[:500])
        else:
            spv[src.stem] = out

    # Execute corpus vector_add_int (exact int differential).
    if "vector_add_int" in spv:
        n = 1024
        a = [i * 5 - 2000 for i in range(n)]
        b = [3000 - i * 3 for i in range(n)]
        (tmp / "ca.bin").write_bytes(struct.pack(f"<{n}i", *a))
        (tmp / "cb.bin").write_bytes(struct.pack(f"<{n}i", *b))
        (tmp / "cpush_int.bin").write_bytes(struct.pack("<I", n))
        p = run([str(runner), str(spv["vector_add_int"]),
                 "vector_add_int", str((n + 63) // 64),
                 str(tmp / "ca.bin"), str(tmp / "cb.bin"),
                 "--out", str(tmp / "cout_int.bin"),
                 "--out-size", str(n * 4),
                 "--push", str(tmp / "cpush_int.bin")], env, expect=None)
        print(p.stdout.strip())
        check("group A vector_add_int: runner exit 0 (software)",
              p.returncode == 0, f"rc={p.returncode}")
        if p.returncode == 0:
            got = list(struct.unpack(
                f"<{n}i", (tmp / "cout_int.bin").read_bytes()))
            want = [x + y for x, y in zip(a, b)]
            exact = sum(1 for g, w in zip(got, want) if g == w)
            check("group A vector_add_int: differential vs CPU "
                  "(exact int)", got == want, f"{exact}/{n} exact")
    else:
        check("group A vector_add_int: executed differentially", False,
              "module missing or failed spirv-val (see above)")

    # Execute corpus saxpy (float, labelled tolerance).
    if "saxpy" in spv:
        n = 1000
        alpha = 1.5
        x = [i * 0.5 - 200.0 for i in range(n)]
        y = [100.0 - i * 0.25 for i in range(n)]
        (tmp / "cx.bin").write_bytes(struct.pack(f"<{n}f", *x))
        (tmp / "cy.bin").write_bytes(struct.pack(f"<{n}f", *y))
        (tmp / "cpush_saxpy.bin").write_bytes(
            struct.pack("<fI", alpha, n))
        p = run([str(runner), str(spv["saxpy"]), "saxpy",
                 str((n + 63) // 64),
                 str(tmp / "cx.bin"), str(tmp / "cy.bin"),
                 "--out", str(tmp / "cout_saxpy.bin"),
                 "--out-size", str(n * 4),
                 "--out-binding", "last",
                 "--push", str(tmp / "cpush_saxpy.bin")], env, expect=None)
        print(p.stdout.strip())
        check("group A saxpy: runner exit 0 (software)",
              p.returncode == 0, f"rc={p.returncode}")
        if p.returncode == 0:
            got = list(struct.unpack(
                f"<{n}f", (tmp / "cout_saxpy.bin").read_bytes()))
            want = [alpha * xi + yi for xi, yi in zip(x, y)]
            tol = 1e-4  # labelled absolute tolerance for float32 saxpy
            within = sum(1 for g, w in zip(got, want)
                         if abs(g - w) <= tol)
            max_err = max(abs(g - w) for g, w in zip(got, want))
            check("group A saxpy: differential vs CPU "
                  "(float, abs tol 1e-4)", within == n,
                  f"{within}/{n} within tol, max_abs_err={max_err:.3g}")
    else:
        check("group A saxpy: executed differentially", False,
              "module missing or failed spirv-val (see above)")


if __name__ == "__main__":
    sys.exit(main())
