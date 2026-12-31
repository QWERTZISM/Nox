#!/usr/bin/env python3
"""Item 21 group A tests: tools/gpu_spirv.py SPIR-V generator.

Self-contained.  Checks, by parsing SPIR-V words: magic, version 1.3,
bound, Shader capability (and no Kernel capability), memory model,
entry-point model/name/interface, execution modes (LocalSize 64,1,1;
OriginUpperLeft), descriptor set/binding decorations, NonWritable/
NonReadable, push-constant member offsets, OpControlBarrier presence,
determinism (same source -> identical bytes), CLI equivalence, and
negative controls (invalid kernels rejected with GpuKernelError).

Validator: spirv-val is used when found via $SPIRV_VAL, on PATH, or
under ~/workspace/toolchains/spirv-tools/ (group B provisions it
there; coordinator reruns).  When absent it is labelled NOT-RUN and
not counted as a pass.  When present every positive module is
validated with --target-env vulkan1.1.

Correctness/API only.
Prints exact pass/fail counts; exit 1 on any failure.
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import gpu_spirv  # noqa: E402
from gpu_spirv import compile_kernel, compile_shader, GpuKernelError  # noqa: E402

PASS = 0
FAIL = 0
FAILURES = []


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        FAILURES.append(name + (" :: " + detail if detail else ""))
        print("FAIL %s %s" % (name, detail))


# ------------------------------------------------------------ SPIR-V parse
def words_of(data):
    assert len(data) % 4 == 0
    return list(struct.unpack("<%dI" % (len(data) // 4), data))


def instructions(data):
    ws = words_of(data)
    out = []
    i = 5
    while i < len(ws):
        wc, op = ws[i] >> 16, ws[i] & 0xFFFF
        assert wc >= 1 and i + wc <= len(ws), "truncated instruction"
        out.append((op, ws[i + 1:i + wc]))
        i += wc
    return out


def decode_string(operands, start):
    raw = b"".join(struct.pack("<I", w) for w in operands[start:])
    end = raw.index(b"\x00")
    return raw[:end].decode("utf-8"), start + (end // 4) + 1


OP_CAPABILITY, OP_MEMORY_MODEL, OP_ENTRY, OP_EXEC_MODE = 17, 14, 15, 16
OP_DECORATE, OP_MEMBER_DECORATE, OP_BARRIER = 71, 72, 224
DEC_BUILTIN, DEC_NONWRITABLE, DEC_NONREADABLE = 11, 24, 25
DEC_LOCATION, DEC_BINDING, DEC_DESCSET, DEC_OFFSET = 30, 33, 34, 35


def analyse(data):
    ws = words_of(data)
    ins = instructions(data)
    info = {"magic": ws[0], "version": ws[1], "bound": ws[3],
            "schema": ws[4], "caps": [], "memory": None, "entry": None,
            "modes": [], "bindings": {}, "descsets": {},
            "nonwritable": set(), "nonreadable": set(),
            "locations": {}, "builtins": {}, "offsets": [],
            "barriers": 0, "max_id_hint": 0}
    for op, ops in ins:
        if op == OP_CAPABILITY:
            info["caps"].append(ops[0])
        elif op == OP_MEMORY_MODEL:
            info["memory"] = tuple(ops)
        elif op == OP_ENTRY:
            name, nxt = decode_string(ops, 2)
            info["entry"] = (ops[0], name, ops[nxt:])
        elif op == OP_EXEC_MODE:
            info["modes"].append(tuple(ops[1:]))
        elif op == OP_DECORATE:
            target, dec = ops[0], ops[1]
            if dec == DEC_BINDING:
                info["bindings"][target] = ops[2]
            elif dec == DEC_DESCSET:
                info["descsets"][target] = ops[2]
            elif dec == DEC_NONWRITABLE:
                info["nonwritable"].add(target)
            elif dec == DEC_NONREADABLE:
                info["nonreadable"].add(target)
            elif dec == DEC_LOCATION:
                info["locations"][target] = ops[2]
            elif dec == DEC_BUILTIN:
                info["builtins"][target] = ops[2]
        elif op == OP_MEMBER_DECORATE and ops[2] == DEC_OFFSET:
            info["offsets"].append((ops[0], ops[1], ops[3]))
        elif op == OP_BARRIER:
            info["barriers"] += 1
    return info


def find_validator():
    env = os.environ.get("SPIRV_VAL")
    if env and os.path.isfile(env) and os.access(env, os.X_OK):
        return env
    on_path = shutil.which("spirv-val")
    if on_path:
        return on_path
    base = os.path.expanduser("~/workspace/toolchains/spirv-tools")
    if os.path.isdir(base):
        for dirpath, _dirs, files in os.walk(base):
            if "spirv-val" in files:
                cand = os.path.join(dirpath, "spirv-val")
                if os.access(cand, os.X_OK):
                    return cand
    return None


VALIDATOR = find_validator()
VALIDATED = 0


def validate(name, data):
    global VALIDATED
    if VALIDATOR is None:
        return
    with tempfile.NamedTemporaryFile(suffix=".spv", delete=False) as fh:
        fh.write(data)
        path = fh.name
    try:
        r = subprocess.run([VALIDATOR, "--target-env", "vulkan1.1", path],
                           capture_output=True, text=True, timeout=60)
        VALIDATED += 1
        check("spirv-val vulkan1.1 " + name, r.returncode == 0,
              r.stderr.strip()[:400])
    finally:
        os.unlink(path)


# ------------------------------------------------------------ corpus
# file -> (kind, entry name, sorted bindings, barrier count,
#          push member offsets in declaration order)
CORPUS = {
    "saxpy.nx": ("compute", "saxpy", [0, 1], 0, [0, 4]),
    "vector_add_int.nx": ("compute", "vector_add_int", [0, 1, 2], 0, [0]),
    "scale.nx": ("compute", "scale", [0], 0, [0, 4, 8, 12]),
    "reduction.nx": ("compute", "reduction", [0, 1], None, [0]),
    "stencil1d.nx": ("compute", "stencil1d", [0, 1], 1, [0]),
    "mandelbrot.nx": ("compute", "mandelbrot", [0], 0, [0, 4, 8, 12, 16, 20]),
    "fullscreen_vertex.nx": ("vertex", "fullscreen", [], 0, []),
    "gradient_fragment.nx": ("fragment", "gradient", [], 0, []),
}
EXEC_MODEL = {"vertex": 0, "fragment": 4, "compute": 5}


def compile_for(kind, source):
    if kind == "compute":
        return compile_kernel(source)
    return compile_shader(source, kind)


def test_corpus():
    gpu_dir = os.path.join(ROOT, "examples", "gpu")
    on_disk = sorted(f for f in os.listdir(gpu_dir) if f.endswith(".nx"))
    check("corpus file set", on_disk == sorted(CORPUS),
          "disk=%s expected=%s" % (on_disk, sorted(CORPUS)))
    for fname in sorted(CORPUS):
        kind, entry_name, bindings, barriers, push_offsets = CORPUS[fname]
        with open(os.path.join(gpu_dir, fname), encoding="utf-8") as fh:
            source = fh.read()
        data = compile_for(kind, source)
        again = compile_for(kind, source)
        info = analyse(data)
        tag = fname + " "
        check(tag + "magic", info["magic"] == 0x07230203)
        check(tag + "version 1.3", info["version"] == 0x00010300)
        check(tag + "schema 0", info["schema"] == 0)
        check(tag + "bound positive", info["bound"] > 1)
        check(tag + "capability Shader only", info["caps"] == [1],
              str(info["caps"]))
        check(tag + "memory model Logical/GLSL450",
              info["memory"] == (0, 1), str(info["memory"]))
        check(tag + "entry model/name",
              info["entry"][:2] == (EXEC_MODEL[kind], entry_name),
              str(info["entry"]))
        check(tag + "determinism", data == again)
        check(tag + "bindings", sorted(info["bindings"].values()) == bindings,
              str(info["bindings"]))
        check(tag + "descriptor set 0",
              set(info["descsets"].values()) <= {0}
              and len(info["descsets"]) == len(bindings))
        if barriers is not None:
            check(tag + "barrier count", info["barriers"] == barriers,
                  str(info["barriers"]))
        else:
            check(tag + "barrier present", info["barriers"] >= 1)
        # Push struct offsets plus one buffer-struct offset 0 per buffer
        # type; check the push offsets appear in order as a subsequence
        # of member offsets sorted by member index for some struct.
        by_struct = {}
        for sid, member, off in info["offsets"]:
            by_struct.setdefault(sid, []).append((member, off))
        push_ok = (not push_offsets) or any(
            [o for _m, o in sorted(v)] == push_offsets
            for v in by_struct.values())
        check(tag + "push offsets", push_ok, str(by_struct))
        if kind == "compute":
            check(tag + "LocalSize 64,1,1",
                  (17, 64, 1, 1) in info["modes"], str(info["modes"]))
            check(tag + "interface lists builtins",
                  len(info["entry"][2]) >= 1)
        if kind == "fragment":
            check(tag + "OriginUpperLeft", (7,) in info["modes"],
                  str(info["modes"]))
            check(tag + "locations in/out 0",
                  sorted(info["locations"].values()) == [0, 0],
                  str(info["locations"]))
            check(tag + "FragCoord builtin",
                  15 in info["builtins"].values())
        if kind == "vertex":
            check(tag + "Position builtin",
                  0 in info["builtins"].values())
            check(tag + "uv location 0",
                  sorted(info["locations"].values()) == [0])
            check(tag + "VertexIndex builtin",
                  42 in info["builtins"].values())
        validate(fname, data)


def test_readonly_decorations():
    src = open(os.path.join(ROOT, "examples", "gpu", "saxpy.nx"),
               encoding="utf-8").read()
    info = analyse(compile_kernel(src))
    inv_bind = {v: k for k, v in info["bindings"].items()}
    check("saxpy x NonWritable", inv_bind[0] in info["nonwritable"])
    check("saxpy y writable", inv_bind[1] not in info["nonwritable"])
    src = open(os.path.join(ROOT, "examples", "gpu", "vector_add_int.nx"),
               encoding="utf-8").read()
    info = analyse(compile_kernel(src))
    inv_bind = {v: k for k, v in info["bindings"].items()}
    check("vector_add out NonReadable",
          inv_bind[2] in info["nonreadable"])


# ------------------------------------------------------------ inline positives
POSITIVES = {
    "for-range-step+local-array": ("compute", """
// gpu-kernel workgroup=32
function k(writeonly out: buffer<int>, n: uint) {
    let buf: int[4];
    for i in range(0, 4) {
        buf[i] = i * 2;
    }
    let total: int = 0;
    for j in range(0, 8, 2) {
        total = total + j;
    }
    if gid() < n {
        out[gid()] = buf[3] + total;
    }
}
"""),
    "while-true-break-continue": ("compute", """
// gpu-kernel workgroup=16
function k(data: buffer<uint>, n: uint) {
    let i: uint = gid();
    if i >= n { return; }
    let acc: uint = 0u;
    let step: uint = 0u;
    while true {
        step = step + 1u;
        if step == 3u { continue; }
        acc = acc + step;
        if step >= 5u { break; }
    }
    data[i] = acc;
}
"""),
    "nested-if-else-both-return": ("compute", """
// gpu-kernel workgroup=16
function k(data: buffer<float>, n: uint) {
    let i: uint = gid();
    if i < n {
        if data[i] > 0.0 {
            data[i] = sqrt(data[i]);
            return;
        } else {
            data[i] = abs(data[i]);
            return;
        }
    }
}
"""),
    "bitwise-shift-cast-bool": ("compute", """
// gpu-kernel workgroup=16
function k(data: buffer<int>, n: uint) {
    let i: uint = gid();
    let flag: bool = i < n && workgroup_size() == 16u;
    if flag || num_workgroups() == 0u {
        let v: int = data[i];
        let u: uint = uint(v);
        let w: int = int(u >> 2u) ^ (v << 1);
        data[i] = min(max(w, -10), 10) & 0xFF;
    }
}
"""),
    "shared-scalar+vec-local": ("compute", """
// gpu-kernel workgroup=8
function k(data: buffer<float>, n: uint) {
    shared scale_factor: float;
    if lid() == 0u {
        scale_factor = 2.0;
    }
    barrier();
    let i: uint = gid();
    if i < n {
        let v: vec2 = vec2(data[i], data[i] * scale_factor);
        let w: vec2 = v + vec2(1.0);
        data[i] = w.x + w.y;
    }
}
"""),
    "vertex-push+instance": ("vertex", """
// gpu-vertex
function v(out position: vec4, out tint: vec3, gain: float) {
    let id: int = vertex_id() + instance_id();
    position = vec4(float(id) * gain, 0.0, 0.0, 1.0);
    tint = vec3(gain, 0.5, 1.0);
}
"""),
    "fragment-push": ("fragment", """
// gpu-fragment
function f(in tint: vec3, out color: vec4, alpha: float) {
    color = vec4(tint.x, tint.y, tint.z, alpha);
}
"""),
}


def test_positives():
    for name in sorted(POSITIVES):
        kind, src = POSITIVES[name]
        try:
            data = compile_for(kind, src)
        except GpuKernelError as exc:
            check("positive " + name, False, str(exc))
            continue
        check("positive " + name, analyse(data)["magic"] == 0x07230203)
        check("positive determinism " + name,
              data == compile_for(kind, src))
        validate("positive-" + name, data)


# ------------------------------------------------------------ negatives
NEGATIVES = [
    ("recursion", "compute", """
// gpu-kernel workgroup=64
function k(data: buffer<float>, n: uint) { k(data, n); }
""", "recursion"),
    ("unsupported string type", "compute", """
// gpu-kernel workgroup=64
function k(s: string) { }
""", "unsupported type"),
    ("unsupported Vector type", "compute", """
// gpu-kernel workgroup=64
function k(data: buffer<float>, v: Vector<float>) { }
""", "unsupported type"),
    ("unsupported class", "compute", """
// gpu-kernel workgroup=64
class Thing { }
function k(data: buffer<float>) { }
""", "unsupported top-level"),
    ("write to readonly buffer", "compute", """
// gpu-kernel workgroup=64
function k(readonly data: buffer<float>, n: uint) {
    data[gid()] = 1.0;
}
""", "readonly"),
    ("read from writeonly buffer", "compute", """
// gpu-kernel workgroup=64
function k(writeonly data: buffer<float>, n: uint) {
    let v: float = data[gid()];
}
""", "writeonly"),
    ("unknown builtin", "compute", """
// gpu-kernel workgroup=64
function k(data: buffer<float>, n: uint) {
    let v: uint = thread_id();
}
""", "unknown builtin"),
    ("missing workgroup", "compute", """
// gpu-kernel
function k(data: buffer<float>) { }
""", "workgroup"),
    ("missing directive", "compute", """
function k(data: buffer<float>) { }
""", "missing directive"),
    ("index type mismatch", "compute", """
// gpu-kernel workgroup=64
function k(data: buffer<float>, n: uint) {
    data[1.5] = 0.0;
}
""", "index type mismatch"),
    ("barrier in fragment", "fragment", """
// gpu-fragment
function f(out color: vec4) {
    barrier();
    color = vec4(1.0);
}
""", "compute-only"),
    ("barrier in if", "compute", """
// gpu-kernel workgroup=64
function k(data: buffer<float>, n: uint) {
    if gid() < n {
        barrier();
    }
}
""", "divergent"),
    ("implicit conversion", "compute", """
// gpu-kernel workgroup=64
function k(data: buffer<float>, n: uint) {
    data[gid()] = 1;
}
""", "type mismatch"),
    ("gid in fragment", "fragment", """
// gpu-fragment
function f(out color: vec4) {
    let i: uint = gid();
    color = vec4(1.0);
}
""", "compute-only"),
    ("kind mismatch", "vertex", """
// gpu-kernel workgroup=64
function k(data: buffer<float>) { }
""", "directive declares"),
    ("assign to const", "compute", """
// gpu-kernel workgroup=64
function k(data: buffer<float>, n: uint) {
    const x: float = 1.0;
    x = 2.0;
}
""", "const"),
    ("non-bool condition", "compute", """
// gpu-kernel workgroup=64
function k(data: buffer<float>, n: uint) {
    if n {
        data[0u] = 1.0;
    }
}
""", "bool"),
    ("vertex without position", "vertex", """
// gpu-vertex
function v(out uv: vec2) { uv = vec2(0.0); }
""", "position"),
    ("helper function", "compute", """
// gpu-kernel workgroup=64
function helper(x: float) { }
function k(data: buffer<float>) { }
""", "exactly one function"),
    ("buffer in vertex", "vertex", """
// gpu-vertex
function v(out position: vec4, data: buffer<float>) {
    position = vec4(0.0);
}
""", "compute kernels"),
]


def test_negatives():
    for name, kind, src, needle in NEGATIVES:
        try:
            compile_for(kind, src)
        except GpuKernelError as exc:
            check("negative " + name, needle in str(exc),
                  "message %r lacks %r" % (str(exc), needle))
        else:
            check("negative " + name, False, "compiled but must reject")
    # API-level kind validation.
    try:
        compile_shader("// gpu-vertex\nfunction v(out position: vec4) "
                       "{ position = vec4(0.0); }", "geometry")
        check("negative bad shader kind", False, "compiled but must reject")
    except GpuKernelError as exc:
        check("negative bad shader kind", "kind" in str(exc), str(exc))
    try:
        compile_kernel(12345)
        check("negative non-str source", False, "compiled but must reject")
    except GpuKernelError:
        check("negative non-str source", True)


def test_cli():
    src_path = os.path.join(ROOT, "examples", "gpu", "saxpy.nx")
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "saxpy.spv")
        r = subprocess.run(
            [sys.executable, os.path.join(ROOT, "tools", "gpu_spirv.py"),
             src_path, "-o", out, "--kind", "compute"],
            capture_output=True, text=True, timeout=60)
        check("cli exit 0", r.returncode == 0, r.stderr[:200])
        with open(src_path, encoding="utf-8") as fh:
            expected = compile_kernel(fh.read())
        got = open(out, "rb").read() if os.path.exists(out) else b""
        check("cli bytes == api bytes", got == expected)
        bad = os.path.join(td, "bad.nx")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("function k() { }\n")
        r = subprocess.run(
            [sys.executable, os.path.join(ROOT, "tools", "gpu_spirv.py"),
             bad, "-o", os.path.join(td, "bad.spv")],
            capture_output=True, text=True, timeout=60)
        check("cli rejects invalid nonzero", r.returncode != 0)
        check("cli error located", "directive" in r.stderr, r.stderr[:200])


def main():
    test_corpus()
    test_readonly_decorations()
    test_positives()
    test_negatives()
    test_cli()
    print("item21_spirv_gen: PASS %d FAIL %d" % (PASS, FAIL))
    if VALIDATOR is None:
        print("spirv-val: NOT-RUN (not found via $SPIRV_VAL, PATH, or "
              "~/workspace/toolchains/spirv-tools/; group B provisions, "
              "coordinator reruns)")
    else:
        print("spirv-val: %s --target-env vulkan1.1 on %d modules"
              % (VALIDATOR, VALIDATED))
    if FAILURES:
        print("failures:")
        for f in FAILURES:
            print("  " + f)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
