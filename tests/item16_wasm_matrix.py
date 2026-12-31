#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 16 part B: --matrix and --receipt modes.

Split out of tests/item16_wasm.py for the 1,200-line
structure cap; the public CLI is unchanged
(`python3 tests/item16_wasm.py --matrix` / `--receipt`,
delegated here lazily by that module). This file is also
runnable directly with the same flags. The shared harness
and driver constants come from item16_wasm, which must not
import this module at top level (it delegates lazily, so
there is no import cycle).

--matrix probes every std/**/*.nx module and writes
evidence/wasm-stdlib-matrix.md; --receipt prints the
size/perf/wasmtime receipt as markdown. See the
item16_wasm.py docstring for the full description.
"""
import gzip
import re
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from item16_wasm import (CORE_BUG_SIGNATURE, DRIVER, Harness,
                         ROOT, tools_missing)


# ---------------------------------------------------------------- matrix
# Representative sample per major module. Deterministic
# stdout (shape booleans where values legitimately vary),
# compared exact native vs wasm. Filesystem samples use a
# /tmp path natively; wasm has no filesystem, so a
# mismatch there is the measured unavailable-runtime label.
SAMPLES = {
    "std/vector.nx": """
import "std/vector.nx";
let v=Vector<long long>();
for i in range(0,100) { v.push(i); }
print(v.length(),v.at(99));
""",
    "std/hashmap.nx": """
import "std/hashmap.nx";
let m=HashMap<string,long long>();
m.put("a",1); m.put("b",2);
let g=m.get("b");
print(g.unwrap(),m.length());
""",
    "std/set.nx": """
import "std/set.nx";
let s=Set<long long>();
print(s.insert(3),s.insert(3),s.contains(3),s.length());
""",
    "std/btree.nx": """
import "std/btree.nx";
let m=BTreeMap<long long,long long>();
let o=m.insert(2,20);
let o2=m.insert(1,10);
print(m.length(),m.get_or(2,-1),m.validate());
""",
    "std/heap.nx": """
import "std/heap.nx";
let h=BinaryHeap<long long>();
h.push(5); h.push(9);
let p=h.pop();
print(p.unwrap(),h.length());
""",
    "std/sort.nx": """
import "std/sort.nx";
let v=Vector<long long>();
v.push(3); v.push(1); v.push(2);
let s=sort_stable<long long>(v.clone());
print(s.at(0),s.at(1),s.at(2));
""",
    "std/outcome.nx": """
import "std/outcome.nx";
let r=Result<long long,int>.ok(42);
print(r.is_ok(),r.unwrap());
let e=Result<long long,int>.err(7);
print(e.is_err(),e.unwrap_err());
""",
    "std/option.nx": """
import "std/option.nx";
let o=some<long long>(5);
print(o.is_some(),o.unwrap());
let n=none<long long>();
print(n.is_none(),n.unwrap_or(-1));
""",
    "std/string.nx": """
import "std/string.nx";
let s=String.from("hello");
print(s.length(),s.to_string());
""",
    "std/string_ops.nx": """
import "std/string_ops.nx";
print(ascii_upper("aBc"),str_find("hello","ll"));
""",
    "std/math.nx": """
import "std/math.nx";
print(min_int(3,7),max_int(3,7),clamp_int(99,0,10));
""",
    "std/slice.nx": """
import "std/slice.nx";
let v=Vector<long long>();
for i in range(0,10) { v.push(i); }
let r=slice_of<long long>(v.clone(),2,5);
print(r.is_ok());
let s=r.take();
print(s.length(),s.at(0),s.at(2));
""",
    "std/iter.nx": """
import "std/iter.nx";
let v=Vector<long long>();
v.push(1); v.push(2); v.push(3);
let r=iter_reversed<long long>(v.clone());
print(r.at(0),r.at(2));
""",
    "std/arena.nx": """
import "std/arena.nx";
let a=TempArena();
a.append("hello");
print(a.length());
""",
    "std/path.nx": """
import "std/path.nx";
let p=path_parse("/a/b/../c.txt");
let t=p.to_string();
print(t.to_string(),p.is_absolute());
""",
    "std/url.nx": """
import "std/url.nx";
let e=url_percent_encode("a b&c");
print(e.to_string());
let r=url_parse("https://example.com/x?y=1");
print(r.is_ok());
""",
    "std/regex_linear.nx": """
import "std/regex_linear.nx";
let r=linear_is_match("[a-z]+-[0-9]+","abc-123");
print(r.is_ok(),r.unwrap());
""",
    "std/regex_unicode.nx": """
import "std/regex_unicode.nx";
let c=ure_compile("\\\\p{Arabic}+");
let rx=c.take();
print(rx.is_match(String.from("abc سلام")));
""",
    "std/encoding_json.nx": """
import "std/encoding_json.nx";
let parsed=json_loads("{\\"a\\": [1, 2]}");
print(parsed.is_ok());
let v=parsed.take();
let d=json_dumps(v.clone());
print(d.to_string());
""",
    "std/json_codec.nx": """
import "std/json_codec.nx";
let codec=json_codec("User");
let v=codec.validate_spec();
print(v.is_ok());
""",
    "std/yaml.nx": """
import "std/yaml.nx";
let y=yaml_load("a: [1, 2]\\n");
print(y.is_ok());
""",
    "std/encoding.nx": """
import "std/encoding.nx";
let e=hex_encode(String.from("ab"));
print(e.to_string());
""",
    "std/fs.nx": """
import "std/fs.nx";
let w=write_text("/tmp/item16-matrix-fs.txt","hello");
print(w.is_ok());
let r=read_text("/tmp/item16-matrix-fs.txt",100);
print(r.is_ok());
if r.is_ok() { print(r.unwrap()); }
""",
    "std/io.nx": """
import "std/io.nx";
let data:unsigned char[4]=[65,0,255,66];
let written=write_file("/tmp/item16-matrix-io.bin",data);
print(written>=0,io_error(written));
""",
    "std/host.nx": """
import "std/host.nx";
print(len(executable_dir())>0);
""",
    "std/threads.nx": """
import "std/threads.nx";
static let total:int=0;
function work(index:int):void {
    mutex_lock(0);
    total=total+1;
    mutex_unlock(0);
}
let status=parallel_run(4,Worker(work));
print(status,total);
""",
    "std/sync.nx": """
import "std/sync.nx";
let m=Mutex<long long>.new(41);
let locked=m.lock();
print(locked,m.get()+1);
let unlocked=m.unlock();
print(unlocked);
""",
    "std/async.nx": """
import "std/async.nx";
print(async_supported());
""",
    "std/cpu.nx": """
import "std/cpu.nx";
print(cpu_feature_mask()>=0,cpu_is_x86_64());
""",
    "std/simd.nx": """
import "std/simd.nx";
let a=i32x4_splat(3);
let b=i32x4_splat(4);
let c=i32x4_add_checked(a,b);
print(i32x4_lane(c,0),i32x4_lane(c,3));
""",
    "std/terminal.nx": """
import "std/terminal.nx";
print(term_is_tty(1));
""",
    "std/dns.nx": """
import "std/dns.nx";
print(dns_type_from_name("A"));
""",
    "std/tls.nx": """
import "std/tls.nx";
print(tls_VERSION_TLS13());
""",
    "std/mmap.nx": """
import "std/mmap.nx";
let r=mmap_open("/tmp/item16-matrix-fs.txt");
print(r.is_ok());
""",
    "std/nx/json.nx": """
import "std/nx/json.nx";
let parsed=json_loads("[1, 2, 3]");
print(parsed.is_ok());
""",
    "std/nx/hashlib.nx": """
import "std/nx/hashlib.nx";
let h=hashlib_sha256_hex(String.from("abc"));
print(h.to_string());
""",
    "std/nx/socket.nx": """
import "std/nx/socket.nx";
let r=socket_socket(socket_AF_INET(),
                    socket_SOCK_STREAM());
print(r.is_ok());
""",
    "std/nx/os.nx": """
import "std/nx/os.nx";
print(os_name(),os_sep());
let cwd=os_getcwd();
print(cwd.is_ok());
""",
    "std/nx/time.nx": """
import "std/nx/time.nx";
print(time_monotonic_ns()>0,time_time_ns()>0);
""",
    "std/nx/random.nx": """
import "std/nx/random.nx";
let x=random_random(42);
print(x>=0.0,x<1.0);
""",
    "std/nx/threading.nx": """
import "std/nx/threading.nx";
print(threading_active_count()>=1);
let lock=threading_lock();
let got=lock.acquire();
print(got.is_ok());
let released=lock.release();
print(released.is_ok());
""",
    "std/nx/subprocess.nx": """
import "std/nx/subprocess.nx";
let argv=Vector<String>();
argv.push(String.from("/bin/true"));
let r=subprocess_run_simple(move argv);
print(r.is_ok());
""",
    "std/nx/base64.nx": """
import "std/nx/base64.nx";
let e=base64_b64encode(String.from("hello"));
print(e.to_string());
""",
    "std/nx/csv.nx": """
import "std/nx/csv.nx";
let r=csv_parse_text("a,b\\n1,2\\n");
print(r.is_ok());
if r.is_ok() { let rows=r.take(); print(rows.length()); }
""",
    "std/nx/uuid.nx": """
import "std/nx/uuid.nx";
let u=uuid_uuid5(uuid_namespace_dns(),"example.com");
let text=u.to_string();
print(text.to_string());
""",
    "std/nx/secrets.nx": """
import "std/nx/secrets.nx";
let t=secrets_token_hex(16);
print(t.is_ok());
if t.is_ok() { let s=t.take(); print(s.length()); }
""",
    "std/nx/sys.nx": """
import "std/nx/sys.nx";
print(sys_platform(),sys_byteorder(),sys_argc()>=1);
""",
    "std/nx/pathlib.nx": """
import "std/nx/pathlib.nx";
let p=pathlib_path("/a/b.txt");
print(p.to_string());
""",
    "std/nx/sqlite3.nx": """
import "std/nx/sqlite3.nx";
let r=sqlite_memory();
print(r.is_ok());
""",
    "std/nx/http_client.nx": """
import "std/nx/http_client.nx";
let r=http_client_get("http://127.0.0.1:1/",100);
print(r.is_err());
""",
    "std/nx/datetime.nx": """
import "std/nx/datetime.nx";
let d=datetime_date(2026,12,28);
print(d.is_ok());
""",
    "std/nx/decimal.nx": """
import "std/nx/decimal.nx";
print(decimal_ROUND_HALF_EVEN());
""",
}


# Sample mismatches that are correct target behaviour,
# not unavailability: module -> (category, note).
SAMPLE_EXPECTED_DIFF = {
    "std/cpu.nx": ("available-partial",
                   "cpu_is_x86_64() correctly differs "
                   "(true native, false wasm32)"),
}

RUNTIME_OBJ = (ROOT / "libc" / "cache" / "wasm32-wasip1"
               / "wasm_runtime.o")


def _run(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True,
                          timeout=timeout, cwd=ROOT)


def _slug(module):
    return re.sub(r"[^A-Za-z0-9]+", "-", module).strip("-")


def probe_module(module, tmp, node, runner):
    """Returns dict with category + evidence fields."""
    slug = _slug(module)
    work = Path(tmp) / slug
    work.mkdir(parents=True, exist_ok=True)
    result = {"module": module, "category": "?",
              "detail": "", "symbols": [],
              "sampled": module in SAMPLES}

    def build(code, tag, target=None, mode="build"):
        src = ROOT / f".item16-m-{slug}-{tag}.nx"
        out = work / f"{tag}.{'wasm' if target else 'bin'}"
        if mode == "obj":
            out = work / f"{tag}.o"
        src.write_text(code, encoding="utf-8")
        cmd = [DRIVER, mode, str(src)]
        if target:
            cmd += ["--target", target]
        cmd += ["-o", str(out)]
        try:
            built = _run(cmd)
        finally:
            src.unlink(missing_ok=True)
        return built, out

    def run_wasm(wasm):
        return _run([node, "--no-warnings", str(runner),
                     str(wasm)], timeout=60)

    # 1. Import-only build + run.
    code = f'import "{module}";\nprint(1);\n'
    built, wasm = build(code, "import", target="wasm32")
    if built.returncode != 0:
        err = (built.stdout + built.stderr).decode(
            "utf-8", "replace")
        result["category"] = "unavailable-build"
        if CORE_BUG_SIGNATURE in err:
            result["detail"] = (
                "regression: (long long)addr_of cast "
                "signature (fixed 28 Dec 2026)")
        else:
            native_built, _ = build(code, "import-native")
            first = (err.strip().splitlines()[0][:160]
                     if err.strip() else "build failed")
            if native_built.returncode != 0:
                first += ("; also fails native import "
                          "(not standalone-importable, "
                          "not wasm-specific)")
            result["detail"] = first
        return result
    ran = run_wasm(wasm)
    if ran.returncode != 0 or ran.stdout != b"1\n":
        result["category"] = "unavailable-runtime"
        result["detail"] = (
            f"import-only run rc={ran.returncode} "
            f"out={ran.stdout[:80]!r}")
        return result

    # 2. Whole-module retained link (no --gc-sections):
    # every function the frontend emits for the module
    # must resolve against the wasm runtime alone.
    obj_built, obj = build(code, "obj", target="wasm32",
                           mode="obj")
    retained_symbols = []
    retained_ok = False
    if obj_built.returncode == 0 and RUNTIME_OBJ.exists():
        link = _run(["wasm-ld", "--no-gc-sections",
                     str(obj), str(RUNTIME_OBJ),
                     "--entry=_start", "--export=_start",
                     "--export-memory",
                     "-z", "stack-size=1048576",
                     "-o", str(work / "retained.wasm")],
                    timeout=120)
        if link.returncode == 0:
            retained_ok = True
        else:
            err = (link.stdout + link.stderr).decode(
                "utf-8", "replace")
            retained_symbols = sorted(set(re.findall(
                r"undefined symbol: (\S+)", err)))
            if not retained_symbols:
                result["detail"] = (
                    "retained link failed: "
                    + err.strip().splitlines()[0][:160])
    else:
        result["detail"] = ("obj build or runtime cache "
                            "unavailable for "
                            "retained-link probe")
    result["symbols"] = retained_symbols
    result["retained_ok"] = retained_ok

    # 3. Representative sample for major modules.
    if module not in SAMPLES:
        if retained_ok:
            result["category"] = "available"
            result["detail"] = (
                "import+run and whole-module retained "
                "link clean; API not exercised")
        else:
            result["category"] = "available-partial"
            result["detail"] = (
                "whole-module retained link fails "
                f"({len(retained_symbols)} undefined); "
                "pure subset may link, not sampled")
        return result

    sample = SAMPLES[module]
    native_built, native_exe = build(sample, "sample-native")
    wasm_built, sample_wasm = build(sample, "sample-wasm",
                                    target="wasm32")
    if native_built.returncode != 0:
        result["category"] = "sample-invalid"
        result["detail"] = (native_built.stdout
                            + native_built.stderr).decode(
                                "utf-8", "replace")[:200]
        return result
    if wasm_built.returncode != 0:
        err = (wasm_built.stdout
               + wasm_built.stderr).decode("utf-8",
                                            "replace")
        symbols = sorted(set(re.findall(
            r"undefined symbol: (\S+)", err)))
        if symbols:
            result["category"] = "unavailable-link"
            result["symbols"] = symbols
            result["detail"] = (
                "representative sample fails to link")
        elif CORE_BUG_SIGNATURE in err:
            result["category"] = "unavailable-build"
            result["detail"] = (
                "regression: (long long)addr_of cast "
                "signature (fixed 28 Dec 2026)")
        else:
            result["category"] = "unavailable-build"
            result["detail"] = (
                err.strip().splitlines()[0][:160]
                if err.strip() else "build failed")
        return result
    native = _run([str(native_exe)], timeout=60)
    wasm_run = run_wasm(sample_wasm)
    if native.stdout == wasm_run.stdout \
            and native.returncode == wasm_run.returncode:
        if retained_ok:
            result["category"] = "available"
            result["detail"] = (
                "sample exact native vs wasm; retained "
                "link clean")
        else:
            result["category"] = "available-partial"
            result["detail"] = (
                "sample exact native vs wasm; other "
                "functions need unavailable symbols "
                f"({len(retained_symbols)} undefined in "
                "retained link)")
    elif module in SAMPLE_EXPECTED_DIFF:
        category, note = SAMPLE_EXPECTED_DIFF[module]
        result["category"] = category
        result["detail"] = note
    else:
        result["category"] = "unavailable-runtime"
        result["detail"] = (
            f"sample runs but differs: native "
            f"rc={native.returncode} "
            f"out={native.stdout[:80]!r}; wasm "
            f"rc={wasm_run.returncode} "
            f"out={wasm_run.stdout[:80]!r}")
    return result


def run_matrix():
    missing = tools_missing()
    if missing:
        print("SKIP matrix: missing " + ", ".join(missing))
        return 0
    modules = sorted(
        str(p.relative_to(ROOT))
        for p in (ROOT / "std").rglob("*.nx"))
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        h = Harness(tmp)
        # Warm the wasm runtime cache for retained links.
        built, _ = h.build("warm", "print(42);\n",
                           target="wasm32")
        if built.returncode != 0 or not RUNTIME_OBJ.exists():
            print("FAIL matrix warmup: runtime cache "
                  "unavailable")
            return 1
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(
                lambda m: probe_module(m, tmp, h.node,
                                       h.runner),
                modules))
    elapsed = time.monotonic() - started
    counts = {}
    for r in results:
        counts[r["category"]] = counts.get(
            r["category"], 0) + 1
    sampled = [r for r in results if r["sampled"]]
    lines = []
    lines.append("# WASM stdlib availability matrix "
                 "(item 16 part B)")
    lines.append("")
    lines.append("Local only, 28 Dec 2026. Generated by "
                 "`python3 tests/item16_wasm.py --matrix` "
                 f"in {elapsed:.0f}s. Nothing pushed/"
                 "published.")
    lines.append("")
    lines.append("## Probe method and denominator")
    lines.append("")
    lines.append(
        f"Denominator: all {len(modules)} modules under "
        "`std/**/*.nx` (std/, std/nx/, std/nui/, "
        "std/web/). Every module was probed three ways "
        "where applicable:")
    lines.append("")
    lines.append(
        "1. Import-only: `import \"<module>\"; print(1);` "
        "built with `--target wasm32` and run under Node "
        "WASI. Alone this proves little: unused module "
        "code is garbage-collected at link (std/host.nx "
        "imports clean at hello size), so it only catches "
        "frontend/IR build failures.")
    lines.append(
        "2. Whole-module retained link: the same program "
        "compiled to a wasm32 object and linked with "
        "wasm-ld against the cached `wasm_runtime.o` "
        "with `--no-gc-sections` (wasm-ld GCs by "
        "default), so every function the "
        "frontend emits for the module must resolve. "
        "Undefined symbols are named in the table. A "
        "module failing here can still work for its pure "
        "subset (only called functions are retained in a "
        "normal build); that is `available-partial`, not "
        "a blanket unavailable.")
    lines.append(
        f"3. Representative sample: {len(sampled)} major "
        "modules additionally build+run a sample program "
        "exercising their main API, compared exact "
        "stdout+exit native vs Node WASI (shape booleans "
        "where values legitimately vary: clock, random, "
        "secrets). Sample link failure = "
        "`unavailable-link` with named symbols; sample "
        "running but differing = `unavailable-runtime`.")
    lines.append("")
    lines.append(
        "Categories: `available` (retained link clean; "
        "sampled ones also exact), `available-partial` "
        "(pure/sampled subset works, some functions need "
        "unavailable host symbols), `unavailable-link` "
        "(representative use cannot link), "
        "`unavailable-runtime` (links and runs, behaviour "
        "differs, e.g. no filesystem), "
        "`unavailable-build` (frontend/IR build failure "
        "on wasm32). Modules not sampled are never "
        "claimed API-verified: their `available` means "
        "import+run plus retained-link clean only.")
    lines.append("")
    lines.append("## Counts")
    lines.append("")
    lines.append("| Category | Modules |")
    lines.append("|---|---:|")
    for category in sorted(counts):
        lines.append(f"| {category} | {counts[category]} |")
    lines.append(f"| **total** | **{len(modules)}** |")
    lines.append("")
    core_bug = sum(1 for r in results
                   if "addr_of cast" in r["detail"])
    lines.append(
        f"Of the unavailable-build modules, {core_bug} "
        "fail with the `(long long)addr_of(x)` cast "
        "signature that blocked 262 modules in the first "
        "matrix (28 Dec 2026): the frontend named the i32 "
        "ptrtoint result %q on 32-bit-pointer targets, so "
        "the checked cast emitted `zext i64` for an i32 "
        "value. That is fixed (the result is named by its "
        "pointer-width kind, %u on armv7/wasm32; regression "
        "cases in tests/item16_wasm.py), so a nonzero "
        "count here would be a regression, not a WASI "
        "capability limit.")
    lines.append("")
    lines.append("## Major modules (sampled)")
    lines.append("")
    lines.append("| Module | Category | Evidence | "
                 "Undefined symbols (sample or retained) |")
    lines.append("|---|---|---|---|")
    for r in sampled:
        symbols = r["symbols"]
        shown = ", ".join(f"`{s}`" for s in symbols[:6])
        if len(symbols) > 6:
            shown += f", +{len(symbols) - 6} more"
        lines.append(
            f"| `{r['module']}` | {r['category']} | "
            f"{r['detail']} | {shown or '-'} |")
    lines.append("")
    lines.append("## All modules")
    lines.append("")
    lines.append("| Module | Category | Sampled | "
                 "Undefined symbols (retained/sample) | "
                 "Detail |")
    lines.append("|---|---|---|---|---|")
    for r in results:
        symbols = r["symbols"]
        shown = ", ".join(f"`{s}`" for s in symbols[:6])
        if len(symbols) > 6:
            shown += f", +{len(symbols) - 6} more"
        detail = r["detail"].replace("|", "\\|")
        lines.append(
            f"| `{r['module']}` | {r['category']} | "
            f"{'yes' if r['sampled'] else 'no'} | "
            f"{shown or '-'} | {detail} |")
    lines.append("")
    out = ROOT / "evidence" / "wasm-stdlib-matrix.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"matrix: {len(modules)} modules, "
          + ", ".join(f"{k}={v}" for k, v
                      in sorted(counts.items()))
          + f", {elapsed:.0f}s -> {out}")
    invalid = [r for r in results
               if r["category"] == "sample-invalid"]
    for r in invalid:
        print("SAMPLE-INVALID", r["module"], r["detail"])
    return 1 if invalid else 0


# ---------------------------------------------------------------- receipt
SHA256_LOCAL = r"""
import "std/vector.nx";
function rotr(x:unsigned long long,n:long long)
        :unsigned long long {
    return ((x>>(unsigned long long)n)|(x<<(unsigned long long)(32-n)))&4294967295;
}
function sha256_hex(data:Vector<unsigned char>,
        n:long long)
        :string {
    let k:unsigned long long[64]=[
        1116352408,1899447441,3049323471,3921009573,
        961987163,1508970993,2453635748,2870763221,
        3624381080,310598401,607225278,1426881987,
        1925078388,2162078206,2614888103,3248222580,
        3835390401,4022224774,264347078,604807628,
        770255983,1249150122,1555081692,1996064986,
        2554220882,2821834349,2952996808,3210313671,
        3336571891,3584528711,113926993,338241895,
        666307205,773529912,1294757372,1396182291,
        1695183700,1986661051,2177026350,2456956037,
        2730485921,2820302411,3259730800,3345764771,
        3516065817,3600352804,4094571909,275423344,
        430227734,506948616,659060556,883997877,
        958139571,1322822218,1537002063,1747873779,
        1955562222,2024104815,2227730452,2361852424,
        2428436474,2756734187,3204031479,3329325298];
    let h:unsigned long long[8]=[
        1779033703,3144134277,1013904242,2773480762,
        1359893119,2600822924,528734635,1541459225];
    let total:long long=((n+9+63)/64)*64;
    let msg:unsigned char[]=alloc(total);
    for i in range(0,total) { msg[i]=0; }
    for i in range(0,n) { msg[i]=data.at(i); }
    msg[n]=128;
    let bitlen:unsigned long long=
        (unsigned long long)n*8;
    for i in range(0,8) {
        let count:unsigned long long=
            (unsigned long long)(8*i);
        let octet=(bitlen>>count)&255;
        msg[total-1-i]=(unsigned char)octet;
    }
    let w:unsigned long long[]=alloc(64);
    let block:long long=0;
    while block<total {
        for t in range(0,16) {
            let j=block+t*4;
            w[t]=((unsigned long long)msg[j]<<24)
                |((unsigned long long)msg[j+1]<<16)
                |((unsigned long long)msg[j+2]<<8)
                |(unsigned long long)msg[j+3];
        }
        for t in range(16,64) {
            let s0=rotr(w[t-15],7)^rotr(w[t-15],18)
                ^(w[t-15]>>3);
            let s1=rotr(w[t-2],17)^rotr(w[t-2],19)
                ^(w[t-2]>>10);
            w[t]=(w[t-16]+s0+w[t-7]+s1)&4294967295;
        }
        let a=h[0]; let b=h[1]; let c=h[2]; let d=h[3];
        let e=h[4]; let f=h[5]; let g=h[6]; let hh=h[7];
        for t in range(0,64) {
            let s1=rotr(e,6)^rotr(e,11)^rotr(e,25);
            let ch=(e&f)^((~e)&g);
            let t1=(hh+s1+ch+k[t]+w[t])&4294967295;
            let s0=rotr(a,2)^rotr(a,13)^rotr(a,22);
            let maj=(a&b)^(a&c)^(b&c);
            let t2=(s0+maj)&4294967295;
            hh=g; g=f; f=e;
            e=(d+t1)&4294967295;
            d=c; c=b; b=a;
            a=(t1+t2)&4294967295;
        }
        h[0]=(h[0]+a)&4294967295;
        h[1]=(h[1]+b)&4294967295;
        h[2]=(h[2]+c)&4294967295;
        h[3]=(h[3]+d)&4294967295;
        h[4]=(h[4]+e)&4294967295;
        h[5]=(h[5]+f)&4294967295;
        h[6]=(h[6]+g)&4294967295;
        h[7]=(h[7]+hh)&4294967295;
        block=block+64;
    }
    let digits="0123456789abcdef";
    let out="";
    for i in range(0,8) {
        let shift:long long=28;
        while shift>=0 {
            let shift_u:unsigned long long=
                (unsigned long long)shift;
            let nib=(long long)((h[i]>>shift_u)&15);
            out=concat(out,substr(digits,nib,nib+1));
            shift=shift-4;
        }
    }
    return out;
}
let data=Vector<unsigned char>();
for i in range(0,65536) {
    data.push((unsigned char)((i*37+11)%251));
}
let digest="";
for rep in range(0,REPS) {
    digest=sha256_hex(data.clone(),65536);
}
print(digest);
"""

RECEIPT_PROGRAMS = {
    "hello": "print(42);\n",
    "collections": r"""
import "std/hashmap.nx";
import "std/set.nx";
import "std/sort.nx";
let v=Vector<long long>();
let state:long long=123456789;
for i in range(0,100000) {
    state=(state*48271)%2147483647;
    v.push(state%1000000);
}
let s=sort_stable<long long>(v.clone());
let m=HashMap<long long,long long>();
for i in range(0,10000) { m.put(i,i*2); }
let total:long long=0;
for i in range(0,10000) {
    let g=m.get(i);
    total=total+g.unwrap();
}
let set=Set<long long>();
for i in range(0,10000) {
    let added=set.insert(i%5000);
}
print(s.at(0),s.at(99999),total,set.length());
""",
    "fib": r"""
function fib(n:long long):long long {
    if n<2 { return n; }
    return fib(n-1)+fib(n-2);
}
print(fib(30));
""",
    "sort": r"""
import "std/sort.nx";
let v=Vector<long long>();
let state:long long=987654321;
for i in range(0,200000) {
    state=(state*48271)%2147483647;
    v.push(state);
}
let s=sort_stable<long long>(v.clone());
print(s.at(0),s.at(100000),s.at(199999),
      is_sorted<long long>(s.clone()));
""",
}

WASMTIME_HELPER = r"""
import sys
from importlib.metadata import version
from wasmtime import (Engine, Store, Module, Linker,
                      WasiConfig, ExitTrap)
print("wasmtime-version", version("wasmtime"))
for path in sys.argv[1:]:
    engine = Engine()
    store = Store(engine)
    cfg = WasiConfig()
    cfg.argv = [path]
    cfg.inherit_stdout()
    cfg.inherit_stderr()
    store.set_wasi(cfg)
    linker = Linker(engine)
    linker.define_wasi()
    module = Module.from_file(engine, path)
    instance = linker.instantiate(store, module)
    try:
        instance.exports(store)["_start"](store)
        print("exit", path, 0)
    except ExitTrap as trap:
        print("exit", path, trap.code)
"""


def _median_ms(times):
    return statistics.median(times) * 1000.0


def run_receipt():
    missing = tools_missing()
    if missing:
        print("SKIP receipt: missing " + ", ".join(missing))
        return 0
    programs = dict(RECEIPT_PROGRAMS)
    programs["sha256"] = SHA256_LOCAL.replace("REPS", "1")
    programs["sha256_perf"] = SHA256_LOCAL.replace(
        "REPS", "30")
    programs["panic"] = (
        "print(\"before\");\n"
        "let a:long long=9223372036854775807;\n"
        "print(a+1);\n")
    built = {}
    with tempfile.TemporaryDirectory() as tmp:
        h = Harness(tmp)
        for name, code in programs.items():
            native_built, native_exe = h.build(name, code)
            wasm_built, wasm = h.build(name, code,
                                       target="wasm32")
            built[name] = (native_built, native_exe,
                           wasm_built, wasm)
            if native_built.returncode != 0 \
                    or wasm_built.returncode != 0:
                print(f"FAIL receipt {name} build: "
                      + (native_built.stdout
                         + native_built.stderr
                         + wasm_built.stdout
                         + wasm_built.stderr)[:300])
                return 1
        print("## Sizes")
        print("")
        print("| Program | wasm B | wasm gzip-9 B | "
              "native B |")
        print("|---|---:|---:|---:|")
        for name in ("hello", "collections", "sha256"):
            _, native_exe, _, wasm = built[name]
            wasm_bytes = Path(wasm).read_bytes()
            gz = gzip.compress(wasm_bytes, compresslevel=9,
                                mtime=0)
            print(f"| {name} | {len(wasm_bytes):,} | "
                  f"{len(gz):,} | "
                  f"{Path(native_exe).stat().st_size:,} |")
        # Correctness anchors for the perf programs.
        for name in ("fib", "sort", "sha256_perf",
                     "collections"):
            _, native_exe, _, wasm = built[name]
            native = h.run_native(native_exe)
            wasm_run = h.run_wasm(wasm)
            status = "exact" if (
                native.stdout == wasm_run.stdout
                and native.returncode == wasm_run.returncode
            ) else "MISMATCH"
            print(f"correctness {name}: {status} "
                  f"out={native.stdout[:90]!r}")
            if status != "exact":
                return 1
        print("")
        print("## Runtime medians (interleaved, "
              "alternating order)")
        print("")
        print("| Workload | native median ms | "
              "wasm (Node WASI) median ms | ratio |")
        print("|---|---:|---:|---:|")
        reps = 7
        for name in ("hello", "fib", "sort",
                     "sha256_perf"):
            _, native_exe, _, wasm = built[name]
            native_times, wasm_times = [], []
            for rep in range(reps):
                order = ("native", "wasm") if rep % 2 == 0 \
                    else ("wasm", "native")
                for which in order:
                    started = time.perf_counter()
                    if which == "native":
                        h.run_native(native_exe)
                        native_times.append(
                            time.perf_counter() - started)
                    else:
                        h.run_wasm(wasm)
                        wasm_times.append(
                            time.perf_counter() - started)
            native_ms = _median_ms(native_times)
            wasm_ms = _median_ms(wasm_times)
            label = "sha256 (30x64KiB, receipt-local)" \
                if name == "sha256_perf" else name
            print(f"| {label} | {native_ms:.1f} | "
                  f"{wasm_ms:.1f} | "
                  f"{wasm_ms / native_ms:.2f}x |")
        print("")
        print("## Wasmtime")
        print("")
        candidates = [
            Path.home() / "workspace" / "toolchains"
            / "wasmtime-venv" / "bin" / "python",
            Path(sys.executable),
        ]
        helper = Path(tmp) / "wt.py"
        helper.write_text(WASMTIME_HELPER)
        targets = [str(built[name][3]) for name in
                   ("hello", "panic", "collections")]
        ran = None
        for candidate in candidates:
            if not candidate.exists():
                continue
            probe = subprocess.run(
                [str(candidate), "-c", "import wasmtime"],
                capture_output=True, timeout=60)
            if probe.returncode != 0:
                continue
            ran = subprocess.run(
                [str(candidate), str(helper), *targets],
                capture_output=True, timeout=120, cwd=ROOT)
            print(f"python: {candidate}")
            print(ran.stdout.decode("utf-8", "replace"))
            print(ran.stderr.decode("utf-8", "replace"))
            break
        if ran is None:
            print("wasmtime absent: no importable wasmtime "
                  "in venv or system python; Node WASI "
                  "remains the evidence")
    return 0


if __name__ == "__main__":
    if "--receipt" in sys.argv:
        sys.exit(run_receipt())
    sys.exit(run_matrix())
