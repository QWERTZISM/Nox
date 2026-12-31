#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 11 test fakes: std/testing_fakes.nx MemFs,
FakeClock, and FakeNetwork substitution doubles.

Compiles and runs one Nox program exercising all
three fakes including their error cases, and asserts
its stdout exactly. Also checks the module stays
under the 600-line budget, is listed in
PROFILE_CATALOG.md (the registry tests/phase3_profiles
requires to cover every std module), and that a bare
discarded Result from a fake is rejected by the
must-use Result rule. No real filesystem, clock, or
network is touched by the program under test.
"""
import os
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
import "std/testing_fakes.nx";

function memfs():void {
    let fs=MemFs();
    print("fs-empty",fs.count(),fs.is_empty(),
          fs.total_bytes(),fs.exists("a.txt"));
    let m1=fs.read("nope.txt");
    let m2=fs.remove("nope.txt");
    let m3=fs.size("nope.txt");
    let m4=fs.rename("nope.txt","x.txt");
    print("fs-missing",m1.unwrap_err(),m2.unwrap_err(),
          m3.unwrap_err(),m4.unwrap_err());
    let i1=fs.write_text("","x");
    let i2=fs.write_text("dir/","x");
    let i3=fs.read("");
    print("fs-invalid",i1.unwrap_err(),i2.unwrap_err(),
          i3.unwrap_err(),fs.exists(""),fs.exists("dir/"));
    let w1=fs.write_text("a.txt","hello");
    let w2=fs.write_text("dir/b.txt","world!");
    print("fs-write",w1.unwrap(),w2.unwrap(),
          fs.count(),fs.total_bytes());
    let saved_r=fs.read("a.txt");
    let saved=saved_r.take();
    let w3=fs.write_text("a.txt","hi");
    let now_r=fs.read("a.txt");
    let now=now_r.take();
    print("fs-overwrite",w3.unwrap(),now.to_string(),
          saved.to_string(),fs.count(),fs.total_bytes());
    let a1=fs.append_text("a.txt","!");
    let grown_r=fs.read("a.txt");
    let grown=grown_r.take();
    let a2=fs.append_text("c.txt","new");
    print("fs-append",a1.unwrap(),grown.to_string(),
          a2.unwrap(),fs.count(),fs.total_bytes());
    let w4=fs.write_text("./a.txt","dot");
    print("fs-exact",w4.unwrap(),fs.count(),
          fs.exists("a.txt"),fs.exists("./a.txt"));
    let all=fs.list();
    while all.length()>0 {
        let path=all.remove(0);
        print("fs-list",path.to_string());
    }
    let prefixed=fs.list_prefix("dir/");
    let prefixed_count=prefixed.length();
    let first=prefixed.remove(0);
    let no_match=fs.list_prefix("zzz");
    print("fs-prefix",prefixed_count,first.to_string(),
          no_match.length());
    let r1=fs.rename("c.txt","dir/c.txt");
    let moved_r=fs.read("dir/c.txt");
    let moved=moved_r.take();
    print("fs-rename",r1.unwrap(),fs.exists("c.txt"),
          moved.to_string());
    let r2=fs.rename("dir/c.txt","a.txt");
    let replaced_r=fs.read("a.txt");
    let replaced=replaced_r.take();
    print("fs-rename-over",r2.unwrap(),
          replaced.to_string(),fs.count());
    let r3=fs.rename("a.txt","a.txt");
    let r4=fs.rename("gone.txt","x.txt");
    let r5=fs.rename("a.txt","x/");
    print("fs-rename-err",r3.unwrap(),r4.unwrap_err(),
          r5.unwrap_err());
    let d1=fs.remove("dir/b.txt");
    let d2=fs.remove("dir/b.txt");
    print("fs-remove",d1.unwrap(),d2.unwrap_err(),
          fs.count(),fs.exists("dir/b.txt"));
    let cap=fs.set_max_files(2);
    let blocked=fs.write_text("new.txt","x");
    let over=fs.write_text("a.txt","cap");
    let bad_cap=fs.set_max_files(-1);
    print("fs-capacity",cap.unwrap(),blocked.unwrap_err(),
          over.unwrap(),bad_cap.unwrap_err());
    let cap_off=fs.set_max_files(0);
    let w5=fs.write_text("new.txt","x");
    print("fs-capacity-off",cap_off.unwrap(),w5.unwrap(),
          fs.count());
    let copy=fs.clone();
    let cw=copy.write_text("a.txt","changed");
    let orig_r=fs.read("a.txt");
    let orig=orig_r.take();
    let clone_r=copy.read("a.txt");
    let cloned=clone_r.take();
    print("fs-clone",cw.unwrap(),orig.to_string(),
          cloned.to_string(),copy.count());
    let raw=String();
    raw.append_byte(65);
    raw.append_byte(0);
    raw.append_byte(66);
    let bw=fs.write("bin.dat",move raw);
    let bin_r=fs.read("bin.dat");
    let bin=bin_r.take();
    print("fs-binary",bw.unwrap(),bin.length(),
          (long long)bin.byte_at(0),
          (long long)bin.byte_at(1),
          (long long)bin.byte_at(2));
    fs.clear();
    let cleared_count=fs.count();
    let cleared_empty=fs.is_empty();
    let after=fs.read("a.txt");
    let w6=fs.write_text("after.txt","ok");
    let back_r=fs.read("after.txt");
    let back=back_r.take();
    print("fs-clear",cleared_count,cleared_empty,
          after.unwrap_err(),w6.unwrap(),
          back.to_string());
}

function fake_clock():void {
    let fresh=FakeClock();
    print("clock-fresh",fresh.now_ns(),
          fresh.monotonic_ns(),fresh.now_ms(),
          fresh.now_seconds()==0.0);
    let clock=FakeClock.starting_at(1000000000);
    let start=clock.now_ns();
    print("clock-start",start,clock.monotonic_ns());
    let adv1=clock.advance_ns(250);
    let adv2=clock.advance_ms(2);
    print("clock-advance",adv1.unwrap(),adv2.unwrap(),
          clock.now_ms());
    let back1=clock.advance_ns(-1);
    let back2=clock.advance_ms(-5);
    let back3=clock.advance_seconds(-1.0);
    print("clock-backwards",back1.unwrap_err(),
          back2.unwrap_err(),back3.unwrap_err(),
          clock.now_ns());
    let set1=clock.set_ns(1002000250);
    let set2=clock.set_ns(5);
    let set3=clock.set_ms(2000);
    let set4=clock.set_ms(1999);
    print("clock-set",set1.unwrap(),set2.unwrap_err(),
          set3.unwrap(),set4.unwrap_err());
    let slept1=clock.sleep_seconds(1.5);
    let slept2=clock.sleep_ns(500000000);
    print("clock-sleep",slept1.unwrap(),slept2.unwrap(),
          clock.now_seconds()==4.0,
          clock.elapsed_ns(start));
    let edge=FakeClock.starting_at(9223372036854775797);
    let over1=edge.advance_ns(11);
    let edge_now=edge.now_ns();
    let over2=edge.advance_ns(10);
    let over3=edge.advance_ns(1);
    let over4=edge.advance_ms(9223372036854775807);
    print("clock-overflow",over1.unwrap_err(),edge_now,
          over2.unwrap(),over3.unwrap_err(),
          over4.unwrap_err());
}

function fake_network():void {
    let net=FakeNetwork();
    let last0=net.last_request();
    let at0=net.request_at(0);
    let at_neg=net.request_at(-1);
    print("net-fresh",net.route_count(),net.pending(),
          net.request_count(),last0.unwrap_err(),
          at0.unwrap_err(),at_neg.unwrap_err());
    let refused=net.send_text("GET /x");
    let last_r=net.last_request();
    let last=last_r.take();
    print("net-refused",refused.unwrap_err(),
          net.request_count(),last.to_string());
    net.register_text("GET /hello","hello-body");
    net.register_text("GET /","root");
    let hello_r=net.send_text("GET /hello/world");
    let hello=hello_r.take();
    let root_r=net.send_text("GET /other");
    let root=root_r.take();
    let post=net.send_text("POST /hello");
    print("net-routes",net.route_count(),
          hello.to_string(),root.to_string(),
          post.unwrap_err());
    net.register_text("GET /","root2");
    let root2_r=net.send_text("GET /other");
    let root2=root2_r.take();
    print("net-replace",net.route_count(),
          root2.to_string());
    net.queue_text("first");
    net.queue_text("second");
    let queued_count=net.pending();
    let first_r=net.send_text("GET /hello");
    let first=first_r.take();
    print("net-queue",queued_count,first.to_string(),
          net.pending());
    net.fail_next(503);
    let failed=net.send_text("GET /hello");
    let pending_after_fail=net.pending();
    let second_r=net.send_text("GET /hello");
    let second=second_r.take();
    print("net-fail-next",failed.unwrap_err(),
          pending_after_fail,second.to_string(),
          net.pending());
    net.set_handler(closure (request:String):String {
        let out=String.from("echo:");
        out.append_owned(move request);
        return move out;
    });
    let echo1_r=net.send_text("ping");
    let echo1=echo1_r.take();
    let echo2_r=net.send_text("GET /hello");
    let echo2=echo2_r.take();
    print("net-handler",echo1.to_string(),
          echo2.to_string());
    net.queue_text("queued");
    let queued_r=net.send_text("x");
    let queued=queued_r.take();
    net.clear_handler();
    let routed_r=net.send_text("GET /hello");
    let routed=routed_r.take();
    print("net-priority",queued.to_string(),
          routed.to_string());
    net.fail_next(0);
    let default_fail=net.send_text("GET /hello");
    let again_r=net.send_text("GET /hello");
    let again=again_r.take();
    print("net-fail-default",default_fail.unwrap_err(),
          again.to_string());
    let empty=net.send_text("");
    print("net-empty",empty.unwrap_err(),
          net.request_count());
    let first_req_r=net.request_at(0);
    let first_req=first_req_r.take();
    let empty_req_r=net.request_at(14);
    let empty_req=empty_req_r.take();
    let out_of_range=net.request_at(15);
    print("net-recorded",first_req.to_string(),
          empty_req.length(),out_of_range.unwrap_err());
    net.clear_requests();
    let cleared_last=net.last_request();
    let cleared_count=net.request_count();
    let after_r=net.send_text("GET /hello");
    let after=after_r.take();
    print("net-clear",cleared_count,
          cleared_last.unwrap_err(),after.to_string(),
          net.request_count());
    net.reset();
    let reset_routes=net.route_count();
    let reset_pending=net.pending();
    let reset_requests=net.request_count();
    let reset_send=net.send_text("GET /hello");
    print("net-reset",reset_routes,reset_pending,
          reset_requests,reset_send.unwrap_err());
}

function integration():void {
    let net=FakeNetwork();
    net.register_text("GET /data","payload");
    let fs=MemFs();
    let clock=FakeClock();
    let response_r=net.send_text("GET /data");
    let response=response_r.take();
    let stored=fs.write("data.txt",move response);
    assert(stored.is_ok());
    let ticked=clock.advance_ms(250);
    assert(ticked.is_ok());
    let cached_r=fs.read("data.txt");
    let cached=cached_r.take();
    print("integration",cached.to_string(),
          clock.now_ms(),net.request_count());
}

memfs();
fake_clock();
fake_network();
integration();
'''

EXPECTED = """\
fs-empty 0 true 0 false
fs-missing 2 2 2 2
fs-invalid 22 22 22 false false
fs-write 5 6 2 11
fs-overwrite 2 hi hello 2 8
fs-append 1 hi! 3 3 12
fs-exact 3 4 true true
fs-list a.txt
fs-list dir/b.txt
fs-list c.txt
fs-list ./a.txt
fs-prefix 1 dir/b.txt 0
fs-rename 0 false new
fs-rename-over 0 new 3
fs-rename-err 0 2 22
fs-remove 0 2 2 false
fs-capacity 2 28 3 22
fs-capacity-off 0 1 3
fs-clone 7 cap changed 3
fs-binary 3 3 65 0 66
fs-clear 0 true 2 2 ok
clock-fresh 0 0 0 true
clock-start 1000000000 1000000000
clock-advance 1000000250 1002000250 1002
clock-backwards 22 22 22 1002000250
clock-set 1002000250 22 2000000000 22
clock-sleep 3500000000 4000000000 true 3000000000
clock-overflow 22 9223372036854775797 9223372036854775807 22 22
net-fresh 0 0 0 2 22 22
net-refused 111 1 GET /x
net-routes 2 hello-body root 111
net-replace 2 root2
net-queue 2 first 1
net-fail-next 503 1 second 0
net-handler echo:ping echo:GET /hello
net-priority queued hello-body
net-fail-default 111 hello-body
net-empty 22 15
net-recorded GET /x 0 22
net-clear 0 2 hello-body 1
net-reset 0 0 0 111
integration payload 250 1
"""

REJECT = """
import "std/testing_fakes.nx";
let fs=MemFs();
fs.write_text("a.txt","b");
"""


def build(src_text, src_name, exe):
    src = ROOT / src_name
    src.write_text(src_text)
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    try:
        return subprocess.run(
            [FRONTEND, "build", str(src), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=300, cwd=ROOT,
            env=env)
    finally:
        src.unlink(missing_ok=True)


def main():
    module = ROOT / "std" / "testing_fakes.nx"
    lines = len(module.read_text().splitlines())
    check("module under 600 lines", lines < 600, f"{lines} lines")
    catalog = (ROOT / "PROFILE_CATALOG.md").read_text()
    check("catalog lists module",
          "`std/testing_fakes.nx`" in catalog)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe = tmp / "fakesapp"
        r = build(APP, ".testing-fakes-item11.nx", exe)
        check("fakes build", r.returncode == 0,
              (r.stdout + r.stderr)[:1500])
        if r.returncode == 0:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=60, cwd=ROOT)
            check("fakes rc", q.returncode == 0, q.stderr[-500:])
            check("fakes heap", "0 live blocks" in q.stderr,
                  q.stderr[-300:])
            check("fakes exact stdout", q.stdout == EXPECTED,
                  f"got:\n{q.stdout}\nwant:\n{EXPECTED}")
        reject_exe = tmp / "rejectapp"
        r = build(REJECT, ".testing-fakes-item11-reject.nx",
                  reject_exe)
        check("must-use Result enforced",
              r.returncode != 0
              and "Result must be used" in (r.stdout + r.stderr),
              f"rc={r.returncode} "
              f"out={(r.stdout + r.stderr)[:300]!r}")
    if failures:
        print(f"{checks - len(failures)}/{checks} "
              "testing_fakes checks passed")
        for failure in failures:
            print("FAIL", failure)
        return 1
    print(checks, "testing_fakes checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
