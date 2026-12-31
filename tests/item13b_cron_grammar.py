#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche B group 5: cron + PEG grammar.

std/cron.nx and std/grammar.nx against independent
oracles written from the documented spec:

- Cron: a Python field-set oracle (Vixie dom/dow OR
  rule with star flag, L/#, names, steps, optional
  seconds) for next/prev/matches/next_n over fixed
  offsets, cross-checked by brute-force minute scans
  on a subset; hand-computed known cases (Feb 29
  including the 2096->2104 century gap, year boundary,
  OR vs star-step AND, L/#, aliases, never-firing
  schedules); an invalid-expression table with exact
  error code and byte position; and zone-aware cases
  (America/New_York gap/overlap, Europe/London,
  Asia/Tehran, Asia/Kathmandu, Australia/Lord_Howe,
  Pacific/Chatham, Pacific/Apia skipped day) checked
  by brute-force epoch scans through Python zoneinfo.
  croniter is not importable in this environment
  (checked at runtime and reported), so no croniter
  differential is claimed.
- Grammar: seeded generated arithmetic expressions
  and JSON documents compared sexp-for-sexp with
  Python recursive-descent oracles mirroring the
  documented capture structure; invalid mutations
  compared by success/failure classification; plus a
  hand-written combinator program (ordered choice,
  possessive repetition, predicates, classes, repeat
  bounds, capture-tree API, furthest-error reporting,
  left-recursion rejection direct/indirect/hidden,
  packrat memo capture copying, caps).

All Nox programs build with ./nxc-self --audit-heap
and must report 0 live blocks. A plain hello build
must stay 6120 bytes.
"""
import calendar
import json
import random
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).resolve().parent))
from item13b_cron_grammar_helpers import (ArithOracle, CRON_EPOCHS,
    CRON_EXPRS, CRON_OFFSETS, CronOracle, JsonOracle, brute_next, bstr,
    epoch_of, gen_arith, gen_json_value, nix_str, render_sexp,)

try:
    import croniter  # noqa: F401
    CRONITER = "available"
except ImportError:
    CRONITER = "not importable (labelled, not used)"

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def build(tmp, name, src, audit=True):
    p = tmp / f"{name}.nx"
    p.write_text(src, encoding="utf-8")
    exe = tmp / name
    cmd = [str(ROOT / "nxc-self"), "build", str(p)]
    if audit:
        cmd.append("--audit-heap")
    cmd += ["-O2", "-o", str(exe)]
    r = subprocess.run(cmd, capture_output=True,
                       text=True, timeout=300, cwd=tmp)
    check(f"{name} builds", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    return exe if r.returncode == 0 else None


def run_trace(tmp, name, src, expected):
    exe = build(tmp, name, src)
    if exe is None:
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=300, cwd=tmp)
    check(f"{name} exits 0", q.returncode == 0,
          (q.stdout + q.stderr)[:800])
    check(f"{name} heap audit 0 live",
          "0 live blocks, 0 live bytes" in q.stderr,
          q.stderr[:400])
    got = q.stdout.splitlines()
    check(f"{name} trace exact ({len(expected)} lines)",
          got == expected,
          next((f"line {i}: got {g!r} want {w!r}"
                for i, (g, w) in enumerate(
                    zip(got, expected)) if g != w),
               f"length got {len(got)} "
               f"want {len(expected)}"))


def cron_differential(tmp):
    rng = random.Random(20261228)
    cases = []  # (expr, epoch, offset, op) op 0 next
    # 1 prev 2 matches 3 next_n(3)
    for expr in CRON_EXPRS:
        for epoch in CRON_EPOCHS[:4]:
            cases.append((expr, epoch, 0, 0))
            cases.append((expr, epoch, 0, 1))
    for expr in CRON_EXPRS:
        epoch = rng.choice(CRON_EPOCHS)
        offset = rng.choice(CRON_OFFSETS)
        cases.append((expr, epoch, offset, 0))
        cases.append((expr, epoch, offset, 2))
        cases.append((expr, epoch, offset, 3))
    # Random valid expressions.
    for _ in range(160):
        minute = rng.choice(["*", "*/5", "*/17", "0",
                             "15,45", "10-40/10",
                             str(rng.randint(0, 59))])
        hour = rng.choice(["*", "0", "9-17", "*/6",
                           str(rng.randint(0, 23))])
        dom = rng.choice(["*", "1", "15", "L", "*/3",
                          "1,15", "?",
                          str(rng.randint(1, 28))])
        month = rng.choice(["*", "1", "JAN", "2", "*/4",
                            "3,6,9"])
        dow = rng.choice(["*", "MON", "0", "5", "5L",
                          "1#2", "MON-FRI", "?",
                          "SAT,SUN"])
        expr = f"{minute} {hour} {dom} {month} {dow}"
        epoch = epoch_of(rng.randint(2020, 2030),
                         rng.randint(1, 12),
                         rng.randint(1, 28),
                         rng.randint(0, 23),
                         rng.randint(0, 59),
                         rng.randint(0, 59))
        offset = rng.choice(CRON_OFFSETS)
        cases.append((expr, epoch, offset, rng.choice(
            [0, 1, 2, 3])))
    exprs = sorted({c[0] for c in cases})
    expr_index = {e: i for i, e in enumerate(exprs)}
    oracles = {e: CronOracle(e) for e in exprs}
    expected = []
    brute_checked = 0
    for i, (expr, epoch, offset, op) in enumerate(cases):
        oracle = oracles[expr]
        if op == 0:
            value = oracle.next_after(epoch, offset)
            expected.append(
                f"{i} {bstr(value is not None)} "
                f"{value if value is not None else -1}")
            if brute_checked < 40 and value is not None \
                    and not oracle.has_seconds \
                    and value - epoch <= 3 * 86400:
                brute_checked += 1
                check(f"brute next {expr} @{epoch}",
                      brute_next(expr, epoch, offset)
                      == value)
        elif op == 1:
            value = oracle.prev_before(epoch, offset)
            expected.append(
                f"{i} {bstr(value is not None)} "
                f"{value if value is not None else -1}")
        elif op == 2:
            expected.append(
                f"{i} {bstr(oracle.matches(epoch, offset))}")
        else:
            values = []
            cursor = epoch
            ok = True
            for _ in range(3):
                nxt = oracle.next_after(cursor, offset)
                if nxt is None:
                    ok = False
                    break
                values.append(nxt)
                cursor = nxt
            if ok:
                expected.append(
                    f"{i} true " + " ".join(
                        str(v) for v in values))
            else:
                expected.append(f"{i} false")
    lines = ['import "std/cron.nx";',
             "function expr_at(i:long long):string {"]
    for j, e in enumerate(exprs):
        lines.append(
            f"    if i=={j} {{return {nix_str(e)};}}")
    lines.append('    return "";')
    lines.append("}")
    flat = []
    for expr, epoch, offset, op in cases:
        flat += [expr_index[expr], epoch, offset, op]
    lines.append("let cases:Vector<long long>=[" + ",".join(
        str(v) for v in flat) + "];")
    lines.append(f"""
let total={len(cases)};
for i in range(0,total) {{
    let epoch=cases.at(i*4+1);
    let offset=cases.at(i*4+2);
    let op=cases.at(i*4+3);
    let parsed=cron_parse(expr_at(cases.at(i*4)));
    assert(parsed.is_ok(),"cron differential parse");
    let sched=parsed.take();
    if op==0 {{
        let r=sched.next_after(epoch,offset);
        let v:long long=-1;
        if r.is_ok() {{v=r.unwrap();}}
        print(i,r.is_ok(),v);
    }}
    if op==1 {{
        let r=sched.prev_before(epoch,offset);
        let v:long long=-1;
        if r.is_ok() {{v=r.unwrap();}}
        print(i,r.is_ok(),v);
    }}
    if op==2 {{print(i,sched.matches(epoch,offset));}}
    if op==3 {{
        let r=sched.next_n(epoch,3,offset);
        if r.is_err() {{print(i,false);}}
        else {{
            let vals=r.take();
            print(i,true,vals.at(0),vals.at(1),
                vals.at(2));
        }}
    }}
}}
""")
    run_trace(tmp, "cron_diff", "\n".join(lines),
              expected)
    return len(cases), brute_checked


def cron_known(tmp):
    # (label, Nox expression producing a printed line,
    #  expected line) -- expected values hand-derived
    # via datetime in this file, not via the oracle.
    feb29_next = epoch_of(2024, 2, 29)
    feb29_prev = epoch_of(2020, 2, 29)
    century = epoch_of(2104, 2, 29)
    src = r'''
import "std/cron.nx";
function show_next(label:string,expr:string,
        epoch:long long,offset:long long):void {
    let parsed=cron_parse(expr);
    assert(parsed.is_ok(),"known parse");
    let sched=parsed.take();
    let r=sched.next_after(epoch,offset);
    let v:long long=-1;let e:int=0;
    if r.is_ok() {v=r.unwrap();}else {e=r.unwrap_err();}
    print(label,r.is_ok(),v,e);
}
function show_prev(label:string,expr:string,
        epoch:long long,offset:long long):void {
    let parsed=cron_parse(expr);
    assert(parsed.is_ok(),"known parse");
    let sched=parsed.take();
    let r=sched.prev_before(epoch,offset);
    let v:long long=-1;let e:int=0;
    if r.is_ok() {v=r.unwrap();}else {e=r.unwrap_err();}
    print(label,r.is_ok(),v,e);
}
'''
    src += f"""
show_next("feb29","0 0 29 2 *",{epoch_of(2023,1,1)},0);
show_prev("feb29p","0 0 29 2 *",{epoch_of(2023,1,1)},0);
show_next("century","0 0 29 2 *",{epoch_of(2096,3,1)},0);
show_next("yearbound","0 0 1 1 *",{epoch_of(2024,12,31,23,59)},0);
show_prev("yearboundp","59 23 31 12 *",{epoch_of(2025,1,1)},0);
show_next("or13fri","0 0 13 * FRI",{epoch_of(2024,1,12)},0);
show_next("or13fri2","0 0 13 * FRI",{epoch_of(2024,1,13)},0);
show_next("starstep","0 0 */2 * FRI",{epoch_of(2024,1,1)},0);
show_next("lastdom","0 0 L * *",{epoch_of(2024,2,1)},0);
show_next("lastdom23","0 0 L * *",{epoch_of(2023,2,1)},0);
show_next("lastfri","0 0 * * 5L",{epoch_of(2024,1,1)},0);
show_next("thirdfri","0 0 * * 5#3",{epoch_of(2024,1,1)},0);
show_next("fifthmon","0 0 * * 1#5",{epoch_of(2024,1,1)},0);
show_next("names","0 9 * JAN MON",{epoch_of(2024,1,1)},0);
show_next("seconds","30 * * * * *",{epoch_of(2024,1,1,0,0,30)},0);
show_next("offset","0 0 * * *",{epoch_of(2024,1,1)},19800);
show_next("neverfeb30","0 0 30 2 *",{epoch_of(2024,1,1)},0);
show_next("neverapr31","0 0 31 4 *",{epoch_of(2024,1,1)},0);
show_next("badoffset","0 0 * * *",{epoch_of(2024,1,1)},86400);
show_next("badepoch","0 0 * * *",253402300800,0);
show_prev("minprev","0 0 * * *",-62135596800,0);
"""
    src += r'''
if true {
    let parsed=cron_parse("0 0 * * *");
    let sched=parsed.take();
    let it=cron_iterator(sched.clone(),1704067200,0);
    let vals_r=it.take(3);
    let vals=vals_r.take();
    print("iterator",vals.at(0),vals.at(1),vals.at(2));
    let bad_n=sched.next_n(1704067200,10001,0);
    print("badn",bad_n.is_err(),bad_n.unwrap_err());
    let neg_n=sched.next_n(1704067200,-1,0);
    print("negn",neg_n.is_err(),neg_n.unwrap_err());
    let zero_n=sched.next_n(1704067200,0,0);
    let zero_vals=zero_n.take();
    print("zeron",zero_vals.length());
    print("matchbad",sched.matches(1704067200,86400),
        sched.matches(-62135596801,0));
    print("masks",sched.sec_mask,sched.min_mask,
        sched.hour_mask,sched.dom_star,sched.dow_star,
        sched.has_seconds);
}
if true {
    let parsed=cron_parse("*/15 9-17 * JAN MON-FRI");
    let sched=parsed.take();
    print("fields",sched.min_mask,sched.hour_mask,
        sched.month_mask,sched.dow_mask);
}
'''
    expected = [
        f"feb29 true {feb29_next} 0",
        f"feb29p true {feb29_prev} 0",
        f"century true {century} 0",
        f"yearbound true {epoch_of(2025,1,1)} 0",
        f"yearboundp true {epoch_of(2024,12,31,23,59)} 0",
        # Jan 2024: Fri 12th, then Sat 13th (OR rule).
        f"or13fri true {epoch_of(2024,1,13)} 0",
        f"or13fri2 true {epoch_of(2024,1,19)} 0",
        # */2 is star-flagged: Friday AND odd dom.
        # Fridays Jan 2024: 5 (odd) is first after Jan 1.
        f"starstep true {epoch_of(2024,1,5)} 0",
        f"lastdom true {epoch_of(2024,2,29)} 0",
        f"lastdom23 true {epoch_of(2023,2,28)} 0",
        f"lastfri true {epoch_of(2024,1,26)} 0",
        f"thirdfri true {epoch_of(2024,1,19)} 0",
        # Jan 2024 Mondays 1,8,15,22,29: fifth is 29th.
        f"fifthmon true {epoch_of(2024,1,29)} 0",
        f"names true {epoch_of(2024,1,1,9)} 0",
        f"seconds true {epoch_of(2024,1,1,0,1,30)} 0",
        # Midnight at +05:30 is 18:30 UTC previous day;
        # next after 2024-01-01T00:00Z is Jan 2 local.
        f"offset true {epoch_of(2024,1,1,18,30)} 0",
        "neverfeb30 false -1 1",
        "neverapr31 false -1 1",
        "badoffset false -1 22",
        "badepoch false -1 22",
        "minprev false -1 1",
        f"iterator {epoch_of(2024,1,2)} "
        f"{epoch_of(2024,1,3)} {epoch_of(2024,1,4)}",
        "badn true 22",
        "negn true 22",
        "zeron 0",
        "matchbad false false",
        # dom/dow masks: * dom star, * dow star.
        "masks 1 1 1 true true false",
        "fields "
        f"{sum(1<<m for m in (0,15,30,45))} "
        f"{sum(1<<h for h in range(9,18))} 2 "
        f"{sum(1<<d for d in range(1,6))}",
    ]
    run_trace(tmp, "cron_known", src, expected)


INVALID_CRON = [
    ("61 * * * *", 2, 0), ("* 24 * * *", 2, 2),
    ("* * 0 * *", 2, 4), ("* * * 13 *", 2, 6),
    ("* * * * 8", 2, 8), ("*/0 * * * *", 2, 2),
    ("5-2 * * * *", 2, 2), ("foo * * * *", 1, 0),
    ("* * * FOO *", 1, 6), ("* * * * FUNDAY", 1, 8),
    ("? * * * *", 1, 0), ("0 0 15W * *", 3, 6),
    ("0 0 L-3 * *", 3, 4), ("0 0 * * 5#6", 2, 10),
    ("0 0 * * 5#0", 2, 10),
    ("0 0 0 * * * 2025", 3, 12),
    ("@reboot", 3, 0), ("@every", 3, 0),
    ("@bogus", 1, 0), ("", 1, 0), ("   ", 1, 0),
    ("* * * *", 1, 7), ("* * * * * * * *", 1, 12),
    ("1,,2 * * * *", 1, 2), ("1, * * * *", 1, 2),
    ("/5 * * * *", 1, 0), ("5/ * * * *", 1, 1),
    ("5//2 * * * *", 1, 2),
    ("0 0 * JANUARY *", 1, 6),
    ("0 0 * * MON-FUN", 1, 12),
    ("60 * * * * *", 2, 0), ("0 0 32 1 *", 2, 4),
    ("*/JAN * * * *", 1, 2), ("0 0 #3 * *", 1, 4),
    ("0 0 * * 8L", 2, 8), ("0 0 * * L#3", 1, 8),
    ("0 0 * * FRI-MON", 2, 12),
    ("* " * 600, 4, 1024),
]


def cron_invalid(tmp):
    lines = ['import "std/cron.nx";',
             "function expr_at(i:long long):string {"]
    for j, (expr, _, _) in enumerate(INVALID_CRON):
        lines.append(
            f"    if i=={j} {{return {nix_str(expr)};}}")
    lines.append('    return "";')
    lines.append("}")
    lines.append(f"""
for i in range(0,{len(INVALID_CRON)}) {{
    let r=cron_parse(expr_at(i));
    if r.is_err() {{
        let e=r.take_err();
        print(i,e.code,e.pos);
    }}else {{
        let s=r.take();
        print(i,"ok",s.has_seconds);
    }}
}}
""")
    expected = [f"{i} {code} {pos}" for i, (_, code, pos)
                in enumerate(INVALID_CRON)]
    run_trace(tmp, "cron_invalid", "\n".join(lines),
              expected)


def tz_brute(expr, zone_name, epoch, direction,
             max_days=45):
    oracle = CronOracle(expr)
    zone = ZoneInfo(zone_name)
    t = epoch + direction
    t += (60 - t % 60) % 60 if direction > 0 \
        else -(t % 60)
    limit = epoch + direction * max_days * 86400
    while (t <= limit if direction > 0 else t >= limit):
        local = datetime.fromtimestamp(t, zone)
        if oracle.matches_local(local.replace(tzinfo=None)):
            return t
        t += direction * 60
    return None


def cron_tz(tmp):
    # (expr, zone, epoch, op) op 0 next 1 prev
    # 2 matches 3 next_n_tz(3)
    cases = [
        # NY spring forward 2024-03-10: 02:30 gap.
        ("30 2 * * *", "America/New_York",
         epoch_of(2024, 3, 9, 12), 0),
        ("30 2 * * *", "America/New_York",
         epoch_of(2024, 3, 10, 6, 30), 0),
        ("30 2 * * *", "America/New_York",
         epoch_of(2024, 3, 11, 12), 1),
        # NY fall back 2024-11-03: 01:30 twice.
        ("30 1 * * *", "America/New_York",
         epoch_of(2024, 11, 3, 4), 0),
        ("30 1 * * *", "America/New_York",
         epoch_of(2024, 11, 3, 5, 30), 0),
        ("30 1 * * *", "America/New_York",
         epoch_of(2024, 11, 3, 6, 30), 0),
        ("30 1 * * *", "America/New_York",
         epoch_of(2024, 11, 3, 4), 3),
        ("30 1 * * *", "America/New_York",
         epoch_of(2024, 11, 3, 5, 30), 2),
        ("30 1 * * *", "America/New_York",
         epoch_of(2024, 11, 3, 6, 30), 2),
        # London BST start/end 2024.
        ("30 1 * * *", "Europe/London",
         epoch_of(2024, 3, 31, 0), 0),
        ("30 1 * * *", "Europe/London",
         epoch_of(2024, 10, 27, 0), 3),
        # Fixed +03:30 and +05:45.
        ("0 0 * * *", "Asia/Tehran",
         epoch_of(2024, 1, 1), 0),
        ("0 0 * * *", "Asia/Kathmandu",
         epoch_of(2024, 1, 1), 0),
        ("45 5 * * *", "Asia/Kathmandu",
         epoch_of(2024, 1, 1), 2),
        # Lord Howe 30-minute DST, Chatham 45-minute.
        ("15 1 * * *", "Australia/Lord_Howe",
         epoch_of(2024, 4, 6, 12), 3),
        ("45 2 * * *", "Pacific/Chatham",
         epoch_of(2024, 4, 6, 12), 3),
        ("45 3 * * *", "Pacific/Chatham",
         epoch_of(2024, 9, 28, 12), 0),
        # Apia skipped 2011-12-30 entirely.
        ("0 0 * * *", "Pacific/Apia",
         epoch_of(2011, 12, 29, 12), 3),
        ("0 12 * * *", "Pacific/Apia",
         epoch_of(2011, 12, 31, 12), 1),
        # Weekly in zone across a transition.
        ("0 9 * * MON", "America/New_York",
         epoch_of(2024, 3, 8, 12), 0),
    ]
    expected = []
    for i, (expr, zone, epoch, op) in enumerate(cases):
        if op in (0, 1):
            value = tz_brute(expr, zone, epoch,
                             1 if op == 0 else -1)
            expected.append(
                f"{i} {bstr(value is not None)} "
                f"{value if value is not None else -1}")
        elif op == 2:
            oracle = CronOracle(expr)
            local = datetime.fromtimestamp(
                epoch, ZoneInfo(zone))
            expected.append(
                f"{i} {bstr(oracle.matches_local(local.replace(tzinfo=None)))}")
        else:
            values = []
            cursor = epoch
            for _ in range(3):
                nxt = tz_brute(expr, zone, cursor, 1)
                values.append(nxt)
                cursor = nxt
            expected.append(
                f"{i} true " + " ".join(
                    str(v) for v in values))
    lines = ['import "std/cron.nx";']
    for i, (expr, zone, epoch, op) in enumerate(cases):
        lines.append(f"""
if true {{
    let parsed=cron_parse({nix_str(expr)});
    assert(parsed.is_ok(),"tz parse");
    let sched=parsed.take();
    let zr=tz_load({nix_str(zone)});
    assert(zr.is_ok(),"tz load");
    let zone=zr.take();""")
        if op == 0:
            lines.append(f"""
    let r=sched.next_after_tz({epoch},move zone);
    let v:long long=-1;
    if r.is_ok() {{v=r.unwrap();}}
    print({i},r.is_ok(),v);""")
        elif op == 1:
            lines.append(f"""
    let r=sched.prev_before_tz({epoch},move zone);
    let v:long long=-1;
    if r.is_ok() {{v=r.unwrap();}}
    print({i},r.is_ok(),v);""")
        elif op == 2:
            lines.append(f"""
    print({i},sched.matches_tz({epoch},move zone));""")
        else:
            lines.append(f"""
    let r=sched.next_n_tz({epoch},3,move zone);
    if r.is_err() {{print({i},false);}}
    else {{
        let vals=r.take();
        print({i},true,vals.at(0),vals.at(1),vals.at(2));
    }}""")
        lines.append("}")
    run_trace(tmp, "cron_tz", "\n".join(lines), expected)
    return len(cases)


def grammar_differential(tmp):
    rng = random.Random(987654321)
    cases = []  # (grammar, input, expected line)
    arith_inputs = [gen_arith(rng) for _ in range(220)]
    arith_inputs += ["1", "-1", "--1", "1+2*3",
                     "(1+2)*3", "1 + 2 * 3 - 4 / 5 % 6",
                     "  42  ", "3.14", "007", "-(1+2)",
                     "1*-2", "1--2", "((1))"]
    invalid_arith = ["", "1+", "+1", "1++2", "(1", "1)",
                     "1..2", "1.5.2", "a", "1a", "*2",
                     "1 2", "-", "()", "1+*2", "1e5",
                     ".5", "1.", "1 +", "((1)", "1)2"]
    for text in arith_inputs:
        node = ArithOracle(text).parse()
        assert node is not None, text
        cases.append(("arith", text,
                      render_sexp(node)))
    for text in invalid_arith:
        assert ArithOracle(text).parse() is None, text
        cases.append(("arith", text, "err"))
    # Mutations of valid arithmetic: classification.
    for _ in range(80):
        text = gen_arith(rng)
        pos = rng.randrange(len(text) + 1)
        mutated = text[:pos] + rng.choice("+-*/%().a ") \
            + text[pos:]
        node = ArithOracle(mutated).parse()
        cases.append(("arith", mutated,
                      render_sexp(node) if node
                      else "err"))
    json_inputs = []
    for _ in range(220):
        value = gen_json_value(rng)
        text = json.dumps(
            value, ensure_ascii=rng.random() < 0.5,
            separators=rng.choice(
                [(", ", ": "), (",", ":")]))
        if rng.random() < 0.2:
            text = "  " + text + "\n"
        json_inputs.append(text)
        check("json gen roundtrip",
              json.loads(text) == value)
    json_inputs += ['{"a":1}', "[]", "{}", "[[]]",
                    '{"x":{"y":[true,false,null]}}',
                    '"\\u00e9"', '"\\ud83d\\ude00"',
                    "-0", "0e0", "1E+9", '"a\\/b"']
    invalid_json = ["", "{", "[1,]", '{"a":}', '{"a" 1}',
                    "{'a':1}", "[1 2]", "01", "1.", ".5",
                    "+1", "tru", "nulll", '"unterminated',
                    '"bad\\x"', '"bad\\u12"', "[}",
                    '{"a":1,}', "NaN", "Infinity",
                    '"raw\nnewline"', "1e", "1e+", "-",
                    "[1,,2]", '{"a":1} extra']
    for text in json_inputs:
        node = JsonOracle(text).parse()
        assert node is not None, text
        cases.append(("json", text, render_sexp(node)))
    for text in invalid_json:
        assert JsonOracle(text).parse() is None, text
        cases.append(("json", text, "err"))
    for _ in range(80):
        value = gen_json_value(rng)
        text = json.dumps(value)
        pos = rng.randrange(len(text) + 1)
        mutated = text[:pos] + rng.choice('{}[],:"012a ') \
            + text[pos:]
        node = JsonOracle(mutated).parse()
        cases.append(("json", mutated,
                      render_sexp(node) if node
                      else "err"))
    lines = ['import "std/grammar.nx";',
             "function input_at(i:long long):string {"]
    for j, (_, text, _) in enumerate(cases):
        lines.append(
            f"    if i=={j} {{return {nix_str(text)};}}")
    lines.append('    return "";')
    lines.append("}")
    lines.append("function grammar_at(i:long long)"
                 ":long long {")
    for j, (grammar, _, _) in enumerate(cases):
        lines.append(
            f"    if i=={j} {{return "
            f"{0 if grammar == 'arith' else 1};}}")
    lines.append("    return 0;")
    lines.append("}")
    lines.append(f"""
let arith=peg_arithmetic_grammar();
let json_g=peg_json_grammar();
for i in range(0,{len(cases)}) {{
    if grammar_at(i)==0 {{
        let r=arith.parse_all("arith",input_at(i));
        if r.is_err() {{
            let e=r.take_err();
            print(i,"err",e.code);
        }}else {{
            let tree=r.take();
            let sexp=tree.to_sexp();
            print(i,sexp.to_string());
        }}
    }}else {{
        let r=json_g.parse_all("json",input_at(i));
        if r.is_err() {{
            let e=r.take_err();
            print(i,"err",e.code);
        }}else {{
            let tree=r.take();
            let sexp=tree.to_sexp();
            print(i,sexp.to_string());
        }}
    }}
}}
""")
    expected = []
    for i, (_, _, want) in enumerate(cases):
        if want == "err":
            expected.append(f"{i} err 1")
        else:
            expected.append(f"{i} {want}")
    run_trace(tmp, "grammar_diff", "\n".join(lines),
              expected)
    return len(cases)


def grammar_custom(tmp):
    src = 'import "std/grammar.nx";\n'
    blocks = []
    # Ordered choice: first alternative wins.
    blocks.append(r'''
if true {
    let g=PegGrammar();
    let node=g.capture("w",
        g.choice(g.lit("a"),g.lit("ab")));
    let r=g.parse_node(node,"ab");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("choice1",tree.end_position(),
        sexp.to_string());
}
if true {
    let g=PegGrammar();
    let node=g.capture("w",
        g.choice(g.lit("ab"),g.lit("a")));
    let r=g.parse_node_all(node,"ab");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("choice2",tree.end_position(),
        sexp.to_string());
}
if true {
    // Possessive star: no give-back for the tail.
    let g=PegGrammar();
    let node=g.seq(g.star(g.lit("a")),g.lit("a"));
    let r=g.parse_node_all(node,"aaa");
    print("possessive",r.is_err());
    let e=r.take_err();
    print("possessive-err",e.code,e.pos);
}
if true {
    // Star of empty-matching body terminates, keeps
    // one empty capture.
    let g=PegGrammar();
    let node=g.star(g.capture("e",g.empty()));
    let r=g.parse_node_all(node,"");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("starempty",tree.end_position(),
        tree.root_count(),sexp.to_string());
}
if true {
    let g=PegGrammar();
    let node=g.capture("n",
        g.repeat_of(g.digit(),2,3));
    let r=g.parse_node(node,"12345");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("repeat",tree.end_position(),
        sexp.to_string());
    let r2=g.parse_node_all(node,"1");
    print("repeat-short",r2.is_err());
    let e=r2.take_err();
    print("repeat-short-err",e.code,e.pos,
        e.expected.to_string());
}
if true {
    // Predicates: not_pred guards a keyword, and
    // captures inside and_pred are discarded.
    let g=PegGrammar();
    let word=g.capture("word",g.plus(g.alpha()));
    let node=g.seq(
        g.not_pred(g.seq(g.lit("end"),
            g.not_pred(g.alnum()))),word);
    let r=g.parse_node_all(node,"hello");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("notpred",sexp.to_string());
    let r2=g.parse_node_all(node,"end");
    print("notpred-kw",r2.is_err());
    let node2=g.seq(
        g.and_pred(g.capture("peek",g.lit("ab"))),
        g.capture("real",g.lit("ab")));
    let r3=g.parse_node_all(node2,"ab");
    let tree3=r3.take();
    let sexp3=tree3.to_sexp();
    print("andpred",tree3.root_count(),
        sexp3.to_string());
}
if true {
    // Classes: escapes, negation, ranges.
    let g=PegGrammar();
    let node=g.capture("tok",g.plus(
        g.char_class("\\w-")));
    let r=g.parse_node_all(node,"a_b-9");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("class1",sexp.to_string());
    let node2=g.capture("tok",g.plus(
        g.char_class("^0-9")));
    let r2=g.parse_node(node2,"abc123");
    let tree2=r2.take();
    let sexp2=tree2.to_sexp();
    print("class2",tree2.end_position(),
        sexp2.to_string());
    let node3=g.capture("tok",g.plus(
        g.char_class("\\]a")));
    let r3=g.parse_node_all(node3,"]a]");
    let tree3=r3.take();
    let sexp3=tree3.to_sexp();
    print("class3",sexp3.to_string());
}
if true {
    // Furthest error with expected set.
    let g=PegGrammar();
    let node=g.seq(g.lit("ab"),
        g.choice(g.lit("c"),g.lit("d")));
    let r=g.parse_node_all(node,"abx");
    let e=r.take_err();
    print("furthest",e.code,e.pos,
        e.expected.to_string());
    let r2=g.parse_node_all(node,"ax");
    let e2=r2.take_err();
    print("furthest2",e2.code,e2.pos,
        e2.expected.to_string());
    let r3=g.parse_node_all(node,"abcx");
    let e3=r3.take_err();
    print("trailing",e3.code,e3.pos,
        e3.expected.to_string());
}
if true {
    // Capture tree API.
    let g=PegGrammar();
    let inner=g.capture("inner",g.plus(g.digit()));
    let node=g.capture("outer",
        g.seq3(g.lit("["),inner,g.lit("]")));
    let r=g.parse_node_all(node,"[123]");
    let tree=r.take();
    let root=tree.root(0);
    let child=tree.child(root,0);
    let root_name=tree.name(root);
    let child_name=tree.name(child);
    let child_text=tree.text(child);
    let root_text=tree.text(root);
    print("treeapi",root_name.to_string(),
        tree.start_of(root),tree.end_of(root),
        root_text.to_string(),
        tree.child_count_of(root),
        child_name.to_string(),
        child_text.to_string(),
        tree.start_of(child),tree.end_of(child));
}
if true {
    // Direct left recursion rejected.
    let g=PegGrammar();
    let ref_e=g.rule_ref("e");
    let body=g.choice(
        g.seq(ref_e,g.lit("+")),g.lit("n"));
    let defined=g.define_rule("e",body);
    assert(defined.is_ok(),"define e");
    let valid=g.validate();
    print("leftrec",valid.is_err(),valid.unwrap_err());
    let r=g.parse_all("e","n+");
    let e=r.take_err();
    print("leftrec-parse",e.code,e.pos);
}
if true {
    // Indirect left recursion a -> b -> a.
    let g=PegGrammar();
    let ref_a=g.rule_ref("a");
    let ref_b=g.rule_ref("b");
    let da=g.define_rule("a",
        g.seq(ref_b,g.lit("x")));
    assert(da.is_ok(),"define a");
    let db=g.define_rule("b",
        g.choice(ref_a,g.lit("y")));
    assert(db.is_ok(),"define b");
    let valid=g.validate();
    print("leftrec-indirect",valid.is_err(),
        valid.unwrap_err());
}
if true {
    // Hidden left recursion through a nullable prefix.
    let g=PegGrammar();
    let ref_a=g.rule_ref("a");
    let body=g.seq(g.opt(g.lit("x")),ref_a);
    let da=g.define_rule("a",body);
    assert(da.is_ok(),"define a2");
    let valid=g.validate();
    print("leftrec-hidden",valid.is_err(),
        valid.unwrap_err());
}
if true {
    // Right recursion is fine.
    let g=PegGrammar();
    let ref_a=g.rule_ref("a");
    let body=g.capture("a",g.choice(
        g.seq(g.lit("x"),ref_a),g.lit("y")));
    let da=g.define_rule("a",body);
    assert(da.is_ok(),"define a3");
    let r=g.parse_all("a","xxy");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("rightrec",sexp.to_string());
}
if true {
    // Packrat memo: a rule with captures evaluated at
    // one position, reused after backtracking; the
    // copied subtree must be intact.
    let g=PegGrammar();
    let pair_body=g.capture("pair",g.seq(
        g.capture("a",g.digit()),
        g.capture("b",g.digit())));
    let dp=g.define_rule("pair",pair_body);
    assert(dp.is_ok(),"define pair");
    let ref_pair=g.rule_ref("pair");
    let top=g.choice(
        g.seq(ref_pair,g.lit("!")),
        g.seq(ref_pair,g.lit("?")));
    let dt=g.define_rule("top",top);
    assert(dt.is_ok(),"define top");
    let r=g.parse_all("top","12?");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("memo",sexp.to_string());
    let r2=g.parse_all("top","12!");
    let tree2=r2.take();
    let sexp2=tree2.to_sexp();
    print("memo2",sexp2.to_string());
}
if true {
    // Grammar validation errors.
    let g=PegGrammar();
    let bad_class=g.char_class("z-a");
    let valid=g.validate();
    print("badclass",valid.is_err(),
        valid.unwrap_err());
    let g2=PegGrammar();
    let bad_class2=g2.char_class("a\\");
    let valid2=g2.validate();
    print("badclass2",valid2.is_err(),
        valid2.unwrap_err());
    let g3=PegGrammar();
    let bad_repeat=g3.repeat_of(g3.digit(),3,2);
    let valid3=g3.validate();
    print("badrepeat",valid3.is_err(),
        valid3.unwrap_err());
    let g4=PegGrammar();
    let bad_ref=g4.rule_ref("nope");
    let valid4=g4.validate();
    print("badref",valid4.is_err(),
        valid4.unwrap_err());
    let g5=PegGrammar();
    let node5=g5.lit("x");
    let d1=g5.define_rule("r",node5);
    assert(d1.is_ok(),"define r");
    let d2=g5.define_rule("r",node5);
    print("duprule",d2.is_err(),d2.unwrap_err());
    let d3=g5.define_rule("s",9999);
    print("badnode",d3.is_err(),d3.unwrap_err());
    let r=g5.parse_all("missing","x");
    let e=r.take_err();
    print("unknownrule",e.code,e.pos);
}
if true {
    // Caps: node cap builder returns -1, input cap,
    // depth cap on deeply nested JSON.
    let g=PegGrammar();
    let last:long long=0;
    for i in range(0,4097) {last=g.lit("x");}
    print("nodecap",g.node_count(),last);
    let big=String();
    big.append_repeat("a",65537);
    let g2=peg_arithmetic_grammar();
    let r=g2.parse_all("arith",big.to_string());
    let e=r.take_err();
    print("inputcap",e.code,e.pos);
    let deep=String();
    deep.append_repeat("[",3000);
    let g3=peg_json_grammar();
    let r2=g3.parse_all("json",deep.to_string());
    print("depthcap",r2.is_err());
    let e2=r2.take_err();
    print("depthcap-err",e2.code);
}
if true {
    // Memoized failure reused after backtracking,
    // prefix parse, and NUL bytes via owned input.
    let g=PegGrammar();
    let pair_body=g.capture("pair",g.seq(
        g.capture("a",g.digit()),g.lit("!")));
    let dp=g.define_rule("pair",pair_body);
    assert(dp.is_ok(),"define pair2");
    let ref_pair=g.rule_ref("pair");
    let top=g.choice(
        g.seq(ref_pair,g.lit("?")),
        g.seq(ref_pair,g.lit("!")));
    let dt=g.define_rule("top",top);
    assert(dt.is_ok(),"define top2");
    let r=g.parse_all("top","1!!");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("memofail",sexp.to_string());
    let arith=peg_arithmetic_grammar();
    let r2=arith.parse("arith","1+2x");
    let tree2=r2.take();
    print("prefix",tree2.end_position());
    let g2=PegGrammar();
    let nul_spec=String();
    nul_spec.append_byte((unsigned char)0);
    let node=g2.capture("z",
        g2.lit_owned(move nul_spec));
    let nul_input=String();
    nul_input.append_byte((unsigned char)0);
    nul_input.append("x");
    let r3=g2.parse_node_owned(node,move nul_input);
    let tree3=r3.take();
    let sexp3=tree3.to_sexp();
    print("nul",tree3.end_position(),sexp3.to_string());
}
if true {
    // UTF-8 literal and byte class.
    let g=PegGrammar();
    let node=g.capture("w",g.lit("héllo"));
    let r=g.parse_node_all(node,"héllo");
    let tree=r.take();
    let sexp=tree.to_sexp();
    print("utf8",tree.end_position(),sexp.to_string());
}
''')
    src += "\n".join(blocks)
    expected = [
        'choice1 1 (w "a")',
        'choice2 2 (w "ab")',
        "possessive true",
        "possessive-err 1 3",
        'starempty 0 1 (e "")',
        'repeat 3 (n "123")',
        "repeat-short true",
        "repeat-short-err 1 1 [0-9]",
        'notpred (word "hello")',
        "notpred-kw true",
        'andpred 1 (real "ab")',
        'class1 (tok "a_b-9")',
        'class2 3 (tok "abc")',
        'class3 (tok "]a]")',
        'furthest 1 2 "c", "d"',
        'furthest2 1 0 "ab"',
        "trailing 1 3 end of input",
        "treeapi outer 0 5 [123] 1 inner 123 1 4",
        "leftrec true 3",
        "leftrec-parse 3 -1",
        "leftrec-indirect true 3",
        "leftrec-hidden true 3",
        'rightrec (a (a (a "y")))',
        'memo (pair (a "1") (b "2"))',
        'memo2 (pair (a "1") (b "2"))',
        "badclass true 2",
        "badclass2 true 2",
        "badrepeat true 2",
        "badref true 2",
        "duprule true 22",
        "badnode true 22",
        "unknownrule 2 -1",
        "nodecap 4096 -1",
        "inputcap 4 65536",
        "depthcap true",
        "depthcap-err 4",
        'memofail (pair (a "1"))',
        "prefix 3",
        'nul 1 (z "\\x00")',
        'utf8 6 (w "héllo")',
    ]
    run_trace(tmp, "grammar_custom", src, expected)


def rejects_and_hello(tmp):
    reject_programs = {
        "reject_cron_must_use": """
import "std/cron.nx";
cron_parse("* * * * *");
""",
        "reject_cron_next_must_use": """
import "std/cron.nx";
let parsed=cron_parse("* * * * *");
let sched=parsed.take();
sched.next_after(0,0);
""",
        "reject_grammar_must_use": """
import "std/grammar.nx";
let g=peg_arithmetic_grammar();
g.parse_all("arith","1");
""",
    }
    for name, src in reject_programs.items():
        p = tmp / f"{name}.nx"
        p.write_text(src, encoding="utf-8")
        r = subprocess.run(
            [str(ROOT / "nxc-self"), "check", str(p)],
            capture_output=True, text=True, timeout=300,
            cwd=tmp)
        check(f"{name} rejected", r.returncode != 0,
              r.stdout + r.stderr)
    exe = build(tmp, "hello", 'print("hello");\n',
                audit=False)
    if exe is not None:
        size = exe.stat().st_size
        check("hello 6120 bytes", size == 6120,
              f"size {size}")
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=60, cwd=tmp)
        check("hello output", q.stdout.strip() == "hello",
              q.stdout)


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shutil.copytree(ROOT / "std", tmp / "std")
        cron_cases, brute = cron_differential(tmp)
        cron_known(tmp)
        cron_invalid(tmp)
        tz_cases = cron_tz(tmp)
        grammar_cases = grammar_differential(tmp)
        grammar_custom(tmp)
        rejects_and_hello(tmp)
    print(f"item13b: {checks} checks, "
          f"{len(failures)} failures; "
          f"cron_cases={cron_cases} brute={brute} "
          f"tz_cases={tz_cases} "
          f"grammar_cases={grammar_cases} "
          f"croniter={CRONITER}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
