#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare two built trees with interleaved samples and verified results."""
import ast
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time

root = Path(__file__).resolve().parents[1]
base = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
out.mkdir(exist_ok=True)
def run(cmd,cwd):
    start=time.perf_counter_ns()
    p=subprocess.run(cmd,cwd=cwd,capture_output=True,text=True,timeout=180)
    elapsed=(time.perf_counter_ns()-start)/1e6
    if p.returncode:
        raise RuntimeError((cmd,p.stdout,p.stderr))
    return elapsed,p.stdout.strip(),p.stderr

def prepare(tree,work):
    work.mkdir(exist_ok=True)
    if not (work/"std").exists():
        (work/"std").symlink_to(tree/"std")
    drv=tree/"nxc-self"
    scene=None
    for n in ast.walk(ast.parse((root/"tests/nui.py").read_text())):
        if isinstance(n,ast.Assign) and getattr(n.targets[0],"id",None)=="dash":
            scene='import "std/nui/nui.nx";\n'+n.value.right.value
    srcs={"dash":scene,"vector":'''import "std/vector.nx";
let items=Vector<long long>();
for i in range(0,1000000){items.push(i);}
let total:long long=0;
for j in range(0,items.length()){total=total+items.at(j);}
print(total);
''',"integer":'''let x:long long=7;
for i in range(0,5000000){x=(x*17+31)%1000000007;}
print(x);
'''}
    for name,src in srcs.items():
        path=work/(name+".nx")
        path.write_text(src)
        exe=work/name
        exe.unlink(missing_ok=True)
        run([drv,"build",path,"-O2","-o",exe]+(["--audit-heap"] if name=="dash" else []),tree)

trees=[base,root]
dirs=[out/"baseline",out/"rc"]
if "--prepare" in sys.argv:
    for tree,work in zip(trees,dirs):
        prepare(tree,work)
    sys.exit()
x=7
for i in range(5000000):
    x=(x*17+31)%1000000007
expected={"vector":"499999500000","integer":str(x),"dash":"-6631664224667328633"}
results={"platform":platform.platform(),"drivers":[run([t/"nxc-self","--version"],t)[1] for t in trees],"cases":{}}
for name,reps in [("check",15),("compiler_check",5),("build",11),("cache_hit",11),
                  ("integer",11),("vector",11),("dash",5)]:
    values=[[],[]]
    for i in range(reps+1):
        for j in (i%2,1-i%2):
            tree,work=trees[j],dirs[j]
            exe=work/"mini"
            drv=tree/"nxc-self"
            sample="examples/mini_records.nx"
            if name=="check": cmd=[drv,"check",sample]
            elif name=="compiler_check": cmd=[drv,"check","compiler.nx"]
            elif name in ("build","cache_hit"):
                exe.unlink(missing_ok=True)
                cmd=([drv] if name=="build" else
                     [tree/"nx","compile","--cache-dir",work/"cache"])+["build",sample,"-o",exe]
            else: cmd=[work/name]
            ms,stdout,stderr=run(cmd,tree)
            if name=="cache_hit" and i: assert "cached" in stderr
            if name in ("build","cache_hit"): assert run([exe],tree)[1]=="sample\n42\n2"
            if name in expected: assert stdout==expected[name],(name,stdout)
            if name=="dash":
                assert "0 live blocks" in stderr
                ms/=60
            if i: values[j].append(round(ms,5))
    result={"median_ms":list(map(statistics.median,values)),"samples_ms":values}
    results["cases"][name]=result
    print(name,result["median_ms"],flush=True)
    (out/"results.json").write_text(json.dumps(results,indent=2))
