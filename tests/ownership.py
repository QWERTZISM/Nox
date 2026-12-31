"""Branch ownership, reborrowing, source diagnostics and cleanup order."""
import re
from pathlib import Path
import os
import subprocess
import tempfile

checks=0
def run(*cmd,code=0):
    global checks
    p=subprocess.run(cmd,text=True,capture_output=True,timeout=30,env=dict(os.environ,NIX_HEAP_LIMIT="1024"))
    assert p.returncode==code,(cmd,p.returncode,p.stdout,p.stderr)
    checks+=1
    return p

demo=Path("examples/ownership37.nx").read_text()
ticket=demo.split("function process")[0]
buf="let a:int[]=alloc(2);"
view=buf+"let s=slice(a,0,2);"
owner=ticket+"let t=Ticket(4);\n"
good=[
(demo,"42\n42\n7\n7\n42\n7"),
(ticket+'''function close(ok:bool):void {
    let a=Ticket(1);let b=Ticket(2);
    if ok {let x=move a;defer print(3);return;}
    print(a.read());
}close(true);close(false);''',"3\n1\n2\n1\n2\n1"),
(ticket+'''function choose(ok:bool):Ticket {
    let t=Ticket(1);
    if ok {return move t;}else {drop(t);}
    return Ticket(2);
}
let a=choose(true);let b=choose(false);print(5);''',"1\n5\n2\n1"),
(ticket+'''for i in range(0,4){
    let a=Ticket((int)i);let b=Ticket(9);
    if i==0 {drop(a);continue;}
    if i==2 {let c=move a;break;}
    print(8);
}''',"0\n9\n8\n9\n1\n2\n9"),
(buf+'''if true {let b=move a;print(len(b));}else {drop(a);}
let c:int[]=alloc(2);print(len(c));''',"2\n2"),
(view+'''let child=slice(s,0,1);
if true {end_view(s);}else {end_view(s);}
child[0]=42;end_view(child);let b=move a;print(b[0]);''',"42"),
(view+'''let t=slice(a,0,1);
if true {end_view(s);end_view(t);}else {end_view(t);end_view(s);}
borrow_mut a as b{b[0]=42;}print(a[0]);''',"42"),
('''function f(flag:bool):void{
    let a:int[]=alloc(3);
    if flag {unsafe{let p=&a[0];*p=4;}return;}
    let v=move a;print(len(v));
}f(true);f(false);''',"3"),
(owner+'''borrow t as a {borrow t as b {print(a.read()+b.read());}}
drop(t);''',"8\n4"),
('''let m=hashmap(2);let v:int[]=vector(1);
if false {drop(m);let b=move v;}else {let n=move m;drop(v);}
print(7);''',"7"),
(buf+'''if true {let a:int[]=alloc(1);drop(a);}print(len(a));''',"2"),
('''function consume<T>(x:T):void {
    let a:int[]=alloc(2);
    if true {drop(a);}else {let b=move a;}
    print(x);
}consume<int>(42);''',"42"),
]
bad=[
(buf+"if true {drop(a);}","inconsistent ownership"),
(buf+"if false {let b=move a;}else {print(len(a));}","inconsistent ownership"),
(buf+"if true {drop(a);}else {drop(a);}print(len(a));","conditional move or drop"),
(buf+"if true {drop(a);print(a[0]);}else {drop(a);}","use after move"),
(view+"if true {end_view(s);}drop(a);","inconsistent ownership"),
(view+"if true {end_view(s);}else {end_view(s);}print(s[0]);","after end_view"),
(buf+"while true {let x=move a;break;}","same block"),
(buf+"for i in range(0,2){if true {drop(a);}else {drop(a);}}","declaring block"),
(buf+"borrow a as v{borrow_mut a as w{}}","mutable owner"),
(buf+"borrow_mut a as v{let s=slice(a,0,1);}","exclusively borrowed"),
(buf+"borrow a as v{borrow a as w{w[0]=1;}}","assignment to const"),
(owner+"borrow_mut t as v{print(t.read());}","exclusively borrowed"),
(owner+"let other=move t;\nprint(t.read());","move to other"),
(owner+"drop(t);\nprint(t.read());","after drop"),
(ticket+"function f():Ticket{let t=Ticket(1);let other=move t;return move t;}","move to other"),
(buf+"if true {unsafe {let p=&a[0];}}drop(a);","taking address"),
(buf+"if false {}else {unsafe {let p=&a[0];}}drop(a);","taking address"),
(buf+"borrow_mut a as b {if true {let c=move b;}else {let d=move b;}}","local owner"),
]
# Nested joins must drop arm-local descriptors while retaining ancestor ends.
good.extend([
(Path("examples/ownership38.nx").read_text(),"42\n42\n42\n42"),
(view+'''if true {
    let local=slice(s,0,1);
    if true {end_view(s);end_view(local);}else {end_view(local);end_view(s);}
}else {end_view(s);}drop(a);print(1);''',"1"),
(buf+'''if true {switch true {case true:{drop(a);}case false:{let b=move a;}}}
else {drop(a);}print(2);''',"2"),
("enum E{A,B,C}"+buf+'''switch E.A {
    case E.A,E.B:{let b=move a;print(len(b));}case E.C:{drop(a);}
}''',"2"),
(ticket+'''for i in range(0,4){
    let t=Ticket((int)i);
    switch i {
        case 0:{if true {drop(t);continue;}}
        case 2:{let other=move t;break;}
        default:{print(8);}
    }
}''',"0\n8\n1\n2"),
(buf+'''switch 1 {case 1:{unsafe scoped{let p=&a[0];*p=7;}}}
print(a[0]);drop(a);''',"7"),
('''function f(k:int):void {'''+buf+'''
    switch k {case 0:{unsafe{let p=&a[0];}return;}default:{drop(a);}}
    print(9);
}f(0);f(1);''',"9"),
(buf+'''while true {let b:int[]=alloc(1);
    if true {if true {drop(b);}else {let c=move b;}}else {drop(b);}
    break;
}print(len(a));''',"2"),
])
bad.extend([
(buf+"switch 1{case 1:{drop(a);}}","unmatched switch path"),
(buf+"switch 1{case 1:{drop(a);}default:{}}","inconsistent ownership"),
(buf+"switch true{case true:{drop(a);}case false:{}}","inconsistent ownership"),
(buf+"if true{if false{drop(a);}else{}}else{drop(a);}","inconsistent ownership"),
(buf+"if true{if true{drop(a);}else{drop(a);}}else{}","inconsistent ownership"),
(buf+"switch 1{case 1:{drop(a);}default:{drop(a);}}print(a[0]);","conditional move or drop"),
(view+"switch 1{case 1:{end_view(s);}default:{}}","inconsistent ownership"),
(buf+"switch 1{case 1:{unsafe{let p=&a[0];}}default:{}}drop(a);","taking address"),
(buf+"switch 1{case 1:{}default:{unsafe{let p=&a[0];}}}let b=move a;","taking address"),
(buf+"while true{switch 1{default:{if true{drop(a);}break;}}}","inconsistent ownership across if branches for a"),
(buf+"for i in range(0,2){switch i{default:{let b=move a;continue;}}}","loop cannot consume a"),
("while true{"+buf+"while true{drop(a);break;}break;}","loop cannot consume a"),
])
# A returning path need not preserve the loop header. Other edges must.
good.extend([
(Path("examples/ownership39.nx").read_text(),"42\n40\n40"),
(ticket+'''function close(active:bool):void {
    let t=Ticket(7);
    while active {let u=Ticket(9);defer print(1);drop(t);return;}
    print(2);
}close(true);close(false);''',"7\n1\n9\n2\n7"),
('''function scan(k:int):void {'''+buf+'''
    for i in range(0,k) {
        while true {
            switch i {case 0:{let b=move a;print(len(b));return;}default:{break;}}
        }
    }
    drop(a);print(0);
}scan(0);scan(2);''',"0\n2"),
('''function f(stop:bool):void {'''+buf+'''
    while true {
        if stop {unsafe{let p=&a[0];*p=1;}return;}
        break;
    }
    borrow_mut a as v{v[0]=42;}print(a[0]);drop(a);
}f(true);f(false);''',"42"),
(buf+'''while true {borrow_mut a as v {v[0]=3;break;}}print(a[0]);''',"3"),
(buf+'''for i in range(0,2){let a:int[]=alloc(1);drop(a);continue;}print(len(a));''',"2"),
(view+'''for i in range(0,2){if i==0{continue;}break;}print(len(s));end_view(s);drop(a);''',"2"),
])
bad.extend([
(buf+"while true{drop(a);continue;}","a on continue"),
(buf+"while true{let b=move a;break;}","a on break"),
(buf+"for i in range(0,1){drop(a);}","a on fallthrough"),
(view+"while true{end_view(s);continue;}","s on continue"),
(view+"for i in range(0,2){end_view(s);drop(a);break;}","s on break"),
(buf+"while true{if true{unsafe{let p=&a[0];}break;}break;}drop(a);","taking address"),
(buf+"for i in range(0,2){switch i{case 0:{unsafe{let p=&a[0];}continue;}default:{}}}borrow a as b{}","exposed addresses"),
(buf+"while true{drop(a);print(len(a));}","use after move"),
(buf+"if true{drop(a);}","branches for a"),
(buf+"switch 0{case 0:{drop(a);}default:{}}","cases for a"),
])
# P0.1: raw address exposure persists across a loop back edge. A borrow,
# move or drop of an outer owner anywhere in the body must be rejected if
# an unscoped exposure of that owner can reach continue or fallthrough,
# because a later iteration would perform it after the exposure. Break and
# return exposures leave the loop/function and do not reach the header.
# Unsafe scoped restores exposure. Loop-local owners are fresh each
# iteration. Trip counts are not proved, so range(0,0) is still rejected.
good.extend([
(buf+'''for i in range(0,2){borrow a as v{print(v[0]);}
    unsafe scoped{let p=&a[0];*p=42;}continue;}
borrow a as b{print(b[0]);}''',"0\n42\n42"),
(buf+'''for i in range(0,2){borrow a as v{print(v[0]);}
    unsafe{let p=&a[0];*p=42;}break;}print(7);''',"0\n7"),
('''function f(k:int):void{let a:int[]=alloc(1);
    for i in range(0,k){borrow a as v{print(v[0]);}
        unsafe{let p=&a[0];*p=42;}return;}
    print(9);}f(2);f(0);''',"0\n9"),
(buf+'''for i in range(0,2){let a:int[]=alloc(1);
    borrow a as v{print(v[0]);}unsafe{let p=&a[0];*p=42;}continue;}
print(len(a));drop(a);''',"0\n0\n2"),
(buf+'''let b:int[]=alloc(1);
for i in range(0,2){borrow a as v{print(v[0]);}
    unsafe{let p=&b[0];*p=42;}continue;}
borrow a as v{print(v[0]);}drop(a);''',"0\n0\n0"),
(buf+'''for i in range(0,2){borrow a as v{print(v[0]);}
    for j in range(0,2){unsafe scoped{let p=&a[0];*p=42;}}}''',"0\n42"),
])
bad.extend([
(buf+'''for i in range(0,2){borrow a as v{print(v[0]);}
    unsafe{let p=&a[0];*p=42;}continue;}''',"loop header"),
(buf+'''for i in range(0,2){borrow a as v{print(v[0]);}
    unsafe{let p=&a[0];*p=42;}}''',"loop header"),
(buf+'''while true{borrow_mut a as v{v[0]=1;}
    unsafe{let p=&a[0];}continue;}''',"loop header"),
(buf+'''for i in range(0,2){
    if i==0 {borrow a as v{print(v[0]);}}
    else {unsafe{let p=&a[0];*p=42;}}}''',"loop header"),
(buf+'''for i in range(0,2){borrow a as v{print(v[0]);}
    for j in range(0,2){unsafe{let p=&a[0];}continue;}continue;}''',"loop header"),
(buf+'''for i in range(0,2){
    for j in range(0,2){borrow a as v{print(v[0]);}}
    unsafe{let p=&a[0];}continue;}''',"loop header"),
(buf+'''for i in range(0,2){borrow a as v{print(v[0]);}
    unsafe{let p=&a[0];}let a:int[]=alloc(1);print(len(a));continue;}''',"loop header"),
('''function f(k:int):void{let a:int[]=alloc(1);
    for i in range(0,k){if i==0 {drop(a);return;}
        unsafe{let p=&a[0];*p=42;}}}f(2);''',"loop header"),
(buf+'''for i in range(0,0){borrow a as v{print(v[0]);}
    unsafe{let p=&a[0];}continue;}''',"loop header"),
])
# P0.2: binding identities distinguish shadowed declarations at joins.
# The identity-keyed join comparison must agree with the symbol-table
# oracle on every case above; these add shadowing at if/switch joins.
good.extend([
(buf+"if true {let a:int[]=alloc(1);drop(a);}else {let a:int[]=alloc(1);drop(a);}print(len(a));","2"),
(buf+"switch 1 {case 1:{let a:int[]=alloc(1);drop(a);}default:{let a:int[]=alloc(1);drop(a);}}print(len(a));","2"),
(ticket+"function f(ok:bool):void {let t=Ticket(1);"
    "if ok {defer print(3);drop(t);}else {defer print(4);drop(t);}}f(true);f(false);","1\n3\n1\n4"),
])
bad.extend([
(buf+"if true {let a:int[]=alloc(1);drop(a);}else {drop(a);}","inconsistent ownership"),
(buf+"switch 1{case 1:{drop(a);}default:{let a:int[]=alloc(1);drop(a);}}","inconsistent ownership"),
(buf+"if true {drop(a);}else {let a:int[]=alloc(1);drop(a);}print(len(a));","inconsistent ownership"),
])
# P0.2 complete: identities are the only state. Root identity, not
# spelling or payload, decides exposure/live-view checks, so a
# shadowed inner owner cannot expose or block the outer one, and a
# moved destination carries its own root.
good.extend([
(buf+"if true {let a:int[]=alloc(1);unsafe{let p=&a[0];*p=9;}}borrow a as v{print(v[0]);}drop(a);","0"),
(buf+"let b=move a;unsafe scoped{let p=&b[0];*p=7;}borrow b as v{print(v[0]);}drop(b);","7"),
(view+"let child=slice(s,0,1);end_view(child);end_view(s);borrow_mut a as b{b[0]=5;}print(a[0]);drop(a);","5"),
("let a:int[3]=[1,2,3];let b=slice(a,1,3);unsafe{let p=&b[1];let q=ptr_offset(p,-1);print(*q);}","2"),
])
bad.extend([
(view+"unsafe{let p=&s[0];*p=3;}end_view(s);drop(a);","taking address"),
(buf+"let b=move a;unsafe{let p=&b[0];}borrow b as v{print(v[0]);}","exposed addresses"),
(buf+"let b=move a;unsafe{let p=&b[0];}drop(b);","taking address"),
])
# P0.3 precise lifetimes: a slice ends implicitly at an owner conflict
# when every past use is non-escaping and its name never occurs again in
# the function, so all successors agree it is dead. Loops, pending
# deferred calls, escapes and any later use keep the lexical lifetime
# and the diagnostic suggests end_view. Five cases above that 0.44
# rejected for a live slice are accepted here because the view (and any
# child) is dead at the conflict.
good.extend([
(buf+"a[0]=42;let s=slice(a,0,2);print(s[0]);drop(a);print(1);","42\n1"),
(buf+"a[0]=42;let s=slice(a,0,2);print(s[0]);let b=move a;print(b[0]);","42\n42"),
(buf+"let s=slice(a,0,2);print(s[0]);borrow_mut a as b{b[0]=7;}print(a[0]);drop(a);","0\n7"),
(buf+"a[0]=1;let s=slice(a,0,2);print(s[0]);unsafe scoped{let p=&a[0];*p=7;}print(a[0]);drop(a);","1\n7"),
(view+"print(s[0]);if true {drop(a);}else {drop(a);}print(1);","0\n1"),
(buf+"a[0]=3;let s=slice(a,0,2);if true {print(s[0]);}drop(a);print(1);","3\n1"),
(buf+"a[0]=42;let s=slice(a,0,2);let c=slice(s,0,1);print(c[0]);drop(a);print(1);","42\n1"),
(view+"print(s[0]);switch 1{case 1:{drop(a);}default:{drop(a);}}print(1);","0\n1"),
(buf+"a[0]=42;let s=slice(a,0,2);defer print(s[0]);print(s[0]);drop(a);print(1);","42\n1\n42"),
("for i in range(0,2){let a:int[]=alloc(1);a[0]=(int)i;let s=slice(a,0,1);print(s[0]);drop(a);}","0\n1"),
(buf+"borrow_mut a as v{let s=slice(v,0,1);print(s[0]);borrow_mut v as w{w[0]=7;}}print(a[0]);drop(a);","0\n7"),
(view+"print(s[0]);if true {end_view(s);drop(a);}else {drop(a);}print(1);","0\n1"),
(view+"let child=slice(s,0,1);end_view(s);drop(a);print(1);","1"),
("function f():int{let a:int[]=alloc(2);a[0]=42;let s=slice(a,0,2);"
 "let x=s[0];drop(a);return x;}print(f());","42"),
])
bad.extend([
(view+"print(s[0]);drop(a);print(s[0]);","still used later"),
(view+"if true {drop(a);}else {print(s[0]);drop(a);}","still used later"),
(view+"let c=slice(s,0,1);print(s[0]);drop(a);print(c[0]);","view c is still used later"),

(view+"for i in range(0,2){print(s[0]);drop(a);}","reused by a loop"),
("function g(x:int):void{print(x);}"+buf+"a[0]=5;let s=slice(a,0,2);"
 "defer g(s[0]);print(s[0]);drop(a);","deferred call pending"),
(view+"unsafe{let p=&s[0];*p=3;}print(s[0]);drop(a);","may have escaped"),
(view+"print(s[0]);drop(a);end_view(s);","still used later"),
(view+"print(s[0]);drop(a);if true {let s:int=3;print(s);}","still used later"),
(view+"switch 1{case 1:{drop(a);}default:{print(s[0]);drop(a);}}","still used later"),
(view+"print(s[0]);borrow_mut a as b{print(s[0]);}","still used later"),
(view+"print(s[0]);unsafe scoped{let p=&a[s[0]];}","still used later"),
(view+"print(s[0]);drop(a);print(len(s));","end_view(s)"),
])
# P0.4 diagnostics: declaration site, both branch sites, edge kind and
# a legal repair; real prior move distinguished from the join note;
# generic definition vs instantiation sites. Prefixes are unchanged.
diag=[
(buf+"\nif true {drop(a);}\nprint(a[0]);",
 ["inconsistent ownership across if branches for a: arm edge consumed",
  "missing-else edge live","repair: consume it on both",
  ":1:1: note: binding declared here: a",
  ":2:10: note: consumed here on a continuing branch (drop)"]),
(buf+"\nswitch 1 {case 1:{drop(a);}default:{}}",
 ["inconsistent ownership across switch cases for a: earlier case edge consumed",
  "this case edge live","repair: consume it in every continuing case",
  "note: binding declared here: a","consumed here on a continuing branch (drop)"]),
(buf+"\nswitch 1 {case 1:{drop(a);}}",
 ["inconsistent ownership on unmatched switch path for a: case edge consumed",
  "unmatched edge live","repair: add a default",
  "note: binding declared here: a"]),
(buf+"\nif true {drop(a);}else {let b=move a;}\nprint(a[0]);",
 ["conditional move or drop","join note: consumed on every continuing branch",
  "not a single prior move","(drop)","(move to b)","note: binding declared here: a"]),
(buf+"\nlet b=move a;\nprint(a[0]);",
 ["use after move or lifetime end of a after move to b",
  ":2:1: note: prior consumption here: move to b",
  ":1:1: note: binding declared here: a"]),
(view+"\nprint(s[0]);drop(a);print(s[0]);",
 ["drop while slice is live for a","end_view(s) first if unused",
  "note: view declared here: s","note: binding declared here: a"]),
("function consume<T>(x:T):void {\n"+buf+"\nif true {drop(a);}\nprint(x);}\nconsume<int>(42);",
 ["inconsistent ownership across if branches for a",
  "note: definition site above; instantiated here as consume"]),
(buf+"\nfor i in range(0,2){let b=move a;}",
 ["loop cannot consume a on fallthrough","note: binding declared here: a",
  "consumed here on a continuing branch (move to b)"]),
]
with tempfile.TemporaryDirectory() as tmp:
    src=Path(tmp)/"case.nx"
    out=Path(tmp)/"program"
    for driver in ("./nxc","./nxc-hybrid","./nxc-self"):
        for text,expected in good:
            src.write_text(text)
            for opt in ("-O0","-O2"):
                out.unlink(missing_ok=True)
                run(driver,"build",src,opt,"--audit-heap","-o",out)
                p=run(out)
                assert p.stdout.strip()==expected and ("alloc(" not in text and "hashmap(" not in text or "0 live blocks, 0 live bytes" in p.stderr),(text,p)
        for text,message in bad:
            src.write_text(text)
            p=run(driver,"check",src,code=1)
            assert message in p.stdout+p.stderr,(text,p)
        for text,messages in diag:
            src.write_text(text)
            p=run(driver,"check",src,code=1)
            for message in messages:
                assert message in p.stdout+p.stderr,(text,message,p)
        src.write_text("let x:int[]=alloc(1);\nlet y=move x;\nprint(x[0]);\n")
        p=run(driver,"check",src,code=1)
        assert "case.nx:3:1: error:" in p.stdout and "case.nx:2:1: note:" in p.stdout,p
        for example in ("examples/ownership37.nx","examples/ownership38.nx","examples/ownership39.nx"):
            for arch in ("x86_64","armv7","aarch64","riscv64"):
                args=(example,"--target",arch)
                assert run(driver,"ir",*args).stdout==run("./nxir",*args).stdout
                out.unlink(missing_ok=True)
                run(driver,"obj",*args,"-o",out)
    # The C seed frontend enforces the same back-edge rule for its subset.
    src.write_text(buf+"for i in range(0,2){borrow a as v{print(v[0]);}unsafe{let p=&a[0];}continue;}")
    p=run("./nixc","check",src,code=1)
    assert "loop header" in p.stdout+p.stderr,p
    src.write_text(buf+"for i in range(0,2){borrow a as v{print(v[0]);}unsafe{let p=&a[0];}break;}")
    run("./nixc","check",src)
    src.write_text("function f(k:int):void{"+buf+"for i in range(0,k){borrow a as v{print(v[0]);}unsafe{let p=&a[0];}return;}}f(2);")
    run("./nixc","check",src)
    # P0.3 seed parity for its subset: move and borrow shorten a dead
    # slice; a later use or a loop keeps the rejection with the hint.
    src.write_text(buf+"a[0]=42;let s=slice(a,0,2);print(s[0]);let b=move a;print(b[0]);")
    run("./nixc","check",src)
    src.write_text(buf+"let s=slice(a,0,2);print(s[0]);borrow_mut a as b{b[0]=7;}print(a[0]);")
    run("./nixc","check",src)
    src.write_text(buf+"let s=slice(a,0,2);print(s[0]);let b=move a;print(s[0]);")
    p=run("./nixc","check",src,code=1)
    assert "end_view(s)" in p.stdout+p.stderr,p
    # Item 10: loop-local view+owner shorten in both compilers;
    # an outer view in a loop still rejects in both.
    src.write_text("for i in range(0,2){let a:int[]=alloc(1);let s=slice(a,0,1);print(s[0]);let b=move a;print(b[0]);}")
    run("./nixc","check",src)
    run("./nxc-self","check",src)
    src.write_text(buf+"let s=slice(a,0,2);for i in range(0,2){print(s[0]);borrow_mut a as b{b[0]=7;}}")
    p=run("./nixc","check",src,code=1)
    assert "reused by a loop" in p.stdout+p.stderr,p
    # P0.4: diagnostics point into the imported file, not the importer,
    # in both the frontend and the seed; seed notes name the declaration
    # and the prior consumption / live view.
    (Path(tmp)/"lib.nx").write_text(
        "function f():void {\n    let a:int[]=alloc(1);\n"
        "    let b=move a;\n    print(a[0]);\n}\n")
    src.write_text('import "lib.nx";\nf();\n')
    p=run("./nxc-self","check",src,code=1)
    assert "lib.nx:4:5: error:" in p.stdout and "lib.nx:3:5: note: prior consumption" in p.stdout,p
    assert "lib.nx:2:5: note: binding declared here: a" in p.stdout,p
    p=run("./nixc","check",src,code=1)
    assert "lib.nx:4:11: error:" in p.stderr and "lib.nx:3:9: note: prior consumption" in p.stderr,p
    assert "lib.nx:2:9: note: binding declared here: a" in p.stderr,p
    src.write_text(buf+"\nlet s=slice(a,0,2);print(s[0]);let b=move a;print(s[0]);")
    p=run("./nixc","check",src,code=1)
    assert "note: view declared here: s" in p.stderr and "note: binding declared here: a" in p.stderr,p
    # P0.2 cfg dump: stable ids (shadowed a differs), scopes, roots,
    # spans, explicit blocks/edges incl. header, zero-trip and back.
    src.write_text(buf+"for i in range(0,2){let a:int[]=alloc(1);"
        "borrow a as v{print(v[0]);}continue;}print(len(a));")
    p=run("./nxc-self","cfg",src)
    ids=re.findall(r"b(\d+):1 a",p.stdout)
    assert len(ids)>=2 and len(set(ids))==len(ids),p.stdout
    for text in ("loop-header","zero-trip",":continue","join-checks","bindings","edges"):
        assert text in p.stdout,(text,p.stdout)
    p=run("./nixc","cfg",src)
    ids=re.findall(r"binding b(\d+) a ",p.stdout)
    assert len(ids)>=2 and len(set(ids))==len(ids),p.stdout
    for text in ("loop-header","zero-trip",":back","scope","root","span"):
        assert text in p.stdout,(text,p.stdout)
print(checks,"ownership checks passed")
