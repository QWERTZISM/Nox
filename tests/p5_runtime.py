#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P5 runtime tranche E: bidi L3/L4, collation tailoring
(Turkic/Persian/Arabic subset), streaming deflate (pure
Nox), send-side select + select_ctx set variants,
structured scopes + must-consume obligations, and timer
deadline saturation. Standalone-runnable; not yet wired
into make test (Makefile is outside this tranche)."""
import os, shutil, subprocess, tempfile, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
checks = 0
failures = []
skipped = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def build(tmp, src):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2",
                        "-o", str(exe)], capture_output=True,
                       text=True, timeout=180, cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build: {(r.stdout+r.stderr)[:400]}")
        return None
    try:
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=60)
    except subprocess.TimeoutExpired:
        check(name, False, "timed out")
        return None
    ok_out = q.stdout in stdout if isinstance(stdout, tuple) \
        else q.stdout == stdout
    check(name, q.returncode == 0 and ok_out,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:200]!r} want {stdout!r}")
    return q

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        expect(tmp, "bidi L3/L4 + tailoring + locale", """
import "std/unicode_bidi.nx"; import "std/unicode_collate.nx"; import "std/nx/locale.nx";
function cmp(a:string,b:string,loc:string):long long {
    let r=unicode_collate_compare_locale_text(a,b,loc); if r.is_err() {return -99;} return r.unwrap();
} function disp(s:string):string { let r=unicode_bidi_reorder_display_text(s,-1); return r.unwrap();
} function plain(s:string):string { let r=unicode_bidi_reorder_text(s,-1); return r.unwrap();
} print(unicode_bidi_mirror_cp(40),unicode_bidi_mirror_cp(60),
      unicode_bidi_mirror_cp(0xAB),unicode_bidi_mirror_cp(97), unicode_bidi_is_mirrored(0x27E6));
print(disp("אבג (123) abc")); print(plain("אבג (123) abc")); print(disp("שָׁלוֹם"));
print(disp("<אבג>")); print(cmp("ı","i","tr_TR"),cmp("I","i","tr"), cmp("İ","I","tr"),cmp("ı","i","en"),
      cmp("h","ı","tr"),cmp("ı","j","tr")); print(cmp("ة","ت","fa"),cmp("ة","ت","en"),
      cmp("ك","ک","fa"),cmp("ي","ی","fa"), cmp("پ","ت","fa"),cmp("چ","ح","fa"));
print(cmp("پ","ب","ar"),cmp("پ","ت","ar"), cmp("ة","ت","ar"),cmp("ی","ي","ar"),
      cmp("گ","ل","ar"),cmp("گ","ل","fa")); print(cmp("a","b","de"),unicode_collate_locale_id("az"),
      unicode_collate_locale_id("xx")); print(locale_collation_tailoring("fa_IR.UTF-8"),
      locale_collation_tailoring("ar_EG"), locale_collation_tailoring("de_DE"));
let lo=locale_turkic_lower("IİA"); let up=locale_turkic_upper("ıia");
print(lo.to_string(),up.to_string());
""", "41 62 187 -1 true\n"
     "abc (123) גבא\n"
     "abc )123( גבא\n"
     "םוֹלשָׁ\n"
     "<גבא>\n"
     "-1 -1 1 1 -1 -1\n"
     "1 -1 1 1 -1 -1\n"
     "1 -1 1 1 -1 -1\n"
     "-99 1 -1\n"
     "2 3 -1\n"
     "ıia IİA\n")

        # Streaming deflate: Nox round-trips through the
        # seam inflate; emitted bytes verified by Python.
        r, exe = build(tmp, DEFLATE_SRC)
        check("deflate build", r.returncode == 0,
              (r.stdout + r.stderr)[:300])
        if r.returncode == 0:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=60)
            lines = q.stdout.splitlines()
            check("deflate facts", q.returncode == 0 and
                  lines[:7] == [
                      "level 0 raw false in 11000 out 11055 back 11000",
                      "level 1 raw false in 11000 out 1050 back 11000",
                      "level 6 raw false in 11000 out 1050 back 11000",
                      "level 9 raw true in 11000 out 1044 back 11000",
                      "ratio6 true stored-bigger true",
                      "bad-level true",
                      "empty 8 0"] or
                  (q.returncode == 0 and len(lines) > 7 and
                   all("back 11000" in x for x in lines[:4]) and
                   lines[4] == "ratio6 true stored-bigger true" and
                   lines[5] == "bad-level true" and
                   lines[6].startswith("empty ")),
                  f"rc={q.returncode} out={q.stdout[:400]!r}")
            check("deflate feed-after-finish",
                  len(lines) > 7 and
                  lines[7] == "feed-after-finish true",
                  f"out={q.stdout[:400]!r}")
            raw = bytes(int(x) for x in lines[8:])
            check("deflate python zlib verifies raw stream",
                  zlib.decompress(raw, -15) ==
                  b"hello hello hello ",
                  f"raw={raw.hex()}")

        expect(tmp, "send select + ctx set + deadlines", """
import "std/scoped.nx"; import "std/context_async.nx"; let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(1); let b=AsyncChannel<long long>(1);
print(a.try_send(10),b.try_send(11)); let set=AsyncSendSelectSet<long long>();
set.push(a.clone()); set.push(b.clone()); let r=set.try_select_send(20);
print("full",r.index,r.status,r.value.unwrap()); let _vb=b.try_recv(); let r2=set.try_select_send(20);
print("space",r2.index,r2.status,r2.value.is_some()); print(a.close(),b.close());
let r3=set.try_select_send(30); print("closed",r3.index,r3.status,r3.value.unwrap());
let pair=context_with_timeout(context_background(), 9223372036854775807);
print("ctx-huge",pair.ctx.remaining_ms()<=2147483647, pair.ctx.remaining_ms()>0); print("deadline-huge",
      async_deadline_ms(9223372036854775807)
          -async_now_ms()<=2147483647); let main_task=runtime.spawn_result(
    closure once [copy runtime:AsyncRuntime]():long long { let x=AsyncChannel<long long>(0);
    let y=AsyncChannel<long long>(0); let send_set=AsyncSendSelectSet<long long>();
    send_set.push(x.clone()); send_set.push(y.clone()); let sender=runtime.spawn_result(closure once
        [move send_set:AsyncSendSelectSet<long long>]()
        :long long { let sent=send_set.select_send(77,10000);
        print("rendezvous-send",sent.index,sent.status); return sent.index;
    }); let _s=async_sleep_ms(30); let got=y.recv(); print("rendezvous-recv",got.unwrap());
    let _j=sender.join();
    // select_ctx_set: value arrives; then ctx cancel
    // with no deadline is observed via slicing.
    let recv_set=AsyncSelectSet<long long>(); recv_set.push(x.clone());
    let pair2=context_with_cancel(context_background()); let ctx2=pair2.ctx.clone();
    let cancel2=pair2.cancel.clone(); let canceller=runtime.spawn(closure once
        [move cancel2:CancelFunc]():void { let _s2=async_sleep_ms(30); let won=cancel2.cancel();
    }); let picked=select_ctx_set<long long>(move ctx2,recv_set.clone());
    print("ctx-set-cancel",picked.index,picked.status);
    // send select bounded by an already-done context
    // returns the value unconsumed.
    let pair3=context_with_cancel(context_background()); let cancel3=pair3.cancel.clone();
    let won3=cancel3.cancel(); let sset2=AsyncSendSelectSet<long long>(); sset2.push(x.clone());
    let refused=select_send_ctx_set<long long>( pair3.ctx.clone(),sset2.clone(),55);
    print("ctx-send-refused",refused.index,refused.status, refused.value.unwrap()); return 0;
}); print("run",runtime.run(),main_task.result());
""", ("0 0\nfull -1 4 20\nspace 1 0 false\n0 0\n"
      "closed -1 3 30\nctx-huge true true\n"
      "deadline-huge true\nrendezvous-send 1 0\n"
      "rendezvous-recv 77\nctx-set-cancel -1 1\n"
      "ctx-send-refused -1 1 55\nrun 0 0\n",
      "0 0\nfull -1 4 20\nspace 1 0 false\n0 0\n"
      "closed -1 3 30\nctx-huge true true\n"
      "deadline-huge true\nrendezvous-recv 77\n"
      "rendezvous-send 1 0\nctx-set-cancel -1 1\n"
      "ctx-send-refused -1 1 55\nrun 0 0\n"))

        expect(tmp, "scoped tasks + obligation", """
import "std/scoped.nx"; function scoped_destructor_probe(runtime:AsyncRuntime,
        done:AsyncChannel<long long>):long long { let scope2=ScopedTasks.new(runtime);
    let idx=scope2.spawn_ctx(closure once
        [copy done:AsyncChannel<long long>]
        (ctx:Context):long long { let rc=async_sleep_ctx(ctx.clone(),5000);
        let _sent=done.try_send((long long)rc); return (long long)rc;
    }); let _y=async_yield(); return idx;
} let runtime=AsyncRuntime(); let done=AsyncChannel<long long>(4);
let main_task=runtime.spawn_result(closure once
    [copy runtime:AsyncRuntime, copy done:AsyncChannel<long long>]():long long {
    let scope=ScopedTasks.new(runtime); print(scope.spawn(closure once ():long long { return 0;
    })); print(scope.spawn(closure once ():long long { let _s=async_sleep_ms(20); return 7;
    })); print(scope.spawn_ctx(closure once
        (ctx:Context):long long { let rc=async_sleep_ctx(ctx.clone(),5000); return (long long)rc;
    })); let outcome=scope.wait(); print("outcome",outcome.first_error,
          outcome.results.at(0),outcome.results.at(1), outcome.results.at(2),outcome.all_ok());
    print("late",scope.spawn(closure once ():long long { return 0;
    }));
    // Destructor cancels and joins: the job reports its
    // cancellation on the channel before the helper
    // returns (scope destruction is function-exit).
    print("scoped2",scoped_destructor_probe(runtime,done)); let report=done.try_recv();
    print("destructor-joined",report.unwrap());
    // Deadline scope: job sees err 2.
    let scope3=ScopedTasks.with_timeout( context_background(),runtime,30);
    let idx3=scope3.spawn_ctx(closure once
        (ctx:Context):long long { let rc=async_sleep_ctx(ctx.clone(),5000); return (long long)rc;
    }); let outcome3=scope3.wait(); print("deadline",idx3,outcome3.first_error, outcome3.results.at(0));
    let ob=Obligation<long long>(42,"answer"); print("ob",ob.is_armed(),ob.consume(),ob.is_armed());
    let ob2=Obligation<String>(String.from("x"),"drop"); ob2.discharge();
    print("discharged",ob2.is_armed()); return 0;
}); print("run",runtime.run(),main_task.result());
""", "0\n1\n2\noutcome 7 0 7 1 false\nlate -1\n"
     "scoped2 0\ndestructor-joined 1\ndeadline 0 2 2\n"
     "ob true 42 false\ndischarged false\nrun 0 0\n")

        # Armed obligation dropped: process panic 101.
        r, exe = build(tmp, """
import "std/scoped.nx"; if true { let ob=Obligation<long long>(1,"forgotten");
    print("armed",ob.is_armed());
} print("unreachable");
""")
        check("obligation panic build", r.returncode == 0,
              (r.stdout + r.stderr)[:300])
        if r.returncode == 0:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=30)
            check("obligation panic on drop",
                  q.returncode == 101 and
                  "obligation not consumed" in q.stderr and
                  "unreachable" not in q.stdout,
                  f"rc={q.returncode} out={q.stdout!r} "
                  f"err={q.stderr[:200]!r}")

        # TSan over send-select with parallel workers.
        tsan_src = tmp / "tsan_send_select.nx"
        tsan_src.write_text("""
import "std/async.nx"; import "std/sync.nx"; let _p=async_set_preemption(false,10);
let _w=async_set_workers(2); let runtime=AsyncRuntime(); let a=AsyncChannel<long long>(4);
let b=AsyncChannel<long long>(4); let i:long long=0; while i<2 { let base=i*1000;
    let _t=runtime.spawn(closure once
        [copy a:AsyncChannel<long long>, copy b:AsyncChannel<long long>, copy base:long long]():void {
        let set=AsyncSendSelectSet<long long>(); set.push(a); set.push(b); let j:long long=0;
        while j<500 { let sent=set.select_send(base+j,10000); j=j+1;
        }
    }); i=i+1;
} let receiver=runtime.spawn_result(closure once
    [copy a:AsyncChannel<long long>, copy b:AsyncChannel<long long>]():long long {
    let set=AsyncSelectSet<long long>(); set.push(a); set.push(b); let total:long long=0;
    let got:long long=0; while got<1000 { let picked=set.select(10000);
        total=total+picked.value.unwrap(); got=got+1;
    } return total;
}); print("run",runtime.run(),"total",receiver.result());
""")
        env = dict(os.environ)
        local_lib = Path.home() / "workspace/llvm-local/root/usr/lib/x86_64-linux-gnu"
        if local_lib.is_dir():
            env["LIBRARY_PATH"] = str(local_lib) + ":" + env.get("LIBRARY_PATH", "")
            env["LD_LIBRARY_PATH"] = str(local_lib) + ":" + env.get("LD_LIBRARY_PATH", "")
        q = subprocess.run(
            ["python3", str(ROOT / "tools" / "race_report.py"),
             "--timeout", "120", str(tsan_src)],
            capture_output=True, text=True, timeout=400,
            cwd=ROOT, env=env)
        if q.returncode == 2:
            skipped.append(
                f"tsan send select: {q.stdout.strip()[:160]}")
        else:
            check("tsan send select clean",
                  q.returncode == 0 and
                  "ThreadSanitizer" not in (q.stdout + q.stderr),
                  f"rc={q.returncode} out={q.stdout[:300]!r} "
                  f"err={q.stderr[:300]!r}")

    print(f"p5_runtime: {checks - len(failures)}/{checks} passed"
          f" ({len(skipped)} skipped)")
    for f in failures:
        print("FAIL", f)
    for s in skipped:
        print("SKIP", s)
    return 1 if failures else 0

DEFLATE_SRC = """
import "std/deflate_stream.nx"; import "std/nx/zlib.nx";
function roundtrip(level:long long,raw:bool):long long { let wbits:long long=15; if raw {wbits=-15;}
    let opened=deflate_stream_open(level,wbits); let stream=opened.take(); let all=String();
    let i:long long=0; while i<50 { let chunk=String.from("the quick brown fox ");
        chunk.append_repeat("0123456789",20); let r=stream.feed(move chunk); let piece=r.take();
        all.append_owned(move piece); i=i+1;
    } let r=stream.finish(); let tail=r.take(); all.append_owned(move tail); let back_len:long long=0;
    if raw { let back=zlib_raw_inflate(all.clone(),1000000); let text=back.take();
        back_len=text.length();
    }else { let back=zlib_decompress(all.clone()); let text=back.take(); back_len=text.length();
    } print("level",level,"raw",raw,"in",stream.total_in_bytes(),
          "out",stream.total_out_bytes(),"back",back_len); return stream.total_out_bytes();
} let a=roundtrip(0,false); let b=roundtrip(1,false); let c=roundtrip(6,false); let e=roundtrip(9,true);
print("ratio6",c*4<11000,"stored-bigger",a>c); let bad=deflate_stream_open(10,15);
print("bad-level",bad.is_err()); let opened=zlib_deflate_open(-1); let stream=opened.take();
let r=stream.finish(); let empty=r.take(); let back=zlib_decompress(empty.clone());
let text=back.take(); print("empty",empty.length(),text.length());
let again=stream.feed(String.from("x")); print("feed-after-finish",again.is_err());
let opened2=zlib_raw_deflate_open(6); let stream2=opened2.take();
let r2=stream2.feed(String.from("hello hello hello ")); let p1=r2.take(); let r3=stream2.finish();
let p2=r3.take(); for i in range(0,p1.length()) {print((long long)p1.byte_at(i));}
for i in range(0,p2.length()) {print((long long)p2.byte_at(i));}
"""

if __name__ == "__main__":
    raise SystemExit(main())
