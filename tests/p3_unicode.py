#!/usr/bin/env python3
"""Unicode titlecase (std/unicode.nx unicode_title /
unicode_title_text / unicode_is_cased, 0.122 tranche P3).

Oracle: Python str.title() / unicodedata (15.0.0 here,
matching the generated tables). unicode_title is defined
to match Python title() exactly: a character after a
non-Cased predecessor gets its full titlecase mapping, a
character after a Cased predecessor gets its full
lowercase mapping (Final_Sigma included in that branch).
That is deliberately not UAX #29 word segmentation:
apostrophes/digits/combining marks reset the state
("they're" -> "They'Re").

Coverage:
  * Curated strings: digraphs (Ǆǅǆ Ǉǈǉ Ǌǋǌ Ǳǲǳ), ß/ẞ,
    İ/ı, ligatures, Greek sigma + ypogegrammeni, Armenian
    և, ŉ, ǰ, Georgian (titlecase != Mtavruli uppercase),
    Cherokee/Deseret/fullwidth, Roman numerals and other
    non-Lu/Ll/Lt Cased characters, Persian/Arabic (caseless
    pass-through, ZWNJ, Arabic-Indic digits) mixed with
    Latin, combining marks, apostrophes, digits, NUL.
  * Seeded random strings over case-rich pools.
  * Exhaustive all-scalar hashes, three constructions:
    adjacent scalars; space before every scalar (every
    codepoint in the titlecase branch); "A" before every
    scalar (every codepoint in the lowercase branch, and
    the following "A" exposes each codepoint's Cased-ness).
  * unicode_is_cased over every codepoint 0..0x10FFFF
    (surrogates included: false), hashed against the
    Cased set probed from Python title() itself.
  * Invalid UTF-8 error offsets, empty input, _text wrapper.
Programs run with --audit-heap and must report zero live
blocks. Local only; no network. No bidi claim: there is no
Bidi_Class table in the tree (see std/unicode.nx header).
"""
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def env():
    e = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    e["LIBRARY_PATH"] = local + ":" + e.get("LIBRARY_PATH", "")
    e["LD_LIBRARY_PATH"] = local + ":" + e.get(
        "LD_LIBRARY_PATH", "")
    return e


def build_run(tmp, name, src, timeout=600):
    p = tmp / f"{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [FRONTEND, "build", str(p), "--audit-heap", "-O2",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=timeout,
        cwd=ROOT, env=env())
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:600])
    if r.returncode != 0:
        return []
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout, cwd=tmp,
                       env=env())
    check(f"{name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:300]!r} "
          f"out={q.stdout[:300]!r}")
    return q.stdout.splitlines()


PROLOGUE = r'''
import "std/unicode.nx";
import "std/stream.nx";
function hex_of(s:String):String {
    let digits="0123456789abcdef";
    let out=String();
    out.reserve(s.length()*2);
    for i in range(0,s.length()) {
        let b=(long long)s.byte_at(i);
        out.append_byte(digits[b/16]);
        out.append_byte(digits[b%16]);
    }
    return move out;
}
function from_hex(text:string):String {
    let out=String();
    let n=(long long)len(text);
    for i in range(0,n/2) {
        let hi=(long long)text[i*2];
        let lo=(long long)text[i*2+1];
        if hi>=97 {hi=hi-87;}else {hi=hi-48;}
        if lo>=97 {lo=lo-87;}else {lo=lo-48;}
        out.append_byte((unsigned char)(hi*16+lo));
    }
    return move out;
}
function print_hex(r:Result<String,long long>):void {
    if r.is_err() {
        let line=String.from("err ");
        line.append_i64((long long)r.unwrap_err());
        print(line.to_string());
        return;
    }
    let value=r.take();
    let hex=hex_of(move value);
    print(hex.to_string());
}
'''

CURATED = [
    "", "hello WORLD", "HELLO world", "they're bill's",
    "don’t STOP", "123abc DEF456ghi", "_abc def", "a.b c",
    "ß", "ßa ß SS ßß straße STRASSE", "ẞa ẞ",
    "İ i ı I İSTANBUL istanbul IĞDIR ığdır",
    "Ǆǅǆ ǆenana ǅenana ǄENANA", "Ǉǈǉ ǉub ǈub",
    "Ǌǋǌ ǌ ǋ", "Ǳǲǳ ǳenana ǲenana", "ǳǳ ǆǆ ǉǉ",
    "ﬀ ﬁ ﬂ ﬃ ﬄ ﬅ ﬆ ﬀa ﬀﬀ FILE ﬁle",
    "և ԵՒ եւան", "ŉ Ŋŋ", "ǰ Ǳ", "ſs Kk Ωω µμ",
    "Σ ΣΣ ΣΑ ΑΣ ΑΣΑ ΟΣΟΣ σς ΣΊΣΥΦΟΣ",
    "A'Σ A\u0301Σ ΑΣ\u0301 ΑΣ\u0301Α",
    "ᾀ ᾈ ᾱι ᾳ ᾷᾀ", "ᾀᾀ",
    "ႠႡႢ ႠႠ", "ᏸᏹᏸ", "ꭰꭱꭰ", "𐐨𐐀𐐨",
    "ＡＢＣａｂｃ ａｂｃ", "Ⓐⓑ ⒶB ªa ºb ʰb ᴬb Ⅰa ⅲa",
    "a\u0301B e\u0301E \u0301abc",
    "x\u02bcY a\u00b7b a\u0345B \u0345b",
    # Persian/Arabic: caseless, pass through and reset state.
    "سلام دنیا", "تهران ABC کتاب DEF", "کتاب abc کتاب XYZ",
    "می‌خواهم HELLO می‌روم WORLD", "عدد ۱۲۳abc ٤٥٦DEF",
    "قیمت 1,250 تومان TOTAL", "سلامhello دنیاWORLD",
    "Ελληνικά Русский Հայերեն ქართული",
    "ǅeněk ǆeněk", "ﬀﬀ ßß ǳǳ",
    "a\x00b A\x00B", "\x00abc",
    "ǈubǉana ǋegoš", "Ĳssel ĳssel", "ǅǆǅ",
]

INVALID = [
    b"\xff", b"a\xffb", b"abc\xc3", b"\xed\xa0\x80",
    b"ok\xe2\x28\xa1", b"\xf4\x90\x80\x80", b"a\x80b",
]


def random_strings():
    rng = random.Random(20261224)
    pools = [
        list("abcXYZ ßẞİıﬀﬁǄǅǆǇǈǉǊǋǌǱǲǳ'’·0123 _.-"),
        [chr(cp) for cp in range(0x370, 0x400)],
        [chr(cp) for cp in range(0x1e00, 0x1f00)],
        [chr(cp) for cp in range(0x600, 0x700)],
        [chr(cp) for cp in range(0x300, 0x370)],
        [chr(cp) for cp in range(0x400, 0x500)],
        [chr(cp) for cp in range(0xfb00, 0xfb10)],
        [chr(cp) for cp in range(0x2100, 0x2150)],
        [chr(cp) for cp in range(0x10d0, 0x1100)],
        [chr(cp) for cp in range(0x13a0, 0x1400)],
    ]
    out = []
    for _ in range(300):
        pool = rng.choice(pools)
        out.append("".join(
            rng.choice(pool)
            for _ in range(rng.randrange(0, 25))))
    # Mixed-script strings: caseless runs beside Latin words.
    for _ in range(100):
        out.append("".join(
            rng.choice(pools[0] + pools[3])
            for _ in range(rng.randrange(0, 25))))
    return out


def curated_program(strings):
    lines = [PROLOGUE]
    for s in strings:
        h = s.encode("utf-8").hex()
        lines.append(
            f'print_hex(unicode_title(from_hex("{h}")));')
    for raw in INVALID:
        lines.append(
            f'print_hex(unicode_title('
            f'from_hex("{raw.hex()}")));')
    lines.append(r'''
let t1=unicode_title_text("ǆenana ß İSTANBUL سلام");
print(t1.unwrap());
let t2=unicode_title_text("hello WORLD");
print(t2.unwrap());
print(unicode_is_cased(65));
print(unicode_is_cased(97));
print(unicode_is_cased(48));
print(unicode_is_cased(453));
print(unicode_is_cased(170));
print(unicode_is_cased(837));
print(unicode_is_cased(1575));
print(unicode_is_cased(55296));
print(unicode_is_cased(-1));
print(unicode_is_cased(1114112));
''')
    return "\n".join(lines)


def curated_expected(strings):
    out = [s.title().encode("utf-8").hex() for s in strings]
    for raw in INVALID:
        try:
            raw.decode("utf-8")
            out.append("unexpected-valid")
        except UnicodeDecodeError as e:
            out.append(f"err {e.start}")
    out += ["ǅenana Ss İstanbul سلام", "Hello World",
            "true", "true", "false", "true", "true", "true",
            "false", "false", "false", "false"]
    return out


def hash_text(text):
    h = 0
    for ch in text:
        h = (h * 131 + ord(ch)) % 1000000007
    return h, len(text), len(text.encode("utf-8"))


def exhaustive(tmp):
    scalars = [chr(cp) for cp in range(0x110000)
               if not 0xD800 <= cp <= 0xDFFF]
    constructions = {
        "adjacent": "".join(scalars),
        "spaced": "".join(" " + ch for ch in scalars),
        "a_prefixed": "".join("A" + ch for ch in scalars),
    }
    for name, text in constructions.items():
        (tmp / f"{name}.bin").write_bytes(
            text.encode("utf-8"))
    src = PROLOGUE + r'''
function hash_of(s:String):void {
    let reader=UnicodeReader(move s);
    let h:long long=0;
    let count:long long=0;
    while true {
        let step=reader.next_codepoint();
        if step.is_err() {break;}
        h=(h*131+step.unwrap())%1000000007;
        count=count+1;
    }
    let line=String();
    line.append_i64(h);line.append(" ");
    line.append_i64(count);line.append(" ");
    line.append_i64(reader.length());
    print(line.to_string());
}
function title_file(path:string):void {
    let open_r=stream_open_reader(path);
    let reader=open_r.take();
    let size_r=reader.size();
    let whole_r=reader.read(size_r.unwrap());
    let titled_r=unicode_title(whole_r.take());
    hash_of(titled_r.take());
}
title_file("adjacent.bin");
title_file("spaced.bin");
title_file("a_prefixed.bin");
let cased_count:long long=0;
let cased_hash:long long=0;
for cp in range(0,1114112) {
    if unicode_is_cased(cp) {
        cased_count=cased_count+1;
        cased_hash=(cased_hash*131+cp)%1000000007;
    }
}
let line=String();
line.append_i64(cased_count);line.append(" ");
line.append_i64(cased_hash);
print(line.to_string());
'''
    got = build_run(tmp, "exhaustive_title", src)
    expected = []
    for text in constructions.values():
        h, count, nbytes = hash_text(text.title())
        expected.append(f"{h} {count} {nbytes}")
    # Cased set probed from Python title() itself: X is
    # Cased iff a following "A" is lowercased.
    cased = [cp for cp in range(0x110000)
             if not 0xD800 <= cp <= 0xDFFF
             and (chr(cp) + "A").title().endswith("a")]
    h = 0
    for cp in cased:
        h = (h * 131 + cp) % 1000000007
    expected.append(f"{len(cased)} {h}")
    check("exhaustive title/is_cased lines",
          got == expected,
          f"got {got} want {expected} "
          f"(unicodedata {unicodedata.unidata_version})")
    print(f"exhaustive: {len(scalars)} scalars x3 "
          f"constructions, {len(cased)} cased codepoints")


def main():
    # Oracle sanity: hard-coded expectations so a wrong
    # oracle use cannot silently agree with itself.
    check("oracle digraph", "ǆenana".title() == "ǅenana")
    check("oracle sharp-s", "ß".title() == "Ss")
    check("oracle dotted-I", "İ".title() == "İ"
          and "ı".title() == "I")
    check("oracle apostrophe",
          "they're".title() == "They'Re")
    strings = CURATED + random_strings()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        (tmp / "std").mkdir()
        for name in ("unicode.nx", "unicode_tables.nx",
                     "string.nx", "vector.nx", "outcome.nx",
                     "option.nx", "stream.nx"):
            shutil.copy(ROOT / "std" / name,
                        tmp / "std" / name)
        got = build_run(tmp, "title_curated",
                        curated_program(strings))
        expected = curated_expected(strings)
        check("curated line-count", len(got) == len(expected),
              f"got {len(got)} want {len(expected)}")
        for i, (g, w) in enumerate(zip(got, expected)):
            check(f"curated[{i}]", g == w,
                  f"got {g!r} want {w!r}")
        exhaustive(tmp)
    if failures:
        print(f"{checks - len(failures)}/{checks} "
              f"p3-unicode checks passed")
        for f in failures[:40]:
            print("FAIL", f)
        raise SystemExit(1)
    print(checks, "p3-unicode checks passed")


if __name__ == "__main__":
    main()
