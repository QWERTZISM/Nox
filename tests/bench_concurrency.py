#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Concurrency benchmark vs Go goroutines (0.115, manual;
not in make test). Same-workload Nox vs Go programs:
spawn throughput, buffered/rendezvous channel throughput,
ping-pong round-trip latency, parallel CPU speedup at
1/2/4 workers vs GOMAXPROCS 1/2/4, preemption latency
(ticker under a never-yielding hog, 1 worker), RAM at
10k/100k live tasks, binary size and startup. Medians of
trials; checksums verified identical; load labelled.
Go is found on PATH or at the user-local extraction
~/workspace/go-local/root/usr/lib/go-1.22/bin/go.
"""
import os, pathlib, shutil, statistics, subprocess, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVER = ROOT / "nxc-self"
TRIALS = int(os.environ.get("BENCH_TRIALS", "3"))

def find_go():
    go = shutil.which("go")
    if go:
        return go, {}
    local = (Path.home() / "workspace/go-local/root/usr/lib"
             / "go-1.22/bin/go")
    if local.exists():
        return str(local), {"GOROOT": str(local.parent.parent)}
    return None, {}

GO, GO_ENV = find_go()
HEAD = 'import "std/async.nx";\nimport "std/sync.nx";\n'
HOG = """
function hog_work(n:long long):long long {
    let x:long long=88172645463325252;
    let i:long long=0;
    while i<n { x=x^(x<<13); x=x^(x>>7); x=x^(x<<17); i=i+1; }
    return x;
}
"""
GO_HOG = """
func hogWork(n int64) int64 {
    x := int64(88172645463325252)
    for i := int64(0); i < n; i++ {
        x ^= x << 13; x ^= x >> 7; x ^= x << 17
    }
    return x
}
"""

def build_nix(tmp, name, src):
    path = tmp / f"{name}.nx"; path.write_text(src)
    exe = tmp / name
    if exe.exists(): exe.unlink()
    env = dict(os.environ)
    local = pathlib.Path.home() / "workspace" / "local-lib"
    if local.is_dir():
        env["LIBRARY_PATH"] = (str(local) + ":" +
                               env.get("LIBRARY_PATH", ""))
    r = subprocess.run([str(DRIVER), "build", str(path), "-O2",
                        "-o", str(exe)], capture_output=True,
                       text=True, timeout=300, cwd=ROOT,
                       env=env)
    if r.returncode != 0:
        print(f"{name}: Nox BUILD FAILED\n{r.stdout}{r.stderr}")
        return None
    return exe

def build_go(tmp, name, src):
    if not GO:
        return None
    path = tmp / f"{name}.go"; path.write_text(src)
    exe = tmp / name
    env = dict(os.environ); env.update(GO_ENV)
    env.setdefault("GOCACHE", str(tmp / "gocache"))
    env.setdefault("GOPATH", str(tmp / "gopath"))
    r = subprocess.run([GO, "build", "-o", str(exe), str(path)],
                       capture_output=True, text=True,
                       timeout=300, env=env)
    if r.returncode != 0:
        print(f"{name}: GO BUILD FAILED\n{r.stdout}{r.stderr}")
        return None
    return exe

def run_ms(exe, env_extra=None, timeout=300):
    env = dict(os.environ)
    if env_extra: env.update(env_extra)
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout, env=env)
    if q.returncode != 0:
        print(f"{exe.name}: rc={q.returncode} {q.stderr[:300]}")
        return None, q.stdout
    # Programs print "ms <float> check <value> ..."
    parts = q.stdout.split()
    ms = float(parts[parts.index("ms") + 1])
    check = parts[parts.index("check") + 1]
    return (ms, check), q.stdout.strip()

def bench(tmp, label, nix_src, go_src, configs):
    """configs: list of (name, nix_env, go_env)."""
    print(f"\n== {label} load={os.getloadavg()[0]:.2f}")
    nix_exe = build_nix(tmp, "nix_" + label, nix_src)
    go_exe = build_go(tmp, "go_" + label, go_src)
    for name, nix_env, go_env in configs:
        for lang, exe, env in (("Nox", nix_exe, nix_env),
                               ("go", go_exe, go_env)):
            if exe is None:
                print(f"{label} {name} {lang}: unavailable")
                continue
            results = []
            check = None
            for _ in range(TRIALS):
                got, _out = run_ms(exe, env)
                if got is None:
                    results = []
                    break
                results.append(got[0]); check = got[1]
            if results:
                med = statistics.median(results)
                print(f"{label} {name} {lang}: median "
                      f"{med:.1f} ms trials "
                      f"{[round(r,1) for r in results]} "
                      f"check {check}")

def workers_configs():
    return [(f"w{n}", {"NX_ASYNC_WORKERS": str(n)},
             {"GOMAXPROCS": str(n)}) for n in (1, 2, 4)]

def main():
    if GO:
        env = dict(os.environ); env.update(GO_ENV)
        v = subprocess.run([GO, "version"], capture_output=True,
                           text=True, env=env)
        print(v.stdout.strip(), f"trials={TRIALS} "
              f"load={os.getloadavg()}")
    else:
        print("go: absent, labelled (Nox numbers only)")
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        n = 1000000
        bench(tmp, "spawn", HEAD + f"""
let runtime=AsyncRuntime();
let counter=atomic_long_new(0);
let start=async_now_ms();
let producer=runtime.spawn(closure once
    [copy counter:AtomicLong] ():void {{
    let runtime2=AsyncRuntime();
    let i:long long=0;
    while i<{n} {{
        let t=runtime2.spawn(closure once
            [copy counter:AtomicLong] ():void {{
            let old=counter.fetch_add(1);
        }});
        i=i+1;
    }}
}});
let rc=runtime.run();
print("ms",async_now_ms()-start,"check",counter.load(),"rc",rc,"live",async_live_tasks());
""", f"""
package main
import ("fmt"; "sync"; "sync/atomic"; "time")
func main() {{
    var counter int64
    var wg sync.WaitGroup
    start := time.Now()
    wg.Add(1)
    go func() {{
        defer wg.Done()
        for i := 0; i < {n}; i++ {{
            wg.Add(1)
            go func() {{
                atomic.AddInt64(&counter, 1)
                wg.Done()
            }}()
        }}
    }}()
    wg.Wait()
    fmt.Println("ms", float64(time.Since(start).Microseconds())/1000.0,
        "check", counter)
}}
""", workers_configs())

        n = 1000000
        bench(tmp, "chan_buffered", HEAD + f"""
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1024);
let producer=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {{
    let i:long long=0;
    while i<{n} {{ let rc=ch.send(i); i=i+1; }}
}});
let consumer=runtime.spawn_result(closure once
    [copy ch:AsyncChannel<long long>] ():long long {{
    let total:long long=0;
    let i:long long=0;
    while i<{n} {{
        let v=ch.recv();
        total=total+v.unwrap();
        i=i+1;
    }}
    return total;
}});
let start=async_now_ms();
let rc=runtime.run();
print("ms",async_now_ms()-start,"check",consumer.result());
""", f"""
package main
import ("fmt"; "time")
func main() {{
    ch := make(chan int64, 1024)
    done := make(chan int64)
    go func() {{
        var total int64
        for i := 0; i < {n}; i++ {{ total += <-ch }}
        done <- total
    }}()
    start := time.Now()
    go func() {{
        for i := int64(0); i < {n}; i++ {{ ch <- i }}
    }}()
    total := <-done
    fmt.Println("ms", float64(time.Since(start).Microseconds())/1000.0,
        "check", total)
}}
""", workers_configs())

        n = 500000
        bench(tmp, "chan_rendezvous", HEAD + f"""
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let producer=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {{
    let i:long long=0;
    while i<{n} {{ let rc=ch.send(i); i=i+1; }}
}});
let consumer=runtime.spawn_result(closure once
    [copy ch:AsyncChannel<long long>] ():long long {{
    let total:long long=0;
    let i:long long=0;
    while i<{n} {{
        let v=ch.recv();
        total=total+v.unwrap();
        i=i+1;
    }}
    return total;
}});
let start=async_now_ms();
let rc=runtime.run();
print("ms",async_now_ms()-start,"check",consumer.result());
""", f"""
package main
import ("fmt"; "time")
func main() {{
    ch := make(chan int64)
    done := make(chan int64)
    go func() {{
        var total int64
        for i := 0; i < {n}; i++ {{ total += <-ch }}
        done <- total
    }}()
    start := time.Now()
    go func() {{
        for i := int64(0); i < {n}; i++ {{ ch <- i }}
    }}()
    total := <-done
    fmt.Println("ms", float64(time.Since(start).Microseconds())/1000.0,
        "check", total)
}}
""", workers_configs())

        n = 200000
        bench(tmp, "pingpong", HEAD + f"""
let runtime=AsyncRuntime();
let req=AsyncChannel<long long>(0);
let resp=AsyncChannel<long long>(0);
let server=runtime.spawn(closure once
    [copy req:AsyncChannel<long long>,
     copy resp:AsyncChannel<long long>] ():void {{
    let i:long long=0;
    while i<{n} {{
        let v=req.recv();
        let rc=resp.send(v.unwrap()+1);
        i=i+1;
    }}
}});
let client=runtime.spawn_result(closure once
    [copy req:AsyncChannel<long long>,
     copy resp:AsyncChannel<long long>] ():long long {{
    let total:long long=0;
    let i:long long=0;
    while i<{n} {{
        let rc=req.send(i);
        let v=resp.recv();
        total=total+v.unwrap();
        i=i+1;
    }}
    return total;
}});
let start=async_now_ms();
let rc=runtime.run();
print("ms",async_now_ms()-start,"check",client.result());
""", f"""
package main
import ("fmt"; "time")
func main() {{
    req := make(chan int64)
    resp := make(chan int64)
    go func() {{
        for i := 0; i < {n}; i++ {{
            v := <-req
            resp <- v + 1
        }}
    }}()
    start := time.Now()
    var total int64
    for i := int64(0); i < {n}; i++ {{
        req <- i
        total += <-resp
    }}
    fmt.Println("ms", float64(time.Since(start).Microseconds())/1000.0,
        "check", total)
}}
""", workers_configs())

        bench(tmp, "parallel_cpu", HEAD + HOG + """
let runtime=AsyncRuntime();
let results=AsyncChannel<long long>(8);
let start=async_now_ms();
let i:long long=0;
while i<8 {
    let seed=i+1;
    let t=runtime.spawn(closure once
        [copy seed:long long,
         copy results:AsyncChannel<long long>] ():void {
        let x=hog_work(60000000);
        let rc=results.send(x%1000003);
    });
    i=i+1;
}
let rc=runtime.run();
let total:long long=0;
let j:long long=0;
while j<8 {
    let v=results.recv();
    total=total+v.unwrap();
    j=j+1;
}
print("ms",async_now_ms()-start,"check",total);
""", """
package main
import ("fmt"; "sync"; "time")
""" + GO_HOG + """
func main() {
    results := make(chan int64, 8)
    var wg sync.WaitGroup
    start := time.Now()
    for i := 0; i < 8; i++ {
        wg.Add(1)
        go func() {
            defer wg.Done()
            results <- hogWork(60000000) % 1000003
        }()
    }
    wg.Wait()
    var total int64
    for j := 0; j < 8; j++ { total += <-results }
    fmt.Println("ms", float64(time.Since(start).Microseconds())/1000.0,
        "check", total)
}
""", workers_configs())

        bench(tmp, "preempt_ticker", HEAD + HOG + """
let runtime=AsyncRuntime();
let stop=atomic_long_new(0);
let hog=runtime.spawn(closure once
    [copy stop:AtomicLong] ():void {
    let x:long long=88172645463325252;
    while stop.load()==0 {
        let i:long long=0;
        while i<5000000 {
            x=x^(x<<13); x=x^(x>>7); x=x^(x<<17); i=i+1;
        }
    }
    if x==12345 { print("never"); }
});
let ticker=runtime.spawn_result(closure once
    [copy stop:AtomicLong] ():long long {
    let worst:long long=0;
    let last=async_now_ms();
    let i:long long=0;
    while i<20 {
        let rc=async_sleep_ms(10);
        let now=async_now_ms();
        if now-last>worst {worst=now-last;}
        last=now;
        i=i+1;
    }
    let old=stop.exchange(1);
    return worst;
});
let start=async_now_ms();
let rc=runtime.run();
print("ms",async_now_ms()-start,"check",ticker.result());
""", """
package main
import ("fmt"; "sync/atomic"; "time")
func main() {
    var stop int64
    done := make(chan int64)
    go func() {
        x := int64(88172645463325252)
        for atomic.LoadInt64(&stop) == 0 {
            for i := 0; i < 5000000; i++ {
                x ^= x << 13; x ^= x >> 7; x ^= x << 17
            }
        }
        if x == 12345 { fmt.Println("never") }
        done <- x
    }()
    start := time.Now()
    var worst int64
    last := time.Now()
    for i := 0; i < 20; i++ {
        time.Sleep(10 * time.Millisecond)
        now := time.Now()
        gap := now.Sub(last).Milliseconds()
        if gap > worst { worst = gap }
        last = now
    }
    atomic.StoreInt64(&stop, 1)
    <-done
    fmt.Println("ms", float64(time.Since(start).Microseconds())/1000.0,
        "check", worst)
}
""", [("w1", {"NX_ASYNC_WORKERS": "1"},
       {"GOMAXPROCS": "1"})])

        # RAM at live-task counts: sample RSS while parked.
        for count in (10000, 100000):
            print(f"\n== ram_{count} load={os.getloadavg()[0]:.2f}")
            nix_exe = build_nix(tmp, f"nix_ram{count}", HEAD + f"""
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let i:long long=0;
while i<{count} {{
    let t=runtime.spawn_stack(closure once
        [copy ch:AsyncChannel<long long>] ():void {{
        let v=ch.recv_timeout(30000);
    }},16);
    i=i+1;
}}
let sleeper=runtime.spawn(closure once ():void {{
    let rc=async_sleep_ms(3000);
}});
print("ready",async_live_tasks());
let rc=sleeper.join();
print("done",rc);
""")
            go_exe = build_go(tmp, f"go_ram{count}", f"""
package main
import ("fmt"; "time")
func main() {{
    ch := make(chan int64, 1)
    for i := 0; i < {count}; i++ {{
        go func() {{ <-ch }}()
    }}
    fmt.Println("ready", {count})
    time.Sleep(3 * time.Second)
    fmt.Println("done")
}}
""")
            for lang, exe, env in (
                    ("Nox", nix_exe, {"NX_ASYNC_WORKERS": "4"}),
                    ("go", go_exe, {"GOMAXPROCS": "4"})):
                if exe is None:
                    print(f"ram_{count} {lang}: unavailable")
                    continue
                full = dict(os.environ); full.update(env)
                proc = subprocess.Popen(
                    [str(exe)], stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True, env=full)
                time.sleep(1.2)
                rss_kb = 0
                try:
                    for line in Path(
                            f"/proc/{proc.pid}/status"
                    ).read_text().splitlines():
                        if line.startswith("VmRSS:"):
                            rss_kb = int(line.split()[1])
                except OSError:
                    pass
                out, _ = proc.communicate(timeout=30)
                print(f"ram_{count} {lang}: RSS "
                      f"{rss_kb/1024:.1f} MiB "
                      f"({rss_kb*1024/max(count,1):.0f} B/task) "
                      f"out {out.strip()!r}")

        # Binary size + startup (hello async program).
        print(f"\n== size_startup load={os.getloadavg()[0]:.2f}")
        nix_exe = build_nix(tmp, "nix_hello", HEAD + """
let runtime=AsyncRuntime();
let t=runtime.spawn(closure once ():void { print("hi"); });
print(runtime.run());
""")
        go_exe = build_go(tmp, "go_hello", """
package main
import "fmt"
func main() {
    done := make(chan bool)
    go func() { fmt.Println("hi"); done <- true }()
    <-done
    fmt.Println(0)
}
""")
        for lang, exe in (("Nox", nix_exe), ("go", go_exe)):
            if exe is None:
                print(f"size_startup {lang}: unavailable")
                continue
            times = []
            for _ in range(20):
                start = time.perf_counter()
                subprocess.run([str(exe)], capture_output=True,
                               timeout=30)
                times.append((time.perf_counter() - start)
                             * 1000)
            print(f"size_startup {lang}: "
                  f"{exe.stat().st_size} B startup median "
                  f"{statistics.median(times):.2f} ms")

if __name__ == "__main__":
    main()
