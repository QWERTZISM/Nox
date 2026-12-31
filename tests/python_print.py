#!/usr/bin/env python3
"""Python-style print, f-strings, String and Vector methods (0.76).

Golden expectations are generated with CPython (format(), str and
list semantics) in this file and compared against compiled Nox
programs. Documented divergences are asserted as Nox behavior:
bool prints true/false, float default conversion is %g, string
methods are byte/ASCII, Vector.index returns -1 and
remove_value returns bool instead of raising, and the seed
rejects f-strings (SEMANTICS S9) while mirroring print.
"""
import shutil, signal, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def build(tmp, src, compiler=FRONTEND, opt="-O2"):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([compiler, "build", str(p), opt, "-o", str(exe)],
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout, stderr="", compiler=FRONTEND):
    r, exe = build(tmp, src, compiler=compiler)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout and q.stderr == stderr,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r} want {stdout!r}/{stderr!r}")

def expect_reject(tmp, name, src, needle, compiler=FRONTEND):
    r, _ = build(tmp, src, compiler=compiler)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

def expect_trap(tmp, name, src):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 101 and "panic: " in q.stderr,
          f"rc={q.returncode} err={q.stderr[:200]!r}")

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # ---- print ----
        expect(tmp, "print multi", """
let age=30;
print("your age is", age, "old");
print(1, 2.5, true, "x");
print();
print("a", "b", sep="-", end="!\\n");
print("x", end="", flush=true);
print("y");
print("only", sep="-", end="\\n", file=stdout, flush=false);
""", "your age is 30 old\n1 2.5 true x\n\na-b!\nxy\nonly\n")
        expect(tmp, "print stderr", """
print("out");
print("err", file=stderr);
print("both", 1, sep=":", file=stderr, end="\\n");
""", "out\n", "err\nboth:1\n")
        expect(tmp, "print defer", """
defer print("deferred", 42, sep=":");
defer print("legacy");
print("body");
""", "body\nlegacy\ndeferred:42\n")
        expect(tmp, "print seed mirror", """
let age=30;
print("your age is", age, "old");
print("a", "b", sep="-", end="!\\n");
print("err", file=stderr);
defer print("deferred", 42, sep=":");
print("body");
""", "your age is 30 old\na-b!\nbody\ndeferred:42\n", "err\n",
            compiler=SEED)
        expect(tmp, "print legacy single", """
print(42);
print("hi");
print(true);
print(1.5);
""", "42\nhi\ntrue\n1.5\n")
        for name, src, needle in [
            ("print unknown kw", 'print(1, bogus=2);',
             "unknown print keyword argument bogus"),
            ("print positional after kw", 'print(1, sep="-", 2);',
             "positional argument follows keyword"),
            ("print sep type", 'print(1, sep=2);', "type mismatch"),
            ("print flush type", 'print(1, flush=1);', "type mismatch"),
            ("print file value", 'print(1, file=banana);',
             "print file must be stdout or stderr"),
            ("print duplicate kw", 'print(1, sep="-", sep="+");',
             "duplicate print keyword argument sep"),
            ("print record arg", 'struct P { x:int; }\nlet p=P(1);\nprint(p, 2);',
             "scalar, string or bool"),
        ]:
            expect_reject(tmp, name, src, needle)

        # ---- f-strings: golden format specs vs CPython ----
        cases = [
            (30, ""), (30, "05d"), (-30, "05d"), (30, "+d"), (30, " d"),
            (30, ">6"), (30, "<6"), (30, "^7"), (30, "*^8"), (-30, "=6"),
            (255, "#x"), (255, "#08x"), (-255, "x"), (8, "#o"), (5, "#b"),
            (-5, "b"), (65, "c"), (30, "04"), ("hi", ">6"), ("hi", "<6s"),
            ("hi", "^7"), ("hello", ".3s"), ("ab", "05s"),
            (3.14159, ".2f"), (3.14159, "08.2f"), (-3.14159, "+.1f"),
            (0.25, ".1%"), (12345.678, ".2e"), (1.5, "g"), (1.5, ">8.2f"),
            (True, ""), (True, "d"), (True, ">6"), (False, "05d"),
        ]
        lines = []
        expected = []
        for idx, (value, spec) in enumerate(cases):
            if isinstance(value, bool):
                Nox = "true" if value else "false"
                want = format(value, spec)
                if spec == "":
                    want = "true" if value else "false"
            elif isinstance(value, str):
                Nox = f'"{value}"'
                want = format(value, spec)
            else:
                Nox = repr(value)
                want = format(value, spec)
            lines.append(f'print(f"{{({Nox}):{spec}}}");')
            expected.append(want)
        expect(tmp, "fstring golden specs", "\n".join(lines) + "\n",
               "\n".join(expected) + "\n")
        expect(tmp, "fstring expressions", """
let age=30;
let pi=3.14159;
print(f"your age is {age}");
print(f"pi={pi:.2f} next={age+1} double={age*2:04d}");
print(f"{{literal}} {age} }}");
print(f"nested {f"inner {age}"} done");
print(f"quoted {"hi":^7} end");
let name="bob";
print(f"{name!r} {name!s:>6}");
print("plain {age} {{x}}");
let plain="{not interpolated}";
print(plain);
""", "your age is 30\npi=3.14 next=31 double=0060\n"
     "{literal} 30 }\nnested inner 30 done\nquoted   hi    end\n"
     "'bob'    bob\nplain {age} {{x}}\n{not interpolated}\n")
        expect(tmp, "fstring value", """
let age=30;
let s=f"age {age}!";
print(s);
print(len(s));
print(f"literal only");
""", "age 30!\n7\nliteral only\n")
        for name, src, needle in [
            ("fstring unknown name", 'print(f"{nope}");', "undefined variable"),
            ("fstring wrong type spec", 'let s="x";\nprint(f"{s:.2f}");',
             "does not match string"),
            ("fstring int s spec", 'let n=3;\nprint(f"{n:s}");',
             "does not match numeric"),
            ("fstring grouping", 'print(f"{3:,}");', "grouping"),
            ("fstring nested spec", 'let w=5;\nprint(f"{3:{w}}");',
             "nested replacement"),
            ("fstring single brace", 'print(f"single }");', "single }"),
            ("fstring seed subset", 'print(f"hi {1}");', "seed subset"),
        ]:
            compiler = SEED if "seed" in name else FRONTEND
            expect_reject(tmp, name, src, needle, compiler=compiler)

        # ---- String methods: golden vs CPython ----
        # Each row: Nox statements binding `out` (String) or printing
        # directly, and the CPython-computed expected line.
        rows = []
        def row(name, setup, expr, want):
            rows.append((name, setup, expr, want))
        row("upper", 'let s=String.from("Hello, World");',
            "s.upper()", "Hello, World".upper())
        row("lower", 'let s=String.from("Hello, World");',
            "s.lower()", "Hello, World".lower())
        row("strip", 'let s=String.from("  hi \\t");',
            "s.strip()", "  hi \t".strip())
        row("strip chars", 'let s=String.from("xxhixx");',
            's.strip("x")', "xxhixx".strip("x"))
        row("lstrip", 'let s=String.from("  hi  ");',
            "s.lstrip()", "  hi  ".lstrip())
        row("rstrip", 'let s=String.from("  hi  ");',
            "s.rstrip()", "  hi  ".rstrip())
        row("title", 'let s=String.from("hello world");',
            "s.title()", "hello world".title())
        row("capitalize", 'let s=String.from("hELLO");',
            "s.capitalize()", "hELLO".capitalize())
        row("replace", 'let s=String.from("aaa");',
            's.replace("aa","b")', "aaa".replace("aa", "b"))
        row("replace count", 'let s=String.from("aaa");',
            's.replace("a","b",2)', "aaa".replace("a", "b", 2))
        row("replace empty", 'let s=String.from("abc");',
            's.replace("","-")', "abc".replace("", "-"))
        row("removeprefix", 'let s=String.from("unbelievable");',
            's.removeprefix("un")', "unbelievable".removeprefix("un"))
        row("removesuffix", 'let s=String.from("testing");',
            's.removesuffix("ing")', "testing".removesuffix("ing"))
        row("center", 'let s=String.from("ab");',
            "s.center(5)", "ab".center(5))
        row("center fill", 'let s=String.from("ab");',
            's.center(6,"*")', "ab".center(6, "*"))
        row("ljust", 'let s=String.from("ab");',
            's.ljust(5,".")', "ab".ljust(5, "."))
        row("rjust", 'let s=String.from("ab");',
            "s.rjust(5)", "ab".rjust(5))
        row("zfill", 'let s=String.from("-42");',
            "s.zfill(5)", "-42".zfill(5))
        for name, setup, expr, want in rows:
            expect(tmp, f"string {name}",
                   f'import "std/string.nx";\n{setup}\n'
                   f'let out={expr};\nprint(out.to_string());\n',
                   want + "\n")
        expect(tmp, "string predicates", """
import "std/string.nx";
let a=String.from("hello");
print(a.startswith("he"));
print(a.endswith("lo"));
print(a.find("ll"));
print(a.rfind("l"));
print(a.index("e"));
print(a.count("l"));
print(a.contains("ell"));
let d=String.from("123");
print(d.isdigit());
print(d.isalpha());
print(d.isalnum());
let w=String.from(" \\t");
print(w.isspace());
let e=String.from("");
print(e.isdigit());
print(e.count(""));
print(a.find("z"));
""", "true\ntrue\n2\n3\n1\n2\ntrue\ntrue\nfalse\ntrue\ntrue\nfalse\n1\n-1\n")
        expect(tmp, "string split join partition", """
import "std/string.nx";
let csv=String.from("a,b,,c");
let parts=csv.split(",");
print(parts.length());
let sep=String.from("-");
let joined=sep.join(move parts);
print(joined.to_string());
let ws=String.from("  a  b c ");
let words=ws.split();
print(words.length());
let limited=csv.split(",",1);
print(limited.length());
let right=csv.rsplit(",",1);
print(right.length());
let p=String.from("key=value=1");
let triple=p.partition("=");
print(triple.length());
let bar=String.from("|");
let pjoined=bar.join(move triple);
print(pjoined.to_string());
let q=String.from("abc");
let none_parts=q.rpartition("x");
let qjoined=bar.join(move none_parts);
print(qjoined.to_string());
""", "4\na-b--c\n3\n2\n2\n3\nkey|=|value=1\n||abc\n")
        expect(tmp, "legacy string functions", """
import "std/string_ops.nx";
print(str_upper("hi there"));
print(str_lower("HI"));
print(str_strip("  x  "));
print(str_replace("aaa","a","b"));
print(str_find("hello","ll"));
print(str_count("hello","l"));
print(str_startswith("hello","he"));
print(str_endswith("hello","lo"));
""", "HI THERE\nhi\nx\nbbb\n2\n2\ntrue\ntrue\n")
        expect_trap(tmp, "string index trap", """
import "std/string.nx";
let s=String.from("hello");
print(s.index("z"));
""")
        expect_trap(tmp, "string split empty sep trap", """
import "std/string.nx";
let s=String.from("hello");
let parts=s.split("");
print(parts.length());
""")
        expect_trap(tmp, "string center fill trap", """
import "std/string.nx";
let s=String.from("ab");
let out=s.center(5,"**");
print(out.to_string());
""")

        # ---- Vector methods ----
        expect(tmp, "vector python methods", """
import "std/vector.nx";
let v=Vector<long long>();
v.append(3); v.append(1); v.append(2); v.append(2);
v.sort();
print(v.at(0)); print(v.at(1)); print(v.at(2)); print(v.at(3));
print(v.index(2));
print(v.index(99));
print(v.count(2));
print(v.remove_value(2));
print(v.remove_value(99));
print(v.length());
v.insert(0,0);
v.insert(99,9);
v.insert(-1,8);
print(v.at(0)); print(v.at(v.length()-1));
print(v.pop());
print(v.pop(0));
print(v.pop(-1));
let w=Vector<long long>();
w.append(7); w.append(6);
v.extend(move w);
print(v.length());
let c=v.copy();
print(c.length());
v.reverse();
print(v.at(0));
v.sort_descending();
print(v.at(0));
v.clear();
print(v.is_empty());
print(c.length());
""", "1\n2\n2\n3\n1\n-1\n2\ntrue\nfalse\n3\n0\n9\n9\n0\n8\n5\n5\n6\n7\ntrue\n5\n")
        expect(tmp, "vector string sort", """
import "std/vector.nx";
let names=Vector<string>();
names.append("pear"); names.append("apple"); names.append("fig");
names.sort();
print(names.at(0)); print(names.at(1)); print(names.at(2));
print(names.index("fig"));
print("apple" < "banana");
""", "apple\nfig\npear\n1\ntrue\n")
        expect(tmp, "vector float sort", """
import "std/vector.nx";
let v=Vector<double>();
v.append(2.5); v.append(1.5); v.append(3.5);
v.sort();
print(v.at(0)); print(v.at(2));
print(v.index(2.5));
""", "1.5\n3.5\n1\n")
        expect_trap(tmp, "vector pop trap", """
import "std/vector.nx";
let v=Vector<long long>();
v.append(1);
print(v.pop(5));
""")
        expect_reject(tmp, "vector sort move-only reject", """
import "std/string.nx";
let v=Vector<String>();
v.append(String.from("b"));
v.sort();
""", "copyable element type")

    if failures:
        print(f"python_print {checks - len(failures)}/{checks} PASS")
        for failure in failures:
            print("FAIL", failure)
        raise SystemExit(1)
    print(f"python_print {checks} PASS")

if __name__ == "__main__":
    main()
