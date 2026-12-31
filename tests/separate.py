"""Object reuse, declaration-only imports and stale ABI rejection."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile

nx = Path("nx").resolve()
count = 0

def run(*cmd,ok=True):
    global count
    result = subprocess.run(cmd,cwd=app,text=True,capture_output=True,timeout=45)
    assert (result.returncode==0)==ok,(cmd,result.stdout,result.stderr)
    count+=1
    return result.stdout,result.stderr

def build(*opts,ok=True):
    return run(nx,"build","--locked","--separate",*opts,ok=ok)[1].splitlines()

def units():
    return json.loads((cache/"manifest.json").read_text())["units"]

with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    shutil.copytree("examples/packages32",base/"demo",ignore=shutil.ignore_patterns("build"))
    app=base/"demo/app"
    math=base/"demo/math/main.nx"
    entry=app/"main.nx"
    cache=app/"build/.calculator.split.units"
    exe=app/"build/calculator.split"
    names=["packages/math/main.nx","packages/scale/main.nx","main.nx"]
    def log(*misses):
        return [("compiled " if i in misses else "cached ")+name for i,name in enumerate(names)]
    assert build()==log(0,1,2)
    assert run(exe)[0]=="42\n"
    assert build()==log()
    assert run(nx,"run","--separate")[0]=="42\n"
    old=units()
    for name,record in old.items():
        assert hashlib.sha256((cache/record["object"]).read_bytes()).hexdigest()==record["sha256"]
    assert "increment" not in old[names[0]]["interface"]
    assert "twice" in old[names[0]]["interface"]
    math.write_text(math.read_text().replace("x+x","x+x+1")+'// } {\n')
    run(nx,"lock")
    assert build()==log(0)
    assert run(exe)[0]=="43\n"
    assert old[names[0]]["abi"]==units()[names[0]]["abi"]
    math.write_text(math.read_text()+'public function added():int {return 5;}\n')
    run(nx,"lock")
    assert build()==log(0,1)
    new=units()
    assert old[names[0]]["abi"]!=new[names[0]]["abi"]
    assert old["main.nx"]["object"]==new["main.nx"]["object"]
    stale=[cache/rec["object"] for rec in [new[names[0]],old[names[1]],new["main.nx"]]]
    assert "twice" in run("cc",*stale,"-o",base/"stale",ok=False)[1]
    (cache/new[names[1]]["object"]).write_bytes(b"corrupt")
    assert build()==log(1)
    assert build("--debug")==log(0,1,2)
    assert build("--rebuild")==log(0,1,2)
    saved=exe.read_bytes()
    original=math.read_text()
    math.write_text(original.replace("twice(x:int)","twice(x:int,y:int)"))
    run(nx,"lock")
    assert "failed compilation" in " ".join(build(ok=False))
    assert exe.read_bytes()==saved
    math.write_text(original.replace("public function twice","private function twice"))
    run(nx,"lock")
    assert "private export" in " ".join(build(ok=False))
    math.write_text(original)
    run(nx,"lock")
    for arch in ("armv7","aarch64","riscv64","x86_64"):
        assert build("--target",arch)==log(0,1,2)
        archive=app/f"build/calculator-{arch}.split.a"
        assert len(run("ar","t",archive)[0].splitlines())==3
        assert build("--target",arch)==log()
    entry.write_text('import "std:bit";\n'+entry.read_text()+'print(popcount32(7));')
    assert run(nx,"run","--separate")[0]=="43\n3\n"
    app=base/"demo/math"
    run(nx,"build","--separate")
    assert len(run("ar","t","build/math.split.a")[0].splitlines())==1
    app=base/"local"
    app.mkdir()
    run(nx,"init",".")
    assert run(nx,"run","--separate")[0]=="42\n"
    (app/"src/core.nx").write_text("namespace core; public struct Pair {a:int;b:int;}")
    (app/"main.nx").write_text('import "src/core.nx";let pair=core::Pair(4,5);print(pair.b);')
    assert run(nx,"run","--separate")[0]=="5\n"
    scanner=nx.with_name("nx-imports")
    assert run(scanner,"--order","BC","D","D","")[0]=="3\n1\n2\n0\n"
    run(scanner,"--order","B","A",ok=False)
    run(scanner,"--order","Z",ok=False)
    assert run(scanner,"--order","f",*([""]*31))[0].startswith("31\n0\n")
    run(scanner,"--order",*([""]*33),ok=False)
    (app/"src/core.nx").write_text('namespace core;import "core.nx";')
    assert "import cycle" in run(nx,"build","--separate",ok=False)[1]
    app=base/"geometry"
    shutil.copytree("examples/modules33",app,ignore=shutil.ignore_patterns("build"))
    cache=app/"build/.geometry.split.units"
    names=["src/geo.nx","src/api.nx","main.nx"]
    expected="42\n20\nfalse\n2\n4\n20\ntrue\n42\n"
    assert run(nx,"run")[0]==expected
    assert build()==log(0,1,2)
    assert run(nx,"run","--separate")[0]==expected
    assert build()==log()
    before=units()
    layouts=before["src/api.nx"]["layouts"]
    assert any("$Box$g$" in key for key in layouts)
    assert any(k.endswith("$Point") and v=="{i32, i32}" for k,v in layouts.items())
    assert all(before["main.nx"]["layouts"][k]==v for k,v in layouts.items())
    obj=cache/before["main.nx"]["object"]
    schema=obj.with_suffix(".layout")
    original=schema.read_text()
    schema.write_text("invalid metadata")
    assert build()==log(2)
    assert schema.read_text()==original
    # Simulate a second compiler emitting an incompatible layout with a
    # consistent local cache stamp. The inter-unit comparison must catch it.
    schema.write_text(original.replace("{i32, i32}","{i64, i32}"))
    sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
    obj.with_suffix(".cache").write_text(obj.stem+sha(schema)+" "+sha(obj))
    assert "ABI layout mismatch" in " ".join(build(ok=False))
    assert build("--rebuild")==log(0,1,2)
    geo=app/"src/geo.nx"
    src=geo.read_text()
    geo.write_text(src.replace("Point(x,OFFSET)","Point(x,OFFSET+1)"))
    assert build()==log(0)
    assert run(nx,"run","--separate")[0].startswith("44\n")
    geo.write_text(src.replace("x:int;","y:int;",1).replace("    y:int;\n    const","    x:int;\n    const"))
    assert build()==log(0,1,2)
    assert units()["src/api.nx"]["abi"]!=before["src/api.nx"]["abi"]
    geo.write_text(src)
    for arch in ("x86_64","armv7","aarch64","riscv64"):
        assert build("--target",arch)==log(0,1,2)
        assert build("--target",arch)==log()
    (app/"main.nx").write_text('import "src/geo.nx" as g;print(g::OFFSET);')
    assert "private export" in " ".join(build(ok=False))
    app=base/"generics/app"
    shutil.copytree("examples/packages30",app.parent,ignore=shutil.ignore_patterns("build"))
    assert run(nx,"run","--separate","--locked")[0]=="42\n"
print(count,"separate compilation checks passed")
