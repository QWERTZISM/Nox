#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 29: closure of the 4 needs-validation findings
from item 28 tranche G (security-audit-out/findings.json).

- static-symlink-policy: CONFIRMED (file and directory
  symlinks inside the static root served files outside
  it). Fixed by canonical containment in serve_static;
  links staying inside the root still work, loops 403.
- jwt-caller-duties: CONFIRMED (timed verify accepted a
  token with no exp and a foreign aud). Fixed: timed
  verify requires numeric exp (err 7); new
  jwt_verify_hs256_strict requires exp + exact iss/aud;
  jwt_verify_hs256 remains the documented signature-only
  primitive.
- checkpoint-same-stack: post-migration jump rejection
  runtime-tested here (migrated tasks get -22, same-thread
  tasks jump with 7, never a crash, depth returns to 0).
  Same-stack cleanup-skip remains the documented setjmp
  contract (class-c remainder, not claimed closed).
- ci-action-pinning: every workflow action is SHA-pinned
  (tag kept as comment), the LLVM apt repo is https and
  its signing key is fingerprint-checked. Workflows have
  still never run publicly; publish destination and the
  security channel remain owner decisions (N60).

Local only; nothing published. Sources are written at the
tree root (std imports resolve relative to the entry
file) and removed afterwards.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = str(ROOT / "nxc-self")
checks = 0
failures = []
areas = {}


def check(area, name, ok, detail=""):
    global checks
    checks += 1
    a = areas.setdefault(area, [0, 0])
    if ok:
        a[0] += 1
    else:
        a[1] += 1
        failures.append(f"{area}/{name}: {detail}")
        print(f"FAIL {area}/{name}: {detail}")


SRC = ROOT / "item29_security_tmp.nx"


def build_run(tmp, src, timeout=60):
    SRC.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run([SELF, "build", str(SRC), "-O2",
                        "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=240, cwd=ROOT)
    if r.returncode != 0:
        return r, None
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout)
    return r, q


def expect(tmp, area, name, src, stdout):
    r, q = build_run(tmp, src)
    if q is None:
        check(area, name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    check(area, name,
          q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:200]!r} want {stdout!r}")


def static(tmp):
    root = tmp / "root"
    outside = tmp / "outside"
    root.mkdir()
    outside.mkdir()
    (root / "hello.txt").write_text("hello-inside")
    (outside / "secret.txt").write_text("SECRET-OUTSIDE")
    (root / "escape.txt").symlink_to("../outside/secret.txt")
    (root / "inside-link.txt").symlink_to("hello.txt")
    (root / "subdir").symlink_to("../outside")
    (root / "loop1.txt").symlink_to("loop2.txt")
    (root / "loop2.txt").symlink_to("loop1.txt")
    src = f'''
import "std/web/server.nx";
let app=WebApp();
app.static_root.append("{root}");
let server=WebServer<WebApp>(move app,WebServerConfig());
let paths=Vector<string>();
paths.push("/static/hello.txt");
paths.push("/static/escape.txt");
paths.push("/static/subdir/secret.txt");
paths.push("/static/inside-link.txt");
paths.push("/static/loop1.txt");
for i in range(0,paths.length()) {{
    let ctx=WebContext(String.from("GET"),
        String.from(paths.at(i)),String(),PyHeaders(),
        String(),String());
    let out=server.serve_static(move ctx);
    print(out.status);
    print(out.response_body.to_string());
}}
'''
    expect(tmp, "static", "symlink-containment", src,
           "200\nhello-inside\n"
           "403\n{\"error\": \"forbidden\"}\n"
           "403\n{\"error\": \"forbidden\"}\n"
           "200\nhello-inside\n"
           "403\n{\"error\": \"forbidden\"}\n")


def jwt(tmp):
    src = '''
import "std/jwt.nx";
function claims(exp:long long,iss:string,aud:string)
        :PyJsonValue {
    let c=json_object();
    c.put(String.from("sub"),json_string(String.from("u1")));
    if exp>=0 {c.put(String.from("exp"),json_int(exp));}
    if len(iss)>0 {
        c.put(String.from("iss"),
              json_string(String.from(iss)));
    }
    if len(aud)>0 {
        c.put(String.from("aud"),
              json_string(String.from(aud)));
    }
    return move c;
}
function sign(c:PyJsonValue):String {
    let t=jwt_sign_hs256(move c,String.from(
        "test-key-0123456789abcdef0123456789"));
    return t.take();
}
let key="test-key-0123456789abcdef0123456789";
// No exp, foreign aud: timed verify must reject (7),
// signature-only primitive still accepts (documented).
let bare=sign(claims(-1,"","other-app"));
let v1=jwt_verify_hs256_at(bare.to_string(),
    String.from(key),2000000000,0);
print(v1.unwrap_err());
let v2=jwt_verify_hs256(bare.to_string(),
    String.from(key));
print(v2.is_ok());
// Strict: genuine string aud, array aud, wrong iss (8),
// wrong aud (9), missing iss (7), expired (4),
// policy cannot be disabled (22).
let good=sign(claims(2000000100,"issuer-a","app-a"));
let s1=jwt_verify_hs256_strict(good.to_string(),
    String.from(key),2000000000,0,"issuer-a","app-a");
print(s1.is_ok());
let arr_claims=claims(2000000100,"issuer-a","");
let auds=json_array();
auds.append(json_string(String.from("app-b")));
auds.append(json_string(String.from("app-a")));
arr_claims.put(String.from("aud"),move auds);
let arr_tok=sign(move arr_claims);
let s2=jwt_verify_hs256_strict(arr_tok.to_string(),
    String.from(key),2000000000,0,"issuer-a","app-a");
print(s2.is_ok());
let s3=jwt_verify_hs256_strict(good.to_string(),
    String.from(key),2000000000,0,"issuer-b","app-a");
print(s3.unwrap_err());
let s4=jwt_verify_hs256_strict(good.to_string(),
    String.from(key),2000000000,0,"issuer-a","app-b");
print(s4.unwrap_err());
let no_iss=sign(claims(2000000100,"","app-a"));
let s5=jwt_verify_hs256_strict(no_iss.to_string(),
    String.from(key),2000000000,0,"issuer-a","app-a");
print(s5.unwrap_err());
let old=sign(claims(1000,"issuer-a","app-a"));
let s6=jwt_verify_hs256_strict(old.to_string(),
    String.from(key),2000000000,0,"issuer-a","app-a");
print(s6.unwrap_err());
let s7=jwt_verify_hs256_strict(good.to_string(),
    String.from(key),-1,0,"issuer-a","app-a");
print(s7.unwrap_err());
let s8=jwt_verify_hs256_strict(good.to_string(),
    String.from(key),2000000000,0,"","app-a");
print(s8.unwrap_err());
'''
    expect(tmp, "jwt", "exp-required-and-strict", src,
           "7\ntrue\ntrue\ntrue\n8\n9\n7\n4\n22\n22\n")


def checkpoint(tmp):
    src = '''
import "std/async.nx";
import "std/cinterop.nx";
function body(code:int):int {
    let rc=async_sleep_ms(5);
    return checkpoint_jump(7);
}
print(async_set_workers(4));
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(256);
for i in range(0,100) {
    let t=runtime.spawn(closure once
            [copy ch:AsyncChannel<long long>]():void {
        let r=checkpoint(CheckpointBody(body));
        let s=ch.send((long long)r);
    });
}
print(runtime.run());
let jumped:long long=0;
let rejected:long long=0;
let other:long long=0;
for i in range(0,100) {
    let got=ch.recv();
    if got.is_ok() {
        let r=got.take();
        if r==7 {jumped=jumped+1;}
        if r==-22 {rejected=rejected+1;}
        if r!=7 && r!=-22 {other=other+1;}
    }
}
print(jumped);
print(rejected);
print(other);
print(checkpoint_depth());
'''
    # Migration is scheduler-dependent: the invariant
    # (jumped+rejected=100, other=0, depth=0, no crash)
    # must hold every run; at least one run in three must
    # actually exercise post-migration rejection (-22).
    saw_rejection = False
    invariant = True
    detail = ""
    for _ in range(3):
        r, q = build_run(tmp, src)
        if q is None or q.returncode != 0:
            invariant = False
            detail = (f"build/run failed rc="
                      f"{None if q is None else q.returncode} "
                      f"{(r.stdout + r.stderr)[:300]}")
            break
        lines = q.stdout.strip().splitlines()
        try:
            nums = [int(x) for x in lines]
        except ValueError:
            invariant = False
            detail = f"unparsable output {q.stdout!r}"
            break
        if len(nums) != 6 or nums[0] != 0 or nums[1] != 0 \
                or nums[2] + nums[3] != 100 \
                or nums[4] != 0 or nums[5] != 0:
            invariant = False
            detail = f"invariant broken: {nums}"
            break
        if nums[3] > 0:
            saw_rejection = True
            break
    check("checkpoint", "migration-invariant", invariant,
          detail)
    check("checkpoint", "post-migration-rejected",
          saw_rejection,
          "no migrated task observed in 3 runs")


def ci():
    workflows = sorted(
        (ROOT / ".github" / "workflows").glob("*.yml"))
    check("ci", "workflows-present", any(w.name == "selfhost.yml" for w in workflows),
          str(workflows))
    uses = []
    text_all = ""
    for wf in workflows:
        text = wf.read_text()
        text_all += text
        uses += re.findall(r"uses:\s*(\S+)", text)
    unpinned = [u for u in uses
                if not re.fullmatch(
                    r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", u)]
    check("ci", "actions-sha-pinned",
          len(uses) > 0 and not unpinned,
          f"uses={len(uses)} unpinned={unpinned}")
    check("ci", "apt-https-and-key-fingerprint",
          "deb http://" not in text_all
          and ("apt.llvm.org" not in text_all or
               "6084F3CF814B57C1CF12EFD515CF4D18AF4F7421" in text_all),
          "http apt repo or missing key fingerprint pin")


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        static(tmp)
        jwt(tmp)
        checkpoint(tmp)
    ci()
    if SRC.exists():
        SRC.unlink()
    for area in sorted(areas):
        ok, bad = areas[area]
        print(f"{area}: {ok} pass, {bad} fail")
    print(f"item29_security_closure: "
          f"{checks - len(failures)} pass, "
          f"{len(failures)} fail, 0 skip")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
