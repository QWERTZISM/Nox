#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P5 tranche (Xu-queue C): stdlib breadth modules.

Differential tests for the new modules std/nx/tomllib.nx,
std/cbor.nx, std/compress.nx (pure-Nox LZ4 block+frame and
the compression facade), std/jwt.nx (HS256, scrypt, HPKE
base mode, Argon2 labelled gap), std/dns.nx, std/oauth2.nx,
std/fast_hash.nx (xxHash64/32, suffix array), std/charts.nx
(data -> SVG).

Oracles are independent of the Nox code: Python tomllib,
hashlib.scrypt/hmac, the lz4 library, zlib/gzip/bz2/lzma,
RFC test vectors (7636 PKCE, 8949 CBOR appendix A), and
small from-spec Python implementations of xxHash, CBOR
encoding, and HPKE (X25519 + HKDF + ChaCha20-Poly1305)
written for this test. Labelled representation limits are
checked as labelled: TOML datetimes and inf/nan arrive as
strings; brotli/zstd/Argon2 seam landed in P6. Programs run with --audit-heap.
"""
import base64
try:
    import lz4.frame, lz4.block
except ModuleNotFoundError:
    import lz4_oracle as lz4
import bz2
import datetime
import gzip
import hashlib
import hmac as hmac_mod
import json
import lzma
import os
import struct
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
import zlib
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


def build_env():
    env = dict(os.environ)
    llvm = Path.home() / "workspace/llvm-local/root/usr/lib" \
        / "x86_64-linux-gnu"
    if llvm.is_dir():
        env["LD_LIBRARY_PATH"] = str(llvm) + os.pathsep \
            + env.get("LD_LIBRARY_PATH", "")
        env["LIBRARY_PATH"] = str(llvm) + os.pathsep \
            + env.get("LIBRARY_PATH", "")
    return env


def build_and_run(name, src):
    p = ROOT / f".p5_{name}.nx"
    p.write_text(src)
    tmp = Path(tempfile.mkdtemp(prefix="p5-stdlib-"))
    exe = tmp / name
    try:
        r = subprocess.run(
            [FRONTEND, "build", str(p), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=900,
            cwd=ROOT, env=build_env())
    finally:
        p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:1200])
    if r.returncode != 0:
        return []
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=600, env=build_env())
    check(f"{name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:400]!r} "
          f"out={q.stdout[:400]!r}")
    return q.stdout.splitlines()


from p5_stdlib_oracles import *  # noqa: F401,F403
def build_program():
    toml_docs = TOML_VALID + TOML_INVALID
    toml_hex = ",".join(nix_hex_literal(d.encode())
                        for d in toml_docs)
    cbor_decode_hex = ",".join(
        nix_hex_literal(bytes.fromhex(h))
        for h, _ in CBOR_DECODE)
    # Python-generated LZ4 frames to decode in Nox.
    frame_plain = lz4.frame.compress(
        b"frame content " * 40, content_checksum=True,
        block_checksum=True)
    frame_linked = lz4.frame.compress(
        bytes(range(256)) * 800, block_linked=True,
        block_size=lz4.frame.BLOCKSIZE_MAX64KB)
    # Python-generated JWT to verify in Nox.
    def b64url(raw):
        return base64.urlsafe_b64encode(raw).rstrip(b"=")
    header = b64url(b'{"alg":"HS256","typ":"JWT"}')
    payload = b64url(json.dumps(
        {"sub": "alice", "exp": 2000000000,
         "nbf": 1000}).encode())
    signing = header + b"." + payload
    sig = b64url(hmac_mod.new(b"test-key-0123456789",
                              signing,
                              hashlib.sha256).digest())
    py_token = (signing + b"." + sig).decode()
    none_token = (b64url(b'{"alg":"none"}') + b"."
                  + payload + b".").decode()
    # HPKE deterministic keys.
    sk_r = bytes(range(1, 33))
    pk_r = x25519_py(sk_r, (9).to_bytes(32, "little"))
    sk_e = bytes(range(101, 133))
    return f'''
import "std/nx/tomllib.nx";
import "std/cbor.nx";
import "std/compress.nx";
import "std/jwt.nx";
import "std/dns.nx";
import "std/oauth2.nx";
import "std/fast_hash.nx";
import "std/charts.nx";

function unhex(text:string):String {{
    let out=String();
    let n=(long long)len(text);
    for i in range(0,n/2) {{
        let hi=pyi_hex_value(text[i*2]);
        let lo=pyi_hex_value(text[i*2+1]);
        out.append_byte((unsigned char)(hi*16+lo));
    }}
    return move out;
}}
function hex_of(data:String):String {{
    let out=String();
    let digits="0123456789abcdef";
    for i in range(0,data.length()) {{
        let b=(long long)data.byte_at(i);
        out.append_byte(digits[b/16]);
        out.append_byte(digits[b%16]);
    }}
    return move out;
}}
function pattern(n:long long,seed:long long):String {{
    let out=String();
    let x=seed;
    for i in range(0,n) {{
        x=(x*1103515245+12345)%2147483648;
        out.append_byte((unsigned char)((x>>16)%256));
    }}
    return move out;
}}
function show_cbor(v:CborValue):void {{
    let encoded=v.encode();
    let hex=hex_of(move encoded);
    print(hex.to_string());
}}
function show_vec(v:Vector<long long>):void {{
    let s=String();
    for i in range(0,v.length()) {{
        if i>0 {{s.append(",");}}
        s.append_i64(v.at(i));
    }}
    print(s.to_string());
}}

// TOML
print("===TOML");
let toml_docs=[{toml_hex}];
for i in range(0,toml_docs.length()) {{
    let parsed=tomllib_loads_owned(
        unhex(toml_docs.at(i)));
    if parsed.is_err() {{
        print("ERR");
        continue;
    }}
    let value=parsed.take();
    let dumped=json_dumps(value.clone());
    print(dumped.to_string());
    let emitted=tomllib_dumps(value.clone());
    if emitted.is_err() {{
        print("EMIT-ERR");
        continue;
    }}
    let reparsed=tomllib_loads_owned(emitted.take());
    if reparsed.is_err() {{
        print("REPARSE-ERR");
        continue;
    }}
    let again=json_dumps(reparsed.take());
    print(again.to_string());
}}

// CBOR encode (values built in code; expected from Python)
print("===CBOR-ENC");
show_cbor(cbor_int(0));
show_cbor(cbor_int(23));
show_cbor(cbor_int(24));
show_cbor(cbor_int(255));
show_cbor(cbor_int(256));
show_cbor(cbor_int(65535));
show_cbor(cbor_int(1000000));
show_cbor(cbor_int(4294967296));
show_cbor(cbor_int(-1));
show_cbor(cbor_int(-24));
show_cbor(cbor_int(-25));
show_cbor(cbor_int(-1000));
show_cbor(cbor_int(-1099511627776));
show_cbor(cbor_bool(true));
show_cbor(cbor_bool(false));
show_cbor(cbor_null());
show_cbor(cbor_double(1.5));
show_cbor(cbor_double(1.1));
show_cbor(cbor_double(-4.1));
show_cbor(cbor_double(100000.0));
show_cbor(cbor_text(String.from("")));
show_cbor(cbor_text(String.from("IETF")));
show_cbor(cbor_text(String.from("hello world")));
show_cbor(cbor_bytes(String.from("")));
show_cbor(cbor_bytes(unhex("010203")));
let arr1=cbor_array();
arr1.append(cbor_int(1)); arr1.append(cbor_int(2));
arr1.append(cbor_int(3));
show_cbor(arr1.clone());
let inner=cbor_array();
inner.append(cbor_int(2)); inner.append(cbor_int(3));
let inner2=cbor_array();
inner2.append(cbor_int(4)); inner2.append(cbor_int(5));
let arr2=cbor_array();
arr2.append(cbor_int(1)); arr2.append(move inner);
arr2.append(move inner2);
show_cbor(arr2.clone());
let map1=cbor_map();
let b_arr=cbor_array();
b_arr.append(cbor_int(2)); b_arr.append(cbor_int(3));
map1.put_text(String.from("a"),cbor_int(1));
map1.put_text(String.from("b"),move b_arr);
show_cbor(map1.clone());
let map2=cbor_map();
map2.put(cbor_int(1),cbor_text(String.from("one")));
map2.put(cbor_int(2),cbor_text(String.from("two")));
show_cbor(map2.clone());
let deep_arr=cbor_array();
deep_arr.append(cbor_bool(true));
deep_arr.append(cbor_null());
deep_arr.append(cbor_double(3.5));
let deep_map=cbor_map();
deep_map.put_text(String.from("deep"),move deep_arr);
let map3=cbor_map();
map3.put_text(String.from("nested"),move deep_map);
show_cbor(map3.clone());
// deterministic ordering: keys inserted b, a, aa
let det=cbor_map();
det.put_text(String.from("b"),cbor_int(2));
det.put_text(String.from("aa"),cbor_int(3));
det.put_text(String.from("a"),cbor_int(1));
let det_enc=det.encode_deterministic();
let det_hex=hex_of(move det_enc);
print(det_hex.to_string());
print("===CBOR-DEC");
let cbor_vectors=[{cbor_decode_hex}];
for i in range(0,cbor_vectors.length()) {{
    let decoded=cbor_decode(unhex(cbor_vectors.at(i)));
    if decoded.is_err() {{
        print("ERR");
        continue;
    }}
    let decoded_value=decoded.take();
    let diag=decoded_value.diagnostic();
    print(diag.to_string());
}}
let trailing=cbor_decode(unhex("0102"));
print(trailing.unwrap_err());
let truncated=cbor_decode(unhex("830102"));
print(truncated.is_err());
let bad_utf8=cbor_decode(unhex("62fffe"));
print(bad_utf8.unwrap_err());
let big_uint=cbor_decode(unhex("1bffffffffffffffff"));
print(big_uint.unwrap_err());

// Compression
print("===COMPRESS");
let algos=["lz4","lz4-block","zlib","gzip","bz2","lzma"];
for algo_index in range(0,algos.length()) {{
    let algo=algos.at(algo_index);
    let data=pattern(5000,42);
    let packed=compress_compress(algo,data.clone(),-1);
    if packed.is_err() {{
        print("CERR");
        continue;
    }}
    let packed_value=packed.take();
    let back=compress_decompress(algo,
        packed_value.clone(),1000000);
    if back.is_err() {{
        print("DERR");
        continue;
    }}
    let back_value=back.take();
    let ok=back_value.equals_owned(data.clone());
    let line=String.from(algo);
    line.append(" ");
    line.append_i64(packed_value.length());
    line.append(" ");
    if ok {{line.append("true");}} else {{line.append("false");}}
    print(line.to_string());
}}
let small=String.from(
    "hello hello hello hello hello world world world");
let frame=lz4_frame_compress(small.clone());
let frame_hex=hex_of(move frame);
print(frame_hex.to_string());
let block=lz4_block_compress(small.clone());
let block_hex=hex_of(move block);
print(block_hex.to_string());
let facade_algos=["zlib","gzip","bz2","lzma"];
for algo_index in range(0,facade_algos.length()) {{
    let algo=facade_algos.at(algo_index);
    let packed=compress_compress(algo,small.clone(),-1);
    let packed_hex=hex_of(packed.take());
    print(packed_hex.to_string());
}}
let py_frame=lz4_frame_decompress(
    unhex("{frame_plain.hex()}"),1000000);
let py_frame_hex=hex_of(py_frame.take());
print(py_frame_hex.to_string());
let py_linked=lz4_frame_decompress(
    unhex("{frame_linked.hex()}"),1000000);
if py_linked.is_err() {{
    print("LINKED-ERR");
}} else {{
    let linked_value=py_linked.take();
    print(linked_value.length());
    let digest=fast_hash_xxh64_hex(linked_value.clone(),0);
    print(digest.to_string());
}}
let brotli=compress_compress("brotli",small.clone(),-1);
print(brotli.is_ok());
let zstd=compress_decompress("zstd",small.clone(),100);
print(zstd.unwrap_err());
print(compress_available("brotli"));
print(compress_available("lz4"));
let capped=lz4_frame_decompress(
    lz4_frame_compress(pattern(10000,7)),100);
print(capped.unwrap_err());
let corrupt=lz4_block_decompress(unhex("ff"),100);
print(corrupt.is_err());

// JWT / scrypt / HPKE
print("===JWT");
let claims=json_object();
claims.put(String.from("sub"),
    json_string(String.from("1234567890")));
claims.put(String.from("name"),
    json_string(String.from("John Doe")));
claims.put(String.from("iat"),json_int(1516239022));
let token=jwt_sign_hs256(move claims,
    String.from("your-256-bit-secret"));
let token_value=token.take();
print(token_value.to_string());
let verified=jwt_verify_hs256_at(
    "{py_token}",String.from("test-key-0123456789"),
    1500000000,0);
print(verified.is_ok());
let expired=jwt_verify_hs256_at(
    "{py_token}",String.from("test-key-0123456789"),
    2000000001,0);
print(expired.unwrap_err());
let early=jwt_verify_hs256_at(
    "{py_token}",String.from("test-key-0123456789"),
    500,0);
print(early.unwrap_err());
let none_alg=jwt_verify_hs256(
    "{none_token}",String.from("test-key-0123456789"));
print(none_alg.unwrap_err());
let wrong_key=jwt_verify_hs256(
    "{py_token}",String.from("wrong-key"));
print(wrong_key.unwrap_err());
print("===SCRYPT");
let sc1=scrypt(String.from("password"),
    String.from("NaCl"),1024,8,16,64);
let sc1_hex=hex_of(sc1.take());
print(sc1_hex.to_string());
let sc2=scrypt(String.from(""),
    String.from(""),16,1,1,64);
let sc2_hex=hex_of(sc2.take());
print(sc2_hex.to_string());
let encoded=scrypt_hash_encoded_with_salt(
    String.from("pw"),String.from("salt1234salt1234"),
    1024,8,1,32);
let encoded_value=encoded.take();
print(encoded_value.to_string());
let verify_ok=scrypt_verify_encoded(
    String.from("pw"),encoded_value.to_string());
print(verify_ok.unwrap());
let verify_bad=scrypt_verify_encoded(
    String.from("nope"),encoded_value.to_string());
print(verify_bad.unwrap());
let argon=argon2_hash(String.from("pw"),
    String.from("salt"));
print(argon.unwrap_err());
print(argon2_available());
print("===HPKE");
let sealed=hpke_seal_with_ephemeral(
    unhex("{pk_r.hex()}"),unhex("{sk_e.hex()}"),
    String.from("info"),String.from("aad"),
    String.from("hello hpke"));
let sealed_value=sealed.take();
let enc_hex=hex_of(sealed_value.enc.clone());
print(enc_hex.to_string());
let ct_hex=hex_of(sealed_value.ciphertext.clone());
print(ct_hex.to_string());
let opened=hpke_open(unhex("{sk_r.hex()}"),
    sealed_value.enc.clone(),String.from("info"),
    String.from("aad"),sealed_value.ciphertext.clone());
let opened_value=opened.take();
print(opened_value.to_string());
let tampered=hpke_open(unhex("{sk_r.hex()}"),
    sealed_value.enc.clone(),String.from("info"),
    String.from("aad2"),sealed_value.ciphertext.clone());
print(tampered.is_err());

// DNS
print("===DNS");
let query=dns_build_query(4660,
    String.from("example.com."),1);
let query_hex=hex_of(query.take());
print(query_hex.to_string());
let response=dns_parse_message(
    unhex("{DNS_RESPONSE.hex()}"));
let response_value=response.take();
let response_text=response_value.to_text();
print(response_text.to_string());
let reencoded=response_value.encode();
if reencoded.is_err() {{
    print("ENCODE-ERR");
}} else {{
    let reencoded_hex=hex_of(reencoded.take());
    print(reencoded_hex.to_string());
}}
let loop_msg=dns_parse_message(unhex("{DNS_LOOP.hex()}"));
print(loop_msg.is_err());
let mx_query=dns_build_query(7,
    String.from("mail.example.org."),15);
print(mx_query.is_ok());

// OAuth2
print("===OAUTH2");
let challenge=oauth2_pkce_challenge_s256(
    "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk");
let challenge_value=challenge.take();
print(challenge_value.to_string());
print(oauth2_pkce_verify(
    "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk",
    challenge_value.to_string(),"S256"));
print(oauth2_pkce_verify(
    "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk",
    challenge_value.to_string(),"plain"));
let auth_url=oauth2_authorize_url(
    "https://auth.example.com/authorize","client123",
    "https://app.example.com/cb","openid profile","xyz",
    challenge_value.to_string(),"S256","");
print(auth_url.to_string());
let token_body=oauth2_token_request_body(
    "client123","code456","https://app.example.com/cb",
    "verifier789");
print(token_body.to_string());
let basic=oauth2_basic_auth_header("client123","s3cr3t");
print(basic.to_string());
let token_resp=oauth2_parse_token_response(
    "{{\\"access_token\\":\\"abc\\",\\"token_type\\":\\"Bearer\\",\\"expires_in\\":3600,\\"refresh_token\\":\\"def\\"}}");
let token_resp_value=token_resp.take();
print(token_resp_value.access_token.to_string());
print(token_resp_value.expires_in);
let error_resp=oauth2_parse_error_response(
    "{{\\"error\\":\\"invalid_grant\\",\\"error_description\\":\\"bad code\\"}}");
let error_value=error_resp.take();
print(error_value.error.to_string());

// Fast hash + suffix array
print("===FASTHASH");
let hash_sizes=[0,1,3,31,32,33,100,1000];
for size_index in range(0,hash_sizes.length()) {{
    let n=hash_sizes.at(size_index);
    let data=pattern(n,99);
    let h64=fast_hash_xxh64_hex(data.clone(),0);
    print(h64.to_string());
    print(fast_hash_xxh32(data.clone(),0));
    let h64s=fast_hash_xxh64_hex(data.clone(),42);
    print(h64s.to_string());
    print(fast_hash_xxh32(data.clone(),42));
}}
let sa=suffix_array(String.from("banana"));
show_vec(sa.clone());
let lcp=suffix_lcp(String.from("banana"),sa.clone());
show_vec(move lcp);
let sa2=suffix_array(String.from("mississippi"));
show_vec(move sa2);
let hits=suffix_search(String.from("banana"),
    String.from("ana"));
show_vec(move hits);
let hits2=suffix_search(String.from("aaaa"),
    String.from("aa"));
show_vec(move hits2);
print(suffix_count(String.from("mississippi"),
    String.from("issi")));

// Charts
print("===CHARTS");
let labels=Vector<string>();
labels.push("Jan"); labels.push("Feb"); labels.push("Mar");
let values=Vector<double>();
values.push(3.0); values.push(7.5); values.push(5.0);
let line_svg=charts_svg_line(String.from("Sales <Q1>"),
    labels.clone(),values.clone(),640,400);
print(line_svg.to_string());
print("===CHART-BAR");
let bar_svg=charts_svg_bar(String.from("Bars"),
    labels.clone(),values.clone(),640,400);
print(bar_svg.to_string());
print("===CHART-PIE");
let pie_svg=charts_svg_pie(String.from("Share"),
    labels.clone(),values.clone(),640,400);
print(pie_svg.to_string());
print("===CHART-DONUT");
let donut_svg=charts_svg_donut(String.from("Share"),
    labels.clone(),values.clone(),640,400);
print(donut_svg.to_string());
print("===CHART-SCATTER");
let xs=Vector<double>();
xs.push(1.0); xs.push(2.0); xs.push(4.0);
let scatter_svg=charts_svg_scatter(String.from("XY"),
    xs.clone(),values.clone(),640,400);
print(scatter_svg.to_string());
print("===CHART-EMPTY");
let empty_values=Vector<double>();
let empty_svg=charts_svg_line(String.from("Empty"),
    labels.clone(),empty_values.clone(),640,400);
print(empty_svg.to_string());
print("===END");
'''


def pattern_py(n, seed):
    out = bytearray()
    x = seed
    for _ in range(n):
        x = (x * 1103515245 + 12345) % 2147483648
        out.append((x >> 16) % 256)
    return bytes(out)


def sections(lines):
    result = {}
    current = None
    for line in lines:
        if line.startswith("==="):
            current = line[3:]
            result[current] = []
        elif current is not None:
            result[current].append(line)
    return result


def main():
    lines = build_and_run("p5_stdlib", build_program())
    if not lines:
        print(f"p5_stdlib: {checks} checks, "
              f"{len(failures)} failures")
        for failure in failures:
            print("FAIL", failure)
        return 1
    sec = sections(lines)

    # TOML
    toml_lines = [l for l in sec.get("TOML", []) if l != ""]
    index = 0
    for doc in TOML_VALID:
        expected = toml_expected(doc)
        got = toml_lines[index] if index < len(toml_lines) \
            else "<missing>"
        check("toml parse", got == expected,
              f"doc={doc[:40]!r} got={got!r} "
              f"want={expected!r}")
        index += 1
        again = toml_lines[index] \
            if index < len(toml_lines) else "<missing>"
        try:
            again_equal = json.loads(again) \
                == json.loads(expected)
        except ValueError:
            again_equal = False
        check("toml emit reparse", again_equal,
              f"doc={doc[:40]!r} got={again!r}")
        index += 1
    for doc in TOML_INVALID:
        got = toml_lines[index] if index < len(toml_lines) \
            else "<missing>"
        check("toml invalid rejected", got == "ERR",
              f"doc={doc[:40]!r} got={got!r}")
        index += 1

    # CBOR
    cbor_lines = [l for l in sec.get("CBOR-ENC", []) if l]
    for i, value in enumerate(CBOR_VALUES):
        expected = cbor_encode_py(value).hex()
        got = cbor_lines[i] if i < len(cbor_lines) \
            else "<missing>"
        check("cbor encode", got == expected,
              f"value={value!r} got={got} want={expected}")
    det_index = len(CBOR_VALUES)
    det_expected = cbor_encode_py(
        {"a": 1, "b": 2, "aa": 3}).hex()
    # Core deterministic order is by encoded key length
    # first: "a","b" (2 bytes) before "aa" (3 bytes).
    got = cbor_lines[det_index] \
        if det_index < len(cbor_lines) else "<missing>"
    check("cbor deterministic order", got == det_expected,
          f"got={got} want={det_expected}")
    dec_lines = [l for l in sec.get("CBOR-DEC", []) if l]
    for i, (_, expected) in enumerate(CBOR_DECODE):
        got = dec_lines[i] if i < len(dec_lines) \
            else "<missing>"
        check("cbor decode diagnostic", got == expected,
              f"got={got!r} want={expected!r}")
    tail = dec_lines[len(CBOR_DECODE):]
    check("cbor trailing err 3", tail[:1] == ["3"],
          f"tail={tail}")
    check("cbor truncated err", tail[1:2] == ["true"],
          f"tail={tail}")
    check("cbor bad utf8 err 6", tail[2:3] == ["6"],
          f"tail={tail}")
    check("cbor big uint err 5", tail[3:4] == ["5"],
          f"tail={tail}")

    # Compression
    comp = [l for l in sec.get("COMPRESS", []) if l]
    algos = ["lz4", "lz4-block", "zlib", "gzip", "bz2",
             "lzma"]
    for i, algo in enumerate(algos):
        parts = comp[i].split() if i < len(comp) else []
        check(f"compress {algo} roundtrip",
              len(parts) == 3 and parts[0] == algo
              and parts[2] == "true",
              f"line={comp[i] if i < len(comp) else None}")
    small = b"hello hello hello hello hello " \
        b"world world world"
    frame_hex = comp[6]
    check("lz4 frame decodes in python",
          lz4.frame.decompress(
              bytes.fromhex(frame_hex)) == small)
    block_hex = comp[7]
    check("lz4 block decodes in python",
          lz4.block.decompress(bytes.fromhex(block_hex),
                               uncompressed_size=len(small))
          == small)
    facade_decoders = {
        "zlib": zlib.decompress,
        "gzip": gzip.decompress,
        "bz2": bz2.decompress,
        "lzma": lzma.decompress,
    }
    for j, algo in enumerate(
            ["zlib", "gzip", "bz2", "lzma"]):
        raw = bytes.fromhex(comp[8 + j])
        check(f"facade {algo} decodes in python",
              facade_decoders[algo](raw) == small)
    check("lz4 frame with checksums decodes in Nox",
          bytes.fromhex(comp[12]) == b"frame content " * 40)
    linked = bytes(range(256)) * 800
    check("lz4 linked frame length", comp[13]
          == str(len(linked)), f"got={comp[13]}")
    check("lz4 linked frame content hash",
          comp[14] == f"{xxh64(linked):016x}",
          f"got={comp[14]}")
    check("brotli seam compress ok (P6)", comp[15] == "true",
          f"got={comp[15]}")
    check("zstd corrupt err 1 (P6 seam)", comp[16] == "1",
          f"got={comp[16]}")
    check("brotli available (P6)", comp[17] == "true")
    check("lz4 available", comp[18] == "true")
    check("lz4 cap err 2", comp[19] == "2",
          f"got={comp[19]}")
    check("lz4 corrupt err", comp[20] == "true")

    # JWT
    jwt_lines = [l for l in sec.get("JWT", []) if l]
    check("jwt canonical token", jwt_lines[0] ==
          "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
          "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4g"
          "RG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ."
          "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
          f"got={jwt_lines[0]}")
    check("jwt verify python token", jwt_lines[1] == "true")
    check("jwt expired err 4", jwt_lines[2] == "4")
    check("jwt nbf err 5", jwt_lines[3] == "5")
    check("jwt alg none err 3", jwt_lines[4] == "3")
    check("jwt wrong key err 2", jwt_lines[5] == "2")

    # scrypt
    scrypt_lines = [l for l in sec.get("SCRYPT", []) if l]
    check("scrypt rfc7914 vector", scrypt_lines[0] ==
          hashlib.scrypt(b"password", salt=b"NaCl", n=1024,
                         r=8, p=16, dklen=64).hex())
    check("scrypt empty vector", scrypt_lines[1] ==
          hashlib.scrypt(b"", salt=b"", n=16, r=1, p=1,
                         dklen=64).hex())
    check("scrypt encoded form",
          scrypt_lines[2].startswith(
              "$scrypt$n=1024,r=8,p=1$"))
    check("scrypt verify ok", scrypt_lines[3] == "true")
    check("scrypt verify bad", scrypt_lines[4] == "false")
    check("argon2 short salt err 22 (P6 seam)",
          scrypt_lines[5] == "22")
    check("argon2 available (P6)", scrypt_lines[6] == "true")

    # HPKE
    hpke_lines = [l for l in sec.get("HPKE", []) if l]
    sk_r = bytes(range(1, 33))
    pk_r = x25519_py(sk_r, (9).to_bytes(32, "little"))
    sk_e = bytes(range(101, 133))
    exp_enc, exp_ct = hpke_seal_py(
        pk_r, sk_e, b"info", b"aad", b"hello hpke")
    check("hpke enc matches oracle",
          hpke_lines[0] == exp_enc.hex(),
          f"got={hpke_lines[0]} want={exp_enc.hex()}")
    check("hpke ciphertext matches oracle",
          hpke_lines[1] == exp_ct.hex(),
          f"got={hpke_lines[1]} want={exp_ct.hex()}")
    check("hpke open roundtrip",
          hpke_lines[2] == "hello hpke")
    check("hpke tamper rejected", hpke_lines[3] == "true")

    # DNS
    dns_lines = sec.get("DNS", [])
    check("dns query wire bytes", dns_lines[0] ==
          "123401000001000000000000076578616d706c6503636f"
          "6d0000010001", f"got={dns_lines[0]}")
    dns_text = "\n".join(dns_lines)
    for needle in ["Q example.com. A IN",
                   "A example.com. 60 IN A 93.184.216.34",
                   "AAAA 2606:2800:220::",
                   "NS example.com. 60 IN NS "
                   "ns.example.com.",
                   "MX 10 mail.example.com."]:
        check(f"dns text {needle[:24]}", needle in dns_text,
              f"text={dns_text!r}")
    check("dns re-encode byte-identical",
          DNS_RESPONSE.hex() in dns_lines,
          f"lines={dns_lines}")
    check("dns pointer loop rejected",
          dns_lines[-2] == "true", f"lines={dns_lines}")
    check("dns mx query builds", dns_lines[-1] == "true")

    # OAuth2
    oauth = [l for l in sec.get("OAUTH2", []) if l]
    check("pkce rfc7636 vector", oauth[0] ==
          "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")
    check("pkce verify s256", oauth[1] == "true")
    check("pkce plain mismatch", oauth[2] == "false")
    check("authorize url", oauth[3] ==
          "https://auth.example.com/authorize"
          "?response_type=code&client_id=client123"
          "&redirect_uri=https%3A%2F%2Fapp.example.com%2Fcb"
          "&scope=openid+profile&state=xyz"
          "&code_challenge="
          "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
          "&code_challenge_method=S256",
          f"got={oauth[3]}")
    check("token request body", oauth[4] ==
          "grant_type=authorization_code"
          "&client_id=client123&code=code456"
          "&redirect_uri=https%3A%2F%2Fapp.example.com%2Fcb"
          "&code_verifier=verifier789")
    check("basic auth header",
          oauth[5] == "Basic Y2xpZW50MTIzOnMzY3IzdA==")
    check("token response parse",
          oauth[6] == "abc" and oauth[7] == "3600")
    check("error response parse", oauth[8] == "invalid_grant")

    # Fast hash + suffix array
    fh = [l for l in sec.get("FASTHASH", []) if l]
    index = 0
    for n in [0, 1, 3, 31, 32, 33, 100, 1000]:
        data = pattern_py(n, 99)
        check(f"xxh64 n={n}", fh[index]
              == f"{xxh64(data):016x}", f"got={fh[index]}")
        check(f"xxh32 n={n}", fh[index + 1]
              == str(xxh32(data)), f"got={fh[index + 1]}")
        check(f"xxh64 seeded n={n}", fh[index + 2]
              == f"{xxh64(data, 42):016x}")
        check(f"xxh32 seeded n={n}", fh[index + 3]
              == str(xxh32(data, 42)))
        index += 4

    def suffix_array_py(text):
        return sorted(range(len(text)),
                      key=lambda i: text[i:])

    def lcp_py(text, sa):
        out = [0]
        for a, b in zip(sa, sa[1:]):
            k = 0
            while a + k < len(text) and b + k < len(text) \
                    and text[a + k] == text[b + k]:
                k += 1
            out.append(k)
        return out

    banana_sa = suffix_array_py("banana")
    check("suffix array banana", fh[index] == ",".join(
        str(x) for x in banana_sa), f"got={fh[index]}")
    check("lcp banana", fh[index + 1] == ",".join(
        str(x) for x in lcp_py("banana", banana_sa)))
    check("suffix array mississippi", fh[index + 2] ==
          ",".join(str(x) for x
                   in suffix_array_py("mississippi")))
    check("suffix search ana", fh[index + 3] == "1,3")
    check("suffix search aa in aaaa",
          fh[index + 4] == "0,1,2")
    check("suffix count issi", fh[index + 5] == "2")

    # Charts: well-formed XML + expected element counts
    for name, needle, count in [
            ("CHARTS", "polyline", 1),
            ("CHART-BAR", "<rect", 4),
            ("CHART-PIE", "<path", 3),
            ("CHART-DONUT", "<path", 3),
            ("CHART-SCATTER", "<circle", 3)]:
        svg = "\n".join(sec.get(name, []))
        try:
            root = ET.fromstring(svg)
            well_formed = root.tag.endswith("svg")
        except ET.ParseError:
            well_formed = False
        check(f"chart {name} well-formed svg", well_formed,
              f"svg={svg[:200]!r}")
        check(f"chart {name} element count",
              svg.count(needle) >= count,
              f"count={svg.count(needle)}")
    line_svg = "\n".join(sec.get("CHARTS", []))
    check("chart title escaped",
          "Sales &lt;Q1&gt;" in line_svg)
    check("chart labels present",
          all(x in line_svg for x in ["Jan", "Feb", "Mar"]))
    empty_svg = "\n".join(sec.get("CHART-EMPTY", []))
    check("chart empty labelled", "no data" in empty_svg)

    print(f"p5_stdlib: {checks} checks, "
          f"{len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
