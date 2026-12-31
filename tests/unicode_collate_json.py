#!/usr/bin/env python3
"""GB9c conformance, DUCET collation and JSON UTF-8
strictness (0.122 remaining queue).

Split from tests/unicode_stream.py for the 1,200-line
file cap; reuses its build/check harness. Oracles:
  * Grapheme clusters: the full UCD 15.1
    GraphemeBreakTest.txt conformance file when present
    locally (skipped, labelled, when absent).
  * Collation (std/unicode_collate.nx): curated ordering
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
Programs run with --audit-heap and must report zero live
blocks. Local only; no network.
"""
import json
import os
import random
import shutil
import tempfile
import unicodedata
from pathlib import Path

import unicode_stream as us
from unicode_stream import (PROLOGUE, ROOT, build_run, check,
                            expect_lines, skips)


# ---- grapheme conformance file (UCD 15.1) ----
def grapheme_conformance(tmp):
    candidates = []
    env_dir = os.environ.get("UNICODE_DATA_DIR")
    if env_dir:
        candidates.append(Path(env_dir) / "auxiliary"
                          / "GraphemeBreakTest.txt")
    candidates.append(Path("/usr/share/unicode/auxiliary"
                           "/GraphemeBreakTest.txt"))
    path = next((c for c in candidates if c.is_file()), None)
    if path is None:
        skips.append("GraphemeBreakTest conformance "
                     "(UCD data file absent)")
        return
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        body = line.split("#")[0].strip()
        if not body:
            continue
        cps, bounds = [], [0]
        for tok in body.split():
            if tok == "÷":
                if cps:
                    bounds.append(
                        len("".join(map(chr, cps))
                            .encode("utf-8")))
            elif tok != "×":
                cps.append(int(tok, 16))
        cases.append(("".join(map(chr, cps)).encode("utf-8"),
                      bounds))
    blob = bytearray()
    for raw, bounds in cases:
        blob += len(raw).to_bytes(2, "big") + raw
        blob += len(bounds).to_bytes(2, "big")
        for bound in bounds:
            blob += bound.to_bytes(2, "big")
    (tmp / "grapheme-test.bin").write_bytes(bytes(blob))
    src = PROLOGUE + r'''
let open_r=stream_open_reader("grapheme-test.bin");
let reader=open_r.take();
let size_r=reader.size();
let whole_r=reader.read(size_r.unwrap());
let data=whole_r.take();
let pos:long long=0;
let total:long long=0;
let passed:long long=0;
let first_fail:long long=-1;
while pos<data.length() {
    let nbytes=(long long)data.byte_at(pos)*256
        +(long long)data.byte_at(pos+1);
    pos=pos+2;
    let text=data.substring(pos,pos+nbytes);
    pos=pos+nbytes;
    let nbounds=(long long)data.byte_at(pos)*256
        +(long long)data.byte_at(pos+1);
    pos=pos+2;
    let expected=Vector<long long>();
    for i in range(0,nbounds) {
        expected.push((long long)data.byte_at(pos)*256
            +(long long)data.byte_at(pos+1));
        pos=pos+2;
    }
    let bounds_r=unicode_grapheme_boundaries(move text);
    let ok=false;
    if bounds_r.is_ok() {
        let bounds=bounds_r.take();
        ok=bounds.length()==expected.length();
        if ok {
            for i in range(0,expected.length()) {
                if bounds.at(i)!=expected.at(i) {ok=false;}
            }
        }
    }
    if ok {passed=passed+1;}
    else {if first_fail<0 {first_fail=total;}}
    total=total+1;
}
print(passed);
print(total);
print(first_fail);
'''
    got = build_run(tmp, "grapheme_conformance", src)
    expect_lines("grapheme-conformance", got,
                 [str(len(cases)), str(len(cases)), "-1"])


# ---- collation (DUCET root, UTS #10 shifted) ----
COLLATE_PAIRS = [
    ("resume", "résumé", -1),
    ("résumé", "resumé", 1),
    ("a", "A", -1),
    ("aa", "a-b", -1),
    ("a-b", "ab", -1),
    ("a b", "ab", -1),
    ("ß", "ss", 1),
    ("æ", "ae", 1),
    ("l·l", "ll", 1),
    ("ا", "ب", -1),
    ("تهران", "مشهد", -1),
    ("一", "二", -1),
    ("가", "나", -1),
    # Equal keys; codepoint tiebreak decides (documented).
    ("é", "e\u0301", 1),
    ("", "a", -1),
    ("Z", "a", 1),
    ("apple", "Banana", -1),
    ("Ω", "ω", 1),
    ("ﬀ", "ff", 1),
    ("a", "a", 0),
    # Canonically equivalent to the discontiguous case:
    # equal keys, codepoint tiebreak (0438 < 0439).
    ("\u0438\u0327\u0306", "\u0439\u0327", -1),
    ("\u0438\u0327\u0306", "\u0439", 1),
]
COLLATE_STRINGS = [
    "", "a", "A", "resume", "résumé", "Resume", "a-b", "ab",
    "aa", "a b", "ß", "ss", "æon", "l·l", "سلام دنیا",
    "تهران", "مشهد", "一二三", "中文", "한국어", "가나다",
    "Ωμέγα", "Русский", "ﬀ ﬁ", "e\u0301", "é",
    "\u0915\u094D\u0937", "\u0E01\u0E34\u0E48",
    "\u05D0\u05B0\u05BC", "a\u0301\u0327", "a\u0327\u0301",
    # Discontiguous contraction: i + cedilla (ccc 202) +
    # breve (ccc 230); the breve extends i into the
    # Cyrillic short-i contraction across the cedilla.
    "\u0438\u0327\u0306", "\u0438\u0306", "\u0439",
    "\u0439\u0327",
    # Three-codepoint DUCET contractions.
    "\u0FB2\u0F71\u0F80", "\u0CC6\u0CC2\u0CD5",
    "\u0DD9\u0DCF\u0DCA",
    "hello world", "Hello, World!", "123", "a1", "a02",
    "\U0001F600", "a\U0001F600b", "\u00A0", " ",
    "\u17000", "\u18B00", "\u1B170", "\uE000", "\u0378",
    "\U0010FFFF",
]


def collate_reference_key(entries, text):
    """Independent UTS #10 main-algorithm implementation
    (shifted variable weighting) over parsed allkeys data,
    producing the same key format as std/unicode_collate.nx.
    Implicit-weight ranges mirror the .nx module."""
    implicit_ranges = [
        (0x4E00, 0x9FFF, 0xFB40), (0x3400, 0x4DBF, 0xFB80),
        (0x20000, 0x323AF, 0xFB84),
        (0x17000, 0x18AFF, 0xFB00),
        (0x18D00, 0x18D8F, 0xFB00),
        (0x1B170, 0x1B2FF, 0xFB01),
        (0x18B00, 0x18CFF, 0xFB02),
    ]

    def implicit(cp):
        base, start = 0xFBC0, 0
        for lo, hi, bs in implicit_ranges:
            if lo <= cp <= hi:
                base, start = bs, lo
                break
        return [(False, base + ((cp - start) >> 15), 0x20, 2),
                (False, 0x8000 | (cp & 0x7FFF), 0, 0)]

    cps = [ord(c) for c in unicodedata.normalize("NFD", text)]
    ces = []
    i = 0
    while i < len(cps):
        matched, found = 1, None
        if i + 2 < len(cps) and tuple(cps[i:i + 3]) in entries:
            matched, found = 3, entries[tuple(cps[i:i + 3])]
        elif i + 1 < len(cps) \
                and tuple(cps[i:i + 2]) in entries:
            matched, found = 2, entries[tuple(cps[i:i + 2])]
        elif (cps[i],) in entries:
            found = entries[(cps[i],)]
        else:
            found = implicit(cps[i])
        # Discontiguous extension: track the matched tuple
        # explicitly, continue the scan after a consumed
        # candidate, and advance only over the contiguous
        # prefix (intervening marks are processed next,
        # never dropped) -- mirroring the .nx algorithm.
        advance = matched
        matched_cps = tuple(cps[i:i + matched])
        scan, max_skip = i + matched, 0
        while matched < 3:
            extended, j = False, scan
            while j < len(cps) and unicodedata.combining(
                    chr(cps[j])) != 0:
                cc = unicodedata.combining(chr(cps[j]))
                if max_skip < cc:
                    key = matched_cps + (cps[j],)
                    if key in entries:
                        found = entries[key]
                        matched_cps = key
                        del cps[j]
                        matched += 1
                        scan = j
                        extended = True
                        break
                max_skip = max(max_skip, cc)
                j += 1
            if not extended:
                break
        ces.extend(found)
        i += advance
    levels = [[], [], [], []]
    shifted = False
    for variable, primary, secondary, tertiary in ces:
        if variable:
            levels[3].append(primary)
            shifted = True
            continue
        if primary == 0 and shifted:
            continue
        if primary != 0:
            shifted = False
            levels[0].append(primary)
        if secondary:
            levels[1].append(secondary)
        if tertiary:
            levels[2].append(tertiary)
        levels[3].append(0xFFFF)
    out = b""
    for index, level in enumerate(levels):
        if index:
            out += b"\x00\x00"
        for weight in level:
            out += weight.to_bytes(2, "big")
    return out


def collate_checks(tmp):
    import re as _re
    strings = list(COLLATE_STRINGS)
    rng = random.Random(20261224)
    pools = [
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "àáâäèéêëìíîïòóôöùúûüÿçñßæøå",
        "\u0300\u0301\u0302\u0308\u0327\u0323",
        "ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی",
        "\u0915\u0916\u0917\u0937\u0924\u094D\u093C\u093F",
        "\u0E01\u0E02\u0E34\u0E48\u0E32",
        "\u05D0\u05D1\u05D2\u05B0\u05BC",
        "一二三中文日本語漢字",
        "가나다라마바사",
        "0123456789 -'.,",
        "l·æﬀ",
    ]
    for _ in range(160):
        pool = rng.choice(pools)
        strings.append("".join(
            rng.choice(pool)
            for _ in range(rng.randint(0, 12))))
    prologue = PROLOGUE.replace(
        'import "std/unicode.nx";',
        'import "std/unicode.nx";\n'
        'import "std/unicode_collate.nx";', 1)
    lines = [prologue, "let collator=UnicodeCollator();"]
    for text in strings:
        h = text.encode("utf-8").hex()
        lines.append(
            "print_hex(collator.collation_key("
            f'from_hex("{h}")));')
    for idx, (a, b, _sign) in enumerate(COLLATE_PAIRS):
        ha = a.encode("utf-8").hex()
        hb = b.encode("utf-8").hex()
        lines.append(
            f"let cmp_r{idx}=collator.compare("
            f"from_hex(\"{ha}\"),from_hex(\"{hb}\"));"
            f"print(cmp_r{idx}.unwrap());")
    lines.append(r'''
let bad_key=unicode_collation_key(from_hex("61ff"));
print(bad_key.unwrap_err());
let bad_cmp=unicode_collate_compare(String.from("a"),
    from_hex("ff"));
print(bad_cmp.unwrap_err());
let free_cmp=unicode_collate_compare_text("b","a");
print(free_cmp.unwrap());
''')
    got = build_run(tmp, "collate", "\n".join(lines))
    # Curated pair signs are always checked.
    pair_lines = got[len(strings):len(strings)
                     + len(COLLATE_PAIRS)]
    for (a, b, sign), line in zip(COLLATE_PAIRS, pair_lines):
        check(f"collate pair {a!r} vs {b!r}",
              line == str(sign), f"got {line} want {sign}")
    expect_lines("collate errors", got[len(strings)
                                       + len(COLLATE_PAIRS):],
                 ["1", "0", "1"])
    # Sort-key differential vs the reference implementation.
    candidates = []
    env_dir = os.environ.get("UNICODE_DATA_DIR")
    if env_dir:
        candidates.append(Path(env_dir) / "allkeys.txt")
    candidates.append(Path("/usr/share/unicode/allkeys.txt"))
    path = next((c for c in candidates if c.is_file()), None)
    if path is None:
        skips.append("collation key differential "
                     "(allkeys.txt absent)")
        return
    entries = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        body = line.split("#")[0].strip()
        if not body or body.startswith("@"):
            continue
        left, right = body.split(";")
        cps = tuple(int(x, 16) for x in left.split())
        entries[cps] = [
            (m[0] == "*", int(m[1], 16), int(m[2], 16),
             int(m[3], 16))
            for m in _re.findall(
                r"\[([.*])(\w+)\.(\w+)\.(\w+)\]", right)]
    for text, line in zip(strings, got):
        want = collate_reference_key(entries, text).hex()
        check(f"collation key {text!r}", line == want,
              f"got {line} want {want}")


# ---- JSON UTF-8 / surrogate / control strictness ----
JSON_PROLOGUE = r'''
import "std/nx/json.nx";
import "std/encoding_json.nx";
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
function from_hex(text:string):String {
    let out=String();
    let n=(long long)len(text);
    for i in range(0,n/2) {
        let hi=(long long)text[i*2]-48;
        if hi>9 {hi=hi-39;}
        let lo=(long long)text[i*2+1]-48;
        if lo>9 {lo=lo-39;}
        out.append_byte((unsigned char)(hi*16+lo));
    }
    return move out;
}
function report_json(r:Result<PyJsonValue,long long>):void {
    if r.is_err() {
        let line=String.from("err ");
        line.append_i64(r.unwrap_err());
        print(line.to_string());
        return;
    }
    let value=r.take();
    let dumped=json_dumps(move value);
    let hex=hex_of(move dumped);
    let line=String.from("ok ");
    line.append_owned(move hex);
    print(line.to_string());
}
function report_json_err(r:Result<PyJsonValue,long long>)
        :void {
    if r.is_err() {print("err");}
    else {print("ok");}
}
'''

# (input bytes, expected report_json line) -- err is the
# byte offset + 1 of the first invalid UTF-8 sequence.
JSON_UTF8_CASES = [
    (b'"\xff"', "err 2"),
    (b'"a\xc3"', "err 3"),
    (b'"\xc0\xaf"', "err 2"),
    (b'"\xed\xa0\x80"', "err 2"),
    (b'"\xf4\x90\x80\x80"', "err 2"),
    (b'"\x80"', "err 2"),
    (b'{"\xff": 1}', "err 3"),
    (b'["ok", "\xe2\x82"]', "err 9"),
    (b'"a\\n\xff"', "err 5"),
    (b'"\xff\\n"', "err 2"),
    (b'{}\xff', "err 3"),
    (b'\xff{}', "err 1"),
]
# (input bytes, expected report_json_err line)
JSON_ESCAPE_CASES = [
    (b'"\\ud83d\\ude00"', "ok"),   # valid surrogate pair
    (b'"\\ud83d"', "err"),         # lone high surrogate
    (b'"\\ud83dx"', "err"),
    (b'"\\ud83d\\u0041"', "err"),  # high + non-low escape
    (b'"\\ud83d\\ud83d"', "err"),
    (b'"\\ude00"', "err"),         # lone low surrogate
    (b'{"\\ud83d": 1}', "err"),    # lone surrogate in key
    (b'"a\x01b"', "err"),          # unescaped control
    (b'"a\nb"', "err"),            # raw newline in string
    (b'"a\tb"', "err"),            # raw tab in string
    (b'"\\u0000"', "ok"),          # escaped control
    (b'"\x7f"', "ok"),             # DEL is allowed raw
]


def json_checks(tmp):
    lines = [JSON_PROLOGUE]
    expected = []
    for raw, want in JSON_UTF8_CASES:
        lines.append(
            f'report_json(json_loads_owned('
            f'from_hex("{raw.hex()}")));')
        expected.append(want)
    for raw, want in JSON_ESCAPE_CASES:
        lines.append(
            f'report_json_err(json_loads_owned('
            f'from_hex("{raw.hex()}")));')
        expected.append(want)
    # Valid raw UTF-8 (incl. Persian) and surrogate pairs
    # decode and re-dump ensure-ascii like Python.
    valid_docs = [
        '{"a": "سلام", "b": [1, "😀"]}',
        '"\\ud83d\\ude00"',
        '"é"',
        '"e\\u0301"',
        '{"کلید": "\\ud83d\\ude00"}',
        '"a\\n😀b"',
    ]
    for doc in valid_docs:
        raw = doc.encode("utf-8")
        lines.append(
            f'report_json(json_loads_owned('
            f'from_hex("{raw.hex()}")));')
        dumped = json.dumps(json.loads(doc))
        expected.append("ok " + dumped.encode().hex())
    lines.append(r'''
print(json_valid_owned(from_hex("22ff22")));
print(json_valid_owned(from_hex("22736c616d22")));
let compact_bad=json_compact("{}");
print(compact_bad.is_ok());
let decoder=JsonDecoder();
decoder.feed(from_hex("22ff22"));
decoder.finish();
let decoded=decoder.decode();
print(decoded.is_err());
let decoder2=JsonDecoder();
decoder2.feed_text("{\"a\": \"\\ud83d");
decoder2.feed_text("\\ude00\"}");
decoder2.finish();
let decoded2=decoder2.decode();
print(decoded2.is_ok());
let marshal_bad=json_marshal(
    PyJsonValue.from_string(from_hex("61ff62")));
let marshal_text=marshal_bad.take();
let marshal_hex=hex_of(move marshal_text);
print(marshal_hex.to_string());
''')
    expected += ["false", "true", "true", "true", "true",
                 # Go-style marshal: invalid byte -> \ufffd.
                 b'"a\\ufffdb"'.hex()]
    got = build_run(tmp, "json_utf8", "\n".join(lines))
    expect_lines("json-utf8", got, expected)


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        grapheme_conformance(tmp)
        collate_checks(tmp)
        json_checks(tmp)
    for note in skips:
        print(f"SKIP {note}")
    if us.failures:
        print(f"{us.checks - len(us.failures)}/{us.checks} "
              f"unicode-collate-json checks passed")
        for failure in us.failures[:40]:
            print("FAIL", failure)
        raise SystemExit(1)
    print(us.checks, "unicode-collate-json checks passed")


if __name__ == "__main__":
    main()
