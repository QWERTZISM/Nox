"""P0.5 adversarial testing: ownership generator + reference model,
malformed-source fuzz, integer boundaries, imports/resource limits and
trusted-length misuse.

Suite mode (default, run from `make test`): fixed seeds, bounded counts,
fast and deterministic. Campaign mode (--campaign): larger counts with
the same seeds extended; still bounded and guarded per case.

Every compiler invocation is guarded: per-case timeout, address-space
and CPU rlimits, no core dumps. A crash, hang, signal death or
nondeterministic result is a failure; a located diagnostic or a clean
accept is a pass for fuzz inputs.

Ownership model: one owner `a` (int[]), views `s`/`t`, optional second
owner `b`. The model implements the documented rules: consumed-state
joins (move/drop normalized), exposure persistence across joins and
loop back edges (P0.1), P0.3 implicit slice shortening only when every
live view is proven dead (no later textual occurrence, past uses
whitelisted, not in a loop), borrow exclusivity, and arm-return
exclusion from joins. The C seed is differentially tested only on the
subset it implements (straight-line move/borrow/slice/exposure and
loop borrow/exposure). Known seed divergences are excluded from the bug count.
"""
import argparse, os, random, re, resource, signal, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []

def guarded(cmd, timeout=10, mem_mb=1536):
    def limits():
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_AS, (mem_mb << 20, mem_mb << 20))
        resource.setrlimit(resource.RLIMIT_CPU, (timeout + 2, timeout + 2))
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                           timeout=timeout, preexec_fn=limits,
                           env=dict(os.environ, NIX_HEAP_LIMIT="4096"))
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return "timeout", "", ""

def fail(kind, detail, src=None):
    failures.append((kind, detail, src))
    print(f"FAIL {kind}: {detail}")
    if src is not None:
        print("----- minimized candidate -----")
        print(src if isinstance(src, str) else repr(src[:400]))
        print("-------------------------------")

# ---------------------------------------------------------------- model
# Statement tuples: (op, ...) with op in OPS below; ("if", cond, then, els),
# ("switch", arms, has_default), ("loop", body), ("borrow", mut, inner),
# ("shadow",), ("return",). Inner borrow ops are plain strings.
class State:
    __slots__ = ("consumed", "exposed", "views", "escaped", "b_consumed",
                 "shadow")
    def __init__(self):
        self.consumed = False; self.exposed = False
        self.views = {"s": [0, -1], "t": [0, -1]}  # [0 unborn 1 live 2 ended, born depth]
        self.escaped = {"s": False, "t": False}
        self.b_consumed = False
        self.shadow = {"s": set(), "t": set()}
    def copy(self):
        s = State(); s.consumed = self.consumed; s.exposed = self.exposed
        s.views = {k: list(v) for k, v in self.views.items()}
        s.escaped = dict(self.escaped)
        s.b_consumed = self.b_consumed
        s.shadow = {k: set(v) for k, v in self.shadow.items()}; return s
    def join_key(self):
        # Exposure is a may-fact: joins take the OR and only a later
        # conflicting operation rejects (probed 0.49).
        return (self.consumed, self.views["s"][0],
                self.views["t"][0], self.b_consumed)

class Reject(Exception):
    pass

class Model:
    """Simulate a statement tree. `order` maps id(stmt) -> (index, text)
    in textual order so P0.3 future-absence can be decided."""
    def __init__(self, stmts, seed=False):
        self.seed = seed
        self.texts = []
        self.index = {}
        def walk(seq):
            for st in seq:
                self.index[id(st)] = len(self.texts)
                self.texts.append(serialize([st]))
                if st[0] == "if":
                    walk(st[2]); walk(st[3])
                elif st[0] == "switch":
                    for arm in st[1]: walk(arm)
                elif st[0] == "loop":
                    walk(st[1])
        walk(stmts)
    def future_occurs(self, stmt, name):
        i = self.index[id(stmt)]
        pat = re.compile(r"\b" + name + r"\b")
        return any(pat.search(t) for t in self.texts[i + 1:])
    def shorten(self, st, state, in_loop):
        """End every live view if P0.3 allows; else Reject."""
        live = [v for v in ("s", "t") if state.views[v][0] == 1]
        if not live:
            return
        if in_loop:
            raise Reject("shortening in loop")
        for v in live:
            if state.escaped[v] or self.future_occurs(st, v):
                raise Reject("view not proven dead")
        for v in live:
            state.views[v][0] = 2
    @staticmethod
    def make_view(state, name, depth, need_owner):
        if need_owner and state.consumed:
            raise Reject("make view of consumed owner")
        status, born = state.views[name]
        if status != 0:
            if depth > born:
                if depth in state.shadow[name]:
                    raise Reject("duplicate shadow binding")
                state.shadow[name].add(depth)
                return  # shadow declaration in a nested block
            raise Reject("duplicate view binding")
        state.views[name] = [1, depth]
    def conflict(self, st, state, in_loop, allow_exposed=False):
        if state.consumed:
            raise Reject("owner consumed")
        if state.exposed and not allow_exposed:
            raise Reject("owner exposed")
        self.shorten(st, state, in_loop)
    def run_seq(self, seq, state, in_loop, depth=0):
        """Returns True if every path returns."""
        for st in seq:
            if self.run_stmt(st, state, in_loop, depth):
                return True
        return False
    def run_stmt(self, st, state, in_loop, depth=0):
        op = st[0]
        if op == "use_owner" or op == "write_owner":
            if state.consumed: raise Reject(op)
        elif op == "use_b":
            if state.b_consumed: raise Reject(op)
        elif op == "drop_b":
            if state.b_consumed: raise Reject(op)
            state.b_consumed = True
        elif op == "borrow_b":
            if state.b_consumed: raise Reject(op)
        elif op in ("use_view", "write_view", "len_view"):
            if state.views[st[1]][0] != 1: raise Reject(op)
        elif op == "make_s":
            self.make_view(state, "s", depth, need_owner=True)
        elif op == "make_t_child":
            if state.views["s"][0] != 1: raise Reject(op)
            self.make_view(state, "t", depth, need_owner=False)
        elif op == "make_t_direct":
            self.make_view(state, "t", depth, need_owner=True)
        elif op == "end_view":
            if state.views[st[1]][0] != 1 or in_loop: raise Reject(op)
            state.views[st[1]][0] = 2
        elif op in ("drop_owner", "move_owner"):
            if in_loop: raise Reject(op + " in loop")
            self.conflict(st, state, in_loop)
            state.consumed = True
        elif op in ("expose", "expose_scoped"):
            if state.consumed: raise Reject(op)
            # Taking the address while a view is live requires the view
            # to be proven dead (frontend), but does not end the view:
            # join state keeps it live on both edges. The C seed has no
            # address-vs-view check (enumerated divergence).
            if not self.seed:
                for v in ("s", "t"):
                    if state.views[v][0] == 1 and (
                            in_loop or state.escaped[v] or
                            self.future_occurs(st, v)):
                        raise Reject("address while view live")
            if op == "expose":
                state.exposed = True
            # scoped restores prior exposure state
        elif op == "addr_view":
            if state.views[st[1]][0] != 1: raise Reject(op)
            state.escaped[st[1]] = True
            state.exposed = True
        elif op == "defer_plain":
            pass
        elif op == "defer_owner":
            if state.consumed: raise Reject(op)
        elif op == "defer_view":
            if state.views[st[1]][0] != 1: raise Reject(op)
        elif op == "shadow_s":
            pass
        elif op == "borrow":
            mut, inner = st[1], st[2]
            self.conflict(st, state, in_loop)
            seen_q = False
            for inner_op in inner:
                if inner_op in ("use_alias",):
                    pass
                elif inner_op == "write_alias":
                    if not mut: raise Reject("write through shared borrow")
                elif inner_op == "nested_shared":
                    if mut: raise Reject("borrow during exclusive borrow")
                elif inner_op == "nested_mut":
                    raise Reject("exclusive borrow inside borrow")
                elif inner_op == "use_owner":
                    if mut: raise Reject("owner during exclusive borrow")
                    if state.consumed: raise Reject(inner_op)
                elif inner_op == "slice_alias":
                    if seen_q: raise Reject("duplicate binding q")
                    seen_q = True
                else:
                    raise AssertionError(inner_op)
        elif op == "if":
            arms = []
            for arm in (st[2], st[3]):
                s2 = state.copy()
                returned = self.run_seq(arm, s2, in_loop, depth + 1)
                self.arm_local(state, s2)
                arms.append((s2, returned))
            return self.join(state, arms)
        elif op == "switch":
            arms = []
            for arm in st[1]:
                s2 = state.copy()
                returned = self.run_seq(arm, s2, in_loop, depth + 1)
                self.arm_local(state, s2)
                arms.append((s2, returned))
            if not st[2]:  # unmatched path keeps entry state
                arms.append((state.copy(), False))
            return self.join(state, arms)
        elif op == "loop":
            entry = state.copy()
            body_state = state.copy()
            self.run_seq(st[1], body_state, True, depth + 1)
            self.arm_local(entry, body_state)
            # Back edge: consumed/views/b must match entry; exposure may
            # be gained only if the body cannot borrow/move/drop the
            # owner on a later iteration (P0.1).
            if (body_state.consumed != entry.consumed or
                    body_state.views != entry.views or
                    body_state.b_consumed != entry.b_consumed):
                raise Reject("loop body changes ownership state")
            if body_state.exposed and not entry.exposed:
                if contains_owner_conflict(st[1]):
                    raise Reject("exposure reaches loop header (P0.1)")
                state.exposed = True
            state.escaped = {k: state.escaped[k] or body_state.escaped[k]
                             for k in state.escaped}
        elif op == "return":
            return True
        elif op == "local_loop":
            pass  # self-contained template, always legal
        else:
            raise AssertionError(op)
        return False
    @staticmethod
    def arm_local(entry, arm_state):
        """Views born inside an arm/loop body are local to it: they are
        cleaned up at arm exit and do not participate in the join."""
        for v in ("s", "t"):
            if arm_state.views[v][1] > entry.views[v][1]:
                arm_state.views[v] = list(entry.views[v])
                arm_state.escaped[v] = entry.escaped[v]
            arm_state.shadow[v] = set(entry.shadow[v])
    def join(self, state, arms):
        live = [s for s, returned in arms if not returned]
        if not live:
            return True
        key = live[0].join_key()
        if any(s.join_key() != key for s in live[1:]):
            raise Reject("inconsistent ownership at join")
        state.consumed = live[0].consumed
        state.exposed = any(s.exposed for s in live)
        state.views = {k: list(v) for k, v in live[0].views.items()}
        state.b_consumed = live[0].b_consumed
        for s in live:
            for k in state.escaped:
                state.escaped[k] = state.escaped[k] or s.escaped[k]
        return False

def contains_owner_conflict(seq):
    for st in seq:
        if st[0] in ("borrow", "drop_owner", "move_owner"):
            return True
        if st[0] == "if" and (contains_owner_conflict(st[2]) or
                              contains_owner_conflict(st[3])):
            return True
        if st[0] == "switch" and any(contains_owner_conflict(a) for a in st[1]):
            return True
        if st[0] == "loop" and contains_owner_conflict(st[1]):
            return True
    return False

_move_counter = [0]
def serialize(seq):
    out = []
    for st in seq:
        op = st[0]
        if op == "use_owner": out.append("print(a[0]);")
        elif op == "write_owner": out.append("a[0]=3;")
        elif op == "use_b": out.append("print(b[0]);")
        elif op == "drop_b": out.append("drop(b);")
        elif op == "borrow_b": out.append("borrow b as w{print(w[0]);}")
        elif op == "use_view": out.append(f"print({st[1]}[0]);")
        elif op == "write_view": out.append(f"{st[1]}[0]=4;")
        elif op == "len_view": out.append(f"print(len({st[1]}));")
        elif op == "make_s": out.append("let s=slice(a,0,2);")
        elif op == "make_t_child": out.append("let t=slice(s,0,1);")
        elif op == "make_t_direct": out.append("let t=slice(a,0,1);")
        elif op == "end_view": out.append(f"end_view({st[1]});")
        elif op == "drop_owner": out.append("drop(a);")
        elif op == "move_owner":
            _move_counter[0] += 1
            out.append(f"let m{_move_counter[0]}=move a;"
                       f"print(len(m{_move_counter[0]}));")
        elif op == "expose": out.append("unsafe{let p=&a[0];*p=9;}")
        elif op == "expose_scoped": out.append("unsafe scoped{let p=&a[0];*p=9;}")
        elif op == "addr_view": out.append(f"unsafe{{let p=&{st[1]}[0];*p=6;}}")
        elif op == "defer_plain": out.append("defer print(1);")
        elif op == "defer_owner": out.append("defer print(a[0]);")
        elif op == "defer_view": out.append(f"defer print({st[1]}[0]);")
        elif op == "shadow_s": out.append("if true {let s:int[]=alloc(1);print(s[0]);}")
        elif op == "borrow":
            inner = {"use_alias": "print(v[0]);", "write_alias": "v[0]=5;",
                     "nested_shared": "borrow a as w{print(w[0]);}",
                     "nested_mut": "borrow_mut a as w{w[0]=5;}",
                     "use_owner": "print(a[0]);",
                     "slice_alias": "let q=slice(v,0,1);print(q[0]);"}
            kw = "borrow_mut" if st[1] else "borrow"
            out.append(f"{kw} a as v{{" + "".join(inner[i] for i in st[2]) + "}")
        elif op == "if":
            out.append(f"if {st[1]} {{" + serialize(st[2]) + "}else {" +
                       serialize(st[3]) + "}")
        elif op == "switch":
            arms = st[1]; parts = ["switch 1 {"]
            for i, arm in enumerate(arms):
                if st[2] and i == len(arms) - 1:
                    parts.append("default:{" + serialize(arm) + "}")
                else:
                    parts.append(f"case {i+1}:{{" + serialize(arm) + "}")
            parts.append("}")
            out.append("".join(parts))
        elif op == "loop":
            out.append("for i in range(0,2){" + serialize(st[1]) + "}")
        elif op == "return": out.append("return;")
        elif op == "local_loop":
            out.append("for j in range(0,3){let c:int[]=alloc(1);"
                       "if j==1 {drop(c);continue;}print(c[0]);}")
        else:
            raise AssertionError(op)
    return "".join(out)

PLAIN_OPS = (["use_owner"] * 3 + ["write_owner", "use_b", "borrow_b"] +
             ["use_view"] * 3 + ["write_view", "len_view"] +
             ["make_s"] * 2 + ["make_t_child", "make_t_direct", "end_view",
             "drop_owner", "move_owner", "drop_b", "expose",
             "expose_scoped", "addr_view", "defer_plain", "defer_owner",
             "defer_view", "shadow_s", "local_loop"])
SEED_OPS = (["use_owner"] * 3 + ["write_owner"] + ["use_view"] * 3 +
            ["write_view", "len_view"] + ["make_s"] * 2 +
            ["make_t_child", "make_t_direct", "move_owner", "expose",
            "addr_view", "shadow_s"])

def gen_stmt(rng, depth, seed_subset=False):
    r = rng.random()
    if not seed_subset and depth < 2 and r < 0.16:
        return ("if", rng.choice(["true", "false"]),
                gen_seq(rng, depth + 1, rng.randint(0, 3)),
                gen_seq(rng, depth + 1, rng.randint(0, 3)))
    if not seed_subset and depth < 2 and r < 0.23:
        n = rng.randint(2, 3)
        return ("switch", [gen_seq(rng, depth + 1, rng.randint(0, 3))
                           for _ in range(n)], rng.random() < 0.7)
    if depth < 2 and r < 0.31:
        body = gen_seq(rng, depth + 1, rng.randint(1, 3), seed_subset)
        return ("loop", body)
    if r < 0.40:
        inner = [rng.choice(["use_alias", "write_alias", "nested_shared",
                             "nested_mut", "use_owner", "slice_alias"])
                 for _ in range(rng.randint(1, 2))]
        return ("borrow", rng.random() < 0.5, inner)
    ops = SEED_OPS if seed_subset else PLAIN_OPS
    op = rng.choice(ops)
    if op in ("use_view", "write_view", "len_view", "end_view",
              "addr_view", "defer_view"):
        return (op, rng.choice(["s", "t"]))
    return (op,)

def gen_seq(rng, depth, n, seed_subset=False):
    return [gen_stmt(rng, depth, seed_subset) for _ in range(n)]

def gen_program(rng, seed_subset=False):
    stmts = gen_seq(rng, 0, rng.randint(2, 7), seed_subset)
    if not seed_subset and rng.random() < 0.18:
        # arm-return / final return inside a function wrapper
        stmts = stmts + [("return",)]
        wrapper = rng.choice(["function f():void{", "function f<T>(x:T):void{"])
        call = "f<int>(42);" if "<T>" in wrapper else "f();"
        body = serialize(stmts)
        src = wrapper + "let a:int[]=alloc(2);a[0]=7;let b:int[]=alloc(1);" \
              + body + "}" + call + "print(0);"
        return stmts, src
    src = "let a:int[]=alloc(2);a[0]=7;let b:int[]=alloc(1);" + \
          serialize(stmts) + "print(0);"
    return stmts, src

def model_accepts(stmts, seed=False):
    try:
        Model(stmts, seed=seed).run_seq(stmts, State(), False)
        return True
    except Reject:
        return False

def ownership_campaign(rng, cases, run_subset, seed_cases, work):
    global checks
    stats = {"accept": 0, "reject": 0, "ran": 0, "seed": 0}
    coverage = {}
    def tally(seq):
        for st in seq:
            coverage[st[0]] = coverage.get(st[0], 0) + 1
            if st[0] == "if":
                tally(st[2]); tally(st[3])
            elif st[0] == "switch":
                for arm in st[1]: tally(arm)
            elif st[0] == "loop":
                tally(st[1])
            elif st[0] == "borrow":
                for inner in st[2]:
                    k = "borrow_inner:" + inner
                    coverage[k] = coverage.get(k, 0) + 1
    src_path = work / "own.nx"; exe_path = work / "own"
    for i in range(cases):
        # Balance accept/reject: 2/5 of cases resample (model only, no
        # compiler) for a model-accept, 1/5 for a model-reject.
        want = True if i % 5 < 2 else (False if i % 5 == 2 else None)
        for _ in range(300):
            stmts, src = gen_program(rng)
            expected = model_accepts(stmts)
            if want is None or expected == want:
                break
        src_path.write_text(src + "\n")
        rc, out, err = guarded([FRONTEND, "check", str(src_path)])
        checks += 1
        if rc not in (0, 1):
            fail("ownership-crash", f"case {i} rc={rc}", src); continue
        if (rc == 0) != expected:
            fail("ownership-divergence",
                 f"case {i} model={'accept' if expected else 'reject'} "
                 f"frontend rc={rc} err={(out+err).strip().splitlines()[:1]}", src)
            continue
        stats["accept" if expected else "reject"] += 1
        tally(stmts)
        if expected and stats["ran"] < run_subset:
            exe_path.unlink(missing_ok=True)
            rc, out, err = guarded([FRONTEND, "build", str(src_path),
                                    "--audit-heap", "-o", str(exe_path)])
            checks += 1
            if rc != 0:
                fail("ownership-build", f"case {i} rc={rc} {err[:200]}", src)
                continue
            rc, out, err = guarded([str(exe_path)])
            checks += 1
            if rc != 0 or "0 live blocks, 0 live bytes" not in err:
                fail("ownership-heap-audit",
                     f"case {i} rc={rc} err={(out+err).strip()[:200]}", src)
                continue
            stats["ran"] += 1
    for i in range(seed_cases):
        want = True if i % 5 < 2 else (False if i % 5 == 2 else None)
        for _ in range(300):
            stmts, src = gen_program(rng, seed_subset=True)
            expected = model_accepts(stmts, seed=True)
            if want is None or expected == want:
                break
        src_path.write_text(src + "\n")
        rc, out, err = guarded([SEED, "check", str(src_path)])
        checks += 1
        if rc not in (0, 1):
            fail("seed-crash", f"case {i} rc={rc}", src); continue
        if (rc == 0) != expected:
            fail("seed-divergence",
                 f"case {i} model={'accept' if expected else 'reject'} "
                 f"seed rc={rc} err={(out+err).strip().splitlines()[:1]}", src)
            continue
        stats["seed"] += 1
    stats["coverage"] = dict(sorted(coverage.items()))
    return stats

# ---------------------------------------------------------------- fuzz
def fuzz_campaign(rng, cases, seed_cases, work):
    global checks
    corpus = []
    for name in ("ownership39.nx", "demo.nx", "mini_loans.nx",
                 "mini_control.nx", "mini_generic_records.nx"):
        p = ROOT / "examples" / name
        if p.exists():
            corpus.append(p.read_bytes())
    corpus.append(b"let a:int[]=alloc(2);let s=slice(a,0,2);"
                  b"borrow a as v{print(v[0]);}end_view(s);drop(a);")
    corpus.append(b"function f<T>(x:T):T{return x;}print(f<int>(42));"
                  b"switch 1 {case 1:{print(1);}default:{print(2);}}")
    stats = {"accept": 0, "reject": 0, "seed": 0}
    path = work / "fuzz.nx"
    for i in range(cases + seed_cases):
        data = bytearray(rng.choice(corpus))
        for _ in range(rng.randint(1, 4)):
            kind = rng.random()
            if not data:
                break
            pos = rng.randrange(len(data))
            if kind < 0.3:
                data[pos] = rng.randrange(256)
            elif kind < 0.5:
                del data[pos:pos + rng.randint(1, 20)]
            elif kind < 0.7:
                data[pos:pos] = bytes(rng.randrange(256)
                                       for _ in range(rng.randint(1, 12)))
            elif kind < 0.85:
                data = data[:pos]
            else:
                span = data[pos:pos + rng.randint(1, 30)]
                at = rng.randrange(len(data) + 1)
                data[at:at] = span
        path.write_bytes(bytes(data))
        exe = FRONTEND if i < cases else SEED
        rc, out, err = guarded([exe, "check", str(path)], timeout=6)
        checks += 1
        if rc not in (0, 1):
            fail("fuzz-crash", f"case {i} exe={exe} rc={rc}", bytes(data))
            continue
        if rc == 1 and "error" not in out+err:
            fail("fuzz-no-diagnostic", f"case {i} exe={exe}", bytes(data))
            continue
        if i < cases:
            stats["accept" if rc == 0 else "reject"] += 1
            if i % 4 == 0:  # determinism spot-check
                rc2, out2, err2 = guarded([exe, "check", str(path)], timeout=6)
                checks += 1
                if (rc2, err2) != (rc, err):
                    fail("fuzz-nondeterministic", f"case {i}", bytes(data))
        else:
            stats["seed"] += 1
    return stats

# ---------------------------------------------------------------- integers
def int_campaign(work):
    global checks
    stats = {"batch": 0, "trap": 0}
    lines, expected = [], []
    def val(typ, v):
        bits = int(typ[1:]); signed = typ[0] == "i"
        v %= 1 << bits
        if signed and v >= 1 << (bits - 1):
            v -= 1 << bits
        return v
    rng = random.Random(20261218)
    for typ in ("i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64"):
        bits = int(typ[1:]); signed = typ[0] == "i"
        lo = -(1 << (bits - 1)) if signed else 0
        hi = (1 << (bits - 1)) - 1 if signed else (1 << bits) - 1
        # i64/u64 literals print as long long; keep batch to <=32-bit
        # plus boundary prints for 64-bit handled below.
        for _ in range(6):
            x = rng.randint(max(lo, -1000), min(hi, 1000))
            y = rng.randint(1, 97) * rng.choice([1, -1]) if signed \
                else rng.randint(1, 97)
            for op in ("+", "-", "*", "/", "%", "&", "|", "^"):
                if op == "*" and abs(x * y) > hi:
                    continue
                if op in "+-" and not (lo <= (x + y if op == "+" else x - y) <= hi):
                    continue
                if signed and x == lo and y == -1 and op in "/%":
                    continue
                r = {"+" : x + y, "-": x - y, "*": x * y,
                     "/": int(x / y) if (x % y == 0 or (x < 0) == (y < 0))
                          else -(abs(x) // abs(y)),
                     "%": x - (abs(x) // abs(y)) * (1 if (x < 0) == (y < 0) else -1) * y
                          if False else (abs(x) % abs(y)) * (1 if x >= 0 else -1),
                     "&": x & y, "|": x | y, "^": x ^ y}[op]
                lines.append(f"if true {{let x:{typ}={x};let y:{typ}={y};print(x{op}y);}}")
                expected.append(str(val(typ, r)))
            sh = rng.randint(0, bits - 1)
            lines.append(f"if true {{let x:{typ}={x};print(x<<{sh});print(x>>{sh});}}")
            expected.append(str(val(typ, x << sh)))
            expected.append(str(val(typ, x >> sh)))
    src = work / "ints.nx"; exe = work / "ints"
    src.write_text("".join(lines) + "\n")
    exe.unlink(missing_ok=True)
    rc, out, err = guarded([FRONTEND, "build", str(src), "-o", str(exe)])
    checks += 1
    if rc != 0:
        fail("int-batch-build", (out+err)[:300], src.read_text()[:400])
    else:
        rc, out, err = guarded([str(exe)])
        checks += 1
        got = out.strip().splitlines()
        if got != expected:
            for i, (g, e) in enumerate(zip(got, expected)):
                if g != e:
                    fail("int-batch", f"line {i} got {g} want {e} src={lines[i//1] if i < len(lines) else '?'}")
                    break
            if len(got) != len(expected):
                fail("int-batch", f"{len(got)} lines vs {len(expected)}")
        else:
            stats["batch"] = len(expected)
    traps = ["print(1/0);", "print(1%0);",
             "let x:i8=127;print(x+1);", "let x:i8=-128;print(x-1);",
             "let x:u8=255;print(x+1);", "let x:u8=0;print(x-1);",
             "let x:i32=2147483647;print(x+1);",
             "let x:i64=9223372036854775807;print(x+1);",
             "print(9223372036854775807+1);",
             "print((-9223372036854775807-1)/-1);",
             "print((-9223372036854775807-1)%-1);",
             "let x:i8=100;print(x*3);", "let x:u32=4294967295;print(x*2);"]
    for t in traps:
        src.write_text(t + "\n")
        exe.unlink(missing_ok=True)
        rc, out, err = guarded([FRONTEND, "build", str(src), "-o", str(exe)])
        checks += 1
        if rc != 0:
            # compile-time rejection is also a deterministic outcome
            stats["trap"] += 1
            continue
        rc, out, err = guarded([str(exe)])
        checks += 1
        if rc == 0:
            fail("int-trap-missing", f"{t} ran rc=0 out={out!r}", t)
        else:
            stats["trap"] += 1
    return stats

# ---------------------------------------------------------------- structured
def structured_campaign(work):
    """Deterministic malformed / boundary / import / trusted-length cases.
    Each entry: (name, files dict, main file, exe, args, expected rc class)
    rc class: 0 accept, 1 reject, 'any' clean either way."""
    global checks
    B = "let a:int[]=alloc(2);"
    cases = []
    def one(name, src, rc, exe=FRONTEND, args=("check",)):
        cases.append((name, {"t.nx": src}, "t.nx", exe, args, rc))
    one("nul-byte", "print(1);\x00print(2);", 1)
    one("invalid-utf8", b"print(\xff\xfe);", 1)
    one("unterminated-string", 'print("abc);', 1)
    one("unterminated-comment", "/* abc print(1);", 1)
    one("unterminated-brace", "if true {print(1);", 1)
    one("extra-brace", "print(1);}", 1)
    one("deep-paren-200", "print(" + "(" * 200 + "1" + ")" * 200 + ");", 1)
    one("deep-paren-50", "print(" + "(" * 50 + "1" + ")" * 50 + ");", 0)
    one("deep-if-150", "".join("if true {" for _ in range(150)) +
        "print(1);" + "}" * 150, 1)
    one("deep-if-40", "".join("if true {" for _ in range(40)) +
        "print(1);" + "}" * 40, 0)
    one("deep-call-150", "function f(x:int):int{return x;}print(" +
        "f(" * 150 + "1" + ")" * 150 + ");", 1)
    one("huge-ident", "let " + "x" * 100000 + "=1;print(1);", 0)
    one("huge-literal", "print(" + "9" * 10000 + ");", 1)
    one("huge-string", 'print("' + "a" * 200000 + '");', 0)
    one("empty", "", 0)
    one("only-comment", "// nothing\n// more\n", 0)
    one("block-comment", "/* block */ print(1);", 1)
    one("crlf", "print(1);\r\nprint(2);\r\n", 0)
    one("bom", "\ufeffprint(1);", 1)
    # guard budgets (0.47, raised x4 in 0.107): bindings/body, enums, interfaces, callbacks
    one("bindings-8192", "function f():void{" +
        "".join(f"let v{i}=1;" for i in range(8192)) + "}f();", "any")
    one("bindings-9000", "function f():void{" +
        "".join(f"let v{i}=1;" for i in range(9000)) + "}f();", 1)
    one("enums-32769", "".join(f"enum E{i}{{A}}\n" for i in range(32769)) +
        "print(1);", 1)
    one("enums-100", "".join(f"enum E{i}{{A}}\n" for i in range(100)) +
        "print(1);", 0)
    one("interfaces-32769",
        "".join(f"interface I{i} {{ function m():void; }}\n"
                for i in range(32769)) + "print(1);", 1)
    one("callbacks-65537",
        "".join(f"callback C{i}(x:int):int;\n" for i in range(65537)) +
        "print(1);", 1)
    # 600 distinct class specializations: accepted (the 512 emitted
    # generic-instance budget is not triggered by this shape; recorded
    # as a probe, not a budget boundary).
    types = ["i8","i16","i32","i64","u8","u16","u32","u64","bool",
             "float","double","string"]
    combos = [f"Pair<{a},{b}>" for a in types for b in types]
    combos += [f"Pair<Pair<{a},{b}>,{c}>" for a in types[:6]
               for b in types[:6] for c in types[:6]]
    one("specializations-600",
        "struct Pair<A,B> { first:A; second:B; }\n"
        "class G<T> { public let v:int; public constructor(){self.v=1;} "
        "public function get():int{return self.v;} }\n" +
        "".join(f"let g{i}=G<{t}>();print(g{i}.get());\n"
                for i, t in enumerate(combos[:600])), 0)
    # trusted-length misuse boundaries
    one("text-byte-exact", 'let s="abc";print(text_byte(s,2,3));', 0)
    one("text-byte-understate-oob", 'let s="abc";print(text_byte(s,2,2));', 0)
    one("reserved-text-byte",
        "function text_byte(a:int,b:int,c:int):int{return a;}", 1)
    one("reserved-text-part",
        "function text_part(a:int,b:int,c:int,d:int):int{return a;}", 1)
    one("reserved-text-join",
        "function text_join(a:int,b:int,c:int,d:int):int{return a;}", 1)
    one("reserved-seed", "function text_byte(a:int,b:int,c:int):int{return a;}",
        1, exe=SEED)
    one("text-part-lib", 'function f():int{let s="abc";'
        'print(text_part(s,0,2,3));return 1;}', 1, args=("lib",))
    one("text-byte-lib", 'function f():int{let s="abc";'
        'return (int)text_byte(s,1,3);}', 0, args=("lib",))
    one("text-byte-freestanding", 'function f():int{let s="abc";'
        'return (int)text_byte(s,1,3);}', 0,
        args=("obj", "--freestanding", "--target", "x86_64"))
    deep = "int"
    for _ in range(40):
        deep = f"Box<{deep}>"
    one("deep-generic-40",
        "class Box<T> { public let v:int; "
        "public constructor(){self.v=1;} }\n"
        f"let x={deep}();print(1);", 1)
    # P0.1 regression (minimized corpus anchor)
    one("p01-loop-exposure", B + "for i in range(0,2){"
        "borrow a as v{print(v[0]);}unsafe{let p=&a[0];*p=42;}continue;}", 1)
    one("p01-seed", B + "for i in range(0,2){"
        "borrow a as v{print(v[0]);}unsafe{let p=&a[0];*p=42;}continue;}",
        1, exe=SEED)
    # imports: chain, cycle, missing, diamond, module cap
    chain = {}
    for i in range(300):
        chain[f"m{i}.nx"] = (f'import "m{i+1}.nx";\n' if i < 299 else "") + \
                            f"function f{i}():int{{return {i};}}\n"
    cases.append(("import-chain-300", chain, "m0.nx", FRONTEND,
                  ("check",), 1))
    chain10 = {}
    for i in range(10):
        chain10[f"m{i}.nx"] = (f'import "m{i+1}.nx";\n' if i < 9 else "") + \
                              f"function f{i}():int{{return {i};}}\n"
    chain10["m0.nx"] += "print(f9());\n"
    cases.append(("import-chain-10", chain10, "m0.nx", FRONTEND,
                  ("check",), 0))
    cases.append(("import-cycle", {"a.nx": 'import "b.nx";print(1);',
                                   "b.nx": 'import "a.nx";'},
                  "a.nx", FRONTEND, ("check",), 1))
    cases.append(("import-self", {"a.nx": 'import "a.nx";print(1);'},
                  "a.nx", FRONTEND, ("check",), 1))
    cases.append(("import-missing", {"a.nx": 'import "nope.nx";print(1);'},
                  "a.nx", FRONTEND, ("check",), 1))
    cases.append(("import-diamond",
                  {"a.nx": 'import "b.nx";import "c.nx";print(fb()+fc());',
                   "b.nx": 'import "d.nx";function fb():int{return fd();}',
                   "c.nx": 'import "d.nx";function fc():int{return fd();}',
                   "d.nx": "function fd():int{return 1;}"},
                  "a.nx", FRONTEND, ("check",), 0))
    stats = {"cases": 0}
    for name, files, main, exe, args, want in cases:
        d = work / ("case_" + name)
        d.mkdir(exist_ok=True)
        for fn, content in files.items():
            if isinstance(content, bytes):
                (d / fn).write_bytes(content)
            else:
                (d / fn).write_text(content)
        cmd = [exe, args[0], str(d / main)] + list(args[1:])
        if args[0] in ("lib", "obj"):
            cmd += ["-o", str(d / "out.o")]
        # The 20s guard is a CPU budget; wall time under host
        # load 6-12 stretches a 5.5s case past it. Scale the
        # wall timeout by measured load (cap 10x), reported;
        # verdict/memory assertions unchanged.
        try: load1 = float(open("/proc/loadavg").read().split()[0])
        except Exception: load1 = 1.0
        wall_timeout = int(20 * max(1.0, min(10.0, load1)))
        if wall_timeout > 20:
            print(f"structured {name} load1={load1:.2f} wall_timeout={wall_timeout}s")
        rc, out, err = guarded(cmd, timeout=wall_timeout, mem_mb=2048)
        checks += 1
        stats["cases"] += 1
        if rc not in (0, 1):
            fail("structured-crash", f"{name} rc={rc} err={(out+err)[:200]}")
        elif want != "any" and rc != want:
            fail("structured-verdict",
                 f"{name} rc={rc} want={want} err={(out+err).strip()[:200]}")
        elif rc == 1 and "error" not in out+err:
            fail("structured-no-diagnostic", name)
    # trusted-length under-state must trap at runtime, exact must run
    for name, src, want_rc in (
            ("text-byte-understate-run",
             'let s="abc";print(text_byte(s,2,2));', "trap"),
            ("text-byte-exact-run",
             'let s="abc";print(text_byte(s,2,3));', 0),
            ("text-part-understate-run",
             'let s="abc";print(text_part(s,0,3,2));', "trap"),
            ("text-join-exact-run",
             'let s="abc";print(text_join(s,3,s,3));', 0)):
        p = work / "tl.nx"; p.write_text(src + "\n")
        (work / "tl").unlink(missing_ok=True)
        rc, out, err = guarded([FRONTEND, "build", str(p), "-o",
                                str(work / "tl")])
        checks += 1
        if rc != 0:
            fail("trusted-length-build", f"{name} rc={rc} {(out+err)[:200]}", src)
            continue
        rc, out, err = guarded([str(work / "tl")])
        checks += 1
        if want_rc == "trap" and rc == 0:
            fail("trusted-length-no-trap", f"{name} out={out!r}", src)
        if want_rc == 0 and rc != 0:
            fail("trusted-length-run", f"{name} rc={rc}", src)
        stats["cases"] += 1
    return stats

def corpus_campaign(work):
    """Minimized regression corpus: tests/adversarial_corpus/*.nx with
    manifest.tsv rows: file <tab> frontend-rc <tab> note."""
    global checks
    corpus = ROOT / "tests" / "adversarial_corpus"
    stats = {"cases": 0}
    manifest = corpus / "manifest.tsv"
    if not manifest.exists():
        return stats
    for line in manifest.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fn, want, note = line.split("\t", 2)
        rc, out, err = guarded([FRONTEND, "check", str(corpus / fn)])
        checks += 1
        stats["cases"] += 1
        if rc != int(want):
            fail("corpus", f"{fn} rc={rc} want={want} ({note}) "
                           f"err={(out+err).strip()[:200]}")
    return stats

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--campaign", action="store_true",
                    help="larger bounded campaign (not run by make test)")
    ap.add_argument("--seed", type=int, default=20261218)
    args = ap.parse_args()
    if args.campaign:
        own, run_subset, seed_own = 4000, 300, 1500
        fuzz, seed_fuzz = 6000, 2000
    else:
        own, run_subset, seed_own = 300, 40, 200
        fuzz, seed_fuzz = 400, 150
    rng = random.Random(args.seed)
    with tempfile.TemporaryDirectory(prefix="nx-adv-") as td:
        work = Path(td)
        s1 = ownership_campaign(rng, own, run_subset, seed_own, work)
        print(f"ownership: {s1}")
        s2 = fuzz_campaign(rng, fuzz, seed_fuzz, work)
        print(f"fuzz: {s2}")
        s3 = int_campaign(work)
        print(f"integers: {s3}")
        s4 = structured_campaign(work)
        print(f"structured: {s4}")
        s5 = corpus_campaign(work)
        print(f"corpus: {s5}")
    if failures:
        print(f"adversarial: {len(failures)} FAILURES in {checks} checks")
        return 1
    print(f"adversarial: {checks} checks passed")
    return 0

if __name__ == "__main__":
    sys.exit(main())
