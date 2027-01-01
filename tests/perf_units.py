# SPDX-License-Identifier: MIT
"""Exercise separate build invalidation and compare worker counts."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    app = Path(tmp)/"geometry"
    shutil.copytree(root/"examples/modules33",app,ignore=shutil.ignore_patterns("build"))
    output = app/"build/geometry.split"
    cache = output.parent/".geometry.split.units"
    def build(jobs, *extra, ok=True):
        p = subprocess.run([root/"nx","build","--separate",*extra],cwd=app,
                           env=dict(os.environ,NIX_DEF_JOBS=str(jobs),NIX_CACHE_KEY_FILE=tmp+"/key"),
                           capture_output=True,text=True,timeout=60)
        assert (p.returncode==0)==ok, p
        return p.stderr
    build(1,"--rebuild")
    original = output.read_bytes()
    def stat():
        s = output.stat()
        return (s.st_ino,s.st_mtime_ns)
    before = stat()
    assert build(2).count("cached ") == 3
    assert stat()==before, "unchanged inputs relinked"
    for workers in (2,4,8):
        build(workers,"--rebuild")
        assert output.read_bytes()==original
    unit = json.loads((cache/"manifest.json").read_text())["units"]["main.nx"]
    obj = cache/unit["object"]
    obj.write_bytes(b"corrupt")
    # Even an internally consistent local checksum cannot authorize a payload.
    stamp = obj.with_suffix(".cache")
    stamp.write_text(stamp.read_text().split()[0]+" "+hashlib.sha256(b"corrupt").hexdigest())
    assert "compiled main.nx" in build(2) and output.read_bytes()==original
    output.chmod(0o600)
    build(2)
    assert os.access(output,os.X_OK) and output.read_bytes()==original
    output.write_bytes(b"bad")
    build(2)
    assert output.read_bytes()==original
    before = stat()
    geo = app/"src/geo.nx"
    geo.write_text(geo.read_text().replace("{return Point", "{  return Point"))
    assert build(2).count("compiled ")==1 and stat()==before
    geo.write_text(geo.read_text().replace("Point(x,OFFSET)","Point(x,OFFSET+1)"))
    assert build(2).count("compiled ")==1
    assert subprocess.check_output([output]).startswith(b"44\n")
    api = app/"src/api.nx"
    # Use a line comment inside the generic body, which the scanner retains.
    api.write_text(api.read_text().replace("return x;", "return x; // template\n"))
    log = build(4)
    assert "compiled main.nx" in log and "compiled src/api.nx" in log, log
    saved = output.read_bytes()
    api.write_text(api.read_text().replace("return x;", "return missing;"))
    e1 = build(1,"--rebuild",ok=False)
    e2 = build(8,"--rebuild",ok=False)
    assert "failed compilation" in e1 and e1==e2 and output.read_bytes()==saved, (e1,e2)
    print("Separate builds agree for 1/2/4/8 workers, stale output and edit checks passed")

    simple = Path(tmp)/"simple"
    subprocess.run([root/"nx","init",simple],check=True)
    def project(*args):
        return subprocess.run([root/"nx",*args],cwd=simple,text=True,capture_output=True)
    assert project("build").returncode == 0
    assert "cached" in project("build").stderr
    product = simple/"build/simple"
    checksum = product.parent/".simple.cache"
    product.write_bytes(b"bad")
    checksum.write_text(checksum.read_text().split()[0]+" "+hashlib.sha256(b"bad").hexdigest())
    assert project("build").returncode == 0 and subprocess.check_output([product])==b"42\n"
    for typo in ("tests/missing.nx", ","):
        r = project("test","--changed",typo)
        assert r.returncode != 0 and "--changed" in r.stderr, r
    print("Project stamps and empty test selections checked")

    # Enough independent units to occupy eight workers in the same build.
    app = simple
    imports, calls = [], []
    for i in range(8):
        (app/f"src/m{i}.nx").write_text(
            f"namespace m{i}; public function value():int {{return {i};}}")
        imports.append(f'import "src/m{i}.nx" as m{i};')
        calls.append(f"print(m{i}::value());")
    (app/"main.nx").write_text("\n".join(imports+calls))
    exe = app/"build/simple.split"
    for workers in (1,2,4,8):
        assert build(workers,"--rebuild").count("compiled ")==9
        if workers==1:
            serial = exe.read_bytes()
        assert exe.read_bytes()==serial
        assert subprocess.check_output([exe]).split()==[str(i).encode() for i in range(8)]
    print("Nine-unit fan-out matched the serial build at 2/4/8 workers")
