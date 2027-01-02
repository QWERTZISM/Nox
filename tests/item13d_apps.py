#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche D group 1: dogfood apps.

projects/nx-fd (walk+gitignore+linear regex),
projects/nx-diff (difflib unified diff),
projects/nx-sql (sqlite3 shell), projects/nx-dev
(subprocess delegation to ./nx / ./nxc-self), against
independent oracles:

- nx-fd: exact expected listings from a fixture tree
  (hidden/ignored/negation/symlinks/Persian name),
  a Python oracle over the same tree, and GNU find
  subsets (-type f/d, -maxdepth) as set equality.
- nx-diff: byte-exact differential vs GNU diff -u
  with --label on a corpus (identical, insert/delete,
  empty, no-final-newline both ways, context 0/1/10,
  two hunks, Persian, CRLF, blank/repeated lines,
  latin-1 byte, binary labelled), stdin operands,
  -q, exit codes 0/1/2.
- nx-sql: differential vs the sqlite3 CLI on stdin
  scripts and argument SQL (list/csv/headers,
  .tables/.schema/.mode/.separator/.nullvalue,
  types incl. printf-formatted reals, multiline and
  trigger statements, CLI-shaped errors with line
  numbers, exit codes), plus a file database written
  by one and read by the other. The NUL-blob X'..'
  output is a labelled divergence, asserted as ours.
- nx-dev: a temp small project with ./nx and
  ./nxc-self symlinked from the tree: version, check,
  test (PASS line), fmt, bench (timing line, binary
  produced, program args), broken-project check
  propagation, nxc-self check fallback without ./nx,
  NX_DEV_NX override, usage errors.

Apps build staged at the tree root (the projects/
convention from item 13c: imports resolve relative
to the source file) with ./nxc-self --audit-heap;
every run must report 0 live blocks. Hello stays
6120 B. Local only; nothing here edits the Makefile,
catalogs, matrix, or STDLIB (coordinator integrates).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []
ENV = dict(os.environ)
_local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
             "/x86_64-linux-gnu")
ENV["LIBRARY_PATH"] = _local + ":" + ENV.get("LIBRARY_PATH", "")


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def build_app(project, exe):
    src = ROOT / f".item13d-{project}.nx"
    src.write_text((ROOT / "projects" / project / "main.nx")
                   .read_text(encoding="utf-8"),
                   encoding="utf-8")
    try:
        return subprocess.run(
            [str(ROOT / "nxc-self"), "build", str(src),
             "--audit-heap", "-O2", "-o", str(exe)],
            capture_output=True, text=True, timeout=600,
            cwd=ROOT, env=ENV)
    finally:
        src.unlink(missing_ok=True)


def run_app(exe, args, inp=b"", cwd=None, env=None):
    """Run an audit-heap app; when the audit line is
    printed (it is not on paths that never allocate,
    e.g. --help) it must report 0 live blocks. Strip
    the audit line from stderr."""
    q = subprocess.run([str(exe)] + args, input=inp,
                       capture_output=True, timeout=120,
                       cwd=cwd or ROOT, env=env or ENV)
    check(f"heap0 {Path(exe).name} {args[:2]}",
          b"live blocks" not in q.stderr
          or b"0 live blocks" in q.stderr,
          q.stderr[-200:].decode("utf-8", "replace"))
    err = re.sub(rb"Nox heap audit:[^\n]*\n", b"", q.stderr)
    return q.returncode, q.stdout, err


def text(data):
    return data.decode("utf-8", "surrogateescape")


# ---------------- nx-fd ----------------

def fd_fixture(base):
    (base / "sub" / "deep").mkdir(parents=True)
    (base / "build").mkdir()
    (base / ".hidden").mkdir()
    (base / ".git").mkdir()
    files = {
        ".gitignore": "*.log\nbuild/\n!keep.log\n",
        "a.txt": "a\n", "B.TXT": "b\n", "README.md": "r\n",
        "x.log": "x\n", "keep.log": "k\n",
        "sub/c.txt": "c\n", "sub/deep/d.txt": "d\n",
        "sub/skip.log": "s\n", "build/f.txt": "f\n",
        ".hidden/e.txt": "e\n", ".dotfile": ".\n",
        ".git/HEAD": "ref\n", "سلام.txt": "s\n",
    }
    for name, body in files.items():
        (base / name).write_text(body, encoding="utf-8")
    os.symlink("a.txt", base / "link.txt")
    os.symlink("sub", base / "linkdir")
    os.symlink("nowhere", base / "broken")


def fd_oracle(base, pattern=None, hidden=False,
              no_ignore=False, types=(), max_depth=-1,
              full_path=False, fixed=False,
              case_mode="smart"):
    """Independent listing of the fixture semantics:
    byte-sorted DFS, *.log ignored except keep.log,
    build/ ignored, .git skipped while respecting."""
    out = []

    def ignored(rel, is_dir):
        if no_ignore:
            return False
        parts = rel.split("/")
        if parts[0] == ".git":
            return True
        if parts[0] == "build":
            return True
        name = parts[-1]
        if name.endswith(".log") and name != "keep.log":
            return True
        return False

    def matches(name, display):
        if pattern is None:
            return True
        target = display if full_path else name
        insensitive = case_mode == "ignore" or (
            case_mode == "smart"
            and not any("A" <= c <= "Z" for c in pattern))
        hay, needle = target, pattern
        if insensitive:
            hay, needle = hay.lower(), needle.lower()
        if fixed:
            return needle in hay
        return re.search(needle, hay) is not None

    def walk(rel, depth):
        if max_depth >= 0 and depth > max_depth:
            return
        here = base if not rel else base / rel
        for name in sorted(os.listdir(here),
                           key=lambda s: s.encode()):
            child = f"{rel}/{name}" if rel else name
            path = base / child
            is_link = path.is_symlink()
            is_dir = path.is_dir()
            is_file = path.is_file()
            if ignored(child, is_dir):
                continue
            display = child + ("/" if is_dir and not is_link
                               else "")
            hidden_entry = any(
                part.startswith(".") and len(part) > 1
                for part in child.split("/"))
            type_ok = not types or (
                ("f" in types and is_file and not is_link)
                or ("d" in types and is_dir and not is_link)
                or ("l" in types and is_link))
            if (hidden or not hidden_entry) and type_ok \
                    and matches(name, child):
                out.append(display)
            if is_dir and not is_link and (
                    max_depth < 0 or depth < max_depth):
                walk(child, depth + 1)

    walk("", 1)
    return out


def fd_tests(exe, tmp):
    base = tmp / "fdtree"
    base.mkdir()
    fd_fixture(base)

    def run(args):
        rc, out, err = run_app(exe, args, cwd=base)
        return rc, text(out).splitlines(), text(err)

    cases = [
        ("default", [], {}),
        ("pattern txt smart", ["txt"], {"pattern": "txt"}),
        ("pattern TXT sensitive", ["TXT"],
         {"pattern": "TXT"}),
        ("pattern -s txt", ["-s", "txt"],
         {"pattern": "txt", "case_mode": "sensitive"}),
        ("pattern -i TXT", ["-i", "TXT"],
         {"pattern": "TXT", "case_mode": "ignore"}),
        ("hidden", ["--hidden"], {"hidden": True}),
        ("no-ignore", ["--no-ignore"],
         {"no_ignore": True}),
        ("hidden+no-ignore", ["-H", "-I"],
         {"hidden": True, "no_ignore": True}),
        ("type f", ["-t", "f"], {"types": ("f",)}),
        ("type d", ["--type=d"], {"types": ("d",)}),
        ("type l", ["-tl"], {"types": ("l",)}),
        ("type f+d", ["-t", "f", "-t", "directory"],
         {"types": ("f", "d")}),
        ("max-depth 1", ["--max-depth", "1"],
         {"max_depth": 1}),
        ("max-depth 2", ["-d2"], {"max_depth": 2}),
        ("max-depth 0", ["--max-depth=0"],
         {"max_depth": 0}),
        ("full-path", ["-p", "deep/d"],
         {"pattern": "deep/d", "full_path": True}),
        ("fixed", ["-F", "a.txt"],
         {"pattern": "a.txt", "fixed": True}),
        ("regex anchor", [r"\.txt$"],
         {"pattern": r"\.txt$"}),
        ("persian", ["سلام"], {"pattern": "سلام"}),
        ("empty pattern", [""], {"pattern": ""}),
        ("no match", ["zzz-no-such"],
         {"pattern": "zzz-no-such"}),
        ("hidden pattern default", ["dotfile"],
         {"pattern": "dotfile"}),
        ("hidden pattern -H", ["-H", "dotfile"],
         {"pattern": "dotfile", "hidden": True}),
        ("log respected", [r"\.log$"],
         {"pattern": r"\.log$"}),
        ("log no-ignore", ["-I", r"\.log$"],
         {"pattern": r"\.log$", "no_ignore": True}),
    ]
    for name, args, kw in cases:
        rc, lines, err = run(args)
        want = fd_oracle(base, **kw)
        check(f"nx-fd {name}", rc == 0 and lines == want,
              f"rc={rc} got={lines} want={want} err={err}")

    # Roots: subdirectory, file root, several roots.
    rc, lines, _ = run(["txt", "sub"])
    check("nx-fd sub root",
          rc == 0 and lines == ["sub/c.txt",
                                "sub/deep/d.txt"],
          f"{rc} {lines}")
    rc, lines, _ = run(["a", "a.txt"])
    check("nx-fd file root", rc == 0 and lines == ["a.txt"],
          f"{rc} {lines}")
    rc, lines, _ = run(["txt", "sub/deep", "a.txt"])
    check("nx-fd two roots",
          rc == 0 and lines == ["sub/deep/d.txt", "a.txt"],
          f"{rc} {lines}")
    rc, lines, err = run(["txt", "no-such-dir", "sub"])
    check("nx-fd missing root exit2, others searched",
          rc == 2 and lines == ["sub/c.txt",
                                "sub/deep/d.txt"]
          and "no such path" in err, f"{rc} {lines} {err}")
    rc, lines, _ = run(["--", "-x"])
    check("nx-fd dash pattern", rc == 0 and lines == [],
          f"{rc} {lines}")
    for name, args in [("bad regex", ["["]),
                       ("bad flag", ["--nope"]),
                       ("bad type", ["-t", "x"]),
                       ("bad depth", ["-d", "-1"]),
                       ("missing value", ["--type"])]:
        rc, _, _ = run(args)
        check(f"nx-fd {name} exit2", rc == 2, f"rc={rc}")
    rc, out, _ = run_app(exe, ["--help"], cwd=base)
    check("nx-fd help", rc == 0 and b"--hidden" in out,
          text(out))
    rc, out, _ = run_app(exe, ["--version"], cwd=base)
    check("nx-fd version", rc == 0 and b"nx-fd" in out,
          text(out))

    # GNU find subsets as set equality.
    def find(args):
        q = subprocess.run(["find", "."] + args,
                           capture_output=True, cwd=base,
                           timeout=60)
        return {line[2:] for line in
                text(q.stdout).splitlines()}

    rc, lines, _ = run(["-H", "-I", "-t", "f"])
    check("nx-fd vs find -type f",
          set(lines) == find(["-type", "f"]),
          f"{sorted(lines)} vs {sorted(find(['-type','f']))}")
    rc, lines, _ = run(["-H", "-I", "-t", "d"])
    check("nx-fd vs find -type d",
          {line.rstrip("/") for line in lines}
          == find(["-mindepth", "1", "-type", "d"]),
          f"{lines}")
    rc, lines, _ = run(["-H", "-I", "--max-depth", "2"])
    check("nx-fd vs find -maxdepth 2",
          {line.rstrip("/") for line in lines}
          == find(["-mindepth", "1", "-maxdepth", "2"]),
          f"{lines}")
    rc, lines, _ = run(["-H", "-I", "-t", "l"])
    check("nx-fd vs find -type l",
          set(lines) == find(["-type", "l"]), f"{lines}")


# ---------------- nx-diff ----------------

def diff_tests(exe, tmp):
    base = tmp / "diff"
    base.mkdir()
    many_a = "".join(f"line {i}\n" for i in range(30))
    many_b = many_a.replace("line 2\n", "LINE 2\n") \
        .replace("line 27\n", "LINE 27\n")
    corpus = [
        ("identical", b"a\nb\n", b"a\nb\n", 3),
        ("simple", b"a\nb\nc\n", b"a\nB\nc\n", 3),
        ("insert-start", b"b\n", b"a\nb\n", 3),
        ("insert-end", b"a\n", b"a\nb\n", 3),
        ("delete-all", b"a\nb\n", b"", 3),
        ("empty-to-full", b"", b"x\ny\n", 3),
        ("both-empty", b"", b"", 3),
        ("no-newline-a", b"a\nb", b"a\nb\nc\n", 3),
        ("no-newline-b", b"a\nb\nc\n", b"a\nB", 3),
        ("no-newline-both", b"a\nb", b"a\nB", 3),
        ("only-final-newline", b"x", b"x\n", 3),
        ("context-0", b"a\nb\nc\nd\ne\n",
         b"a\nb\nC\nd\ne\n", 0),
        ("context-1", b"a\nb\nc\nd\ne\n",
         b"a\nb\nC\nd\ne\n", 1),
        ("context-10", b"a\nb\n", b"a\nB\n", 10),
        ("two-hunks", many_a.encode(), many_b.encode(), 3),
        ("persian", "سلام\nدنیا\n".encode(),
         "سلام\nجهان\n".encode(), 3),
        ("crlf", b"a\r\nb\r\n", b"a\r\nB\r\n", 3),
        ("tabs-spaces", b"\tx \n  y\n", b"\tx\n  y\n", 3),
        ("latin1", b"caf\xe9\n", b"caf\xe8\n", 3),
        ("sign-lines", b"-old\n+plus\n space\n",
         b"-new\n+plus\n space\n", 3),
        ("trailing-blanks", b"a\n\n", b"a\n", 3),
        ("binary-differ", b"x\x00y\n", b"x\x00z\n", 3),
        ("binary-identical", b"x\x00y", b"x\x00y", 3),
        ("binary-vs-text", b"x\x00y\n", b"xy\n", 3),
    ]
    for name, a_bytes, b_bytes, ctx in corpus:
        fa, fb = base / "a", base / "b"
        fa.write_bytes(a_bytes)
        fb.write_bytes(b_bytes)
        args = ["-U", str(ctx), "--label", "a",
                "--label", "b", str(fa), str(fb)]
        rc, out, err = run_app(exe, args)
        gnu = subprocess.run(["diff"] + args,
                             capture_output=True, timeout=60)
        check(f"nx-diff {name} vs GNU",
              rc == gnu.returncode and out == gnu.stdout,
              f"rc {rc}/{gnu.returncode}\nours={out!r}\n"
              f"gnu={gnu.stdout!r} err={err!r}")

    # Ambiguous repeated-line inputs: difflib's
    # longest-match hunk choice legitimately differs
    # from GNU Myers (labelled in the app header);
    # both must exit 1 with a well-formed hunk.
    for name, a_bytes, b_bytes in [
            ("blank-lines", b"\n\na\n\n", b"\na\n\n\n"),
            ("repeated", b"x\nx\nx\ny\n",
             b"x\nx\ny\nx\n")]:
        fa, fb = base / "a", base / "b"
        fa.write_bytes(a_bytes)
        fb.write_bytes(b_bytes)
        args = ["--label", "a", "--label", "b",
                str(fa), str(fb)]
        rc, out, err = run_app(exe, args)
        gnu = subprocess.run(["diff", "-u"] + args,
                             capture_output=True, timeout=60)
        check(f"nx-diff {name} labelled divergence",
              rc == 1 and gnu.returncode == 1
              and out.startswith(b"--- a\n+++ b\n@@ ")
              and out != gnu.stdout,
              f"ours={out!r} gnu={gnu.stdout!r}")

    fa, fb = base / "a", base / "b"
    fa.write_bytes(b"a\nb\n")
    fb.write_bytes(b"a\nB\n")
    # Default labels: GNU appends a timestamp; strip it.
    rc, out, _ = run_app(exe, [str(fa), str(fb)])
    gnu = subprocess.run(["diff", "-u", str(fa), str(fb)],
                         capture_output=True, timeout=60)
    gnu_stripped = re.sub(rb"\t[^\n]*", b"", gnu.stdout)
    check("nx-diff default labels (timestamp stripped)",
          rc == 1 and out == gnu_stripped,
          f"{out!r} vs {gnu_stripped!r}")
    # stdin operand, both ways, and brief.
    rc, out, _ = run_app(exe, ["--label", "-", "--label",
                               "b", "-", str(fb)],
                         inp=b"a\nb\n")
    gnu = subprocess.run(["diff", "-u", "--label", "-",
                          "--label", "b", "-", str(fb)],
                         input=b"a\nb\n",
                         capture_output=True, timeout=60)
    check("nx-diff stdin vs GNU",
          rc == gnu.returncode and out == gnu.stdout,
          f"{out!r} vs {gnu.stdout!r}")
    rc, out, _ = run_app(exe, ["-", "-"], inp=b"a\n")
    check("nx-diff stdin twice (second EOF differs)",
          rc == 1 and b"-a" in out, f"{rc} {out!r}")
    rc, out, _ = run_app(exe, ["-q", "--label", "x",
                               "--label", "y",
                               str(fa), str(fb)])
    gnu = subprocess.run(["diff", "-q", "--label", "x",
                          "--label", "y", str(fa), str(fb)],
                         capture_output=True, timeout=60)
    check("nx-diff -q vs GNU",
          rc == gnu.returncode and out == gnu.stdout,
          f"{rc} {out!r} vs {gnu.stdout!r}")
    rc, out, _ = run_app(exe, ["-q", str(fa), str(fa)])
    check("nx-diff -q identical", rc == 0 and out == b"",
          f"{rc} {out!r}")
    for name, args in [
            ("missing file", [str(base / "nope"), str(fb)]),
            ("directory", [str(base), str(fb)]),
            ("one file", [str(fa)]),
            ("three files", [str(fa), str(fb), str(fa)]),
            ("bad flag", ["--side-by-side", str(fa), str(fb)]),
            ("bad context", ["-U", "x", str(fa), str(fb)]),
            ("too many labels",
             ["--label", "1", "--label", "2",
              "--label", "3", str(fa), str(fb)])]:
        rc, _, _ = run_app(exe, args)
        check(f"nx-diff {name} exit2", rc == 2, f"rc={rc}")
    rc, out, _ = run_app(exe, ["--help"])
    check("nx-diff help", rc == 0 and b"--context" in out,
          text(out))
    rc, out, _ = run_app(exe, ["--version"])
    check("nx-diff version", rc == 0 and b"nx-diff" in out,
          text(out))


# ---------------- nx-sql ----------------

def sql_tests(exe, tmp):
    cli = shutil.which("sqlite3")
    check("sqlite3 CLI present", cli is not None, "")

    def ours(args, inp=None):
        rc, out, err = run_app(exe, args, inp=inp)
        return rc, text(out), text(err)

    def gnu(args, inp=b""):
        q = subprocess.run([cli] + args, input=inp,
                           capture_output=True, timeout=60)
        return (q.returncode, text(q.stdout),
                text(q.stderr))

    scripts = [
        ("basic+dot",
         "create table t(a int,b text);\n"
         "insert into t values(1,'x,y'),(2,null);\n"
         ".tables\n.schema\n.headers on\n"
         "select * from t;\n.mode csv\nselect * from t;\n"
         ".mode\n.quit\nselect 99;\n"),
        ("types",
         "select 1,1.0,0.1,1e20,1e-7,'text',null,"
         "x'6162',9e999,-0.0,123456789.123456789,"
         "2.0/3,0.30000000000000004;\n"),
        ("csv-quoting",
         ".mode csv\n.headers on\n"
         "select 'a,b' as \"x,y\",'a\"b' as q,"
         "'a'||char(10)||'b' as nl,null as n;\n"),
        ("schema-index-view",
         "create table t(a int,b text);\n"
         "create index i on t(a);\n"
         "create view v as select a from t;\n"
         ".tables\n.schema\n.schema t\n.schema v\n"
         ".tables t%\n"),
        ("errors-continue",
         "create table t(a unique);\n"
         "insert into t values(1);\n"
         "insert into t values(1);\n"
         ".badcmd\n"
         "select * from nosuch;\n"
         "select 42;\n"),
        ("multiline+trigger",
         "create table t(a);\n"
         "create table log(x);\n"
         "create trigger trg after insert on t begin\n"
         "  insert into log values(new.a);\n"
         "  insert into log values(new.a+100);\n"
         "end;\n"
         "insert into t values(5);\n"
         "select 'semi;colon',\n"
         "  'it''s';\n"
         "-- a comment; with semicolon\n"
         "select * from log;\n"),
        ("separator-nullvalue",
         ".separator ;\n.nullvalue NULL\n"
         "select 1,null,'x';\n"),
        ("headers-empty",
         "create table t(a,b);\n.headers on\n"
         "select * from t;\n.headers off\n"
         "select * from t;\n"),
        ("pending-eof", "select 1"),
        ("empty", ""),
        ("mode-bad-then-good",
         ".mode bogus\n.mode csv\nselect 1,2;\n"),
    ]
    for name, script in scripts:
        data = script.encode()
        got = ours([":memory:"], inp=data)
        want = gnu([":memory:"], inp=data)
        check(f"nx-sql {name} vs CLI", got == want,
              f"ours={got} cli={want}")

    arg_cases = [
        ("args-multi",
         [":memory:", "select 1; select 2;", ".mode"]),
        ("args-dot-first",
         [":memory:", ".mode csv", "select 'a,b',2;"]),
        ("args-flags",
         ["-csv", "-header", ":memory:",
          "select 1 as x,'y' as z;"]),
        ("args-error",
         [":memory:", "select * from nosuch;"]),
        ("args-persian",
         [":memory:", "select 'سلام';"]),
    ]
    for name, args in arg_cases:
        got = ours(args)
        want = gnu(args)
        check(f"nx-sql {name} vs CLI", got == want,
              f"ours={got} cli={want}")

    # No DB argument: ours defaults to :memory:
    # (labelled); the CLI is given :memory: explicitly.
    got = ours([], inp=b"select 7;\n")
    want = gnu([":memory:"], inp=b"select 7;\n")
    check("nx-sql no-db-arg stdin vs CLI", got == want,
          f"ours={got} cli={want}")

    # File database written by one, read by the other.
    db = tmp / "shared.db"
    rc, out, err = ours([str(db),
                         "create table t(a);"
                         "insert into t values(11),(22);"])
    check("nx-sql file db write", rc == 0, f"{rc} {err}")
    want = gnu([str(db), "select * from t order by a;"])
    check("nx-sql file db read by CLI",
          want == (0, "11\n22\n", ""), f"{want}")
    rc, out, err = ours([str(db), ".tables",
                         "select sum(a) from t;"])
    check("nx-sql file db read back",
          rc == 0 and out == "t\n33\n", f"{rc} {out} {err}")

    # Labelled divergence: NUL blob prints as X'..'.
    rc, out, err = ours([":memory:", "select x'00ff';"])
    check("nx-sql NUL blob labelled X'..'",
          rc == 0 and out == "X'00FF'\n", f"{rc} {out!r}")
    rc, out, err = ours(["--help"])
    check("nx-sql help", rc == 0 and ".tables" in out, out)
    rc, out, err = ours(["--version"])
    check("nx-sql version",
          rc == 0 and "nx-sql" in out and "SQLite" in out,
          out)
    rc, out, err = ours(["-bogus", ":memory:"])
    check("nx-sql bad flag exit2", rc == 2, f"rc={rc}")
    rc, out, err = ours([str(tmp / "no-dir" / "x.db"),
                         "select 1;"])
    check("nx-sql bad db path exit1",
          rc == 1 and "unable to open" in err,
          f"{rc} {err}")


# ---------------- nx-dev ----------------

def dev_tests(exe, tmp):
    proj = tmp / "devproj"
    (proj / "tests").mkdir(parents=True)
    (proj / "nix.toml").write_text(
        '[package]\nname = "devproj"\nversion = "0.1.0"\n'
        'kind = "app"\ncompiler = "^0.122.0"\n')
    (proj / "nix.lock").write_text(
        '{\n  "direct": {},\n  "format": 2,\n'
        '  "locked_by": "0.122.3",\n  "packages": {},\n'
        '  "root": "devproj"\n}\n')
    (proj / "main.nx").write_text(
        'print("hello from devproj");\n')
    (proj / "tests" / "smoke.nx").write_text(
        'print("smoke");\n')
    os.symlink(ROOT / "nx", proj / "nx")
    os.symlink(ROOT / "nxc-self", proj / "nxc-self")
    env = dict(ENV)
    env["NIX_INCREMENTAL_CACHE_DIR"] = str(tmp / "cache")

    def run(args, cwd=proj, run_env=None):
        rc, out, err = run_app(exe, args, cwd=cwd,
                               env=run_env or env)
        return rc, text(out), text(err)

    rc, out, err = run(["--help"])
    check("nx-dev help", rc == 0 and "bench" in out, out)
    rc, out, err = run([])
    check("nx-dev no args exit2", rc == 2, f"rc={rc}")
    rc, out, err = run(["frobnicate"])
    check("nx-dev unknown command exit2", rc == 2,
          f"rc={rc}")
    rc, out, err = run(["version"])
    check("nx-dev version delegates",
          rc == 0 and "nx-dev 0.1.0" in out
          and "Nox driver" in out, f"{rc} {out} {err}")
    rc, out, err = run(["check"])
    check("nx-dev check", rc == 0, f"{rc} {out} {err}")
    rc, out, err = run(["test"])
    check("nx-dev test PASS",
          rc == 0 and "PASS" in out and "smoke" in out,
          f"{rc} {out} {err}")
    rc, out, err = run(["fmt", "main.nx"])
    check("nx-dev fmt",
          rc == 0 and "print" in out, f"{rc} {out} {err}")
    rc, out, err = run(["build"])
    check("nx-dev build", rc == 0, f"{rc} {out} {err}")
    rc, out, err = run(["run"])
    check("nx-dev run",
          rc == 0 and "hello from devproj" in out,
          f"{rc} {out} {err}")
    rc, out, err = run(["bench", "--runs", "3",
                        "--warmup", "1", "main.nx"])
    check("nx-dev bench",
          rc == 0 and re.search(
              r"bench main\.nx: build [\d.]+ ms, runs 3 "
              r"\(warmup 1\), min [\d.]+ ms, median "
              r"[\d.]+ ms, mean [\d.]+ ms, output \d+ "
              r"bytes/run", out) is not None
          and (proj / "build" / "nx-dev-bench").exists(),
          f"{rc} {out} {err}")
    (proj / "argprog.nx").write_text(
        'print(arg(1));\n')
    rc, out, err = run(["bench", "--runs=2", "--warmup=0",
                        "argprog.nx", "--", "hello"])
    check("nx-dev bench program args",
          rc == 0 and "output 6 bytes/run" in out,
          f"{rc} {out} {err}")
    for name, args in [("bench missing file",
                        ["bench", "nope.nx"]),
                       ("bench runs 0",
                        ["bench", "--runs", "0"]),
                       ("bench bad flag",
                        ["bench", "--bogus"])]:
        rc, out, err = run(args)
        check(f"nx-dev {name} exit2", rc == 2, f"rc={rc}")

    # Broken project: child failure propagates.
    (proj / "main.nx").write_text("print(;\n")
    rc, out, err = run(["check"])
    check("nx-dev check broken propagates",
          rc != 0, f"rc={rc} {out} {err}")
    (proj / "main.nx").write_text(
        'print("hello from devproj");\n')

    # Without ./nx: check falls back to nxc-self, the
    # other verbs refuse; NX_DEV_NX overrides.
    bare = tmp / "bareproj"
    bare.mkdir()
    shutil.copy(proj / "nix.toml", bare / "nix.toml")
    shutil.copy(proj / "nix.lock", bare / "nix.lock")
    (bare / "main.nx").write_text('print("bare");\n')
    os.symlink(ROOT / "nxc-self", bare / "nxc-self")
    rc, out, err = run(["check"], cwd=bare)
    check("nx-dev check nxc-self fallback",
          rc == 0 and "nxc-self check" in err,
          f"{rc} {out} {err}")
    rc, out, err = run(["test"], cwd=bare)
    check("nx-dev test needs ./nx exit2", rc == 2,
          f"rc={rc} {err}")
    rc, out, err = run(["fmt"], cwd=bare)
    check("nx-dev fmt needs ./nx exit2", rc == 2,
          f"rc={rc} {err}")
    override = dict(env)
    override["NX_DEV_NX"] = str(ROOT / "nx")
    rc, out, err = run(["check"], cwd=bare,
                       run_env=override)
    check("nx-dev NX_DEV_NX override", rc == 0,
          f"{rc} {out} {err}")


def main():
    for project in ("nx-fd", "nx-diff", "nx-sql", "nx-dev"):
        folder = ROOT / "projects" / project
        for name in ("main.nx", "README.md", "nix.toml",
                     "nix.lock"):
            check(f"{project}/{name} exists",
                  (folder / name).is_file(), "")
        lines = len((folder / "main.nx").read_text(
            encoding="utf-8").splitlines())
        check(f"{project} main.nx <1200 lines",
              lines < 1200, f"{lines}")
        check(f"{project} nix.toml name",
              f'name = "{project}"' in
              (folder / "nix.toml").read_text(), "")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        exes = {}
        for project in ("nx-fd", "nx-diff", "nx-sql",
                        "nx-dev"):
            exe = tmp / project
            r = build_app(project, exe)
            check(f"{project} builds", r.returncode == 0,
                  (r.stdout + r.stderr)[-1000:])
            exes[project] = exe
        fd_tests(exes["nx-fd"], tmp)
        diff_tests(exes["nx-diff"], tmp)
        sql_tests(exes["nx-sql"], tmp)
        dev_tests(exes["nx-dev"], tmp)
        # Hello size unchanged (no compiler touched).
        hello_src = tmp / "hello.nx"
        hello_src.write_text('print("hello");\n')
        hello = tmp / "hello"
        r = subprocess.run(
            [str(ROOT / "nxc-self"), "build", str(hello_src),
             "-O2", "-o", str(hello)],
            capture_output=True, text=True, timeout=300,
            cwd=tmp, env=ENV)
        check("hello builds", r.returncode == 0,
              r.stdout + r.stderr)
        if r.returncode == 0:
            size = hello.stat().st_size
            check("hello 6120 bytes", size == 6120,
                  f"size {size}")
    print(f"item13d_apps: {checks} checks, "
          f"{len(failures)} failures")
    for failure in failures:
        print(f"FAIL {failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
