#!/usr/bin/env python3
"""Microbenchmark: borrowed views + TempArena vs the copy/churn
patterns they replace (0.122). Not part of `make test`: timings
on a shared box are evidence, not a gate. Outputs are verified
identical before any timing is reported.

  struct subrange sum : clone-whole-Vector per pass (the only
                        pre-view way to hand a subrange to a
                        consumer without consuming the owner)
                        vs at(view,i) vs plain at(i)
  string subrange hash: substring copy + hash vs view_hash
                        (hash loop dominates; expect parity)
  string field compare: substring copy + equals vs
                        view_equals_text (early exit)
  text churn RSS      : discarded legacy concat (monotonic
                        arena, retained until exit) vs
                        TempArena checkpoint/append/rewind

Sums use wrapping_add so checked-arithmetic cost does not mask
the copy cost being measured; that choice is labelled in the
output. Peak RSS is wait4 ru_maxrss.
"""
import os, shutil, statistics, subprocess, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
TRIALS = 5

STRUCT_HEAD = """
import "std/vector.nx";
struct Point { x: long long; y: long long; }
struct Plot { center: Point; w: long long; h: long long; }
let v=Vector<Plot>();
for i in range(0,100000) { v.push(Plot(Point(i,i+1),i+2,i+3)); }
let total:long long=0;
"""
STRUCT_TAIL = """
print(total);
"""
SUM_BODY = ("total=wrapping_add(total,wrapping_add("
            "wrapping_add(p.center.x,p.center.y),"
            "wrapping_add(p.w,p.h)));")

PROGRAMS = {
    "struct_clone": STRUCT_HEAD + """
for r in range(0,2000) {
    let c=v.clone();
    for i in range(10000,20000) { let p=c.at(i); %s }
}
""" % SUM_BODY + STRUCT_TAIL,
    "struct_view": STRUCT_HEAD + """
let view=v.view(10000,20000);
for r in range(0,2000) {
    for i in range(0,v.view_length(view)) {
        let p=v.at(view,i); %s
    }
}
""" % SUM_BODY + STRUCT_TAIL,
    "struct_at": STRUCT_HEAD + """
for r in range(0,2000) {
    for i in range(10000,20000) { let p=v.at(i); %s }
}
""" % SUM_BODY + STRUCT_TAIL,
    "string_substring_hash": """
import "std/string.nx";
let s=String();
s.append_repeat("0123456789abcdef",6250);
let total:long long=0;
for r in range(0,20000) {
    let part=s.substring(10000,20000);
    total=wrapping_add(total,part.hash());
}
print(total);
""",
    "string_view_hash": """
import "std/string.nx";
let s=String();
s.append_repeat("0123456789abcdef",6250);
let view=s.view(10000,20000);
let total:long long=0;
for r in range(0,20000) {
    total=wrapping_add(total,s.view_hash(view));
}
print(total);
""",
    "string_substring_equals": """
import "std/string.nx";
let s=String();
s.append_repeat("0123456789abcdef",6250);
let total:long long=0;
for r in range(0,20000) {
    let part=s.substring(10000,20000);
    if part.equals_text("zzzzzzzzzz") { total=total+1; }
    total=total+part.length();
}
print(total);
""",
    "string_view_equals": """
import "std/string.nx";
let s=String();
s.append_repeat("0123456789abcdef",6250);
let view=s.view(10000,20000);
let total:long long=0;
for r in range(0,20000) {
    if s.view_equals_text(view,"zzzzzzzzzz") { total=total+1; }
    total=total+s.view_length(view);
}
print(total);
""",
    "churn_legacy_concat": """
let total:long long=0;
for i in range(0,1000000) {
    let s=concat("prefix-",
        "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef");
    total=total+(long long)len(s);
}
print(total);
""",
    "churn_temp_arena": """
import "std/arena.nx";
let arena=TempArena();
let total:long long=0;
for i in range(0,1000000) {
    let mark=arena.checkpoint();
    arena.append("prefix-");
    arena.append("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef");
    let view=arena.view_since(mark);
    total=total+arena.view_length(view);
    arena.rewind(mark);
}
print(total);
""",
}

def build(tmp, name, src):
    p = tmp / f"{name}.nx"; p.write_text(src)
    exe = tmp / name
    r = subprocess.run([FRONTEND, "build", str(p), "-O2",
                        "-o", str(exe)],
                       capture_output=True, text=True, timeout=120,
                       cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit(f"{name} build failed: {r.stdout}{r.stderr}")
    return exe

def run_once(exe, out_path):
    pid = os.fork()
    if pid == 0:
        fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
        os.dup2(fd, 1)
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, 2)
        os.execv(str(exe), [str(exe)])
    start = time.perf_counter()
    _, status, usage = os.wait4(pid, 0)
    wall = time.perf_counter() - start
    if status != 0:
        raise SystemExit(f"{exe} exited with status {status}")
    return wall, usage.ru_maxrss, Path(out_path).read_text().strip()

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        results = {}
        for name, src in PROGRAMS.items():
            exe = build(tmp, name, src)
            walls, rss, out = [], 0, None
            for _ in range(TRIALS):
                wall, peak, out = run_once(exe, str(tmp / "out.txt"))
                walls.append(wall)
                rss = max(rss, peak)
            results[name] = (statistics.median(walls), min(walls),
                             rss / 1024, out)
        pairs = [("struct_clone", "struct_view"),
                 ("struct_clone", "struct_at"),
                 ("string_substring_hash", "string_view_hash"),
                 ("string_substring_equals", "string_view_equals"),
                 ("churn_legacy_concat", "churn_temp_arena")]
        for a, b in pairs:
            if results[a][3] != results[b][3]:
                raise SystemExit(
                    f"output mismatch {a}={results[a][3]} "
                    f"{b}={results[b][3]}")
        print(f"{'program':26} {'median ms':>10} {'min ms':>9} "
              f"{'peak RSS MiB':>13}  output")
        for name, (med, mn, rss, out) in results.items():
            print(f"{name:26} {med*1000:10.1f} {mn*1000:9.1f} "
                  f"{rss:13.1f}  {out}")
        print("note: struct sums use wrapping_add to isolate "
              "copy cost from checked arithmetic")

if __name__ == "__main__":
    main()
