#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P6 tranche F: brotli/zstd/Argon2id host seam.

Closes the labelled err-38 gaps in std/compress.nx
(brotli/zstd) and std/jwt.nx (Argon2) via the nx2_ host
seam over system libbrotlienc/libbrotlidec/libzstd/
libargon2 (brotli/zstd weak symbols + bridge.c DT_NEEDED
mask; Argon2 dlopened since Phase 1/N37 so absence fails
closed with err 38 at runtime instead of a loader failure;
err 38 where the seam is unavailable: Windows/macOS/
bundled cross links -- not exercised here, native Linux
only).

Oracles are independent of the Nox code: the Python
brotli module, the zstd CLI, and libargon2 called
directly through ctypes (no Python argon2 module on this
host; the ctypes oracle is the same library the seam
calls, so it checks parameter plumbing, staging, caps
and error mapping, not the Argon2 algorithm itself).
Programs run with --audit-heap. DT_NEEDED is checked on
the built binaries: seam users link the four libraries,
a program that imports neither module links none.
"""
import ctypes
import os
import subprocess
import sys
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


def build(name, src):
    p = ROOT / f".p6_{name}.nx"
    p.write_text(src)
    tmp = Path(tempfile.mkdtemp(prefix="p6-seam-"))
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
    return exe if r.returncode == 0 else None


def run(exe, audit=True):
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=600,
                       env=build_env())
    check(f"{exe.name} heap-audit",
          q.returncode == 0
          and (not audit
               or "0 live blocks, 0 live bytes" in q.stderr),
          f"rc={q.returncode} err={q.stderr[:400]!r} "
          f"out={q.stdout[:400]!r}")
    return q.stdout.splitlines()


def needed(exe):
    r = subprocess.run(["readelf", "-d", str(exe)],
                       capture_output=True, text=True)
    return [line.split("[")[-1].rstrip("]")
            for line in r.stdout.splitlines()
            if "(NEEDED)" in line]


def nix_bytes(data):
    # String built from a hex literal via unhex() below.
    return f'unhex("{data.hex()}")'


import brotli  # noqa: E402

plain_small = b"hello brotli/zstd seam " * 40


def pattern(n, seed):
    # Replicated byte-for-byte by pattern() in the Nox
    # program below, so large inputs cross as (n, seed)
    # instead of megabyte hex literals.
    out = bytearray()
    x = seed
    for _ in range(n):
        x = (x * 1103515245 + 12345) % 2147483648
        out.append((x // 65536) % 256)
    return bytes(out)


plain_random = pattern(70000, 7)
plain_big = pattern(262144, 3)
plains = [b"", b"x", plain_small, plain_random, plain_big]

plain_oracle = pattern(20000, 11)
py_brotli = [brotli.compress(d, quality=q, lgwin=w)
             for d, q, w in [(plain_small, 0, 10),
                             (plain_small, 5, 22),
                             (plain_oracle, 11, 24),
                             (b"", 6, 22)]]


def zstd_cli(data, level):
    r = subprocess.run(["zstd", "-q", "-c", f"-{level}"],
                       input=data, capture_output=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def zstd_uncli(data):
    r = subprocess.run(["zstd", "-q", "-d", "-c"],
                       input=data, capture_output=True)
    return r.returncode, r.stdout


cli_zstd = [zstd_cli(plain_small, 1),
            zstd_cli(plain_oracle, 19),
            zstd_cli(b"", 3),
            # Concatenated frames + a skippable frame
            # (magic 0x184D2A50, 4-byte payload) between.
            zstd_cli(plain_small, 3)
            + bytes.fromhex("502a4d18") + (4).to_bytes(4,
                                                      "little")
            + b"skip"
            + zstd_cli(b"second frame", 3)]
cli_zstd_plain = [plain_small, plain_oracle, b"",
                  plain_small + b"second frame"]

lib = ctypes.CDLL("libargon2.so.1")
lib.argon2id_hash_raw.argtypes = (
    [ctypes.c_uint32] * 3
    + [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
       ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t])
lib.argon2id_hash_raw.restype = ctypes.c_int
lib.argon2id_hash_encoded.argtypes = (
    [ctypes.c_uint32] * 3
    + [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
       ctypes.c_size_t, ctypes.c_size_t, ctypes.c_char_p,
       ctypes.c_size_t])
lib.argon2id_hash_encoded.restype = ctypes.c_int


def argon2_oracle(pwd, salt, t, m, p, dklen):
    out = ctypes.create_string_buffer(dklen)
    rc = lib.argon2id_hash_raw(t, m, p, pwd, len(pwd),
                               salt, len(salt), out, dklen)
    assert rc == 0, rc
    return out.raw


def argon2_encoded_oracle(pwd, salt, t, m, p, dklen):
    enc = ctypes.create_string_buffer(512)
    rc = lib.argon2id_hash_encoded(
        t, m, p, pwd, len(pwd), salt, len(salt), dklen,
        enc, 512)
    assert rc == 0, rc
    return enc.value.decode()


argon_cases = [
    (b"password", b"somesalt", 3, 65536, 4, 32),
    (b"pw", b"salt1234salt1234", 1, 32, 1, 16),
    (b"", b"12345678", 2, 1024, 2, 64),
    (bytes(range(256)), bytes(range(16)), 1, 256, 1, 32),
]
argon_expected = [argon2_oracle(*c).hex()
                  for c in argon_cases]
argon_encoded_expected = argon2_encoded_oracle(
    *argon_cases[0])

hex_py_brotli = "\n".join(
    f'py_frames.push("{d.hex()}");' for d in py_brotli)
hex_cli_zstd = "\n".join(
    f'cli_frames.push("{d.hex()}");' for d in cli_zstd)
plain_small_hex = plain_small.hex()
argon_calls = "\n".join(
    f'print_hex_result(argon2_hash_params({nix_bytes(c[0])},'
    f'{nix_bytes(c[1])},{c[2]},{c[3]},{c[4]},{c[5]})'
    f');'
    for c in argon_cases)

src = f'''
import "std/compress.nx";
import "std/jwt.nx";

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
        out.append_byte((unsigned char)((x/65536)%256));
    }}
    return move out;
}}
function plain_at(index:long long):String {{
    if index==0 {{return String();}}
    if index==1 {{return String.from("x");}}
    if index==2 {{
        return unhex("{plain_small_hex}");
    }}
    if index==3 {{return pattern(70000,7);}}
    return pattern(262144,3);
}}
function print_hex(data:String):void {{
    let text=hex_of(move data);
    print(text.to_string());
}}
function print_hex_result(result:Result<String,int>):void {{
    print_hex(result.take());
}}
function print_bool_result(result:Result<bool,int>):void {{
    print(result.unwrap());
}}
function print_err(result:Result<String,int>):void {{
    print(result.unwrap_err());
}}
function print_err_bool(result:Result<bool,int>):void {{
    print(result.unwrap_err());
}}
function verdict(name:string,plain:String,
        packed:Result<String,int>,cap:long long):void {{
    if packed.is_err() {{
        print(name);
        print(packed.unwrap_err());
        return;
    }}
    let back=compress_decompress(name,packed.take(),cap);
    if back.is_err() {{
        print(name);
        print(back.unwrap_err());
        return;
    }}
    let restored=back.take();
    print(ct_equal(move restored,plain.clone()));
}}

let plain_count:long long=5;
print("===AVAILABLE");
print(brotli_available());
print(zstd_available());
print(argon2_available());
print(compress_available("brotli"));
print(compress_available("zstd"));
let algorithms=compress_algorithms();
print(algorithms.to_string());
let unavailable=compress_unavailable();
print(unavailable.to_string());
print("===ROUNDTRIP");
for i in range(0,plain_count) {{
    let plain=plain_at(i);
    verdict("brotli",plain.clone(),
        compress_compress("brotli",plain.clone(),-1),
        plain.length());
    verdict("zstd",plain.clone(),
        compress_compress("zstd",plain.clone(),-1),
        plain.length());
}}
// Levels: brotli 0/11, zstd 1/22, direct helpers.
let small=plain_at(2);
verdict("brotli",small.clone(),
    brotli_compress(small.clone(),0),small.length());
verdict("brotli",small.clone(),
    brotli_compress(small.clone(),11),small.length());
verdict("zstd",small.clone(),
    zstd_compress(small.clone(),1),small.length());
verdict("zstd",small.clone(),
    zstd_compress(small.clone(),22),small.length());
print("===Nox-FRAMES");
for i in range(0,plain_count) {{
    let plain=plain_at(i);
    let packed=brotli_compress(plain.clone(),5);
    print_hex(packed.take());
    let zpacked=zstd_compress(plain.clone(),7);
    print_hex(zpacked.take());
}}
print("===ORACLE-FRAMES");
let py_frames=Vector<string>();
{hex_py_brotli}
for i in range(0,py_frames.length()) {{
    let back=brotli_decompress(unhex(py_frames.at(i)));
    print_hex(back.take());
}}
let cli_frames=Vector<string>();
{hex_cli_zstd}
for i in range(0,cli_frames.length()) {{
    let back=zstd_decompress(unhex(cli_frames.at(i)));
    print_hex(back.take());
}}
print("===ERRORS");
let packed_result=brotli_compress(small.clone(),5);
let packed=packed_result.take();
let capped=brotli_decompress_capped(packed.clone(),
    small.length()-1);
print(capped.unwrap_err());
let exact=brotli_decompress_capped(packed.clone(),
    small.length());
let exact_value=exact.take();
print(ct_equal(move exact_value,small.clone()));
let zpacked_result=zstd_compress(small.clone(),3);
let zpacked=zpacked_result.take();
let zcapped=zstd_decompress_capped(zpacked.clone(),
    small.length()-1);
print(zcapped.unwrap_err());
let corrupt=packed.clone();
let flipped=(long long)corrupt.byte_at(3)^255;
corrupt.set_byte(3,(unsigned char)flipped);
let corrupt_result=brotli_decompress(corrupt.clone());
print(corrupt_result.is_err());
let truncated=packed.substring(0,packed.length()-2);
print_err(brotli_decompress(move truncated));
let trailing=packed.clone();
trailing.append("XYZ");
print_err(brotli_decompress(move trailing));
let ztrailing=zpacked.clone();
ztrailing.append("XYZ");
print_err(zstd_decompress(move ztrailing));
let ztruncated=zpacked.substring(0,zpacked.length()-2);
print_err(zstd_decompress(move ztruncated));
print_err(brotli_decompress(String()));
print_err(zstd_decompress(String()));
print_err(brotli_compress(small.clone(),12));
print_err(brotli_compress(small.clone(),-1));
print_err(zstd_compress(small.clone(),0));
print_err(zstd_compress(small.clone(),23));
print_err(compress_compress("brotli",small.clone(),99));
print_err(compress_compress("zstd",small.clone(),-5));
print_err(compress_decompress("brotli",packed.clone(),-1));
print_err(compress_compress("nope",small.clone(),-1));
print("===ARGON2");
{argon_calls}
let encoded=argon2_hash_encoded_with_salt(
    String.from("password"),String.from("somesalt"));
let encoded_value=encoded.take();
print(encoded_value.to_string());
let fresh=argon2_hash_encoded(String.from("hunter2"));
let fresh_value=fresh.take();
print_bool_result(argon2_verify_encoded(String.from("hunter2"),
    fresh_value.to_string()));
print_bool_result(argon2_verify_encoded(String.from("hunter3"),
    fresh_value.to_string()));
print_bool_result(argon2_verify_encoded(String.from("password"),
    "{argon_encoded_expected}"));
print_bool_result(argon2_verify_encoded(String.from("passwore"),
    "{argon_encoded_expected}"));
print("===ARGON2-ERRORS");
print_err(argon2_hash(String.from("pw"),
    String.from("short")));
print_err(argon2_hash_params(String.from("pw"),
    String.from("12345678"),0,32,1,32));
print_err(argon2_hash_params(String.from("pw"),
    String.from("12345678"),1,32,1,8));
print_err(argon2_hash_params(String.from("pw"),
    String.from("12345678"),1,2097152,1,32));
print_err(argon2_hash_params(String.from("pw"),
    String.from("12345678"),1,32,17,32));
print_err_bool(argon2_verify_encoded(String.from("pw"),
    "not-a-phc-string"));
print_err_bool(argon2_verify_encoded(String.from("pw"),
    "$argon2id$v=19$m=99999999,t=3,p=4$c2FsdA$aGFzaA"));
print_err_bool(argon2_verify_encoded(String.from("pw"),
    "$argon2i$v=19$m=32,t=1,p=1$c2FsdA$aGFzaA"));
print_err_bool(argon2_verify_encoded(String.from("pw"),
    "$argon2id$v=19$m=32,t=1,p=1$AAAA$AAAA"));
'''

exe = build("seam", src)
lines = run(exe) if exe else []
sections = {}
current = None
for line in lines:
    if line.startswith("==="):
        current = line[3:]
        sections[current] = []
    elif current:
        sections[current].append(line)

avail = sections.get("AVAILABLE", [])
check("available", avail[:5] == ["true"] * 5, repr(avail))
check("algorithms list",
      len(avail) > 6
      and avail[5] == "lz4,lz4-block,zlib,gzip,bz2,lzma,"
                      "brotli,zstd"
      and avail[6] == "none", repr(avail))

trip = sections.get("ROUNDTRIP", [])
check("roundtrips (5 plains x brotli/zstd + 4 levels)",
      trip == ["true"] * 14, repr(trip))

frames = sections.get("Nox-FRAMES", [])
check("Nox frames count", len(frames) == 2 * len(plains),
      repr(len(frames)))
for i, plain in enumerate(plains):
    if 2 * i + 1 >= len(frames):
        break
    bframe = bytes.fromhex(frames[2 * i])
    try:
        back = brotli.decompress(bframe)
    except Exception as e:  # noqa: BLE001
        back = f"error {e}".encode()
    check(f"python brotli decodes Nox frame {i}",
          back == plain, f"len {len(back)} vs {len(plain)}")
    zframe = bytes.fromhex(frames[2 * i + 1])
    rc, back = zstd_uncli(zframe)
    check(f"zstd CLI decodes Nox frame {i}",
          rc == 0 and back == plain,
          f"rc={rc} len {len(back)} vs {len(plain)}")

oracle = sections.get("ORACLE-FRAMES", [])
py_plain = [plain_small, plain_small, plain_oracle, b""]
for i, plain in enumerate(py_plain):
    got = oracle[i] if i < len(oracle) else ""
    check(f"Nox decodes python brotli frame {i}",
          got == plain.hex(), f"len {len(got) // 2}")
for i, plain in enumerate(cli_zstd_plain):
    at = len(py_plain) + i
    got = oracle[at] if at < len(oracle) else ""
    check(f"Nox decodes zstd CLI frame {i}",
          got == plain.hex(), f"len {len(got) // 2}")

errors = sections.get("ERRORS", [])
# cap, exact-ok, cap, corrupt-is-err, truncated, trailing,
# zstd trailing, zstd truncated, empty brotli, empty
# zstd, then bad levels/args are all err 22, unknown 22.
expected_errors = ["2", "true", "2", "true", "1", "1",
                   "1", "1", "1", "1",
                   "22", "22", "22", "22", "22", "22",
                   "22", "22"]
check("compression errors", errors == expected_errors,
      repr(errors))

argon = sections.get("ARGON2", [])
for i, expected in enumerate(argon_expected):
    got = argon[i] if i < len(argon) else ""
    check(f"argon2id raw vs libargon2 case {i}",
          got == expected, f"{got} vs {expected}")
check("argon2id encoded vs libargon2",
      len(argon) > 4 and argon[4] == argon_encoded_expected,
      repr(argon[4:5]))
check("argon2 verify fresh/wrong/oracle/wrong",
      argon[5:9] == ["true", "false", "true", "false"],
      repr(argon[5:9]))

aerrors = sections.get("ARGON2-ERRORS", [])
check("argon2 errors",
      aerrors == ["22", "22", "22", "22", "22",
                  "1", "22", "1", "1"],
      repr(aerrors))

# DT_NEEDED: seam user links the libraries, a program
# importing neither module links none of them.
if exe:
    libs = needed(exe)
    for soname in ("libbrotlienc.so.1", "libbrotlidec.so.1",
                   "libzstd.so.1"):
        check(f"DT_NEEDED {soname}", soname in libs,
              repr(libs))
    # Argon2 is dlopened (N37): absence must fail closed
    # with err 38, so it must NOT be a DT_NEEDED entry.
    check("argon2 dlopened, not DT_NEEDED",
          "libargon2.so.1" not in libs, repr(libs))
plain_exe = build("plain", 'print("hi");\n')
if plain_exe:
    run(plain_exe, audit=False)
    libs = needed(plain_exe)
    check("no seam DT_NEEDED without imports",
          not any("brotli" in x or "zstd" in x
                  or "argon2" in x for x in libs),
          repr(libs))

print(f"p6_seam: {checks - len(failures)}/{checks} PASS")
for failure in failures:
    print("FAIL", failure)
sys.exit(1 if failures else 0)
