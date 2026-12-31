#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Durable job queue regression fixtures (0.114 jobs tranche).

Root cause pinned here: with wal_autocheckpoint at its default
(1000 pages), multi-connection WAL writers on this class of disk
repeatedly attempt checkpoints whose restart is blocked by the
other connections; every commit then copies pages and fsyncs,
enqueue throughput collapses and p99 backlogs into hundreds of
ms. The queue therefore owns checkpointing explicitly
(autocheckpoint=0 + periodic wal_checkpoint(RESTART) +
journal_size_limit), claims/completes in batches (one write
transaction per batch, not per job), and uses a partial index
over queued rows only. Durability is not weakened: enqueue
acknowledges only after its INSERT commits; synchronous=NORMAL
by default (process-crash safe, OS-crash may lose the last
transactions, same as the bench contract) and FULL in durable
mode. Batch claiming widens the crash window to one batch of
'running' rows, so expired leases are reclaimable.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(name)
        print(f"FAIL {name}: {detail}")


UNIT = r'''
import "std:web/jobs";
import "std:nx/sqlite3";

function expect(cond:bool,label:string):void {
    if cond {print("ok ",label);}
    else {print("BAD ",label);}
}

let path=arg(1);
let opened=web_jobs_open(path,false);
expect(opened.is_ok(),"open");
let queue=opened.take();
// Checkpoint ownership + durability mode are explicit.
let ac=queue.config_value("wal_autocheckpoint");
expect(ac.is_ok() && ac.unwrap()==0,"autocheckpoint-off");
let sync=queue.config_value("synchronous");
expect(sync.is_ok() && sync.unwrap()==1,"synchronous-normal");
let jsl=queue.config_value("journal_size_limit");
expect(jsl.is_ok() && jsl.unwrap()==8388608,"journal-size-limit");

// Enqueue 100, claim in batches of 32: 32/32/32/4, disjoint.
let first_id:long long=0;
for i in range(0,100) {
    let id_r=queue.enqueue(pyi_i64_text(i));
    if i==0 {first_id=id_r.unwrap();}
}
let seen=Vector<long long>();
let batches=Vector<long long>();
let now:long long=1000000;
while true {
    let claimed_r=queue.claim_batch(32,now);
    expect(claimed_r.is_ok(),"claim-ok");
    let claimed=claimed_r.take();
    if claimed.length()==0 {break;}
    batches.push(claimed.length());
    while claimed.length()>0 {
        let job=claimed.remove(0);
        seen.push(job.id);
        job.result.append_owned(pyi_i64_text(job.id*2));
        let done=queue.complete(job.id,job.result.clone());
        expect(done.is_ok(),"complete-ok");
    }
}
expect(batches.length()==4,"batch-count");
expect(batches.at(0)==32 && batches.at(3)==4,"batch-sizes");
expect(seen.length()==100,"claimed-all");
let dup=false;
for i in range(0,seen.length()) {
    for j in range(i+1,seen.length()) {
        if seen.at(i)==seen.at(j) {dup=true;}
    }
}
expect(!dup,"no-double-claim");
let got_r=queue.get(first_id);
expect(got_r.is_ok(),"get-ok");
let got_opt=got_r.take();
expect(got_opt.is_some(),"get-some");
let got=got_opt.take();
expect(got.status.equals_text("done"),"get-done");
let expect_result=pyi_i64_text(first_id*2);
expect(got.result.equals_text(expect_result.to_string()),
       "get-result");
let missing_r=queue.get(999999);
let missing=missing_r.take();
expect(missing.is_none(),"get-missing-none");
let done_count=queue.count_status("done");
expect(done_count.is_ok() && done_count.unwrap()==100,
       "count-done");

// Lease reclaim: claim, let the lease expire, reclaim, re-claim.
let lease_id_r=queue.enqueue(String.from("lease"));
let lease_id=lease_id_r.unwrap();
let claimed_r=queue.claim_batch(8,now);
let claimed=claimed_r.take();
expect(claimed.length()==1,"lease-claim-one");
let early=queue.reclaim_expired(now+1000,60000);
expect(early.is_ok() && early.unwrap()==0,"lease-not-expired");
let late=queue.reclaim_expired(now+120000,60000);
expect(late.is_ok() && late.unwrap()==1,"lease-reclaimed");
let reclaimed_r=queue.claim_batch(8,now+120000);
let reclaimed=reclaimed_r.take();
expect(reclaimed.length()==1,"lease-reclaim-claim");
let rejob=reclaimed.remove(0);
expect(rejob.id==lease_id,"lease-same-job");
let rq=queue.requeue(lease_id);
expect(rq.is_ok(),"requeue-ok");
let queued_count=queue.count_status("queued");
expect(queued_count.is_ok() && queued_count.unwrap()==1,
       "count-queued-after-requeue");

// Two queues on one DB claim disjoint batches.
let opened2=web_jobs_open(path,false);
let queue2=opened2.take();
for i in range(0,64) {
    let _id_r=queue.enqueue(String.from("x"));
}
let a_r=queue.claim_batch(32,now);
let b_r=queue2.claim_batch(32,now);
let a=a_r.take();
let b=b_r.take();
expect(a.length()==32 && b.length()==32,"two-queue-batches");
let a_ids=Vector<long long>();
let b_ids=Vector<long long>();
let a_keep=Vector<WebJob>();
let b_keep=Vector<WebJob>();
while a.length()>0 {
    let job=a.remove(0);
    a_ids.push(job.id);
    a_keep.push(move job);
}
while b.length()>0 {
    let job=b.remove(0);
    b_ids.push(job.id);
    b_keep.push(move job);
}
let overlap=false;
for i in range(0,a_ids.length()) {
    for j in range(0,b_ids.length()) {
        if a_ids.at(i)==b_ids.at(j) {overlap=true;}
    }
}
expect(!overlap,"two-queue-disjoint");
// Complete a whole batch in one transaction.
while a_keep.length()>0 {
    let job=a_keep.remove(0);
    job.result.append("r");
    b_keep.push(move job);
}
let completed=queue.complete_batch(move b_keep);
expect(completed.is_ok() && completed.unwrap()==64,
       "complete-batch-count");

// Busy timeout is honoured with short naps: a held write lock
// makes enqueue fail with SQLITE_BUSY after the budget, and
// succeed once the lock is released.
let raw_r=sqlite_connect(path);
let raw=raw_r.take();
let begun=raw.execute_dml("BEGIN IMMEDIATE",
                          Vector<PySqlValue>());
expect(begun.is_ok(),"raw-begin");
let set_busy=queue.set_busy_timeout(300);
expect(set_busy.is_ok(),"set-busy-timeout");
let blocked=queue.enqueue(String.from("blocked"));
expect(blocked.is_err() && blocked.unwrap_err()==5,
       "busy-err-5");
let committed=raw.execute_dml("COMMIT",Vector<PySqlValue>());
expect(committed.is_ok(),"raw-commit");
raw.close();
let unblocked=queue.enqueue(String.from("blocked"));
expect(unblocked.is_ok(),"busy-released-ok");
let restore_busy=queue.set_busy_timeout(5000);
expect(restore_busy.is_ok(),"restore-busy-timeout");

// Checkpoint restart succeeds and bounds the WAL.
let ck=queue.checkpoint();
expect(ck.is_ok() && ck.unwrap()==0,"checkpoint-not-busy");
queue.close();
queue2.close();

// Durable mode: synchronous=FULL (2).
let durable_r=web_jobs_open(path,true);
let durable=durable_r.take();
let dsync=durable.config_value("synchronous");
expect(dsync.is_ok() && dsync.unwrap()==2,"synchronous-full");
let did=durable.enqueue(String.from("durable"));
expect(did.is_ok(),"durable-enqueue");
durable.close();
print("UNIT-DONE");
'''

BACKLOG = r'''
import "std:web/jobs";
// Backlog/p99 regression shape: interleaved enqueue + batch
// claim/complete across two connections (the bench pattern).
// Prints elapsed ms and worst single enqueue ms; the Python
// side bounds both generously (root-cause regression was
// >10x slower with checkpoint starvation).
let path=arg(1);
let opened=web_jobs_open(path,false);
let queue=opened.take();
let opened2=web_jobs_open(path,false);
let worker=opened2.take();
let start=time_time_ns();
let worst:long long=0;
let done_total:long long=0;
let now:long long=2000000;
for round in range(0,40) {
    for i in range(0,50) {
        let t0=time_time_ns();
        let _id_r=queue.enqueue(String.from("1000"));
        let dt=(time_time_ns()-t0)/1000000;
        if dt>worst {worst=dt;}
    }
    while true {
        let claimed_r=worker.claim_batch(32,now);
        let claimed=claimed_r.take();
        if claimed.length()==0 {break;}
        let batch=Vector<WebJob>();
        while claimed.length()>0 {
            let job=claimed.remove(0);
            job.result.append("500500");
            batch.push(move job);
        }
        let completed=worker.complete_batch(move batch);
        done_total=done_total+completed.unwrap();
    }
    let _ck=worker.checkpoint();
}
let elapsed=(time_time_ns()-start)/1000000;
print("elapsed_ms=",elapsed);
print("worst_enqueue_ms=",worst);
print("done=",done_total);
queue.close();
worker.close();
'''


def build(tmp, name, src):
    p = ROOT / f".webjobs-{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [FRONTEND, "build", str(p), "-O2", "--strict-threads",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=300, cwd=ROOT)
    p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    return exe if r.returncode == 0 else None


def main():
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        tmp = Path(td)
        unit = build(tmp, "jobs_unit", UNIT)
        if unit:
            db = tmp / "unit.db"
            r = subprocess.run([str(unit), str(db)],
                               capture_output=True, text=True,
                               timeout=120, cwd=ROOT)
            check("unit rc", r.returncode == 0,
                  (r.stdout + r.stderr)[:800])
            check("unit done", "UNIT-DONE" in r.stdout, r.stdout)
            check("unit no BAD", "BAD" not in r.stdout, r.stdout)
            ok_lines = [ln for ln in r.stdout.splitlines()
                        if ln.startswith("ok ")]
            check("unit ok count", len(ok_lines) >= 130,
                  f"{len(ok_lines)} ok lines")
            # Schema: partial queued index, WAL journal mode.
            conn = sqlite3.connect(str(db))
            idx = conn.execute(
                "SELECT name, sql FROM sqlite_master "
                "WHERE type='index' AND tbl_name='web_jobs'"
            ).fetchall()
            check("partial index",
                  any("WHERE" in (sql or "") and "queued" in sql
                      for _, sql in idx), str(idx))
            mode = conn.execute("PRAGMA journal_mode").fetchone()
            check("journal wal", mode and mode[0] == "wal",
                  str(mode))
            conn.close()
        backlog = build(tmp, "jobs_backlog", BACKLOG)
        if backlog:
            db = tmp / "backlog.db"
            t0 = time.time()
            r = subprocess.run([str(backlog), str(db)],
                               capture_output=True, text=True,
                               timeout=180, cwd=ROOT)
            wall = time.time() - t0
            check("backlog rc", r.returncode == 0,
                  (r.stdout + r.stderr)[:800])
            vals = {}
            for ln in r.stdout.splitlines():
                if "=" in ln:
                    k, v = ln.split("=", 1)
                    vals[k.strip()] = int(v.strip())
            check("backlog done", vals.get("done") == 2000,
                  str(vals))
            # Generous bounds: fixed path is ~1s on the shared
            # box; checkpoint-starved path was >10x that.
            check("backlog elapsed", vals.get("elapsed_ms", 10**9)
                  < 30000, str(vals))
            check("backlog worst enqueue",
                  vals.get("worst_enqueue_ms", 10**9) < 5000,
                  str(vals))
            wal = Path(str(db) + "-wal")
            wal_size = wal.stat().st_size if wal.exists() else 0
            check("wal bounded", wal_size <= 16 * 1024 * 1024,
                  f"wal {wal_size} wall {wall:.1f}s")
    print(f"web_jobs: {checks} checks, {len(failures)} failures")
    if failures:
        print("FAILURES:", failures)
        sys.exit(1)


if __name__ == "__main__":
    main()
