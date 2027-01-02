# SPDX-License-Identifier: MIT
"""Self-hosted consolidation checks. Run from a Linux build tree."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "nxc-self"
CASES = ROOT / "tests/fixtures/consolidation"
sys.path.insert(0, str(ROOT / "tools"))
from kit_archive import archive
from tooling.lsp_server import LspServer


def archives(tmp):
    stage = tmp / "kit"
    stage.mkdir()
    (stage / "empty").mkdir()
    exe = stage / "nx"
    exe.write_bytes(b"launcher")
    exe.chmod(0o700)
    doc = stage / ".config"
    doc.write_bytes(b"settings")
    for ext in (".tar.gz", ".zip"):
        out = tmp / ("kit" + ext)
        archive(stage, out)
        original = out.read_bytes()
        os.utime(exe, (42, 42))
        exe.chmod(0o755)
        doc.unlink()
        doc.write_bytes(b"settings")
        doc.chmod(0o600)
        archive(stage, out)
        assert out.read_bytes() == original
        if ext == ".zip":
            with zipfile.ZipFile(out) as z:
                assert z.read("kit/.config") == b"settings"
                assert z.getinfo("kit/nx").external_attr >> 16 & 0o777 == 0o755
                assert z.getinfo("kit/empty/").is_dir()
        else:
            with tarfile.open(out) as tar:
                assert tar.extractfile("kit/.config").read() == b"settings"
                assert tar.getmember("kit/nx").mode == 0o755
                assert tar.getmember("kit/empty").isdir()
        bad = stage / "link"
        bad.symlink_to(exe)
        try:
            archive(stage, out)
        except ValueError:
            assert out.read_bytes() == original
        else:
            raise AssertionError("archived a symlink")
        bad.unlink()


def verdicts(tmp):
    verdict = runpy.run_path(str(ROOT / "nx"))["_verdict_inputs"]
    driver = tmp / "driver"
    with patch.dict(verdict.__globals__, DRIVER=driver,
                    backend_identity=lambda: "backend-probed",
                    _toolchain_fingerprint=lambda: "same-stat"):
        driver.write_bytes(b"one")
        first = verdict([], ["check"], {})
        driver.write_bytes(b"two")
        second = verdict([], ["check"], {})
        assert first != second
        assert second["toolchain"][1].startswith("frontend-only-v1:")
        assert verdict([], ["test"], {})["toolchain"][1] == "backend-probed"


def editor(tmp):
    uri = (tmp / "app.nx").as_uri()
    server = LspServer(DRIVER, None, None)
    sentinel = tmp / ".nix-lsp-app.nx"
    sentinel.write_text("untouched")
    errors = server.diagnostics(uri, "let broken: int = ;")
    assert any(e["severity"] == 1 and e["source"] == "nxc-self" for e in errors), errors
    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("check", 60)):
        assert any("unavailable" in e["message"] for e in server.diagnostics(uri, "print(1);"))
    assert sentinel.read_text() == "untouched"
    assert list(tmp.glob(".nix-lsp-*")) == [sentinel]

    def rename(text, pos, name):
        server.docs[uri] = {"text": text}
        result = []
        server.reply_error = lambda i, c, msg: result.append(c)
        server.reply = lambda i, edits: result.append(len(edits["changes"][uri]))
        server.handle({"method": "textDocument/rename", "id": 1, "params": {
            "textDocument": {"uri": uri}, "newName": name,
            "position": {"line": 0, "character": pos}}})
        return result

    src = 'let total=1; let other=2; print(total); // total'
    assert rename(src, 5, "sum") == [2]
    assert rename(src, 5, "other") == [-32602]
    assert rename(src, src.rindex("total"), "sum") == [-32602]
    assert rename("function a(x:int):int{return x;} function b(x:int):int{return x;}",
                  11, "y") == [-32602]


def debug_arrays(tmp):
    src = tmp / "arrays.nx"
    src.write_text("""let a:int[4095]=[3];
const b:int[4096]=[4];
let c:long long[65536]=[5];
let d:bool[4096]=[true];
print(a[0]);print(a[4094]);print(b[0]);print(b[4095]);
print(c[0]);print(c[65535]);print(d[0]);print(d[4095]);
""")
    for opt in ("-O0", "-O2"):
        exe = tmp / ("debug"+opt)
        subprocess.run([DRIVER, "build", src, opt, "-g", "-o", exe], check=True)
        assert subprocess.check_output([exe]).split() == b"3 0 4 0 5 0 true false".split()
        if opt == "-O0":
            info = subprocess.check_output(["readelf", "--debug-dump=info", exe])
            assert info.count(b"DW_TAG_array_type") >= 4
            assert info.count(b"DW_TAG_subrange_type") >= 4
            counts = [int(line.split()[-1], 0) for line in info.splitlines()
                      if b"DW_AT_count" in line]
            assert sorted(counts) == [4095, 4096, 4096, 65536], counts
    src.write_text("let a:int[65537]=[];")
    bad = subprocess.run([DRIVER, "build", src, "-g", "-o", tmp / "bad"], capture_output=True)
    assert bad.returncode != 0 and b"array length outside" in bad.stdout + bad.stderr


def stress(tmp, rounds):
    env = dict(os.environ, NIX_CACHE_KEY_FILE=str(tmp / "private-key"))
    def run(*cmd):
        return subprocess.run(cmd, check=True, cwd=tmp, capture_output=True,
                              env=env, timeout=90)
    # Independent integer oracles, including the final partial modular cycle.
    blocks, rem = divmod(16000000, 7 * 97)
    expected = {"ranges": sum(n*(n-1)//2 for n in range(65536, 65536+256)),
                "divisions": blocks*7*96*97//2 + sum(i//7 for i in range(rem))}
    for name, value in expected.items():
        exe = tmp / name
        run(DRIVER, "build", CASES / (name+".nx"), "-O2", "--audit-heap", "-o", exe)
        result = run(exe)
        assert int(result.stdout) == value
        # The arithmetic-only program has no allocator or audit runtime.
        if name == "ranges":
            audit = re.search(rb"0 live blocks, 0 live bytes, (\d+) peak bytes", result.stderr)
            assert audit and 0 < int(audit[1]) <= 1024 * 1024, result.stderr
        fresh = tmp / (name+"-fresh")
        run(DRIVER, "build", CASES / (name+".nx"), "-O2", "--audit-heap", "-o", fresh)
        assert fresh.read_bytes() == exe.read_bytes()

    def worker(i):
        exe = tmp / f"worker-{i}"
        src = CASES / "ranges.nx"
        result = run(ROOT / "nx", "compile", "--cache-dir", tmp / "cache",
                     "--no-defcache", "build", src, "-O2", "-o", exe)
        assert int(run(exe).stdout) == expected["ranges"]
        return hashlib.sha256(exe.read_bytes()).digest(), b"cached" in result.stderr

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(worker, range(rounds)))
    last = worker(rounds)
    assert last[1] and all(digest == last[0] for digest, hit in results)
    print(f"{rounds} concurrent build requests plus warm replay passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=8)
    args = parser.parse_args()
    if args.rounds < 4:
        parser.error("use at least four requests")
    with tempfile.TemporaryDirectory() as d:
        for test in (archives, verdicts, editor, debug_arrays):
            test(Path(d))
            print(test.__name__, "passed")
        stress(Path(d), args.rounds)
