#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Testing (0.97): Go testing parity — runner with
subtests/table/parallel/skip/cleanup/filter/shuffle/
timeout, benchmarks with ns/op + allocs/op, fuzz corpus/
mutation/coverage feedback/minimise/persistence, coverage
registry + profile + nx cover tool, httptest recorder and
loopback server.

Loopback only. The fuzz target is a local labelled
predicate, the HTTP server binds 127.0.0.1 ephemeral.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


APP = r'''
import "std/testing.nx";
import "std/httptest.nx";

function section(name:string):void {
    print("===",name,"===");
}

class Api extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        if ctx.route_id==1 {
            ctx.text(200,"hello");
            return move ctx;
        }
        if ctx.route_id==2 {
            let name=ctx.param_or("name","?");
            let body=String.from("user:");
            body.append_owned(name.clone());
            ctx.text(200,body.to_string());
            return move ctx;
        }
        if ctx.route_id==3 {
            ctx.text(201,ctx.body.to_string());
            return move ctx;
        }
        ctx.json_error(404,"not found");
        return move ctx;
    }
}
function make_app():Api {
    let app=Api();
    app.get("/hello",1);
    app.get("/users/:name",2);
    app.post("/echo",3);
    return move app;
}

function unit_runner():void {
    section("runner");
    let runner=TestRunner();
    runner.set_verbose(true);
    runner.add("TestPass",closure (t:TestT):void {
        let _a=t.expect_eq_long(2,2);
        let _b=t.expect_eq_text("a","a");
        let _c=t.expect_true(true,"true");
        let _d=t.expect_false(false,"false");
        let _e=t.expect_ne_long(1,2);
        let _f=t.expect_contains("hello","ell");
        let _g=t.expect_near(1.0,1.05,0.1);
        t.log("a log line");
        t.helper();
        let _h=testing_subtest(t.clone(),"child",
            closure (sub:TestT):void {
            let _i=sub.expect_eq_long(3,3);
        });
        testing_subtest_parallel(t.clone(),"par-a",
            closure (sub:TestT):void {
            let _i=sub.expect_true(true,"a");
        });
        testing_subtest_parallel(t.clone(),"par-b",
            closure (sub:TestT):void {
            let _i=sub.expect_true(true,"b");
        });
        t.cleanup(closure once ():void {
            print("cleanup-first-registered");
        });
        t.cleanup(closure once ():void {
            print("cleanup-second-registered");
        });
    });
    runner.add("TestFail",closure (t:TestT):void {
        let _a=t.expect_eq_long(1,2);
        let _b=t.expect_eq_text("x","y");
    });
    runner.add("TestSubFail",closure (t:TestT):void {
        let _a=testing_subtest(t.clone(),"bad-child",
            closure (sub:TestT):void {
            sub.error("child broke");
        });
        print("subtest returned",_a);
    });
    runner.add("TestSkip",closure (t:TestT):void {
        if !t.skip("not today") {return;}
        t.error("unreachable after skip return");
    });
    runner.add("TestFatal",closure (t:TestT):void {
        if !t.require_eq_long(1,2) {return;}
        t.error("unreachable after fatal return");
    });
    runner.add_parallel("TestParallelA",
        closure (t:TestT):void {
        let _a=t.expect_true(true,"pa");
    });
    runner.add_parallel("TestParallelB",
        closure (t:TestT):void {
        let _a=t.expect_true(true,"pb");
    });
    let table=TestTable();
    table.add("one","1","one");
    table.add("two","2","two");
    table.add("wrong","3","three");
    runner.add_table("TestTable",move table,
        closure (t:TestT,input:String):String {
        if input.equals_text("1") {
            return String.from("one");
        }
        if input.equals_text("2") {
            return String.from("two");
        }
        return String.from("tres");
    });
    let report=runner.run();
    print("counts",report.passed,report.failed,
          report.skipped,report.total(),report.exit_code());

    section("filter");
    let filtered=TestRunner();
    filtered.add("TestAlpha",closure (t:TestT):void {});
    filtered.add("TestBeta",closure (t:TestT):void {});
    filtered.add("OtherGamma",closure (t:TestT):void {});
    filtered.set_filter("Test*");
    let freport=filtered.run_quiet();
    print("filter-glob",freport.passed,freport.total());
    let filtered2=TestRunner();
    filtered2.add("TestAlpha",closure (t:TestT):void {});
    filtered2.add("TestBeta",closure (t:TestT):void {});
    filtered2.set_filter("Alpha");
    let freport2=filtered2.run_quiet();
    print("filter-substring",freport2.passed,freport2.total());
    print("glob",testing_glob_match("Test?lpha","TestAlpha"),
          testing_glob_match("Test*","Other"),
          testing_glob_match("*a*b*","xxaybzz"));

    section("shuffle-timeout");
    let shuffled=TestRunner();
    for i in range(0,6) {
        let name=String.from("Test");
        name.append_owned(pyi_i64_text(i));
        shuffled.add(name.to_string(),
            closure (t:TestT):void {});
    }
    shuffled.set_shuffle(7);
    shuffled.set_verbose(true);
    let sreport=shuffled.run_quiet();
    print(sreport.output.to_string());
    let slow=TestRunner();
    slow.set_timeout_ms(1);
    slow.add("TestSlow",closure (t:TestT):void {
        let slept=time_sleep(0.05);
        assert(slept.is_ok());
        let _a=t.expect_true(true,"slow but passing");
    });
    let slow_report=slow.run_quiet();
    print(slow_report.output.to_string());
    print("slow-counts",slow_report.passed,
          slow_report.failed);

    section("tempdir-setenv");
    let env_runner=TestRunner();
    env_runner.add("TestEnv",closure (t:TestT):void {
        let dir=t.temp_dir();
        print("temp-dir-made",dir.length()>0,
              os_path_isdir(dir.to_string()));
        t.setenv("NIX_TESTING_097","present");
        let value=os_getenv_or("NIX_TESTING_097","absent");
        print("setenv-value",value.to_string());
        print("deadline-none",t.deadline_remaining_ms());
    });
    let env_report=env_runner.run_quiet();
    print("env-passed",env_report.passed);
    let restored=os_getenv_or("NIX_TESTING_097","absent");
    print("setenv-restored",restored.to_string());
}

function unit_bench():void {
    section("bench");
    let runner=BenchRunner();
    runner.set_benchtime_ms(30);
    runner.set_verbose(true);
    runner.add("Add",closure (b:BenchB):long long {
        let total:long long=0;
        for i in range(0,b.n()) {total=total+i;}
        return total;
    });
    runner.add("AllocString",closure (b:BenchB):long long {
        let total:long long=0;
        for i in range(0,b.n()) {
            let text=String.from("hello benchmark world");
            total=total+text.length();
        }
        return total;
    });
    runner.add("Bytes",closure (b:BenchB):long long {
        b.set_bytes(4096);
        let total:long long=0;
        for i in range(0,b.n()) {
            let text=String.from("0123456789abcdef");
            total=total+text.length();
        }
        return total;
    });
    runner.add("Skip",closure (b:BenchB):long long {
        let _s=b.skip("no hardware");
        return 0;
    });
    runner.add("ResetTimer",closure (b:BenchB):long long {
        let setup=String.from("setup allocation");
        b.reset_timer();
        let total:long long=setup.length();
        for i in range(0,b.n()) {total=total+1;}
        return total;
    });
    let out=runner.run();
    print("bench-round",bench_round_up(1),bench_round_up(4),
          bench_round_up(6),bench_round_up(11),
          bench_round_up(101));
    let count:long long=0;
    unsafe {count=nx2_alloc_count();}
    print("alloc-counter-live",count>0);
}

function unit_fuzz(corpus_dir:string):void {
    section("fuzz");
    let engine=FuzzEngine();
    engine.set_seed(42);
    engine.add_seed_text("hello");
    engine.add_seed_text("12345");
    engine.add_dictionary("BUG");
    engine.set_corpus_dir(corpus_dir);
    let result=engine.run(closure (data:String):long long {
        cover_line("unit.nx",10);
        if data.find("BUG")>=0 {
            cover_branch("unit.nx",11,"bug");
            return 7;
        }
        cover_branch("unit.nx",11,"clean");
        return 0;
    },200000,0);
    let report=result.report();
    print(report.to_string());
    print("fuzz-failed",result.failed,result.failure_code);
    print("fuzz-minimized",
          result.minimized_input.to_string(),
          result.minimized_input.length());
    print("fuzz-corpus",engine.corpus_length());

    section("fuzz-clean");
    let clean=FuzzEngine();
    clean.set_seed(9);
    clean.add_seed_text("abc");
    let clean_result=clean.run(
        closure (data:String):long long {
        if data.length()>3 {
            cover_branch("unit.nx",20,"long");
        }else {
            cover_branch("unit.nx",20,"short");
        }
        return 0;
    },5000,0);
    print("clean-failed",clean_result.failed,
          clean_result.iterations,
          clean_result.new_coverage_inputs,
          clean_result.corpus_size);

    section("fuzz-minimize");
    let minimized=fuzz_minimize(
        closure (data:String):long long {
        if data.find("XYZ")>=0 {return 3;}
        return 0;
    },String.from("aaaaXYZbbbb"),3);
    print("ddmin",minimized.to_string(),minimized.length());
    let minimized2=fuzz_minimize(
        closure (data:String):long long {
        if data.length()>=4 {return 5;}
        return 0;
    },String.from("abcdefgh"),5);
    print("ddmin-len",minimized2.length());

    section("fuzz-corpus-io");
    let loaded_engine=FuzzEngine();
    let loaded=loaded_engine.load_corpus(corpus_dir);
    print("loaded-ok",loaded.is_ok());
    if loaded.is_ok() {
        print("loaded-count",loaded.unwrap(),
              loaded_engine.corpus_length());
    }
    let missing=loaded_engine.load_corpus(
        "/nonexistent-nix-097");
    print("loaded-missing-err",missing.is_err(),
          missing.unwrap_err());
    let unbounded=FuzzEngine();
    let unbounded_result=unbounded.run(
        closure (data:String):long long {return 0;},0,0);
    print("unbounded",unbounded_result.failed,
          unbounded_result.failure_code);
    let hex=fuzz_hex_encode(String.from("AB"));
    print("hex",hex.to_string());
    let decoded=fuzz_hex_decode(String.from("4142"));
    print("hex-decode-ok",decoded.is_ok());
    let bad_hex=fuzz_hex_decode(String.from("zz"));
    print("hex-decode-err",bad_hex.is_err(),
          bad_hex.unwrap_err());
}

function unit_cover(profile_path:string):void {
    section("cover");
    let registry=CoverRegistry();
    registry.register_line("demo.nx",1);
    registry.register_line("demo.nx",2);
    registry.register_line("demo.nx",3);
    registry.register_branch("demo.nx",2,"then");
    registry.register_branch("demo.nx",2,"else");
    registry.hit_line("demo.nx",1);
    registry.hit_line("demo.nx",2);
    registry.hit_line("demo.nx",2);
    registry.hit_branch("demo.nx",2,"then");
    print("cover-counts",
          registry.covered_count(cover_KIND_LINE()),
          registry.total_count(cover_KIND_LINE()),
          registry.covered_count(cover_KIND_BRANCH()),
          registry.total_count(cover_KIND_BRANCH()));
    print("cover-percent",registry.line_percent(),
          registry.branch_percent());
    let report=registry.report();
    print(report.to_string());
    let profile=registry.profile_text();
    print(profile.to_string());
    let other=CoverRegistry();
    other.hit_line("demo.nx",3);
    other.hit_branch("demo.nx",2,"else");
    registry.merge(other.clone());
    print("cover-merged",registry.line_percent(),
          registry.branch_percent());
    registry.reset();
    print("cover-reset",registry.line_percent());

    cover_register_line("demo.nx",2);
    cover_register_line("demo.nx",3);
    cover_register_branch("demo.nx",3,"then");
    cover_register_branch("demo.nx",3,"else");
    cover_line("demo.nx",2);
    cover_line("demo.nx",3);
    cover_branch("demo.nx",3,"then");
    let global_report=cover_report();
    print(global_report.to_string());
    let written=cover_write_profile(profile_path);
    print("profile-written",written.is_ok());
    cover_shutdown_global();
}

function unit_http():void {
    section("httptest-recorder");
    let recorder=HttptestRecorder<Api>(make_app());
    let ctx=recorder.get("/hello");
    print("recorder-hello",ctx.status,
          ctx.response_body.to_string());
    let result=recorder.get_result("/users/ali?x=1");
    print("recorder-param",result.status,
          result.body.to_string());
    let missing=recorder.get_result("/missing");
    print("recorder-missing",missing.status);
    let echoed=recorder.post_result("/echo","payload");
    print("recorder-echo",echoed.status,
          echoed.body.to_string());
    let request=httptest_new_request_text(
        "GET","/hello?a=b","");
    print("new-request",request.method.to_string(),
          request.path.to_string(),
          request.query_text.to_string(),
          request.remote.to_string());
    let host=request.header("Host");
    print("new-request-host",host.is_some());
    if host.is_some() {
        let host_value=host.take();
        print("host-value",host_value.to_string());
    }

    section("httptest-server");
    let server_result=httptest_new_server<Api>(make_app());
    print("server-ok",server_result.is_ok());
    let server=server_result.take();
    let url=server.url();
    print("server-url-prefix",
          url.starts_with_text("http://127.0.0.1:"),
          server.port>0);
    let response=server.get("/hello");
    print("live-get-ok",response.is_ok());
    if response.is_ok() {
        let resp=response.take();
        print("live-hello",resp.status,
              resp.body.to_string());
    }
    let headers=PyHeaders();
    headers.add("Content-Type","text/plain");
    let posted=server.request("POST","/echo",
        String.from("live-payload"),move headers);
    print("live-post-ok",posted.is_ok());
    if posted.is_ok() {
        let resp=posted.take();
        print("live-echo",resp.status,resp.body.to_string());
    }
    let missing_live=server.get("/missing");
    if missing_live.is_ok() {
        let resp=missing_live.take();
        print("live-missing",resp.status);
    }
    server.close();
    server.close();
    print("server-closed");
    let after=server.get("/hello");
    print("after-close-err",after.is_err());
}

let mode=arg(1);
if mode=="runner" {unit_runner();}
if mode=="bench" {unit_bench();}
if mode=="fuzz" {unit_fuzz(arg(2));}
if mode=="cover" {unit_cover(arg(2));}
if mode=="http" {unit_http();}
cover_shutdown_global();
'''


def build(tmp):
    src = ROOT / ".testing-test.nx"
    src.write_text(APP)
    exe = tmp / "testapp"
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    r = subprocess.run(
        [FRONTEND, "build", str(src), "--audit-heap", "-O2",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=300, cwd=ROOT,
        env=env)
    src.unlink(missing_ok=True)
    check("testing build", r.returncode == 0,
          (r.stdout + r.stderr)[:1500])
    return exe if r.returncode == 0 else None


def run_mode(exe, mode, *args):
    r = subprocess.run([str(exe), mode, *args],
                       capture_output=True, text=True,
                       timeout=120, cwd=ROOT)
    check(f"{mode} rc", r.returncode == 0, r.stderr[-500:])
    check(f"{mode} heap", "0 live blocks" in r.stderr,
          r.stderr[-300:])
    return r.stdout


def sections(out):
    result = {}
    current = None
    for line in out.splitlines():
        m = re.match(r"=== (\S+) ===", line)
        if m:
            current = m.group(1)
            result[current] = []
        elif current:
            result[current].append(line)
    return {k: "\n".join(v) for k, v in result.items()}


def runner_checks(exe):
    out = run_mode(exe, "runner")
    sec = sections(out)
    runner = sec.get("runner", "")
    for needle in ["=== RUN   TestPass",
                   "    --- PASS: child",
                   "    --- PASS: par-a",
                   "    --- PASS: par-b",
                   "--- PASS: TestPass",
                   "--- FAIL: TestFail",
                   "got 1, want 2",
                   'got "x", want "y"',
                   "--- FAIL: TestSubFail",
                   "child broke",
                   "subtest returned false",
                   "--- SKIP: TestSkip",
                   "skip: not today",
                   "--- FAIL: TestFatal",
                   "--- PASS: TestParallelA",
                   "--- PASS: TestParallelB",
                   "    --- PASS: one",
                   "    --- PASS: two",
                   "    --- FAIL: wrong",
                   'got "tres", want "three"',
                   "--- FAIL: TestTable",
                   "FAIL\nFAIL\t3 passed, 4 failed, 1 skipped",
                   "counts 3 4 1 8 1"]:
        check(f"runner {needle[:40]}", needle in runner,
              runner[-1200:])
    check("runner cleanup LIFO",
          runner.find("cleanup-second-registered")
          < runner.find("cleanup-first-registered")
          and "cleanup-first-registered" in runner,
          runner[-800:])
    check("runner no unreachable",
          "unreachable after" not in runner, runner[-800:])
    filt = sec.get("filter", "")
    for needle in ["filter-glob 2 2", "filter-substring 1 1",
                   "glob true false true"]:
        check(f"filter {needle}", needle in filt, filt)
    shuffle = sec.get("shuffle-timeout", "")
    check("shuffle all pass",
          "6 passed, 0 failed, 0 skipped" in shuffle, shuffle)
    check("timeout fails slow",
          "exceeded timeout 1ms" in shuffle
          and "slow-counts 0 1" in shuffle, shuffle)
    env = sec.get("tempdir-setenv", "")
    for needle in ["temp-dir-made true true",
                   "setenv-value present",
                   "deadline-none -1",
                   "env-passed 1",
                   "setenv-restored absent"]:
        check(f"env {needle}", needle in env, env)


def bench_checks(exe):
    out = run_mode(exe, "bench")
    bench = sections(out).get("bench", "")
    for name in ["BenchmarkAdd-", "BenchmarkAllocString-",
                 "BenchmarkBytes-", "BenchmarkSkip-",
                 "BenchmarkResetTimer-"]:
        check(f"bench {name}", name in bench, bench)
    check("bench ns/op", "ns/op" in bench, bench)
    alloc = re.search(r"BenchmarkAllocString-\d+\t\d+\t"
                      r"[\d.]+ ns/op\t(\d+) B/op\t"
                      r"([\d.]+) allocs/op", bench)
    check("bench allocs measured", alloc is not None, bench)
    if alloc:
        check("bench alloc bytes sane",
              0 < int(alloc.group(1)) < 4096, alloc.group(0))
        check("bench allocs/op sane",
              0.5 < float(alloc.group(2)) < 4.0, alloc.group(0))
    check("bench MB/s", "MB/s" in bench, bench)
    check("bench skip", "--- SKIP: no hardware" in bench, bench)
    check("bench sink", "sink=" in bench, bench)
    check("bench round", "bench-round 1 5 10 20 200" in bench,
          bench)
    check("alloc counter live",
          "alloc-counter-live true" in bench, bench)


def fuzz_checks(exe, tmp):
    corpus = tmp / "corpus"
    out = run_mode(exe, "fuzz", str(corpus))
    sec = sections(out)
    fuzz = sec.get("fuzz", "")
    for needle in ["fuzz-failed true 7",
                   "fuzz-minimized BUG 3",
                   "FAILED code 7"]:
        check(f"fuzz {needle}", needle in fuzz, fuzz)
    check("fuzz corpus grew",
          re.search(r"fuzz-corpus [3-9]", fuzz) is not None,
          fuzz)
    entries = list(corpus.glob("*")) if corpus.is_dir() else []
    check("fuzz corpus persisted", len(entries) >= 1,
          str(entries))
    for entry in entries:
        text = entry.read_text().strip()
        check("corpus entry hex",
              re.fullmatch(r"[0-9a-f]+", text) is not None,
              text[:80])
    clean = sec.get("fuzz-clean", "")
    check("fuzz clean budget",
          "clean-failed false 5000" in clean, clean)
    check("fuzz coverage feedback",
          re.search(r"clean-failed false 5000 [1-9]",
                    clean) is not None, clean)
    minimize = sec.get("fuzz-minimize", "")
    for needle in ["ddmin XYZ 3", "ddmin-len 4"]:
        check(f"minimize {needle}", needle in minimize,
              minimize)
    io = sec.get("fuzz-corpus-io", "")
    for needle in ["loaded-ok true", "loaded-missing-err true 4203",
                   "unbounded true 4202", "hex 4142",
                   "hex-decode-ok true",
                   "hex-decode-err true 4201"]:
        check(f"fuzz-io {needle}", needle in io, io)
    check("fuzz loaded count",
          re.search(r"loaded-count [1-9]", io) is not None, io)


def cover_checks(exe, tmp):
    profile = tmp / "cover.out"
    out = run_mode(exe, "cover", str(profile))
    cover = sections(out).get("cover", "")
    for needle in ["cover-counts 2 3 1 2",
                   "demo.nx: lines 66.6% (2/3) branches "
                   "50.0% (1/2)",
                   "total: lines 66.6% branches 50.0%",
                   "uncovered demo.nx:3",
                   "uncovered demo.nx:2 branch else",
                   "mode: count",
                   "demo.nx:1.1,1.2 1 1",
                   "demo.nx:2.1,2.2 1 2",
                   "demo.nx:2.1,2.2 1 1 #branch:then",
                   "cover-merged 100 100",
                   "cover-reset 0",
                   "profile-written true"]:
        check(f"cover {needle[:44]}", needle in cover,
              cover[-1200:])
    check("profile file", profile.is_file()
          and "mode: count" in profile.read_text(),
          str(profile))
    # nx cover tool merges profile against a source file.
    demo = tmp / "demo.nx"
    demo.write_text(
        "function f(x:long long):long long {\n"
        "    let y=x+1;\n"
        "    if y>0 {return y;}\n"
        "    return 0;\n"
        "}\n"
        "print(f(1));\n")
    r = subprocess.run(
        [str(ROOT / "nx"), "cover", str(profile), str(demo)],
        capture_output=True, text=True, timeout=60, cwd=ROOT)
    check("nx cover rc", r.returncode == 0, r.stderr)
    check("nx cover report",
          "lines 50.0% (2/4)" in r.stdout
          and "branches 50.0% (1/2)" in r.stdout
          and "uncovered" in r.stdout, r.stdout)
    r = subprocess.run(
        [str(ROOT / "nx"), "cover", str(profile), str(demo),
         "--min-line", "90"],
        capture_output=True, text=True, timeout=60, cwd=ROOT)
    check("nx cover threshold fails", r.returncode == 1,
          r.stdout + r.stderr)
    r = subprocess.run(
        [str(ROOT / "nx"), "cover", str(profile), str(demo),
         "--format", "json"],
        capture_output=True, text=True, timeout=60, cwd=ROOT)
    try:
        data = json.loads(r.stdout)
        ok = (data["lines_total"] == 4
              and data["branches_total"] == 2)
    except (ValueError, KeyError):
        ok = False
    check("nx cover json", ok, r.stdout[:400])


def http_checks(exe):
    out = run_mode(exe, "http")
    sec = sections(out)
    recorder = sec.get("httptest-recorder", "")
    for needle in ["recorder-hello 200 hello",
                   "recorder-param 200 user:ali",
                   "recorder-missing 404",
                   "recorder-echo 201 payload",
                   "new-request GET /hello a=b 192.0.2.1:1234",
                   "new-request-host true",
                   "host-value example.com"]:
        check(f"recorder {needle[:40]}", needle in recorder,
              recorder)
    server = sec.get("httptest-server", "")
    for needle in ["server-ok true",
                   "server-url-prefix true true",
                   "live-get-ok true",
                   "live-hello 200 hello",
                   "live-post-ok true",
                   "live-echo 201 live-payload",
                   "live-missing 404",
                   "server-closed",
                   "after-close-err true"]:
        check(f"server {needle}", needle in server, server)


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe = build(tmp)
        if exe is None:
            print(f"0/{checks} testing checks passed")
            return 1
        runner_checks(exe)
        bench_checks(exe)
        fuzz_checks(exe, tmp)
        cover_checks(exe, tmp)
        http_checks(exe)
    if failures:
        print(f"{checks - len(failures)}/{checks} "
              "testing checks passed")
        for failure in failures:
            print("FAIL", failure)
        return 1
    print(checks, "testing checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
