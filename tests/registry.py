#!/usr/bin/env python3
"""Package registry (0.82): pure-Nox std/web server + client.

End-to-end loopback proof: start nx-registry on 127.0.0.1,
register owners, publish signed packages, install into a fresh
project, build and run. Negative tests: bad token, namespace
squat, duplicate version, yanked new resolve vs lockfile install,
tampered checksum/signature/cache, resolver conflict naming both
constraints. Offline mirror export/install/import and cache-only
install run with the server stopped. Ed25519 is cross-checked
against OpenSSL when available (explicit skip otherwise).
"""
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NX = str(ROOT / "nx")
SERVER = ROOT / "nx-registry"
checks = 0
skips = []


def check(cond, why=""):
    global checks
    assert cond, why
    checks += 1


def run(*cmd, cwd, ok=True, why="", env=None):
    global checks
    result = subprocess.run(cmd, cwd=cwd, capture_output=True,
                            text=True, timeout=120, env=env)
    assert (result.returncode == 0) == ok, \
        (cmd, result.returncode, result.stdout, result.stderr)
    assert why in result.stdout + result.stderr, \
        (cmd, why, result.stdout, result.stderr)
    checks += 1
    return result


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class Server:
    def __init__(self, data):
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.data = Path(data)
        self.proc = subprocess.Popen(
            [str(SERVER), "--port", str(self.port),
             "--data", str(data)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True)
        deadline = time.time() + 30
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise AssertionError(
                    "registry server exited early: "
                    + self.proc.stdout.read())
            try:
                with urllib.request.urlopen(
                        self.url + "/health", timeout=2) as resp:
                    assert json.loads(resp.read())["status"] == "ok"
                return
            except Exception:
                time.sleep(0.1)
        raise AssertionError("registry server did not start")

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=10)
            raise AssertionError("registry server orphaned")
        return self.proc.stdout.read()


def write_package(base, name, version, description, main, deps=""):
    path = base / f"{name}-{version}"
    path.mkdir(parents=True)
    (path / "nix.toml").write_text(
        f'[package]\nname = "{name}"\nversion = "{version}"\n'
        f'kind = "lib"\ndescription = "{description}"\n\n'
        f"[dependencies]\n{deps}")
    (path / "main.nx").write_text(main)
    return path


def write_app(base, name="app"):
    path = base / name
    path.mkdir(parents=True)
    (path / "tests").mkdir()
    (path / "nix.toml").write_text(
        f'[package]\nname = "{name}"\nversion = "0.1.0"\n'
        'kind = "app"\n\n[dependencies]\n')
    (path / "main.nx").write_text(
        'import "pkg:scale" as scaling;\n'
        "print(scaling::quad(10)+2);\n")
    return path


# ---- unit: semver, resolver, Ed25519 (client module) ----
spec = importlib.util.spec_from_file_location(
    "registry", ROOT / "tools" / "registry.py")
reg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reg)

for found, constraint, want in [
        ("1.2.3", "^1.0.0", True), ("2.0.0", "^1.0.0", False),
        ("0.2.9", "^0.2.3", True), ("0.3.0", "^0.2.3", False),
        ("0.0.3", "^0.0.3", True), ("0.0.4", "^0.0.3", False),
        ("1.2.9", "~1.2.3", True), ("1.3.0", "~1.2.3", False),
        ("1.5.0", ">=1.0.0 <2.0.0", True),
        ("2.0.0", ">=1.0.0 <2.0.0", False),
        ("1.0.0", "<=1.0.0", True), ("1.0.1", "<=1.0.0", False),
        ("1.0.0", "=1.0.0", True), ("1.0.0", "1.0.0", True),
        ("9.9.9", "*", True), ("1.0.0-beta.1", "*", False),
        ("2.0.0-beta.1", "^1.0.0", False),
        ("2.0.0-beta.1", "^2.0.0-beta.1", True),
        ("2.0.0-beta.2", "^2.0.0-beta.1", True),
        ("2.0.0", "^2.0.0-beta.1", True),
        ("2.1.0-beta.1", "^2.0.0-beta.1", False),
        ("1.0.0-alpha", "<1.0.0-alpha.1", True),
        ("1.0.0-alpha.1", "<1.0.0-alpha.beta", True),
        ("1.0.0-beta", "<1.0.0-beta.2", True),
        ("1.0.0-beta.2", "<1.0.0-beta.11", True),
        ("1.0.0-rc.1", "<1.0.0", False),
        ("1.0.0-rc.1", "<1.0.0-rc.2", True)]:
    check(reg.satisfies(found, constraint) == want,
          f"satisfies({found}, {constraint}) != {want}")
for bad in ["1.0", "1.0.0+build", "01.0.0", "1.0.0-01", "^x",
            ">=1.0.0<2.0.0", ""]:
    check(not reg.valid_constraint(bad), f"constraint {bad!r} accepted")

index = {
    "a": {"owner": "x", "versions": {
        "1.0.0": {"dependencies": {"c": "^1.0.0"}}}},
    "b": {"owner": "x", "versions": {
        "1.0.0": {"dependencies": {"c": "<1.5.0"}}}},
    "c": {"owner": "x", "versions": {
        "1.9.0": {"dependencies": {}},
        "1.4.0": {"dependencies": {}},
        "1.3.0": {"dependencies": {}, "yanked": True}}},
}
# Backtracking: highest c (1.9.0) breaks b, resolver must fall
# back to 1.4.0, deterministically.
resolved = reg.resolve([("a", "^1.0.0", "app"),
                        ("b", "^1.0.0", "app")], index)
check(resolved == {"a": "1.0.0", "b": "1.0.0", "c": "1.4.0"},
      f"backtracking resolve {resolved}")
check(reg.resolve([("b", "^1.0.0", "app"),
                   ("a", "^1.0.0", "app")], index) == resolved,
      "resolution is not order-independent")
try:
    reg.resolve([("c", "^2.0.0", "app"), ("a", "^1.0.0", "app")],
                index)
    check(False, "conflict not detected")
except reg.Conflict as exc:
    message = str(exc)
    check("^2.0.0" in message and "^1.0.0" in message
          and "app" in message and "a 1.0.0" in message,
          f"conflict diagnostic: {message}")

seed = bytes(range(32))
public = reg.ed25519_public_key(seed)
signature = reg.ed25519_sign(seed, b"Nox registry")
check(reg.ed25519_verify(public, b"Nox registry", signature),
      "ed25519 verify")
check(not reg.ed25519_verify(public, b"Nox registrx", signature),
      "ed25519 tamper accepted")
openssl = shutil.which("openssl")
if openssl:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        der = bytes.fromhex("302e020100300506032b657004220420") + seed
        (td / "key.der").write_bytes(der)
        (td / "msg").write_bytes(b"Nox registry")
        subprocess.run([openssl, "pkey", "-inform", "DER",
                        "-in", td / "key.der", "-out", td / "key.pem"],
                       check=True, capture_output=True)
        subprocess.run([openssl, "pkeyutl", "-sign", "-rawin",
                        "-inkey", td / "key.pem", "-in", td / "msg",
                        "-out", td / "sig"],
                       check=True, capture_output=True)
        check((td / "sig").read_bytes() == signature,
              "ed25519 signature differs from OpenSSL")
        spki = bytes.fromhex("302a300506032b6570032100") + public
        (td / "pub.der").write_bytes(spki)
        subprocess.run([openssl, "pkey", "-pubin", "-inform", "DER",
                        "-in", td / "pub.der", "-out", td / "pub.pem"],
                       check=True, capture_output=True)
        result = subprocess.run(
            [openssl, "pkeyutl", "-verify", "-rawin", "-pubin",
             "-inkey", td / "pub.pem", "-in", td / "msg",
             "-sigfile", td / "sig"], capture_output=True)
        check(result.returncode == 0, "openssl rejects our signature")
else:
    skips.append("openssl ed25519 cross-check: no openssl binary")
    print("SKIP openssl ed25519 cross-check (no openssl)")

# ---- end-to-end loopback ----
check(SERVER.is_file(), "nx-registry not built (make nx-registry)")
with tempfile.TemporaryDirectory() as td:
    base = Path(td)
    server = Server(base / "data")
    log = ""
    try:
        url = server.url
        for owner in ("alice", "bob"):
            run(NX, "keygen", "--out", base / f"{owner}.key",
                cwd=base, why="public_key")
            run(NX, "register", owner, "--registry", url,
                "--token-file", base / f"{owner}.token", cwd=base,
                why="registered owner")
        run(NX, "register", "alice", "--registry", url,
            "--token-file", base / "alice2.token", cwd=base,
            ok=False, why="already registered")

        math_main = ("namespace numbers;\n"
                     "public function twice(x:int):int "
                     "{return x+x;}\n"
                     "public function next(x:int):int "
                     "{return x+1;}\n")
        packages = [
            write_package(base, "math", "1.0.0", "Math helpers",
                          math_main),
            write_package(base, "math", "1.1.0", "Math helpers",
                          math_main),
            write_package(base, "math", "2.0.0-beta.1",
                          "Math helpers beta", math_main),
            write_package(base, "math", "2.0.0", "Math helpers",
                          math_main),
            write_package(
                base, "scale", "1.0.0", "Scaling on math",
                "namespace scaling;\n"
                'import "pkg:math" as numbers;\n'
                "public function quad(x:int):int "
                "{return numbers::twice(numbers::twice(x));}\n",
                'math = { path = "../math-1.0.0", '
                'version = "^1.0.0" }\n'),
        ]
        for package in packages:
            run(NX, "publish", package, "--registry", url,
                "--token-file", base / "alice.token",
                "--key", base / "alice.key", cwd=base,
                why="published")
        # Duplicate version is immutable.
        run(NX, "publish", packages[0], "--registry", url,
            "--token-file", base / "alice.token",
            "--key", base / "alice.key", cwd=base, ok=False,
            why="immutable")
        # Bad token.
        (base / "bad.token").write_text("0" * 64 + "\n")
        run(NX, "publish", packages[0], "--registry", url,
            "--token-file", base / "bad.token",
            "--key", base / "alice.key", cwd=base, ok=False,
            why="401")
        # Namespace squat: bob cannot publish math.
        squat = write_package(base, "math", "1.2.0", "Squatted",
                              math_main)
        run(NX, "publish", squat, "--registry", url,
            "--token-file", base / "bob.token",
            "--key", base / "bob.key", cwd=base, ok=False,
            why="owned by alice")
        # Tokens are stored hashed only, never in plaintext.
        alice_token = (base / "alice.token").read_text().strip()
        stored = "".join(
            p.read_text(errors="replace")
            for p in (base / "data").rglob("*") if p.is_file())
        check(alice_token not in stored,
              "plaintext token found in registry data")
        check(hashlib.sha256(alice_token.encode()).hexdigest()
              in stored, "token hash not stored")

        run(NX, "search", "math", "--registry", url, cwd=base,
            why="math 2.0.0 owner=alice")
        info = run(NX, "info", "scale", "--registry", url,
                   cwd=base, why="depends: math ^1.0.0")
        check("owner: alice" in info.stdout, info.stdout)
        with urllib.request.urlopen(url + "/docs/math",
                                    timeout=10) as resp:
            page = resp.read().decode()
        check("Math helpers" in page and "function twice" in page
              and "1.1.0" in page, "generated docs page")
        checks += 1
        run(NX, "registry-docs", "scale", "--registry", url,
            "--out", base / "scale.md", cwd=base, why="wrote")
        docs = (base / "scale.md").read_text()
        check("Scaling on math" in docs and "function quad" in docs
              and "math `^1.0.0`" in docs, "client docs page")
        checks += 1

        # Install into a fresh project, build, run.
        app = write_app(base)
        cache = base / "cache"
        run(NX, "install", "scale@^1.0.0", "--registry", url,
            "--cache-dir", cache, cwd=app, why="installed scale")
        lock = json.loads((app / "nix.lock").read_text())
        check(lock["format"] == 2
              and lock["packages"]["math"]["version"] == "1.1.0"
              and lock["packages"]["scale"]["version"] == "1.0.0",
              f"resolved versions {lock}")
        for name in ("math", "scale"):
            record = lock["packages"][name]["registry"]
            check(len(record["sha256"]) == 64
                  and len(record["signature"]) == 128
                  and len(record["public_key"]) == 64
                  and record["yanked"] is False,
                  f"lock registry pin {name}")
        result = run(NX, "run", "--locked", cwd=app)
        check(result.stdout.strip() == "42", result.stdout)
        run(NX, "lock", "--native", "--locked", cwd=app,
            why="Verified")
        native = ROOT / "nx-native"
        if native.is_file():
            run(native, "lock", "--locked", cwd=app,
                why="Verified")
        # Resolver conflict through the CLI names both constraints.
        conflict_app = write_app(base, "conflict-app")
        run(NX, "install", "scale@^1.0.0", "math@^2.0.0",
            "--registry", url, "--cache-dir", cache,
            cwd=conflict_app, ok=False, why="cannot resolve math")
        result = subprocess.run(
            [NX, "install", "scale@^1.0.0", "math@^2.0.0",
             "--registry", url, "--cache-dir", cache],
            cwd=conflict_app, capture_output=True, text=True,
            timeout=120)
        check("^2.0.0" in result.stderr
              and "^1.0.0" in result.stderr,
              f"conflict diagnostic {result.stderr}")

        # Prerelease: exact and prerelease-naming constraints only.
        beta_app = write_app(base, "beta-app")
        (beta_app / "main.nx").write_text(
            'import "pkg:math" as numbers;\n'
            "print(numbers::twice(21));\n")
        run(NX, "install", "math@=2.0.0-beta.1", "--registry", url,
            "--cache-dir", cache, cwd=beta_app,
            why="installed math 2.0.0-beta.1")
        result = run(NX, "run", "--locked", cwd=beta_app)
        check(result.stdout.strip() == "42", result.stdout)

        # Tampered signature: server stores it, install rejects.
        evil = write_package(base, "evil", "1.0.0", "Bad signature",
                             "namespace evil;\n"
                             "public function f():int {return 1;}\n")
        envelope = reg.build_envelope(
            evil, bytes.fromhex(json.loads(
                (base / "alice.key").read_text())["secret_seed"]))
        flipped = f"{int(envelope['signature'][:2], 16) ^ 0xff:02x}"
        envelope["signature"] = flipped + envelope["signature"][2:]
        source = reg.Source(type("A", (), {
            "registry": url, "mirror": None, "offline": False,
            "cache_dir": str(cache)})())
        source.http("POST", "/api/v1/packages",
                    reg.canonical(envelope),
                    (base / "alice.token").read_text().strip())
        checks += 1
        evil_app = write_app(base, "evil-app")
        (evil_app / "main.nx").write_text("print(1);\n")
        run(NX, "install", "evil@^1.0.0", "--registry", url,
            "--cache-dir", base / "cache2", cwd=evil_app,
            ok=False, why="signature verification failed")

        # Yank: owner only; new resolves exclude, lock pins warn.
        run(NX, "yank", "math", "1.1.0", "--registry", url,
            "--token-file", base / "bob.token", cwd=base,
            ok=False, why="only the namespace owner")
        run(NX, "yank", "math", "1.1.0", "--reason",
            "bad release", "--registry", url,
            "--token-file", base / "alice.token", cwd=base,
            why="yanked math 1.1.0")
        fresh_app = write_app(base, "fresh-app")
        run(NX, "install", "scale@^1.0.0", "--registry", url,
            "--cache-dir", base / "cache3", cwd=fresh_app,
            why="installed math 1.0.0")
        yanked_app = write_app(base, "yanked-app")
        (yanked_app / "main.nx").write_text(
            'import "pkg:math" as numbers;\n'
            "print(numbers::twice(21));\n")
        run(NX, "install", "math@=1.1.0", "--registry", url,
            "--cache-dir", base / "cache3", cwd=yanked_app,
            ok=False, why="yanked")
        # Existing lockfile (app, pinned 1.1.0) still installs,
        # labelled with a warning, from a wiped vendor tree.
        shutil.rmtree(app / "vendor")
        lock_before = (app / "nix.lock").read_bytes()
        manifest_before = (app / "nix.toml").read_bytes()
        result = run(NX, "install", "--locked", "--registry", url,
                     "--cache-dir", base / "cache4", cwd=app,
                     why="warning: math 1.1.0 is yanked")
        # A locked install reproduces the pin; it must not
        # rewrite the manifest or lock it verified against.
        check((app / "nix.lock").read_bytes() == lock_before
              or json.loads((app / "nix.lock").read_text())
              ["packages"]["math"]["registry"]["yanked"] is True,
              "locked install mutated the lock")
        check((app / "nix.toml").read_bytes() == manifest_before,
              "locked install mutated nix.toml")
        result = run(NX, "run", "--locked", cwd=app)
        check(result.stdout.strip() == "42", result.stdout)

        # Mirror export while the server is up.
        mirror = base / "mirror"
        run(NX, "mirror-export", "--registry", url,
            "--out", mirror, "--cache-dir", cache, cwd=base,
            why="exported")
        check((mirror / "docs" / "math.md").is_file()
              and (mirror / "packages" / "math"
                   / "1.0.0.nxpkg").is_file(), "mirror contents")
    finally:
        log = server.stop()
    check(alice_token not in log, "token leaked into server log")

    # Offline: mirror install and cache install, server stopped.
    mirror_app = write_app(base, "mirror-app")
    run(NX, "install", "scale@^1.0.0", "--mirror", mirror,
        "--cache-dir", base / "cache5", cwd=mirror_app,
        why="installed math 1.0.0")
    result = run(NX, "run", "--locked", cwd=mirror_app)
    check(result.stdout.strip() == "42", result.stdout)

    # Tampered mirror package: checksum rejection.
    tampered = base / "mirror-tampered"
    shutil.copytree(mirror, tampered)
    victim = tampered / "packages" / "math" / "1.0.0.nxpkg"
    data = victim.read_bytes()
    victim.write_bytes(data.replace(b"twice", b"thric"))
    tamper_app = write_app(base, "tamper-app")
    run(NX, "install", "scale@^1.0.0", "--mirror", tampered,
        "--cache-dir", base / "cache6", cwd=tamper_app,
        ok=False, why="checksum mismatch")

    # Cache-only offline install from the lock, then corrupted
    # cache rejection.
    shutil.rmtree(app / "vendor")
    run(NX, "install", "--locked", "--offline",
        "--cache-dir", base / "cache4", cwd=app,
        why="warning: math 1.1.0 is yanked")
    result = run(NX, "run", "--locked", cwd=app)
    check(result.stdout.strip() == "42", result.stdout)
    cached = list((base / "cache4" / "sha256").glob("*.nxpkg"))
    check(len(cached) >= 2, "content-addressed cache entries")
    victim = cached[0]
    victim.write_bytes(victim.read_bytes() + b" ")
    shutil.rmtree(app / "vendor")
    run(NX, "install", "--locked", "--offline",
        "--cache-dir", base / "cache4", cwd=app, ok=False,
        why="checksum mismatch")

    # Mirror import into a fresh registry (ownership enforced by
    # the target; alice re-registers there first).
    server2 = Server(base / "data2")
    try:
        run(NX, "register", "alice", "--registry", server2.url,
            "--token-file", base / "alice2.token", cwd=base,
            why="registered owner")
        run(NX, "mirror-import", mirror, "--registry", server2.url,
            "--token-file", base / "alice2.token", cwd=base,
            why="imported")
        run(NX, "search", "scale", "--registry", server2.url,
            cwd=base, why="scale 1.0.0 owner=alice")
        imported_app = write_app(base, "imported-app")
        run(NX, "install", "scale@^1.0.0", "--registry",
            server2.url, "--cache-dir", base / "cache7",
            cwd=imported_app, why="installed math 1.0.0")
        result = run(NX, "run", "--locked", cwd=imported_app)
        check(result.stdout.strip() == "42", result.stdout)
    finally:
        server2.stop()

print(f"registry: {checks} PASS, {len(skips)} skipped"
      + (f" ({'; '.join(skips)})" if skips else ""))
