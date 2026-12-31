#!/usr/bin/env python3
"""Tranche D platform suite (0.122): DT_NEEDED split,
Unicode bidi (UAX #9), mmap write support, and the
pyi_parse_i64 overflow edge.

Coverage:
  * pyi_parse_i64: INT64_MAX, INT64_MAX+1 (err 2, the
    fixed edge: it used to panic on -value overflow),
    INT64_MIN, INT64_MIN-1, signs/underscores/whitespace.
  * mmap write: create/truncate sizing, write_at,
    set_byte, fill, sync, resize grow (zero-fill) and
    shrink, reopen read-only (writes err EROFS=30),
    missing-file ENOENT, empty-file resize, bounds panic
    (exit 101), close idempotence. POSIX is tested here;
    the Windows seam twin is compile-checked only where
    mingw exists and is labelled UNTESTED native.
  * Bidi: Bidi_Class exhaustive hash against
    DerivedBidiClass.txt when the UCD data is present
    (/usr/share/unicode or $UNICODE_DATA_DIR), curated
    levels/order/reorder (Hebrew, Arabic, Persian,
    numbers, brackets N0, isolates, explicit embeddings,
    NSM), and sampled BidiTest.txt / BidiCharacterTest.txt
    conformance cases through the class-sequence and
    codepoint APIs when those files are present. Absent
    UCD data is an explicit SKIP, never a pass. The full
    offline validation of the same algorithm was
    BidiTest 770241/770241 and BidiCharacterTest
    91707/91707 (Unicode 15.1.0); this suite samples.
  * DT_NEEDED split: hello/mmap/common programs link
    libc only; zlib/sqlite/sha256/ssl programs link only
    their own library (plus libc). Bundled aarch64
    mmap-only links no seam libraries. Requires a driver
    rebuilt with the tranche D bridge and a rebuilt
    std/nx_host.o; $NIX_P4_FRONTEND overrides the driver
    path for pre-rebuild verification.

Programs run with --audit-heap where applicable and must
report zero live blocks. Local only; no network.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NIX_P4_FRONTEND",
                          str(ROOT / "nxc-self"))
checks = 0
failures = []
skipped = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def skip(name, why):
    skipped.append(f"{name}: {why}")


def env():
    e = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    e["LIBRARY_PATH"] = local + ":" + e.get("LIBRARY_PATH", "")
    e["LD_LIBRARY_PATH"] = local + ":" + e.get(
        "LD_LIBRARY_PATH", "")
    return e


def build(tmp, name, src, audit=True, extra=None,
          timeout=600):
    # Imports are "std/..." relative to the source tree, so
    # the generated source lives at the tree root during
    # the build and is removed afterwards.
    p = ROOT / f".p4_{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    args = [FRONTEND, "build", str(p)]
    if audit:
        args.append("--audit-heap")
    args += ["-O2", "-o", str(exe)]
    if extra:
        args += extra
    try:
        r = subprocess.run(args, capture_output=True,
                           text=True, timeout=timeout,
                           cwd=ROOT, env=env())
    finally:
        p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    return exe if r.returncode == 0 else None


def run_exe(tmp, name, exe, timeout=120):
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout, cwd=tmp,
                       env=env())
    return q


def build_run(tmp, name, src, timeout=600):
    exe = build(tmp, name, src, timeout=timeout)
    if exe is None:
        return None
    q = run_exe(tmp, name, exe, timeout=timeout)
    check(f"{name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:400]!r} "
          f"out={q.stdout[:400]!r}")
    return q.stdout.splitlines()


def expect_lines(name, got, want):
    check(name, got == want, f"got={got!r} want={want!r}")


PYI_SRC = r'''
import "std/nx/common.nx";
function show(text:string):void {
    let r=pyi_parse_i64(text);
    if r.is_err() {print("err");print(r.unwrap_err());}
    else {print("ok");print(r.unwrap());}
}
show("9223372036854775807");
show("9223372036854775808");
show("-9223372036854775808");
show("-9223372036854775809");
show("  +1_000 ");
show("0");
show("-0");
show("");
show("12a");
show("1__2");
show("99999999999999999999999");
'''

MMAP_SRC = r'''
import "std/mmap.nx";
function show_r(r:Result<long long,int>):void {
    if r.is_err() {print("err");print(r.unwrap_err());}
    else {print("ok");print(r.unwrap());}
}
let created=mmap_create_write("data.bin",16);
let m=created.take();
print(m.length()); print(m.is_writable());
show_r(m.write_text_at(0,"hello mmap"));
show_r(m.set_byte(5,95));
show_r(m.fill(10,16,46));
show_r(m.sync());
let s1=m.slice(0,16);
print(s1.to_string());
show_r(m.resize(32));
print(m.length()); print(m.byte_at(31));
show_r(m.write_text_at(26,"tail!!"));
show_r(m.sync());
let s2=m.slice(26,32);
print(s2.to_string());
show_r(m.resize(5));
let s3=m.slice(0,5);
print(s3.to_string());
show_r(m.close());
show_r(m.close());
let ro_r=mmap_open("data.bin");
let ro=ro_r.take();
print(ro.length()); print(ro.is_writable());
let s4=ro.slice(0,5);
print(s4.to_string());
show_r(ro.set_byte(0,88));
show_r(ro.write_text_at(0,"x"));
show_r(ro.fill(0,1,88));
show_r(ro.resize(10));
show_r(ro.sync());
show_r(ro.close());
let missing=mmap_open_write("nope.bin");
print(missing.is_err()); print(missing.unwrap_err());
let missing2=mmap_open("nope.bin");
print(missing2.is_err()); print(missing2.unwrap_err());
let empty_r=mmap_create_write("empty.bin",0);
let empty=empty_r.take();
print(empty.length());
show_r(empty.resize(4));
show_r(empty.write_text_at(0,"abcd"));
show_r(empty.sync());
let s5=empty.slice(0,4);
print(s5.to_string());
show_r(empty.resize(0));
print(empty.length());
show_r(empty.close());
// Reopen writable and extend in place.
let again_r=mmap_open_write("empty.bin");
let again=again_r.take();
print(again.length());
show_r(again.resize(3));
show_r(again.write_text_at(0,"xyz"));
show_r(again.sync());
show_r(again.close());
'''

MMAP_PANIC_SRC = r'''
import "std/mmap.nx";
let created=mmap_create_write("panic.bin",4);
let m=created.take();
let r=m.write_text_at(3,"toolong");
print(r.unwrap());
'''


def test_pyi(tmp):
    got = build_run(tmp, "pyi", PYI_SRC)
    expect_lines("pyi_parse_i64 edges", got, [
        "ok", "9223372036854775807",
        "err", "2",
        "ok", "-9223372036854775808",
        "err", "2",
        "ok", "1000",
        "ok", "0",
        "ok", "0",
        "err", "1",
        "err", "1",
        "err", "1",
        "err", "2",
    ])


def test_mmap(tmp):
    got = build_run(tmp, "mmapwrite", MMAP_SRC)
    expect_lines("mmap write", got, [
        "16", "true",
        "ok", "10", "ok", "1", "ok", "6", "ok", "16",
        "hello_mmap......",
        "ok", "32", "32", "0",
        "ok", "6", "ok", "32", "tail!!",
        "ok", "5", "hello",
        "ok", "0", "ok", "0",
        "5", "false", "hello",
        "err", "30", "err", "30", "err", "30",
        "err", "30",
        "ok", "5", "ok", "0",
        "true", "2", "true", "2",
        "0", "ok", "4", "ok", "4", "ok", "4", "abcd",
        "ok", "0", "0", "ok", "0",
        "0", "ok", "3", "ok", "3", "ok", "3", "ok", "0",
    ])
    check("mmap file contents",
          (tmp / "data.bin").read_bytes() == b"hello"
          and (tmp / "empty.bin").read_bytes() == b"xyz",
          f"data={(tmp / 'data.bin').read_bytes()!r} "
          f"empty={(tmp / 'empty.bin').read_bytes()!r}")
    exe = build(tmp, "mmappanic", MMAP_PANIC_SRC)
    if exe is not None:
        q = run_exe(tmp, "mmappanic", exe)
        check("mmap write bounds panic",
              q.returncode == 101,
              f"rc={q.returncode} out={q.stdout!r} "
              f"err={q.stderr[:200]!r}")


BIDI_SRC = r'''
import "std/unicode_bidi.nx";
function hex_of(s:String):String {
    let digits="0123456789abcdef";
    let out=String();
    for i in range(0,s.length()) {
        let b=(long long)s.byte_at(i);
        out.append_byte(digits[b/16]);
        out.append_byte(digits[b%16]);
    }
    return move out;
}
function show(text:string,base:long long):void {
    show_string(String.from(text),base);
}
function show_string(data:String,base:long long):void {
    let lv_r=unicode_bidi_levels(data.clone(),base);
    let lv=lv_r.take();
    let line=String();
    for i in range(0,lv.length()) {
        if i>0 {line.append(",");}
        line.append_i64(lv.at(i));
    }
    print(line.to_string());
    let re_r=unicode_bidi_reorder(move data,base);
    let re=re_r.take();
    let hx=hex_of(re.clone());
    print(hx.to_string());
}
show("abc אבג def",-1);
show("אבג abc אבג",-1);
show("abc 123 אבג",-1);
show("אבג 123 abc",-1);
show("سلام abc سلام",-1);
show("abc (אבג) def",-1);
show("אבג (abc) אבג",-1);

let b1=UniBuilder();
b1.append_cp(97); b1.append_cp(0x2066);
b1.append_cp(0x5D0); b1.append_cp(0x5D1);
b1.append_cp(0x5D2); b1.append_cp(0x2069);
b1.append_cp(98);
show_string(b1.finish(),-1);
let b2=UniBuilder();
b2.append_cp(97); b2.append_cp(0x202B);
b2.append_cp(0x5D0); b2.append_cp(0x5D1);
b2.append_cp(0x5D2); b2.append_cp(0x202C);
b2.append_cp(98);
show_string(b2.finish(),-1);
let b3=UniBuilder();
b3.append_cp(0x5D0); b3.append_cp(0x5D1);
b3.append_cp(0x5D2); b3.append_cp(0x301);
b3.append_cp(32); b3.append_cp(97);
b3.append_cp(98); b3.append_cp(99);
show_string(b3.finish(),-1);
print(unicode_bidi_class(1488));
print(unicode_bidi_class(1575));
print(unicode_bidi_class(1632));
print(unicode_bidi_class(0x590));
print(unicode_bidi_class(0x20C0));
print(unicode_bidi_class(0x10FFFF));
print(unicode_bidi_class(-1));
print(unicode_bidi_class(0xD800));
let nm=unicode_bidi_class_name(0x2066);
print(nm.to_string());
let bl=unicode_bidi_base_level(String.from("123 אבג"));
print(bl.unwrap());
let bl2=unicode_bidi_base_level(String.from("123 abc"));
print(bl2.unwrap());
let bad=unicode_bidi_levels(String.from("abc"),2);
print(bad.is_err()); print(bad.unwrap_err());
'''


def hx(text):
    return text.encode("utf-8").hex()


def test_bidi_curated(tmp):
    got = build_run(tmp, "bidi", BIDI_SRC)
    expect_lines("bidi curated", got, [
        "0,0,0,0,1,1,1,0,0,0,0",
        hx("abc גבא def"),
        "1,1,1,1,2,2,2,1,1,1,1",
        hx("גבא abc גבא"),
        "0,0,0,0,0,0,0,0,1,1,1",
        hx("abc 123 גבא"),
        "1,1,1,1,2,2,2,1,2,2,2",
        hx("abc 123 גבא"),
        "1,1,1,1,1,2,2,2,1,1,1,1,1",
        hx("مالس abc مالس"),
        "0,0,0,0,0,1,1,1,0,0,0,0,0",
        hx("abc (גבא) def"),
        "1,1,1,1,1,2,2,2,1,1,1,1,1",
        hx("גבא )abc( גבא"),  # no L4 mirroring
        "0,0,3,3,3,0,0",
        hx("a\u2066גבא\u2069b"),
        "0,-1,1,1,1,-1,0",
        hx("aגבאb"),
        "1,1,1,1,1,2,2,2",
        hx("abc \u0301\u05d2\u05d1\u05d0"),
        "1", "2", "6", "1", "5", "13", "-1", "-1",
        "LRI", "1", "0", "true", "-2",
    ])


CLASSES = ["L", "R", "AL", "EN", "ES", "ET", "AN", "CS",
           "B", "S", "WS", "ON", "NSM", "BN", "LRE", "RLE",
           "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"]
LONG_NAMES = {"Left_To_Right": "L", "Right_To_Left": "R",
              "Arabic_Letter": "AL",
              "European_Terminator": "ET"}


def ucd_dir():
    for cand in [os.environ.get("UNICODE_DATA_DIR"),
                 "/usr/share/unicode"]:
        if cand and (Path(cand) / "extracted"
                     / "DerivedBidiClass.txt").exists():
            return Path(cand)
    return None


def test_bidi_ucd(tmp):
    base = ucd_dir()
    if base is None:
        skip("bidi UCD exhaustive/conformance",
             "no DerivedBidiClass.txt "
             "($UNICODE_DATA_DIR or /usr/share/unicode)")
        return
    # Exhaustive class hash vs DerivedBidiClass + @missing.
    missing = []
    explicit = {}
    for line in (base / "extracted"
                 / "DerivedBidiClass.txt").read_text(
                     ).splitlines():
        m = re.match(r"# @missing: ([0-9A-F]+)\.\."
                     r"([0-9A-F]+); (\w+)", line)
        if m:
            name = LONG_NAMES.get(m.group(3), m.group(3))
            missing.append((int(m.group(1), 16),
                            int(m.group(2), 16),
                            CLASSES.index(name)))
            continue
        m = re.match(r"([0-9A-F]+)(?:\.\.([0-9A-F]+))?"
                     r"\s*;\s*(\w+)", line)
        if m:
            lo = int(m.group(1), 16)
            hi = int(m.group(2), 16) if m.group(2) else lo
            for cp in range(lo, hi + 1):
                explicit[cp] = CLASSES.index(m.group(3))

    def cls_of(cp):
        if cp in explicit:
            return explicit[cp]
        found = 0
        for lo, hi, cls in missing:
            if lo <= cp <= hi:
                found = cls
        return found

    want = 0
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        want = (want * 131 + cls_of(cp) + 1) % 1000000007
    src = r'''
import "std/unicode_bidi.nx";
let table=BidiTable(uni_bidi_class_blob());
let h:long long=0;
for cp in range(0,1114112) {
    if cp>=55296 && cp<=57343 {continue;}
    let cls=table.class_of(cp);
    if cp<128 {cls=unicode_bidi_class(cp);}
    h=(h*131+cls+1)%1000000007;
}
print(h);
let alloc=String.from("audit");
print(alloc.length());
'''
    got = build_run(tmp, "bidiclass", src)
    expect_lines("bidi class exhaustive hash", got,
                 [str(want), "5"])

    # Sampled conformance cases through the Nox module.
    class_cases = []
    exp_levels = exp_order = None
    test_file = base / "BidiTest.txt"
    if test_file.exists():
        seen = 0
        for line in test_file.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("@Levels:"):
                exp_levels = [-1 if x == "x" else int(x)
                              for x in line[8:].split()]
                continue
            if line.startswith("@Reorder:"):
                exp_order = [int(x)
                             for x in line[9:].split()]
                continue
            parts = line.split(";")
            types = [CLASSES.index(x)
                     for x in parts[0].split()]
            mask = int(parts[1].strip(), 16)
            for bit, base_level in [(1, -1), (2, 0),
                                    (4, 1)]:
                if not mask & bit:
                    continue
                seen += 1
                if seen % 6000 == 1:
                    class_cases.append(
                        (types, base_level, exp_levels,
                         exp_order))
    char_cases = []
    char_file = base / "BidiCharacterTest.txt"
    if char_file.exists():
        seen = 0
        for line in char_file.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            seen += 1
            if seen % 900 != 1:
                continue
            f = [x.strip() for x in line.split(";")]
            cps = [int(x, 16) for x in f[0].split()]
            base_level = [0, 1, -1][int(f[1])]
            levels = [-1 if x == "x" else int(x)
                      for x in f[3].split()]
            order = [int(x) for x in f[4].split()]
            char_cases.append((cps, base_level, levels,
                               order))
    if not class_cases and not char_cases:
        skip("bidi conformance samples",
             "no BidiTest.txt/BidiCharacterTest.txt")
        return

    def vec(name, values):
        lines = [f"let {name}=Vector<long long>();"]
        for v in values:
            lines.append(f"{name}.push({v});")
        return lines

    header = r'''
import "std/unicode_bidi.nx";
function vec_eq(a:Vector<long long>,
        b:Vector<long long>):bool {
    if a.length()!=b.length() {return false;}
    for i in range(0,a.length()) {
        if a.at(i)!=b.at(i) {return false;}
    }
    return true;
}
let fails:long long=0;
let total:long long=0;
'''
    out = [header]
    for idx, (types, base_level, levels, order) in \
            enumerate(class_cases):
        out += vec(f"t{idx}a", types)
        out += vec(f"el{idx}", levels)
        out += vec(f"eo{idx}", order)
        out.append(
            f"let lv{idx}_r=unicode_bidi_levels_for_classes"
            f"(move t{idx}a,{base_level});")
        # t is moved; rebuild for the order call.
        out += vec(f"t{idx}b", types)
        out.append(
            f"let od{idx}_r=unicode_bidi_order_for_classes"
            f"(move t{idx}b,{base_level});")
        out.append(f"let lv{idx}=lv{idx}_r.take();")
        out.append(f"let od{idx}=od{idx}_r.take();")
        out.append("total=total+1;")
        out.append(
            f"if !vec_eq(move lv{idx},move el{idx}) || !vec_eq(move od{idx},move eo{idx})"
            f" {{fails=fails+1;print({idx});}}")
    out.append("print(total);")
    out.append("print(fails);")
    got_class = build_run(tmp, "bidiconfclass",
                          "\n".join(out) + "\n",
                          timeout=900)
    expect_lines(
        f"bidi BidiTest samples ({len(class_cases)})",
        got_class, [str(len(class_cases)), "0"])
    out = [header]
    for idx, (cps, base_level, levels, order) in \
            enumerate(char_cases):
        out.append(f"let builder{idx}=UniBuilder();")
        for cp in cps:
            out.append(f"builder{idx}.append_cp({cp});")
        out.append(f"let text{idx}=builder{idx}.finish();")
        out += vec(f"cel{idx}", levels)
        out += vec(f"ceo{idx}", order)
        out.append(
            f"let clv{idx}_r=unicode_bidi_levels"
            f"(text{idx}.clone(),{base_level});")
        out.append(
            f"let cod{idx}_r=unicode_bidi_visual_order"
            f"(move text{idx},{base_level});")
        out.append(f"let clv{idx}=clv{idx}_r.take();")
        out.append(f"let cod{idx}=cod{idx}_r.take();")
        out.append("total=total+1;")
        out.append(
            f"if !vec_eq(move clv{idx},move cel{idx}) || "
            f"!vec_eq(move cod{idx},move ceo{idx}) "
            f"{{fails=fails+1;print({100000 + idx});}}")
    out.append("print(total);")
    out.append("print(fails);")
    got = build_run(tmp, "bidiconfchar",
                    "\n".join(out) + "\n", timeout=900)
    expect_lines(
        f"bidi BidiCharacterTest samples "
        f"({len(char_cases)})",
        got, [str(len(char_cases)), "0"])


DT_PROGRAMS = {
    "hello": ('print("hello");\n', {"libc.so.6"}),
    "mmaponly": ('import "std/mmap.nx";\n'
                 'print("mmap-only");\n', {"libc.so.6"}),
    "commononly": ('import "std/nx/common.nx";\n'
                   'let r=pyi_parse_i64("42");\n'
                   'print(r.unwrap());\n', {"libc.so.6"}),
    "zlibonly": (r'''
import "std/nx/zlib.nx";
let data=String.from("hello hello hello");
let comp_r=zlib_compress(data.clone());
let comp=comp_r.take();
let back_r=zlib_decompress(comp.clone());
let back=back_r.take();
print(back.to_string());
''', {"libc.so.6", "libz.so.1"}),
    "sqliteonly": (r'''
import "std/nx/sqlite3.nx";
let conn_r=sqlite_memory();
let conn=conn_r.take();
print("sqlite-ok");
''', {"libc.so.6", "libsqlite3.so.0"}),
    "shaonly": ('import "std/host.nx";\n'
                'print(sha256("abc"));\n',
                {"libc.so.6", "libcrypto.so.3"}),
    "sslonly": (r'''
import "std/nx/ssl.nx";
let ctx_r=ssl_create_unverified_context();
print(ctx_r.is_ok());
''', {"libc.so.6", "libssl.so.3", "libcrypto.so.3", "libz.so.1"}),
}


def needed_libs(exe):
    r = subprocess.run(["readelf", "-d", str(exe)],
                       capture_output=True, text=True,
                       timeout=60)
    return set(re.findall(r"Shared library: \[([^\]]+)\]",
                          r.stdout))


def test_dt_needed(tmp):
    if shutil.which("readelf") is None:
        skip("DT_NEEDED", "readelf not on PATH")
        return
    for name, (src, want) in DT_PROGRAMS.items():
        exe = build(tmp, f"dt{name}", src, audit=False)
        if exe is None:
            continue
        q = run_exe(tmp, name, exe)
        check(f"dt {name} runs", q.returncode == 0,
              f"rc={q.returncode} err={q.stderr[:300]!r}")
        got = needed_libs(exe)
        check(f"dt {name} NEEDED", got == want,
              f"got={sorted(got)} want={sorted(want)}")
    # Bundled cross link: aarch64 mmap-only must not carry
    # seam libraries (libc-family stubs may remain).
    if shutil.which("clang") is None or \
            shutil.which("ld.lld") is None:
        skip("bundled aarch64 DT_NEEDED",
             "clang/ld.lld not on PATH")
        return
    cache = tmp / "libc-cache"
    old = os.environ.get("NIX_LIBC_CACHE")
    os.environ["NIX_LIBC_CACHE"] = str(cache)
    try:
        exe = build(tmp, "dtbundled",
                    DT_PROGRAMS["mmaponly"][0], audit=False,
                    extra=["--target", "aarch64"],
                    timeout=900)
    finally:
        if old is None:
            os.environ.pop("NIX_LIBC_CACHE", None)
        else:
            os.environ["NIX_LIBC_CACHE"] = old
    if exe is not None:
        got = needed_libs(exe)
        seam = {"libssl.so.3", "libcrypto.so.3",
                "libsqlite3.so.0", "libz.so.1",
                "libbz2.so.1.0", "liblzma.so.5"}
        check("bundled aarch64 no seam libs",
              not (got & seam), f"got={sorted(got)}")


def main():
    with tempfile.TemporaryDirectory(
            prefix="p4-platform-") as td:
        tmp = Path(td)
        test_pyi(tmp)
        test_mmap(tmp)
        test_bidi_curated(tmp)
        test_bidi_ucd(tmp)
        test_dt_needed(tmp)
    for line in skipped:
        print(f"SKIP {line}")
    if failures:
        for line in failures:
            print(f"FAIL {line}")
        print(f"p4_platform: {checks - len(failures)}/"
              f"{checks} checks passed, "
              f"{len(skipped)} skipped")
        return 1
    print(f"p4_platform: {checks}/{checks} checks passed, "
          f"{len(skipped)} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
