#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 8 incremental compiler: read-tracked verdict cache,
reaching-test selection, sealed-entry tamper rejection.

Proves: check/test verdicts hit only on byte-identical tracked
inputs (source, std closure, flags); failures never cached;
corrupted and coherently forged entries rejected and rebuilt;
--changed selects reaching tests only; --no-cache/--rebuild
escape; concurrent stores leave a verified entry; the suite
selector's global verdict cache and conservative selection
behave; checked arithmetic and top-level/function syntax are
unchanged through the cached path.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from tooling.incremental import Store, affected, canonical_key  # noqa: E402

checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(name)
        print(f"FAIL {name} {detail}")


def run(cmd, cwd, env):
    return subprocess.run(cmd, cwd=cwd, env=env,
                          capture_output=True, text=True)


def main():
    # --- Store unit behaviour -----------------------------------
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        env = {"NIX_CACHE_KEY_FILE": str(tmp / "key")}
        store = Store(tmp / "cache", env=env)
        inputs = {"reads": [["main.nx", "a" * 64]],
                  "toolchain": ["t"], "flags": [], "extra": {}}
        check("store miss", store.get("check", inputs) is None)
        check("store put", store.put("check", inputs, b"ok"))
        check("store hit", store.get("check", inputs) == b"ok")
        check("changed flags miss",
              store.get("check", {**inputs, "flags": ["-O0"]})
              is None)
        check("kind separation",
              store.get("test", inputs) is None)
        check("key deterministic",
              canonical_key("check", inputs)
              == canonical_key("check", dict(inputs)))
        # Corruption: flip payload.
        artifact = next((tmp / "cache").glob("*.out"))
        artifact.write_bytes(b"evil")
        check("corrupted entry rejected",
              store.get("check", inputs) is None)
        store.put("check", inputs, b"ok")
        # Coherent forgery: payload + manifest digest fixed up,
        # but the forger lacks the HMAC secret.
        stamp = next((tmp / "cache").glob("*.json"))
        manifest = json.loads(stamp.read_text())
        artifact.write_bytes(b"evil")
        manifest["sha256"] = hashlib.sha256(b"evil").hexdigest()
        manifest["size"] = 4
        stamp.write_text(json.dumps(manifest, sort_keys=True))
        check("forged pair rejected",
              store.get("check", inputs) is None)
        # Wrong secret (cache restored from another user).
        other = Store(tmp / "cache",
                      env={"NIX_CACHE_KEY_FILE": str(tmp / "k2")})
        store.put("check", inputs, b"ok")
        check("foreign secret misses",
              other.get("check", inputs) is None)
        check("secret mode 0600",
              oct((tmp / "key").stat().st_mode & 0o777) == "0o600")
        # Concurrent stores of one key leave a verified entry.
        threads = [threading.Thread(
            target=lambda: store.put("check", inputs, b"ok"))
            for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        check("concurrent stores verified",
              store.get("check", inputs) == b"ok")
        check("affected selection",
              affected({"a": ["x.nx"], "b": ["y.nx"], "c": []},
                       {"x.nx"}) == ["a", "c"])

    # --- Project check/test through the launcher ----------------
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        tool = tmp / "tool"
        tool.mkdir()
        for name in ("nx", "nxc-self", "nx-pkg", "nx-imports"):
            (tool / name).write_bytes((ROOT / name).read_bytes())
            (tool / name).chmod(0o755)
        subprocess.run(["cp", "-r", str(ROOT / "std"),
                        str(ROOT / "tools"), str(tool)],
                       check=True)
        proj = tmp / "demo"
        proj.mkdir()
        env = dict(os.environ,
                   NIX_INCREMENTAL_CACHE_DIR=str(tmp / "cache"),
                   NIX_CACHE_KEY_FILE=str(tmp / "key"))
        nx = str(tool / "nx")
        r = run([nx, "init", "."], proj, env)
        check("init", r.returncode == 0, r.stderr)
        # A second, independent test for selection checks.
        (proj / "tests" / "other.nx").write_text(
            "print(7);\n")
        r1 = run([nx, "check"], proj, env)
        r2 = run([nx, "check"], proj, env)
        check("check miss then hit",
              r1.returncode == 0 and "cached" not in r1.stderr
              and r2.returncode == 0
              and "cached check" in r2.stderr,
              r1.stderr + r2.stderr)
        # Source change in closure misses.
        core = proj / "src" / "core.nx"
        original = core.read_text()
        core.write_text(original + "// comment\n")
        r3 = run([nx, "check"], proj, env)
        check("changed source misses",
              r3.returncode == 0 and "cached" not in r3.stderr)
        core.write_text(original)
        # Failure is never cached: break, fix, break again.
        (proj / "main.nx").write_text(
            'import "src/core.nx" as core;\n'
            "print(core::missing());\n")
        rb1 = run([nx, "check"], proj, env)
        rb2 = run([nx, "check"], proj, env)
        check("failure never cached",
              rb1.returncode != 0 and rb2.returncode != 0
              and "cached" not in rb2.stderr)
        (proj / "main.nx").write_text(
            'import "src/core.nx" as core;\n'
            "print(core::answer());\n")
        # --no-cache and --rebuild escapes.
        r = run([nx, "check", "--no-cache"], proj, env)
        check("check --no-cache",
              r.returncode == 0 and "cached" not in r.stderr)
        r = run([nx, "check", "--rebuild"], proj, env)
        check("check --rebuild",
              r.returncode == 0 and "cached" not in r.stderr)
        # Test verdict cache + selection.
        t1 = run([nx, "test"], proj, env)
        t2 = run([nx, "test"], proj, env)
        check("test miss then cached",
              t1.returncode == 0
              and "PASS smoke.nx" in t1.stdout
              and "(cached)" not in t1.stdout
              and "PASS smoke.nx (cached)" in t2.stdout,
              t1.stdout + t2.stdout)
        t3 = run([nx, "test", "--changed", "README.md"],
                 proj, env)
        check("changed unrelated skips all",
              t3.returncode == 0
              and t3.stdout.count("SKIP") == 2, t3.stdout)
        t4 = run([nx, "test", "--changed", "src/core.nx"],
                 proj, env)
        check("changed closure selects reaching only",
              t4.returncode == 0
              and "PASS smoke.nx" in t4.stdout
              and "SKIP other.nx" in t4.stdout, t4.stdout)
        t5 = run([nx, "test", "--json"], proj, env)
        record = json.loads(t5.stdout)
        check("json cached flag",
              record["passed"] == 2
              and all(t.get("cached") for t in record["tests"]))
        # Tamper with every cached entry: next run rebuilds.
        for artifact in (tmp / "cache").glob("*.out"):
            artifact.write_bytes(b"tampered")
        t6 = run([nx, "test"], proj, env)
        check("tampered verdict rebuilt",
              t6.returncode == 0
              and "(cached)" not in t6.stdout, t6.stdout)
        # Checked arithmetic through cached compile path.
        src = tmp / "overflow.nx"
        src.write_text(
            "function boom(x: int): int { return x + x; }\n"
            "print(boom(2000000000));\n")
        out = tmp / "overflow"
        cenv = dict(env, NIX_COMPILE_CACHE_DIR=str(tmp / "ccache"))
        c1 = run([nx, "compile", "build", str(src), "-o",
                  str(out)], tmp, cenv)
        run1 = run([str(out)], tmp, cenv)
        c2 = run([nx, "compile", "build", str(src), "-o",
                  str(out)], tmp, cenv)
        run2 = run([str(out)], tmp, cenv)
        check("checked arithmetic panics cached or not",
              c1.returncode == 0 and c2.returncode == 0
              and run1.returncode == 101
              and run2.returncode == 101,
              f"{run1.returncode} {run2.returncode}")

    # --- Suite selector -----------------------------------------
    sys.path.insert(0, str(ROOT / "tools"))
    import test_select
    invocations = test_select.invocations()
    check("selector invocation count",
          len(invocations) == 173, str(len(invocations)))
    for suite in ("perf_specialize", "perf_range_fill", "perf_units"):
        check(f"selector includes {suite} once",
              invocations.count([f"tests/{suite}.py"]) == 1)
    selected, _ = test_select.select(
        invocations, ["bootstrap/frontend.nx"])
    check("toolchain change selects all",
          len(selected) == len(invocations))
    selected, skipped = test_select.select(
        invocations, ["std/nx/hashlib.nx"])
    check("leaf std change selects subset",
          0 < len(selected) < len(invocations)
          and len(skipped) > 0,
          f"{len(selected)} selected")
    selected, _ = test_select.select(
        invocations, ["std/vector.nx"])
    check("core std change selects most",
          len(selected) > len(invocations) // 2,
          f"{len(selected)} selected")

    # Agent guide/map/show drift vs shipped index.
    for argv, needle in (
            (["guide", "cache"], "nix-incremental"),
            (["map", "std/hashmap.nx"], "HashMap"),
            (["show", "HashMap"], "callers:")):
        r = run([str(ROOT / "nx"), *argv], ROOT, os.environ)
        check(f"nx {argv[0]}", r.returncode == 0
              and needle in r.stdout, r.stdout[:200])
    r = run([str(ROOT / "nx"), "guide", "--max-bytes", "300"],
            ROOT, os.environ)
    check("guide byte cap", len(r.stdout.encode()) <= 400)

    print(f"incremental: {checks} checks, "
          f"{len(failures)} failures")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
