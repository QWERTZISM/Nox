#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 28 tranche G: security audit regression suite.

Covers the confirmed findings fixed in tranche G:
- safe-callable raw substrate helpers (synci_*/global
  atomic_add) validate forged; ctxi_*/async payload
  helpers became module-private in item 29 and are now
  compile-time unknown from importing modules,
  stale, out-of-bounds and wrong-type addresses against
  the seam substrate registry and panic (exit 101)
  instead of segfaulting or writing arbitrary memory;
  genuine sync/context/async/global flows still work;
- async_spawn_words is no longer a free function;
- PyHeaders.to_text drops unframable headers (CRLF
  header/response splitting through the web path);
- signed-cookie sessions carry a server-side expiry and
  legacy no-expiry cookies are rejected;
- scrypt total-work and encoded-length caps;
- release.py never archives local secret files;
- registry envelope rejects Windows-spelled traversal.
Cache-ownership (wasm/libc) is covered by construction
in bridge.c/libc_link.c and exercised indirectly by the
wasm/libc suites; a second user cannot be simulated in
this harness, so no fake check is claimed for it.

Local only; nothing published.  Sources are written at
the tree root (std imports resolve relative to the entry
file) and removed afterwards.
"""
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = str(ROOT / "nxc-self")
checks = 0
failures = []
areas = {}


def check(area, name, ok, detail=""):
    global checks
    checks += 1
    a = areas.setdefault(area, [0, 0])
    if ok:
        a[0] += 1
    else:
        a[1] += 1
        failures.append(f"{area}/{name}: {detail}")
        print(f"FAIL {area}/{name}: {detail}")


SRC = ROOT / "item28g_tmp.nx"


def build_run(tmp, src, timeout=30):
    SRC.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run([SELF, "build", str(SRC), "-O2",
                        "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=240, cwd=ROOT)
    if r.returncode != 0:
        return r, None
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout)
    return r, q


def expect(tmp, area, name, src, stdout, rc=0):
    r, q = build_run(tmp, src)
    if q is None:
        check(area, name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    check(area, name,
          q.returncode == rc and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:200]!r} want rc={rc} {stdout!r}")


def expect_panic(tmp, area, name, src):
    # Forged substrate access must panic (101), never
    # segfault (-11) or succeed.
    r, q = build_run(tmp, src)
    if q is None:
        check(area, name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    check(area, name, q.returncode == 101,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:200]!r} want rc=101")


def expect_reject(tmp, area, name, src):
    # Item 29: module-private substrate helpers are not
    # callable from importing modules at all.
    SRC.write_text(src)
    r = subprocess.run([SELF, "check", str(SRC)],
                       capture_output=True, text=True,
                       timeout=240, cwd=ROOT)
    check(area, name, r.returncode != 0,
          f"accepted: {src[:80]!r}")


SYNC = 'import "std/sync.nx";\n'
CTX = 'import "std/context.nx";\n'
ASYNC = 'import "std/async.nx";\n'
WEB = 'import "std/web/context.nx";\n'
JWT = 'import "std/jwt.nx";\n'


def substrate(tmp):
    expect_panic(tmp, "substrate", "synci-word-forged",
                 SYNC + "print(synci_word(4096,0));\n")
    expect_panic(tmp, "substrate", "synci-set-word-forged",
                 SYNC + "synci_set_word(4096,0,12345);\n"
                        "print(1);\n")
    expect_panic(tmp, "substrate", "synci-word-oob",
                 SYNC + "let s=synci_state_new(2);\n"
                        "print(synci_word(s,16));\n")
    expect_panic(tmp, "substrate", "synci-box-type-confusion",
                 SYNC + 'let slot=synci_box_new<String>'
                        '(String.from("x"));\n'
                        "let bad=synci_box_fabricate"
                        "<long long>(slot);\n"
                        "print(bad.is_some());\n")
    expect_panic(tmp, "substrate", "synci-box-double-claim",
                 SYNC + "let slot=synci_box_new<long long>(7);\n"
                        "let a=synci_box_fabricate"
                        "<long long>(slot);\n"
                        "let b=synci_box_fabricate"
                        "<long long>(slot);\n"
                        "print(a.is_some(),b.is_some());\n")
    expect(tmp, "substrate", "synci-genuine", SYNC + """
let s=synci_state_new(3);
synci_set_word(s,8,424242);
print(synci_word(s,8));
let slot=synci_box_new<String>(String.from("hello"));
let box=synci_box_fabricate<String>(slot);
print(box.is_some());
let v=box.take(); print(v.to_string());
let m=Mutex<long long>.new(41);
print(m.lock());
print(m.unlock());
let c=m.clone(); print(c.strong_count()>=2);
""", "424242\ntrue\nhello\n0\n0\ntrue\n")
    expect_reject(tmp, "substrate", "ctxi-word-forged-private",
                 CTX + "print(ctxi_word(4096,0));\n")
    expect_reject(tmp, "substrate", "ctxi-incref-forged-private",
                 CTX + "ctxi_incref(4096);\nprint(1);\n")
    expect_reject(tmp, "substrate", "ctxi-box-type-confusion-private",
                 CTX + 'let slot=ctxi_box_new<String>'
                       '(String.from("x"));\n'
                       "let bad=ctxi_box_fabricate"
                       "<long long>(slot);\n"
                       "print(bad.is_some());\n")
    expect(tmp, "substrate", "context-genuine", CTX + """
let pair=context_with_cancel(context_background());
let child=context_with_value(pair.ctx.clone(),"k","v");
let got=child.value_or("k","none");
print(got.to_string());
print(pair.cancel.cancel());
print(child.is_done());
""", "v\ntrue\ntrue\n")
    expect_reject(tmp, "substrate", "async-payload-forged-private",
                 ASYNC + "let v=async_payload_take"
                         "<long long>(4096);\nprint(v);\n")
    expect_reject(tmp, "substrate", "async-payload-wrong-type-private",
                 ASYNC + "let slot=async_payload_slot"
                         "<String>();\n"
                         "let v=async_payload_take"
                         "<long long>(slot);\nprint(v);\n")
    expect(tmp, "substrate", "async-genuine", ASYNC + """
let ch=AsyncChannel<long long>(1);
print(ch.try_send(42));
let got=ch.try_recv();
print(got.is_ok());
if got.is_ok() {print(got.take());}
let runtime=AsyncRuntime();
let ch2=AsyncChannel<String>(0);
let a=runtime.spawn(closure once [copy ch2:AsyncChannel<String>]():void {
    let rc=ch2.send(String.from("ping"));
});
let b=runtime.spawn(closure once [copy ch2:AsyncChannel<String>]():void {
    let g=ch2.recv();
    if g.is_ok() {let s=g.take(); print(s.to_string());}
});
print(runtime.run());
""", "0\ntrue\n42\nping\n0\n")
    # async_spawn_words must not exist as a free function.
    SRC.write_text(ASYNC + "print(async_spawn_words"
                           "(4096,0,0,0,0,64));\n")
    r = subprocess.run([SELF, "check", str(SRC)],
                       capture_output=True, text=True,
                       timeout=240, cwd=ROOT)
    check("substrate", "async-spawn-words-not-free",
          r.returncode != 0, "free async_spawn_words accepted")
    expect_panic(tmp, "substrate", "coveri-atomic-forged",
                 'import "std/coverage.nx";\n'
                 "print(coveri_atomic_add(4096,1));\n")
    expect(tmp, "substrate", "coveri-atomic-genuine",
           'import "std/coverage.nx";\n'
           "let addr=coveri_slot_addr();\n"
           "print(coveri_atomic_add(addr,0));\n", "0\n")


def headers_session(tmp):
    expect(tmp, "headers", "crlf-dropped", WEB + r"""
let h=PyHeaders();
h.add("X-Good","ok");
h.add("X-Bad","ok\r\nInjected: yes\r\n\r\nBODY");
h.add("Bad Name","v");
let text=h.to_text();
print(text.length());
print(text.find("Injected")<0);
print(text.find("X-Good: ok")==0);
let stored=h.get("x-bad");
print(stored.is_some());
""", "12\ntrue\ntrue\ntrue\n")
    expect(tmp, "session", "expiry-roundtrip", WEB + r"""
let ctx=WebContext(String.from("GET"),String.from("/"),
    String(),PyHeaders(),String(),String());
ctx.set_session("s3cret","user=7",3600);
let cookie=ctx.response_headers.get("set-cookie");
print(cookie.is_some());
""", "true\n")
    # The check above only proves a cookie is set; the
    # expiry/legacy behaviour is exercised by feeding
    # crafted cookies back through session().
    expect(tmp, "session", "expired-and-legacy-rejected",
           WEB + r"""
function ctx_with_cookie(value:string):WebContext {
    let headers=PyHeaders();
    let cookie=String.from("nix_session=");
    cookie.append(value);
    headers.add("Cookie",cookie.to_string());
    return WebContext(String.from("GET"),String.from("/"),
        String(),move headers,String(),String());
}
// Legacy cookie: payload signed without expiry (the old
// format) must be rejected even with a valid HMAC.
let legacy=web_session_encode("s3cret","user=7");
let c1=ctx_with_cookie(legacy.to_string());
let s1=c1.session("s3cret");
print(s1.is_none());
// Expired v1 cookie: valid HMAC, past expiry.
let expired=web_session_encode("s3cret","v1:1000:user=7");
let c2=ctx_with_cookie(expired.to_string());
let s2=c2.session("s3cret");
print(s2.is_none());
// Live v1 cookie far in the future.
let live=web_session_encode("s3cret","v1:4102444800:user=7");
let c3=ctx_with_cookie(live.to_string());
let got=c3.session("s3cret");
print(got.is_some());
if got.is_some() {let p=got.take(); print(p.to_string());}
// Wrong secret.
let c4=ctx_with_cookie(live.to_string());
let s4=c4.session("wrong");
print(s4.is_none());
""", "true\ntrue\ntrue\nuser=7\ntrue\n")


def scrypt_caps(tmp):
    expect(tmp, "scrypt", "genuine-and-caps", JWT + r"""
let encoded=scrypt_hash_encoded_with_salt(
    String.from("pw"),String.from("salt1234salt1234"),
    1024,8,1,32);
let value=encoded.take();
let ok=scrypt_verify_encoded(String.from("pw"),
                             value.to_string());
print(ok.unwrap());
// Crafted huge-p encoded hash: rejected by the
// total-work cap before doing the work (err 22).
let crafted=scrypt_verify_encoded(String.from("pw"),
    "$scrypt$n=16,r=1,p=1048576$c2FsdA$aGFzaA");
print(crafted.is_err(),crafted.unwrap_err());
// Oversized encoded text rejected.
let big=String();
for i in range(0,2000) {big.append("a");}
let huge=scrypt_verify_encoded(String.from("pw"),
                               big.to_string());
print(huge.is_err());
""", "true\ntrue 22\ntrue\n")


def python_side():
    # release.py secret exclusions, on a dummy tree.
    spec = importlib.util.spec_from_file_location(
        "release_mod", ROOT / "release.py")
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            for name in ["keep.nx", ".env", ".env.local",
                         "key.pem", "id_rsa", "credentials.json",
                         "cert.p12"]:
                (base / name).write_text("x")
            (base / "sub").mkdir()
            (base / "sub" / "also.nx").write_text("x")
            (base / "sub" / ".env").write_text("x")
            old_root = mod.ROOT
            mod.ROOT = base
            try:
                found = {str(p) for p in mod.sources()}
            finally:
                mod.ROOT = old_root
        check("release", "secret-files-excluded",
              found == {"keep.nx", "sub/also.nx"},
              f"sources={sorted(found)}")
    except Exception as exc:  # noqa: BLE001
        check("release", "secret-files-excluded", False,
              f"{type(exc).__name__}: {exc}")

    # Registry envelope Windows-spelled traversal.
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import registry as reg
        bad = ["C:/evil.nx", "..\\evil.nx", "src\\evil.nx",
               "/abs.nx", "src/../evil.nx", "src//evil.nx",
               "./evil.nx", "src/./evil.nx"]
        good = ["src/foo.nx", "nix.toml", "src/deep/mod.nx"]
        seed = bytes(range(32))

        def envelope_bytes(paths):
            files = {"main.nx": "print(1);\n"}
            for path in paths:
                files[path] = "print(2);\n"
            env = {"format": 1, "name": "demo",
                   "version": "1.0.0", "kind": "lib",
                   "description": "", "dependencies": {},
                   "files": files, "api": [],
                   "public_key":
                       reg.ed25519_public_key(seed).hex()}
            env["signature"] = reg.ed25519_sign(
                seed, reg.signed_payload(env)).hex()
            return reg.canonical(env)

        results = {}
        for path in bad + good:
            try:
                reg.verify_envelope(envelope_bytes([path]))
                results[path] = "ok"
            except Exception as exc:  # noqa: BLE001
                results[path] = f"{type(exc).__name__}: {exc}"
        bad_rejected = all(
            results[path] != "ok"
            and "unsafe file path" in results[path]
            for path in bad)
        check("registry", "windows-traversal-rejected",
              bad_rejected, f"results={results}")
        good_ok = all(results[path] == "ok" for path in good)
        check("registry", "legit-paths-accepted", good_ok,
              f"results={results}")
    except Exception as exc:  # noqa: BLE001
        check("registry", "windows-traversal-rejected", False,
              f"{type(exc).__name__}: {exc}")


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        substrate(tmp)
        headers_session(tmp)
        scrypt_caps(tmp)
    python_side()
    if SRC.exists():
        SRC.unlink()
    total_pass = sum(a[0] for a in areas.values())
    total_fail = sum(a[1] for a in areas.values())
    for area in sorted(areas):
        a = areas[area]
        print(f"area {area}: pass={a[0]} fail={a[1]}")
    print(f"item28g_security: {total_pass} pass, "
          f"{total_fail} fail, 0 skip")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
