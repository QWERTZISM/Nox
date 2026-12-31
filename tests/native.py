"""Native project commands with no Python executable available to the child."""
from pathlib import Path
import tempfile, os, subprocess, shutil, hashlib

root=Path.cwd()
tool=root/"nx-native"
checks=0

def run(*args,code=0,contains=""):
    global checks
    p=subprocess.run([tool,*args],cwd=app,env=env,capture_output=True,text=True,timeout=40)
    assert p.returncode==code and contains in p.stdout+p.stderr,(args,p.returncode,p.stdout,p.stderr)
    assert not list((app/"build").glob(".nx-*"))
    checks+=1
    return p.stdout

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    bin=base/"bin"
    bin.mkdir()
    for cmd in ["cc","ld","as"]:
        (bin/cmd).symlink_to(shutil.which(cmd))
    env=dict(os.environ,PATH=str(bin))
    assert not shutil.which("python3",path=str(bin))
    app=base/"demo"
    shutil.copytree("examples/native35",app,ignore=shutil.ignore_patterns("build"))
    expected=hashlib.sha256(b"abc").hexdigest()+"\nhost.nx\n"
    assert run("run","--locked")==expected
    run("test","--locked",contains="PASS host.nx")
    for data in [b"",b"abc",bytes(range(256))*1025,b"x"*1000000]:
        (app/"blob").write_bytes(data)
        assert run("sha256","blob").strip()==hashlib.sha256(data).hexdigest()
    run("sha256","missing",code=1)
    run("sha256","tests",code=1)
    subprocess.run([root/"nx","run","--separate"],cwd=app,check=True)
    (app/"main.nx").write_text('print(arg(1));set_exit_code(9);')
    text="$(touch unexpected); echo * with spaces"
    assert run("run","--",text,code=9).strip()==text
    assert not (app/"unexpected").exists()
    previous=(app/"build/host-demo").read_bytes()
    (app/"main.nx").write_text("missing();")
    run("build",code=1,contains="unknown function")
    assert (app/"build/host-demo").read_bytes()==previous
    (app/"main.nx").write_text('import "pkg:missing";')
    run("check",code=1,contains="undeclared import")
    app=base/"three packages/app"
    shutil.copytree("examples/packages32",app.parent,ignore=shutil.ignore_patterns("build"))
    lock=app/"nix.lock"
    old=lock.read_bytes()
    run("lock","--locked")
    lock.unlink()
    run("build","--locked",code=1,contains="stale")
    assert not lock.exists()
    run("lock")
    assert lock.read_bytes()==old
    run("check","--locked")
    run("test","--locked",contains="PASS arithmetic.nx")
    assert run("run","--locked","--debug")=="42\n"
    for arch,machine in [("armv7",40),("aarch64",183),("riscv64",243),("x86_64",62)]:
        run("build","--locked","--target",arch)
        assert int.from_bytes((app/f"build/calculator-{arch}.o").read_bytes()[18:20],"little")==machine
    dep=app.parent/"math/main.nx"
    dep.write_text(dep.read_text().replace("x+x","x+x+1"))
    run("check","--locked",code=1,contains="stale")
    assert lock.read_bytes()==old
    run("lock")
    assert run("run","--locked")=="43\n"
    subprocess.run([root/"nx","lock","--native","--locked"],cwd=app,check=True)
    with (app.parent/"scale/nix.toml").open("a") as out:
        out.write('back={path="../app",version="0.1.0"}\n')
    run("lock",code=1,contains="cycle")
    app=app.parent/"math"
    run("build")
    run("run",code=1,contains="requires an app")
    app=base/"nested"
    shutil.copytree("examples/modules33",app,ignore=shutil.ignore_patterns("build"))
    run("run","--locked",contains="42\n20\n")
    (app/"src/link.nx").symlink_to(app/"main.nx")
    run("lock",code=1,contains="unsafe source")
    (app/"src/link.nx").unlink()
    (app/"nix.lock").unlink()
    (app/"nix.lock").symlink_to(app/"main.nx")
    run("lock",code=1)
    shutil.rmtree(app/"build")
    (app/"build").symlink_to(base)
    run("check",code=1,contains="build directory")

    # No Python launcher or package helper is present in the copied toolchain.
    tools=base/"native tools"
    tools.mkdir()
    for executable in ("nx-native","nxc-self"):
        shutil.copy2(root/executable,tools)
    shutil.copytree(root/"std",tools/"std")
    tool=tools/"nx-native"
    app=base
    run("init","hello")
    run("init","hello",code=1,contains="empty")
    run("init","--lib","libtest")
    run("init","1invalid",code=1)
    assert not (base/"1invalid").exists()
    app=base/"libtest"
    run("build","--separate")
    run("test",contains="PASS smoke.nx")
    assert (app/"build/libtest.split.a").read_bytes().startswith(b"!<arch>")
    app=base/"hello"
    assert run("run","--separate")=="42\n"
    run("test","--locked",contains="PASS smoke.nx")
    def build(*opts):
        return run("build","--separate","--locked",*opts).splitlines()[:-1]
    def misses(*opts):
        return [s[9:] for s in build(*opts) if s.startswith("compiled ")]
    both=["src/core.nx","main.nx"]
    assert build()==["cached "+s for s in both]
    # Simulate mismatched objects with valid per-file checksums. The symbol
    # pass must independently reject an export belonging to another unit.
    cache=app/"build/.units"
    obj=next(f for f in cache.glob("*.o") if b" T main" in subprocess.check_output(["nm","-g",f]))
    other=next(f for f in cache.glob("*.o") if f!=obj)
    obj.write_bytes(other.read_bytes())
    sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
    obj.with_suffix(".stamp").write_text(obj.stem+sha(obj)+sha(obj.with_suffix(".layout")))
    run("build","--separate",code=1,contains="invalid ABI definition")
    assert misses("--rebuild")==both
    assert misses("--debug")==both
    assert misses("--rebuild")==both
    cache=app/"build/.units"
    for suffix in ("o","layout","stamp"):
        for record in cache.glob("*."+suffix):
            record.write_bytes(b"bad")
        assert misses()==both
    source=app/"src/core.nx"
    source.write_text("namespace core;public function answer():int {return 43;}")
    assert misses()==[both[0]]
    assert run("run","--separate")=="43\n"
    source.write_text(source.read_text()+"\npublic function extra():int {return 5;}")
    assert misses()==both
    exe=app/"build/hello.split"
    saved=exe.read_bytes()
    source.write_text("namespace core;public function answer(x:int):int {return x;}")
    run("build","--separate",code=1,contains="failed compilation")
    assert exe.read_bytes()==saved
    source.write_text('namespace core;import "core.nx";')
    run("build","--separate",code=1,contains="cycle")
    (app/"main.nx").write_text("print(arg(1));set_exit_code(9);")
    assert run("run","--separate","--",text,code=9).strip()==text
    assert not (app/"unexpected").exists()
    shutil.rmtree(cache)
    cache.symlink_to(base)
    run("build","--separate",code=1,contains="invalid module cache")

    app=base/"packages/app"
    shutil.copytree("examples/packages32",app.parent,ignore=shutil.ignore_patterns("build"))
    names=["packages/math/main.nx","packages/scale/main.nx","main.nx"]
    assert misses()==names
    assert misses()==[]
    math=app.parent/"math/main.nx"
    math.write_text(math.read_text().replace("x+x","x+x+1"))
    run("lock")
    assert misses()==names[:1]
    assert run("run","--locked","--separate")=="43\n"
    math.write_text(math.read_text()+"\npublic function more():int {return 7;}")
    run("lock")
    assert misses()==names[:2]
    for arch in ("armv7","aarch64","riscv64","x86_64"):
        opts=("--target",arch)
        assert misses(*opts)==names
        product=app/("build/calculator-"+arch+".split.a")
        original=product.read_bytes()
        assert len(subprocess.check_output(["ar","t",product]).splitlines())==3
        assert misses(*opts)==[] and product.read_bytes()==original
    app=base/"typed"
    shutil.copytree("examples/modules33",app,ignore=shutil.ignore_patterns("build"))
    assert run("run","--separate","--locked")==run("run","--locked")
    assert misses()==[]
    geo=app/"src/geo.nx"
    geo.write_text(geo.read_text().replace("x:int;","y:int;",1).replace("    y:int;\n    const","    x:int;\n    const"))
    assert misses()==["src/geo.nx","src/api.nx","main.nx"]
    app=base/"host36"
    shutil.copytree("examples/native35",app,ignore=shutil.ignore_patterns("build"))
    assert run("run","--separate")==expected
    assert misses()==[]
    with (tools/"std/host.nx").open("a") as out:
        out.write("\n// cache input\n")
    assert misses()==["main.nx"]
print(checks,"native tool checks passed")
