"""Native metadata, legacy lock compatibility and reproducible builds.

P2 item 2 adds version constraints, compiler/target compatibility,
format-2 lock provenance, cache invalidation, offline empty-cache
builds and deterministic release archives.
"""
import hashlib
import importlib.machinery
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import types
import zipfile
from pathlib import Path

nx = Path("nx").resolve()
pkg = nx.with_name("nx-pkg")
checks = 0

def run(*cmd,ok=True,why=""):
    global checks
    r = subprocess.run(cmd,cwd=app,text=True,capture_output=True,timeout=30)
    assert (r.returncode==0)==ok and why in r.stdout+r.stderr,(cmd,r.stdout,r.stderr)
    checks += 1
    return r.stdout

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    app=base
    case=base/"manifest"
    header='[package]\nname="hello-world"\nkind="app"\nversion="1.0.0"\n'
    for text in [header,header.replace("\n","\r\n"),
                 header+"[dependencies]\nfoo = { version='2.0.1', path='../a # b' } # test\n",
                 "# hi\n[dependencies]\n"+header]:
        case.write_text(text)
        assert json.loads(run(pkg,"manifest",case))=={"dependencies":{},**tomllib.loads(text)}
    for bad in ["",header+'name="other"\n',header+'[package]\n',
                header.replace('1.0.0','1.00.0'),header.replace('app','bad'),
                header.replace('app','app\x00'),header+'bad=1\n',
                header+"[dependencies]\nx={version='1.0.0', path='/absolute'}\n",
                header+'[dependencies]\nx={path="x",version="1.0.0"}\nx={path="x",version="1.0.0"}']:
        case.write_text(bad)
        run(pkg,"manifest",case,ok=False)

    fallback=base/"nx"
    shutil.copy2(nx,fallback)
    artifacts=[]
    for folder in ["first","second location"]:
        tree=base/folder
        shutil.copytree("examples/packages32",tree,ignore=shutil.ignore_patterns("build"))
        app=tree/"app"
        lock=app/"nix.lock"
        original=lock.read_bytes()
        run(nx,"lock","--native","--locked",why="Verified")
        lock.unlink()
        run(nx,"lock","--native","--locked",ok=False,why="missing or stale")
        assert not lock.exists()
        run(nx,"lock","--native")
        assert lock.read_bytes()==original
        run(fallback,"lock","--locked")
        run(fallback,"lock","--native",ok=False,why="make nx-tools")
        run(nx,"build","--locked","--separate")
        run(nx,"build","--locked","--separate","--target","aarch64")
        archive=app/"build/calculator-aarch64.split.a"
        assert run("ar","t",archive).splitlines()==["unit00.o","unit01.o","unit02.o"]
        artifacts.append((lock.read_bytes(),archive.read_bytes(),(app/"build/calculator.split").read_bytes()))
    assert artifacts[0]==artifacts[1]
    manifest=app/"nix.toml"
    raw=manifest.read_text()
    manifest.write_text(raw.replace('name =','"name" ='))
    run(nx,"lock","--native",ok=False,why="unsupported native manifest")
    run(nx,"lock","--locked")
    manifest.write_text(raw)
    dep=tree/"math/nix.toml"
    prior=dep.read_text()
    for text,error in [(prior.replace('1.0.0','2.0.0'),'requires 1.0.0'),
                       (prior.replace('"math"','"xx"'),'expected library math'),
                       (prior.replace('"math"','"scale"'),'conflicting paths'),
                       (prior.replace('"lib"','"app"'),'expected library math'),
                       (prior+'[dependencies]\nback={path="../app",version="0.1.0"}\n','dependency cycle')]:
        dep.write_text(text)
        run(nx,"lock","--native",ok=False,why=error)
        assert lock.read_bytes()==original
    dep.write_text(prior)
    (tree/"math/main.nx").write_text("namespace numbers;")
    run(nx,"lock","--native","--locked",ok=False,why="stale")
    assert lock.read_bytes()==original
    run(nx,"lock","--native")
    assert lock.read_bytes()!=original
    run(fallback,"lock","--locked")
    # A single chain exercises every supported directory ID, including f.
    app=base/"p0"
    for i in range(33):
        path=base/f"p{i}"
        path.mkdir()
        (path/"main.nx").write_text("namespace lib;")
        (path/"nix.toml").write_text(f'[package]\nname="p{i}"\nversion="1.0.0"\nkind="lib"\n')
    for i in reversed(range(31)):
        path=base/f"p{i}"/"nix.toml"
        path.write_text(path.read_text()+f'[dependencies]\np{i+1}={{path="../p{i+1}",version="1.0.0"}}\n')
    run(nx,"lock","--native")
    run(fallback,"lock","--locked")
    last=base/"p31/nix.toml"
    last.write_text(last.read_text()+'[dependencies]\np32={path="../p32",version="1.0.0"}\n')
    run(nx,"lock","--native",ok=False,why="package limit")

    # --- P2 item 2: constraints and compatibility fields ---
    native=nx.with_name("nx-native")
    serial=0
    def fresh():
        global app,serial
        serial+=1
        tree=base/f"case{serial}"
        shutil.copytree("examples/packages32",tree,ignore=shutil.ignore_patterns("build"))
        app=tree/"app"
        return tree
    def edit(tree,rel,old,new):
        path=tree/rel
        path.write_text(path.read_text().replace(old,new))
    app=base
    for text in [header.replace('kind="app"','kind="app"\ncompiler=">=0.48.0 <0.58.0"\ntargets="x86_64,aarch64"'),
                 header+'[dependencies]\nfoo={path="../a",version="^1.2.3"}\n',
                 header+'[dependencies]\nfoo={path="../a",version="~1.2.3"}\n',
                 header+'[dependencies]\nfoo={path="../a",version=">=1.2.3 <2.0.0"}\n',
                 header+'[dependencies]\nfoo={path="../a",version="*"}\n']:
        case.write_text(text)
        assert json.loads(run(pkg,"manifest",case))=={"dependencies":{},**tomllib.loads(text)}
    for bad in [header.replace('kind="app"','kind="app"\ncompiler="^x"'),
                header.replace('kind="app"','kind="app"\ntargets="sparc"'),
                header.replace('kind="app"','kind="app"\ntargets="x86_64,x86_64"'),
                header.replace('1.0.0','1234567890.0.0'),
                header+'[dependencies]\nfoo={path="../a",version="^1.0"}\n',
                header+'[dependencies]\nfoo={path="../a",version=">=1.0.0<2.0.0"}\n']:
        case.write_text(bad)
        run(pkg,"manifest",case,ok=False)
    tree=fresh();edit(tree,"app/nix.toml",'version = "1.0.0"','version = "^1.0.0"')
    run(nx,"lock","--native",why="Locked")
    tree=fresh();edit(tree,"app/nix.toml",'version = "1.0.0"','version = "^2.0.0"')
    run(nx,"lock","--native",ok=False,why="math requires ^2.0.0, found 1.0.0")
    run(native,"lock",ok=False,why="math requires ^2.0.0, found 1.0.0")
    tree=fresh();edit(tree,"app/nix.toml",'version = "1.0.0"','version = ">=0.9.0 <2.0.0"')
    run(nx,"lock","--native",why="Locked")
    tree=fresh();edit(tree,"scale/nix.toml",'version = "1.0.0" }\n','version = "~1.1.0" }\n')
    run(nx,"lock","--native",ok=False,why="math requires ~1.1.0, found 1.0.0")
    tree=fresh();edit(tree,"math/nix.toml",'kind = "lib"','kind = "lib"\ncompiler = ">=1.0.0"')
    run(nx,"lock",ok=False,why="package math requires compiler >=1.0.0, found ")
    run(native,"lock",ok=False,why="package math requires compiler >=1.0.0, found ")
    tree=fresh();edit(tree,"math/nix.toml",'kind = "lib"','kind = "lib"\ncompiler = "^0.122.0"')
    run(nx,"lock","--native",why="Locked")
    tree=fresh();edit(tree,"math/nix.toml",'kind = "lib"','kind = "lib"\ntargets = "aarch64"')
    run(nx,"lock",why="Locked")
    run(nx,"build","--locked",ok=False,why="package math does not support target x86_64")
    run(nx,"build","--locked","--target","aarch64",why="calculator-aarch64.o")
    run(native,"build","--locked",ok=False,why="package math does not support target x86_64")
    run(native,"build","--locked","--target","aarch64",why="calculator-aarch64.o")

    # --- Provenance: format-2 lock fields and tamper detection ---
    tree=fresh()
    run(nx,"lock","--native","--locked",why="Verified")
    lock=app/"nix.lock"
    record=json.loads(lock.read_text())
    version=re.search(r'VERSION = "([0-9.]+)"',nx.read_text()).group(1)
    assert record["format"]==2 and record["locked_by"]==version
    assert record["packages"]["math"]["origin"]=="../math"
    assert record["packages"]["scale"]["requires"]=={"math":"1.0.0"}
    checks+=3
    original=lock.read_bytes()
    (tree/"math/main.nx").write_text((tree/"math/main.nx").read_text()+"// tampered\n")
    run(nx,"lock","--locked",ok=False,why="provenance changed")
    assert lock.read_bytes()==original
    tree=fresh();lock=app/"nix.lock"
    lock.write_text(lock.read_text().replace('"../math"','"../elsewhere"'))
    run(nx,"lock","--locked",ok=False,why="provenance changed")
    tree=fresh();lock=app/"nix.lock"
    legacy=json.loads(lock.read_text())
    legacy["format"]=1;del legacy["locked_by"]
    for pkg_record in legacy["packages"].values():
        del pkg_record["origin"];del pkg_record["requires"]
    lock.write_text(json.dumps(legacy,sort_keys=True,indent=2)+"\n")
    run(nx,"lock","--locked",ok=False,why="missing or stale")
    run(nx,"lock","--native",why="Locked")
    assert lock.read_bytes()==original
    tree=fresh();lock=app/"nix.lock"
    lock.unlink()
    run(fallback,"lock",why="Locked")
    assert lock.read_bytes()==original
    checks+=1

    # --- Cache invalidation: stale or corrupted entries never reused ---
    tree=fresh()
    run(nx,"build","--locked",why="calculator")
    product=app/"build/calculator"
    built=product.read_bytes()
    run(nx,"build","--locked",why="cached")
    product.write_bytes(built[:-1]+bytes([built[-1]^1]))
    run(nx,"build","--locked",why="calculator")
    assert product.read_bytes()==built
    stamp=app/"build/.calculator.cache"
    stamp.write_text("corrupted")
    run(nx,"build","--locked",why="calculator")
    stamp.unlink()
    run(nx,"build","--locked",why="calculator")
    run(nx,"build","--locked","--debug",why="calculator")
    run(nx,"build","--locked",why="calculator")
    run(nx,"build","--locked",why="cached")
    edit(tree,"math/main.nx","namespace","// changed\nnamespace")
    run(nx,"lock",why="Locked")
    out=run(nx,"build","--locked",why="calculator")
    assert "cached" not in out
    checks+=2
    launcher=importlib.machinery.SourceFileLoader("nx_launcher",str(nx)).load_module()
    project=types.SimpleNamespace(digest="a"*64)
    deps={"math":types.SimpleNamespace(digest="b"*64)}
    key=launcher.build_key(project,deps,"build",["-O2"],{},backend="LLVM 20",lock="c"*64)
    assert key!=launcher.build_key(project,deps,"build",["-O2"],{},backend="LLVM 23",lock="c"*64)
    assert key!=launcher.build_key(project,deps,"build",["-O0"],{},backend="LLVM 20",lock="c"*64)
    assert key!=launcher.build_key(project,deps,"obj",["-O2"],{},backend="LLVM 20",lock="c"*64)
    assert key!=launcher.build_key(project,deps,"build",["-O2"],{},backend="LLVM 20",lock="d"*64)
    deps["math"].digest="e"*64
    assert key!=launcher.build_key(project,deps,"build",["-O2"],{},backend="LLVM 20",lock="c"*64)
    checks+=5

    # --- Offline build from empty caches ---
    assert not re.search(r"socket|urllib|http\.client|requests",nx.read_text())
    tree=fresh()
    env={"PATH":os.environ["PATH"],"HOME":str(base/"empty-home"),
         "XDG_CACHE_HOME":str(base/"empty-cache")}
    (base/"empty-home").mkdir(exist_ok=True)
    result=subprocess.run([nx,"run","--locked"],cwd=app,env=env,
                          capture_output=True,text=True,timeout=30)
    assert result.returncode==0 and result.stdout=="42\n",(result.stdout,result.stderr)
    checks+=2

    # --- Deterministic release archives ---
    digests=[]
    for folder in ["release-one","release two"]:
        rel=base/folder
        rel.mkdir()
        for name in ["nx","release.py"]:
            shutil.copy2(name,rel/name)
        (rel/"main.nx").write_text("print(42);\n")
        (rel/"nxir.nx").write_text("// standalone emitter source\n")
        os.utime(rel/"main.nx",(1000000000,1000000000))
        result=subprocess.run(["python3","release.py","--gates","test",
                               "--allow-placeholder-security-contact"],
                              cwd=rel,capture_output=True,text=True,timeout=30)
        assert result.returncode==0,result.stderr
        archive=next((rel/"dist").glob("*.zip"))
        digests.append(hashlib.sha256(archive.read_bytes()).hexdigest())
        with zipfile.ZipFile(archive) as zf:
            names=zf.namelist()
            assert names==sorted(names)
            assert "nox/nxir.nx" in names
            assert all(info.date_time==(1980,1,1,0,0,0) for info in zf.infolist())
            manifest=json.loads(zf.read("nox/RELEASE-MANIFEST.json"))
            for rel_name,entry in manifest["files"].items():
                data=zf.read("nox/"+rel_name)
                assert hashlib.sha256(data).hexdigest()==entry["sha256"]
                assert len(data)==entry["size"]
    assert digests[0]==digests[1]
    checks+=3
print(checks,"package checks passed")
