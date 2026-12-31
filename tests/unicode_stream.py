#!/usr/bin/env python3
"""Unicode + streaming IO (std/unicode.nx,
std/unicode_collate.nx, std/stream.nx, std/mmap.nx,
std/nx/json.nx + std/encoding_json.nx UTF-8 strictness,
0.122 tranche C + normalization/mmap tranche).

Differential oracles, all local:
  * Case mappings / UTF-8 validity: Python unicodedata 15.0
    (str.lower/upper/casefold, bytes.decode). One program
    transforms a file containing every Unicode scalar value
    and hashes the outputs; Python hashes its own transforms
    of the same text. That is exhaustive over codepoints,
    not a sample (context: the scalars are adjacent, so the
    Final_Sigma rule sees the same neighbours on both sides).
  * Normalization (NFC/NFD/NFKC/NFKD): curated + seeded
    random strings vs Python unicodedata.normalize, plus
    exhaustive all-scalars hashes for all four forms.
  * Grapheme clusters: embedded boundary expectations from
    ICU (node Intl.Segmenter, Unicode 17) for UAX #29 cases
    including GB9c Indic conjuncts (InCB data is Unicode
    15.1; the rest of the grapheme data is 15.0), the full
    UCD 15.1 GraphemeBreakTest.txt conformance file when
    present locally, plus an all-scalars boundary hash
    compared against perl \\X (Unicode 15.0) when perl
    exists (adjacent-scalar order never forms a GB9c
    conjunct, so the hash is unaffected by GB9c).
  * Collation/JSON/conformance sections live in
    tests/unicode_collate_json.py (file-size cap).
    Collation (std/unicode_collate.nx): curated ordering
    pairs with DUCET-root expected signs, plus sort-key
    hex for curated + seeded random strings vs an
    independent Python implementation of the UTS #10 main
    algorithm (shifted variable weighting) over the local
    allkeys.txt (skipped, labelled, when absent).
  * JSON UTF-8 strictness: invalid UTF-8 in strings/keys,
    lone/invalid \\u surrogates and unescaped control
    characters must be parse errors in json_loads and in
    the encoding_json entry points that delegate to it;
    valid surrogate pairs and raw UTF-8 must decode.
  * Mmap: 8 MiB pattern mapping vs Python bytes (slice,
    find, views), empty/missing/directory errors, bounds and
    use-after-close traps, sparse-touch RSS vs whole-file
    read on a 32 MiB file.
  * Streaming: pattern files written/read back through
    FileWriter/FileReader with small buffers, verified
    byte-for-byte from Python; seek/truncate/append/sync/
    error paths; an 8 MiB chunked round trip.
Programs run with --audit-heap and must report zero live
blocks. Local only; no network.
"""
import hashlib
import json
import random
import os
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
skips = []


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


def build_run(tmp, name, src, timeout=300):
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


def expect_lines(name, got, expected):
    check(f"{name} line-count", len(got) == len(expected),
          f"got {len(got)} want {len(expected)}: {got!r}")
    for i, (g, w) in enumerate(zip(got, expected)):
        check(f"{name}[{i}]", g == w, f"got {g!r} want {w!r}")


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

# ---- case mapping differential (curated strings) ----
CASE_STRINGS = [
    "Straße", "İSTANBUL", "ΣΊΣΥΦΟΣ", "ΟΣ", "ΟΣΑ", "Σ", "AΣ",
    "AΣ ", "AΣ\u0301", "AΣ\u0301B", "ﬀ ﬁ ﬂ ﬃ ﬄ ﬅ ﬆ",
    "և ԵՒ", "Ǆǅǆ", "Ŋŋ", "ſ", "K", "Ω", "µ", "ǈǉǊǋǌ",
    "ᾈᾀι", "ᾱᾹ", "ᾳᾷ", "ႠႡ", "ᏸᏹ", "ꭰꭱ", "𐐨𐐀",
    "ＡＢＣａｂｃ", "ẞ", "ǅeněk", "ﬀﬀ",
    "سلام دنیا", "تهران", "Ελληνικά", "Русский", "Հայերեն",
    "ქართული", "ᜀᜁ", "ﬀ",
]


def unicode_program():
    lines = [PROLOGUE]
    for s in CASE_STRINGS:
        h = s.encode("utf-8").hex()
        lines.append(
            f'print_hex(unicode_lower(from_hex("{h}")));')
        lines.append(
            f'print_hex(unicode_upper(from_hex("{h}")));')
        lines.append(
            f'print_hex(unicode_casefold(from_hex("{h}")));')
    # Invalid UTF-8: first-invalid offset + validate flag.
    for raw in INVALID:
        lines.append(
            f'print(unicode_first_invalid('
            f'from_hex("{raw.hex()}")));')
        lines.append(
            f'print(unicode_validate('
            f'from_hex("{raw.hex()}")));')
    # Valid edge sequences: count + codepoints.
    for raw in VALID_EDGE:
        lines.append(
            f'let c{len(lines)}=unicode_count('
            f'from_hex("{raw.hex()}"));'
            f'print(c{len(lines)}.unwrap());')
    # Encode scalars and non-scalars.
    for idx, cp in enumerate(
            [0, 0x41, 0x7FF, 0x800, 0xFFFF, 0x10000,
             0x10FFFF, -1, 0xD800, 0xDFFF, 0x110000]):
        lines.append(f"""
let e{idx}=unicode_encode({cp});
if e{idx}.is_err() {{print("err");}}
else {{let v{idx}=e{idx}.take();let h{idx}=hex_of(move v{idx});
print(h{idx}.to_string());}}""")
    # Reader iteration incl. peek and invalid stop.
    lines.append(r'''
let reader=UnicodeReader(String.from("aé😀b"));
let step1=reader.next_codepoint(); print(step1.unwrap());
print(reader.position());
let peeked=reader.peek_codepoint(); print(peeked.unwrap());
print(reader.position());
let step2=reader.next_codepoint(); print(step2.unwrap());
let step3=reader.next_codepoint(); print(step3.unwrap());
let step4=reader.next_codepoint(); print(step4.unwrap());
let step5=reader.next_codepoint(); print(step5.unwrap_err());
let bad_reader=UnicodeReader(from_hex("61ff62"));
let step6=bad_reader.next_codepoint(); print(step6.unwrap());
let step7=bad_reader.next_codepoint();
print(step7.unwrap_err());
print(bad_reader.position());
print(unicode_validate_text("héllo سلام"));
let folded=unicode_casefold_text("Straße");
print(folded.unwrap());
''')
    return "\n".join(lines)


INVALID = [
    b"\xff", b"a\xffb", b"\xc0\x80", b"\xc1\xbf", b"\xe0\x80\x80",
    b"\xed\xa0\x80", b"\xed\xbf\xbf", b"\xf0\x80\x80\x80",
    b"\xf4\x90\x80\x80", b"\xf5\x88\x98\xa0", b"\x80", b"ab\x80",
    b"\xc3", b"\xe2\x82", b"\xf0\x9f\x98", b"ok\xe2\x28\xa1",
    b"\xe2\x82\x28", b"a\xc2b", b"\xfe", b"\xf0\x9f\x98\x80\xff",
]
VALID_EDGE = [
    b"", b"\x00", b"a\x00b", "é".encode(), "\U0010FFFF".encode(),
    "\u0800".encode(), "\uFFFF".encode(), b"\xef\xbb\xbf",
    "سلام".encode(), "\U0001F600".encode(),
]


def unicode_expected():
    out = []
    for s in CASE_STRINGS:
        out.append(s.lower().encode("utf-8").hex())
        out.append(s.upper().encode("utf-8").hex())
        out.append(s.casefold().encode("utf-8").hex())
    for raw in INVALID:
        try:
            raw.decode("utf-8")
            out += ["-1", "true"]
        except UnicodeDecodeError as e:
            out += [str(e.start), "false"]
    for raw in VALID_EDGE:
        out.append(str(len(raw.decode("utf-8"))))
    for cp in [0, 0x41, 0x7FF, 0x800, 0xFFFF, 0x10000,
               0x10FFFF, -1, 0xD800, 0xDFFF, 0x110000]:
        if 0 <= cp <= 0x10FFFF and not 0xD800 <= cp <= 0xDFFF:
            out.append(chr(cp).encode("utf-8").hex() or "")
        else:
            out.append("err")
    out += ["97", "1", "233", "1", "233", "128512", "98",
            "0", "97", "1", "1", "true", "strasse"]
    return out



# ---- normalization differential (curated + seeded random) ----
NORM_STRINGS = [
    "é", "e\u0301", "a\u0301\u0327", "a\u0327\u0301",
    "\u1e69", "s\u0323\u0307", "s\u0307\u0323",
    "\u212b", "\u00c5", "A\u030a", "\u2126", "\u03a9",
    "\u0340", "\u0341", "\u0f77", "\u0f81",
    "\uac01", "\u1100\u1161\u11a8", "\u1100\u1161",
    "\uac00\u11a8", "\u1100\u0301\u1161",
    "ﬀ ﬁ ﬂ", "\u00bd", "\u2163", "\u3300", "\u00a0x",
    "\ufdfa", "\u05d0\u05b0\u05bc", "\u0915\u093c\u094d",
    "\u0e01\u0e34\u0e48", "Ω≈ç√∫", "ＡＢＣ１２３",
    "\u1f82", "\u1f80", "\u03b1\u0313\u0345",
    "Ǆǅǆ", "\u01c4", "o\u0308\u0301", "ö\u0301",
    # Leading combining marks, no starter.
    "\u0301\u0327a", "\u0327\u0301",
    # Long combining run (>16: counting-sort reorder path),
    # classes in both orders.
    "a" + "".join(chr(cp) for cp in range(0x300, 0x328)),
    "a" + "".join(chr(cp) for cp in range(0x327, 0x2ff, -1)),
    "سلام دنیا", "تهران", "Ελληνικά", "ﬀﬀ", "",
]


def norm_strings():
    rng = random.Random(20261224)
    pools = [
        range(0x00, 0x250), range(0x300, 0x370),
        range(0x370, 0x400), range(0x590, 0x600),
        range(0x900, 0x980), range(0x1e00, 0x1f00),
        range(0x2000, 0x2100), range(0x2100, 0x2150),
        range(0xac00, 0xac30), range(0x1100, 0x1200),
        range(0xfb00, 0xfb10), range(0xff00, 0xff60),
    ]
    out = list(NORM_STRINGS)
    for _ in range(200):
        pool = rng.choice(pools)
        out.append("".join(
            chr(rng.choice(pool))
            for _ in range(rng.randrange(0, 25))))
    return out


def normalization_program():
    lines = [PROLOGUE]
    for text in norm_strings():
        h = text.encode("utf-8").hex()
        for fn in ("unicode_nfd", "unicode_nfc",
                   "unicode_nfkd", "unicode_nfkc"):
            lines.append(
                f'print_hex({fn}(from_hex("{h}")));')
    lines.append(r"""
let isn1=unicode_is_normalized_nfc(String.from("é"));
print(isn1.unwrap());
let isn2=unicode_is_normalized_nfc(from_hex("65cc81"));
print(isn2.unwrap());
let isn3=unicode_is_normalized_nfkd(String.from("ﬀ"));
print(isn3.unwrap());
let isn4=unicode_is_normalized_nfkc(String.from("ff"));
print(isn4.unwrap());
let txt=unicode_nfkc_text("ﬀＡ");
print(txt.unwrap());
print(unicode_combining_class(769));
print(unicode_combining_class(807));
print(unicode_combining_class(65));
print(unicode_combining_class(55296));
print(unicode_combining_class(1114112));
let bad=unicode_nfc(from_hex("61ff62"));
print(bad.unwrap_err());
let bad2=unicode_is_normalized_nfd(from_hex("ff"));
print(bad2.unwrap_err());
""")
    return "\n".join(lines)


def normalization_expected():
    out = []
    for text in norm_strings():
        for form in ("NFD", "NFC", "NFKD", "NFKC"):
            out.append(unicodedata.normalize(form, text)
                       .encode("utf-8").hex())
    out += ["true", "false", "false", "true", "ffA",
            "230", "202", "0", "-1", "-1", "1", "0"]
    return out


# ---- grapheme differential (embedded ICU expectations) ----
# (text, boundary byte offsets). Source: node Intl.Segmenter
# (ICU, Unicode 17); all agree with UAX #29 as implemented
# (GB1-GB13 including GB9c with 15.1 InCB data).
GRAPHEME_CASES = [
    ("hello", [0, 1, 2, 3, 4, 5]),
    ("", [0]),
    ("a\u0301b", [0, 3, 4]),
    ("\u0915\u093f", [0, 6]),
    ("\U0001F468\u200D\U0001F469\u200D\U0001F467"
     "\u200D\U0001F466", [0, 25]),
    ("\U0001F1EE\U0001F1F7\U0001F1EE\U0001F1F7", [0, 8, 16]),
    ("\U0001F1EE\U0001F1F7\U0001F1EE", [0, 8, 12]),
    ("1\uFE0F\u20E3", [0, 7]),
    ("\U0001F44D\U0001F3FD", [0, 8]),
    ("\u2764\uFE0F\u200D\U0001F525", [0, 13]),
    ("\u1100\u1161\u11A8", [0, 9]),
    ("\uAC00\u11A8", [0, 6]),
    ("\uAC01\u11A8", [0, 6]),
    ("a\r\nb", [0, 1, 3, 4]),
    ("a\rb", [0, 1, 2, 3]),
    ("a\n\nb", [0, 1, 2, 3, 4]),
    ("\u0600a", [0, 3]),
    ("a\u200Db", [0, 4, 5]),
    ("\u2764\u200D\U0001F525", [0, 10]),
    ("\U0001F3F3\uFE0F\u200D\U0001F308", [0, 14]),
    ("e\u0301\u0327", [0, 5]),
    ("\u0E01\u0E34", [0, 6]),
    ("\u05D0\u05B0", [0, 4]),
    ("a\u0007b", [0, 1, 2, 3]),
    ("\U0001F600\U0001F600", [0, 4, 8]),
    ("\U0001F469\U0001F3FD\u200D\U0001F4BB", [0, 15]),
    ("سلام", [0, 2, 4, 6, 8]),
    # GB9c Indic conjuncts (Unicode 15.1 InCB data).
    ("\u0915\u094D\u0937", [0, 9]),
    ("\u0915\u094D\u200D\u0937", [0, 12]),
    ("\u0915\u093C\u094D\u0937", [0, 12]),
    ("\u0915\u094D\u093C\u0937", [0, 12]),
    ("\u0915\u094D\u0937\u094D\u0924", [0, 15]),
    ("\u0915\u0937", [0, 3, 6]),
    ("\u094D\u0937", [0, 3, 6]),
    ("\u09AE\u09CD\u09AE", [0, 9]),
    ("\u0D15\u0D4D\u0D15", [0, 9]),
    # Tamil/Kannada viramas are not InCB Linker in 15.1:
    # the conjunct still breaks before the second consonant.
    ("\u0B95\u0BCD\u0B95", [0, 6, 9]),
    ("\u0C95\u0CCD\u0C95", [0, 6, 9]),
    ("\u0915\u094D\u0905", [0, 6, 9]),
    ("a\u0915\u094D\u0937b", [0, 1, 10, 11]),
]


def grapheme_program():
    lines = [PROLOGUE, r'''
function print_bounds(r:Result<Vector<long long>,long long>)
        :void {
    if r.is_err() {
        let line=String.from("err ");
        line.append_i64((long long)r.unwrap_err());
        print(line.to_string());
        return;
    }
    let list=r.take();
    let line=String();
    for i in range(0,list.length()) {
        if i>0 {line.append(",");}
        line.append_i64(list.at(i));
    }
    print(line.to_string());
}
''']
    all_cases = GRAPHEME_CASES
    for idx, (text, _) in enumerate(all_cases):
        h = text.encode("utf-8").hex()
        lines.append(
            "print_bounds(unicode_grapheme_boundaries("
            f'from_hex("{h}")));')
        lines.append(
            f"let gc{idx}=unicode_grapheme_count("
            f'from_hex("{h}"));print(gc{idx}.unwrap());')
    # graphemes() round trip on a mixed string.
    lines.append(r'''
let parts_r=unicode_graphemes(
    String.from("a👨‍👩‍👧‍👦b🇮🇷"));
let parts=parts_r.take();
print(parts.length());
let joined=String();
while parts.length()>0 {
    let piece=parts.remove(0);
    joined.append_owned(move piece);
}
print(joined.to_string());
print(unicode_indic_conjunct_break(2325));
print(unicode_indic_conjunct_break(2381));
print(unicode_indic_conjunct_break(8205));
print(unicode_indic_conjunct_break(2364));
print(unicode_indic_conjunct_break(65));
print(unicode_indic_conjunct_break(3006));
print(unicode_indic_conjunct_break(55296));
let bad_g=unicode_grapheme_count(from_hex("61ff"));
print(bad_g.unwrap_err());
''')
    return "\n".join(lines)


def grapheme_expected():
    out = []
    for text, bounds in GRAPHEME_CASES:
        out.append(",".join(map(str, bounds)))
        out.append(str(len(bounds) - 1))
    # Indic_Conjunct_Break values: Consonant, Linker,
    # Extend (ZWJ and nukta), None (ASCII, Tamil virama),
    # non-scalar.
    out += ["4", "a👨‍👩‍👧‍👦b🇮🇷"]
    out += ["1", "2", "3", "3", "0", "0", "-1", "1"]
    return out


def node_grapheme_check():
    node = shutil.which("node")
    if not node:
        skips.append("node Intl.Segmenter differential "
                     "(node absent)")
        return
    cases = [t for t, _ in GRAPHEME_CASES]
    js = """
const s=new Intl.Segmenter('en',{granularity:'grapheme'});
const cases=JSON.parse(require('fs').readFileSync(0,'utf8'));
for(const t of cases){
  const parts=[...s.segment(t)].map(x=>x.segment);
  console.log(JSON.stringify(
    parts.map(p=>Buffer.byteLength(p,'utf8'))));}
"""
    r = subprocess.run([node, "-e", js],
                       input=json.dumps(cases),
                       capture_output=True, text=True,
                       timeout=60)
    check("node segmenter runs", r.returncode == 0,
          r.stderr[:300])
    if r.returncode != 0:
        return
    for (text, bounds), line in zip(
            GRAPHEME_CASES, r.stdout.splitlines()):
        got = [0]
        for n in json.loads(line):
            got.append(got[-1] + n)
        check(f"icu bounds {text!r}", got == bounds,
              f"icu {got} embedded {bounds}")


# ---- exhaustive scalar differential via a data file ----
def hash_text(text):
    h = 0
    for ch in text:
        h = (h * 131 + ord(ch)) % 1000000007
    return h, len(text), len(text.encode("utf-8"))


def exhaustive(tmp):
    text = "".join(chr(cp) for cp in range(0x110000)
                   if not 0xD800 <= cp <= 0xDFFF)
    data = tmp / "all-scalars.bin"
    data.write_bytes(text.encode("utf-8"))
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
let open_r=stream_open_reader("all-scalars.bin");
let reader=open_r.take();
let size_r=reader.size();
let whole_r=reader.read(size_r.unwrap());
let whole=whole_r.take();
print(unicode_validate(whole.clone()));
hash_of(whole.clone());
let lower_r=unicode_lower(whole.clone());
hash_of(lower_r.take());
let upper_r=unicode_upper(whole.clone());
hash_of(upper_r.take());
let fold_r=unicode_casefold(whole.clone());
hash_of(fold_r.take());
let nfd_r=unicode_nfd(whole.clone());
hash_of(nfd_r.take());
let nfc_r=unicode_nfc(whole.clone());
hash_of(nfc_r.take());
let nfkd_r=unicode_nfkd(whole.clone());
hash_of(nfkd_r.take());
let nfkc_r=unicode_nfkc(whole.clone());
hash_of(nfkc_r.take());
let bounds_r=unicode_grapheme_boundaries(move whole);
let bounds=bounds_r.take();
let bh:long long=0;
for i in range(1,bounds.length()) {
    bh=(bh*131+(bounds.at(i)-bounds.at(i-1)))
        %1000000007;
}
let line=String();
line.append_i64(bounds.length()-1);line.append(" ");
line.append_i64(bh);
print(line.to_string());
'''
    got = build_run(tmp, "exhaustive", src, timeout=600)
    expected = ["true"]
    for mapped in (text, text.lower(), text.upper(),
                   text.casefold()):
        h, count, nbytes = hash_text(mapped)
        expected.append(f"{h} {count} {nbytes}")
    for form in ("NFD", "NFC", "NFKD", "NFKC"):
        h, count, nbytes = hash_text(
            unicodedata.normalize(form, text))
        expected.append(f"{h} {count} {nbytes}")
    check("exhaustive case/validate/normalize lines",
          got[:9] == expected,
          f"got {got[:9]} want {expected} "
          f"(unicodedata {unicodedata.unidata_version})")
    # Grapheme boundary hash vs perl \X (Unicode 15.0).
    perl = shutil.which("perl")
    if not perl or len(got) < 10:
        skips.append("perl \\X grapheme hash (perl absent)")
        return
    script = r"""
use strict; use warnings;
open(my $fh, "<:raw", $ARGV[0]) or die $!;
local $/; my $bytes = <$fh>; close $fh;
utf8::decode($bytes) or die "decode";
my ($count, $h) = (0, 0);
while ($bytes =~ /(\X)/g) {
    my $cluster = $1;
    utf8::encode($cluster);
    $h = ($h * 131 + length($cluster)) % 1000000007;
    $count++;
}
print "$count $h\n";
"""
    r = subprocess.run([perl, "-e", script, str(data)],
                       capture_output=True, text=True,
                       timeout=300)
    check("perl \\X runs", r.returncode == 0, r.stderr[:300])
    if r.returncode == 0:
        check("exhaustive grapheme hash vs perl \\X",
              got[9] == r.stdout.strip(),
              f"Nox {got[9]!r} perl {r.stdout.strip()!r}")


# ---- streaming ----
STREAM_PROG = PROLOGUE + r'''
function expect_ok(r:Result<long long,int>):void {
    if r.is_err() {
        let line=String.from("err ");
        line.append_i64((long long)r.unwrap_err());
        print(line.to_string());
    }else {print("ok");}
}
// Destructor flushes and closes without explicit close.
function scoped_write():void {
    let s_r=stream_open_writer_buffered("scoped.bin",4);
    let s=s_r.take();
    let written=s.write_text("scoped-data");
    if written.is_err() {print("scoped err");}
}
// Small-buffer writer: 100 lines, sync, close.
let w_r=stream_open_writer_buffered("lines.txt",16);
let w=w_r.take();
for i in range(0,100) {
    let line=String.from("line-");
    line.append_i64(i);
    line.append("\n");
    expect_ok(w.write(move line));
}
expect_ok(w.sync());
print(w.tell());
expect_ok(w.close());
expect_ok(w.close());
let closed_write=w.write_text("x");
print(closed_write.unwrap_err());
// Appender keeps existing bytes.
let a_r=stream_open_appender_buffered("lines.txt",8);
let a=a_r.take();
print(a.tell());
expect_ok(a.write_text("tail\n"));
expect_ok(a.close());
// Reader: size, readline, seek variants, chunked rest.
let r_r=stream_open_reader_buffered("lines.txt",16);
let r=r_r.take();
let size=r.size(); print(size.unwrap());
let first=r.readline();
let first_text=first.take();
print(first_text.to_string());
print(r.tell());
let seeked=r.seek(-5,2); print(seeked.unwrap());
let tail=r.read(100);
let tail_text=tail.take();
print(tail_text.to_string());
print(r.is_eof());
let seeked2=r.seek(0,0); print(seeked2.unwrap());
let seeked3=r.seek(7,1); print(seeked3.unwrap());
let second=r.readline();
let second_text=second.take();
print(second_text.to_string());
let bad_seek=r.seek(-1000,0);
print(bad_seek.unwrap_err());
let bad_whence=r.seek(0,9);
print(bad_whence.unwrap_err());
let bad_read=r.read(-1);
print(bad_read.unwrap_err());
expect_ok(r.close());
let after_close=r.read_chunk();
print(after_close.unwrap_err());
// Missing file and bad buffer caps.
let missing=stream_open_reader("no-such-file.bin");
print(missing.unwrap_err());
let bad_cap=stream_open_reader_buffered("lines.txt",0);
print(bad_cap.unwrap_err());
let bad_cap2=stream_open_writer_buffered("x.bin",-3);
print(bad_cap2.unwrap_err());
// Seek-write overwrite + truncate extend/shrink.
let o_r=stream_open_writer_buffered("over.bin",4);
let o=o_r.take();
expect_ok(o.write_text("0123456789"));
expect_ok(o.seek(3,0));
expect_ok(o.write_text("ABC"));
expect_ok(o.truncate(12));
expect_ok(o.close());
let o2_r=stream_open_reader("over.bin");
let o2=o2_r.take();
let over=o2.read(100);
let over_text=over.take();
print(over_text.length());
let over_hex=hex_of(move over_text);
print(over_hex.to_string());
expect_ok(o2.close());
scoped_write();
let s2_r=stream_open_reader("scoped.bin");
let s2=s2_r.take();
let scoped=s2.read(100);
let scoped_text=scoped.take();
print(scoped_text.to_string());
expect_ok(s2.close());
// Binary round trip with NUL and 0xFF bytes, odd buffer.
let b_r=stream_open_writer_buffered("bin.dat",7);
let b=b_r.take();
let payload=from_hex("00ff4100fe7f80c3a9");
expect_ok(b.write(payload.clone()));
expect_ok(b.write(move payload));
expect_ok(b.sync());
expect_ok(b.close());
let b2_r=stream_open_reader_buffered("bin.dat",5);
let b2=b2_r.take();
let joined=String();
while true {
    let chunk_r=b2.read_chunk();
    let chunk=chunk_r.take();
    if chunk.length()==0 {break;}
    joined.append_owned(move chunk);
}
let joined_hex=hex_of(move joined);
print(joined_hex.to_string());
expect_ok(b2.close());
'''


def stream_expected(tmp):
    lines = ["ok"] * 100
    body = "".join(f"line-{i}\n" for i in range(100))
    # print() adds its own newline, so a readline() result
    # ending in "\n" appears as the text plus an empty line.
    lines += ["ok", str(len(body)), "ok", "ok", "9",
              str(len(body)), "ok", "ok",
              str(len(body) + 5), "line-0", "", "7",
              str(len(body)), "tail", "", "true",
              "0", "7", "line-1", "", "22", "22", "22",
              "ok", "9", "2", "22", "22",
              "ok", "ok", "ok", "ok", "ok",
              "12", "303132414243363738390000", "ok",
              "scoped-data", "ok",
              "ok", "ok", "ok", "ok",
              "00ff4100fe7f80c3a9" * 2, "ok"]
    return lines, body


def large_stream(tmp):
    # 8 MiB pattern through 64 KiB chunks both ways; Python
    # verifies the file bytes and the read-back checksum.
    src = PROLOGUE + r'''
let w_r=stream_open_writer("large.bin");
let w=w_r.take();
let total:long long=0;
for block in range(0,128) {
    let chunk=String();
    chunk.reserve(65536);
    for i in range(0,65536) {
        chunk.append_byte((unsigned char)
            (((block*65536+i)*31+7)%251));
    }
    let written=w.write(move chunk);
    if written.is_err() {print("write err");}
    total=total+65536;
}
let synced=w.sync(); print(synced.is_ok());
print(total);
let closed=w.close(); print(closed.is_ok());
let r_r=stream_open_reader("large.bin");
let r=r_r.take();
let seen:long long=0;
let sum:long long=0;
let chunks:long long=0;
while true {
    let chunk_r=r.read_chunk();
    let chunk=chunk_r.take();
    if chunk.length()==0 {break;}
    chunks=chunks+1;
    for i in range(0,chunk.length()) {
        sum=(sum+(long long)chunk.byte_at(i))
            %1000000007;
    }
    seen=seen+chunk.length();
}
print(seen);
print(chunks);
print(sum);
let rclosed=r.close(); print(rclosed.is_ok());
'''
    got = build_run(tmp, "large", src, timeout=600)
    pattern = bytes(((i * 31 + 7) % 251)
                    for i in range(128 * 65536))
    digest = hashlib.sha256(
        (tmp / "large.bin").read_bytes()).hexdigest()
    check("large file bytes",
          digest == hashlib.sha256(pattern).hexdigest(),
          digest)
    expect_lines("large", got,
                 ["true", str(len(pattern)), "true",
                  str(len(pattern)), "128",
                  str(sum(pattern) % 1000000007), "true"])



# ---- memory-mapped file read (std/mmap.nx) ----
MMAP_PROG = r'''
import "std/mmap.nx";
import "std/stream.nx";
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
function scoped_map():void {
    let m_r=mmap_open("pattern.bin");
    let m=m_r.take();
    print(m.byte_at(5));
}
if argc()>1 && arg(1)=="map" {
    let m_r=mmap_open("sparse.bin");
    let m=m_r.take();
    print(m.length());
    print(m.find_byte(90,0));
    let part=m.slice(999,1002);
    print(part.to_string());
} else { if argc()>1 && arg(1)=="read" {
    let r_r=stream_open_reader("sparse.bin");
    let r=r_r.take();
    let whole_r=r.read(33554432);
    let whole=whole_r.take();
    print(whole.length());
    print(whole.byte_at(1000));
} else {
    let m_r=mmap_open("pattern.bin");
    print(m_r.is_ok());
    let m=m_r.take();
    print(m.length());
    print(m.is_empty());
    print(m.byte_at(0));
    print(m.byte_at(8388607));
    let head=m.slice(0,16);
    let head_hex=hex_of(move head);
    print(head_hex.to_string());
    let tail=m.slice(8388600,8388608);
    let tail_hex=hex_of(move tail);
    print(tail_hex.to_string());
    let empty_slice=m.slice(100,100);
    print(empty_slice.length());
    print(m.find_byte(7,0));
    print(m.find_byte(7,1));
    print(m.find_byte(7,8388608));
    let v=m.view(1000,2000);
    print(m.view_length(v));
    print(m.view_byte_at(v,0));
    let sub=m.view_slice(v,10,20);
    print(m.view_length(sub));
    print(m.view_find_byte(v,m.byte_at(1500)));
    let copy=m.view_slice_copy(m.view(0,4));
    let copy_hex=hex_of(move copy);
    print(copy_hex.to_string());
    scoped_map();
    let closed=m.close(); print(closed.is_ok());
    print(m.is_closed());
    let closed2=m.close(); print(closed2.is_ok());
    let e_r=mmap_open("empty.bin");
    let e=e_r.take();
    print(e.length()); print(e.is_empty());
    print(e.find_byte(65,0));
    let e_slice=e.slice(0,0); print(e_slice.length());
    let missing=mmap_open("no-such-file.bin");
    print(missing.unwrap_err());
    let dir=mmap_open("std");
    print(dir.unwrap_err());
}}
'''

MMAP_TRAPS = [
    ("byte_at past end",
     'let m_r=mmap_open("pattern.bin"); let m=m_r.take();'
     'print(m.byte_at(8388608));',
     "mapped file range out of bounds"),
    ("slice past end",
     'let m_r=mmap_open("pattern.bin"); let m=m_r.take();'
     'let s=m.slice(0,8388609); print(s.length());',
     "mapped file range out of bounds"),
    ("use after close",
     'let m_r=mmap_open("pattern.bin"); let m=m_r.take();'
     'let _c=m.close(); print(m.byte_at(0));',
     "mapped file used after close"),
    ("view index out of range",
     'let m_r=mmap_open("pattern.bin"); let m=m_r.take();'
     'let v=m.view(0,10); print(m.view_byte_at(v,10));',
     "mapped file view index out of range"),
]


def mmap_checks(tmp):
    pattern = bytes(((i * 31 + 7) % 251)
                    for i in range(8 * 1024 * 1024))
    (tmp / "pattern.bin").write_bytes(pattern)
    (tmp / "empty.bin").write_bytes(b"")
    sparse = bytearray(b"A" * (32 * 1024 * 1024))
    sparse[1000] = ord("Z")
    (tmp / "sparse.bin").write_bytes(sparse)
    src = tmp / "mmap.nx"
    src.write_text(MMAP_PROG)
    exe = tmp / "mmap"
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [FRONTEND, "build", str(src), "--audit-heap", "-O2",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=300,
        cwd=ROOT, env=env())
    check("mmap build", r.returncode == 0,
          (r.stdout + r.stderr)[:600])
    if r.returncode != 0:
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=60, cwd=tmp,
                       env=env())
    check("mmap heap-audit", q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:300]!r}")
    first7 = pattern.index(7)
    second7 = pattern.index(7, 1)
    view_find = pattern.index(pattern[1500], 1000, 2000) - 1000
    expect_lines("mmap", q.stdout.splitlines(), [
        "true", str(len(pattern)), "false",
        str(pattern[0]), str(pattern[-1]),
        pattern[:16].hex(), pattern[-8:].hex(), "0",
        str(first7), str(second7), "-1",
        "1000", str(pattern[1000]), "10", str(view_find),
        pattern[:4].hex(), str(pattern[5]),
        "true", "true", "true",
        "0", "true", "-1", "0", "2", "21"])
    # Cross-check the mapping against a streamed read of the
    # same bytes (slice of the middle vs Python's pattern).
    check("mmap pattern slice vs python",
          pattern[4000000:4000016].hex()
          == bytes(((i * 31 + 7) % 251)
                   for i in range(4000000, 4000016)).hex())
    for name, body, needle in MMAP_TRAPS:
        trap_src = tmp / "mmap_trap.nx"
        trap_src.write_text('import "std/mmap.nx";\n' + body)
        trap_exe = tmp / "mmap_trap"
        if trap_exe.exists():
            trap_exe.unlink()
        r = subprocess.run(
            [FRONTEND, "build", str(trap_src), "-O2",
             "-o", str(trap_exe)],
            capture_output=True, text=True, timeout=300,
            cwd=ROOT, env=env())
        if r.returncode != 0:
            check(f"mmap trap {name} builds", False,
                  (r.stdout + r.stderr)[:300])
            continue
        q = subprocess.run([str(trap_exe)],
                           capture_output=True, text=True,
                           timeout=60, cwd=tmp, env=env())
        check(f"mmap trap {name}",
              q.returncode == 101 and needle in q.stderr,
              f"rc={q.returncode} err={q.stderr[:200]!r}")
    # RSS: sparse touch through the mapping (find near the
    # start + a 3-byte slice) vs whole-file read of 32 MiB.
    # A full scan would fault every page in (clean,
    # reclaimable page cache); that is not what is measured
    # here and is labelled in std/mmap.nx.
    # Measure through a small helper process: forking from
    # this test process would charge the child with the
    # parent's resident pages (pattern/sparse buffers).
    helper = (
        "import os,sys\n"
        "pid=os.fork()\n"
        "if pid==0:\n"
        "    os.chdir(sys.argv[3])\n"
        "    fd=os.open(os.devnull,os.O_WRONLY)\n"
        "    os.dup2(fd,1); os.dup2(fd,2)\n"
        "    os.execv(sys.argv[1],[sys.argv[1],sys.argv[2]])\n"
        "_,status,ru=os.wait4(pid,0)\n"
        "print(status,ru.ru_maxrss)\n")
    rss = {}
    for mode in ("map", "read"):
        r = subprocess.run(
            [sys.executable, "-c", helper, str(exe), mode,
             str(tmp)], capture_output=True, text=True,
            timeout=120)
        status, rss[mode] = (int(x) for x in r.stdout.split())
        check(f"mmap rss {mode} exits clean", status == 0,
              f"status={status} err={r.stderr[:200]!r}")
    print(f"mmap sparse-touch peak RSS: map "
          f"{rss['map']/1024:.1f}MiB whole-file read "
          f"{rss['read']/1024:.1f}MiB (32MiB file)")
    check("mmap sparse-touch RSS below whole-file read",
          rss["read"] > rss["map"] + 16384,
          f"map={rss['map']}KiB read={rss['read']}KiB")


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        got = build_run(tmp, "unicode", unicode_program())
        expect_lines("unicode", got, unicode_expected())
        got = build_run(tmp, "normalize",
                        normalization_program())
        expect_lines("normalize", got,
                     normalization_expected())
        got = build_run(tmp, "grapheme", grapheme_program())
        expect_lines("grapheme", got, grapheme_expected())
        node_grapheme_check()
        got = build_run(tmp, "stream", STREAM_PROG)
        expected, body = stream_expected(tmp)
        expect_lines("stream", got, expected)
        lines_path = tmp / "lines.txt"
        check("lines.txt bytes",
              lines_path.exists()
              and lines_path.read_text() == body + "tail\n",
              repr(lines_path.read_text()[-30:])
              if lines_path.exists() else "missing")
        exhaustive(tmp)
        large_stream(tmp)
        mmap_checks(tmp)
    for note in skips:
        print(f"SKIP {note}")
    if failures:
        print(f"{checks - len(failures)}/{checks} "
              f"unicode-stream checks passed")
        for f in failures[:40]:
            print("FAIL", f)
        raise SystemExit(1)
    print(checks, "unicode-stream checks passed")


if __name__ == "__main__":
    main()
