#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 12 tape property testing: std/testing_property.nx.

Compiles and runs one Nox program that property-tests
real surfaces (Vector sort, string reverse, base64
roundtrip, HashMap put/get against an in-program
oracle, checked arithmetic, Draw API bounds) with
exact case counts, then proves shrinking and replay:
a deliberately failing x>10 property shrinks to the
minimal counterexample x=11 with token
nixprop1:42:1:11, a vector property shrinks to the
single element 91 (tape 1,91), failure-identity
locking keeps code 7 at x=501 instead of crossing
into code 8 at x=11, and replaying each token
reproduces the exact failure. Also covers token
codec edges/malformations, Gen determinism, Draw
edges, zero cases, shrink budget, the 600-line
module budget, the PROFILE_CATALOG.md row, heap
audit, and must-use Result on prop_replay.
"""
import os
import subprocess
import sys
import tempfile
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
        print(f"FAIL {name}: {detail}")


APP = r'''
import "std/testing_property.nx";
import "std/hashmap.nx";
import "std/nx/base64.nx";

// Runners consume the body closure, so reused bodies
// come from factories (fresh literal per run).
function make_fail_body():PropBody {
    return closure (d:Draw):long long {
        let x=d.int_range(0,1000);
        if x>10 {return 7;}
        return 0;
    };
}
function make_identity_body():PropBody {
    return closure (d:Draw):long long {
        let x=d.int_range(0,1000);
        if x>500 {return 7;}
        if x>10 {return 8;}
        return 0;
    };
}
function show(name:string,r:PropResult):void {
    print(name,r.passed,r.cases_run,r.failing_case,r.failure_code,r.seed,
          r.original_tape.length(),r.shrunk_tape.length(),r.shrink_evals,
          r.shrink_accepted,r.token.to_string());
}

let sort_body:PropBody=closure (d:Draw):long long {
    let v=d.vector_ints(0,24,-50,50);
    let orig=v.clone();
    v.sort();
    for i in range(1,v.length()) { if v.at(i-1)>v.at(i) {return 101;} }
    if v.length()!=orig.length() {return 102;}
    let sum_a:long long=0; let sum_b:long long=0;
    let sq_a:long long=0; let sq_b:long long=0;
    for i in range(0,v.length()) {
        sum_a=sum_a+v.at(i); sq_a=sq_a+v.at(i)*v.at(i);
        sum_b=sum_b+orig.at(i); sq_b=sq_b+orig.at(i)*orig.at(i);
    }
    if sum_a!=sum_b || sq_a!=sq_b {return 103;}
    orig.sort();
    for i in range(0,v.length()) { if v.at(i)!=orig.at(i) {return 104;} }
    return 0;
};
show("sort",prop_run(sort_body,42,200));

let rev_body:PropBody=closure (d:Draw):long long {
    let s=d.string_bytes(0,32);
    let rev=String();
    let i=s.length()-1;
    while i>=0 { rev.append_byte(s.byte_at(i)); i=i-1; }
    if rev.length()!=s.length() {return 201;}
    let back=String();
    let j=rev.length()-1;
    while j>=0 { back.append_byte(rev.byte_at(j)); j=j-1; }
    if !back.equals_owned(s.clone()) {return 202;}
    return 0;
};
show("reverse",prop_run(rev_body,7,200));

let b64_body:PropBody=closure (d:Draw):long long {
    let s=d.string_bytes(0,48);
    let enc=base64_b64encode(s.clone());
    let dec_r=base64_b64decode(enc.to_string());
    if dec_r.is_err() {return 301;}
    let dec=dec_r.take();
    if !dec.equals_owned(s.clone()) {return 302;}
    return 0;
};
show("base64",prop_run(b64_body,99,200));

let map_body:PropBody=closure (d:Draw):long long {
    let keys=d.vector_ints(0,20,0,15);
    let vals=d.vector_ints(20,20,-1000,1000);
    let m=HashMap<long long,long long>();
    for i in range(0,keys.length()) { let _p=m.put(keys.at(i),vals.at(i)); }
    let distinct:long long=0;
    for i in range(0,keys.length()) {
        let first=true;
        for j in range(0,i) { if keys.at(j)==keys.at(i) {first=false;} }
        if first {distinct=distinct+1;}
        let expected:long long=0;
        for j in range(0,keys.length()) {
            if keys.at(j)==keys.at(i) {expected=vals.at(j);}
        }
        if m.get_or(keys.at(i),-999999)!=expected {return 401;}
        if !m.contains(keys.at(i)) {return 402;}
    }
    if m.length()!=distinct {return 403;}
    if m.contains(1000000) {return 404;}
    return 0;
};
show("hashmap",prop_run(map_body,1234,200));

let arith_body:PropBody=closure (d:Draw):long long {
    let a=d.int_range(-1000000,1000000);
    let b=d.int_range(-1000000,1000000);
    if (a+b)-b!=a {return 501;}
    if a*b!=b*a {return 502;}
    if b!=0 {
        if (a/b)*b+a%b!=a {return 503;}
    }
    if d.draw_bool() {
        if a-a!=0 {return 504;}
    }
    return 0;
};
show("arith",prop_run(arith_body,2026,500));

let api_body:PropBody=closure (d:Draw):long long {
    let c=d.choice(5);
    if c<0 || c>=5 {return 601;}
    let below=d.int_below(10);
    if below<0 || below>=10 {return 602;}
    let text=d.string_ascii(0,16);
    for i in range(0,text.length()) {
        let b=(long long)text.byte_at(i);
        if b<32 || b>126 {return 603;}
    }
    return 0;
};
show("api",prop_run(api_body,5,200));

// Deliberately failing: fails iff x>10, minimal x=11.
let f1=prop_run(make_fail_body(),42,100);
print("fail-x",f1.passed,f1.cases_run,f1.failing_case,f1.failure_code,
      f1.original_tape.length(),f1.shrunk_tape.length(),
      f1.shrunk_tape.at(0),f1.shrink_evals,f1.shrink_accepted,
      f1.token.to_string());
let rep=f1.report(); print("fail-report",rep.to_string());
let f2=prop_run(make_fail_body(),42,100);
print("fail-deterministic",f2.token.equals_owned(f1.token.clone()),
      f2.failing_case==f1.failing_case,f2.shrink_evals==f1.shrink_evals,
      f2.original_tape.length()==f1.original_tape.length());
let replay_r=prop_replay(make_fail_body(),f1.token.clone());
let replay=replay_r.take();
print("fail-replay",replay.passed,replay.failure_code,replay.cases_run,
      replay.token.equals_owned(f1.token.clone()));
let draw_r=Draw.from_token(f1.token.clone());
let draw=draw_r.take();
print("fail-shrunk-x",draw.int_range(0,1000),draw.consumed(),draw.overran());

// Failing vector property: shrinks to one element, 91.
let vec_body:PropBody=closure (d:Draw):long long {
    let v=d.vector_ints(0,16,0,100);
    for i in range(0,v.length()) { if v.at(i)>90 {return 9;} }
    return 0;
};
let vf=prop_run(vec_body,42,100);
print("fail-vec",vf.passed,vf.cases_run,vf.failing_case,vf.failure_code,
      vf.original_tape.length(),vf.shrunk_tape.length(),vf.shrink_evals,
      vf.shrink_accepted,vf.token.to_string());
let vdraw_r=Draw.from_token(vf.token.clone());
let vdraw=vdraw_r.take();
let vv=vdraw.vector_ints(0,16,0,100);
print("fail-vec-case",vv.length(),vv.at(0));

// Failure-identity locking: code 7 (x>500) must shrink
// to 501, never cross into code 8 (x>10) at 11.
let tape900=Vector<unsigned long long>(); tape900.push(900);
let sh7=prop_shrink_tape(make_identity_body(),tape900.clone(),7,20000);
print("identity7",sh7.tape.length(),sh7.tape.at(0),sh7.evals,sh7.accepted);
let tape300=Vector<unsigned long long>(); tape300.push(300);
let sh8=prop_shrink_tape(make_identity_body(),tape300.clone(),8,20000);
print("identity8",sh8.tape.length(),sh8.tape.at(0),sh8.evals,sh8.accepted);
let tape5=Vector<unsigned long long>(); tape5.push(5);
let sh0=prop_shrink_tape(make_identity_body(),tape5.clone(),7,20000);
print("shrink-nonfailing",sh0.tape.length(),sh0.tape.at(0),sh0.evals,
      sh0.accepted);

// Token codec edges and malformations.
let big_tape=Vector<unsigned long long>();
let maxu:unsigned long long=18446744073709551615;
big_tape.push(maxu); big_tape.push(0); big_tape.push(42);
let tok=prop_token_encode(-9223372036854775807-1,big_tape.clone());
print("token-big",tok.to_string());
let dec_r=prop_token_decode(tok.clone());
let dec=dec_r.take();
print("token-big-dec",dec.seed,dec.tape.length(),dec.tape.at(0)==maxu,
      dec.tape.at(1),dec.tape.at(2));
let empty_tok=prop_token_encode(-5,Vector<unsigned long long>());
print("token-empty",empty_tok.to_string());
let edec_r=prop_token_decode_text("nixprop1:-5:0:");
let edec=edec_r.take();
print("token-empty-dec",edec.seed,edec.tape.length());
let bad1=prop_token_decode_text("");
let bad2=prop_token_decode_text("nixprop1:");
let bad3=prop_token_decode_text("nixprop1:1:2:5");
let bad4=prop_token_decode_text("nixprop2:1:0:");
let bad5=prop_token_decode_text("nixprop1:1:1:5,");
let bad6=prop_token_decode_text("nixprop1:1:1:18446744073709551616");
let bad7=prop_token_decode_text("nixprop1:9223372036854775808:0:");
let bad8=prop_token_decode_text("nixprop1:1:0:x");
print("token-bad",bad1.unwrap_err(),bad2.unwrap_err(),bad3.unwrap_err(),
      bad4.unwrap_err(),bad5.unwrap_err(),bad6.unwrap_err(),
      bad7.unwrap_err(),bad8.unwrap_err());
let bad_replay=prop_replay_text(make_identity_body(),"junk");
print("replay-bad",bad_replay.unwrap_err());

// Gen determinism: same seed, same stream; seed 43 differs.
let g1=Gen(42); let g2=Gen(42); let g3=Gen(43);
let same=true; let differs=false;
for i in range(0,8) {
    let a=g1.next_draw(); let b=g2.next_draw(); let c=g3.next_draw();
    let av=a.raw(); let bv=b.raw(); let cv=c.raw();
    if av!=bv {same=false;}
    if av!=cv {differs=true;}
}
print("gen-determinism",same,differs,g1.cases_started(),g1.seed());
let seeded_draw=Draw.seeded(42);
let gg=Gen(42); let gen_draw=gg.next_draw();
print("gen-seeded-match",seeded_draw.raw()==gen_draw.raw());

// Draw edges, replay overrun, full-range int_range.
let edge=Draw.seeded(1);
print("draw-edges",edge.int_range(5,5),edge.choice(1),edge.choice(0),
      edge.int_below(0),edge.int_below(1));
let swapped=Draw.from_tape(Vector<unsigned long long>());
let sv=swapped.int_range(10,-10);
let rec=swapped.recorded_tape();
print("draw-overrun",sv,swapped.consumed(),swapped.overran(),
      swapped.is_replay(),rec.length());
let full=Draw.from_tape(Vector<unsigned long long>());
print("draw-fullrange",full.int_range(-9223372036854775807-1,
      9223372036854775807));

// Zero cases passes vacuously; a tiny shrink budget
// still returns the failing case, evals capped at 3.
let zero=prop_run(make_identity_body(),42,0);
print("zero-cases",zero.passed,zero.cases_run,zero.failing_case,
      zero.token.length());
let budgeted=prop_run_budget(make_fail_body(),42,100,3);
print("budget",budgeted.passed,budgeted.failure_code,
      budgeted.shrink_evals,budgeted.shrunk_tape.length());
'''

EXPECTED = """\
sort true 200 -1 0 42 0 0 0 0
reverse true 200 -1 0 7 0 0 0 0
base64 true 200 -1 0 99 0 0 0 0
hashmap true 200 -1 0 1234 0 0 0 0
arith true 500 -1 0 2026 0 0 0 0
api true 200 -1 0 5 0 0 0 0
fail-x false 1 0 7 1 1 11 27 1 nixprop1:42:1:11
fail-report prop: FAILED code 7 at case 0 of 1 run (seed 42), tape 1 -> 1 draws, token nixprop1:42:1:11
fail-deterministic true true true true
fail-replay false 7 1 true
fail-shrunk-x 11 1 false
fail-vec false 2 1 9 5 2 197 4 nixprop1:42:2:1,91
fail-vec-case 1 91
identity7 1 501 535 1
identity8 1 11 27 1
shrink-nonfailing 1 5 1 0
token-big nixprop1:-9223372036854775808:3:18446744073709551615,0,42
token-big-dec -9223372036854775808 3 true 0 42
token-empty nixprop1:-5:0:
token-empty-dec -5 0
token-bad 22 22 22 22 22 22 22 22
replay-bad 22
gen-determinism true true 8 42
gen-seeded-match true
draw-edges 5 0 -1 0 0
draw-overrun -10 1 true true 0
draw-fullrange 0
zero-cases true 0 -1 0
budget false 7 3 1
"""

REJECT = """
import "std/testing_property.nx";
function make_body():PropBody {
    return closure (d:Draw):long long { return 0; };
}
prop_replay_text(make_body(),"nixprop1:1:0:");
"""


def build(src_text, src_name, exe):
    src = ROOT / src_name
    src.write_text(src_text)
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    try:
        return subprocess.run(
            [FRONTEND, "build", str(src), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=300, cwd=ROOT,
            env=env)
    finally:
        src.unlink(missing_ok=True)


def main():
    module = ROOT / "std" / "testing_property.nx"
    lines = len(module.read_text().splitlines())
    check("module under 600 lines", lines < 600, f"{lines} lines")
    catalog = (ROOT / "PROFILE_CATALOG.md").read_text()
    check("catalog lists module",
          "`std/testing_property.nx`" in catalog)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe = tmp / "propapp"
        r = build(APP, ".item12-property.nx", exe)
        check("property build", r.returncode == 0,
              (r.stdout + r.stderr)[:1500])
        if r.returncode == 0:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=120, cwd=ROOT)
            check("property rc", q.returncode == 0, q.stderr[-500:])
            check("property heap", "0 live blocks" in q.stderr,
                  q.stderr[-300:])
            # Passing rows carry a trailing space (empty token).
            got = "\n".join(line.rstrip()
                            for line in q.stdout.splitlines()) + "\n"
            check("property exact stdout", got == EXPECTED,
                  f"got:\n{got}\nwant:\n{EXPECTED}")
            rows = {line.split()[0]: line.split()
                    for line in got.splitlines() if line.split()}
            passing = ["sort", "reverse", "base64", "hashmap",
                       "arith", "api"]
            total = sum(int(rows[name][2]) for name in passing
                        if name in rows)
            check("passing case total 1500", total == 1500,
                  f"total={total}")
            check("shrunk x is minimal 11",
                  rows.get("fail-shrunk-x", [])[1:2] == ["11"]
                  and rows.get("fail-x", [])[-1:]
                  == ["nixprop1:42:1:11"],
                  str(rows.get("fail-x")))
            check("identity locking 501 not 11",
                  rows.get("identity7", [])[1:3] == ["1", "501"]
                  and rows.get("identity8", [])[1:3] == ["1", "11"],
                  str(rows.get("identity7")))
        reject_exe = tmp / "rejectapp"
        r = build(REJECT, ".item12-property-reject.nx", reject_exe)
        check("must-use Result enforced",
              r.returncode != 0
              and "Result must be used" in (r.stdout + r.stderr),
              f"rc={r.returncode} "
              f"out={(r.stdout + r.stderr)[:300]!r}")
    if failures:
        print(f"{checks - len(failures)}/{checks} "
              "item12_property checks passed")
        for failure in failures:
            print("FAIL", failure)
        return 1
    print(checks, "item12_property checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
