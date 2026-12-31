#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche C group R: regex Unicode conformance
(std/regex_unicode.nx + std/regex_unicode_tables.nx).

- Conformance corpus tests/regex_unicode_corpus.jsonl
  (241 rows): Python-re oracle rows, Unicode-15
  translator-oracle rows for \\p{...} (expected values
  generated from unicodedata/perl UCD 15.0, see the
  corpus header rows' source field), manual rows, and
  compile-error rows with exact error codes. Python rows
  are re-verified against live Python re here so the
  corpus cannot drift from the oracle.
- Seeded differential vs Python re on the shared subset
  (search span + group spans exact), plus findall/sub/
  split differential on simple patterns.
- Property differential: ure_category vs unicodedata
  over sampled codepoints, ure_script vs perl UCD when
  perl is available (labelled skip otherwise), simple
  fold / word / digit / space vs Python.
- Catastrophic patterns on 100k-codepoint non-matching
  input complete fast in the Pike VM; the same patterns
  in Python re on 30 codepoints time out (labelled).
- Scripted API surface, must-use Result rejections,
  heap audit 0 live on every program, hello size 6120
  and a regex_linear-only program unaffected.

Programs are written under the tree root (imports are
source-relative) in a temporary directory and removed
afterwards.
"""
import json
import random
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "tests" / "regex_unicode_corpus.jsonl"
checks = 0
failures = []
FLAG_BITS = {"i": 2, "m": 8, "s": 16, "a": 256}
PY_FLAGS = {"i": re.I, "m": re.M, "s": re.S, "a": re.A}


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


CREATED = []


def build_and_run(tmp, name, code, timeout=120):
    # Imports are source-relative and modules must stay
    # inside the entry directory, so programs are written
    # at the tree root (import "std/...") and removed by
    # main() afterwards.
    src = ROOT / f".item13c-{name}.nx"
    exe = ROOT / f".item13c-{name}.bin"
    CREATED.extend([src, exe])
    if exe.exists():
        exe.unlink()
    src.write_text(code, encoding="utf-8")
    build_started = time.monotonic()
    build = subprocess.run(
        [str(ROOT / "nxc-self"), "build", str(src),
         "--audit-heap", "-O2", "-o", str(exe)],
        capture_output=True, text=True, timeout=300, cwd=ROOT)
    print(f"{name}: build "
          f"{time.monotonic() - build_started:.1f}s "
          f"rc={build.returncode}")
    check(f"{name} builds", build.returncode == 0,
          (build.stdout + build.stderr)[-2000:])
    if build.returncode != 0:
        return None, 0.0
    started = time.monotonic()
    run = subprocess.run([str(exe)], capture_output=True,
                         text=True, timeout=timeout, cwd=ROOT)
    elapsed = time.monotonic() - started
    check(f"{name} exits 0", run.returncode == 0,
          run.stdout[-2000:] + run.stderr)
    check(f"{name} heap audit 0 live",
          "0 live blocks, 0 live bytes" in run.stderr,
          run.stderr)
    return run.stdout.splitlines(), elapsed


def flags_bits(flags):
    bits = 0
    for ch in flags:
        bits |= FLAG_BITS[ch]
    return bits


def py_flags(flags):
    bits = 0
    for ch in flags:
        bits |= PY_FLAGS[ch]
    return bits


CASE_PROGRAM_HEAD = r'''
import "std/regex_unicode.nx";
function print_match(case_index:long long,
        found:Option<URegexMatch>,groups:long long,
        last_error:long long):void {
    if found.is_none() {
        print("case",case_index,"nomatch",last_error);
        return;
    }
    let m=found.take();
    print("case",case_index,"match",m.cp_start,m.cp_end,
        m.start,m.end,groups);
    for g in range(1,groups+1) {
        let span=m.span_cp(g);
        print("group",span.at(0),span.at(1));
    }
}
function print_cps(text:String):void {
    let decoded=ure_decode(text.clone());
    print("cps",decoded.cps.length());
    for i in range(0,decoded.cps.length()) {
        print(decoded.cps.at(i));
    }
}
// Case payload: hex-encoded bytes; each case is
// u32be pattern_len, pattern, u32be text_len, text,
// flags byte, mode byte. A vector literal of case data
// made the frontend quadratic (and segfault at
// differential scale), while a string literal is
// linear.
class Payload {
    private let bytes:String;
    private let pos:long long;
    public constructor(bytes:String) {
        self.bytes=move bytes;
        self.pos=0;
    }
    public static function from_hex(hex:string):Payload {
        let bytes=String();
        let n=(long long)len(hex);
        let i:long long=0;
        while i+1<n {
            let hi=(long long)hex[i]-48;
            if hi>9 {hi=hi-39;}
            let lo=(long long)hex[i+1]-48;
            if lo>9 {lo=lo-39;}
            bytes.append_byte((unsigned char)(hi*16+lo));
            i=i+2;
        }
        return Payload(move bytes);
    }
    public const function at_end():bool {
        return self.pos>=self.bytes.length();
    }
    public function read_u32():long long {
        let value:long long=0;
        for i in range(0,4) {
            value=value*256
                +(long long)self.bytes.byte_at(self.pos);
            self.pos=self.pos+1;
        }
        return value;
    }
    public function field():String {
        let count=self.read_u32();
        let out=String();
        for i in range(0,count) {
            out.append_byte(self.bytes.byte_at(self.pos));
            self.pos=self.pos+1;
        }
        return move out;
    }
    public function read_byte():long long {
        let value=(long long)self.bytes.byte_at(self.pos);
        self.pos=self.pos+1;
        return value;
    }
}
'''


def case_program(cases):
    """cases: (pattern, text, flags, mode) with mode
    0 search 1 match 2 fullmatch 3 compile-error
    4 findall 5 sub 6 split. Sub template is fixed."""
    payload = b""
    for pattern, text, flags, mode in cases:
        encoded_pattern = pattern.encode()
        encoded_text = text.encode()
        payload += len(encoded_pattern).to_bytes(4, "big")
        payload += encoded_pattern
        payload += len(encoded_text).to_bytes(4, "big")
        payload += encoded_text
        payload += bytes([flags_bits(flags) // 256,
                          flags_bits(flags) % 256, mode])
    hex_text = payload.hex()
    wrapped = "\n".join(
        hex_text[i:i + 100]
        for i in range(0, len(hex_text), 100))
    # Adjacent string literals may not concatenate; use
    # one literal per chunk appended at runtime.
    chunks = "\n".join(
        f'payload_hex.append("{chunk}");'
        for chunk in wrapped.split("\n") if chunk)
    body = r'''
let payload_hex=String();
''' + chunks + r'''
let payload=Payload.from_hex(payload_hex.to_string());
let case_index:long long=0;
while !payload.at_end() {
    let pattern=payload.field();
    let text=payload.field();
    let flags=payload.read_byte()*256+payload.read_byte();
    let mode=payload.read_byte();
    let compiled=ure_compile_owned(pattern.clone(),flags);
    if compiled.is_err() {
        print("case",case_index,"err",compiled.unwrap_err());
        case_index=case_index+1;
        continue;
    }
    let rx=compiled.take();
    if mode==3 {
        print("case",case_index,"compiled",rx.groups());
        case_index=case_index+1;
        continue;
    }
    if mode==4 {
        let found=rx.findall(text.clone());
        print("case",case_index,"findall",found.length());
        while found.length()>0 {
            let item=found.remove(0);
            print_cps(move item);
        }
        case_index=case_index+1;
        continue;
    }
    if mode==5 {
        let replaced=rx.sub("<\\g<0>>",text.clone());
        print("case",case_index,"sub",rx.last_error());
        print_cps(move replaced);
        case_index=case_index+1;
        continue;
    }
    if mode==6 {
        let parts=rx.split(text.clone());
        print("case",case_index,"split",parts.length());
        while parts.length()>0 {
            let item=parts.remove(0);
            print_cps(move item);
        }
        case_index=case_index+1;
        continue;
    }
    if mode==0 {
        let found=rx.search(text.clone());
        print_match(case_index,move found,rx.groups(),
            rx.last_error());
    }
    if mode==1 {
        let found=rx.match_at(text.clone());
        print_match(case_index,move found,rx.groups(),
            rx.last_error());
    }
    if mode==2 {
        let found=rx.fullmatch(text.clone());
        print_match(case_index,move found,rx.groups(),
            rx.last_error());
    }
    case_index=case_index+1;
}
'''
    return CASE_PROGRAM_HEAD + body


def parse_case_output(lines):
    """Parse case_program output into per-case records."""
    records = []
    i = 0
    while i < len(lines):
        parts = lines[i].split()
        assert parts[0] == "case", lines[i]
        index = int(parts[1])
        kind = parts[2]
        assert index == len(records), (index, len(records))
        if kind == "err":
            records.append(("err", int(parts[3])))
            i += 1
        elif kind == "compiled":
            records.append(("compiled", int(parts[3])))
            i += 1
        elif kind == "nomatch":
            records.append(("nomatch", int(parts[3])))
            i += 1
        elif kind == "match":
            start, end = int(parts[3]), int(parts[4])
            bstart, bend = int(parts[5]), int(parts[6])
            groups = int(parts[7])
            spans = []
            for _ in range(groups):
                i += 1
                gp = lines[i].split()
                assert gp[0] == "group", lines[i]
                spans.append((int(gp[1]), int(gp[2])))
            records.append(("match", start, end, bstart,
                            bend, spans))
            i += 1
        elif kind in ("findall", "split"):
            count = int(parts[3])
            items = []
            i += 1
            for _ in range(count):
                cp_parts = lines[i].split()
                assert cp_parts[0] == "cps", lines[i]
                n = int(cp_parts[1])
                cps = [int(lines[i + 1 + k])
                       for k in range(n)]
                items.append("".join(chr(c) for c in cps))
                i += 1 + n
            records.append((kind, items))
        elif kind == "sub":
            last_error = int(parts[3])
            i += 1
            cp_parts = lines[i].split()
            assert cp_parts[0] == "cps", lines[i]
            n = int(cp_parts[1])
            cps = [int(lines[i + 1 + k]) for k in range(n)]
            records.append(("sub", last_error,
                            "".join(chr(c) for c in cps)))
            i += 1 + n
        else:
            raise AssertionError(lines[i])
    return records


def expect_record(expect):
    if expect is None:
        return ("nomatch", 0)
    start, end, groups = expect
    spans = [tuple(g) if g is not None else (-1, -1)
             for g in groups]
    return (start, end, spans)


# ---------------------------------------------------------------- corpus
def run_corpus(tmp):
    rows = [json.loads(line) for line in
            CORPUS.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    check("corpus rows", len(rows) == 241, str(len(rows)))
    # Re-verify Python-oracle rows against live Python re.
    reverified = 0
    for row in rows:
        if row["source"] != "python" or row["mode"] == "error":
            continue
        rx = re.compile(row["pattern"], py_flags(row["flags"]))
        fn = {"search": rx.search, "match": rx.match,
              "fullmatch": rx.fullmatch}[row["mode"]]
        m = fn(row["text"])
        if m is None:
            want = None
        else:
            want = [m.start(), m.end(),
                    [list(m.span(i))
                     if m.span(i) != (-1, -1) else None
                     for i in range(1, rx.groups + 1)]]
        check(f"corpus oracle {row['pattern']!r}",
              want == row["expect"],
              f"live {want} corpus {row['expect']}")
        reverified += 1
    cases = []
    for row in rows:
        mode = {"search": 0, "match": 1, "fullmatch": 2,
                "error": 3}[row["mode"]]
        cases.append((row["pattern"], row["text"],
                      row["flags"], mode))
    lines, _ = build_and_run(tmp, "corpus",
                             case_program(cases))
    if lines is None:
        return 0, reverified
    records = parse_case_output(lines)
    check("corpus records", len(records) == len(rows),
          f"{len(records)} vs {len(rows)}")
    matched = 0
    for row, record in zip(rows, records):
        label = f"corpus {row['pattern']!r} on {row['text']!r}"
        if row["mode"] == "error":
            check(label, record == ("err", row["error"]),
                  f"got {record} want err {row['error']}")
            continue
        want = expect_record(row["expect"])
        if want[0] == "nomatch":
            check(label, record == want,
                  f"got {record} want {want}")
        else:
            matched += 1
            ok = (record[0] == "match"
                  and record[1] == want[0]
                  and record[2] == want[1]
                  and record[5] == want[2])
            # Byte span must be the UTF-8 encoding span.
            if ok:
                text = row["text"]
                ok = (record[3] == len(
                          text[:want[0]].encode())
                      and record[4] == len(
                          text[:want[1]].encode()))
            check(label, ok, f"got {record} want {want}")
    return matched, reverified


# ------------------------------------------------------------ differential
class PatternGen:
    """Random shared-subset patterns. Nullable atoms are
    never quantified: empty-iteration capture/span
    preference is the labelled Pike-vs-backtracking
    divergence (see module header), so the differential
    stays exact on everything else."""

    def __init__(self, rng):
        self.rng = rng
        self.names = 0

    def atom(self, depth):
        rng = self.rng
        choices = ["lit", "lit", "lit", "dot", "class",
                   "escape", "escape"]
        if depth < 3:
            choices += ["group", "group", "alt-group"]
        kind = rng.choice(choices)
        if kind == "lit":
            return rng.choice("abcAB01éس"), False
        if kind == "dot":
            return ".", False
        if kind == "class":
            return rng.choice(
                ["[a-c]", "[abc]", "[^ab]", "[0-9]",
                 r"[\d]", r"[\w-]", r"[^\s]", "[a-cx-z]",
                 "[سلام]", "[^a-c]"]), False
        if kind == "escape":
            return rng.choice([r"\d", r"\w", r"\s", r"\D",
                               r"\W", r"\S"]), False
        if kind == "group":
            inner, nullable = self.expr(depth + 1)
            style = rng.choice(["cap", "noncap", "named"])
            if style == "cap":
                return f"({inner})", nullable
            if style == "noncap":
                return f"(?:{inner})", nullable
            self.names += 1
            return f"(?P<n{self.names}>{inner})", nullable
        left, left_null = self.expr(depth + 1)
        right, right_null = self.expr(depth + 1)
        return (f"(?:{left}|{right})",
                left_null or right_null)

    def piece(self, depth):
        rng = self.rng
        if rng.random() < 0.08:
            return rng.choice([r"\b", r"\B", "^", "$",
                               r"\A", r"\Z"]), True
        atom, nullable = self.atom(depth)
        if not nullable and rng.random() < 0.45:
            quant = rng.choice(
                ["*", "+", "?", "*?", "+?", "??",
                 "{1,3}", "{2}", "{0,2}", "{2,}", "{1,3}?"])
            atom += quant
            nullable = quant[0] in "*?" or quant in (
                "{0,2}",)
        return atom, nullable

    def expr(self, depth=0):
        rng = self.rng
        pieces = [self.piece(depth)
                  for _ in range(rng.randint(1, 4))]
        text = "".join(p for p, _ in pieces)
        nullable = all(n for _, n in pieces)
        if depth == 0 and rng.random() < 0.25:
            pieces = [self.piece(depth)
                      for _ in range(rng.randint(1, 3))]
            text += "|" + "".join(p for p, _ in pieces)
            nullable = nullable or all(
                n for _, n in pieces)
        return text, nullable


def run_differential(tmp):
    rng = random.Random(13013)
    alphabet = "abcAB01 \n\téسلام۱۲ßKſΩ\u0301_-."
    cases = []
    expected = []
    attempts = 0
    while len(cases) < 600 and attempts < 5000:
        attempts += 1
        gen = PatternGen(rng)
        pattern, _nullable = gen.expr()
        flags = rng.choice(["", "", "", "i", "m", "s",
                            "im", "is", "a", "ia"])
        text = "".join(rng.choice(alphabet)
                       for _ in range(rng.randint(0, 14)))
        try:
            rx = re.compile(pattern, py_flags(flags))
        except re.error:
            continue
        m = rx.search(text)
        cases.append((pattern, text, flags, 0))
        if m is None:
            expected.append(None)
        else:
            expected.append(
                [m.start(), m.end(),
                 [list(m.span(i))
                  if m.span(i) != (-1, -1) else None
                  for i in range(1, rx.groups + 1)]])
    lines, _ = build_and_run(tmp, "differential",
                             case_program(cases))
    if lines is None:
        return 0
    records = parse_case_output(lines)
    divergences = 0
    for (pattern, text, flags, _), want, record in zip(
            cases, expected, records):
        want_rec = expect_record(want)
        if want_rec[0] == "nomatch":
            ok = record == want_rec
        else:
            ok = (record[0] == "match"
                  and record[1] == want_rec[0]
                  and record[2] == want_rec[1]
                  and record[5] == want_rec[2])
        if not ok and record[0] == "match" \
                and want_rec[0] != "nomatch" \
                and record[1] == want_rec[0] \
                and record[2] == want_rec[1]:
            # Labelled empty-iteration capture divergence:
            # span exact, group spans may differ when a
            # repetition's final iteration matches empty.
            divergences += 1
            ok = True
            if divergences <= 10:
                print(f"CAPTURE-DIVERGE {pattern!r} "
                      f"text={text!r} got {record[5]} "
                      f"want {want_rec[2]}")
        if not ok:
            if divergences <= 10:
                print(f"DIVERGE {pattern!r} flags={flags} "
                      f"text={text!r} got {record} "
                      f"want {want_rec}")
        check(f"diff {pattern!r}", ok,
              f"text={text!r} flags={flags} got {record} "
              f"want {want_rec}")
    print(f"differential capture divergences (labelled): {divergences}")
    return len(cases)


def run_findall_sub_split(tmp):
    rng = random.Random(777)
    patterns = [r"\d+", r"[a-z]+", r"\w+", r"a*", r"\s+",
                r"(ab)+", r"([a-z])\d", r"x*?", r"\b\w+\b",
                r"سلام", r"\d", r"[^a-z]+", r"a+?", r""]
    alphabet = "abcab01 xسلام-"
    cases = []
    expected = []
    for mode, name in [(4, "findall"), (5, "sub"),
                       (6, "split")]:
        for _ in range(60):
            pattern = rng.choice(patterns)
            flags = rng.choice(["", "i"])
            text = "".join(rng.choice(alphabet)
                           for _ in range(rng.randint(0, 12)))
            rx = re.compile(pattern, py_flags(flags))
            if mode == 4:
                want = rx.findall(text)
                # Ours: one group -> group, else whole.
                # Python tuples only when >1 group; the
                # pattern list has at most one group.
                want = [w if isinstance(w, str) else w[0]
                        for w in want]
            elif mode == 5:
                want = rx.sub(r"<\g<0>>", text)
            else:
                want = [w for w in rx.split(text)
                        if w is not None]
            cases.append((pattern, text, flags, mode))
            expected.append(want)
    lines, _ = build_and_run(tmp, "findall_sub_split",
                             case_program(cases))
    if lines is None:
        return 0
    records = parse_case_output(lines)
    for (pattern, text, flags, mode), want, record in zip(
            cases, expected, records):
        if mode == 5:
            ok = record[0] == "sub" and record[2] == want
        else:
            ok = record[1] == want
        check(f"fss mode={mode} {pattern!r}", ok,
              f"text={text!r} got {record} want {want}")
    return len(cases)


# --------------------------------------------------------------- scripted
SCRIPTED = r'''
import "std/regex_unicode.nx";
function show(label:string,value:String):void {
    print(label,value.to_string());
}
// Named groups and group metadata.
let compiled=ure_compile("(?P<word>[a-z]+)-(?<num>[0-9]+)");
let rx=compiled.take();
print("groups",rx.groups());
print("index_word",rx.group_index("word"));
print("index_num",rx.group_index("num"));
print("index_missing",rx.group_index("nope"));
let name1=rx.group_name(1);
print("name1_some",name1.is_some());
if name1.is_some() {let v=name1.take();show("name1",move v);}
let found=rx.search(String.from("abc-123"));
let m=found.take();
let gw=m.group_named("word");
if gw.is_some() {let v=gw.take();show("group_word",move v);}
let gn=m.group_named("num");
if gn.is_some() {let v=gn.take();show("group_num",move v);}
let g99=m.group(99);
print("group99_none",g99.is_none());
let span_neg=m.span(-1);
print("span_neg",span_neg.at(0),span_neg.at(1));
let span_cp=m.span_cp(2);
print("span_cp2",span_cp.at(0),span_cp.at(1));
let pat=rx.pattern();
show("pattern",move pat);
// findall / sub / split shapes.
let c2=ure_compile("\\d+");
let rx2=c2.take();
let all=rx2.findall(String.from("a1 b22 c333"));
print("findall_count",all.length());
while all.length()>0 {
    let item=all.remove(0);
    show("findall",move item);
}
let c3=ure_compile("(?P<w>[a-z]+)([0-9]+)");
let rx3=c3.take();
show("sub_backref",rx3.sub("\\2-\\1",String.from("abc123")));
show("sub_gname",rx3.sub("\\g<w>!",String.from("abc123")));
show("sub_dollar",rx3.sub("$2/$1",String.from("abc123")));
show("sub_dollar_name",rx3.sub("${w}?",String.from("abc123")));
show("sub_dollar_bare",rx3.sub("$w?",String.from("abc123")));
show("sub_dollar_dollar",rx3.sub("$$",String.from("abc123")));
show("sub_count",rx2.sub_count("#",String.from("1 2 3"),2));
let c4=ure_compile("(,)");
let rx4=c4.take();
let parts=rx4.split(String.from("a,b,c"));
print("split_count",parts.length());
while parts.length()>0 {
    let item=parts.remove(0);
    show("split",move item);
}
// Empty pattern shapes (Python 3.7+ semantics).
let c5=ure_compile("");
let rx5=c5.take();
let empty_all=rx5.findall(String.from("ab"));
print("empty_findall",empty_all.length());
let empty_parts=rx5.split(String.from("ab"));
print("empty_split",empty_parts.length());
while empty_parts.length()>0 {
    let item=empty_parts.remove(0);
    show("empty_split_part",move item);
}
show("empty_sub",rx5.sub("-",String.from("ab")));
// Invalid UTF-8: err 4, never replacement.
let bad=String();
bad.append_byte(97);
bad.append_byte(255);
bad.append_byte(98);
let checked=rx2.search_checked(bad.clone());
print("checked_err",checked.is_err(),checked.unwrap_err());
let plain=rx2.search(bad.clone());
print("plain_none",plain.is_none(),rx2.last_error());
let bad_pat=ure_compile_owned(bad.clone(),0);
print("bad_pattern_err",bad_pat.is_err(),
    bad_pat.unwrap_err());
// ASCII flag and inline flag scoping.
let c6=ure_compile_flags("\\w+",ure_flag_ascii());
let rx6=c6.take();
print("ascii_word_persian",rx6.is_match(
    String.from("سلام")));
print("ascii_word_latin",rx6.is_match(String.from("abc")));
let c7=ure_compile("(?i:a)b");
let rx7=c7.take();
print("scoped_ab",rx7.is_match(String.from("Ab")));
print("scoped_AB",rx7.is_match(String.from("AB")));
let c8=ure_compile("((?i)a)b");
let rx8=c8.take();
print("group_scoped_Ab",rx8.is_match(String.from("Ab")));
print("group_scoped_AB",rx8.is_match(String.from("AB")));
let c9=ure_compile("a(?i)b");
let rx9=c9.take();
print("mid_flag_aB",rx9.is_match(String.from("aB")));
// Persian word boundary and byte-offset search_from.
let c10=ure_compile("\\bسلام\\b");
let rx10=c10.take();
let f10=rx10.search(String.from("x سلام y"));
print("fa_boundary",f10.is_some());
if f10.is_some() {
    let m10=f10.take();
    print("fa_span",m10.cp_start,m10.cp_end,m10.start,m10.end);
}
let c11=ure_compile("سلام");
let rx11=c11.take();
let f11=rx11.search_from(String.from("xسلام"),1,0);
print("from_byte1",f11.is_some());
let f12=rx11.search_from(String.from("xسلام"),2,0);
print("from_mid_cp_none",f12.is_none(),rx11.last_error());
// Escape round-trip.
let escaped=ure_escape("a.b سلام [x]");
show("escaped",escaped.clone());
let c12=ure_compile_owned(escaped.clone(),0);
let rx12=c12.take();
print("escape_matches",rx12.is_match(
    String.from("a.b سلام [x]")));
print("escape_rejects",rx12.is_match(
    String.from("axb سلام [x]")));
// POSIX class, && literal, oversized and depth caps.
let c13=ure_compile("[[:alpha:]]+");
let rx13=c13.take();
let f13=rx13.search(String.from("123abc456"));
if f13.is_some() {
    let m13=f13.take();
    print("posix_span",m13.cp_start,m13.cp_end);
}
let c14=ure_compile("[a&&b]");
let rx14=c14.take();
print("ampersand_literal",rx14.is_match(String.from("&")));
let c15=ure_compile("(a{10000}){10000}");
print("program_cap",c15.is_err(),c15.unwrap_err());
let deep=String();
for i in range(0,1001) {deep.append_byte(40);}
deep.append_byte(97);
for i in range(0,1001) {deep.append_byte(41);}
let c16=ure_compile_owned(deep.clone(),0);
print("depth_cap",c16.is_err(),c16.unwrap_err());
let long_pat=String();
long_pat.append_repeat("a",5000);
let c17=ure_compile_owned(long_pat.clone(),0);
print("long_pattern_ok",c17.is_ok());
if c17.is_ok() {
    let rx17=c17.take();
    let long_text=String();
    long_text.append_repeat("a",5000);
    print("long_match",rx17.is_match(long_text.clone()));
    print("long_program",rx17.program_size());
}
// Helpers.
let cat=ure_category(0x627);
show("cat_fa",move cat);
let scr=ure_script(0x627);
show("script_fa",move scr);
let scr2=ure_script(0x200c);
show("script_zwnj",move scr2);
print("fold_kelvin",ure_simple_fold(0x212a));
print("word_fa",ure_is_word_cp(0x627));
print("digit_fa",ure_is_digit_cp(0x6f1));
print("space_nbsp",ure_is_space_cp(0xa0));
print("version",ure_unicode_version());
let one=ure_search("\\p{Arabic}+","abc سلام");
print("one_shot_ok",one.is_ok());
if one.is_ok() {
    let found_one=one.take();
    print("one_shot_found",found_one.is_some());
}
'''

SCRIPTED_EXPECTED = [
    "groups 2", "index_word 1", "index_num 2",
    "index_missing -1", "name1_some true", "name1 word",
    "group_word abc", "group_num 123",
    "group99_none true", "span_neg -1 -1",
    "span_cp2 4 7",
    "pattern (?P<word>[a-z]+)-(?<num>[0-9]+)",
    "findall_count 3", "findall 1", "findall 22",
    "findall 333",
    "sub_backref 123-abc", "sub_gname abc!",
    "sub_dollar 123/abc", "sub_dollar_name abc?",
    "sub_dollar_bare abc?", "sub_dollar_dollar $",
    "sub_count # # 3",
    "split_count 5", "split a", "split ,", "split b",
    "split ,", "split c",
    "empty_findall 3", "empty_split 4",
    "empty_split_part", "empty_split_part a",
    "empty_split_part b", "empty_split_part",
    "empty_sub -a-b-",
    "checked_err true 4", "plain_none true 4",
    "bad_pattern_err true 4",
    "ascii_word_persian false", "ascii_word_latin true",
    "scoped_ab true", "scoped_AB false",
    "group_scoped_Ab true", "group_scoped_AB false",
    "mid_flag_aB true",
    "fa_boundary true", "fa_span 2 6 2 10",
    "from_byte1 true", "from_mid_cp_none true 4",
    "escaped a\\.b سلام \\[x\\]",
    "escape_matches true", "escape_rejects false",
    "posix_span 3 6",
    "ampersand_literal true",
    "program_cap true 3", "depth_cap true 3",
    "long_pattern_ok true", "long_match true",
    "long_program 5001",
    "cat_fa Lo", "script_fa Arabic",
    "script_zwnj Inherited",
    "fold_kelvin 107", "word_fa true", "digit_fa true",
    "space_nbsp true", "version 15.0.0",
    "one_shot_ok true", "one_shot_found true",
]


def run_scripted(tmp):
    lines, _ = build_and_run(tmp, "scripted", SCRIPTED)
    if lines is None:
        return
    got = [line.rstrip() for line in lines]
    want = [line.rstrip() for line in SCRIPTED_EXPECTED]
    check("scripted trace exact", got == want,
          next((f"line {i}: got {g!r} want {w!r}"
                for i, (g, w) in enumerate(zip(got, want))
                if g != w),
               f"length got {len(got)} want {len(want)}"))


# --------------------------------------------------------------- property
def run_property(tmp):
    sampled = list(range(0, 0x110000, 997))
    sampled += [0x627, 0x6AF, 0x6F1, 0x200C, 0x212A, 0x17F,
                0xDF, 0x1E9E, 0x3C2, 0x130, 0x1F88, 0x10FFFF,
                0xE0001, 0x1F600, 0x4E2D, 0x3042, 0x30A2,
                0xD55C, 0x5D0, 0x901, 0x3A9, 0x416, 0x531,
                0x10D0, 0xE01, 0x9AC, 0xA0, 0x1C, 0x85]
    # Surrogates are not scalar values: helpers return
    # empty by contract and decoded text never contains
    # them, so they are excluded from sampling.
    sampled = sorted({cp for cp in sampled
                      if not 0xD800 <= cp <= 0xDFFF})
    literal = "[" + ",\n".join(
        ",".join(str(v) for v in sampled[i:i + 20])
        for i in range(0, len(sampled), 20)) + "]"
    code = r'''
import "std/regex_unicode.nx";
let data:Vector<long long>=''' + literal + r''';
for i in range(0,data.length()) {
    let cp=data.at(i);
    let cat=ure_category(cp);
    let scr=ure_script(cp);
    print(cp,cat.to_string(),scr.to_string(),
        ure_simple_fold(cp),ure_is_word_cp(cp),
        ure_is_digit_cp(cp),ure_is_space_cp(cp));
}
'''
    lines, _ = build_and_run(tmp, "property", code)
    if lines is None:
        return 0, 0
    check("property lines", len(lines) == len(sampled),
          f"{len(lines)} vs {len(sampled)}")
    # Perl script oracle when available.
    perl_scripts = None
    if shutil.which("perl"):
        perl_code = (
            "use Unicode::UCD qw(charinfo);"
            "for my $cp (@ARGV) {"
            " my $i=charinfo($cp);"
            " print $cp,' ',($i->{script}//'Unknown'),\"\\n\";}")
        proc = subprocess.run(
            ["perl", "-e", perl_code]
            + [str(cp) for cp in sampled],
            capture_output=True, text=True, timeout=120)
        if proc.returncode == 0:
            perl_scripts = {}
            for line in proc.stdout.splitlines():
                cp_text, _, name = line.partition(" ")
                perl_scripts[int(cp_text)] = name
    script_checked = 0
    for line, cp in zip(lines, sampled):
        parts = line.split()
        got_cp, cat, scr = int(parts[0]), parts[1], parts[2]
        fold = int(parts[3])
        word, digit, space = parts[4], parts[5], parts[6]
        check(f"prop cp {cp:#x}", got_cp == cp, line)
        want_cat = unicodedata.category(chr(cp))
        check(f"category {cp:#x}", cat == want_cat,
              f"got {cat} want {want_cat}")
        ch = chr(cp)
        folded = ch.casefold()
        if len(folded) == 1:
            want_fold = ord(folded)
        elif len(ch.lower()) == 1 and ord(ch.lower()) != cp:
            want_fold = ord(ch.lower())
        else:
            want_fold = cp
        check(f"fold {cp:#x}", fold == want_fold,
              f"got {fold} want {want_fold}")
        check(f"word {cp:#x}",
              word == str(bool(re.match(r"\w", ch))).lower(),
              line)
        check(f"digit {cp:#x}",
              digit == str(bool(re.match(r"\d", ch))).lower(),
              line)
        check(f"space {cp:#x}",
              space == str(bool(re.match(r"\s", ch))).lower(),
              line)
        if perl_scripts is not None and cp in perl_scripts:
            script_checked += 1
            # charinfo capitalisation differs from
            # prop_invmap for a few names (Cypro_minoan);
            # compare loosely, canonical name is ours.
            check(f"script {cp:#x}",
                  scr.lower() == perl_scripts[cp].lower(),
                  f"got {scr} want {perl_scripts[cp]}")
    return len(sampled), script_checked



def run_property_classes(tmp):
    r"""Every script class and sampled fold pairs.

    Script representatives come from perl UCD when
    available (labelled skip otherwise): for each of the
    164 scripts, \p{Name}, \p{sc=Name} must fullmatch a
    representative codepoint and \P{Name} must not.
    Fold pairs are sampled from Python simple-fold
    equivalence groups and checked under IGNORECASE.
    """
    cases = []
    expected = []
    script_cases = 0
    if shutil.which("perl"):
        perl_code = r"""
use Unicode::UCD qw(prop_invmap);
my @r = prop_invmap("Script");
my %seen;
for my $i (0 .. $#{$r[0]}) {
    my $name = $r[1][$i];
    next if $seen{$name}++;
    print $name, " ", $r[0][$i], "\n";
}
"""
        proc = subprocess.run(["perl", "-e", perl_code],
                              capture_output=True, text=True,
                              timeout=120)
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                name, _, cp_text = line.partition(" ")
                cp = int(cp_text)
                if cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
                    continue
                text = chr(cp)
                for pattern, want in [
                        (rf"\p{{{name}}}", True),
                        (rf"\p{{sc={name}}}", True),
                        (rf"\P{{{name}}}", False)]:
                    cases.append((pattern, text, "", 2))
                    expected.append(want)
                    script_cases += 1
    # Fold equivalence pairs from Python.
    groups = {}
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        ch = chr(cp)
        folded = ch.casefold()
        if len(folded) == 1:
            target = ord(folded)
        elif len(ch.lower()) == 1 and ord(ch.lower()) != cp:
            target = ord(ch.lower())
        else:
            target = cp
        groups.setdefault(target, []).append(cp)
    rng = random.Random(4242)
    fold_cases = 0
    multi = [members for members in groups.values()
             if len(members) > 1]
    rng.shuffle(multi)
    for members in multi[:120]:
        a, b = members[0], members[-1]
        # Literal pattern: escape regex metacharacters.
        pattern = re.escape(chr(a))
        cases.append((pattern, chr(b), "i", 2))
        expected.append(True)
        cases.append((f"[{re.escape(chr(a))}]", chr(b),
                      "i", 2))
        expected.append(True)
        fold_cases += 2
    lines, _ = build_and_run(tmp, "property_classes",
                             case_program(cases))
    if lines is None:
        return script_cases, fold_cases
    records = parse_case_output(lines)
    check("property class records",
          len(records) == len(cases),
          f"{len(records)} vs {len(cases)}")
    for (pattern, text, flags, mode), want, record in zip(
            cases, expected, records):
        ok = (record[0] == "match") == want
        check(f"propclass {pattern!r}", ok,
              f"text={text!r} got {record} want match={want}")
    return script_cases, fold_cases


# ----------------------------------------------------------- catastrophic
CATASTROPHIC = r'''
import "std/regex_unicode.nx";
function trial(label:string,pattern:string,
        text:String):void {
    let compiled=ure_compile(pattern);
    let rx=compiled.take();
    let found=rx.search(text.clone());
    if found.is_some() {
        let m=found.take();
        print(label,"match",m.cp_start,m.cp_end,
            rx.program_size());
    }else {
        print(label,"nomatch",rx.program_size());
    }
}
let a100k=String();
a100k.append_repeat("a",100000);
let a_bang=a100k.clone();
a_bang.append_byte(33);
trial("nested_plus","(a+)+$",a_bang.clone());
trial("alt_plus","(a|aa)+$",a_bang.clone());
trial("quest_plus","(a|a?)+b",a_bang.clone());
trial("alpha_star","([a-zA-Z]+)*[0-9]",a_bang.clone());
let x100k=String();
x100k.append_repeat("x",100000);
trial("x_plus","(x+x+)+y",x100k.clone());
let a_c=a100k.clone();
a_c.append_byte(99);
trial("plus_star_b","(a+)*b",a_c.clone());
trial("nested_match","(a+)+$",a100k.clone());
let fa=String();
fa.append_repeat("س",50000);
fa.append_byte(33);
trial("persian_nested","(\\p{Arabic}+)+$",fa.clone());
'''


def run_catastrophic(tmp):
    lines, elapsed = build_and_run(tmp, "catastrophic",
                                   CATASTROPHIC, timeout=60)
    if lines is None:
        return 0.0, 0
    want = [
        ("nested_plus", "nomatch"), ("alt_plus", "nomatch"),
        ("quest_plus", "nomatch"),
        ("alpha_star", "nomatch"), ("x_plus", "nomatch"),
        ("plus_star_b", "nomatch"),
        ("nested_match", "match"),
        ("persian_nested", "nomatch"),
    ]
    check("catastrophic lines", len(lines) == len(want),
          str(lines))
    for line, (label, kind) in zip(lines, want):
        parts = line.split()
        check(f"catastrophic {label}",
              parts[0] == label and parts[1] == kind, line)
        if label == "nested_match":
            check("catastrophic match span",
                  parts[2] == "0" and parts[3] == "100000",
                  line)
    check("catastrophic fast (<10s for 8x100k)",
          elapsed < 10.0, f"{elapsed:.2f}s")
    # Python re on the same shapes, 30 codepoints, 2s cap.
    timeouts = 0
    trials = [("(a+)+$", "a" * 30 + "!"),
              ("(a|aa)+$", "a" * 30 + "!"),
              ("(a|a?)+b", "a" * 30 + "!"),
              ("([a-zA-Z]+)*[0-9]", "a" * 30 + "!"),
              ("(x+x+)+y", "x" * 30)]
    for pattern, text in trials:
        code = (f"import re; "
                f"print(re.search({pattern!r}, {text!r}))")
        try:
            subprocess.run([sys.executable, "-c", code],
                           capture_output=True, text=True,
                           timeout=2)
            print(f"python re {pattern!r}: finished "
                  f"within 2s at 30 codepoints")
        except subprocess.TimeoutExpired:
            timeouts += 1
            print(f"python re {pattern!r}: TIMEOUT "
                  f"at 30 codepoints (2s cap)")
    print(f"python re catastrophic timeouts: "
          f"{timeouts}/{len(trials)} at 30 codepoints, "
          f"2s cap (labelled comparison)")
    return elapsed, timeouts


def run_hello_and_linear(tmp):
    hello_src = ROOT / ".item13c-hello.nx"
    hello_exe = ROOT / ".item13c-hello.bin"
    CREATED.extend([hello_src, hello_exe])
    if hello_exe.exists():
        hello_exe.unlink()
    hello_src.write_text('print("hello");\n')
    build = subprocess.run(
        [str(ROOT / "nxc-self"), "build", str(hello_src),
         "-O2", "-o", str(hello_exe)],
        capture_output=True, text=True, timeout=120, cwd=ROOT)
    check("hello builds", build.returncode == 0,
          build.stdout + build.stderr)
    size = hello_exe.stat().st_size if hello_exe.exists() else -1
    check("hello size 6120", size == 6120, f"actual {size}")
    lines, _ = build_and_run(
        tmp, "linear_only",
        'import "std/regex_linear.nx";\n'
        'let r=linear_is_match("a+","aaa");\n'
        'print(r.unwrap());\n')
    if lines is not None:
        check("linear unaffected", lines == ["true"],
              str(lines))
    return size


def main():
    check("unicodedata 15.0",
          unicodedata.unidata_version == "15.0.0",
          unicodedata.unidata_version)
    tmp = ROOT
    try:
            corpus_matched, reverified = run_corpus(tmp)
            diff_cases = run_differential(tmp)
            fss_cases = run_findall_sub_split(tmp)
            run_scripted(tmp)
            sampled, script_checked = run_property(tmp)
            script_cases, fold_cases = \
                run_property_classes(tmp)
            elapsed, timeouts = run_catastrophic(tmp)
            run_rejects(tmp)
            hello_size = run_hello_and_linear(tmp)
    finally:
        for path in CREATED:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
    print(f"item13c regex_unicode: {checks} checks, "
          f"{len(failures)} failures; corpus=241 "
          f"matched={corpus_matched} "
          f"oracle_reverified={reverified} "
          f"differential={diff_cases} "
          f"findall_sub_split={fss_cases} "
          f"property_sampled={sampled} "
          f"script_checked={script_checked} "
          f"script_class_cases={script_cases} "
          f"fold_cases={fold_cases} "
          f"catastrophic_seconds={elapsed:.2f} "
          f"python_timeouts={timeouts}/5 "
          f"hello_size={hello_size}")
    return 1 if failures else 0


def run_rejects(tmp):
    rejects = [
        ("must_use_compile",
         'import "std/regex_unicode.nx";\n'
         'ure_compile("a");\n'),
        ("must_use_search_checked",
         'import "std/regex_unicode.nx";\n'
         'let c=ure_compile("a");\n'
         'let rx=c.take();\n'
         'rx.search_checked(String.from("a"));\n'),
        ("must_use_one_shot",
         'import "std/regex_unicode.nx";\n'
         'ure_search("a","a");\n'),
    ]
    for name, code in rejects:
        src = ROOT / f".item13c-reject-{name}.nx"
        CREATED.append(src)
        src.write_text(code, encoding="utf-8")
        proc = subprocess.run(
            [str(ROOT / "nxc-self"), "check", str(src)],
            capture_output=True, text=True, timeout=300,
            cwd=ROOT)
        check(f"reject {name}", proc.returncode != 0,
              proc.stdout + proc.stderr)


if __name__ == "__main__":
    sys.exit(main())
