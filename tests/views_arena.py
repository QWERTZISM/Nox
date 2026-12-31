#!/usr/bin/env python3
"""Borrowed views + TempArena (std/vector.nx, std/string.nx,
std/arena.nx, 0.122).

BorrowedView is an index-range view re-validated by the live
owner at every access: subrange reads without clone/substring
copies, stale/forged ranges trap, move-only copy-out stays
rejected. TempArena is the explicitly scoped recyclable text
arena: checkpoint/rewind LIFO, epoch-invalidated views trap
after rewind, capacity is retained and reused, materialized
copies survive. The legacy string arena is unchanged. StringMap (std/string_map.nx) is the
owned-key map: HashMap<String,V> does not compile (move-only
key) and HashMap<string,V> keys built dynamically are retained
in the legacy arena until exit, so insert/remove churn there
grows RSS without bound; StringMap keys live in one owned blob
with compaction, and churn RSS stays bounded by the live set.
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

IMP = ('import "std/vector.nx";\nimport "std/string.nx";\n'
       'import "std/arena.nx";\n')

def build(tmp, src, opt="-O2", audit=True):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "t"
    if exe.exists(): exe.unlink()
    args = [FRONTEND, "build", str(p), opt, "-o", str(exe)]
    if audit: args.insert(4, "--audit-heap")
    r = subprocess.run(args, capture_output=True, text=True,
                       timeout=60, cwd=ROOT)
    return r, exe

def expect_out(tmp, name, src, expected, opt="-O2"):
    r, exe = build(tmp, src, opt=opt)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    ok = (q.returncode == 0 and q.stdout == expected
          and "0 live blocks, 0 live bytes" in q.stderr)
    check(name, ok, f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:200]!r}")

def expect_reject(tmp, name, src, needle=""):
    r, _ = build(tmp, src, audit=False)
    ok = r.returncode != 0 and needle in (r.stdout + r.stderr)
    check(name, ok, f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

def expect_trap(tmp, name, src, needle="panic: "):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    check(name, q.returncode == 101 and needle in q.stderr,
          f"rc={q.returncode} err={q.stderr[:200]!r}")

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        for opt in ("-O0", "-O2"):
            expect_out(tmp, f"vector view {opt}", IMP + """
let v=Vector<long long>();
for i in range(0,10) { v.push(i*10); }
let view=v.view(2,5);
print(v.view_length(view)); print(view.length());
print(v.at(view,0)); print(v.at(view,2));
let sub=v.view_slice(view,1,3);
print(v.at(sub,0)); print(sub.length());
let cloned=v.clone(view);
print(cloned.length()); print(cloned.at(1));
print(v.length());
let all=v.view_all(); print(v.view_length(all));
let empty=v.view(4,4);
print(empty.is_empty()); print(v.view_length(empty));
let got=v.get(view,9); print(got.is_none());
let hit=v.get(view,1); print(hit.unwrap());
let total:long long=0;
let it=v.view_indices(view);
while it.has_next() { total=total+v.at(view,it.next()); }
print(total);
""", "3\n3\n20\n40\n30\n2\n3\n30\n10\n10\ntrue\n0\ntrue\n30\n90\n",
                       opt=opt)

        expect_out(tmp, "vector view mutation is live", IMP + """
let v=Vector<long long>();
for i in range(0,5) { v.push(i); }
let view=v.view(1,4);
v.set(2,99);
print(v.at(view,1));
v.view_set(view,0,77);
print(v.at(1));
v.view_reverse(view);
print(v.at(1)); print(v.at(3));
v.push(5);
print(v.view_length(view));
""", "99\n77\n3\n77\n3\n")

        expect_out(tmp, "string view", IMP + """
let s=String.from("hello world");
let sv=s.view(6,11);
print(s.view_length(sv)); print(s.view_byte_at(sv,0));
print(s.view_equals_text(sv,"world"));
print(s.view_equals_text(sv,"worl"));
print(s.view_starts_with_text(sv,"wor"));
print(s.view_starts_with_text(sv,"orld"));
let world=String.from("world");
print(s.view_hash(sv)==world.hash());
print(s.view_find_byte(sv,114));
print(s.view_find_byte(sv,122));
let sub=s.view_slice(sv,1,3);
print(s.view_equals_text(sub,"or"));
let owned=s.view_substring(sv);
print(owned.to_string());
print(s.view_to_string(sv));
print(s.length());
""", "5\n119\ntrue\nfalse\ntrue\nfalse\ntrue\n2\n-1\ntrue\nworld\nworld\n11\n")

        expect_out(tmp, "arena checkpoint rewind nested", IMP + """
let arena=TempArena.with_capacity(64);
arena.append("base:");
let outer=arena.checkpoint();
arena.append("temp-"); arena.append_i64(42);
let av=arena.view_since(outer);
print(arena.view_length(av));
print(arena.view_equals_text(av,"temp-42"));
print(arena.view_byte_at(av,0));
print(arena.view_find_byte(av,45));
let kept=arena.materialize(av);
let inner=arena.checkpoint();
arena.append("!");
print(arena.view_equals_text(arena.view_since(inner),"!"));
arena.rewind(inner);
print(arena.length());
print(arena.view_equals_text(arena.view_since(outer),"temp-42"));
let cap=arena.capacity();
arena.rewind(outer);
print(arena.length()); print(arena.capacity()==cap);
print(kept.to_string());
let again=arena.checkpoint();
arena.append("again");
print(arena.view_equals_text(arena.view_since(again),"again"));
arena.rewind(again);
arena.reset();
print(arena.length()); print(arena.is_empty());
print(arena.capacity()>=cap);
""", "7\ntrue\n116\n4\ntrue\n12\ntrue\n5\ntrue\ntemp-42\ntrue\n0\ntrue\ntrue\n")

        expect_out(tmp, "arena churn reuses capacity", IMP + """
let arena=TempArena();
let total:long long=0;
for i in range(0,10000) {
    let mark=arena.checkpoint();
    arena.append("prefix-");
    arena.append_i64(i);
    arena.append_repeat("0123456789abcdef",4);
    let view=arena.view_since(mark);
    total=total+arena.view_length(view);
    if arena.view_find_byte(view,45)!=6 { total=total+1000000; }
    arena.rewind(mark);
}
print(total);
print(arena.length());
print(arena.capacity()<4096);
""", "748890\n0\ntrue\n")


        # ---- StringMap: owned keys, no arena retention ----
        IMP_SM = ('import "std/string_map.nx";\n'
                  'import "std/hashmap.nx";\n')
        expect_out(tmp, "string map owned/text keys", IMP_SM + """
let m=StringMap<long long>();
print(m.is_empty());
print(m.put(String.from("red"),10));
print(m.put_text("blue",42));
print(m.put(String.from("red"),12));
print(m.length());
let v=m.get(String.from("blue")); print(v.unwrap());
let r=m.get_text("red"); print(r.unwrap());
print(m.contains_text("green"));
print(m.get_or_text("green",7));
let k0=m.key_at(0); print(k0.to_string());
print(m.value_at(1));
let total:long long=0;
let it=m.indices();
while it.has_next() { total=total+m.value_at(it.next()); }
print(total);
print(m.remove(String.from("red")));
print(m.length());
print(m.remove_text("red"));
let taken=m.take_text("blue"); print(taken.unwrap());
print(m.is_empty());
let e=String(); print(m.put(move e,1));
let nul=String(); nul.append_byte(97); nul.append_byte(0);
nul.append_byte(98);
print(m.put(nul.clone(),2));
let nv=m.get(move nul); print(nv.unwrap());
let ev=m.get_text(""); print(ev.unwrap());
m.reserve(1000); m.reserve_key_bytes(4096);
print(m.put_text("after-reserve",3));
m.clear(); print(m.length()); print(m.stored_key_bytes());
""", "true\ntrue\ntrue\nfalse\n2\n42\n12\nfalse\n7\nred\n"
     "42\n54\ntrue\n1\nfalse\n42\ntrue\ntrue\ntrue\n2\n1\n"
     "true\n0\n0\n")
        expect_out(tmp, "string map churn compacts blob", IMP_SM + """
let c=StringMap<long long>();
for i in range(0,2000) {
    let key=String.from("key-"); key.append_i64(i);
    key.append("-0123456789abcdef");
    c.put(move key,i);
}
print(c.length());
for i in range(0,1990) {
    let key=String.from("key-"); key.append_i64(i);
    key.append("-0123456789abcdef");
    c.remove(move key);
}
print(c.length());
print(c.key_bytes());
print(c.stored_key_bytes()<=c.key_bytes()+8192);
let last=c.get_text("key-1999-0123456789abcdef");
print(last.unwrap());
""", "2000\n10\n250\ntrue\n1999\n")
        # The shape StringMap replaces, and move-only values
        # (P4: put/take transfer, copy-out stays rejected;
        # full coverage in tests/p4_sort_stringmap.py).
        expect_reject(tmp, "HashMap<String,V> move-only key",
                      IMP_SM + 'let m=HashMap<String,long long>();'
                               'm.put(String.from("a"),1);',
                      "move-only")
        expect_out(tmp, "StringMap<String> move-only value",
                   IMP_SM + 'let m=StringMap<String>();'
                            'm.put_text("a",String.from("v"));'
                            'let got=m.take_text("a");'
                            'let val=got.take();'
                            'print(val.to_string());',
                   "v\n")
        expect_reject(tmp, "StringMap<String> copy-out",
                      IMP_SM + 'let m=StringMap<String>();'
                               'm.put_text("a",String.from("v"));'
                               'let got=m.get_text("a");',
                      "move-only")
        # RSS churn: same insert/remove window through the
        # legacy arena keys and through owned keys. Legacy
        # retains every distinct key until exit; owned is
        # bounded by the 100-entry live window.
        churn_src = IMP_SM + """
function make_key(i:long long):String {
    let k=String.from("churn-key-");
    k.append_i64(i);
    k.append("-0123456789abcdef0123456789abcdef0123456789abcdef");
    return move k;
}
if arg(1)=="legacy" {
    let m=HashMap<string,long long>();
    for i in range(0,200000) {
        let k=make_key(i);
        m.put(k.to_string(),i);
        if i>=100 {
            let old=make_key(i-100);
            m.remove(old.to_string());
        }
    }
    print(m.length());
} else {
    let m=StringMap<long long>();
    for i in range(0,200000) {
        m.put(make_key(i),i);
        if i>=100 { m.remove(make_key(i-100)); }
    }
    print(m.length());
    print(m.stored_key_bytes());
}
"""
        r, exe = build(tmp, churn_src, audit=False)
        check("string map churn builds", r.returncode == 0,
              (r.stdout + r.stderr)[:300])
        if r.returncode == 0:
            # Small helper process, so the fork does not
            # charge the child with this process's pages.
            helper = (
                "import os,sys\n"
                "pid=os.fork()\n"
                "if pid==0:\n"
                "    fd=os.open(os.devnull,os.O_WRONLY)\n"
                "    os.dup2(fd,1); os.dup2(fd,2)\n"
                "    os.execv(sys.argv[1],"
                "[sys.argv[1],sys.argv[2]])\n"
                "_,status,ru=os.wait4(pid,0)\n"
                "print(status,ru.ru_maxrss)\n")
            rss = {}
            for mode in ("owned", "legacy"):
                r = subprocess.run(
                    [sys.executable, "-c", helper, str(exe),
                     mode], capture_output=True, text=True,
                    timeout=120)
                status, rss[mode] = (int(x)
                                     for x in r.stdout.split())
                check(f"string map churn {mode} exits clean",
                      status == 0,
                      f"status={status} err={r.stderr[:200]!r}")
            print(f"string map churn peak RSS: owned "
                  f"{rss['owned']/1024:.1f}MiB legacy "
                  f"{rss['legacy']/1024:.1f}MiB")
            check("owned-key churn RSS bounded vs legacy arena",
                  rss["legacy"] > rss["owned"] + 8192,
                  f"owned={rss['owned']}KiB "
                  f"legacy={rss['legacy']}KiB")

        # Stale and forged views/marks trap; they never read
        # recycled or out-of-range storage.
        expect_trap(tmp, "vector view oob",
                    IMP + 'let v=Vector<long long>(); v.push(1);'
                          'let view=v.view(0,2); print(v.view_length(view));',
                    "borrowed view out of range")
        expect_trap(tmp, "vector view negative",
                    IMP + 'let v=Vector<long long>(); v.push(1);'
                          'let view=v.view(-1,1); print(v.view_length(view));',
                    "borrowed view out of range")
        expect_trap(tmp, "vector at(view) oob",
                    IMP + 'let v=Vector<long long>(); v.push(1);'
                          'let view=v.view_all(); print(v.at(view,1));',
                    "borrowed view index out of range")
        expect_trap(tmp, "vector view stale after shrink",
                    IMP + 'let v=Vector<long long>(); v.push(1); v.push(2);'
                          'let view=v.view(0,2); let gone=v.pop();'
                          'print(v.at(view,0));',
                    "borrowed view out of range")
        expect_trap(tmp, "forged vector view",
                    IMP + 'let v=Vector<long long>(); v.push(1);'
                          'let view=BorrowedView(0,1000000,0);'
                          'print(v.at(view,0));',
                    "borrowed view out of range")
        expect_trap(tmp, "string view stale after truncate",
                    IMP + 'let s=String.from("hello");'
                          'let view=s.view(0,5); s.truncate(2);'
                          'print(s.view_byte_at(view,0));',
                    "borrowed view out of range")
        expect_trap(tmp, "arena view after rewind",
                    IMP + 'let a=TempArena(); let m=a.checkpoint();'
                          'a.append("temp"); let view=a.view_since(m);'
                          'a.rewind(m); print(a.view_byte_at(view,0));',
                    "arena view used after rewind")
        expect_trap(tmp, "arena view after reset",
                    IMP + 'let a=TempArena(); a.append("temp");'
                          'let view=a.view_all(); a.reset();'
                          'a.append("other");'
                          'print(a.view_equals_text(view,"temp"));',
                    "arena view used after rewind")
        expect_trap(tmp, "arena rewind out of order",
                    IMP + 'let a=TempArena(); let m1=a.checkpoint();'
                          'a.append("x"); let m2=a.checkpoint();'
                          'a.rewind(m1);',
                    "stale or out-of-order mark")
        expect_trap(tmp, "arena rewind twice",
                    IMP + 'let a=TempArena(); let m=a.checkpoint();'
                          'a.append("x"); a.rewind(m); a.rewind(m);',
                    "stale or out-of-order mark")
        expect_trap(tmp, "arena view_since after rewind",
                    IMP + 'let a=TempArena(); let m=a.checkpoint();'
                          'a.append("x"); a.rewind(m);'
                          'let view=a.view_since(m);'
                          'print(a.view_length(view));',
                    "arena view used after rewind")

        # Copy-out through a view keeps the move-only rule.
        expect_reject(tmp, "at(view) move-only element",
                      IMP + 'let v=Vector<String>();'
                            'v.push(String.from("x"));'
                            'let view=v.view_all();'
                            'print(v.at(view,0).length());',
                      "copies a move-only")
        expect_reject(tmp, "get(view) move-only element",
                      IMP + 'let v=Vector<String>();'
                            'v.push(String.from("x"));'
                            'let view=v.view_all();'
                            'let g=v.get(view,0); print(g.is_some());',
                      "copies a move-only")
        expect_reject(tmp, "clone(view) move-only element",
                      IMP + 'let v=Vector<String>();'
                            'v.push(String.from("x"));'
                            'let view=v.view_all();'
                            'let c=v.clone(view); print(c.length());',
                      "copies a move-only")

    if failures:
        print(f"{checks - len(failures)}/{checks} view/arena checks passed")
        for f in failures:
            print("FAIL", f)
        raise SystemExit(1)
    print(f"{checks}/{checks} view/arena checks passed")

if __name__ == "__main__":
    main()
