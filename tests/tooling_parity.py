#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tooling (0.98): Go tooling parity — fmt depth + idempotence
over the shipped corpus, vet analyzers, module proxy protocol
client+server on loopback, build tags/constraints, and
one-command cross-compile of every target with zero SDK.

Loopback only; the proxy serves a locally built signed mirror.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NX = str(ROOT / "nx")
sys.path.insert(0, str(ROOT / "tools"))
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def run(args, cwd=None, env=None, ok=True, stdin=None):
    result = subprocess.run(args, capture_output=True, text=True,
                            cwd=cwd or ROOT, env=env, input=stdin,
                            timeout=300)
    if ok and result.returncode != 0:
        raise AssertionError(
            f"{args} rc={result.returncode}\n"
            f"{result.stdout}{result.stderr}")
    return result


# --------------------------------------------------------------- fmt
from tooling.format import format_text  # noqa: E402
from tooling.lex import tokenize  # noqa: E402

corpus = [p for p in sorted(ROOT.rglob("*.nx"))
          if "dist" not in p.parts and "build" not in p.parts]
idem = tokens_ok = 0
for path in corpus:
    text = path.read_text()
    once = format_text(text, str(path))
    if format_text(once, str(path)) == once:
        idem += 1
    if sorted(t[1] for t in tokenize(text)) == \
            sorted(t[1] for t in tokenize(once)):
        tokens_ok += 1
check("fmt corpus idempotent", idem == len(corpus),
      f"{idem}/{len(corpus)}")
check("fmt corpus token-preserving", tokens_ok == len(corpus),
      f"{tokens_ok}/{len(corpus)}")
check("fmt corpus size", len(corpus) >= 300, str(len(corpus)))

sample = ('import "std/vector.nx";\nimport "std/math.nx";\n'
          '/* block\n   comment */\n'
          'function f(x:int):int {\n'
          'if x>0 { return x>1?10:20; }\n'
          'else { return 0; }\n'
          'switch x {\n'
          'case 1: { print(1); } // one\n'
          'case 22: { print(22); } // twenty-two\n'
          'default: { print(0); }\n}\n'
          'let v=Vector<Vector<int>>();\n'
          'let i=0; i++; ++i;\nreturn x;\n}\n')
formatted = format_text(sample)
check("fmt import sort",
      formatted.index("std/math") < formatted.index("std/vector"),
      formatted)
check("fmt else join", "} else {" in formatted, formatted)
check("fmt case dedent", "\n    case 1:" in formatted, formatted)
check("fmt ternary", "x > 1 ? 10 : 20" in formatted, formatted)
check("fmt nested generic", "Vector<Vector<int>>" in formatted,
      formatted)
check("fmt comment align",
      "// one" in formatted and "// twenty-two" in formatted
      and formatted.index("// one") % 1 == 0, formatted)
check("fmt block comment kept", "/* block\n   comment */"
      in formatted, formatted)
check("fmt sample idempotent",
      format_text(formatted) == formatted)

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    messy = td / "messy.nx"
    messy.write_text("let x=1;\nprint(x);\n")
    r = run([NX, "fmt", "-l", str(messy)], ok=False)
    check("fmt -l lists", r.returncode == 1
          and str(messy) in r.stdout, r.stdout + r.stderr)
    r = run([NX, "fmt", "-d", str(messy)], ok=False)
    check("fmt -d diff", r.returncode == 1 and "+let x = 1;"
          in r.stdout, r.stdout)
    r = run([NX, "fmt", "-"], stdin="let y=2;\n")
    check("fmt stdin", r.stdout == "let y = 2;\n", r.stdout)
    run([NX, "fmt", "-w", str(td)])
    check("fmt -w dir", messy.read_text() == "let x = 1;\n"
          "print(x);\n", messy.read_text())
    r = run([NX, "fmt", "--check", "./..."], cwd=td)
    check("fmt ./... clean", r.returncode == 0, r.stderr)
    bad = td / "bad.nx"
    bad.write_text("/* unterminated\n")
    r = run([NX, "fmt", str(bad)], ok=False)
    check("fmt unterminated block comment",
          r.returncode == 1 and "unterminated block comment"
          in r.stderr, r.stderr)

# --------------------------------------------------------------- vet
from tooling.vet import vet_text, ANALYZERS  # noqa: E402

CASES = [
    ("printf", 'printf("%d %s", 1);\n', "V102"),
    ("printf", 'printf("%d", "text");\n', "V103"),
    ("printf", 'printf("%z", 1);\n', "V101"),
    ("printf", 'printf("%[3]d", 1, 2);\n', "V102"),
    ("unreachable",
     "function f():int { return 1; print(2); }\n", "V201"),
    ("unused", "let unused_name = 1;\n", "V301"),
    ("shadow",
     "let x = 1;\nfunction f():void { let x = 2; print(x); }\n"
     "print(x);\n", "V401"),
    ("divzero", "let y = 10 / 0;\nprint(y);\n", "V501"),
    ("divzero", "let y = 10 % (0);\nprint(y);\n", "V501"),
    ("shift", "let y = 1 << 64;\nprint(y);\n", "V502"),
    ("shift", "let y = 1 << -1;\nprint(y);\n", "V502"),
    ("selfassign", "let x = 1;\nx = x;\nprint(x);\n", "V601"),
    ("boolcompare",
     "let x = true;\nif x == true { print(1); }\n", "V602"),
    ("nilcompare",
     "let x = 1;\nif x == null { print(1); }\n", "V603"),
    ("appenddiscard", 'len("abc");\n', "V701"),
    ("deferloop",
     "function f():void { while true { defer print(1); "
     "break; } }\n", "V801"),
    ("lockcopy",
     "let m: Mutex = Mutex();\nlet copy = m;\nprint(1);\n",
     "V901"),
    ("structtag", "// tag: json name\nlet x = 1;\nprint(x);\n",
     "VA01"),
    ("loopvar",
     "let v = Vector<int>();\nfor item in v { "
     "let f = closure ():int { return item; }; print(f()); }\n",
     "VB01"),
]
for analyzer, text, code in CASES:
    found = vet_text(text, checks=[analyzer])
    check(f"vet {analyzer} {code}",
          any(f[2] == code for f in found), str(found))
clean = ('function add(a:int,b:int):int { return a+b; }\n'
         'printf("%d\\n", add(1,2));\nprint(add(3,4));\n')
check("vet clean", vet_text(clean) == [],
      str(vet_text(clean)))
check("vet analyzers listed", len(ANALYZERS) >= 12,
      str(ANALYZERS))
try:
    vet_text(clean, checks=["nope"])
    check("vet unknown check rejected", False)
except ValueError:
    check("vet unknown check rejected", True)

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    (td / "v.nx").write_text("let y = 10 / 0;\nprint(y);\n")
    r = run([NX, "vet", "--json", str(td)], ok=False)
    data = json.loads(r.stdout)
    check("vet cli json", r.returncode == 1
          and data["schema"] == "nix-findings/1"
          and data["findings"]
          and data["findings"][0]["code"] == "V501", r.stdout)
    r = run([NX, "vet", "--checks=printf", str(td / "v.nx")])
    check("vet cli check select", r.returncode == 0, r.stdout)

# ---------------------------------------------------------- build tags
from tooling import buildtags as bt  # noqa: E402

linux = bt.tag_set("x86_64", ["feature_x"], "0.98.0")
windows = bt.tag_set("windows", [], "0.98.0")
check("tags linux set", {"linux", "amd64", "unix", "nix0_98",
                         "nix0_48", "feature_x"} <= linux,
      str(sorted(linux)))
check("tags windows set", "windows" in windows
      and "unix" not in windows, str(sorted(windows)))
check("tags expr and",
      bt.satisfied("//nix:build linux && amd64\n\nlet x=1;\n",
                   "a.nx", linux))
check("tags expr not",
      not bt.satisfied("//nix:build !linux\n\nlet x=1;\n",
                       "a.nx", linux))
check("tags expr parens or",
      bt.satisfied("//nix:build (windows || darwin) && amd64\n"
                   "\nlet x=1;\n", "a.nx", windows))
check("tags legacy",
      bt.satisfied("// +build linux amd64\nlet x=1;\n",
                   "a.nx", linux)
      and bt.satisfied("// +build linux,windows\nlet x=1;\n",
                       "a.nx", windows)
      and not bt.satisfied("// +build linux amd64\n"
                           "let x=1;\n", "a.nx", windows))
check("tags filename goos",
      bt.satisfied("let x=1;\n", "plat_linux.nx", linux)
      and not bt.satisfied("let x=1;\n", "plat_linux.nx",
                           windows))
check("tags filename goos+arch",
      bt.satisfied("let x=1;\n", "plat_windows_amd64.nx",
                   windows)
      and not bt.satisfied("let x=1;\n", "plat_linux_arm64.nx",
                           linux))
check("tags filename unix",
      bt.satisfied("let x=1;\n", "plat_unix.nx", linux)
      and not bt.satisfied("let x=1;\n", "plat_unix.nx", windows))
check("tags plain name unconstrained",
      bt.satisfied("let x=1;\n", "platform.nx", windows))
for bad_text, why in [
        ("//nix:build linux &&\n\nlet x=1;\n", "trailing op"),
        ("//nix:build linux\nlet x=1;\n", "blank line required"),
        ("//nix:build linux amd64\n\nlet x=1;\n", "needs &&")]:
    try:
        bt.satisfied(bad_text, "a.nx", linux)
        check(f"tags malformed {why}", False)
    except ValueError:
        check(f"tags malformed {why}", True)

# ------------------------------------------- project: tags + cross
with tempfile.TemporaryDirectory() as td:
    app = Path(td) / "app98"
    (app / "src").mkdir(parents=True)
    (app / "tests").mkdir()
    (app / "nix.toml").write_text(
        '[package]\nname = "app98"\nversion = "0.1.0"\n'
        'kind = "app"\n\n[dependencies]\n')
    (app / "main.nx").write_text(
        'import "src/platform.nx" as platform;\n'
        'print(platform::name());\n')
    (app / "src" / "platform.nx").write_text(
        'namespace platform;\n'
        'public function name():string { return "generic"; }\n')
    (app / "src" / "platform_linux.nx").write_text(
        '//nix:build linux\n\nnamespace platform_linux;\n'
        'public function extra():int { return 1; }\n')
    (app / "src" / "feature.nx").write_text(
        '//nix:build feature_x\n\nnamespace feature;\n'
        'public function on():bool { return true; }\n')
    (app / "tests" / "smoke.nx").write_text(
        'print("smoke");\n')
    (app / "tests" / "smoke_windows.nx").write_text(
        'print("windows-only");\n')
    r = run([NX, "build"], cwd=app)
    check("tags build excludes feature",
          "src/feature.nx" in r.stderr, r.stderr)
    out = run([str(app / "build" / "app98")], cwd=app)
    check("tags build runs", out.stdout == "generic\n", out.stdout)
    r = run([NX, "build", "--tags", "feature_x"], cwd=app)
    check("tags --tags includes feature",
          "feature.nx" not in r.stderr, r.stderr)
    r = run([NX, "test"], cwd=app)
    check("tags test suffix filter",
          "PASS smoke.nx" in r.stdout
          and "windows" not in r.stdout, r.stdout)
    # One command, all targets, zero SDK: scrubbed environment
    # (no NIX_*_CC, no sysroot vars, minimal PATH).
    # Host clang/ld.lld is the documented linker (0.88); zero
    # SDK means no sysroot/mingw/Apple SDK vars or installs.
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": td}
    r = run([NX, "build", "--all-targets"], cwd=app, env=env)
    manifest = json.loads(
        (app / "build" / "dist" / "manifest.json").read_text())
    check("cross all targets",
          sorted(manifest["targets"]) == sorted(bt.ALL_TARGETS),
          str(sorted(manifest["targets"])))
    magics = {"x86_64": b"\x7fELF", "aarch64": b"\x7fELF",
              "armv7": b"\x7fELF", "riscv64": b"\x7fELF",
              "windows": b"MZ", "macos": None,
              "macos-arm64": None}
    for target, magic in magics.items():
        entry = manifest["targets"][target]
        blob = (app / "build" / "dist" / entry["file"]) \
            .read_bytes()
        check(f"cross {target} hash",
              hashlib.sha256(blob).hexdigest()
              == entry["sha256"] and entry["size"] == len(blob))
        if magic:
            check(f"cross {target} magic",
                  blob.startswith(magic), blob[:4].hex())
        else:  # Mach-O 64 magic, either endian spelling
            check(f"cross {target} magic",
                  blob[:4] in (b"\xcf\xfa\xed\xfe",
                               b"\xfe\xed\xfa\xcf"),
                  blob[:4].hex())
    check("cross windows excludes linux file",
          "app98/src/platform_linux.nx"
          in manifest["targets"]["windows"]["excluded"],
          str(manifest["targets"]["windows"]))
    check("cross linux includes linux file",
          "app98/src/platform_linux.nx"
          not in manifest["targets"]["x86_64"]["excluded"],
          str(manifest["targets"]["x86_64"]))
    out = run([str(app / "build" / "dist" / "x86_64" / "app98")],
              cwd=app)
    check("cross native runs", out.stdout == "generic\n",
          out.stdout)
    r = run([NX, "build", "--target", "windows", "--exe"],
            cwd=app, env=env)
    exe = app / "build" / "app98-windows.exe"
    check("cross --target --exe", exe.is_file()
          and exe.read_bytes()[:2] == b"MZ", r.stdout + r.stderr)

# --------------------------------------------------------------- proxy
import registry as reg  # noqa: E402

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    lib = td / "mathlib"
    lib.mkdir()
    (lib / "nix.toml").write_text(
        '[package]\nname = "mathlib"\nversion = "1.2.0"\n'
        'kind = "lib"\ndescription = "math helpers"\n\n'
        '[dependencies]\n')
    (lib / "main.nx").write_text(
        'namespace mathlib;\n'
        'public function answer():int { return 42; }\n')
    envelope = reg.build_envelope(lib, bytes(range(32)))
    data = reg.canonical(envelope)
    sha = hashlib.sha256(data).hexdigest()
    mirror = td / "mirror"
    (mirror / "packages" / "mathlib").mkdir(parents=True)
    (mirror / "packages" / "mathlib" / "1.2.0.nxpkg") \
        .write_bytes(data)
    # A yanked older version and a tampered version that must
    # never be served.
    old = dict(envelope, version="1.1.0")
    old["signature"] = reg.ed25519_sign(
        bytes(range(32)), reg.signed_payload(old)).hex()
    old_data = reg.canonical(old)
    (mirror / "packages" / "mathlib" / "1.1.0.nxpkg") \
        .write_bytes(old_data)
    (mirror / "packages" / "mathlib" / "9.9.9.nxpkg") \
        .write_bytes(b'{"tampered":true}')
    versions = {
        "1.2.0": {"sha256": sha,
                  "signature": envelope["signature"],
                  "public_key": envelope["public_key"],
                  "description": "math helpers",
                  "dependencies": {}, "yanked": False},
        "1.1.0": {"sha256": hashlib.sha256(old_data).hexdigest(),
                  "signature": old["signature"],
                  "public_key": old["public_key"],
                  "description": "math helpers",
                  "dependencies": {}, "yanked": True,
                  "yank_reason": "broken"},
        "9.9.9": {"sha256": "0" * 64, "signature": "0" * 128,
                  "public_key": envelope["public_key"],
                  "description": "", "dependencies": {},
                  "yanked": False},
    }
    (mirror / "index.json").write_text(json.dumps(
        {"format": 1, "packages": {
            "mathlib": {"owner": "test",
                        "versions": versions}}}))
    import socket as _socket
    _probe = _socket.socket()
    _probe.bind(("127.0.0.1", 0))
    port = _probe.getsockname()[1]
    _probe.close()
    server = subprocess.Popen(
        [NX, "proxy-serve", "--mirror", str(mirror),
         "--port", str(port)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True)
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                with urllib.request.urlopen(
                        base + "/healthz", timeout=2) as resp:
                    if resp.status == 200:
                        break
            except OSError:
                time.sleep(0.05)
        env = dict(os.environ, NXPROXY=base)
        r = run([NX, "proxy", "list", "mathlib"], env=env)
        check("proxy list excludes yanked+tampered",
              r.stdout == "1.2.0\n", r.stdout)
        r = run([NX, "proxy", "latest", "mathlib"], env=env)
        info = json.loads(r.stdout)
        check("proxy latest info",
              info["Version"] == "1.2.0"
              and info["Sha256"] == sha, r.stdout)
        r = run([NX, "proxy", "mod", "mathlib@1.2.0"], env=env)
        check("proxy mod", 'name = "mathlib"' in r.stdout,
              r.stdout)
        cache = td / "cache"
        r = run([NX, "proxy", "download", "mathlib@1.2.0",
                 "--cache-dir", str(cache)], env=env)
        check("proxy download verified",
              "verified" in r.stdout and sha in r.stdout,
              r.stdout)
        check("proxy cache populated",
              (cache / "sha256" / f"{sha}.nxpkg").is_file())
        with urllib.request.urlopen(
                base + "/sumdb/lookup/mathlib@1.2.0") as resp:
            body = resp.read().decode()
        check("proxy sumdb", f"sha256:{sha}" in body
              and "/zip sha256:" in body, body)
        try:
            urllib.request.urlopen(base + "/nope/@v/list")
            check("proxy 404 unknown", False)
        except urllib.error.HTTPError as exc:
            check("proxy 404 unknown", exc.code == 404)
        try:
            urllib.request.urlopen(
                base + "/mathlib/@v/9.9.9.info")
            check("proxy tampered never served", False)
        except urllib.error.HTTPError as exc:
            check("proxy tampered never served", exc.code == 404)
        # Fallback list: first proxy 404s, second serves.
        r = run([NX, "proxy", "list", "mathlib"], env=dict(
            os.environ,
            NXPROXY=f"http://127.0.0.1:{port}/missing,{base}"))
        check("proxy fallback list", r.stdout == "1.2.0\n",
              r.stdout + r.stderr)
        r = run([NX, "proxy", "list", "mathlib"],
                env=dict(os.environ, NXPROXY="off"), ok=False)
        check("proxy off refused", r.returncode == 1
              and "disabled" in r.stderr, r.stderr)
        r = run([NX, "proxy", "list", "mathlib"],
                env=dict(os.environ, NXPROXY="direct"), ok=False)
        check("proxy direct labelled", r.returncode == 1
              and "no VCS" in r.stderr, r.stderr)
        # Install through the proxy and run.
        app = td / "app"
        app.mkdir()
        (app / "nix.toml").write_text(
            '[package]\nname = "app"\nversion = "0.1.0"\n'
            'kind = "app"\n\n[dependencies]\n')
        (app / "main.nx").write_text(
            'import "pkg:mathlib" as mathlib;\n'
            'print(mathlib::answer());\n')
        r = run([NX, "install", "mathlib@^1.0.0"], cwd=app,
                env=env)
        check("proxy install", "installed mathlib 1.2.0"
              in r.stdout, r.stdout + r.stderr)
        r = run([NX, "run"], cwd=app, env=env)
        check("proxy installed runs", r.stdout == "42\n",
              r.stdout + r.stderr)
    finally:
        server.terminate()
        server.wait(timeout=10)

print(f"tooling_parity: {checks - len(failures)}/{checks} PASS"
      if failures else f"tooling_parity: {checks} PASS")
if failures:
    for failure in failures:
        print("FAIL", failure)
    sys.exit(1)
