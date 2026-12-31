#!/usr/bin/env python3
"""Owned length-carrying String (std/string.nx, 0.61).

Ownership exactly-once (heap audit), use-after-move rejects, bounds
traps, embedded NUL, large strings, equality/hash, conversion trap,
allocator fault injection on growth, Vector<String> and
HashMap<string,String>. Frontend only: the C seed subset (SEMANTICS
S9) does not include generic classes, asserted as a reject.
"""
import os, shutil, signal, subprocess, tempfile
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

IMP = 'import "std/string.nx";\n'

def build(tmp, src, opt="-O2", audit=True, compiler=FRONTEND):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "t"
    if exe.exists(): exe.unlink()
    args = [compiler, "build", str(p), opt, "-o", str(exe)]
    if audit: args.insert(4, "--audit-heap")
    r = subprocess.run(args, capture_output=True, text=True, timeout=60, cwd=ROOT)
    return r, exe

def expect_out(tmp, name, src, expected, opt="-O2"):
    r, exe = build(tmp, src, opt=opt)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    ok = (q.returncode == 0 and q.stdout == expected
          and "0 live blocks, 0 live bytes" in q.stderr)
    check(name, ok, f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:200]!r}")

def expect_reject(tmp, name, src, needle="", compiler=FRONTEND):
    r, _ = build(tmp, src, audit=False, compiler=compiler)
    ok = r.returncode != 0 and needle in (r.stdout + r.stderr)
    check(name, ok, f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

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

        for opt in ("-O0", "-O2"):
            expect_out(tmp, f"basic {opt}", IMP + """
let s=String.from("hello");
s.append(" "); s.append_byte(119); s.append_repeat("or",2); s.append("ld");
print(s.length()); print(s.to_string()); print(s.byte_at(0));
print(s.is_empty()); let empty0=String(); print(empty0.is_empty());
let e=String(); print(e.length()); print(e.to_string()=="");
""", "13\nhello wororld\n104\nfalse\ntrue\n0\ntrue\n", opt=opt)

        expect_out(tmp, "embedded nul", IMP + """
let s=String.from("a");
s.append_byte(0); s.append("b");
print(s.length()); print(s.byte_at(1)); print(s.find_byte(0));
print(s.equals_text("a")); print(s.starts_with_text("a"));
let c=s.clone(); print(c.equals_owned(move s));
""", "3\n0\n1\nfalse\ntrue\ntrue\n")

        expect_out(tmp, "equality hash substring", IMP + """
let a=String.from("abcdef");
let b=a.substring(2,5);
let c=String.from("cde");
print(b.to_string()); print(b.hash()==c.hash());
print(b.equals_owned(move c));
let d=String.from("cdf");
print(b.hash()==d.hash());
print(a.equals_text("abcdef")); print(a.starts_with_text("abc"));
print(a.find_byte(101)); print(a.find_byte(122));
""", "cde\ntrue\ntrue\nfalse\ntrue\ntrue\n4\n-1\n")

        expect_out(tmp, "large 1MiB", IMP + """
let s=String.with_capacity(1048576);
s.append_repeat("abcdefgh",131072);
print(s.length());
let sum:long long=0;
for i in range(0,s.length()) {sum=sum+(long long)s.byte_at(i);}
print(sum);
s.truncate(8); print(s.to_string());
let p=s.pop_byte(); print(p.unwrap()); print(s.length());
s.clear(); print(s.is_empty());
""", "1048576\n105381888\nabcdefgh\n104\n7\ntrue\n")

        expect_out(tmp, "collections", IMP + """
import "std/hashmap.nx";
let v=Vector<String>();
v.push(String.from("one")); v.push(String.from("two"));
print(v.length());
let w=v.pop(); print(w.to_string());
let m=HashMap<string,String>();
m.put("k",String.from("value"));
let got=m.take("k"); let val=got.take(); print(val.to_string());
print(m.is_empty());
let joined=String.from(",a,,"); let parts=joined.split_byte(44);
print(parts.length());
let p1=parts.pop(); print(p1.length());
let p0=parts.pop(); print(p0.length());
let pa=parts.pop(); print(pa.to_string());
""", "2\ntwo\nvalue\ntrue\n4\n0\n0\na\n")

        expect_out(tmp, "append_owned consumes", IMP + """
let a=String.from("ab");
let b=String.from("cd");
a.append_owned(move b);
print(a.to_string()); print(a.capacity()>=4);
a.set_byte(0,65); print(a.to_string());
""", "abcd\ntrue\nAbcd\n")

        # Ownership rejects: no implicit copy, no use after move.
        expect_reject(tmp, "copy reject",
                      IMP + 'let a=String.from("x"); let b=a;',
                      "move-only")
        expect_reject(tmp, "use after move",
                      IMP + 'let a=String.from("x"); let b=move a; print(a.length());')
        expect_reject(tmp, "equals needs move",
                      IMP + 'let a=String.from("x"); let b=String.from("x"); print(a.equals_owned(b));',
                      "move-only")
        expect_reject(tmp, "seed subset", IMP + 'let a=String.from("x"); print(a.length());',
                      compiler=SEED)

        # Bounds and conversion failures are defined panics (exit 101).
        expect_trap(tmp, "byte_at oob", IMP + 'let s=String.from("ab"); print(s.byte_at(2));')
        expect_trap(tmp, "byte_at negative", IMP + 'let s=String.from("ab"); print(s.byte_at(-1));')
        expect_trap(tmp, "substring oob", IMP + 'let s=String.from("ab"); let t=s.substring(0,3); print(t.length());')
        expect_trap(tmp, "to_string nul",
                    IMP + 'let s=String.from("a"); s.append_byte(0); print(s.to_string());')
        expect_trap(tmp, "reserve negative", IMP + 'let s=String(); s.reserve(-1);')

        # extend_bytes bulk append (0.86): exact bytes across
        # growth, empty append, reject/trap edges.
        expect_out(tmp, "extend_bytes growth", IMP + """
let v=Vector<unsigned char>();
v.extend_bytes("abc",3);
v.extend_bytes("",0);
let i:long long=0;
while i<1000 {v.extend_bytes("0123456789",10);i=i+1;}
print(v.length());
print(v.at(0));
print(v.at(10002));
""", "10003\n97\n57\n")
        expect_reject(tmp, "extend_bytes element type",
                      IMP + 'let v=Vector<long long>(); v.extend_bytes("ab",2);',
                      "extend_bytes requires Vector<unsigned char>")
        expect_trap(tmp, "extend_bytes negative",
                    IMP + 'let v=Vector<unsigned char>(); v.extend_bytes("ab",-1);')

        # Allocator fault injection: every failure point during
        # growth traps definedly; first success audits zero live.
        src = IMP + """
let s=String();
for i in range(0,200) {s.append("abcdefgh");}
print(s.length());
"""
        r, exe = build(tmp, src)
        check("fault-injection build", r.returncode == 0,
              (r.stdout + r.stderr)[:300])
        if r.returncode == 0:
            n = 1
            while n <= 64:
                env = dict(os.environ, NIX_HEAP_FAIL_AT=str(n))
                q = subprocess.run([str(exe)], capture_output=True,
                                   text=True, timeout=30, env=env)
                if q.returncode == 0:
                    check("fault-injection first success",
                          q.stdout == "1600\n"
                          and "0 live blocks, 0 live bytes" in q.stderr,
                          f"n={n} out={q.stdout!r} err={q.stderr[:200]!r}")
                    break
                check(f"fault-injection trap n={n}",
                      q.returncode == 101, f"rc={q.returncode}")
                n += 1
            else:
                check("fault-injection terminates", False, "no success in 64")

    if failures:
        print(f"{checks - len(failures)}/{checks} string checks passed")
        for f in failures:
            print("FAIL", f)
        raise SystemExit(1)
    print(checks, "string checks passed")

if __name__ == "__main__":
    main()
