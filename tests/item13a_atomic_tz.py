#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche A group 4: atomic write + tz database.

std/atomic_write.nx (Blood fs_ops row) and std/tz.nx
(Blood time rows) against independent oracles:

- Atomic write: a Nox program performs creates,
  overwrites (preserve/explicit mode), binary/large/
  Persian payloads and failure injection (invalid mode,
  directory target, missing parent, parent-is-a-file,
  read-only directory, symlink target). Python verifies
  exact bytes, permission bits, original-preserved on
  every failure, and zero temp-file leaks. A must-use
  Result negative compile check is included.
- TZ: differential against Python zoneinfo (same system
  tzdata, independent implementation) over ~30 zones x
  a global epoch union (1850..2100 grid plus
  transition-adjacent instants t-1/t/t+1 found by
  scanning the oracle, including footer-era 2044-46),
  an all-zones sweep (every available_timezones name
  with a system file, 4 epochs incl. footer era),
  local->UTC gap/overlap/fold/strict cases derived from
  oracle transitions (Tehran, Lord Howe 30m, Chatham
  45m, Apia skipped day, Casablanca, Santiago 24:00
  rule, footer-era New York), next_transition, synthetic
  TZif v1/v4/leap/corrupt files, name-traversal
  rejection, and the embedded fallback subset.

All Nox programs build with ./nxc-self --audit-heap and
must report 0 live blocks. System tzdata is read at
runtime by both sides; nothing is embedded in the tree.
"""
import calendar
import os
import stat
import struct
import subprocess
import sys
import tempfile
import zoneinfo
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
ZONEINFO_ROOT = "/usr/share/zoneinfo"
checks = 0
failure_count = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks, failure_count
    checks += 1
    if not ok:
        failure_count += 1
        if len(failures) < 60:
            failures.append(f"{name}: {detail}")


def build(tmp, name, src):
    p = ROOT / f".item13a_{name}.nx"
    p.write_text(src, encoding="utf-8")
    exe = tmp / name
    try:
        r = subprocess.run(
            [FRONTEND, "build", str(p), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=600,
            cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    return exe if r.returncode == 0 else None


def run_exe(exe, args=(), timeout=300):
    q = subprocess.run([str(exe), *args], capture_output=True,
                       text=True, timeout=timeout)
    check(f"{Path(exe).name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:400]!r} "
          f"out={q.stdout[:400]!r}")
    return q.stdout.strip().splitlines()


def show_lines(ops):
    """Nox statements printing 'label ok err bytes'."""
    out = []
    for label, expr in ops:
        out.append(
            f'if true {{ let r={expr}; let e:int=0; let b:long long=0; '
            f'if r.is_err() {{e=r.unwrap_err();}} '
            f'else {{b=r.unwrap();}} '
            f'print("{label}",r.is_ok(),e,b); }}')
    return "\n".join(out)


# ------------------------------------------------ atomic
def atomic_tests(tmp):
    work = tmp / "atomic"
    work.mkdir()
    (work / "existing.txt").write_bytes(b"old content\n")
    os.chmod(work / "existing.txt", 0o600)
    (work / "explicit.txt").write_bytes(b"old explicit\n")
    os.chmod(work / "explicit.txt", 0o644)
    (work / "dirtarget").mkdir()
    (work / "dirtarget" / "keep.txt").write_bytes(b"keep\n")
    (work / "afile").write_bytes(b"i am a file\n")
    (work / "real.txt").write_bytes(b"real target\n")
    os.symlink("real.txt", work / "link.txt")
    ro = work / "readonly"
    ro.mkdir()
    (ro / "ro.txt").write_bytes(b"ro original\n")
    os.chmod(ro, 0o555)
    d = str(work)
    src = f'''
import "std/atomic_write.nx";
let dir=arg(1);
{show_lines([
    ("create", f'atomic_write_text(concat(dir,"/new.txt"),"fresh\\n",-1)'),
    ("preserve", f'atomic_write_text(concat(dir,"/existing.txt"),"replaced\\n",-1)'),
    ("explicit", f'atomic_write_text(concat(dir,"/explicit.txt"),"mode set\\n",416)'),
    ("execmode", f'atomic_write_text(concat(dir,"/run.sh"),"#!/bin/sh\\n",493)'),
    ("badmode", f'atomic_write_text(concat(dir,"/existing.txt"),"nope",4096)'),
    ("negmode", f'atomic_write_text(concat(dir,"/existing.txt"),"nope",-2)'),
    ("dirtarget", f'atomic_write_text(concat(dir,"/dirtarget"),"nope",-1)'),
    ("missingparent", f'atomic_write_text(concat(dir,"/no/such/file.txt"),"nope",-1)'),
    ("parentisfile", f'atomic_write_text(concat(dir,"/afile/child.txt"),"nope",-1)'),
    ("emptypath", 'atomic_write_text("","nope",-1)'),
    ("trailslash", f'atomic_write_text(concat(dir,"/dirtarget/"),"nope",-1)'),
    ("emptydata", f'atomic_write_bytes(concat(dir,"/empty.bin"),String(),-1)'),
    ("symlink", f'atomic_write_text(concat(dir,"/link.txt"),"through link?\\n",-1)'),
    ("readonly", f'atomic_write_text(concat(dir,"/readonly/ro.txt"),"ro new\\n",-1)'),
    ("persian", f'atomic_write_text(concat(dir,"/persian.txt"),"سلام دنیا\\n",-1)'),
    ("fsyncdir", 'atomic_fsync_dir(dir)'),
    ("fsyncmissing", f'atomic_fsync_dir(concat(dir,"/no-such-dir"))'),
])}
if true {{ let data=String();
   for i in range(0,512) {{ data.append_byte((unsigned char)(i%256)); }}
   let r=atomic_write_bytes(concat(dir,"/binary.bin"),move data,384);
   let e:int=0; if r.is_err() {{e=r.unwrap_err();}}
   print("binary",r.is_ok(),e,r.is_ok()); }}
if true {{ let data=String();
   data.reserve(1048576);
   for i in range(0,1048576) {{ data.append_byte((unsigned char)(i%251)); }}
   let r=atomic_write_preserve(concat(dir,"/large.bin"),move data);
   let e:int=0; let b:long long=0;
   if r.is_err() {{e=r.unwrap_err();}} else {{b=r.unwrap();}}
   print("large",r.is_ok(),e,b); }}
'''
    exe = build(tmp, "atomicprog", src)
    if exe is None:
        os.chmod(ro, 0o755)
        return
    lines = run_exe(exe, [d])
    got = {}
    for line in lines:
        parts = line.split()
        got[parts[0]] = (parts[1] == "true", int(parts[2]),
                         int(parts[3]) if parts[3].lstrip("-").isdigit() else -1)
    is_root = os.geteuid() == 0
    expect_ok = {
        "create": True, "preserve": True, "explicit": True,
        "execmode": True, "badmode": False, "negmode": False,
        "dirtarget": False, "missingparent": False,
        "parentisfile": False, "emptypath": False,
        "trailslash": False, "emptydata": True,
        "symlink": True, "persian": True, "fsyncdir": True,
        "fsyncmissing": False, "binary": True, "large": True,
        # Root ignores directory write permission; the
        # read-only failure is only injectable non-root.
        "readonly": is_root,
    }
    # Root bypasses the read-only directory in the main
    # run; the failure path is injected separately below
    # as user nobody when setpriv is available.
    for label, ok in expect_ok.items():
        check(f"atomic {label} ok={ok}",
              label in got and got[label][0] == ok,
              f"got {got.get(label)}")
    check("atomic badmode errno 22", got["badmode"][1] == 22,
          str(got["badmode"]))
    check("atomic missingparent errno 2",
          got["missingparent"][1] == 2, str(got["missingparent"]))
    check("atomic emptypath errno 22",
          got["emptypath"][1] == 22, str(got["emptypath"]))
    if not is_root:
        check("atomic readonly errno 13",
              got["readonly"][1] == 13, str(got["readonly"]))
    check("atomic large bytes", got["large"][2] == 1048576,
          str(got["large"]))

    def mode_of(p):
        return stat.S_IMODE(os.stat(p).st_mode)

    check("create content+mode",
          (work / "new.txt").read_bytes() == b"fresh\n"
          and mode_of(work / "new.txt") == 0o644)
    # badmode/negmode failures after preserve must not
    # have touched the preserved file.
    check("preserve content+mode 0600 kept",
          (work / "existing.txt").read_bytes() == b"replaced\n"
          and mode_of(work / "existing.txt") == 0o600)
    check("explicit mode 0640",
          (work / "explicit.txt").read_bytes() == b"mode set\n"
          and mode_of(work / "explicit.txt") == 0o640)
    check("exec mode 0755", mode_of(work / "run.sh") == 0o755)
    check("dir target intact",
          (work / "dirtarget" / "keep.txt").read_bytes()
          == b"keep\n")
    check("parent file intact",
          (work / "afile").read_bytes() == b"i am a file\n")
    check("empty file", (work / "empty.bin").read_bytes() == b"")
    check("symlink replaced, target untouched",
          not os.path.islink(work / "link.txt")
          and (work / "link.txt").read_bytes()
          == b"through link?\n"
          and (work / "real.txt").read_bytes()
          == b"real target\n")
    if is_root:
        check("readonly as root wrote through",
              (ro / "ro.txt").read_bytes() == b"ro new\n")
        # Real failure injection as nobody: mkstemp in a
        # 0555 directory must fail EACCES, original intact,
        # no temp leak.
        (ro / "ro.txt").write_bytes(b"ro original\n")
        ro_src = (
            'import "std/atomic_write.nx";\n'
            'let r=atomic_write_text(arg(1),"ro new\\n",-1);\n'
            'let e:int=0; if r.is_err() {e=r.unwrap_err();}\n'
            'print("RO",r.is_ok(),e);\n')
        ro_exe = build(tmp, "roprog", ro_src)
        import shutil as _shutil
        if ro_exe is not None and _shutil.which("setpriv"):
            os.chmod(tmp, 0o755)
            os.chmod(work, 0o755)
            q = subprocess.run(
                ["setpriv", "--reuid=nobody",
                 "--regid=nogroup", "--clear-groups",
                 str(ro_exe), str(ro / "ro.txt")],
                capture_output=True, text=True, timeout=120)
            check("readonly nobody heap-audit",
                  "0 live blocks, 0 live bytes" in q.stderr,
                  q.stderr[:300])
            check("readonly nobody EACCES",
                  q.stdout.strip() == "RO false 13",
                  f"rc={q.returncode} out={q.stdout!r} "
                  f"err={q.stderr[:300]!r}")
            check("readonly nobody original preserved",
                  (ro / "ro.txt").read_bytes()
                  == b"ro original\n")
        else:
            skips.append("readonly-dir failure injection "
                         "(root, no setpriv)")
    else:
        check("readonly original preserved",
              (ro / "ro.txt").read_bytes() == b"ro original\n")
    os.chmod(ro, 0o755)
    check("persian utf8 bytes",
          (work / "persian.txt").read_bytes()
          == "سلام دنیا\n".encode("utf-8"))
    check("binary bytes+mode 0600",
          (work / "binary.bin").read_bytes()
          == bytes(i % 256 for i in range(512))
          and mode_of(work / "binary.bin") == 0o600)
    check("large bytes exact",
          (work / "large.bin").read_bytes()
          == bytes(i % 251 for i in range(1048576)))
    leaked = []
    for dp, _dn, fn in os.walk(work):
        for f in fn:
            if f.startswith("."):
                leaked.append(os.path.join(dp, f))
    check("no temp leaks", leaked == [], str(leaked))

    # Must-use Result: ignoring it must not compile.
    bad = tmp / "mustuse"
    src_bad = ('import "std/atomic_write.nx";\n'
               'atomic_write_text(arg(1),"x",-1);\n'
               'print("ignored");\n')
    p = ROOT / ".item13a_mustuse.nx"
    p.write_text(src_bad)
    try:
        r = subprocess.run(
            [FRONTEND, "build", str(p), "--audit-heap", "-O2",
             "-o", str(bad)],
            capture_output=True, text=True, timeout=600,
            cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    check("must-use Result enforced", r.returncode != 0,
          f"rc={r.returncode} out={r.stdout[:200]}")


# ---------------------------------------------------- tz
ZONES = [
    "Asia/Tehran", "America/New_York", "America/Chicago",
    "America/Santiago", "America/St_Johns", "Europe/London",
    "Europe/Berlin", "Europe/Dublin", "Africa/Casablanca",
    "Africa/Cairo", "Asia/Kathmandu", "Asia/Kabul",
    "Asia/Gaza", "Asia/Almaty", "Australia/Sydney",
    "Australia/Lord_Howe", "Australia/Eucla",
    "Pacific/Chatham", "Pacific/Apia", "Pacific/Kiritimati",
    "Pacific/Niue", "Pacific/Norfolk", "Antarctica/Troll",
    "America/Nuuk", "Asia/Jerusalem", "America/Havana",
    "Pacific/Fiji", "Asia/Beirut", "UTC", "EST5EDT",
]


def oracle_transitions(zone, start_year, end_year):
    """Transition instants by scanning zoneinfo daily and
    bisecting offset/abbrev changes to the second."""
    z = ZoneInfo(zone)
    start = calendar.timegm((start_year, 1, 1, 0, 0, 0))
    end = calendar.timegm((end_year, 1, 1, 0, 0, 0))

    def sig(ts):
        dt = datetime.fromtimestamp(ts, timezone.utc).astimezone(z)
        return (dt.utcoffset(), dt.tzname(), dt.dst())

    out = []
    prev_ts, prev = start, sig(start)
    ts = start + 86400
    while ts <= end:
        cur = sig(ts)
        if cur != prev:
            lo, hi = prev_ts, ts
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if sig(mid) == prev:
                    lo = mid
                else:
                    hi = mid
            out.append(hi)
            prev_ts, prev = hi, sig(hi)
            ts = hi + 86400
        else:
            prev_ts, prev = ts, cur
            ts += 86400
    return out


def epoch_union():
    epochs = set()
    for year in (1850, 1900, 1930, 1950, 1970, 1990, 2000,
                 2010, 2015, 2020, 2022, 2024, 2026, 2030,
                 2037, 2038, 2040, 2050, 2075, 2100):
        for month, day in ((1, 15), (4, 15), (7, 15),
                           (10, 15)):
            epochs.add(calendar.timegm(
                (year, month, day, 12, 0, 0)))
    transitions = 0
    for zone in ZONES:
        for t in (oracle_transitions(zone, 2022, 2027)
                  + oracle_transitions(zone, 2044, 2047)):
            transitions += 1
            epochs.update((t - 1, t, t + 1))
    return sorted(epochs), transitions


def tz_differential_tests(tmp):
    epochs, n_trans = epoch_union()
    pushes = "\n".join(f"epochs.push({e});" for e in epochs)
    zone_blocks = []
    for zone in ZONES:
        zone_blocks.append(f'''
if true {{ let zr=tz_load("{zone}");
   if zr.is_err() {{ print("LOADERR","{zone}",zr.unwrap_err()); }}
   else {{
     let z=zr.take();
     print("LOAD","{zone}",z.source,z.version,
           z.transition_count(),z.type_count());
     for i in range(0,epochs.length()) {{
       let e=epochs.at(i);
       let local=z.utc_to_local(e);
       let ab=z.abbrev_at(local.abbrev_off);
       print("Z","{zone}",e,local.year,local.month,
             local.day,local.hour,local.minute,local.second,
             local.weekday,local.yearday,local.offset,
             local.is_dst,ab.to_string());
     }}
   }} }}''')
    src = ('import "std/tz.nx";\n'
           'let epochs=Vector<long long>();\n'
           + pushes + "\n" + "\n".join(zone_blocks) + "\n")
    exe = build(tmp, "tzdiff", src)
    if exe is None:
        return
    lines = run_exe(exe, timeout=600)
    loads = {}
    rows = {}
    for line in lines:
        parts = line.split()
        if parts[0] == "LOAD":
            loads[parts[1]] = [int(x) for x in parts[2:]]
        elif parts[0] == "LOADERR":
            check(f"load {parts[1]}", False, line)
        elif parts[0] == "Z":
            rows[(parts[1], int(parts[2]))] = parts[3:]
    for zone in ZONES:
        check(f"{zone} loaded from system", zone in loads
              and loads[zone][0] == 1, str(loads.get(zone)))
    compared = 0
    for zone in ZONES:
        z = ZoneInfo(zone)
        for e in epochs:
            dt = datetime.fromtimestamp(
                e, timezone.utc).astimezone(z)
            expected = [
                str(dt.year), str(dt.month), str(dt.day),
                str(dt.hour), str(dt.minute), str(dt.second),
                str(dt.weekday()),
                str(dt.timetuple().tm_yday),
                str(int(dt.utcoffset().total_seconds())),
                "true" if dt.dst() != timedelta(0) else "false",
                dt.tzname(),
            ]
            compared += 1
            check(f"diff {zone} {e}",
                  rows.get((zone, e)) == expected,
                  f"got {rows.get((zone, e))} want {expected}")
    print(f"tz differential: {len(ZONES)} zones x "
          f"{len(epochs)} epochs = {compared} instants, "
          f"{n_trans} oracle transitions bracketed")


def tz_all_zones_tests(tmp):
    names = sorted(
        n for n in zoneinfo.available_timezones()
        if os.path.isfile(os.path.join(ZONEINFO_ROOT, n)))
    epochs = [calendar.timegm((2024, 6, 1, 12, 0, 0)),
              calendar.timegm((2045, 1, 15, 12, 0, 0)),
              calendar.timegm((2045, 7, 15, 12, 0, 0)),
              calendar.timegm((1900, 6, 1, 12, 0, 0))]
    pushes = "\n".join(
        f'names.push("{n}");' for n in names)
    epoch_pushes = "\n".join(
        f"epochs.push({e});" for e in epochs)
    src = f'''
import "std/tz.nx";
let names=Vector<string>();
{pushes}
let epochs=Vector<long long>();
{epoch_pushes}
for i in range(0,names.length()) {{
  let name=names.at(i);
  let zr=tz_load(name);
  if zr.is_err() {{
    print("ERR",name,zr.unwrap_err());
  }} else {{
    let z=zr.take();
    for j in range(0,epochs.length()) {{
      let e=epochs.at(j);
      let info=z.info_at(e);
      let ab=z.abbrev(info);
      print("A",name,e,info.offset,
            info.is_dst,ab.to_string(),z.source);
    }}
  }}
}}
'''
    exe = build(tmp, "tzall", src)
    if exe is None:
        return
    lines = run_exe(exe, timeout=600)
    rows = {}
    for line in lines:
        parts = line.split()
        if parts[0] == "ERR":
            check(f"all-zones load {parts[1]}", False, line)
        else:
            rows[(parts[1], int(parts[2]))] = parts[3:]
    compared = 0
    for name in names:
        z = ZoneInfo(name)
        for e in epochs:
            dt = datetime.fromtimestamp(
                e, timezone.utc).astimezone(z)
            expected = [
                str(int(dt.utcoffset().total_seconds())),
                "true" if dt.dst() != timedelta(0) else "false",
                dt.tzname(), "1",
            ]
            compared += 1
            check(f"all {name} {e}",
                  rows.get((name, e)) == expected,
                  f"got {rows.get((name, e))} want {expected}")
    print(f"tz all-zones: {len(names)} zones x "
          f"{len(epochs)} epochs = {compared} instants")


def local_cases():
    """(zone, y, mo, d, h, mi, s) incl. gaps/overlaps."""
    cases = [
        ("Asia/Tehran", 2022, 3, 22, 0, 30, 0),    # gap
        ("Asia/Tehran", 2022, 9, 22, 23, 30, 0),   # overlap?
        ("Asia/Tehran", 2024, 6, 15, 12, 0, 0),    # unique
        ("America/New_York", 2024, 3, 10, 2, 30, 0),
        ("America/New_York", 2024, 11, 3, 1, 30, 0),
        ("America/New_York", 2045, 3, 12, 2, 30, 0),
        ("America/New_York", 2045, 11, 5, 1, 30, 0),
        ("Australia/Lord_Howe", 2024, 10, 6, 1, 45, 0),
        ("Australia/Lord_Howe", 2024, 4, 7, 1, 45, 0),
        ("Pacific/Chatham", 2024, 9, 29, 3, 0, 0),
        ("Pacific/Chatham", 2024, 4, 7, 3, 30, 0),
        ("Pacific/Apia", 2011, 12, 30, 12, 0, 0),  # skipped day
        ("America/Santiago", 2024, 9, 8, 0, 30, 0),
        ("America/Santiago", 2024, 4, 6, 23, 30, 0),
        ("Europe/London", 2024, 3, 31, 1, 30, 0),
        ("Europe/London", 2024, 10, 27, 1, 30, 0),
        ("Asia/Kathmandu", 1986, 1, 1, 0, 7, 0),   # 15m gap
        ("UTC", 2024, 2, 29, 23, 59, 59),
    ]
    # Casablanca Ramadan transitions 2024, derived from
    # the oracle so the cases are real gap/overlap times.
    for t in oracle_transitions("Africa/Casablanca",
                                2024, 2025):
        z = ZoneInfo("Africa/Casablanca")
        before = datetime.fromtimestamp(
            t - 1, timezone.utc).astimezone(z)
        after = datetime.fromtimestamp(
            t, timezone.utc).astimezone(z)
        # A local time inside the skipped/repeated hour.
        probe = (before.replace(tzinfo=None)
                 + timedelta(minutes=30))
        cases.append(("Africa/Casablanca", probe.year,
                      probe.month, probe.day, probe.hour,
                      probe.minute, probe.second))
        _ = after
    return cases


def expected_local(zone, y, mo, d, h, mi, s):
    z = ZoneInfo(zone)
    naive = datetime(y, mo, d, h, mi, s)
    folds = []
    for fold in (0, 1):
        aware = naive.replace(tzinfo=z, fold=fold)
        folds.append(int(aware.timestamp()))
    if folds[0] == folds[1]:
        return 0, folds
    # Round-trip distinguishes gap from overlap.
    back = datetime.fromtimestamp(
        folds[0], timezone.utc).astimezone(z)
    if back.replace(tzinfo=None) != naive:
        return 1, folds
    return 2, folds


def tz_local_tests(tmp):
    cases = local_cases()
    blocks = []
    for idx, (zone, y, mo, d, h, mi, s) in enumerate(cases):
        blocks.append(f'''
if true {{ let zr=tz_load("{zone}"); let z=zr.take();
   let cls=z.local_classify({y},{mo},{d},{h},{mi},{s});
   let f0=z.local_to_utc({y},{mo},{d},{h},{mi},{s},0);
   let f1=z.local_to_utc({y},{mo},{d},{h},{mi},{s},1);
   let strict=z.local_to_utc_strict({y},{mo},{d},{h},{mi},{s});
   let se:int=0; if strict.is_err() {{se=strict.unwrap_err();}}
   print("L",{idx},cls.unwrap(),f0.unwrap(),f1.unwrap(),
         strict.is_ok(),se); }}''')
    # next_transition + format + fixed + embedded + names
    next_cases = [
        ("America/New_York",
         calendar.timegm((2024, 1, 1, 0, 0, 0))),
        ("Australia/Sydney",
         calendar.timegm((2024, 1, 1, 0, 0, 0))),
        ("Asia/Tehran",
         calendar.timegm((2022, 1, 1, 0, 0, 0))),
        ("Europe/London",
         calendar.timegm((2045, 1, 1, 0, 0, 0))),
        ("America/New_York",
         calendar.timegm((2045, 6, 1, 0, 0, 0))),
        ("UTC", calendar.timegm((2024, 1, 1, 0, 0, 0))),
        ("Asia/Tehran",
         calendar.timegm((2024, 1, 1, 0, 0, 0))),
    ]
    for idx, (zone, epoch) in enumerate(next_cases):
        blocks.append(f'''
if true {{ let zr=tz_load("{zone}"); let z=zr.take();
   let nxt=z.next_transition({epoch});
   if nxt.is_none() {{ print("N",{idx},"none"); }}
   else {{ let t=nxt.unwrap();
     let ab=z.abbrev_at(t.abbrev_off);
     print("N",{idx},t.at,t.offset,t.is_dst,ab.to_string()); }} }}''')
    bad_names = ["../etc/passwd", "/etc/passwd",
                 "Asia//Tehran", "Asia/Tehran/",
                 "Asia/./Tehran", "Asia/../Tehran",
                 ".hidden", "Asia/Teh ran", "Asia\\Tehran",
                 "", "A" * 300, "..", "Asia/.."]
    name_blocks = []
    for idx, name in enumerate(bad_names):
        esc = name.replace("\\", "\\\\")
        name_blocks.append(f'''
if true {{ let r=tz_load("{esc}");
   print("BAD",{idx},tz_name_valid("{esc}"),
         r.is_err(),r.unwrap_err()); }}''')
    src = f'''
import "std/tz.nx";
{"".join(blocks)}
{"".join(name_blocks)}
if true {{ let names=tz_embedded_names();
   print("EMBNAMES",names.length(),names.at(4)); }}
if true {{ let r=tz_load_from("Asia/Tehran","");
   let z=r.take();
   let ab=z.abbrev_at_epoch(1650000000);
   print("EMB","Asia/Tehran",z.source,
         z.offset_at(1650000000),ab.to_string(),
         z.transition_count()); }}
if true {{ let r=tz_load_from("America/New_York","");
   print("EMBMISS",r.is_err(),r.unwrap_err()); }}
if true {{ let z=tz_fixed("Custom/IST",19800,String.from("IST"),false);
   let nxt=z.next_transition(0);
   let cls=z.local_classify(2024,1,1,5,30,0);
   let utc=z.local_to_utc(2024,1,1,5,30,0,0);
   print("FIXED",z.source,z.offset_at(0),nxt.is_none(),
         cls.unwrap(),utc.unwrap()); }}
if true {{ let a=tz_format_offset(0);
   let b=tz_format_offset(12600);
   let c=tz_format_offset(-14400);
   let d=tz_format_offset(12344);
   let e=tz_format_offset(20700);
   print("FMT",a.to_string(),b.to_string(),c.to_string(),
         d.to_string(),e.to_string()); }}
if true {{ let r=tz_parse("Junk",String.from("not a tzif file at all......"));
   print("JUNK",r.is_err(),r.unwrap_err()); }}
if true {{ let zr=tz_load("America/Santiago"); let z=zr.take();
   print("VER","America/Santiago",z.version,z.source); }}
'''
    exe = build(tmp, "tzlocal", src)
    if exe is None:
        return
    lines = run_exe(exe)
    by_tag = {}
    for line in lines:
        parts = line.split()
        by_tag.setdefault(parts[0], []).append(parts[1:])
    for idx, case in enumerate(cases):
        kind, folds = expected_local(*case)
        row = [r for r in by_tag.get("L", [])
               if int(r[0]) == idx]
        expected = [str(idx), str(kind), str(folds[0]),
                    str(folds[1]),
                    "true" if kind == 0 else "false",
                    "0" if kind == 0 else "1"]
        check(f"local {case}", row == [expected],
              f"got {row} want {expected}")
    for idx, (zone, epoch) in enumerate(next_cases):
        row = [r for r in by_tag.get("N", [])
               if int(r[0]) == idx][0]
        # Oracle: first transition after epoch by scan.
        year = datetime.fromtimestamp(
            epoch, timezone.utc).year
        found = [t for t in oracle_transitions(
            zone, year, year + 3) if t > epoch]
        if zone == "Asia/Tehran" and epoch > calendar.timegm(
                (2023, 1, 1, 0, 0, 0)):
            # Explicit table ends in a no-op 2038 placeholder
            # transition (same offset/abbrev); the oracle
            # scan sees no change. Assert the placeholder
            # explicitly instead of pretending none.
            check("next Tehran placeholder",
                  row[1] == "2147483647" and row[2] == "12600",
                  str(row))
            continue
        if not found:
            check(f"next {zone} none", row[1] == "none",
                  str(row))
        else:
            t = found[0]
            dt = datetime.fromtimestamp(
                t, timezone.utc).astimezone(ZoneInfo(zone))
            expected = [str(idx), str(t),
                        str(int(dt.utcoffset()
                                .total_seconds())),
                        "true" if dt.dst() != timedelta(0)
                        else "false", dt.tzname()]
            check(f"next {zone} {epoch}", row == expected,
                  f"got {row} want {expected}")
    for idx, name in enumerate(bad_names):
        row = [r for r in by_tag.get("BAD", [])
               if int(r[0]) == idx]
        check(f"bad name {name!r}",
              row == [[str(idx), "false", "true", "22"]],
              str(row))
    check("embedded names",
          by_tag.get("EMBNAMES") == [["6", "Asia/Tehran"]],
          str(by_tag.get("EMBNAMES")))
    check("embedded Tehran fixed +0330 source 2",
          by_tag.get("EMB") == [["Asia/Tehran", "2",
                                 "12600", "+0330", "0"]],
          str(by_tag.get("EMB")))
    check("embedded miss err 2",
          by_tag.get("EMBMISS") == [["true", "2"]],
          str(by_tag.get("EMBMISS")))
    check("fixed zone",
          by_tag.get("FIXED") == [["3", "19800", "true",
                                   "0", "1704067200"]],
          str(by_tag.get("FIXED")))
    check("format offset",
          by_tag.get("FMT") == [["+00:00", "+03:30",
                                 "-04:00", "+03:25:44",
                                 "+05:45"]],
          str(by_tag.get("FMT")))
    check("junk parse err 22",
          by_tag.get("JUNK") == [["true", "22"]],
          str(by_tag.get("JUNK")))
    check("Santiago v3 system",
          by_tag.get("VER") == [["America/Santiago",
                                 "3", "1"]],
          str(by_tag.get("VER")))


def tzif_bytes(version, transitions, types, chars,
               footer=b"", leap=()):
    """Build a TZif file. types: (offset,is_dst,abbr_off).
    transitions: (at,type_index)."""
    def header(ver_byte, timecnt):
        return (b"TZif" + ver_byte + b"\x00" * 15
                + struct.pack(">6I", 0, 0, len(leap),
                              timecnt, len(types),
                              len(chars)))
    def block(wide):
        out = b""
        for at, _idx in transitions:
            out += struct.pack(">q" if wide else ">i", at)
        out += bytes(idx for _at, idx in transitions)
        for offset, is_dst, abbr in types:
            out += struct.pack(">lbb", offset, is_dst, abbr)
        out += chars
        for leap_at, correction in leap:
            out += struct.pack(">qi" if wide else ">ii",
                               leap_at, correction)
        return out
    if version == 1:
        return header(b"\x00", len(transitions)) + block(False)
    ver_byte = str(version).encode()
    return (header(ver_byte, len(transitions)) + block(False)
            + header(ver_byte, len(transitions)) + block(True)
            + (b"\n" + footer + b"\n" if footer else b""))


def tz_synthetic_tests(tmp):
    root = tmp / "tzroot"
    (root / "Test").mkdir(parents=True)
    chars = b"AAA\x00BBB\x00"
    # v1: AAA +01:00 standard, BBB +02:00 DST from t=100000.
    (root / "Test" / "V1").write_bytes(tzif_bytes(
        1, [(100000, 1)], [(3600, 0, 0), (7200, 1, 4)],
        chars))
    # v4 with footer DST rules (EST5EDT shape, Jn form).
    (root / "Test" / "V4").write_bytes(tzif_bytes(
        4, [(100000, 1)], [(-18000, 0, 0), (-14400, 1, 4)],
        b"EST\x00EDT\x00", footer=b"EST5EDT,J96,J305"))
    # v2 with leap-second records (counted, not applied).
    (root / "Test" / "Leap").write_bytes(tzif_bytes(
        2, [], [(0, 0, 0)], b"UTC\x00",
        footer=b"UTC0", leap=[(78796800, 1), (94694401, 2)]))
    good = tzif_bytes(2, [(100000, 1)],
                      [(3600, 0, 0), (7200, 1, 4)], chars,
                      footer=b"AAA-1BBB,M3.2.0,M11.1.0")
    (root / "Test" / "Good").write_bytes(good)
    (root / "Test" / "BadMagic").write_bytes(
        b"XXXX" + good[4:])
    (root / "Test" / "Truncated").write_bytes(good[:60])
    (root / "Test" / "BadType").write_bytes(tzif_bytes(
        2, [(100000, 7)], [(3600, 0, 0)], chars))
    (root / "Test" / "Decreasing").write_bytes(tzif_bytes(
        2, [(200000, 0), (100000, 0)], [(3600, 0, 0)],
        chars))
    (root / "Test" / "BadFooter").write_bytes(tzif_bytes(
        2, [], [(3600, 0, 0)], chars, footer=b"!!!"))
    (root / "Test" / "BadAbbrev").write_bytes(tzif_bytes(
        2, [], [(3600, 0, 99)], chars))
    names = ["V1", "V4", "Leap", "Good", "BadMagic",
             "Truncated", "BadType", "Decreasing",
             "BadFooter", "BadAbbrev", "Absent"]
    blocks = []
    for name in names:
        blocks.append(f'''
if true {{ let r=tz_load_from("Test/{name}",arg(1));
   if r.is_err() {{ print("S","{name}","err",r.unwrap_err()); }}
   else {{ let z=r.take();
     let ab0=z.abbrev_at_epoch(0);
     let ab1=z.abbrev_at_epoch(200000);
     let ab2=z.abbrev_at_epoch(2380000000);
     print("S","{name}","ok",z.version,z.source,
           z.leap_count,z.transition_count(),
           z.offset_at(0),ab0.to_string(),
           z.offset_at(200000),ab1.to_string(),
           z.offset_at(2380000000),ab2.to_string(),
           z.is_dst_at(2380000000)); }} }}''')
    src = 'import "std/tz.nx";\n' + "\n".join(blocks) + "\n"
    exe = build(tmp, "tzsynth", src)
    if exe is None:
        return
    lines = run_exe(exe, [str(root)])
    rows = {}
    for line in lines:
        parts = line.split()
        rows[parts[1]] = parts[2:]
    check("synthetic v1",
          rows.get("V1") == ["ok", "1", "1", "0", "1",
                             "3600", "AAA", "7200", "BBB",
                             "7200", "BBB", "true"],
          str(rows.get("V1")))
    # V4 footer Jn rules: 2045-06-02 is DST (EDT -4).
    check("synthetic v4 footer",
          # epoch 200000 is past the last explicit
          # transition, so the footer (January = EST)
          # governs, not the explicit EDT type.
          rows.get("V4") == ["ok", "4", "1", "0", "1",
                             "-18000", "EST", "-18000",
                             "EST", "-14400", "EDT",
                             "true"],
          str(rows.get("V4")))
    check("synthetic leap counted not applied",
          rows.get("Leap") == ["ok", "2", "1", "2", "0",
                               "0", "UTC", "0", "UTC",
                               "0", "UTC", "false"],
          str(rows.get("Leap")))
    check("synthetic good footer DST 2045",
          rows.get("Good") == ["ok", "2", "1", "0", "1",
                               "3600", "AAA", "3600", "AAA",
                               "7200", "BBB", "true"],
          str(rows.get("Good")))
    for name in ("BadMagic", "Truncated", "BadType",
                 "Decreasing", "BadFooter", "BadAbbrev"):
        check(f"synthetic {name} rejected err 22",
              rows.get(name) == ["err", "22"],
              str(rows.get(name)))
    check("synthetic absent err 2",
          rows.get("Absent") == ["err", "2"],
          str(rows.get("Absent")))


def main():
    if not os.path.isfile(os.path.join(
            ZONEINFO_ROOT, "Asia/Tehran")):
        print("SKIP system tzdata absent at "
              f"{ZONEINFO_ROOT}")
        return 0
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        atomic_tests(tmp)
        tz_differential_tests(tmp)
        tz_all_zones_tests(tmp)
        tz_local_tests(tmp)
        tz_synthetic_tests(tmp)
    for name in skips:
        print(f"SKIP {name}")
    for failure in failures:
        print(f"FAIL {failure}")
    if failure_count:
        print(f"item13a_atomic_tz: {checks} checks, "
              f"{failure_count} failures, "
              f"{len(skips)} skipped")
        return 1
    print(f"item13a_atomic_tz: {checks} PASS, 0 FAIL, "
          f"{len(skips)} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
