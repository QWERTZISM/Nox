# SPDX-License-Identifier: MIT
"""Advisory medians including process startup. Build once per workload."""
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def measure(name, program, expected):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work / "std").symlink_to(ROOT / "std")
        src = work / "bench.nx"
        exe = work / "bench"
        src.write_text(program)
        subprocess.run([ROOT / "nxc-self", "build", src, "-o", exe], check=True)
        samples = []
        for _ in range(12):
            start = time.perf_counter_ns()
            output = subprocess.check_output([exe], timeout=30)
            samples.append((time.perf_counter_ns() - start) / 1e6)
            if output != expected:
                raise AssertionError((name, output))
        print(f"{name}: {statistics.median(samples):.3f} ms")


if __name__ == "__main__":
    measure("prefix and suffix", """import "std/string_ops.nx";
function score(t:string,p:string):long long {
    let total=0;
    for i in range(0,100000) {
        if str_startswith(t,p) && str_endswith(t,p) {total=total+1;}
    }
    return total;
}
""" + 'print(score("' + "a"*2048 + '","a"));\n', b"100000\n")
    measure("digit scan", """import "std/bytes_text.nx";
let res=Bytes.repeat_byte(55,65536);
let digits=res.take();
let count=0;
for i in range(0,1500) {
    digits.set(65535,(unsigned char)(48+i%10));
    if digits.is_ascii_digit() {count=count+1;}
}
print(count);
""", b"1500\n")

    text = "a" * 4096 + "b"
    for needle in ("aaaaab", "xyza", "b", "aaaa"):
        measure("search " + needle, """import "std/strings.nx";
function scan(t:string, s:string):long long {
    let sum=0;
    for i in range(0,2000) {sum=sum+find_text(t,s);}
    return sum;
}
""" + f'print(scan("{text}","{needle}"));\n', f"{text.find(needle)*2000}\n".encode())
