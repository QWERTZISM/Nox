#!/usr/bin/env python3
"""Compiler crash-fuzz + C-seed/self-host differential harness (plan P1/P2).

Deterministic (seeded) subprocess-isolated campaign. Each input runs under a
timeout; outcomes classified accept / diagnostic / crash(signal) / hang.
No compiler is modified; failures are written out for minimization/reporting.

Usage:
  fuzz_compiler.py fuzz  --tree TREE --out DIR [--seed-inputs N] [--self-inputs N]
  fuzz_compiler.py diff  --tree TREE --out DIR [--programs N] [--executed N]
"""
import argparse, collections, hashlib, json, os, random, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

ENV_EXTRA = {"LD_LIBRARY_PATH": os.path.expanduser(
    "~/workspace/llvm-local/root/usr/lib/x86_64-linux-gnu")}

SEED_PROGRAMS = [
    'print(42);\n',
    'let x:int=3;\nlet y:int=4;\nprint(x*y+1);\n',
    'function fib(n:long long):long long { if n<2 { return n; } return fib(n-1)+fib(n-2); }\nprint(fib(10));\n',
    'struct P { x:int; y:int; }\nlet p=P(2,3);\nprint(p.x+p.y);\n',
    'enum E { A, B, C }\nlet e=E.B;\nswitch e { case E.A: { print(1); } case E.B, E.C: { print(2); } }\n',
    'let s="hello";\nprint(s);\nfor i in range(0,5) { print(i); }\n',
    'let a:double=1.5;\nprint(a*2.0);\nlet b:bool=true;\nprint(b);\n',
    'let xs:int[3]=[1,2,3];\nprint(xs[0]+xs[2]);\n',
    'function add(a:int,b:int):int { return a+b; }\nprint(add(20,22));\n',
    'let i:int=0;\nwhile i<3 { i=i+1; }\nprint(i);\n',
]

def run_one(argv, timeout, cwd):
    env = dict(os.environ); env.update(ENV_EXTRA)
    t0 = time.time()
    try:
        p = subprocess.run(argv, cwd=cwd, env=env, timeout=timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        rc = p.returncode
        cls = "accept" if rc == 0 else ("crash" if rc < 0 or rc >= 128 else "diagnostic")
        return cls, rc, p.stdout[:4096], p.stderr[:4096], time.time() - t0
    except subprocess.TimeoutExpired as e:
        return "hang", None, (e.stdout or b"")[:4096], (e.stderr or b"")[:4096], time.time() - t0
    except OSError as e:
        return "spawn_error", None, b"", str(e).encode(), time.time() - t0

# ---------------- P1 input generation ----------------

def gen_fuzz_inputs(rng, n):
    """Yield (category, bytes). Deterministic given rng."""
    toks = [b"let", b"function", b"print", b"if", b"while", b"struct", b"enum",
            b"return", b"int", b"long long", b"string", b"bool", b"switch",
            b"case", b"defer", b"move", b"borrow", b"closure", b"import",
            b"(", b")", b"{", b"}", b"[", b"]", b";", b":", b"=", b"+", b"-",
            b"*", b"/", b"%", b"<", b">", b"==", b"!=", b"&&", b"||", b".",
            b",", b"42", b"0x1F", b"1.5", b'"str"', b"'a'", b"x", b"true"]
    cats = ["random_bytes", "invalid_utf8", "nul", "huge_token", "unterminated",
            "grammar_mutation", "truncation", "deep_nesting", "token_soup",
            "boundary_literal"]
    for i in range(n):
        cat = cats[i % len(cats)]
        if cat == "random_bytes":
            data = bytes(rng.randrange(256) for _ in range(rng.randrange(0, 512)))
        elif cat == "invalid_utf8":
            base = bytearray(rng.choice(SEED_PROGRAMS).encode())
            for _ in range(rng.randrange(1, 8)):
                if base:
                    base[rng.randrange(len(base))] = rng.choice(
                        [0xFF, 0xFE, 0x80, 0xC3, 0x28, 0xED, 0xA0, 0xF5])
            data = bytes(base)
        elif cat == "nul":
            base = bytearray(rng.choice(SEED_PROGRAMS).encode())
            for _ in range(rng.randrange(1, 6)):
                base.insert(rng.randrange(len(base) + 1), 0)
            data = bytes(base)
        elif cat == "huge_token":
            kind = rng.randrange(4)
            if kind == 0:
                data = b"let " + b"a" * rng.randrange(1000, 60000) + b":int=1;\nprint(1);\n"
            elif kind == 1:
                data = b"print(" + b"9" * rng.randrange(100, 5000) + b");\n"
            elif kind == 2:
                data = b'print("' + b"x" * rng.randrange(1000, 60000) + b'");\n'
            else:
                data = b"//" + b"c" * rng.randrange(1000, 60000) + b"\nprint(1);\n"
        elif cat == "unterminated":
            data = rng.choice([
                b'print("abc', b"print('a", b"/* comment", b"let x:int=(1+",
                b"function f():int { return 1;", b'print(f"x{1");',
                b"struct P { x:int;", b'print("a\\', b"let s=\"\xe2\x82\";\n",
                b"/* /* /*", b"print(1); /* tail"])
        elif cat == "grammar_mutation":
            base = bytearray(rng.choice(SEED_PROGRAMS).encode())
            for _ in range(rng.randrange(1, 10)):
                op = rng.randrange(4)
                if not base:
                    break
                pos = rng.randrange(len(base))
                if op == 0:
                    base[pos] = rng.randrange(32, 127)
                elif op == 1:
                    del base[pos:pos + rng.randrange(1, 12)]
                elif op == 2:
                    base[pos:pos] = rng.choice(toks) + b" "
                else:
                    seg = bytes(base[pos:pos + rng.randrange(1, 20)])
                    base[pos:pos] = seg
            data = bytes(base)
        elif cat == "truncation":
            base = rng.choice(SEED_PROGRAMS).encode()
            data = base[:rng.randrange(len(base) + 1)]
        elif cat == "deep_nesting":
            d = rng.choice([10, 50, 100, 500, 2000, 10000])
            kind = rng.randrange(4)
            if kind == 0:
                data = b"print(" + b"(" * d + b"1" + b")" * d + b");\n"
            elif kind == 1:
                data = b"let x:int=" + b"-" * d + b"1;\nprint(x);\n"
            elif kind == 2:
                data = b"if true { " * d + b"print(1);" + b" }" * d + b"\n"
            else:
                data = b"print(" + b"1+" * d + b"1);\n"
        elif cat == "token_soup":
            data = b" ".join(rng.choice(toks) for _ in range(rng.randrange(1, 120))) + b"\n"
        else:  # boundary_literal
            lit = rng.choice(["2147483647", "2147483648", "-2147483648", "-2147483649",
                              "9223372036854775807", "9223372036854775808",
                              "18446744073709551615", "18446744073709551616",
                              "0xFFFFFFFFFFFFFFFF", "0b11111111111111111111111111111111",
                              "1e999", "1e-999", "0.1", "127", "128", "255", "256"])
            ty = rng.choice(["int", "long long", "unsigned int", "unsigned long long",
                             "char", "unsigned char", "short", "double", "float"])
            data = f"let x:{ty}={lit};\nprint(x);\n".encode()
        yield cat, data

DRIVER_CASES = [
    ["check"], ["check", "/nonexistent/nope.nx"], ["bogus", "x.nx"],
    ["check", "--bogus-flag", "x.nx"], ["build", "x.nx"],
    ["check", "/tmp"], ["--cpu", "bogus", "check", "x.nx"],
    ["check", "x.nx", "--target", "bogus"], ["", ""], ["check", ""],
    ["check", "x.txt"], ["ir", "/dev/null"], ["check", "/dev/null"],
    ["check", "x.nx", "-O9"], ["build", "x.nx", "-o", "/nonexistent-dir/o"],
]
IR_CASES = [b"", b"not llvm ir\n", b"define i32 @main() { ret i32 0 }\n",
            b"\x00\x01\x02", b"define i32 @main() {\n ret i32",
            b"declare i32 @printf(ptr, ...)\n" * 200,
            b"target triple = \"x86_64\"\ndefine void @f() { unreachable }\n"]

def fuzz_campaign(tree, out, seed_n, self_n, rng_seed=20261225):
    tree, out = os.path.abspath(tree), os.path.abspath(out)
    os.makedirs(os.path.join(out, "failures"), exist_ok=True)
    rng = random.Random(rng_seed)
    inputs = list(gen_fuzz_inputs(rng, max(seed_n, self_n)))
    results = {"seed": collections.Counter(), "self": collections.Counter(),
               "by_category": collections.defaultdict(collections.Counter)}
    manifest, failures = [], []
    jobs = []
    for idx, (cat, data) in enumerate(inputs[:seed_n]):
        jobs.append(("seed", idx, cat, data))
    for idx, (cat, data) in enumerate(inputs[:self_n]):
        jobs.append(("self", idx, cat, data))

    def work(job):
        who, idx, cat, data = job
        path = os.path.join(out, f"tmp_{who}_{idx % 2}.nx")
        with open(path, "wb") as f:
            f.write(data)
        exe = os.path.join(tree, "nixc" if who == "seed" else "nxc-self")
        cls, rc, so, se, dt = run_one([exe, "check", path], 3.0, tree)
        return who, idx, cat, data, cls, rc, se, dt

    # 2 workers, each pinned to its own tmp file slot by idx parity is not
    # guaranteed; use per-thread files instead via lock-free unique names.
    def work2(job):
        who, idx, cat, data = job
        path = os.path.join(out, f"tmp_{who}_{idx}.nx")
        with open(path, "wb") as f:
            f.write(data)
        exe = os.path.join(tree, "nixc" if who == "seed" else "nxc-self")
        cls, rc, so, se, dt = run_one([exe, "check", path], 3.0, tree)
        os.unlink(path)
        return who, idx, cat, data, cls, rc, se, dt

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=2) as ex:
        for who, idx, cat, data, cls, rc, se, dt in ex.map(work2, jobs):
            results[who][cls] += 1
            results["by_category"][f"{who}:{cat}"][cls] += 1
            manifest.append({"who": who, "idx": idx, "cat": cat, "cls": cls,
                             "rc": rc, "sha256": hashlib.sha256(data).hexdigest(),
                             "len": len(data)})
            if cls in ("crash", "hang", "spawn_error"):
                fp = os.path.join(out, "failures", f"{who}_{idx}_{cat}.nx")
                with open(fp, "wb") as f:
                    f.write(data)
                failures.append({"who": who, "idx": idx, "cat": cat, "cls": cls,
                                 "rc": rc, "path": fp,
                                 "stderr": se.decode("utf-8", "replace")[:500]})
    # driver-flag fuzz (both) + malformed IR
    driver = collections.Counter(); driver_fail = []
    for who, exe_name in (("seed", "nixc"), ("self", "nxc-self")):
        for args in DRIVER_CASES:
            cls, rc, so, se, dt = run_one([os.path.join(tree, exe_name)] + args, 3.0, tree)
            driver[f"{who}:{cls}"] += 1
            if cls in ("crash", "hang"):
                driver_fail.append({"who": who, "args": args, "cls": cls, "rc": rc})
    ir = collections.Counter(); ir_fail = []
    for i, data in enumerate(IR_CASES):
        p = os.path.join(out, "tmp_ir.ll")
        with open(p, "wb") as f:
            f.write(data)
        cls, rc, so, se, dt = run_one(
            [os.path.join(tree, "ir-object"), p, os.path.join(out, "tmp_ir.o")], 5.0, tree)
        ir[cls] += 1
        if cls in ("crash", "hang"):
            ir_fail.append({"idx": i, "cls": cls, "rc": rc})
    summary = {"seed_inputs": seed_n, "self_inputs": self_n,
               "seed": dict(results["seed"]), "self": dict(results["self"]),
               "by_category": {k: dict(v) for k, v in sorted(results["by_category"].items())},
               "driver": dict(driver), "driver_failures": driver_fail,
               "ir_object": dict(ir), "ir_failures": ir_fail,
               "failures": failures, "wall_s": round(time.time() - t0, 1),
               "rng_seed": rng_seed,
               "corpus_sha256": hashlib.sha256(
                   "".join(m["sha256"] for m in manifest).encode()).hexdigest()}
    with open(os.path.join(out, "fuzz_manifest.json"), "w") as f:
        json.dump({"summary": summary, "manifest": manifest}, f, indent=1)
    return summary

# ---------------- P2 differential ----------------

def gen_program(rng, idx):
    """Return (kind, source). kind: valid | mutated | frontend_only"""
    a, b, c = rng.randrange(-50, 51), rng.randrange(1, 20), rng.randrange(0, 100)
    kind_roll = rng.random()
    templates = [
        f"let x:int={a};\nlet y:int={b};\nprint(x+y);\nprint(x*y);\nprint(x-y);\n",
        f"let x:long long={a*1000};\nprint(x/{b});\nprint(x%{b});\n",
        f"function f(n:int):int {{ if n<=1 {{ return 1; }} return n*f(n-1); }}\nprint(f({rng.randrange(0,10)}));\n",
        f"let s:int=0;\nfor i in range(0,{b}) {{ s=s+i; }}\nprint(s);\n",
        f"let i:int=0;\nlet s:int=0;\nwhile i<{b} {{ s=s+i*i; i=i+1; }}\nprint(s);\n",
        f"struct P {{ x:int; y:int; }}\nlet p=P({a},{c});\nprint(p.x+p.y);\nprint(p.x-p.y);\n",
        f"enum E {{ A, B, C }}\nlet e=E.{rng.choice(['A','B','C'])};\nswitch e {{ case E.A: {{ print(1); }} case E.B: {{ print(2); }} case E.C: {{ print(3); }} }}\n",
        f"let xs:int[4]=[{a},{b},{c},7];\nprint(xs[0]+xs[1]+xs[2]+xs[3]);\n",
        f"let x:double={a}.5;\nprint(x*2.0);\nprint(x/2.0);\n",
        f'let s="n={a}";\nprint(s);\nprint(s=="n={a}");\n',
        f"let x:int={a};\nif x>0 {{ print(1); }} else {{ if x<0 {{ print(-1); }} else {{ print(0); }} }}\n",
        f"let x:unsigned int={c};\nprint(x+{b});\nprint((long long)x);\n",
        f"function g(a:int,b:int):int {{ return a*{b}+b; }}\nprint(g({a},{c}));\n",
        f"let x:bool={str(a>0).lower()};\nprint(x);\nprint(!x);\n",
        f"let x:int={a};\nprint(x<<2);\nprint(x>>1);\nprint(x&15);\nprint(x|16);\n",
        f"const k:int={c};\nprint(k+1);\nprint(k*2);\n",
        f"let x:char='A';\nprint(x);\nprint((int)x+1);\n",
        f"print({a}, {b}, {c});\nprint(\"sum\", {a}+{b});\n",
        f"let x:int={a};\ndefer print(x);\nprint(0);\n",
        f"for i in range(0,10) {{ if i=={b%10} {{ continue; }} if i==9 {{ break; }} print(i); }}\n",
    ]
    if kind_roll < 0.08:  # documented frontend-only (SEMANTICS S9)
        src = rng.choice([
            f'print(f"v={{{a}}}");\n',
            'import "std/vector.nx";\nlet xs=[1,2,3];\nprint(xs.length());\n',
            f'let x:int={a};\nlet f=closure [copy x:int] ():int {{ return x; }};\nprint(f());\n',
        ])
        return "frontend_only", src
    src = rng.choice(templates)
    if kind_roll < 0.55:
        return "valid", src
    # mutation of a valid program
    mut = rng.randrange(8)
    if mut == 0:
        src = src.replace("int", rng.choice(["string", "bool", "double", "nosuchtype"]), 1)
    elif mut == 1:
        src = src + f"print(undefined_name_{idx});\n"
    elif mut == 2:
        src = src.replace(str(a), rng.choice(["2147483648", "99999999999999999999999", '"s"']), 1)
    elif mut == 3:
        lines = src.splitlines(True)
        if len(lines) > 1:
            del lines[rng.randrange(len(lines))]
        src = "".join(lines)
    elif mut == 4:
        src = src + src.splitlines(True)[0]  # duplicate first decl/statement
    elif mut == 5:
        src = src.replace("+", rng.choice(["+", "-", "*", "/", "==", "<", "&&"]), 1)
    elif mut == 6:
        src = src.rstrip()[:-1] + "\n"  # drop final ; or }
    else:
        src = src.replace("print", rng.choice(["print", "prnit", "panic", "assert"]), 1)
    return "mutated", src

FRONTEND_MARKERS = ['f"', "closure", "[1,2,3]", "std/vector", "std/outcome",
                    "Result<", "label ", "goto ", "asm_", "impl "]

def diff_campaign(tree, out, n, executed_n, rng_seed=20261226):
    tree, out = os.path.abspath(tree), os.path.abspath(out)
    os.makedirs(os.path.join(out, "failures"), exist_ok=True)
    rng = random.Random(rng_seed)
    # imports resolve relative to the source file; link tree std/ into out/
    link = os.path.join(out, "std")
    if not os.path.lexists(link):
        os.symlink(os.path.join(tree, "std"), link)
    progs = [gen_program(rng, i) for i in range(n)]

    def check(job):
        idx, kind, src = job
        path = os.path.join(out, f"tmp_diff_{idx}.nx")
        with open(path, "w") as f:
            f.write(src)
        out_r = {}
        for who, exe in (("seed", "nixc"), ("self", "nxc-self")):
            cls, rc, so, se, dt = run_one([os.path.join(tree, exe), "check", path], 3.0, tree)
            out_r[who] = (cls, rc, se.decode("utf-8", "replace")[:300])
        os.unlink(path)
        return idx, kind, src, out_r

    agree = collections.Counter(); disagreements = []; accepted = []
    manifest = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=2) as ex:
        for idx, kind, src, r in ex.map(check, [(i, k, s) for i, (k, s) in enumerate(progs)]):
            s_acc = r["seed"][0] == "accept"; f_acc = r["self"][0] == "accept"
            manifest.append({"idx": idx, "kind": kind, "seed": r["seed"][0],
                             "self": r["self"][0], "seed_rc": r["seed"][1],
                             "self_rc": r["self"][1],
                             "sha256": hashlib.sha256(src.encode()).hexdigest()})
            if r["seed"][0] in ("crash", "hang") or r["self"][0] in ("crash", "hang"):
                agree[f"{kind}:compiler_failure"] += 1
                fp = os.path.join(out, "failures", f"diff_{idx}_failure.nx")
                with open(fp, "w") as f:
                    f.write(src)
                disagreements.append({"idx": idx, "kind": kind, "class": "compiler_failure",
                                      "seed": r["seed"], "self": r["self"], "path": fp})
            elif s_acc == f_acc:
                agree[f"{kind}:{'both_accept' if s_acc else 'both_reject'}"] += 1
                if s_acc:
                    accepted.append((idx, src))
            else:
                documented = kind == "frontend_only" or any(m in src for m in FRONTEND_MARKERS)
                cls = "documented_seed_limitation" if documented else "unexplained"
                agree[f"{kind}:disagree_{cls}"] += 1
                fp = os.path.join(out, "failures", f"diff_{idx}_{cls}.nx")
                with open(fp, "w") as f:
                    f.write(src)
                disagreements.append({"idx": idx, "kind": kind, "class": cls,
                                      "seed": r["seed"], "self": r["self"], "path": fp})
    # executed subset: build+run with both compilers, compare stdout/exit
    exec_res = collections.Counter(); exec_fail = []
    for idx, src in accepted[:executed_n]:
        path = os.path.join(out, f"tmp_exec_{idx}.nx")
        with open(path, "w") as f:
            f.write(src)
        runs = {}
        for who, exe in (("seed", "nixc"), ("self", "nxc-self")):
            binp = os.path.join(out, f"tmp_exec_{idx}_{who}")
            cls, rc, so, se, dt = run_one(
                [os.path.join(tree, exe), "build", path, "-o", binp], 10.0, tree)
            if cls != "accept":
                runs[who] = ("build_" + cls, rc, se.decode("utf-8", "replace")[:200])
                continue
            cls2, rc2, so2, se2, dt2 = run_one([binp], 3.0, tree)
            runs[who] = (rc2, so2.decode("utf-8", "replace"),
                         re.sub(r"at .*", "at <loc>", se2.decode("utf-8", "replace"))[:200])
            if os.path.exists(binp):
                os.unlink(binp)
        os.unlink(path)
        if runs["seed"] == runs["self"]:
            exec_res["agree"] += 1
        else:
            exec_res["disagree"] += 1
            fp = os.path.join(out, "failures", f"exec_{idx}.nx")
            with open(fp, "w") as f:
                f.write(src)
            exec_fail.append({"idx": idx, "seed": str(runs["seed"])[:300],
                              "self": str(runs["self"])[:300], "path": fp})
    total = n
    both = sum(v for k, v in agree.items() if "both_" in k)
    summary = {"programs": n, "agree_counts": dict(agree),
               "agreement_pct": round(100.0 * both / total, 2) if total else 0,
               "disagreements": disagreements,
               "executed": sum(exec_res.values()), "exec_counts": dict(exec_res),
               "exec_failures": exec_fail, "accepted_both": len(accepted),
               "wall_s": round(time.time() - t0, 1), "rng_seed": rng_seed,
               "corpus_sha256": hashlib.sha256(
                   "".join(m["sha256"] for m in manifest).encode()).hexdigest()}
    with open(os.path.join(out, "diff_manifest.json"), "w") as f:
        json.dump({"summary": summary, "manifest": manifest}, f, indent=1)
    return summary

def minimize(tree, out, path, who, cls_want):
    """Line/byte delta-debug preserving failure class. Returns minimized path."""
    data = open(path, "rb").read()
    exe = os.path.join(tree, "nixc" if who == "seed" else "nxc-self")
    tmp = os.path.join(out, "tmp_min.nx")
    def fails(d):
        with open(tmp, "wb") as f:
            f.write(d)
        cls, rc, so, se, dt = run_one([exe, "check", tmp], 3.0, tree)
        return cls == cls_want
    if not fails(data):
        return None
    chunk = max(1, len(data) // 2)
    while chunk >= 1:
        i = 0; progressed = False
        while i < len(data):
            cand = data[:i] + data[i + chunk:]
            if cand and fails(cand):
                data = cand; progressed = True
            else:
                i += chunk
        if not progressed:
            chunk //= 2
    mp = os.path.join(out, "minimized", os.path.basename(path))
    os.makedirs(os.path.dirname(mp), exist_ok=True)
    with open(mp, "wb") as f:
        f.write(data)
    return mp

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["fuzz", "diff"])
    ap.add_argument("--tree", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed-inputs", type=int, default=5000)
    ap.add_argument("--self-inputs", type=int, default=500)
    ap.add_argument("--programs", type=int, default=2000)
    ap.add_argument("--executed", type=int, default=100)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.mode == "fuzz":
        s = fuzz_campaign(a.tree, a.out, a.seed_inputs, a.self_inputs)
    else:
        s = diff_campaign(a.tree, a.out, a.programs, a.executed)
    print(json.dumps(s, indent=1, default=str)[:6000])
    return 0

if __name__ == "__main__":
    sys.exit(main())
