# SPDX-License-Identifier: MIT
"""Exercise all bytes in every SWAR lane, then scalar tails."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
driver = root / "nxc-self"

with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    (directory / "std").symlink_to(root / "std")
    src = directory / "digit.nx"
    src.write_text("""import "std/bytes_text.nx";
for n in range(0,18) {
    let r=Bytes.repeat_byte(55,n);
    let digits=r.take();
    print(digits.is_ascii_digit());
    for i in range(0,n) {
        for b in range(0,256) {
            digits.set(i,(unsigned char)b);
            print(digits.is_ascii_digit());
        }
        digits.set(i,55);
    }
}
""")
    expected = []
    for n in range(18):
        expected.append(str(n > 0).lower())
        for i in range(n):
            expected.extend(str(bytes([b]).isdigit()).lower() for b in range(256))
    for opt in ("-O0", "-O2"):
        exe = directory / ("digits" + opt)
        subprocess.run([driver, "build", src, opt, "-o", exe], check=True)
        assert subprocess.check_output([exe], text=True).splitlines() == expected
    body = subprocess.check_output([driver, "ir", src], text=True)
    body = body.split("define i1 @mini_Bytes$$is_ascii_digit(", 1)[1].split("\n}", 1)[0]
    assert str(0x3030303030303030) in body
    print(len(expected), "digit classifications per mode and SWAR IR passed")
