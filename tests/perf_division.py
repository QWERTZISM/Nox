# SPDX-License-Identifier: MIT
"""Check both IR and observable traps for the signed division shortcut."""
from pathlib import Path
import subprocess
import tempfile

driver = Path(__file__).resolve().parents[1] / "nxc-self"
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "div.nx"
    exe = Path(tmp) / "app"
    for op in ("/", "%"):
        body = f"""
function small(n:long long):long long {{return 1234567{op}n;}}
function other(x:long long,n:long long):long long {{return x{op}n;}}
"""
        for expr, code, want in [
            ("small(17)", 0, b"72621" if op == "/" else b"10"),
            ("small(-1)", 0, b"-1234567" if op == "/" else b"0"),
            ("small(0)", 101, b"division by zero"),
            ("other(-9223372036854775807-1,-1)", 101, b"division overflow"),
        ]:
            src.write_text(body + f"print({expr});\n")
            ir = subprocess.check_output([driver, "ir", src], text=True)
            small = ir.split("@mini_small(", 1)[1].split("\n}", 1)[0]
            other = ir.split("@mini_other(", 1)[1].split("\n}", 1)[0]
            assert "icmp eq i64" in small and ", 0" in small
            assert "-9223372036854775808" not in small
            assert "-9223372036854775808" in other
            exe.unlink(missing_ok=True)
            subprocess.run([driver, "build", src, "-o", exe], check=True)
            result = subprocess.run([exe], capture_output=True)
            assert result.returncode == code, result
            if code:
                assert want in result.stderr, result
            else:
                assert result.stdout.strip() == want, result
print("Division and remainder IR and execution passed")
