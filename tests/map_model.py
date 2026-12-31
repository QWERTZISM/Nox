"""Check 5,000 deterministic collision-heavy operations against a Python dict."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import shutil
model = '''import "std/hashmap.nx";
let m=HashMap<long long,long long>();
let state=471;
for i in range(0,5000){
    state=(state*48271)%2147483647;
    let k=(state%211-105)*1024;
    if state%5==0 {print(m.remove(k));}
    else {if state%5==1 {print(m.get_or(k,-1));}
    else {print(m.put(k,state));}}
    print(m.length());
}
let total=0;
let it=m.indices();
while it.has_next(){let pos=it.next();total=total+m.get_or(m.key_at(pos),-1);}
print(total);
'''
with TemporaryDirectory() as d:
    p = Path(d)
    shutil.copytree('std', p / 'std')
    src = p / 'model.nx'
    src.write_text(model)
    a = {}
    state = 471
    expected = []
    for i in range(5000):
        state = state * 48271 % 2147483647
        k = (state % 211 - 105) * 1024
        if state % 5 == 0:
            result = a.pop(k, None) is not None
        elif state % 5 == 1:
            result = a.get(k, -1)
        else:
            result = k not in a
            a[k] = state
        expected.extend([str(result).lower(), str(len(a))])
    expected.append(str(sum(a.values())))
    for opt in ('-O0', '-O2'):
        exe = p / opt
        subprocess.run(['./nxc-self', 'build', src, opt, '--audit-heap', '-o', exe], check=True)
        actual = subprocess.check_output([exe], text=True).splitlines()
        assert expected == actual
        print(opt, len(actual), 'values matched')
