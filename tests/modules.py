"""Interface tests for extracted compiler modules (P2 item 1).

bootstrap/tables.nx and bootstrap/diag.nx are imported directly by
small programs and exercised against their documented contracts,
through both the seed-built driver (nxc) and the self-hosted driver
(nxc-self), at -O0 and -O2.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import resource
import shutil
import subprocess

resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
count = 0

def run(*args, status=0):
    p = subprocess.run(args, capture_output=True, text=True, timeout=300)  # compile harness; 25s flaked under load 8-10
    assert p.returncode == status, (args, p.returncode, p.stdout, p.stderr)
    return p

def program(code, expected):
    global count
    src.write_text(code)
    exe.unlink(missing_ok=True)
    run(driver, 'build', src, opt, '--audit-heap', '-o', exe)
    result = run(exe)
    assert result.stdout == expected, (code, result.stdout, expected)
    assert '0 live blocks, 0 live bytes' in result.stderr, result.stderr
    count += 1

tables = 'import "bootstrap/tables.nx";\nimport "bootstrap/tables_b.nx";'
diag = 'import "bootstrap/diag.nx";'
# diag.nx contract: frontend provides these globals.
diag_globals = '''
static let source:string="";
static let source_size:long long=0;
static let combined:string="";
static let directory:string="";
'''

with TemporaryDirectory() as d:
    root = Path(d)
    shutil.copytree('bootstrap', root / 'bootstrap',
                    ignore=shutil.ignore_patterns('*.o'))
    src, exe = root / 'main.nx', root / 'app'
    for driver in ('./nxc', './nxc-self'):
        for opt in ('-O0', '-O2'):
            # tables: prepend + newest-first bucket text, hash range.
            program(tables + '''
                fn_bucket("alpha","alpha:1.");
                fn_bucket("beta","beta:2.");
                let t=fn_bucket("alpha","");
                print(len(t)>0);
                print(table_hash("alpha",32)==table_hash("alpha",32));
                print(table_hash("alpha",32)>=0 && table_hash("alpha",32)<32);
                print(table_hash("zzz",16)<16);
                record_bucket("Point","Point:x.");
                print(record_bucket("Point",""));
                print(entry_marker("abc",1)=='b');
            ''', 'true\ntrue\ntrue\ntrue\nPoint:x.\ntrue\n')
            # tables: many keys stay findable in their bucket text.
            program(tables + diag + diag_globals + '''
                for i in range(0,200) {
                    let k=concat("k",number(i));
                    ct_bucket(k,join(k,":v.",""));
                }
                let found=0;
                for i in range(0,200) {
                    let k=concat("k",number(i));
                    if len(ct_bucket(k,""))>0 {found=found+1;}
                }
                print(found);
            ''', '200\n')
            # diag: pure helpers.
            program(diag + diag_globals + '''
                print(number(0));print(number(42));print(number(123456));
                print(unumber(987654321));
                print(digit('7'));print(digit('x'));
                print(alpha('_'));print(alpha('9'));
                print(matches("hello",0,5,"hello"));
                print(matches("hello",0,4,"hello"));
                print(join("a","b","c"));
                print(field(12));
            ''', '0\n42\n123456\n987654321\ntrue\nfalse\ntrue\nfalse\ntrue\nfalse\nabc\n12 \n')
            # diag: error() formats file:row:col and sets exit code.
            src.write_text(diag + diag_globals + '''
                origin="demo.nx";importing=false;
                source="let x=1;\\nlet y=2;\\n";source_size=(long long)len(source);
                error("boom",9);
            ''')
            exe.unlink(missing_ok=True)
            run(driver, 'build', src, opt, '-o', exe)
            result = run(exe, status=1)
            assert result.stdout == 'demo.nx:2:1: error: boom\nlet y=2;\n', result.stdout
            count += 1

# --- frontend split (0.73, print 0.76, closure 0.77): layered modules ---
import re as _re
layers = ["frontend_core", "frontend_division", "frontend_types", "frontend_instances", "frontend_sendsync",
          "frontend_records",
          "frontend_ownership", "frontend_expr", "frontend_cinterop",
          "frontend_literal",
          "frontend_closure",
          "frontend_print", "frontend_vector", "frontend_bounds",
          "frontend_fill", "frontend_stmt", "frontend_pattern",
          "frontend_program"]
facade = Path("bootstrap/frontend.nx").read_text()
imports = _re.findall(r'import "([a-z_]+)\.nx";', facade)
assert imports[-len(layers):] == layers, imports
count += 1
for layer in layers:
    text = Path(f"bootstrap/{layer}.nx").read_text()
    n = text.count("\n")
    assert n <= 1200, (layer, n)
    assert "Interface:" in text.split("\n\n")[0] or \
        "Interface" in text[:2000], layer
    # Acyclic: layers import nothing; facade order is the only
    # dependency direction (earlier layers only).
    assert 'import "' not in text, layer
    count += 3
# Dead code removed in the split stays removed.
core = Path("bootstrap/frontend_core.nx").read_text()
assert "function skip_fields(" not in core
assert "function binding_id_of(" not in core
count += 2
# Facade itself stays a facade.
assert facade.count("\n") <= 40
count += 1

print(f'modules {count} PASS')
