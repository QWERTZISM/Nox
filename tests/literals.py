#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Python-style list/dict literals and indexing (0.89).

[a, b] is Vector<T> and {k: v} is HashMap<K,V> with the element
type inferred from the first element (or the expected type);
empty literals require an annotation, mixed types are a compile
error, and indexing xs[i]/m[k] reads and writes through the
collection. The parity checks at the end prove the canonical
let-bound literal emits the same IR as the old constructor +
push/put form (only source-offset string names are normalized).
Literals are frontend-only: the C seed rejects them (SEMANTICS S9).
"""
import re, shutil, subprocess, tempfile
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

def build(tmp, src, compiler=FRONTEND):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([compiler, "build", str(p), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:200]!r} want {stdout!r}")

def expect_reject(tmp, name, src, needle, compiler=FRONTEND):
    r, _ = build(tmp, src, compiler=compiler)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

def expect_trap(tmp, name, src, needle):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 101 and needle in q.stderr,
          f"rc={q.returncode} err={q.stderr[:200]!r}")

V = 'import "std/vector.nx";\n'
H = 'import "std/hashmap.nx";\n'

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # Field-bench Phase 1 (0.121): hex digits e/f are not
        # exponent/float-suffix; 0x1e/0x1f/0xFF are integers.
        expect(tmp, "radix literals e/f digits", """
let a: long long = 0x1f;
let b: long long = 0x1e;
let c: long long = 0xFF;
let d: long long = 0b1010;
print(a, b, c, d);
""", "31 30 255 10\n")
        # Field-bench Phase 2 (0.121): sort is heapsort O(n log n),
        # not stable; duplicates/strings/floats/descending covered.
        expect(tmp, "sort heapsort", V + """
let v=Vector<long long>();
let x: long long = 12345;
let i: long long = 0;
while i < 100000 {
    x = (x * 1103515245 + 12345) & 2147483647;
    v.push(x % 1000);
    i = i + 1;
}
v.sort();
let ok: long long = 1;
i = 1;
while i < 100000 {
    if v.at(i) < v.at(i-1) { ok = 0; }
    i = i + 1;
}
print(ok, v.at(0), v.at(99999));
v.sort_descending();
print(v.at(0), v.at(99999));
let s=Vector<string>();
s.push("pear"); s.push("apple"); s.push("kiwi");
s.sort();
print(s.at(0), s.at(2));
""", "1 0 999\n999 0\napple pear\n")
        expect(tmp, "list basics", V + """
let xs=[1,2,3];
print(xs.at(0)+xs[1]+xs[-1]);
print(xs.length());
xs[1]=20;
xs.push(4);
print(xs[1]+xs[3]);
print(xs[-1]);
""", "6\n3\n24\n4\n")
        expect(tmp, "dict basics", H + """
let m={"a":1,"b":2};
print(m["a"]+m["b"]);
m["c"]=3;
m["a"]=10;
print(m["a"]+m["c"]);
print(m.length());
let got=m.get("b");
print(got.unwrap());
""", "3\n13\n3\n2\n")
        expect(tmp, "inferred kinds", V + H + """
let floats=[1.5,2];
print(floats[0]+floats[1]);
let bools=[true,false];
print(bools[0]);
let chars=['a','b'];
print(chars[1]);
let words=["hi","yo"];
print(words[0]);
let byint={1:"one",2:"two"};
print(byint[2]);
let neg=[-5,5];
print(neg[0]+neg[1]);
""", "3.5\ntrue\n98\nhi\ntwo\n0\n")
        expect(tmp, "annotated and empty", V + H + """
let empty:Vector<int>=[];
print(empty.length());
let emptymap:HashMap<string,int>={};
print(emptymap.length());
let annotated:Vector<int>=[5,6];
print(annotated[0]+annotated[1]);
let scores:HashMap<string,int>={"a":7};
print(scores["a"]);
""", "0\n0\n11\n7\n")
        expect(tmp, "nested literals", V + H + """
let nested=[[1,2],[3]];
print(nested.length());
let inner=nested.pop();
print(inner[0]);
let first=nested.pop();
print(first[0]+first[1]);
let grid={"row":[1,2,3]};
let opt=grid.take("row");
let row=opt.take();
print(row[2]);
let table=[{"a":1},{"a":2}];
let entry=table.pop();
print(entry["a"]);
print([[1],[2,3]].length());
""", "2\n3\n3\n3\n2\n2\n")
        expect(tmp, "temporary methods and index", V + H + """
print([10,20,30][2]);
print({"x":42}["x"]);
print([1,2,3].length());
print([3,1,2].index(1));
print([1,2,3].length()+[4].length());
let opt={"a":42}.get("a");
print(opt.unwrap());
print({"a":42}.get("a").unwrap());
print([[1,2],[3]].pop()[0]);
[1,2,3].push(4);
[5,6][0]=7;
[9,9];
print("done");
""",
            "30\n42\n3\n1\n4\n42\n42\n3\ndone\n")
        expect(tmp, "duplicate keys and trailing comma", H + V + """
let dup={"a":1,"a":2,};
print(dup.length()+dup["a"]);
let xs=[1,2,];
print(xs.length());
""", "3\n2\n")
        expect(tmp, "return argument field", V + H + """
class Bag {
    public let items:Vector<long long>;
    public let scores:HashMap<string,long long>;
    public constructor() {
        self.items=[1,2,3];
        self.scores={"a":42};
    }
}
function sum(xs:Vector<long long>):long long { return xs[0]+xs[1]; }
function make():Vector<long long> { return [7,8,9]; }
print(sum([10,32]));
let made=make();
print(made[2]);
let bag=Bag();
print(bag.items[2]);
print(bag.scores["a"]);
bag.items[0]=100;
print(bag.items[0]);
""", "42\n9\n3\n42\n100\n")
        expect(tmp, "move elements", V + 'import "std/string.nx";\n' + """
let a=String.from("hello");
let xs=[move a, String.from("yo")];
let last=xs.pop();
print(last.length());
let first=xs.pop();
print(first.length());
""", "2\n5\n")
        expect(tmp, "cleanup exactly once", V + H + """
class Ticket {
    public let id:int;
    public constructor(i:int) { self.id=i; }
    destructor() { print("drop",self.id); }
}
let xs=[Ticket(1),Ticket(2)];
print(xs.length());
let taken=xs.pop();
print(taken.id);
print([Ticket(3),Ticket(4)].length());
[Ticket(5)];
for i in range(0,2) {
    print([Ticket(6+(int)i)].length());
}
let m={"a":Ticket(9)};
print(m.length());
print({"b":Ticket(8)}.length());
print("end");
""", "2\n2\ndrop 4\ndrop 3\n2\ndrop 5\ndrop 6\n1\ndrop 7\n1\n1\ndrop 8\n1\nend\ndrop 9\ndrop 2\ndrop 1\n")
        expect(tmp, "header and loop literals", V + H + """
if {"a":1}.length()>0 { print(111); }
let total=0;
for i in range(0,[10,20,30].length()) { total=total+i; }
print(total);
let n=0;
while [1,2].length()>n { n=n+1; }
print(n);
""", "111\n3\n2\n")
        expect(tmp, "borrow generic header not dict", """
abstract class Source<T> {
    protected let value:T;
    protected constructor(x:T) {self.value=x;}
    public abstract const function read():T;
}
class Item<T> extends Source<T> {
    public constructor(x:T) {super(x);}
    public override const function read():T {return self.value;}
}
let item=Item<int>(42);
borrow item as src:Source<int> {
    print(src.read());
}
""", "42\n")
        expect(tmp, "old forms unchanged", V + H + """
let nums=Vector<int>();
nums.push(20);
nums.push(22);
print(nums.at(0)+nums.at(1));
print(nums[0]);
let scores=HashMap<string,int>();
scores.put("blue",42);
print(scores["blue"]);
""", "42\n20\n42\n")

        for name, src, needle in [
            ("empty list", V + "let xs=[];",
             "empty list literal requires a type annotation"),
            ("empty dict", H + "let m={};",
             "empty dict literal requires a type annotation"),
            ("mixed list", V + 'let xs=[1,"two"];',
             "list element type mismatch in literal: expected long long, got string"),
            ("mixed int float", V + "let xs=[1,2.5];",
             "list element type mismatch in literal: expected long long, got double"),
            ("mixed dict value", H + 'let m={"a":1,"b":"x"};',
             "dict value type mismatch in literal: expected long long, got string"),
            ("mixed dict key", H + 'let m={1:"a","b":2};',
             "dict key type mismatch in literal: expected long long, got string"),
            ("unhashable key", H + V + "let m={[1]:2};",
             "dict literal key must be an integer or string, got Vector<long long>"),
            ("list no import", "let xs=[1,2];",
             'list literal requires import "std/vector.nx"'),
            ("dict no import", 'let m={"a":1};',
             'dict literal requires import "std/hashmap.nx"'),
            ("const index write", V + "const ys=[3];\nys[0]=4;",
             "mutable method requires mutable receiver"),
            ("copy-out index", V + "let xs=[[1]];\nlet y=xs[0];",
             "indexing copies a move-only element"),
            ("annotated mismatch", V + 'let xs:Vector<int>=[1,"x"];',
             "list element type mismatch in literal: expected int, got string"),
            ("scalar expected", V + "let x:int=[1,2];",
             "type mismatch, expected i32, got Vector<long long>"),
            ("void method value", V + "let x=[1].push(2);",
             "void method used as a value"),
        ]:
            expect_reject(tmp, name, src, needle)

        expect_trap(tmp, "missing key", H + 'let m={"a":1};\nprint(m["missing"]);',
                    "panic: key not found")
        expect_trap(tmp, "index out of bounds", V + "let xs=[1,2];\nprint(xs[5]);",
                    "panic: index out of bounds")
        expect_trap(tmp, "negative out of bounds", V + "let xs=[1,2];\nprint(xs[-3]);",
                    "panic: index out of bounds")

        # Seed divergence: literals are frontend-only (S9).
        expect_reject(tmp, "seed rejects list", "let xs=[1,2];\nprint(1);",
                      "expected identifier", compiler=SEED)
        expect_reject(tmp, "seed rejects dict", 'let m={"a":1};',
                      "expected identifier", compiler=SEED)

        # IR parity: canonical let-bound literal vs old form.
        # Same filename and line alignment; only @str<offset>
        # names (derived from source position) are normalized.
        def ir(src):
            p = tmp / "parity.nx"; p.write_text(src)
            r = subprocess.run([FRONTEND, "ir", str(p)],
                               capture_output=True, text=True, timeout=60, cwd=ROOT)
            assert r.returncode == 0, r.stdout + r.stderr
            return re.sub(r"@str\d+", "@str", r.stdout)

        old = V + H + """let xs=Vector<long long>();
xs.push(1);
xs.push(2);
xs.push(3);
print(xs.at(0)+xs.at(2));
let m=HashMap<string,long long>();
m.put("a",1);
m.put("b",2);
let got=m.get("a");
print(got.unwrap());
"""
        new = V + H + """let xs=[1,2,3];



print(xs.at(0)+xs.at(2));
let m={"a":1,"b":2};


let got=m.get("a");
print(got.unwrap());
"""
        check("IR parity list+dict", ir(old) == ir(new), "IR differs")
        old_a = V + """let xs=Vector<int>();
xs.push(5);
xs.push(6);
print(xs.at(0)+xs.at(1));
"""
        new_a = V + """let xs:Vector<int>=[5,6];


print(xs.at(0)+xs.at(1));
"""
        check("IR parity annotated", ir(old_a) == ir(new_a), "IR differs")

    print(f"literals: {checks} checks, {len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1 if failures else 0)

if __name__ == "__main__":
    main()
