#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 17: C-to-Nox transpiler corpus harness.

For every program in tests/item17_corpus/*.c this harness:
  1. compiles it with clang -O2 -std=c17 -lm (falling back to cc,
     then gcc, labelled in the output) and records stdout + exit;
  2. transpiles it with tools/c2nix.py INPUT.c -o OUT.nx
     --report REPORT.json (exit 0 = success);
  3. checks the .nx starts with an UNSAFE banner comment and the
     report JSON parses with the required keys;
  4. builds the .nx with ./nxc-self build OUT.nx -o BIN, runs it,
     and compares stdout byte-for-byte and the exit code exactly.

Files in DIVERGENCE_FILES exercise C undefined behaviour (signed
overflow): the transpiler must still succeed and its report must
list a non-empty "divergences" entry; stdout equality is NOT
required because Nox checked arithmetic legitimately diverges
from whatever the optimising C compiler did with the UB.

Files in tests/item17_corpus/unsupported/*.c must be rejected:
exit 2, a located "file:line:col" error on stderr, and no .nx
output file created.

Prints exact PASS/FAIL/SKIP counts with every failure listed and
exits nonzero on any failure (or if a required tool is missing,
in which case the affected files are SKIP and the gate fails
closed rather than passing unrun).

Usage: python3 tests/item17_transpiler.py [substring ...]
       (optional substrings select corpus files by name)
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "tests" / "item17_corpus"
UNSUPPORTED = CORPUS / "unsupported"
C2NIX = ROOT / "tools" / "c2nix.py"
NXC = ROOT / "nxc-self"

REQUIRED_REPORT_KEYS = [
    "unsafe_sites",
    "pointer_arithmetic",
    "ub_risks",
    "divergences",
    "libc_mapped",
    "functions",
    "lines_in",
    "lines_out",
]

# C undefined behaviour: report must flag a divergence; stdout
# equality with the C build is not required (labelled).
DIVERGENCE_FILES = {"signed_overflow_ub.c"}

LOCATED_ERROR = re.compile(r"\.c:\d+:\d+:")

passed = []
failed = []  # list of (name, reason)
skipped = []  # list of (name, reason)


def run(cmd, cwd, timeout):
    """Run a command; return (returncode, stdout_bytes, stderr_text)."""
    try:
        proc = subprocess.run(
            cmd, cwd=str(cwd), timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        return proc.returncode, proc.stdout, proc.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or b""
        return None, out, f"timeout after {timeout}s"


def short(text, limit=400):
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + " ...[truncated]"


def first_diff(expected, actual):
    exp_lines = expected.decode("utf-8", "replace").splitlines()
    act_lines = actual.decode("utf-8", "replace").splitlines()
    for i in range(max(len(exp_lines), len(act_lines))):
        e = exp_lines[i] if i < len(exp_lines) else "<missing>"
        a = act_lines[i] if i < len(act_lines) else "<missing>"
        if e != a:
            return f"stdout line {i + 1}: C={e!r} Nox={a!r}"
    return "stdout differs only in trailing bytes/newlines"


def check_banner_and_report(nx_path, report_path):
    """Return an error string, or None if banner + report are good."""
    if not nx_path.exists():
        return "transpiler exited 0 but produced no .nx output"
    text = nx_path.read_text(encoding="utf-8", errors="replace")
    first = text.splitlines()[0] if text.splitlines() else ""
    if "UNSAFE" not in first:
        return f".nx does not start with UNSAFE banner (first line: {first!r})"
    if not report_path.exists():
        return "transpiler produced no report JSON"
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        return f"report JSON does not parse: {exc}"
    if not isinstance(report, dict):
        return "report JSON is not an object"
    missing = [k for k in REQUIRED_REPORT_KEYS if k not in report]
    if missing:
        return f"report JSON missing keys: {', '.join(missing)}"
    return report


def transpile(src, work):
    nx_path = work / (src.stem + ".nx")
    report_path = work / (src.stem + ".report.json")
    for stale in (nx_path, report_path):
        if stale.exists():
            stale.unlink()
    rc, out, err = run(
        [sys.executable, str(C2NIX), str(src), "-o", str(nx_path),
         "--report", str(report_path)],
        cwd=ROOT, timeout=60,
    )
    # Located errors must be on stderr (checked separately); the
    # combined text is only for failure diagnostics.
    combined = (err + out.decode("utf-8", "replace")).strip()
    return rc, err, combined, nx_path, report_path


def check_supported(src, cc, work):
    name = src.name
    c_bin = work / (src.stem + ".c.bin")
    rc, _out, err = run(
        [cc, "-O2", "-std=c17", str(src), "-o", str(c_bin), "-lm"],
        cwd=work, timeout=60,
    )
    if rc != 0:
        return f"C reference build failed (rc={rc}): {short(err)}"
    c_rc, c_stdout, _ = run([str(c_bin)], cwd=work, timeout=10)
    if c_rc is None:
        return "C reference run timed out"

    rc, _err, combined, nx_path, report_path = transpile(src, work)
    if rc != 0:
        return f"c2nix exit {rc} (want 0): {short(combined)}"
    report = check_banner_and_report(nx_path, report_path)
    if isinstance(report, str):
        return report

    if name in DIVERGENCE_FILES:
        divergences = report.get("divergences")
        if not divergences:
            return ("UB divergence file but report 'divergences' is "
                    f"empty/missing: {divergences!r}")
        print(f"PASS {name} (labelled UB divergence, "
              f"{len(divergences)} divergence(s) reported; "
              "stdout equality not required)")
        return None

    nix_bin = work / (src.stem + ".nix.bin")
    rc, out, err = run(
        [str(NXC), "build", str(nx_path), "-o", str(nix_bin)],
        cwd=ROOT, timeout=120,
    )
    if rc != 0:
        # nxc-self prints diagnostics on stdout, not stderr.
        detail = (err + out.decode("utf-8", "replace")).strip()
        return f"nxc-self build failed (rc={rc}): {short(detail)}"
    nix_rc, nix_stdout, nix_err = run([str(nix_bin)], cwd=work, timeout=10)
    if nix_rc is None:
        return "transpiled program timed out"
    if nix_rc != c_rc:
        return (f"exit code differs: C={c_rc} Nox={nix_rc} "
                f"(stderr: {short(nix_err, 200)})")
    if nix_stdout != c_stdout:
        return first_diff(c_stdout, nix_stdout)
    print(f"PASS {name}")
    return None


def check_unsupported(src, work):
    name = "unsupported/" + src.name
    rc, err, combined, nx_path, _report = transpile(src, work)
    if rc != 2:
        return f"c2nix exit {rc} (want 2 for unsupported): {short(combined)}"
    if not LOCATED_ERROR.search(err):
        return f"no located file:line:col error on stderr: {short(err)}"
    if nx_path.exists():
        return "transpiler wrote a .nx output for an unsupported file"
    print(f"PASS {name} (rejected, exit 2, located error)")
    return None


def main(argv):
    filters = argv[1:]
    supported = sorted(CORPUS.glob("*.c"))
    unsupported = sorted(UNSUPPORTED.glob("*.c")) if UNSUPPORTED.exists() else []
    if filters:
        supported = [p for p in supported
                     if any(f in p.name for f in filters)]
        unsupported = [p for p in unsupported
                       if any(f in p.name for f in filters)]
    if not supported and not unsupported:
        print("FAIL setup: no corpus files selected/found")
        return 1

    cc = None
    for candidate in ("clang", "cc", "gcc"):
        if shutil.which(candidate):
            cc = candidate
            break
    print(f"C reference compiler: {cc if cc else 'NONE FOUND'}"
          + ("" if cc == "clang" else " (fallback, not clang)"))
    print(f"transpiler: {C2NIX} ({'present' if C2NIX.exists() else 'MISSING'})")
    print(f"Nox compiler: {NXC} ({'present' if NXC.exists() else 'MISSING'})")
    print(f"corpus: {len(supported)} supported/divergence, "
          f"{len(unsupported)} unsupported")

    missing = []
    if cc is None:
        missing.append("no C compiler (clang/cc/gcc)")
    if not C2NIX.exists():
        missing.append("tools/c2nix.py missing")
    if not NXC.exists():
        missing.append("./nxc-self missing")
    if missing:
        reason = "; ".join(missing)
        for src in supported:
            skipped.append((src.name, reason))
        for src in unsupported:
            skipped.append(("unsupported/" + src.name, reason))
    else:
        with tempfile.TemporaryDirectory(prefix="item17-") as tmp:
            work = Path(tmp)
            for src in supported:
                error = check_supported(src, cc, work)
                if error is None:
                    passed.append(src.name)
                else:
                    failed.append((src.name, error))
                    print(f"FAIL {src.name}: {error}")
            for src in unsupported:
                error = check_unsupported(src, work)
                if error is None:
                    passed.append("unsupported/" + src.name)
                else:
                    failed.append(("unsupported/" + src.name, error))
                    print(f"FAIL unsupported/{src.name}: {error}")

    for name, reason in skipped:
        print(f"SKIP {name}: {reason}")
    print(f"PASS {len(passed)} FAIL {len(failed)} SKIP {len(skipped)} "
          f"(total {len(passed) + len(failed) + len(skipped)})")
    if failed:
        print("failures:")
        for name, reason in failed:
            print(f"  {name}: {reason}")
    return 1 if (failed or skipped) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
