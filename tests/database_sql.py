#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Unified database/sql (0.93): Go-shaped pool/Tx/Stmt/
migrations over PostgreSQL, MySQL/MariaDB and SQLite.

Evidence label, exact: SQLite is always live (libsqlite3
seam). PostgreSQL runs live when initdb/pg_ctl are found
(system package or /usr/lib/postgresql/*/bin) and can be
started as the postgres/nobody user; MySQL/MariaDB runs
live when a mariadbd/mysqld is found (PATH, /usr/sbin, or
the user-local extraction at /tmp/mariadb-root from
apt-get download + dpkg -x, no install). When a server
cannot be obtained/started the check is SKIP with the
reason printed — never a fake-server claim. The wire
clients themselves keep their fake-server suites
(tests/web.py, tests/mysql.py).
"""
import glob
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def skip(name, why):
    skips.append(name)
    print(f"SKIP {name} ({why})")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def build_run(tmp, name, src):
    p = ROOT / f".dbsql-test-{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [FRONTEND, "build", str(p), "--audit-heap", "-O2",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=300, cwd=ROOT)
    p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    if r.returncode != 0:
        return None
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=120)
    check(f"{name} heap clean",
          "0 live blocks, 0 live bytes" in q.stderr,
          q.stderr[:300])
    return q


# One program shape for all three drivers; DDL differs.
def program(driver, dsn, bool_type, blob_type, id_type, score_type="DOUBLE"):
    return r'''
let db_r=sql_open("DRIVER","DSN");
let db=db_r.take();
let pong=db.ping();
print("ping",pong.is_ok(),db.driver_name_text());
db.set_max_open_conns(2);
db.set_max_idle_conns(2);
let drop=db.exec("DROP TABLE IF EXISTS nix_t",sql_args());
print("drop",drop.is_ok());
let made=db.exec("CREATE TABLE nix_t(id IDTYPE PRIMARY KEY, name VARCHAR(64), score SCORETYPE, flag BOOLTYPE, data BLOBTYPE, note VARCHAR(64))",sql_args());
print("create",made.is_ok());
let args=sql_args();
args.push(sql_int(1)); args.push(sql_text("ada"));
args.push(sql_double(2.5)); args.push(sql_bool(true));
let blob=String(); blob.append_byte(0); blob.append_byte(255);
args.push(sql_blob(move blob)); args.push(sql_null());
let ins=db.exec("INSERT INTO nix_t VALUES(?,?,?,?,?,?)",move args);
let ins_r=ins.take();
print("insert",ins_r.rows_affected);
let args2=sql_args();
args2.push(sql_int(2)); args2.push(sql_text("bob"));
args2.push(sql_double(3.5)); args2.push(sql_bool(false));
args2.push(sql_null()); args2.push(sql_text("hi"));
let ins2=db.exec("INSERT INTO nix_t VALUES(?,?,?,?,?,?)",move args2);
print("insert2",ins2.is_ok());
// Prepared statement, reused via clone.
let stmt_r=db.prepare("SELECT name,score,flag,note FROM nix_t WHERE id=?");
let stmt=stmt_r.take();
let q1=sql_args(); q1.push(sql_int(1));
let rows_r=db.query_prepared(stmt.clone(),move q1);
let rows=rows_r.take();
print("cols",rows.column_count(),rows.column_index("score"));
while rows.next() {
    let name=rows.scan_text(0); let name_t=name.take();
    let score=rows.scan_double(1);
    let flag=rows.scan_bool(2);
    let note=rows.scan_null_text(3);
    let bad=rows.scan_text(3);
    print("row",name_t.to_string(),score.unwrap(),
          flag.unwrap(),note.valid,bad.unwrap_err());
}
print("rows_err",rows.err());
rows.close();
let q2=sql_args(); q2.push(sql_int(2));
let row_r=db.query_row("SELECT name,note FROM nix_t WHERE id=?",move q2);
let row=row_r.take();
let rname=row.scan_text_name("name"); let rname_t=rname.take();
let rnote=row.scan_text(1); let rnote_t=rnote.take();
print("query_row",rname_t.to_string(),rnote_t.to_string());
let q3=sql_args(); q3.push(sql_int(99));
let missing=db.query_row("SELECT name FROM nix_t WHERE id=?",move q3);
print("no_rows",missing.unwrap_err());
// Blob round trip.
let q4=sql_args(); q4.push(sql_int(1));
let brow_r=db.query_row("SELECT data FROM nix_t WHERE id=?",move q4);
let brow=brow_r.take();
let bdata=brow.scan_blob(0); let bdata_t=bdata.take();
print("blob",bdata_t.length(),(long long)bdata_t.byte_at(1));
// Tx: rollback discards, commit keeps, savepoint partial.
let tx_r=db.begin();
let tx=tx_r.take();
let targs=sql_args();
targs.push(sql_int(3)); targs.push(sql_text("cy"));
targs.push(sql_double(1.5)); targs.push(sql_bool(true));
targs.push(sql_null()); targs.push(sql_null());
let tins=tx.exec("INSERT INTO nix_t VALUES(?,?,?,?,?,?)",move targs);
print("tx_insert",tins.is_ok());
let sp=tx.savepoint("s1");
let uargs=sql_args(); uargs.push(sql_text("changed"));
uargs.push(sql_int(3));
let upd=tx.exec("UPDATE nix_t SET name=? WHERE id=?",move uargs);
let back=tx.rollback_to("s1");
let rel=tx.release_savepoint("s1");
print("savepoint",sp.is_ok(),upd.is_ok(),back.is_ok(),rel.is_ok());
let rolled=db.rollback_tx(move tx);
print("rollback",rolled.is_ok());
let cnt_r=db.query_row("SELECT COUNT(*) FROM nix_t",sql_args());
let cnt=cnt_r.take();
let cnt_v=cnt.scan_int(0);
print("count_after_rollback",cnt_v.unwrap());
let tx2_r=db.begin();
let tx2=tx2_r.take();
let targs2=sql_args();
targs2.push(sql_int(3)); targs2.push(sql_text("cy"));
targs2.push(sql_double(1.5)); targs2.push(sql_bool(true));
targs2.push(sql_null()); targs2.push(sql_null());
let tins2=tx2.exec("INSERT INTO nix_t VALUES(?,?,?,?,?,?)",move targs2);
let committed=db.commit_tx(move tx2);
print("commit",tins2.is_ok(),committed.is_ok());
// Context: cancelled fails fast with 1004.
let pair=context_with_cancel(context_background());
let cancelled=pair.cancel.cancel();
let ctx_r=db.query_context(pair.ctx.clone(),
    "SELECT id FROM nix_t",sql_args());
print("ctx_cancelled",ctx_r.unwrap_err());
let live_ctx=context_with_timeout(context_background(),5000);
let ctx_ok=db.query_context(live_ctx.ctx.clone(),
    "SELECT id FROM nix_t ORDER BY id",sql_args());
let ctx_rows=ctx_ok.take();
print("ctx_query",ctx_rows.row_count());
// Arg count mismatch is 2010, unknown driver 2000.
let bad_args=db.query("SELECT id FROM nix_t WHERE id=?",sql_args());
print("arg_count",bad_args.unwrap_err());
let unknown=sql_open("oracle","x");
print("unknown_driver",unknown.unwrap_err());
// Migrations up/status/down/up.
let m1=make_migrations();
let status_r=db.migrate_status(move m1);
let status=status_r.take();
print("mig_status_before",status.length());
let m2=make_migrations();
let applied=db.migrate_up(move m2);
print("mig_up",applied.unwrap());
let m3=make_migrations();
let applied2=db.migrate_up(move m3);
print("mig_up_again",applied2.unwrap());
let version=db.migrate_version();
print("mig_version",version.unwrap());
let m4=make_migrations();
let down=db.migrate_down(move m4,1);
print("mig_down",down.unwrap());
let version2=db.migrate_version();
print("mig_version_after_down",version2.unwrap());
let m5=make_migrations();
let up_again=db.migrate_up(move m5);
print("mig_up_again2",up_again.unwrap());
// Pool stats + limits.
let stats=db.stats();
print("stats",stats.open,stats.in_use,stats.idle,
      stats.max_open,stats.wait_count,stats.open_errors);
db.set_conn_max_lifetime_ms(1);
let stats2=db.stats();
print("lifetime_closed",stats2.max_lifetime_closed>0,
      stats2.open);
db.set_conn_max_lifetime_ms(0);
let pong2=db.ping();
print("ping_after_reap",pong2.is_ok());
db.close();
let after=db.query("SELECT 1",sql_args());
print("after_close",after.unwrap_err());
'''.replace("DRIVER", driver).replace("DSN", dsn) \
   .replace("BOOLTYPE", bool_type) \
   .replace("BLOBTYPE", blob_type).replace("IDTYPE", id_type) \
   .replace("SCORETYPE", score_type)


# Helper injected into every program: clone a migration
# vector (values move; the test reuses its list).
HELPER = 'import "std/sql.nx";\n' + r'''
function make_migrations():Vector<SqlMigration> {
    let migrations=Vector<SqlMigration>();
    migrations.push(SqlMigration(1,"create_mig",
        "CREATE TABLE nix_mig(id BIGINT PRIMARY KEY)",
        "DROP TABLE nix_mig"));
    migrations.push(SqlMigration(2,"add_col",
        "ALTER TABLE nix_mig ADD COLUMN label VARCHAR(32)",
        "ALTER TABLE nix_mig DROP COLUMN label"));
    return move migrations;
}
'''


POOL_SRC = HELPER + r'''
let cfg_r=sql_parse_dsn("postgres",
    "postgres://u%40x:p%3Ass@db.local:5444/app?sslmode=require&connect_timeout_ms=1234");
let cfg=cfg_r.take();
print("dsn_pg",cfg.host.to_string(),cfg.port,
      cfg.user.to_string(),cfg.password.to_string(),
      cfg.database.to_string(),cfg.use_tls,
      cfg.connect_timeout_ms);
let cfg2_r=sql_parse_dsn("mysql",
    "mysql://root@127.0.0.1/shop?tls=true");
let cfg2=cfg2_r.take();
print("dsn_my",cfg2.port,cfg2.default_port(),cfg2.use_tls,
      cfg2.database.to_string());
let bad=sql_parse_dsn("postgres","postgres://127.0.0.1/db");
print("dsn_bad_user",bad.unwrap_err());
let db_r=sql_open("sqlite",":memory:");
let db=db_r.take();
db.set_max_open_conns(1);
db.set_max_idle_conns(1);
db.set_wait_timeout_ms(60);
let held_r=db.conn();
let held=held_r.take();
let blocked=db.query("SELECT 1",sql_args());
print("pool_wait_timeout",blocked.unwrap_err());
let stats=db.stats();
print("pool_stats",stats.open,stats.in_use,stats.idle,
      stats.wait_count,stats.wait_duration_ms>=50);
db.release_conn(move held);
let ok_r=db.query("SELECT 1",sql_args());
print("pool_after_release",ok_r.is_ok());
db.set_max_idle_conns(0);
let ok2=db.query("SELECT 1",sql_args());
let stats2=db.stats();
print("max_idle_zero",ok2.is_ok(),stats2.idle,
      stats2.max_idle_closed>0,stats2.open);
db.set_max_idle_conns(1);
db.set_conn_max_idle_time_ms(1);
let ok3=db.query("SELECT 1",sql_args());
let nap=context_with_timeout(context_background(),5);
let waited=nap.ctx.wait(1000);
let stats3=db.stats();
print("idle_time_closed",ok3.is_ok(),
      stats3.max_idle_time_closed>0);
db.set_conn_max_idle_time_ms(0);
// Migration checksum mismatch is 2006.
let m1=make_migrations();
let up=db.migrate_up(move m1);
print("mig_up",up.unwrap());
let changed=Vector<SqlMigration>();
changed.push(SqlMigration(1,"create_mig",
    "CREATE TABLE nix_mig(id BIGINT PRIMARY KEY, x BIGINT)",
    "DROP TABLE nix_mig"));
let mismatch=db.migrate_up(move changed);
print("mig_checksum_mismatch",mismatch.unwrap_err());
db.close();
'''

def expect_lines(name, q, wanted):
    if q is None:
        check(name, False, "no binary")
        return
    lines = q.stdout.strip().splitlines()
    for line in wanted:
        check(f"{name}: {line}", line in lines,
              f"rc={q.returncode} out={q.stdout!r} "
              f"err={q.stderr[:300]!r}")


def common_lines(driver):
    return [
        f"ping true {driver}",
        "drop true",
        "create true",
        "insert 1",
        "insert2 true",
        "cols 4 1",
        "row ada 2.5 true false 2001",
        "rows_err 0",
        "query_row bob hi",
        "no_rows 2007",
        "blob 2 255",
        "tx_insert true",
        "savepoint true true true true",
        "rollback true",
        "count_after_rollback 2",
        "commit true true",
        "ctx_cancelled 1004",
        "ctx_query 3",
        "arg_count 2010",
        "unknown_driver 2000",
        "mig_status_before 2",
        "mig_up 2",
        "mig_up_again 0",
        "mig_version 2",
        "mig_down 1",
        "mig_version_after_down 1",
        "mig_up_again2 1",
        "lifetime_closed true 0",
        "ping_after_reap true",
        "after_close 2003",
    ]


def run_as(user, argv, **kw):
    if os.geteuid() == 0 and user:
        argv = ["runuser", "-u", user, "--"] + argv
    return subprocess.run(argv, capture_output=True,
                          text=True, timeout=180, **kw)


def pg_live(tmp):
    bins = None
    for cand in sorted(glob.glob("/usr/lib/postgresql/*/bin")):
        if (Path(cand) / "initdb").exists():
            bins = Path(cand)
    if bins is None and shutil.which("initdb"):
        bins = Path(shutil.which("initdb")).parent
    if bins is None:
        skip("postgres live", "no initdb found")
        return
    user = "postgres" if subprocess.run(
        ["id", "postgres"], capture_output=True).returncode == 0 \
        else "nobody"
    base = Path(tempfile.mkdtemp(prefix="nix-pg-"))
    data, run = base / "data", base / "run"
    data.mkdir(); run.mkdir()
    if os.geteuid() == 0:
        subprocess.run(["chown", "-R", f"{user}:{user}",
                        str(base)], check=False)
        subprocess.run(["chown", "-R", user, str(base)],
                       check=False)
    port = free_port()
    r = run_as(user, [str(bins / "initdb"), "-D", str(data),
                      "-A", "trust", "-U", "Nox"])
    if r.returncode != 0:
        skip("postgres live",
             f"initdb failed: {(r.stdout + r.stderr)[-200:]}")
        shutil.rmtree(base, ignore_errors=True)
        return
    r = run_as(user, [str(bins / "pg_ctl"), "-D", str(data),
                      "-o", f"-p {port} -k {run} -h 127.0.0.1",
                      "-l", str(base / "log"), "start"])
    if r.returncode != 0:
        skip("postgres live",
             f"pg_ctl failed: {(r.stdout + r.stderr)[-200:]}")
        shutil.rmtree(base, ignore_errors=True)
        return
    try:
        dsn = f"postgres://Nox@127.0.0.1:{port}/postgres"
        src = HELPER + program("postgres", dsn, "BOOLEAN",
                               "BYTEA", "BIGINT",
                               "DOUBLE PRECISION")
        q = build_run(tmp, "pg", src)
        expect_lines("postgres", q, common_lines("postgres"))
    finally:
        run_as(user, [str(bins / "pg_ctl"), "-D", str(data),
                      "-m", "immediate", "stop"])
        shutil.rmtree(base, ignore_errors=True)


def my_live(tmp):
    server = None
    for cand in [shutil.which("mariadbd"),
                 shutil.which("mysqld"),
                 "/usr/sbin/mariadbd", "/usr/sbin/mysqld",
                 "/tmp/mariadb-root/usr/sbin/mariadbd"]:
        if cand and Path(cand).exists():
            server = Path(cand)
            break
    if server is None:
        skip("mysql live",
             "no mariadbd/mysqld (apt-get download "
             "mariadb-server-core + dpkg -x obtains one)")
        return
    basedir = server.parent.parent
    install = None
    for name in ("mariadb-install-db", "mysql_install_db"):
        cand = basedir / "bin" / name
        if cand.exists():
            install = cand
    if install is None:
        skip("mysql live", "no install-db tool")
        return
    env = dict(os.environ)
    libdir = basedir / "lib" / "x86_64-linux-gnu"
    if libdir.exists():
        env["LD_LIBRARY_PATH"] = str(libdir)
    base = Path(tempfile.mkdtemp(prefix="nix-my-"))
    data, run = base / "data", base / "run"
    data.mkdir(); run.mkdir()
    user = "nobody" if os.geteuid() == 0 else None
    if user:
        subprocess.run(["chown", "-R", "nobody", str(base)],
                       check=False)
    port = free_port()
    argv = [str(install), f"--basedir={basedir}",
            f"--datadir={data}",
            "--auth-root-authentication-method=normal",
            "--skip-test-db"]
    if user:
        argv = ["runuser", "-u", user, "--", "env",
                f"LD_LIBRARY_PATH={env.get('LD_LIBRARY_PATH','')}"] + argv
    r = subprocess.run(argv, capture_output=True, text=True,
                       timeout=300, env=env)
    if r.returncode != 0:
        skip("mysql live",
             f"install-db failed: {(r.stdout + r.stderr)[-200:]}")
        shutil.rmtree(base, ignore_errors=True)
        return
    argv = [str(server), f"--basedir={basedir}",
            f"--datadir={data}",
            f"--socket={run}/my.sock",
            f"--pid-file={run}/my.pid",
            f"--port={port}", "--bind-address=127.0.0.1",
            "--skip-grant-tables"]
    if user:
        argv = ["runuser", "-u", user, "--", "env",
                f"LD_LIBRARY_PATH={env.get('LD_LIBRARY_PATH','')}"] + argv
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, env=env,
                            text=True)
    try:
        deadline = time.time() + 60
        up = False
        while time.time() < deadline:
            try:
                with socket.create_connection(
                        ("127.0.0.1", port), timeout=2):
                    up = True
                    break
            except OSError:
                if proc.poll() is not None:
                    break
                time.sleep(0.5)
        if not up:
            skip("mysql live", "server did not start")
            return
        # Create the test database with a first program.
        setup = HELPER + r'''
let db_r=sql_open("mysql","mysql://root@127.0.0.1:PORT/");
let db=db_r.take();
let made=db.exec("CREATE DATABASE IF NOT EXISTS nixtest",sql_args());
print("db",made.is_ok());
db.close();
'''.replace("PORT", str(port))
        q = build_run(tmp, "my_setup", setup)
        expect_lines("mysql setup", q, ["db true"])
        dsn = f"mysql://root@127.0.0.1:{port}/nixtest"
        src = HELPER + program("mysql", dsn, "BOOLEAN",
                               "BLOB", "BIGINT")
        q = build_run(tmp, "my", src)
        expect_lines("mysql", q, common_lines("mysql"))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(base, ignore_errors=True)


def main():
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        tmp = Path(td)
        src = HELPER + program("sqlite", ":memory:",
                               "INTEGER", "BLOB", "INTEGER")
        q = build_run(tmp, "sqlite", src)
        expect_lines("sqlite", q, common_lines("sqlite"))
        q = build_run(tmp, "pool", POOL_SRC)
        expect_lines("pool", q, [
            "dsn_pg db.local 5444 u@x p:ss app true 1234",
            "dsn_my 0 3306 true shop",
            "dsn_bad_user 2005",
            "pool_wait_timeout 2004",
            "pool_stats 1 1 0 1 true",
            "pool_after_release true",
            "max_idle_zero true 0 true 0",
            "idle_time_closed true true",
            "mig_up 2",
            "mig_checksum_mismatch 2006",
        ])
        pg_live(tmp)
        my_live(tmp)
    print(f"database_sql: {checks} checks, "
          f"{len(failures)} failures, {len(skips)} skipped")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
