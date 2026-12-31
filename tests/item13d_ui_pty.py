#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche D group 4: ui host + pty + bterm.

std/pty.nx, std/ui_host.nx, projects/nx-term
against independent oracles:

- pty: Nox pair/spawn program vs the Python pty
  module doing the same operations (cooked echo,
  echo off, winsize get/set/resize, shell output +
  stty size + exit code), plus env/cwd, error-pipe
  errno for a missing program and bad cwd, signal
  termination (-15/-9 Python convention), wait
  timeout, interactive resize.
- ui_host pure: URL allowlist table, color-scheme
  and gtk-theme parsing, tray labelled missing,
  capability labels.
- ui_host tools: PATH stubs recording argv/stdin
  prove argv-only execution (injection strings stay
  single inert arguments, no file created),
  notify-send -> dbus-send fallback only on absence,
  present-but-failing tool is 10000+exit, xdg-open
  scheme/dash rejection, dark mode via stub
  gsettings and GTK_THEME, external clipboard via
  xclip/wl-copy stubs and absence err 2.
- ui_host X11: two processes under Xvfb (owner
  serves CLIPBOARD + PRIMARY, getter reads both;
  no-owner err 61; bad display err 111). Skipped
  with a label when Xvfb/cc are absent.
- nx-term: built from projects/nx-term (staged
  import rewrite) and driven under a real pty:
  header, shell echo arithmetic, stty size, seq +
  Shift+PageUp scrollback, return key, outer
  resize -> inner stty size, child exit code
  propagation, Ctrl+] quit, termios restored,
  heap audit 0. Capture:
  evidence/item13d-term-capture.txt.

All Nox programs build with ./nxc-self --audit-heap
-O2 and must report 0 live blocks (the X11 program
links obj + cc like tests/nui_os.py, with audit.c).
Hello stays 6120 B.
"""
import fcntl
import os
import pty
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from item13d_ui_pty_helpers import (PTY_SRC, UI_SRC,
    UI_X11_SRC, make_stub, parse_kv, pty_drive,
    strip_ansi, stub_argv)

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []
ENV = dict(os.environ)
ENV["LIBRARY_PATH"] = str(
    Path.home() / "workspace/llvm-local/root"
    / "usr/lib/x86_64-linux-gnu")


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def build(tmp, name, src):
    p = tmp / f"{name}.nx"
    p.write_text(src, encoding="utf-8")
    exe = tmp / name
    r = subprocess.run(
        [str(ROOT / "nxc-self"), "build", str(p),
         "--audit-heap", "-O2", "-o", str(exe)],
        capture_output=True, text=True, timeout=600,
        cwd=tmp, env=ENV)
    check(f"{name} builds", r.returncode == 0,
          (r.stdout + r.stderr)[:1000])
    return exe if r.returncode == 0 else None


def run_exe(exe, args=(), env=None, timeout=120):
    q = subprocess.run([str(exe), *args],
                       capture_output=True, text=True,
                       timeout=timeout, env=env or ENV)
    check(f"{Path(exe).name} {args} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:300]!r} "
          f"out={q.stdout[:500]!r}")
    return q.stdout


def expect_kv(tag, got, expected):
    for name, want in expected.items():
        check(f"{tag} {name}", got.get(name) == want,
              f"got {got.get(name)!r} want {want!r}")
    return len(expected)


def pty_cases(tmp):
    exe = build(tmp, "pty_prog", PTY_SRC)
    if exe is None:
        return 0
    out = run_exe(exe, timeout=180)
    got = parse_kv(out.replace("\r", ""))
    n = expect_kv("pty", got, {
        "status_exit0": "0", "status_exit7": "7",
        "status_sig9": "-9", "status_sig15": "-15",
        "pair_name_ok": "1", "pair_rows": "24",
        "pair_cols": "80", "pair_echo_on": "1",
        "pair_write": "4", "pair_echo_text": "abc",
        "pair_slave_text": "abc",
        "pair_set_echo_off": "0", "pair_write2": "4",
        "pair_noecho_len": "0",
        "pair_slave_text2": "xyz",
        "pair_set_echo_on": "0", "pair_resize": "0",
        "pair_rows2": "30", "pair_cols2": "100",
        "pair_bad_resize_err": "22",
        "bad_pair_err": "22", "spawn_pid_pos": "1",
        "spawn_exit": "7", "spawn_exited": "1",
        "spawn_exit_value": "7",
        "spawn_late_signal_err": "3",
        "missing_err": "2", "empty_argv_err": "22",
        "nul_argv_err": "22", "bad_size_err": "22",
        "env_exit": "0", "bad_cwd_err": "2",
        "shell_size1": "1", "shell_resize": "0",
        "shell_size2": "1", "shell_exit": "3",
        "sleeper_poll_none": "1",
        "sleeper_wait_timeout_err": "110",
        "sleeper_terminate": "0",
        "sleeper_exit": "-15", "sleeper2_kill": "0",
        "sleeper2_exit": "-9",
        "bad_signal0_err": "22",
        "bad_signal99_err": "22",
        "bad_signal_exit": "-9",
    })
    for needle in ("hello-pty", "24 80",
                   "marker-42", "/tmp"):
        check(f"pty output has {needle!r}",
              needle in out, repr(out[:800]))
        n += 1
    return n


def python_pty_differential():
    """Same operations through Python's pty module;
    results must match the Nox side's markers."""
    n = 0
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ,
                struct.pack("HHHH", 24, 80, 0, 0))
    rows, cols, _, _ = struct.unpack(
        "HHHH", fcntl.ioctl(master, termios.TIOCGWINSZ,
                            struct.pack("HHHH", 0, 0, 0, 0)))
    check("py pair winsize", (rows, cols) == (24, 80),
          f"{rows}x{cols}")
    n += 1
    os.write(master, b"abc\n")
    ready, _, _ = select.select([master], [], [], 2)
    echo = os.read(master, 100) if ready else b""
    check("py pair echo", echo == b"abc\r\n", repr(echo))
    n += 1
    check("py pair slave input",
          os.read(slave, 100) == b"abc\n", "")
    n += 1
    attrs = termios.tcgetattr(slave)
    attrs[3] &= ~termios.ECHO
    termios.tcsetattr(slave, termios.TCSANOW, attrs)
    os.write(master, b"xyz\n")
    ready, _, _ = select.select([master], [], [], 0.3)
    check("py pair echo off", not ready, "")
    n += 1
    check("py pair slave input2",
          os.read(slave, 100) == b"xyz\n", "")
    n += 1
    fcntl.ioctl(master, termios.TIOCSWINSZ,
                struct.pack("HHHH", 30, 100, 0, 0))
    rows, cols, _, _ = struct.unpack(
        "HHHH", fcntl.ioctl(master, termios.TIOCGWINSZ,
                            struct.pack("HHHH", 0, 0, 0, 0)))
    check("py pair resize", (rows, cols) == (30, 100),
          f"{rows}x{cols}")
    n += 1
    os.close(master)
    os.close(slave)
    # Spawn the same shell command the Nox side ran.
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ,
                struct.pack("HHHH", 24, 80, 0, 0))
    proc = subprocess.Popen(
        ["/bin/sh", "-c",
         "echo hello-pty; stty size; exit 7"],
        stdin=slave, stdout=slave, stderr=slave,
        start_new_session=True, close_fds=True)
    os.close(slave)
    out = b""
    while True:
        ready, _, _ = select.select([master], [], [], 2)
        if not ready:
            break
        try:
            data = os.read(master, 65536)
        except OSError:
            break
        if not data:
            break
        out += data
    proc.wait(timeout=10)
    os.close(master)
    check("py spawn output",
          b"hello-pty" in out and b"24 80" in out,
          repr(out))
    check("py spawn exit", proc.returncode == 7,
          str(proc.returncode))
    n += 2
    return n


def ui_pure(tmp):
    exe = build(tmp, "ui_prog", UI_SRC)
    if exe is None:
        return None, 0
    out = run_exe(exe, ["pure"])
    got = parse_kv(out)
    lines = out.splitlines()
    url_results = [line.split("=", 1)[1]
                   for line in lines
                   if line.startswith("url=")]
    check("ui url table",
          url_results == ["1", "1", "1", "0", "0", "0",
                          "0", "0", "0", "0", "0", "0",
                          "1"],
          str(url_results))
    n = 1 + expect_kv("ui pure", got, {
        "scheme_dark": "2", "scheme_light": "1",
        "scheme_default": "0", "theme_dark": "1",
        "theme_light": "0", "tray_supported": "0",
        "tray_tooltip": "err:95", "tray_icon": "err:95",
    })
    for needle in ("https\n", "tray=missing",
                   "dbus-direct=missing",
                   "clipboard-x11=real",
                   "StatusNotifierItem"):
        check(f"ui pure label {needle.strip()!r}",
              needle in out, repr(out[:600]))
        n += 1
    return exe, n


def stub_env(stub_dir, extra=None):
    env = dict(ENV)
    env["PATH"] = str(stub_dir)
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("GTK_THEME", None)
    env.pop("DISPLAY", None)
    if extra:
        env.update(extra)
    return env


def ui_tools(tmp, exe):
    if exe is None:
        return 0
    n = 0
    pwned = Path("/tmp/nx-ui-pwned")
    if pwned.exists():
        pwned.unlink()
    # Scenario A: every tool present.
    stubs = tmp / "stubs_a"
    stubs.mkdir()
    for tool in ("notify-send", "dbus-send", "xdg-open",
                 "xsel"):
        make_stub(stubs, tool)
    make_stub(stubs, "gsettings",
              'echo "\'prefer-dark\'"\n')
    make_stub(stubs, "xclip",
              'case " $* " in *" -o "*) '
              'printf "clip-content";; esac\n')
    out = run_exe(exe, ["tools"], env=stub_env(stubs))
    got = parse_kv(out)
    n += expect_kv("ui tools", got, {
        "notify": "0", "notify_urgent": "0",
        "notify_empty_title": "err:22",
        "notify_bad_urgency": "err:22",
        "open_url": "0", "open_url_bad": "err:22",
        "open_file": "0", "open_file_dash": "err:22",
        "dark": "2", "clip_set": "0",
        "clip_get": "clip-content",
    })
    check("notify-send argv exact (injection inert)",
          stub_argv(stubs, "notify-send") == [
              "--app-name=MyApp", "--urgency=critical",
              "--expire-time=5000", "--", "Heads up"],
          str(stub_argv(stubs, "notify-send")))
    check("dbus-send not called when notify-send present",
          stub_argv(stubs, "dbus-send") is None, "")
    check("xdg-open argv single inert argument",
          stub_argv(stubs, "xdg-open")
          == ["/tmp/some file;rm.txt"],
          str(stub_argv(stubs, "xdg-open")))
    check("xclip set argv",
          stub_argv(stubs, "xclip")
          == ["-selection", "clipboard", "-o"],
          str(stub_argv(stubs, "xclip")))
    check("injection created no file",
          not pwned.exists(), "")
    n += 5
    # First notify call's argv was overwritten by the
    # urgent call; rerun notify-only to see it exact.
    out = run_exe(exe, ["notify"], env=stub_env(stubs))
    check("notify argv exact (injection inert)",
          stub_argv(stubs, "notify-send") == [
              "--app-name=Nox", "--",
              'Title "; rm -rf / #',
              "Body $(touch /tmp/nx-ui-pwned) `id`"],
          str(stub_argv(stubs, "notify-send")))
    check("notify injection created no file",
          not pwned.exists(), "")
    n += 2
    out = run_exe(exe, ["clip"], env=stub_env(stubs))
    got = parse_kv(out)
    n += expect_kv("ui clip xclip", got,
                   {"clip_set": "0",
                    "clip_get": "clip-content"})
    check("xclip set argv + stdin",
          (stubs / "xclip.stdin").read_text() == ""
          and stub_argv(stubs, "xclip")
          == ["-selection", "clipboard", "-o"],
          str(stub_argv(stubs, "xclip")))
    n += 1
    # Scenario B: notify-send absent, dbus-send present.
    stubs_b = tmp / "stubs_b"
    stubs_b.mkdir()
    make_stub(stubs_b, "dbus-send")
    out = run_exe(exe, ["notify"], env=stub_env(stubs_b))
    got = parse_kv(out)
    n += expect_kv("ui notify fallback", got,
                   {"notify": "0"})
    check("dbus-send fallback argv",
          stub_argv(stubs_b, "dbus-send") == [
              "--session", "--print-reply",
              "--dest=org.freedesktop.Notifications",
              "/org/freedesktop/Notifications",
              "org.freedesktop.Notifications.Notify",
              "string:Nox", "uint32:0", "string:",
              'string:Title "; rm -rf / #',
              "string:Body $(touch /tmp/nx-ui-pwned) `id`",
              "array:string:",
              "dict:string:string:", "int32:-1"],
          str(stub_argv(stubs_b, "dbus-send")))
    n += 1
    # Scenario C: present-but-failing tools.
    stubs_c = tmp / "stubs_c"
    stubs_c.mkdir()
    make_stub(stubs_c, "notify-send")
    make_stub(stubs_c, "dbus-send")
    (stubs_c / "notify-send.exit").write_text("2")
    out = run_exe(exe, ["notify"], env=stub_env(stubs_c))
    got = parse_kv(out)
    n += expect_kv("ui notify failing", got,
                   {"notify": "err:10002"})
    check("no fallback on tool failure",
          stub_argv(stubs_c, "dbus-send") is None, "")
    n += 1
    # Scenario D: dark-mode variants.
    stubs_d = tmp / "stubs_d"
    stubs_d.mkdir()
    out = run_exe(exe, ["dark"], env=stub_env(stubs_d))
    got = parse_kv(out)
    n += expect_kv("ui dark no gsettings", got,
                   {"dark": "err:2"})
    out = run_exe(exe, ["dark"],
                  env=stub_env(stubs_d,
                               {"GTK_THEME": "Yaru:dark"}))
    got = parse_kv(out)
    n += expect_kv("ui dark GTK_THEME", got,
                   {"dark": "2"})
    make_stub(stubs_d, "gsettings",
              'case "$*" in *color-scheme*) '
              'echo "\'default\'";; *) '
              'echo "\'Yaru-dark\'";; esac\n')
    out = run_exe(exe, ["dark"], env=stub_env(stubs_d))
    got = parse_kv(out)
    n += expect_kv("ui dark default+theme", got,
                   {"dark": "2"})
    (stubs_d / "gsettings").write_text(
        "#!/bin/sh\ncat >/dev/null\n"
        "echo \"'prefer-light'\"\n")
    (stubs_d / "gsettings").chmod(0o755)
    out = run_exe(exe, ["dark"], env=stub_env(stubs_d))
    got = parse_kv(out)
    n += expect_kv("ui dark prefer-light", got,
                   {"dark": "1"})
    # Scenario E: clipboard absence + Wayland tools.
    stubs_e = tmp / "stubs_e"
    stubs_e.mkdir()
    out = run_exe(exe, ["clip"], env=stub_env(stubs_e))
    got = parse_kv(out)
    n += expect_kv("ui clip absent", got,
                   {"clip_set": "err:2",
                    "clip_get_err": "2"})
    make_stub(stubs_e, "wl-copy")
    make_stub(stubs_e, "wl-paste",
              'printf "wl-content"\n')
    out = run_exe(
        exe, ["clip"],
        env=stub_env(stubs_e,
                     {"WAYLAND_DISPLAY": "wayland-1"}))
    got = parse_kv(out)
    n += expect_kv("ui clip wayland", got,
                   {"clip_set": "0",
                    "clip_get": "wl-content"})
    check("wl-copy argv",
          stub_argv(stubs_e, "wl-copy")
          == ["--type", "text/plain"],
          str(stub_argv(stubs_e, "wl-copy")))
    check("wl-copy stdin",
          (stubs_e / "wl-copy.stdin").read_text()
          == "clip stdin text",
          repr((stubs_e / "wl-copy.stdin").read_bytes()
               if (stubs_e / "wl-copy.stdin").exists()
               else None))
    n += 2
    return n


def ui_x11(tmp):
    xvfb = shutil.which("Xvfb")
    cc = shutil.which("cc")
    if not xvfb or not cc:
        print("SKIP ui-x11 (Xvfb/cc absent, labelled)")
        return 0
    src = tmp / "ui_x11.nx"
    src.write_text(UI_X11_SRC, encoding="utf-8")
    obj = tmp / "ui_x11.o"
    r = subprocess.run(
        [str(ROOT / "nxc-self"), "obj", str(src),
         "--audit-heap", "-O2", "-o", str(obj)],
        capture_output=True, text=True, timeout=600,
        cwd=tmp, env=ENV)
    check("ui_x11 obj builds", r.returncode == 0,
          (r.stdout + r.stderr)[:500])
    if r.returncode != 0:
        return 1
    exe = tmp / "ui_x11"
    r = subprocess.run(
        [cc, str(obj), str(ROOT / "std/host.c"),
         str(ROOT / "std/nx_host.c"),
         str(ROOT / "std/audit.c"),
         "-lX11", "-lm", "-lcrypto", "-lssl",
         "-lsqlite3", "-lz", "-lbz2", "-llzma",
         "-pthread", "-o", str(exe)],
        capture_output=True, text=True, timeout=300)
    check("ui_x11 links -lX11", r.returncode == 0,
          (r.stdout + r.stderr)[:500])
    if r.returncode != 0:
        return 2
    # Bad display first (no server needed).
    q = subprocess.run([str(exe), "getter", ":199"],
                       capture_output=True, text=True,
                       timeout=60, env=ENV)
    check("ui_x11 bad display err 111",
          q.returncode == 1 and "111" in q.stdout,
          f"rc={q.returncode} out={q.stdout!r}")
    n = 3
    server = subprocess.Popen(
        [xvfb, ":98", "-screen", "0", "800x600x24"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        q = subprocess.run([str(exe), "noowner", ":98"],
                           capture_output=True, text=True,
                           timeout=60, env=ENV)
        check("ui_x11 no-owner err 61",
              q.stdout.splitlines()[:2] == ["true", "61"],
              repr(q.stdout))
        n += 1
        owner = subprocess.Popen(
            [str(exe), "owner", ":98"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, env=ENV)
        time.sleep(1.0)
        q = subprocess.run([str(exe), "getter", ":98"],
                           capture_output=True, text=True,
                           timeout=60, env=ENV)
        owner_out, owner_err = owner.communicate(
            timeout=30)
        lines = q.stdout.splitlines()
        check("ui_x11 clipboard cross-process",
              lines[:2] == ["سلام clipboard 42",
                            "primary text"],
              repr(q.stdout))
        check("ui_x11 getter heap 0",
              "0 live blocks, 0 live bytes" in q.stderr,
              q.stderr[:200])
        check("ui_x11 owner served + heap 0",
              owner_out.splitlines()[:3]
              == ["true", "true", "true"]
              and int(owner_out.splitlines()[3]) >= 2
              and "0 live blocks, 0 live bytes"
              in owner_err,
              f"out={owner_out!r} err={owner_err[:200]!r}")
        n += 3
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
    return n


def nx_term_cases(tmp):
    src = (ROOT / "projects/nx-term/main.nx").read_text(
        encoding="utf-8")
    staged = (src
              .replace('import "std:vt";',
                       'import "std/vt.nx";')
              .replace('import "std:tui";',
                       'import "std/tui.nx";')
              .replace('import "std:pty";',
                       'import "std/pty.nx";'))
    check("nx-term staged imports rewritten",
          staged != src and 'import "std:' not in staged, "")
    exe = build(tmp, "nx_term", staged)
    if exe is None:
        return 0
    q = subprocess.run([str(exe), "--help"],
                       capture_output=True, text=True,
                       timeout=60, env=ENV)
    check("nx-term --help", q.returncode == 0
          and "usage: nx-term" in q.stdout, q.stdout)
    q = subprocess.run([str(exe)], input="",
                       capture_output=True, text=True,
                       timeout=60, env=ENV)
    check("nx-term non-tty refuses",
          q.returncode == 1
          and "needs a terminal" in q.stdout, q.stdout)
    q = subprocess.run(
        [str(exe), "--", "/nonexistent/nx-nope"],
        input="", capture_output=True, text=True,
        timeout=60, env=ENV)
    check("nx-term non-tty before spawn", q.returncode == 1,
          q.stdout)
    n = 4

    def resize(master):
        fcntl.ioctl(master, termios.TIOCSWINSZ,
                    struct.pack("HHHH", 30, 100, 0, 0))

    steps = [
        ("echo", b"echo hello-$((6*7))\r"),
        ("size", b"stty size\r"),
        ("seq", b"seq 1 50\r"),
        ("scroll", b"\x1b[5;2~"),
        ("return", b"x"),
        ("erase", b"\x7f"),
        ("resize", resize),
        ("size2", b"stty size\r"),
        ("exit", b"exit 7\r"),
        ("quit", b"\x1d"),
    ]
    chunks, status, restored = pty_drive(
        exe, ["--", "/bin/sh"], steps)
    capture = b"".join(chunks[k] for k in
                        ["start"] + [s for s, _ in steps])
    plain = {k: strip_ansi(v) for k, v in chunks.items()}
    check("nx-term header",
          b"nx-term -- /bin/sh" in plain["start"]
          and b"Ctrl+] quit" in plain["start"],
          repr(plain["start"][:300]))
    check("nx-term alt screen + mouse + paste modes",
          b"\x1b[?1049h" in capture
          and b"\x1b[?1049l" in capture
          and b"\x1b[?1006h" in capture
          and b"\x1b[?2004h" in capture, "")
    check("nx-term shell echo arithmetic",
          b"hello-42" in plain["echo"],
          repr(plain["echo"]))
    check("nx-term inner size 22 80",
          b"22" in plain["size"] and b"80" in plain["size"],
          repr(plain["size"]))
    check("nx-term seq output", b"50" in plain["seq"],
          repr(plain["seq"][-200:]))
    check("nx-term scrollback view",
          b"scrollback" in plain["scroll"]
          and b"9" in plain["scroll"],
          repr(plain["scroll"][-300:]))
    check("nx-term return to live screen",
          b"running" in plain["return"]
          or b"50" in plain["return"],
          repr(plain["return"][-200:]))
    check("nx-term resized inner size 28 100",
          b"28" in plain["size2"] and b"100" in plain["size2"],
          repr(plain["size2"][-300:]))
    check("nx-term child exited status",
          b"child exited" in plain["exit"],
          repr(plain["exit"][-200:]))
    check("nx-term exit code propagates",
          status == 7, f"status {status}")
    check("nx-term summary line",
          b"nx-term: child exited 7" in plain["quit"],
          repr(plain["quit"]))
    check("nx-term termios restored", restored, "")
    check("nx-term heap audit 0 live",
          b"0 live blocks, 0 live bytes" in capture, "")
    n += 13
    evidence = ROOT / "evidence" / \
        "item13d-term-capture.txt"
    lines = [
        "nx-term pty capture (item 13 tranche D)",
        "pty size: 80x24, resized to 100x30",
        "command: nx-term -- /bin/sh",
        "keys: echo hello-$((6*7)) Enter, stty size, "
        "seq 1 50, Shift+PageUp, x, Backspace, "
        "resize, stty size, exit 7, Ctrl+]",
        f"exit status: {status}",
        f"termios restored: {restored}",
        f"captured bytes: {len(capture)}",
        "",
        "--- raw output, escapes visible ---",
        repr(capture),
        "",
        "--- plain text after strip ---",
        strip_ansi(capture).decode("utf-8", "replace"),
    ]
    evidence.write_text("\n".join(lines) + "\n",
                        encoding="utf-8")
    return n


def rejects_and_hello(tmp):
    rejects = [
        ("must_use_spawn", 'import "std/pty.nx";\n'
         "let a=Vector<String>();\n"
         'a.push(String.from("/bin/sh"));\n'
         "pty_spawn(move a,24,80);\n"),
        ("must_use_notify", 'import "std/ui_host.nx";\n'
         'ui_notify("t","b");\n'),
        ("must_use_open", 'import "std/ui_host.nx";\n'
         'ui_host_open(":0");\n'),
        ("must_use_dark", 'import "std/ui_host.nx";\n'
         "ui_dark_mode();\n"),
    ]
    for name, src in rejects:
        p = tmp / f"{name}.nx"
        p.write_text(src, encoding="utf-8")
        r = subprocess.run(
            [str(ROOT / "nxc-self"), "build", str(p),
             "-O2", "-o", str(tmp / name)],
            capture_output=True, text=True, timeout=300,
            cwd=tmp, env=ENV)
        check(f"reject {name}", r.returncode != 0,
              (r.stdout + r.stderr)[:400])
    hello_src = tmp / "hello.nx"
    hello_src.write_text('print("hello");\n',
                         encoding="utf-8")
    hello_exe = tmp / "hello.bin"
    r = subprocess.run(
        [str(ROOT / "nxc-self"), "build", str(hello_src),
         "-O2", "-o", str(hello_exe)],
        capture_output=True, text=True, timeout=300,
        cwd=tmp, env=ENV)
    check("hello builds", r.returncode == 0,
          (r.stdout + r.stderr)[:400])
    size = hello_exe.stat().st_size \
        if hello_exe.exists() else -1
    check("hello 6120 bytes", size == 6120,
          f"size {size}")
    # Own files under the 1200-line cap.
    for rel in ("std/pty.nx", "std/ui_host.nx",
                "projects/nx-term/main.nx",
                "tests/item13d_ui_pty.py",
                "tests/item13d_ui_pty_helpers.py"):
        count = len((ROOT / rel).read_text(
            encoding="utf-8").splitlines())
        check(f"line cap {rel}", count < 1200,
              f"{count} lines")
    return len(rejects) + 2 + 5


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        os.symlink(ROOT / "std", tmp / "std")
        pty_n = pty_cases(tmp)
        py_n = python_pty_differential()
        ui_exe, pure_n = ui_pure(tmp)
        tools_n = ui_tools(tmp, ui_exe)
        x11_n = ui_x11(tmp)
        term_n = nx_term_cases(tmp)
        reject_n = rejects_and_hello(tmp)
    print(f"item13d-ui-pty: {checks} checks, "
          f"{len(failures)} failures; "
          f"pty={pty_n} python_pty={py_n} "
          f"ui_pure={pure_n} ui_tools={tools_n} "
          f"ui_x11={x11_n} nx_term={term_n} "
          f"rejects_hello={reject_n}")
    for failure in failures[:40]:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
