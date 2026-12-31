#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""F1 IR translator: real frontend IR text -> rinstr tuples.

Split out of f1_refine.py (structure guard: source files <1200
lines); f1_refine.py re-exports these names, so existing callers
(tools/check_ir.py via f1_refine) are unchanged. Canonicalization
rules are documented in f1_refine.py's module docstring. This is
unproved Python: a wrong mapping could void a per-program
verdict, controlled by round-trip re-emission and mutant checks
in f1_refine.py (see formal/rocq/TRUSTED_BASE.md).
"""
import re

ARRAY_SLOT = 1000
REASON_BY_STRING = {
    "arithmetic overflow": "POverflow",
    "division by zero": "PDivByZero",
    "division overflow": "PDivOverflow",
    "index out of bounds": "PIndexOutOfBounds",
    "explicit panic": "PExplicit",
}
STRING_BY_REASON = {v: k for k, v in REASON_BY_STRING.items()}


class TranslatorError(Exception):
    pass


# ---------------- IR translator ----------------
# rinstr tuples mirror the Coq constructors; rval = ("RReg",id) |
# ("RLit",n); register-only args are plain ids (int).
OPND = r"(%[\w.]+|-?\d+)"
RE_STR_CONST = re.compile(
    r'^@([\w.]+) = private constant \[\d+ x i8\] c"(.*)"$')
RE_SITE_CONST = re.compile(
    r'^@([\w.]+) = private constant \{ptr,ptr,i64,i64,ptr\} '
    r'\{ptr @([\w.]+), ptr @[\w.]+, i64 -?\d+, i64 -?\d+, '
    r'ptr @[\w.]+\}$')
RE_LABEL = re.compile(r"^([\w.]+):$")
RE_ALLOCA_INT = re.compile(r"^(%[\w.]+) = alloca i32$")
RE_ALLOCA_ARR = re.compile(r"^(%[\w.]+) = alloca \[(\d+) x i32\]$")
RE_PANIC_CALL = re.compile(
    r"^call void @(Nox\.panic|Nox\.panic_swallowed)"
    r"\(ptr @([\w.]+), ptr (?:null|@[\w.]+)\)$")


def _decode_cstr(s):
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and i + 2 < len(s) + 1 and \
                re.match(r"[0-9A-Fa-f]{2}", s[i + 1:i + 3]):
            out.append(chr(int(s[i + 1:i + 3], 16)))
            i += 3
        else:
            out.append(s[i])
            i += 1
    return "".join(out).rstrip("\x00")


def panic_site_reasons(text):
    """site name -> panic_reason ctor, via @nix.panic.strJ constants."""
    strs = {}
    for line in text.splitlines():
        m = RE_STR_CONST.match(line.strip())
        if m:
            strs[m.group(1)] = _decode_cstr(m.group(2))
    sites = {}
    for line in text.splitlines():
        m = RE_SITE_CONST.match(line.strip())
        if m:
            reason_str = strs.get(m.group(2))
            if reason_str not in REASON_BY_STRING:
                raise TranslatorError(
                    f"unknown panic reason string {reason_str!r} "
                    f"at @{m.group(1)}")
            sites[m.group(1)] = REASON_BY_STRING[reason_str]
    return sites


def main_region(lines):
    """(start, end) line indices of @main body, end exclusive at '}'."""
    start = None
    for i, line in enumerate(lines):
        if line.startswith("define i32 @main("):
            start = i
            break
    if start is None:
        raise TranslatorError("no define i32 @main found")
    for j in range(start + 1, len(lines)):
        if lines[j] == "}":
            return start, j
    raise TranslatorError("unterminated @main")


def split_blocks(lines):
    """[(label or None, [instr lines])] in file order."""
    blocks, label, cur = [], None, []
    for line in lines:
        s = line.strip()
        m = RE_LABEL.match(s)
        if m:
            blocks.append((label, cur))
            label, cur = m.group(1), []
        elif s:
            cur.append(s)
    blocks.append((label, cur))
    return blocks


def translate_ir(text):
    """Real IR text -> rinstr list.  Raises TranslatorError on
    anything outside the F1 subset."""
    sites = panic_site_reasons(text)
    lines = text.splitlines()
    start, end = main_region(lines)
    blocks = split_blocks(lines[start + 1:end])

    # locate alloc block; flow = entry + ok* before it, panic after
    alloc_idx = None
    for i, (label, _) in enumerate(blocks):
        if label == "alloc":
            alloc_idx = i
            break
    if alloc_idx is None:
        raise TranslatorError("no alloc block in @main")

    slot_canon, slot_arr_len = {}, {}
    int_rank, arr_rank = 0, 0
    for line in blocks[alloc_idx][1]:
        m = RE_ALLOCA_INT.match(line)
        if m:
            slot_canon[m.group(1)] = int_rank
            int_rank += 1
            continue
        m = RE_ALLOCA_ARR.match(line)
        if m:
            canon = ARRAY_SLOT + arr_rank
            arr_rank += 1
            slot_canon[m.group(1)] = canon
            slot_arr_len[canon] = int(m.group(2))
            continue
        if line == "br label %entry":
            continue
        raise TranslatorError(f"unknown alloc instruction: {line!r}")

    # panic blocks: exactly nix.panic[_swallowed] + unreachable
    panic_blocks = {}      # label -> ("panic", reason) | ("swallowed",)
    for label, body in blocks[alloc_idx + 1:]:
        if label is None or not label.startswith("panic"):
            raise TranslatorError(f"unexpected block after alloc: "
                                  f"{label!r}")
        if len(body) != 2 or body[1] != "unreachable":
            raise TranslatorError(
                f"panic block {label} shape is not "
                f"nix.panic + unreachable: {body!r}")
        m = RE_PANIC_CALL.match(body[0])
        if not m:
            raise TranslatorError(
                f"panic block {label} call shape: {body[0]!r}")
        if m.group(1) == "nix.panic_swallowed":
            panic_blocks[label] = ("swallowed",)
        else:
            if m.group(2) not in sites:
                raise TranslatorError(
                    f"panic block {label}: unknown site @{m.group(2)}")
            panic_blocks[label] = ("panic", sites[m.group(2)])

    # flow lines: entry + ok* blocks in order (labels validated)
    flow = []
    seen_entry = False
    for label, body in blocks[:alloc_idx]:
        if label is None:
            if body != ["br label %alloc"]:
                raise TranslatorError(f"unexpected pre-entry block: "
                                      f"{body!r}")
            continue
        if label == "entry":
            seen_entry = True
        elif not re.fullmatch(r"ok\d+", label):
            raise TranslatorError(f"unexpected flow label {label!r}")
        flow.extend(body)
    if not seen_entry:
        raise TranslatorError("no entry block in @main")
    if flow[:2] != ["store i32 %argc, ptr @args.count",
                    "store ptr %argv, ptr @args.data"]:
        raise TranslatorError("entry does not start with argc/argv "
                              f"stores: {flow[:2]!r}")
    flow = flow[2:]

    regs = {}              # %name -> sequential id

    def define(name):
        if name in regs:
            raise TranslatorError(f"register redefined: {name}")
        regs[name] = len(regs)
        return regs[name]

    def reg_id(name):
        if name not in regs:
            raise TranslatorError(f"use of undefined register {name}")
        return regs[name]

    def rval(op):
        if op.startswith("%"):
            return ("RReg", reg_id(op))
        return ("RLit", int(op))

    def slot_id(name):
        if name not in slot_canon:
            raise TranslatorError(f"unknown slot {name}")
        return slot_canon[name]

    instrs = []
    i = 0
    while i < len(flow):
        line = flow[i]
        i += 1
        m = re.fullmatch(rf"store i32 {OPND}, ptr (%[\w.]+)", line)
        if m:
            instrs.append(("IStore", slot_id(m.group(2)),
                           rval(m.group(1))))
            continue
        m = re.fullmatch(
            r"store \[(\d+) x i32\] zeroinitializer, ptr (%[\w.]+)",
            line)
        if m:
            canon = slot_id(m.group(2))
            if slot_arr_len.get(canon) != int(m.group(1)):
                raise TranslatorError(
                    f"array zero len {m.group(1)} != alloca len "
                    f"{slot_arr_len.get(canon)} for {m.group(2)}")
            instrs.append(("IArrayZero", canon, int(m.group(1))))
            continue
        m = re.fullmatch(
            rf"(%[\w.]+) = getelementptr i32, ptr (%[\w.]+), "
            rf"i64 (\d+)", line)
        if m:                       # array header gep + store lit
            gep = define(m.group(1))
            if i >= len(flow):
                raise TranslatorError("header gep at end of flow")
            m2 = re.fullmatch(
                rf"store i32 (-?\d+), ptr {re.escape(m.group(1))}",
                flow[i])
            if not m2:
                raise TranslatorError(
                    f"header gep not followed by store lit: "
                    f"{flow[i]!r}")
            i += 1
            instrs.append(("IArrayStoreLit", gep, slot_id(m.group(2)),
                           int(m.group(3)), int(m2.group(1))))
            continue
        m = re.fullmatch(
            rf"(%[\w.]+) = getelementptr inbounds i32, "
            rf"ptr (%[\w.]+), i64 {OPND}", line)
        if m:                       # index gep + load
            gep = define(m.group(1))
            a = rval(m.group(3))
            if i >= len(flow):
                raise TranslatorError("index gep at end of flow")
            m2 = re.fullmatch(
                rf"(%[\w.]+) = load i32, ptr {re.escape(m.group(1))}",
                flow[i])
            if not m2:
                raise TranslatorError(
                    f"index gep not followed by load: {flow[i]!r}")
            i += 1
            instrs.append(("IArrayLoad", gep, define(m2.group(1)),
                           slot_id(m.group(2)), a))
            continue
        m = re.fullmatch(r"(%[\w.]+) = load i32, ptr @args\.exit",
                         line)
        if m:
            if i >= len(flow) or \
                    flow[i] != f"ret i32 {m.group(1)}":
                raise TranslatorError(
                    "exitcode load not followed by ret")
            i += 1
            instrs.append(("IRet",))
            continue
        m = re.fullmatch(r"(%[\w.]+) = load i32, ptr (%[\w.]+)", line)
        if m:
            instrs.append(("ILoad", define(m.group(1)),
                           slot_id(m.group(2))))
            continue
        m = re.fullmatch(
            rf"(%[\w.]+) = call \{{i32,i1\}} "
            rf"@llvm\.s(add|sub|mul)\.with\.overflow\.i32"
            rf"\(i32 {OPND}, i32 {OPND}\)", line)
        if m:
            op = {"add": "OAdd", "sub": "OSub", "mul": "OMul"}[m.group(2)]
            a, b = rval(m.group(3)), rval(m.group(4))
            instrs.append(("IOverflow", op, define(m.group(1)), a, b))
            continue
        m = re.fullmatch(
            r"(%[\w.]+) = extractvalue \{i32,i1\} (%[\w.]+), ([01])",
            line)
        if m:
            pair = reg_id(m.group(2))
            ctor = "IExtractVal" if m.group(3) == "0" \
                else "IExtractFlag"
            instrs.append((ctor, define(m.group(1)), pair))
            continue
        m = re.fullmatch(
            r"br i1 (%[\w.]+), label %([\w.]+), label %(ok\d+)"
            r"(?:, !prof !\{.*\})?", line)
        if m:
            flag = reg_id(m.group(1))
            target = panic_blocks.get(m.group(2))
            if target is None:
                raise TranslatorError(
                    f"branch to non-panic block %{m.group(2)}")
            if target[0] == "swallowed":
                instrs.append(("IBranchPanicSwallowed", flag))
            else:
                instrs.append(("IBranchPanic", flag, target[1]))
            continue
        m = re.fullmatch(r"br label %(ok\d+)", line)
        if m:                       # dropped panic branch mutant
            continue
        m = re.fullmatch(
            rf"(%[\w.]+) = icmp eq i32 {OPND}, (-?\d+)", line)
        if m:
            a = rval(m.group(2))
            instrs.append(("IIcmpEqLit", define(m.group(1)), a,
                           int(m.group(3))))
            continue
        m = re.fullmatch(
            rf"(%[\w.]+) = icmp uge i64 {OPND}, (-?\d+)", line)
        if m:
            a = rval(m.group(2))
            instrs.append(("IIcmpUgeLit", define(m.group(1)), a,
                           int(m.group(3))))
            continue
        m = re.fullmatch(r"(%[\w.]+) = and i1 (%[\w.]+), (%[\w.]+)",
                         line)
        if m:
            a, b = reg_id(m.group(2)), reg_id(m.group(3))
            instrs.append(("IAnd", define(m.group(1)), a, b))
            continue
        m = re.fullmatch(
            rf"(%[\w.]+) = (sdiv|srem) i32 {OPND}, {OPND}", line)
        if m:
            a, b = rval(m.group(3)), rval(m.group(4))
            ctor = "ISdiv" if m.group(2) == "sdiv" else "ISrem"
            instrs.append((ctor, define(m.group(1)), a, b))
            continue
        m = re.fullmatch(
            rf"(%[\w.]+) = (add|sub|mul) i32 {OPND}, {OPND}", line)
        if m:                       # wrapping mutant
            a, b = rval(m.group(3)), rval(m.group(4))
            ctor = {"add": "IAddWrap", "sub": "ISubWrap",
                    "mul": "IMulWrap"}[m.group(2)]
            instrs.append((ctor, define(m.group(1)), a, b))
            continue
        m = re.fullmatch(
            r"(%[\w.]+) = sext i32 (%[\w.]+) to i64", line)
        if m:
            src = reg_id(m.group(2))
            v = define(m.group(1))
            if i < len(flow) and flow[i] == (
                    f"call i32 (ptr, ...) @printf(ptr @fmt, "
                    f"i64 {m.group(1)})"):
                i += 1
                instrs.append(("ISextPrint", v, src))
            else:
                instrs.append(("ISext", v, src))
            continue
        m = re.fullmatch(
            r"call i32 \(ptr, \.\.\.\) @printf\(ptr @fmt, "
            r"i64 (-?\d+)\)", line)
        if m:
            instrs.append(("IPrintLit", int(m.group(1))))
            continue
        m = RE_PANIC_CALL.match(line)
        if m:                       # explicit panic in flow
            if i >= len(flow) or flow[i] != "unreachable":
                raise TranslatorError(
                    "panic call in flow not followed by unreachable")
            i += 1
            if m.group(1) == "nix.panic_swallowed":
                instrs.append(("IPanicSwallowed",))
            else:
                if m.group(2) not in sites:
                    raise TranslatorError(
                        f"panic call unknown site @{m.group(2)}")
                instrs.append(("IPanicCall", sites[m.group(2)]))
            continue
        raise TranslatorError(f"unknown instruction: {line!r}")
    return instrs


# ---------------- canonical IR emitter (round-trip) ----------------
def emit_canonical_ir(instrs):
    """rinstr list -> IR text that translate_ir maps back to the
    identical rinstr list.  Requires dense register ids in
    definition order (true of translator output on genuine IR;
    mutants that drop a definition leave gaps and are excluded)."""
    int_slots, arr_lens = set(), {}
    reasons = []
    for ins in instrs:
        k = ins[0]
        if k in ("IStore", "ILoad"):
            s = ins[1] if k == "IStore" else ins[2]
            if s < ARRAY_SLOT:
                int_slots.add(s)
        elif k == "IArrayZero":
            arr_lens[ins[1]] = ins[2]
        elif k in ("IArrayStoreLit", "IArrayLoad"):
            s = ins[2] if k == "IArrayStoreLit" else ins[3]
            arr_lens.setdefault(s, 1)
        elif k in ("IBranchPanic", "IPanicCall"):
            if ins[-1] not in reasons:
                reasons.append(ins[-1])
    if any(ins[0] in ("IBranchPanicSwallowed", "IPanicSwallowed")
           for ins in instrs) and "POverflow" not in reasons:
        reasons.append("POverflow")   # dummy site for swallowed
    max_int = max(int_slots) if int_slots else -1

    def opnd(a):
        return f"%r{a[1]}" if a[0] == "RReg" else str(a[1])

    def site(reason):
        return f"@nix.panic.site{reasons.index(reason)}"

    flow, panic_blocks = [], []
    for ins in instrs:
        k, a = ins[0], ins[1:]
        if k == "IStore":
            flow.append(f"store i32 {opnd(a[1])}, ptr %slot{a[0]}")
        elif k == "ILoad":
            flow.append(f"%r{a[0]} = load i32, ptr %slot{a[1]}")
        elif k == "IOverflow":
            fn = {"OAdd": "sadd", "OSub": "ssub", "OMul": "smul"}[a[0]]
            flow.append(
                f"%r{a[1]} = call {{i32,i1}} "
                f"@llvm.{fn}.with.overflow.i32"
                f"(i32 {opnd(a[2])}, i32 {opnd(a[3])})")
        elif k in ("IExtractVal", "IExtractFlag"):
            idx = 0 if k == "IExtractVal" else 1
            flow.append(f"%r{a[0]} = extractvalue {{i32,i1}} "
                        f"%r{a[1]}, {idx}")
        elif k in ("IBranchPanic", "IBranchPanicSwallowed"):
            n = len(panic_blocks)
            flow.append(
                f"br i1 %r{a[0]}, label %panic{n}, label %ok{n}, "
                f'!prof !{{!"branch_weights", i32 1, i32 1000}}')
            flow.append(f"ok{n}:")
            if k == "IBranchPanic":
                call = (f"call void @nix.panic(ptr {site(a[1])}, "
                        f"ptr null)")
            else:
                call = ("call void @nix.panic_swallowed"
                        f"(ptr {site('POverflow')}, ptr null)")
            panic_blocks.append([f"panic{n}:", call, "unreachable"])
        elif k == "IIcmpEqLit":
            flow.append(f"%r{a[0]} = icmp eq i32 {opnd(a[1])}, {a[2]}")
        elif k == "IIcmpUgeLit":
            flow.append(f"%r{a[0]} = icmp uge i64 {opnd(a[1])}, {a[2]}")
        elif k == "IAnd":
            flow.append(f"%r{a[0]} = and i1 %r{a[1]}, %r{a[2]}")
        elif k in ("ISdiv", "ISrem"):
            op = "sdiv" if k == "ISdiv" else "srem"
            flow.append(f"%r{a[0]} = {op} i32 {opnd(a[1])}, "
                        f"{opnd(a[2])}")
        elif k in ("IAddWrap", "ISubWrap", "IMulWrap"):
            op = {"IAddWrap": "add", "ISubWrap": "sub",
                  "IMulWrap": "mul"}[k]
            flow.append(f"%r{a[0]} = {op} i32 {opnd(a[1])}, "
                        f"{opnd(a[2])}")
        elif k == "ISext":
            flow.append(f"%r{a[0]} = sext i32 %r{a[1]} to i64")
        elif k == "ISextPrint":
            flow.append(f"%r{a[0]} = sext i32 %r{a[1]} to i64")
            flow.append(f"call i32 (ptr, ...) @printf(ptr @fmt, "
                        f"i64 %r{a[0]})")
        elif k == "IArrayZero":
            flow.append(f"store [{a[1]} x i32] zeroinitializer, "
                        f"ptr %slot{a[0]}")
        elif k == "IArrayStoreLit":
            flow.append(f"%r{a[0]} = getelementptr i32, "
                        f"ptr %slot{a[1]}, i64 {a[2]}")
            flow.append(f"store i32 {a[3]}, ptr %r{a[0]}")
        elif k == "IArrayLoad":
            flow.append(f"%r{a[0]} = getelementptr inbounds i32, "
                        f"ptr %slot{a[2]}, i64 {opnd(a[3])}")
            flow.append(f"%r{a[1]} = load i32, ptr %r{a[0]}")
        elif k == "IPrintLit":
            flow.append(f"call i32 (ptr, ...) @printf(ptr @fmt, "
                        f"i64 {a[0]})")
        elif k == "IPanicCall":
            flow.append(f"call void @nix.panic(ptr {site(a[0])}, "
                        f"ptr null)")
            flow.append("unreachable")
        elif k == "IPanicSwallowed":
            flow.append("call void @nix.panic_swallowed"
                        f"(ptr {site('POverflow')}, ptr null)")
            flow.append("unreachable")
        elif k == "IRet":
            flow.append("%exitcode = load i32, ptr @args.exit")
            flow.append("ret i32 %exitcode")
        else:
            raise ValueError(f"unknown rinstr {ins!r}")

    lines = ["define i32 @main(i32 %argc, ptr %argv) {",
             "br label %alloc", "entry:",
             "store i32 %argc, ptr @args.count",
             "store ptr %argv, ptr @args.data"] + flow + ["alloc:"]
    for s in sorted(arr_lens):
        lines.append(f"%slot{s} = alloca [{arr_lens[s]} x i32]")
    for s in range(max_int + 1):
        lines.append(f"%slot{s} = alloca i32")
    lines.append("br label %entry")
    for blk in panic_blocks:
        lines.extend(blk)
    lines.append("}")
    # panic string/site constants (reason string is field 0)
    lines.append('@nix.panic.strF = private constant [5 x i8] '
                 'c"f1.nx\\00"')
    lines.append('@nix.panic.strM = private constant [5 x i8] '
                 'c"main\\00"')
    for idx, reason in enumerate(reasons):
        s = STRING_BY_REASON[reason]
        lines.append(
            f"@nix.panic.str{idx} = private constant "
            f"[{len(s) + 1} x i8] c\"{s}\\00\"")
        lines.append(
            f"@nix.panic.site{idx} = private constant "
            f"{{ptr,ptr,i64,i64,ptr}} {{ptr @nix.panic.str{idx}, "
            f"ptr @nix.panic.strF, i64 1, i64 1, "
            f"ptr @nix.panic.strM}}")
    return "\n".join(lines) + "\n"


def defined_regs(instrs):
    """Register ids defined by instrs, in definition order."""
    out = []
    for ins in instrs:
        k = ins[0]
        if k == "ILoad":
            out.append(ins[1])
        elif k == "IOverflow":
            out.append(ins[2])
        elif k in ("IExtractVal", "IExtractFlag", "IIcmpEqLit",
                   "IIcmpUgeLit", "IAnd", "ISdiv", "ISrem",
                   "IAddWrap", "ISubWrap", "IMulWrap", "ISext",
                   "ISextPrint", "IArrayStoreLit"):
            out.append(ins[1])
        elif k == "IArrayLoad":
            out.extend([ins[1], ins[2]])
    return out


# ---------------- textual mutants ----------------
def make_mutants(ir_text, defer_ids):
    """Applicable mutants: {class: mutated IR text}.  Each mutates
    the first applicable site in @main; applicability is checked
    textually here and by translation in the harness."""
    lines = ir_text.splitlines()
    start, end = main_region(lines)
    out = {}

    def emit(mut_lines):
        return "\n".join(mut_lines) + "\n"

    # wrapping: overflow call -> plain add/sub/mul on the pair reg
    for i in range(start, end):
        m = re.fullmatch(
            rf"(%[\w.]+) = call \{{i32,i1\}} "
            rf"@llvm\.s(add|sub|mul)\.with\.overflow\.i32"
            rf"\(i32 {OPND}, i32 {OPND}\)", lines[i].strip())
        if m:
            mut = list(lines)
            mut[i] = (f"{m.group(1)} = {m.group(2)} i32 "
                      f"{m.group(3)}, {m.group(4)}")
            out["wrapping"] = emit(mut)
            break
    # dropped panic branch: conditional -> unconditional to ok
    for i in range(start, end):
        m = re.fullmatch(
            r"br i1 %[\w.]+, label %panic\d+, label %(ok\d+)"
            r"(?:, !prof !\{.*\})?", lines[i].strip())
        if m:
            mut = list(lines)
            mut[i] = f"br label %{m.group(1)}"
            out["dropped_panic_branch"] = emit(mut)
            break
    # swallowed panic: first panic-block call renamed
    alloc_at = next((i for i in range(start, end)
                     if lines[i].strip() == "alloc:"), None)
    if alloc_at is not None:
        for i in range(alloc_at, end):
            if lines[i].strip().startswith("call void @nix.panic("):
                mut = list(lines)
                mut[i] = lines[i].replace("@nix.panic(",
                                           "@nix.panic_swallowed(", 1)
                out["swallowed_panic"] = emit(mut)
                break
    # dropped bounds: remove icmp uge + its branch
    for i in range(start, end - 1):
        if re.fullmatch(rf"%[\w.]+ = icmp uge i64 {OPND}, -?\d+",
                        lines[i].strip()) and re.fullmatch(
                r"br i1 %[\w.]+, label %panic\d+, label %ok\d+"
                r"(?:, !prof !\{.*\})?", lines[i + 1].strip()):
            mut = lines[:i] + lines[i + 2:]
            out["dropped_bounds"] = emit(mut)
            break
    # dropped guard: remove a div/rem guard branch (prev instr is
    # icmp eq or the and of the two overflow-guard icmps)
    for i in range(start + 1, end):
        if re.fullmatch(r"br i1 %[\w.]+, label %panic\d+, "
                        r"label %ok\d+(?:, !prof !\{.*\})?",
                        lines[i].strip()) and (
                re.fullmatch(rf"%[\w.]+ = icmp eq i32 {OPND}, -?\d+",
                             lines[i - 1].strip()) or
                re.fullmatch(r"%[\w.]+ = and i1 %[\w.]+, %[\w.]+",
                             lines[i - 1].strip())):
            mut = lines[:i] + lines[i + 1:]
            out["dropped_guard"] = emit(mut)
            break
    # cleanup mutants: trailing printf lits before exitcode are the
    # defer cleanups in LIFO order (verified against defer_ids)
    if defer_ids:
        exit_at = next((i for i in range(start, end)
                        if "load i32, ptr @args.exit" in lines[i]),
                       None)
        if exit_at is not None:
            cleanup = []
            j = exit_at - 1
            while j > start:
                m = re.fullmatch(
                    r"call i32 \(ptr, \.\.\.\) @printf\(ptr @fmt, "
                    r"i64 (-?\d+)\)", lines[j].strip())
                if not m:
                    break
                cleanup.append((j, int(m.group(1))))
                j -= 1
            cleanup.reverse()
            want = list(reversed(defer_ids))
            if len(cleanup) >= len(want) and \
                    [v for _, v in cleanup[-len(want):]] == want:
                first = cleanup[-len(want)][0]
                out["dropped_cleanup"] = emit(
                    lines[:first] + lines[first + 1:])
                if len(want) >= 2 and want[0] != want[1]:
                    second = cleanup[-len(want) + 1][0]
                    mut = list(lines)
                    mut[first], mut[second] = mut[second], mut[first]
                    out["reordered_cleanup"] = emit(mut)
    return out

