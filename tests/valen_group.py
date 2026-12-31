"""Valen-inspired group borrowing, churn rules, JSON diagnostics,
and call-site noalias (0.117).

Kill criteria for the spike (checked here and in the tranche
report): no currently-accepted corpus program may start rejecting
(parity gate), checker time on dense inputs must not regress
materially, and the formal model must state the invalidation rule
(formal/group_borrow.smt2, G1-G8).
"""
import json
import os
import subprocess
import tempfile
from pathlib import Path

checks = 0


def run(*cmd, code=0):
    global checks
    p = subprocess.run(cmd, text=True, capture_output=True, timeout=60,
                       env=dict(os.environ, NIX_HEAP_LIMIT="1024"))
    assert p.returncode == code, (cmd, p.returncode, p.stdout, p.stderr)
    checks += 1
    return p


buf = "let a:int[]=alloc(3);a[0]=1;a[1]=2;a[2]=3;"
good = [
    # Two mutable aliases to one buffer coexist (group join).
    (buf + """borrow_mut a as v {
        borrow_mut a as w { w[0]=42; }
        print(v[0]);
    }
    print(a[0]);""", "42\n42"),
    # Shared alias joins an exclusive group; writer still writes.
    (buf + """borrow_mut a as v {
        borrow a as w { print(w[1]); }
        v[1]=7;print(v[1]);
    }
    print(a[1]);""", "2\n7\n7"),
    # Three-deep group, writes visible through every alias.
    (buf + """borrow_mut a as v {
        borrow_mut a as w {
            borrow_mut a as u { u[2]=9; }
            print(w[2]);
        }
        print(v[2]);
    }""", "9\n9"),
    # Group join inside a loop, per iteration.
    (buf + """for i in range(0,3){
        borrow_mut a as v {
            borrow_mut a as w { w[0]=w[0]+1; }
            print(v[0]);
        }
    }""", "2\n3\n4"),
    # Record owner: inline fields through two mutable aliases.
    ("""struct Point { x:int; y:int; }
    let p=Point(1,2);
    borrow_mut p as v {
        borrow_mut p as w { w.x=40; }
        v.y=v.y+2;
        print(v.x+v.y);
    }
    print(p.x+p.y);""", "44\n44"),
    # Slice (child group) ended before the join: churn rule satisfied.
    (buf + """borrow_mut a as v {
        let s=slice(v,0,2);print(s[0]);end_view(s);
        borrow_mut a as w { w[0]=5; }
        print(v[0]);
    }""", "1\n5"),
]
bad = [
    # No upgrade: borrow_mut joining a shared borrow stays rejected.
    (buf + "borrow a as v { borrow_mut a as w { w[0]=1; } }",
     "mutable owner"),
    # Churn: owner drop/move while group aliases live.
    (buf + "borrow_mut a as v { borrow_mut a as w { drop(a); } }",
     "lifetime"),
    (buf + "borrow_mut a as v { let b=move a; }",
     "local owner"),
    # Live child-group slice blocks the join (used later, no shorten).
    (buf + """borrow_mut a as v {
        let s=slice(v,0,2);
        borrow_mut a as w { w[0]=5; }
        print(s[0]);
    }""", "slice"),
    # Shared group alias is still const.
    (buf + "borrow_mut a as v { borrow a as w { w[0]=1; } }",
     "const"),
    # Alias cannot escape the group block.
    (buf + "borrow_mut a as v { borrow_mut a as w { let b=move w; } }",
     "local owner"),
]

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    for i, (src, want) in enumerate(good):
        f = td / f"g{i}.nx"
        f.write_text(src)
        out = td / f"g{i}"
        run("./nxc-self", "build", str(f), "-o", str(out), "-O2")
        p = run(str(out))
        assert p.stdout.strip() == want, (i, p.stdout, want)
        checks += 1
    for i, (src, needle) in enumerate(bad):
        f = td / f"b{i}.nx"
        f.write_text(src)
        p = run("./nxc-self", "check", str(f), code=1)
        assert needle in p.stdout + p.stderr, (i, needle, p.stdout)
        checks += 1

    # JSON diagnostics: one object per line, error + notes, parseable.
    f = td / "diag.nx"
    f.write_text(buf + "let s=slice(a,0,2);drop(a);print(s[0]);")
    p = run("./nxc-self", "check", str(f), "--diag-json", code=1)
    rows = [json.loads(ln) for ln in p.stdout.splitlines() if ln.strip()]
    assert rows and rows[0]["severity"] == "error", rows
    assert rows[0]["line"] >= 1 and rows[0]["col"] >= 1, rows
    assert all("message" in r and "file" in r for r in rows), rows
    checks += 3
    # Text diagnostics remain the default.
    p = run("./nxc-self", "check", str(f), code=1)
    assert ": error: " in p.stdout, p.stdout
    checks += 1

    # Call-site noalias on fresh sret/indirect ABI buffers only;
    # declaration side must stay plain (unknown C callers).
    f = td / "abi.nx"
    f.write_text(
        "struct Big { a:long long; b:long long; c:long long; }\n"
        "extern function c_mk_big(x:long long):Big;\n"
        "unsafe { let r=c_mk_big(3); print(r.a); }")
    p = run("./nxc-self", "ir", str(f))
    assert "call void @c_mk_big(ptr noalias sret(" in p.stdout, \
        p.stdout[:2000]
    assert "declare void @c_mk_big(ptr sret(" in p.stdout, p.stdout[:2000]
    checks += 2

print(f"valen_group: {checks} PASS")
