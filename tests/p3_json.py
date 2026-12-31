#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P3 JSON throughput tranche (0.122).

Covers the optimized paths in std/nx/json.nx and
std/encoding_json.nx with semantics locked to the previous
implementation:

  * large-object key index (objects over 32 keys): put/get,
    duplicate-key last-wins with position preserved, index
    build/grow boundaries, clone independence;
  * inline integer accumulation: i64 extremes exact,
    beyond-i64 integers still become double, malformed
    numbers keep their error offsets;
  * single-pass escaped-string decoding with bulk clean
    runs: escapes at run-length boundaries, strict UTF-8
    validation with byte offsets, lone/invalid surrogate
    and unescaped-control rejection (all unchanged);
  * canonical child text / dumps / Go marshal / compact /
    indent / streaming decoder output byte-identical.

Oracles: CPython json for valid documents (dumps,
dumps_utf8, dumps_indent, seeded random round-trips) and
curated exact error offsets (err = byte index + 1) for
invalid input. Programs run with --audit-heap and must
report zero live blocks. Local only; no network.
"""
import json
import random
import shutil
import subprocess
import tempfile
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
        print(f"FAIL {name}: {detail}")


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
        cwd=ROOT)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:600])
    if r.returncode != 0:
        return []
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout, cwd=tmp)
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
        check(f"{name}[{i}]", g == w,
              f"got {g[:160]!r} want {w[:160]!r}")


PROLOGUE = r'''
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
function report(r:Result<PyJsonValue,long long>):void {
    if r.is_err() {
        let line=String.from("err ");
        line.append_i64(r.unwrap_err());
        print(line.to_string());
        return;
    }
    let value=r.take();
    let line=String.from("ok ");
    let dumped=json_dumps(value.clone());
    line.append_owned(hex_of(move dumped));
    line.append(" ");
    let utf8=json_dumps_utf8(value.clone());
    line.append_owned(hex_of(move utf8));
    line.append(" ");
    let indented=json_dumps_indent(value.clone(),2);
    line.append_owned(hex_of(move indented));
    print(line.to_string());
}
'''


def differential_checks(tmp):
    docs = [
        'null', 'true', 'false', '0', '-0', '42', '-17',
        '9223372036854775807', '-9223372036854775808',
        '2.0', '-0.0', '0.1', '3.141592653589793', '1e20',
        '1.5e-7', '123456789.123456789', '1E2', '0.5e+2',
        '""', '"hello"', '"a\\nb\\tc\\"d\\\\e\\/f\\bg\\fh\\ri"',
        '"\\u0000\\u001f"', '"é"', '"e\\u0301"',
        '"\\ud83d\\ude00"', '"😀 raw"', '"سلام"',
        # Clean runs straddling the bulk-copy threshold,
        # escapes at the start/end, escape-dense strings.
        '"' + 'a' * 15 + '\\n' + 'b' * 16 + '\\n'
        + 'c' * 17 + '"',
        '"\\n' + 'x' * 40 + '"',
        '"' + 'y' * 40 + '\\u00e9"',
        '"' + '\\n' * 20 + '"',
        '"' + 'abcdefghij' * 10 + '\\ud83d\\ude00'
        + 'klmnopqrst' * 10 + '"',
        '[]', '{}', '[[]]', '{"a":{}}',
        '[1, 2.5, true, null, "x", [[]], {"k": "v"}]',
        '{"name": "Nox", "tags": [1, 2, 3], "nested": '
        '{"deep": [true, {"deeper": null}]}}',
        '{"a": 1, "a": 2}',          # duplicate: last wins
        '{"\\u0061": 1, "a": 2}',    # same key via escape
        '{"": "empty key", "é": "unicode key", '
        '"\\ud83d\\ude00": "emoji key"}',
        '  {  "a"  :  [ 1 ,\t2 ] }  ',
        '[' * 100 + '42' + ']' * 100,
        '{"long": "' + 'z' * 500 + '", "n": ['
        + ','.join(str(i) for i in range(200)) + ']}',
    ]
    lines = [PROLOGUE]
    expected = []
    for doc in docs:
        raw = doc.encode('utf-8')
        lines.append(
            f'report(json_loads_owned(from_hex("{raw.hex()}")));')
        value = json.loads(doc)
        expected.append(
            'ok '
            + json.dumps(value).encode().hex() + ' '
            + json.dumps(value, ensure_ascii=False)
                  .encode('utf-8').hex() + ' '
            + json.dumps(value, indent=2).encode().hex())
    # DEL is dumped raw even with ensure_ascii, where
    # Python emits \\u007f (pre-existing divergence).
    lines.append(
        'report(json_loads_owned(from_hex("227f22")));')
    expected.append('ok 227f22 227f22 227f22')
    # Beyond-i64 integers become double (documented
    # divergence from Python's arbitrary precision).
    for doc, want in [
            ('9223372036854775808', '9.223372036854776e+18'),
            ('-9223372036854775809', '-9.223372036854776e+18'),
            ('123456789012345678901234567890',
             '1.2345678901234568e+29')]:
        raw = doc.encode()
        lines.append(
            f'report(json_loads_owned(from_hex("{raw.hex()}")));')
        expected.append(
            'ok ' + want.encode().hex() + ' '
            + want.encode().hex() + ' ' + want.encode().hex())
    got = build_run(tmp, 'p3_differential', '\n'.join(lines))
    expect_lines('differential', got, expected)


def error_checks(tmp):
    # (input bytes, expected err = byte index + 1)
    cases = [
        (b'', 1), (b'   ', 4), (b'{}x', 3), (b'{}\xff', 3),
        (b'\xff{}', 1), (b'+1', 1), (b'.5', 1), (b'-', 2),
        (b'-x', 2), (b'01', 2), (b'1.', 3), (b'1e', 3),
        (b'1e+', 4), (b'1.x', 3), (b'[1,]', 4), (b'[1 2]', 4),
        (b'{"a"}', 5), (b'{"a":}', 6), (b'{"a":1,}', 8),
        (b'{a:1}', 2), (b'tru', 1), (b'truex', 5),
        (b'nul', 1), (b'falsx', 5), (b'[', 2), (b'{', 2),
        (b'"abc', 5), (b'"a\\', 4), (b'"\\x"', 3),
        (b'"\\u12G4"', 6), (b'"\\u123"', 7),
        # Strict UTF-8: invalid lead, overlong, encoded
        # surrogate, above U+10FFFF, stray continuation,
        # truncated at the closing quote / end of input,
        # in a key, and after an escape.
        (b'"\xff"', 2), (b'"a\xc3"', 3), (b'"\xc0\xaf"', 2),
        (b'"\xed\xa0\x80"', 2), (b'"\xf4\x90\x80\x80"', 2),
        (b'"\x80"', 2), (b'{"\xff": 1}', 3),
        (b'["ok", "\xe2\x82"]', 9), (b'"a\\n\xff"', 5),
        (b'"\xff\\n"', 2), (b'"abc\xe2\x82', 5),
        (b'"' + b'a' * 40 + b'\xff"', 42),
        (b'"\\n' + b'a' * 40 + b'\xc3\x28"', 44),
        # Lone / invalid surrogate escapes.
        (b'"\\ud83d"', 8), (b'"\\ud83dx"', 8),
        (b'"\\ud83d\\u0041"', 10), (b'"\\ud83d\\ud83d"', 10),
        (b'"\\ude00"', 4), (b'{"\\ud83d": 1}', 9),
        (b'"a\\ud83d"', 9),
        # Unescaped control characters, incl. after a
        # long clean run and after an escape.
        (b'"a\x01b"', 3), (b'"a\nb"', 3), (b'"a\tb"', 3),
        (b'"' + b'a' * 40 + b'\x01"', 42),
        (b'"\\n\x01"', 4),
        # Nesting past the 512 depth limit.
        (b'[' * 600 + b']' * 600, 514),
    ]
    lines = [PROLOGUE]
    expected = []
    for raw, err in cases:
        lines.append(
            f'report(json_loads_owned(from_hex("{raw.hex()}")));')
        expected.append(f'err {err}')
    got = build_run(tmp, 'p3_errors', '\n'.join(lines))
    expect_lines('errors', got, expected)


def large_object_checks(tmp):
    # Index build (33 keys) and grow (90, 129, ...) boundaries
    # plus a 5000-key parse: every key must resolve, misses
    # must miss, duplicate puts keep first position with the
    # last value, and a clone's index is independent.
    prog = PROLOGUE + r'''
function check_object(n:long long):long long {
    let obj=json_object();
    for i in range(0,n) {
        let key=String.from("key");
        key.append_i64(i);
        obj.put(move key,json_int(i*3));
    }
    let ok:long long=0;
    for i in range(0,n) {
        let key=String.from("key");
        key.append_i64(i);
        let found=obj.get(key.to_string());
        if found.is_some() {
            let value=found.take();
            if value.int_value==i*3 {ok=ok+1;}
        }
    }
    let miss=obj.get("key-absent");
    if miss.is_none() {ok=ok+1;}
    // Overwrite first, middle and last; length unchanged.
    obj.put(String.from("key0"),json_int(-1));
    let mid=String.from("key");
    mid.append_i64(n/2);
    obj.put(mid.clone(),json_int(-2));
    let last=String.from("key");
    last.append_i64(n-1);
    obj.put(last.clone(),json_int(-3));
    if obj.length()==n {ok=ok+1;}
    let first=obj.key_at(0);
    if first.is_some() {
        let name=first.take();
        if name.equals_text("key0") {ok=ok+1;}
    }
    let head=obj.value_at(0);
    if head.is_some() {
        let value=head.take();
        if value.int_value==-1 {ok=ok+1;}
    }
    let tail=obj.value_at(n-1);
    if tail.is_some() {
        let value=tail.take();
        if value.int_value==-3 {ok=ok+1;}
    }
    // Clone independence, index included.
    let copy=obj.clone();
    copy.put(String.from("key0"),json_int(777));
    copy.put(String.from("brand-new"),json_int(1));
    let orig=obj.get("key0");
    if orig.is_some() {
        let value=orig.take();
        if value.int_value==-1 {ok=ok+1;}
    }
    let absent=obj.get("brand-new");
    if absent.is_none() {ok=ok+1;}
    if copy.length()==n+1 {ok=ok+1;}
    return ok;
}
print(1,check_object(1));
print(31,check_object(31));
print(32,check_object(32));
print(33,check_object(33));
print(89,check_object(89));
print(90,check_object(90));
print(91,check_object(91));
print(128,check_object(128));
print(129,check_object(129));
print(200,check_object(200));
print(1000,check_object(1000));
// Parsed 5000-key object with a late duplicate of an
// early key (also spelled via a \u escape).
let doc=String();
doc.append("{");
for i in range(0,5000) {
    if i>0 {doc.append(",");}
    doc.append("\"k");
    doc.append_i64(i);
    doc.append("\":");
    doc.append_i64(i);
}
doc.append(",\"\\u006b0\":-9}");
let parsed=json_loads_owned(move doc);
let value=parsed.take();
print(value.length());
let k0=value.get("k0");
let k0v=k0.take();
print(k0v.int_value);
let k4999=value.get("k4999");
let k4999v=k4999.take();
print(k4999v.int_value);
let absent=value.get("k5000");
print(absent.is_none());
let first_key=value.key_at(0);
let first_name=first_key.take();
print(first_name.to_string());
let dumped=json_dumps(value.clone());
print(dumped.length());
let reparsed=json_loads_owned(move dumped);
let again=reparsed.take();
print(again.length());
'''
    got = build_run(tmp, 'p3_large_object', prog)
    # n get hits + miss/length/key_at/head/tail/clone
    # checks (8); n=1 collapses the three overwrites onto
    # one key, so head/clone-value checks see -3.
    expected = ['1 7'] + [f'{n} {n + 8}' for n in
                          (31, 32, 33, 89, 90, 91, 128, 129,
                           200, 1000)]
    # Dumps length: canonical {"k0": -9, "k1": 1, ...} --
    # computed independently in Python.
    obj = {f'k{i}': i for i in range(5000)}
    obj['k0'] = -9
    expected += ['5000', '-9', '4999', 'true', 'k0',
                 str(len(json.dumps(obj))), '5000']
    expect_lines('large-object', got, expected)


def encoding_checks(tmp):
    prog = PROLOGUE + r'''
let doc=json_loads("{\"a\": \"<b>&\", \"n\": 2.0, \"u\": \"é\\u2028\", \"arr\": [1, \"x\"]}");
let value=doc.take();
let m=json_marshal(value.clone());
let mt=m.take();
let mth=hex_of(move mt);
print(mth.to_string());
let m2=json_marshal_noescape(value.clone());
let m2t=m2.take();
let m2th=hex_of(move m2t);
print(m2th.to_string());
let mi=json_marshal_indent(value.clone(),"","  ");
let mit=mi.take();
let mith=hex_of(move mit);
print(mith.to_string());
// Long clean runs through the Go escaper, HTML on/off.
let long_text=String();
long_text.append_repeat("abcdefghij",10);
long_text.append("<tag>&");
long_text.append_repeat("klmnopqrst",10);
let esc=json_escape_string(long_text.clone(),true);
let esch=hex_of(move esc);
print(esch.to_string());
let esc2=json_escape_string(move long_text,false);
let esc2h=hex_of(move esc2);
print(esc2h.to_string());
// Invalid UTF-8 in a built string -> U+FFFD (Go), and a
// raw control byte -> \u00XX.
let raw=json_escape_string(from_hex("61ff620163"),true);
let rawh=hex_of(move raw);
print(rawh.to_string());
// Compact/Indent preserve literals, bulk-copy long
// string literals, and report the parse error offset.
let comp=json_compact("{ \"a\" : [ 1.50 , \"aaaaaaaaaaaaaaaaaaaa b\" ] }");
let compt=comp.take();
print(compt.to_string());
let ind=json_indent("{\"a\":[1,{}]}","","  ");
let indt=ind.take();
let indth=hex_of(move indt);
print(indth.to_string());
let bad=json_compact("{\"a\": tru}");
print(bad.is_err(),bad.unwrap_err());
// Streaming decoder fed in awkward chunks (split inside
// an escape and a number), two values, then tokens.
let decoder=JsonDecoder();
decoder.feed_text("{\"a\": \"\\ud83d");
decoder.feed_text("\\ude00\", \"n\": 12");
decoder.feed_text("3} [1,2");
decoder.feed_text("] ");
decoder.finish();
let first=decoder.decode();
let first_value=first.take();
let first_obj=first_value.take();
let dumped=json_dumps(move first_obj);
print(dumped.to_string());
print(decoder.input_offset());
let second=decoder.decode();
let second_value=second.take();
let second_arr=second_value.take();
let dumped2=json_dumps(move second_arr);
print(dumped2.to_string());
let third=decoder.decode();
let third_value=third.take();
print(third_value.is_none());
let tokens=JsonDecoder();
tokens.feed_text("{\"k\": [true, null, 2.5]}");
tokens.finish();
let kinds=String();
while true {
    let tok=tokens.token();
    if tok.is_err() {kinds.append("!");break;}
    let some_tok=tok.take();
    if some_tok.is_none() {break;}
    let token=some_tok.take();
    kinds.append_i64(token.kind);
    kinds.append(",");
}
print(kinds.to_string());
// Encoder drains zero-copy and resets.
let encoder=JsonEncoder();
let w1=encoder.encode(json_int(1));
let w2=encoder.encode(json_string(String.from("x")));
print(w1.unwrap(),w2.unwrap(),encoder.buffered());
let drained=encoder.take_output();
let drainedh=hex_of(move drained);
print(drainedh.to_string(),encoder.buffered());
'''
    got = build_run(tmp, 'p3_encoding', prog)
    # Go marshal shapes, computed independently: compact
    # separators, HTML escaping of <>&, U+2028 always
    # escaped, 2.0 -> 2, raw UTF-8 otherwise.
    marshal = ('{"a":"\\u003cb\\u003e\\u0026","n":2,'
               '"u":"é\\u2028","arr":[1,"x"]}')
    noescape = ('{"a":"<b>&","n":2,'
                '"u":"é\\u2028","arr":[1,"x"]}')
    indent = ('{\n  "a": "\\u003cb\\u003e\\u0026",\n'
              '  "n": 2,\n  "u": "é\\u2028",\n'
              '  "arr": [\n    1,\n    "x"\n  ]\n}')
    long_html = ('"' + 'abcdefghij' * 10
                 + '\\u003ctag\\u003e\\u0026'
                 + 'klmnopqrst' * 10 + '"')
    long_plain = ('"' + 'abcdefghij' * 10 + '<tag>&'
                  + 'klmnopqrst' * 10 + '"')
    expected = [
        marshal.encode('utf-8').hex(),
        noescape.encode('utf-8').hex(),
        indent.encode('utf-8').hex(),
        long_html.encode().hex(),
        long_plain.encode().hex(),
        b'"a\\ufffdb\\u0001c"'.hex(),
        '{"a":[1.50,"aaaaaaaaaaaaaaaaaaaa b"]}',
        '{\n  "a": [\n    1,\n    {}\n  ]\n}'.encode().hex(),
        'true 10',
        '{"a": "\\ud83d\\ude00", "n": 123}',
        '31',
        '[1, 2]',
        'true',
        # delim{,string,delim[,bool,null,double,delim],
        # delim} (the colon is consumed, not a token)
        '0,1,0,4,5,3,0,0,',
        '2 4 6',
        b'1\n"x"\n'.hex() + ' 0',
    ]
    expect_lines('encoding', got, expected)


def random_checks(tmp):
    rng = random.Random(20261224)
    alphabet = 'abc XYZ 09 \n\t"\\ é😀سلام\x01'

    def value(depth):
        roll = rng.random()
        if depth > 3 or roll < 0.35:
            return rng.choice([
                None, True, False,
                rng.randint(-10**12, 10**12),
                rng.choice([0.1, 2.0, -0.0, 1e20, 1.5e-7,
                            3.141592653589793]),
                ''.join(rng.choice(alphabet)
                        for _ in range(rng.randint(0, 40))),
            ])
        if roll < 0.65:
            return [value(depth + 1)
                    for _ in range(rng.randint(0, 6))]
        return {f'k{i}_{rng.choice(alphabet[:8])}':
                value(depth + 1)
                for i in range(rng.randint(0, 6))}

    lines = [PROLOGUE]
    expected = []
    for _ in range(60):
        doc_value = value(0)
        for ensure_ascii in (True, False):
            doc = json.dumps(doc_value,
                             ensure_ascii=ensure_ascii)
            raw = doc.encode('utf-8')
            lines.append(
                'report(json_loads_owned('
                f'from_hex("{raw.hex()}")));')
            expected.append(
                'ok '
                + json.dumps(doc_value).encode().hex() + ' '
                + json.dumps(doc_value, ensure_ascii=False)
                      .encode('utf-8').hex() + ' '
                + json.dumps(doc_value, indent=2)
                      .encode().hex())
    got = build_run(tmp, 'p3_random', '\n'.join(lines))
    expect_lines('random', got, expected)


def main():
    tmp = Path(tempfile.mkdtemp(prefix='p3-json-'))
    shutil.copytree(ROOT / 'std', tmp / 'std',
                    ignore=shutil.ignore_patterns('*.o',
                                                  'nx_host'))
    try:
        differential_checks(tmp)
        error_checks(tmp)
        large_object_checks(tmp)
        encoding_checks(tmp)
        random_checks(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'p3_json: {checks - len(failures)}/{checks} '
          'checks passed')
    for failure in failures[:40]:
        print('FAIL', failure)
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
