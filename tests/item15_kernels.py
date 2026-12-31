#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 15 group B: string/vector kernels.

Differential tests against a Python oracle for the
group B changes: grouped-rescan anchor search
(String.find/find_owned/find_byte), 32-byte SWAR ASCII
case (String.upper/lower, Bytes.ascii_upper/lower,
string_ops ascii_case), widened base64 encode/decode,
strict UTF-8 helpers (String.utf8_*, Bytes.utf8_*),
and bulk fill (Vector.fill/resize/fill_range,
simd_text vector_u8_*). Cases cover empty needle,
needle longer than haystack, start/end clamping,
embedded NUL, Persian UTF-8, overlapping matches,
tails and unaligned offsets, frequent/absent anchors
on >64 KiB haystacks (sampled anchor selection), and
trap exits. Compiled with ./nxc-self --audit-heap;
0 live blocks asserted. Hello size asserted 6120.
"""
import base64
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []
diff_cases = 0


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def build(tmp, name, code, audit=True):
    src = tmp / f"{name}.nx"
    exe = tmp / f"{name}.bin"
    src.write_text(code)
    args = [str(ROOT / "nxc-self"), "build", str(src),
            "-O2", "-o", str(exe)]
    if audit:
        args.insert(4, "--audit-heap")
    r = subprocess.run(args, capture_output=True,
                       text=True, timeout=180, cwd=ROOT)
    return r, exe


def run_program(tmp, name, code, expected):
    global diff_cases
    r, exe = build(tmp, name, code)
    check(f"{name} builds", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    if r.returncode != 0:
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=120)
    check(f"{name} exits 0", q.returncode == 0,
          q.stdout[-500:] + q.stderr[-500:])
    check(f"{name} heap audit 0 live",
          "0 live blocks, 0 live bytes" in q.stderr,
          q.stderr[-300:])
    got = q.stdout.splitlines()
    diff_cases += len(expected)
    check(f"{name} trace exact ({len(expected)} lines)",
          got == expected,
          next((f"line {i}: got {g!r} want {w!r}"
                for i, (g, w) in enumerate(
                    zip(got, expected)) if g != w),
               f"length got {len(got)} want {len(expected)}"))


def run_trap(tmp, name, code):
    r, exe = build(tmp, name, code)
    check(f"{name} builds", r.returncode == 0,
          (r.stdout + r.stderr)[:500])
    if r.returncode != 0:
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=60)
    check(f"{name} traps 101", q.returncode == 101,
          f"rc={q.returncode} out={q.stdout!r}")


def arr(data):
    return '"' + data.hex() + '"' 


MK = """
function hexv(c:unsigned char):long long {
    if c>=48 && c<=57 {return (long long)c-48;}
    if c>=97 && c<=102 {return (long long)c-87;}
    return (long long)c-55;
}
function mk(hex:string):String {
    let s=String();
    let n=(long long)len(hex);
    for i in range(0,n/2) {
        s.append_byte((unsigned char)(
            hexv(text_byte(hex,i*2,n))*16
            +hexv(text_byte(hex,i*2+1,n))));
    }
    return move s;
}
function show(s:String):long long {
    let h:long long=0;
    for i in range(0,s.length()) {
        h=wrapping_add(wrapping_mul(h,131),
            (long long)s.byte_at(i)+1);
    }
    return h;
}
function fo(h:string,n:string,start:long long):long long {
    let hay=mk(h);let needle=mk(n);
    return hay.find_owned(move needle,start);
}
function fb(h:string,b:long long):long long {
    let hay=mk(h);
    return hay.find_byte((unsigned char)b);
}
function fbf(h:string,b:long long,start:long long):long long {
    let hay=mk(h);
    return hay.find_byte_from((unsigned char)b,start);
}
function fbr(h:string,b:long long,lo:long long,hi:long long):long long {
    let hay=mk(h);
    return hay.find_byte_range((unsigned char)b,lo,hi);
}
function ft(h:string,needle:string,start:long long,end:long long):long long {
    let hay=mk(h);
    return hay.find(needle,start,end);
}
function upper_h(h:string):long long {
    let s=mk(h);let out=s.upper();return show(move out);
}
function lower_h(h:string):long long {
    let s=mk(h);let out=s.lower();return show(move out);
}
"""
rng = random.Random(20261228)

# ------------------------------------------------ search
def search_program():
    lines = ['import "std/string.nx";', MK]
    expected = []
    cases = [
        (b"", b""), (b"", b"a"), (b"a", b""), (b"abc", b"abcd"),
        (b"aaaa", b"aa"), (b"ababab", b"abab"),
        (b"a\x00b\x00c", b"\x00b"), (b"a\x00b", b"\x00"),
        ("سلام دنیا سلام".encode(), "دنیا".encode()),
        ("سلام".encode(), "س".encode()),
        (b"the quick brown fox", b"zebra"),
        (b"xyz", b"xyz"), (b"xyz", b"yz"), (b"xyz", b"x"),
    ]
    for _ in range(60):
        n = rng.randrange(0, 80)
        hay = bytes(rng.choice(b"abc\x00\xd8\xb3 ")
                    for _ in range(n))
        m = rng.randrange(0, 8)
        needle = bytes(rng.choice(b"abc\x00\xd8\xb3 ")
                       for _ in range(m))
        cases.append((hay, needle))
    for hay, needle in cases:
        for start in (0, 1, -1, 5, 1000):
            lines.append(
                f"print(fo({arr(hay)},{arr(needle)},{start}));")
            if not needle:
                want = start if start <= len(hay) else -1
            elif start < 0:
                want = -1
            else:
                want = hay.find(needle, start)
            expected.append(str(want))
        # find_byte / from / range
        for b in (0, 97, 0xd8, 255):
            lines.append(f"print(fb({arr(hay)},{b}));")
            expected.append(str(hay.find(bytes([b]))))
            lines.append(f"print(fbf({arr(hay)},{b},2));")
            expected.append(str(hay.find(bytes([b]), 2)))
            lines.append(f"print(fbr({arr(hay)},{b},1,3));")
            seg = hay[1:3].find(bytes([b]))
            expected.append(str(seg + 1 if seg >= 0 else -1))
    # legacy find with start/end clamping (Python slice
    # semantics via clamp_index)
    for hay, needle, start, end in [
            ("hello world hello", "hello", 0, 17),
            ("hello world hello", "hello", 1, 17),
            ("hello world hello", "hello", -5, 17),
            ("hello world hello", "hello", 0, 5),
            ("hello", "", 3, 3), ("hello", "", 4, 3),
            ("hello", "l", -100, 100),
            ("سلام سلام", "سلام", 9, 100)]:
        hb = hay.encode()
        nb = needle.encode()
        lines.append(
            f'print(ft({arr(hb)},"{needle}",{start},{end}));')
        lo = start + len(hb) if start < 0 else start
        lo = min(max(lo, 0), len(hb))
        hi = end + len(hb) if end < 0 else end
        hi = min(max(hi, 0), len(hb))
        if not nb:
            want = lo if lo <= hi else -1
        else:
            found = hb.find(nb, lo, hi)
            want = found
        expected.append(str(want))
    # large haystacks: sampled anchor / BMH / grouped
    # rescan paths, tails and unaligned offsets
    pangram = b"the quick brown fox jumps over the lazy dog. "
    for idx, (size, needle, at) in enumerate([
            (200000, b"zebra-needle-xyz", 199000),
            (200000, b"over the lazy zebra", 199000),
            (200000, b"zebra", 63), (200000, b"zebra", 64),
            (200000, b"zebra", 65), (200000, b"zebra", 127),
            (200000, b"zebra", 199995),
            (200000, b"the quick", 100000),
            (70000, b"qqqqq", -1),
            (70000, b"dog. the", 69992),
            (5000, b"zebra", 4995),
            (5000, b"zebra", 0)]):
        hay = bytearray((pangram * (size // len(pangram) + 1))[:size])
        if at >= 0:
            hay[at:at + len(needle)] = needle
        buf = f"buf{idx}"
        lines.append(f"""
    let {buf}=String.with_capacity({size});
    while {buf}.length()< {size} {{
        {buf}.append("the quick brown fox jumps over the lazy dog. ");
    }}
    {buf}.truncate({size});
""")
        if at >= 0:
            for j, b in enumerate(needle):
                lines.append(
                    f"    {buf}.set_byte({at + j},{b});")
        lines.append(
            f"    let nd{idx}=mk({arr(needle)});"
            f"print({buf}.find_owned(move nd{idx},0));")
        expected.append(str(bytes(hay).find(needle)))
    return "\n".join(lines), expected


# ------------------------------------------------ case
def case_program():
    lines = ['import "std/string.nx";',
             'import "std/bytes_text.nx";',
             'import "std/string_ops.nx";', MK, '''
function bytes_upper_h(h:string):long long {
    let b=Bytes.from_string(mk(h));
    let out=b.ascii_upper();
    return show(out.to_string_owned());
}
function bytes_lower_h(h:string):long long {
    let b=Bytes.from_string(mk(h));
    let out=b.ascii_lower();
    return show(out.to_string_owned());
}
function bytes_is_ascii(h:string):bool {
    let b=Bytes.from_string(mk(h));
    return b.is_ascii();
}
''']
    expected = []

    def h(data):
        v = 0
        for b in data:
            v = (v * 131 + b + 1) % (1 << 64)
        if v >= (1 << 63):
            v -= 1 << 64
        return str(v)

    cases = [bytes(range(256)), b"", b"a", b"Z" * 31,
             b"aZ09 " * 20,
             "سلام AbC".encode(),
             bytes(rng.randrange(256) for _ in range(1000))]
    for n in range(0, 70):
        cases.append(bytes((i * 37 + n) % 256
                           for i in range(n)))
    for data in cases:
        lines.append(f"print(upper_h({arr(data)}));")
        expected.append(h(data.upper()))
        lines.append(f"print(lower_h({arr(data)}));")
        expected.append(h(data.lower()))
        lines.append(f"print(bytes_upper_h({arr(data)}));")
        expected.append(h(data.upper()))
        lines.append(f"print(bytes_lower_h({arr(data)}));")
        expected.append(h(data.lower()))
        lines.append(f"print(bytes_is_ascii({arr(data)}));")
        expected.append("true" if all(b < 128 for b in data)
                        else "false")
    # string_ops legacy path, small and >=4096
    for ti, text in enumerate(
            ["AbC xYz 09", "a" * 5000 + "B" * 100,
             "Z" * 4096, "q" * 4095 + "Q"]):
        lines.append(f'print(len(ascii_upper("{text}")));')
        expected.append(str(len(text)))
        lines.append(
            f'let t{ti}=ascii_lower("{text}");'
            f"print((long long)t{ti}[0]);")
        expected.append(str(text.lower().encode()[0]))
    return "\n".join(lines), expected


# ------------------------------------------------ base64
def base64_program():
    lines = ['import "std/string.nx";',
             'import "std/nx/base64.nx";', MK, '''
function enc_h(h:string):string {
    let out=base64_b64encode(mk(h));
    return out.to_string();
}
function enc_url_h(h:string):string {
    let out=base64_urlsafe_b64encode(mk(h));
    return out.to_string();
}
function dec_h(h:string):long long {
    let r=base64_b64decode_owned(mk(h));
    let out=r.take();
    return show(move out);
}
function dec_err(h:string):bool {
    let r=base64_b64decode_owned(mk(h));
    return r.is_err();
}
''']
    expected = []
    cases = [b"", b"f", b"fo", b"foo", b"foob", b"fooba",
             b"foobar", bytes(range(256))]
    for n in list(range(0, 40)) + [100, 101, 102, 1000]:
        cases.append(bytes(rng.randrange(256)
                           for _ in range(n)))
    for data in cases:
        lines.append(f"print(enc_h({arr(data)}));")
        expected.append(base64.b64encode(data).decode())
        lines.append(f"print(enc_url_h({arr(data)}));")
        expected.append(
            base64.urlsafe_b64encode(data).decode())
        enc = base64.b64encode(data)
        lines.append(f"print(dec_h({arr(enc)}));")
        v = 0
        for b in data:
            v = (v * 131 + b + 1) % (1 << 64)
        if v >= (1 << 63):
            v -= 1 << 64
        expected.append(str(v))
    # invalid / padding edge cases: err flag only
    for enc in [b"Zg==", b"Zg=", b"Z===", b"====", b"Zg",
                b"Zm9vYg==", b"Zm9vYg", b"Zm9v*Yg==",
                b"Zm9v Yg==", b"AB=C", b"YWI=", b"YQ==",
                b"YQ", b"", b"====", b"Zm9vYg==extra"]:
        lines.append(f"print(dec_err({arr(enc)}));")
        # Mirror documented Nox semantics: discard
        # non-alphabet bytes, length multiple of 4,
        # per group '=' in position 0/1 is an error,
        # '=' in position 2 ends the group (position 3
        # unchecked), groups after a padded group are
        # still decoded.
        alpha = set(b"ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                    b"abcdefghijklmnopqrstuvwxyz"
                    b"0123456789+/=")
        clean = bytes(b for b in enc if b in alpha)
        ok = len(clean) % 4 == 0
        if ok:
            for g in range(0, len(clean), 4):
                grp = clean[g:g + 4]
                if grp[0] == 61 or grp[1] == 61:
                    ok = False
                elif grp[2] != 61 and grp[3] == 61:
                    pass
        want = not ok
        expected.append("true" if want else "false")
    return "\n".join(lines), expected


# ------------------------------------------------ utf8
def utf8_oracle(data):
    try:
        text = data.decode("utf-8")
        return -1, len(text), sum(map(ord, text))
    except UnicodeDecodeError as e:
        return e.start, -1, -1


def utf8_program():
    lines = ['import "std/string.nx";',
             'import "std/bytes_text.nx";', MK, '''
function u_first(h:string):long long {
    let s=mk(h);return s.utf8_first_invalid();
}
function u_validate(h:string):bool {
    let s=mk(h);return s.utf8_validate();
}
function u_count(h:string):long long {
    let s=mk(h);return s.utf8_codepoint_count();
}
function u_sum(h:string):long long {
    let s=mk(h);return s.utf8_codepoint_sum();
}
function u_at(h:string,at:long long):long long {
    let s=mk(h);return s.utf8_decode_at(at);
}
function b_first(h:string):long long {
    let b=Bytes.from_string(mk(h));
    return b.utf8_first_invalid();
}
function b_count_ok(h:string):bool {
    let b=Bytes.from_string(mk(h));
    let r=b.utf8_codepoint_count();
    return r.is_ok();
}
function b_cps_len(h:string):long long {
    let b=Bytes.from_string(mk(h));
    let r=b.utf8_codepoints();
    let cps=r.take();
    return cps.length();
}
''']
    expected = []
    cases = [
        b"", b"hello", "سلام دنیا".encode(),
        "héllo→𝄞".encode(), b"\xc3\xa9", b"\xc3",
        b"\xc0\x80", b"\xc1\xbf", b"\xe0\x80\x80",
        b"\xed\xa0\x80", b"\xf4\x90\x80\x80",
        b"\xf5\x80\x80\x80", b"\x80", b"a\x80b",
        b"\xe2\x82", b"\xf0\x9f\x98\x80",
        b"abc\xff", b"\xdf\xbf", b"\xef\xbf\xbf",
        b"a" * 100, b"a" * 63 + "س".encode() + b"b" * 63,
        ("سلام" * 100).encode(),
        bytes(rng.randrange(256) for _ in range(200)),
    ]
    for data in cases:
        bad, count, total = utf8_oracle(data)
        lines.append(
            f"print(u_first({arr(data)}));")
        expected.append(str(bad))
        lines.append(
            f"print(u_validate({arr(data)}));")
        expected.append("true" if bad < 0 else "false")
        lines.append(
            f"print(u_count({arr(data)}));")
        expected.append(str(count))
        lines.append(
            f"print(u_sum({arr(data)}));")
        expected.append(str(total))
        # Bytes surface, same oracle
        lines.append(f"print(b_first({arr(data)}));")
        expected.append(str(bad))
        lines.append(f"print(b_count_ok({arr(data)}));")
        expected.append("true" if bad < 0 else "false")
        if bad < 0:
            lines.append(f"print(b_cps_len({arr(data)}));")
            expected.append(str(count))
    # decode_at packing at every offset of a mixed string
    data = "aé€𝄞س".encode()
    for at in range(-1, len(data) + 1):
        lines.append(
            f"print(u_at({arr(data)},{at}));")
        if at < 0 or at >= len(data):
            want = -1
        else:
            try:
                ch = data[at:].decode("utf-8")[0]
                width = len(ch.encode())
                want = ord(ch) * 4 + width - 1
            except Exception:
                want = -1
        expected.append(str(want))
    return "\n".join(lines), expected


# ------------------------------------------------ fill
def fill_program():
    lines = ['import "std/string.nx";',
             'import "std/vector.nx";',
             'import "std/simd_text.nx";',
             'import "std/bytes_text.nx";']
    expected = []
    lines.append("""
    let v=Vector<unsigned char>();
    v.fill((unsigned char)7,5);
    print(v.length()); print((long long)v.at(0));
    print((long long)v.at(4));
    v.resize(3,(unsigned char)9);
    print(v.length()); print((long long)v.at(2));
    v.resize(6,(unsigned char)9);
    print(v.length()); print((long long)v.at(3));
    print((long long)v.at(5));
    v.fill_range(1,4,(unsigned char)3);
    print((long long)v.at(0)); print((long long)v.at(1));
    print((long long)v.at(3)); print((long long)v.at(4));
    v.fill((unsigned char)1,0);
    print(v.length());
    let w=Vector<long long>();
    w.resize(4,42);
    print(w.at(0)+w.at(3));
    w.fill_range(0,4,-5);
    print(w.at(2));
    let u=vector_u8_filled((unsigned char)65,10);
    print(u.length()); print((long long)u.at(9));
    let u2=vector_u8_resize(move u,4,(unsigned char)66);
    print(u2.length()); print((long long)u2.at(3));
    let u3=vector_u8_resize(move u2,7,(unsigned char)66);
    print(u3.length()); print((long long)u3.at(4));
    print((long long)u3.at(6));
    let u4=vector_u8_filled((unsigned char)0,0);
    print(u4.length());
    let br=Bytes.repeat_byte((unsigned char)120,3000000);
    let b=br.take();
    print(b.length()); print((long long)b.at(2999999));
    let br0=Bytes.repeat_byte((unsigned char)120,0);
    let b0=br0.take();
    print(b0.length());
""")
    expected += ["5", "7", "7", "3", "7", "6", "9", "9",
                 "7", "3", "3", "9", "6", "84", "-5",
                 "10", "65", "4", "65", "7", "66", "66",
                 "0", "3000000", "120", "0"]
    return "\n".join(lines), expected


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        (tmp / "std").symlink_to(ROOT / "std",
                                 target_is_directory=True)
        for name, gen in [("search", search_program),
                          ("case", case_program),
                          ("base64", base64_program),
                          ("utf8", utf8_program),
                          ("fill", fill_program)]:
            code, expected = gen()
            run_program(tmp, name, code, expected)
        traps = [
            ("trap_fill_negative",
             'import "std/vector.nx";\n'
             "let v=Vector<unsigned char>();"
             "v.fill((unsigned char)1,-1);"),
            ("trap_resize_negative",
             'import "std/vector.nx";\n'
             "let v=Vector<unsigned char>();"
             "v.resize(-1,(unsigned char)1);"),
            ("trap_fill_range_oob",
             'import "std/vector.nx";\n'
             "let v=Vector<unsigned char>();"
             "v.fill((unsigned char)1,3);"
             "v.fill_range(0,4,(unsigned char)2);"),
            ("trap_u8_resize_negative",
             'import "std/simd_text.nx";\n'
             "let v=Vector<unsigned char>();"
             "let w=vector_u8_resize(move v,-1,"
             "(unsigned char)1);print(w.length());"),
        ]
        for name, code in traps:
            run_trap(tmp, name, code)
        # Move-only fill is a compile-time reject (copy-out
        # guard), stronger than the runtime scalar trap.
        r, _exe = build(tmp, "reject_fill_string",
                        'import "std/string.nx";\n'
                        'import "std/vector.nx";\n'
                        "let v=Vector<String>();"
                        'v.fill(String.from("hi"),3);',
                        audit=False)
        check("reject_fill_string compile reject",
              r.returncode != 0
              and "copies a move-only element" in
              (r.stdout + r.stderr),
              (r.stdout + r.stderr)[:500])
        # hello size unchanged (non-importers)
        r, exe = build(tmp, "hello", 'print("hello");\n',
                       audit=False)
        check("hello builds", r.returncode == 0,
              r.stdout + r.stderr)
        size = exe.stat().st_size if exe.exists() else -1
        check("hello size 6120", size == 6120,
              f"actual {size}")
    print(f"item15_kernels: checks={checks} "
          f"diff_cases={diff_cases} "
          f"failures={len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
