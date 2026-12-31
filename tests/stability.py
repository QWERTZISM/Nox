#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Release candidate regressions. Run from a fully built tree."""
from pathlib import Path
import os, re, shutil, subprocess, tempfile

root = Path(__file__).resolve().parents[1]
driver = root/"nxc-self"
def call(*cmd, cwd=root, env=None):
    r = subprocess.run(cmd,cwd=cwd,text=True,capture_output=True,
                       env=env,timeout=120)
    assert r.returncode == 0, (cmd,r.stdout,r.stderr)
    return r

version = re.search(r'VERSION = "(.*?)"',(root/"nx").read_text())[1]
assert "driver "+version+" " in call(driver,"--version").stdout
assert version in call(root/"nxir","--version").stdout
assert 'tool_version:string="'+version+'"' in (root/"project_metadata.nx").read_text()
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    shutil.copytree(root/"std",t/"std")
    for name in ("nx","nxc-self","nx-native","nx-pkg","nx-imports"):
        shutil.copy2(root/name,t/name)
    shutil.copytree(root/"tools",t/"tools")
    src=t/"main.nx"
    exe=t/"run"
    src.write_text('import "std/nx/shutil.nx";\nlet r=shutil_copyfile(arg(1),arg(2));print(r.is_err());')
    call(driver,"build",src,"-o",exe)
    a=t/"a"
    a.write_bytes(b"sample")
    os.link(a,t/"hard")
    (t/"sym").symlink_to(a)
    for target in (a,t/"hard",t/"sym"):
        assert call(exe,a,target).stdout.strip()=="true"
        assert a.read_bytes()==b"sample"
    dest=t/"copy"
    dest.write_bytes(b"longer-contents")
    assert call(exe,a,dest).stdout.strip()=="false"
    assert dest.read_bytes()==b"sample"
    print("copy: same path, hard link, symlink, regular replacement PASS",flush=True)
    exe.unlink()
    src.write_text('import "std/nx/math.nx";print(math_remainder(1.0e20,3.0));print(math_remainder(7.0,2.0));')
    call(driver,"build",src,"-o",exe)
    assert list(map(float,call(exe).stdout.split()))==[1,-1]
    print("IEEE remainder PASS",flush=True)
    src.write_bytes((root/"examples/testing.nx").read_bytes())
    call(driver,"check",src)
    app=t/"project"
    app.mkdir()
    (app/"nix.toml").write_text('[package]\nname = "probe"\nversion = "0.1.0"\nkind = "app"\n')
    (app/"main.nx").write_text('import "std:math";print(min_int(2,7));')
    math=t/"std/math.nx"
    original=math.read_text()
    for flags,suffix in [([],""),(["--separate"],".split")]:
        for value in (2,7):
            math.write_text(original if value==2 else original.replace("return a;", "return b;",1))
            call(t/"nx","build",*flags,"--debug",cwd=app)
            binary=app/"build"/("probe"+suffix)
            assert call(binary).stdout.strip()==str(value)
            assert ".debug_line" in call("readelf","-S",binary).stdout
    print("two project cache paths and debug information PASS",flush=True)
    if os.environ.get("NIX_TEST_LLVM_PAIR"):
        outputs=[]
        for lib in os.environ["NIX_TEST_LLVM_PAIR"].split(","):
            env=dict(os.environ,NIX_LLVM_LIB=lib)
            fresh=t/("direct"+str(len(outputs)))
            cached=t/"cached"
            sample="examples/mini_records.nx"
            call(driver,"obj",sample,"-o",fresh,env=env)
            cmd=[root/"nx","compile","--cache-dir",t/"cache","obj",sample,"-o",cached]
            assert "compiled" in call(*cmd,env=env).stderr
            assert "cached" in call(*cmd,env=env).stderr
            assert cached.read_bytes()==fresh.read_bytes()
            outputs.append(fresh.read_bytes())
        assert len(set(outputs))==2
        print("LLVM backend changes PASS")
    else:
        print("SKIP dual LLVM test, set NIX_TEST_LLVM_PAIR")
    files=sorted((t/"std").rglob("*.nx"))
    math.write_text(original)
    for f in files:
        src.write_text('import "'+f.relative_to(t).as_posix()+'";print(1);')
        call(driver,"check",src)
    print(len(files),"stdlib imports PASS")
    projects=sorted((root/"projects").rglob("nix.toml"))
    for manifest in projects:
        call(root/"nx","check","--locked",cwd=manifest.parent)
    print(len(projects),"project checks PASS")
