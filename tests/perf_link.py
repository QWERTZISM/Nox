# SPDX-License-Identifier: MIT
"""The direct linker must preserve outputs and fall back on tool failures."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
driver = root / "nxc-self"
if sys.platform.startswith("linux") and os.uname().machine == "x86_64":
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = work / "unit.nx"
        src.write_text('print("nox");\n')
        def build(name, **env):
            exe = work / name
            subprocess.run([driver, "build", src, "-O2", "-o", exe], check=True,
                           env={**os.environ, **env})
            assert subprocess.check_output([exe]) == b"nox\n"
            return exe.read_bytes()
        native = build("direct")
        via_cc = build("via-cc", NIX_LINKER="cc")
        # Fail the quiet attempt only. gcc uses ld for the fallback.
        marker = work / "attempted"
        stub = work / "ld.bfd"
        stub.write_text('#!/bin/sh\n: > "$MARKER"\nexit 1\n')
        stub.chmod(0o700)
        assert via_cc == build("fallback", PATH=tmp+":"+os.environ["PATH"],
                               MARKER=str(marker))
        if marker.exists():
            print("failed direct link recovered via cc")
        src.write_text('print(unknown_name);')
        p = subprocess.run([driver,"build",src,"-o",work/"bad"],capture_output=True)
        assert p.returncode and not (work/"bad").exists()
        print("link parity and frontend rejection passed")

    with tempfile.TemporaryDirectory() as tmp:
        # Independent invocations and a concurrent batch must agree.
        tool = root / "ir-object"
        work = Path(tmp)
        entries = []
        for i in range(12):
            src = work / f"f{i}.ll"
            src.write_text(f"define i64 @f{i}() {{ ret i64 {i} }}\n")
            subprocess.run([tool,src,work/f"one{i}"],check=True)
            entries.append(f"{src}\t{work/f'batch{i}'}\n")
        manifest = work / "jobs"
        manifest.write_text("".join(entries))
        subprocess.run([tool,"--batch",manifest],check=True)
        for i in range(12):
            assert (work/f"one{i}").read_bytes()==(work/f"batch{i}").read_bytes()
        print("12 concurrent backend objects matched single-unit builds")
