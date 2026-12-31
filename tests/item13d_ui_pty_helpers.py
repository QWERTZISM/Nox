# SPDX-License-Identifier: MIT
"""Helpers for tests/item13d_ui_pty.py: Nox fixture
programs, PATH stub tools, and the pty driver,
split out for the 1200-line cap."""
import fcntl
import os
import pty
import re
import select
import struct
import termios
import time
from pathlib import Path

ESC = b"\x1b"
STRIP_RE = re.compile(
    rb"\x1b\[[0-?]*[ -/]*[@-~]"
    rb"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
    rb"|\x1b[PX^_][^\x1b]*(?:\x1b\\)"
    rb"|\x1b[ -/]*[0-~]")


def strip_ansi(data):
    return STRIP_RE.sub(b"", data)


def parse_kv(out):
    result = {}
    for line in out.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip()
    return result


PTY_SRC = r'''
import "std/pty.nx";
function emit(name:string,value:long long):void {
    let line=String.from(name);
    line.append("=");
    line.append_i64(value);
    print(line.to_string());
}
function emit_text(name:string,value:String):void {
    let line=String.from(name);
    line.append("=");
    line.append_owned(move value);
    print(line.to_string());
}
function collect(fd:int):String {
    let out=String();
    let guard=0;
    while guard<300 {
        let r=ptyi_read(fd,100);
        if r.is_err() {
            let code=r.take_err();
            break;
        }
        let chunk=r.take();
        if chunk.eof {break;}
        out.append_owned(chunk.data.clone());
        guard=guard+1;
    }
    return move out;
}
// Read until needle appears or the guard expires.
function read_until(fd:int,needle:string)
        :String {
    let out=String();
    let guard=0;
    while guard<100 {
        if out.find_owned(String.from(needle),0)>=0 {
            break;
        }
        let r=ptyi_read(fd,100);
        if r.is_err() {
            let code=r.take_err();
            break;
        }
        let chunk=r.take();
        if chunk.eof {break;}
        out.append_owned(chunk.data.clone());
        guard=guard+1;
    }
    return move out;
}
function argv_of(a:string,b:string,c:string)
        :Vector<String> {
    let argv=Vector<String>();
    argv.push(String.from(a));
    if len(b)>0 {argv.push(String.from(b));}
    if len(c)>0 {argv.push(String.from(c));}
    return move argv;
}

// ---- pure status decoding ----
emit("status_exit0",pty_status_exit_code(0));
emit("status_exit7",pty_status_exit_code(7*256));
emit("status_sig9",pty_status_exit_code(9));
emit("status_sig15",pty_status_exit_code(15));

// ---- pair: echo, winsize, resize ----
let pair_result=pty_open_pair(24,80);
if pair_result.is_err() {
    emit("pair_err",(long long)pair_result.take_err());
} else {
    let pair=pair_result.take();
    let name=pair.name();
    let name_ok:long long=0;
    if name.starts_with_text("/dev/pts/") {name_ok=1;}
    emit("pair_name_ok",name_ok);
    let size_result=pair.size();
    let size=size_result.take();
    emit("pair_rows",size.rows);
    emit("pair_cols",size.cols);
    let echo_result=pty_echo_enabled(pair.slave());
    let echo_on:long long=0;
    if echo_result.is_ok() {
        if echo_result.take() {echo_on=1;}
    } else {
        let code=echo_result.take_err();
    }
    emit("pair_echo_on",echo_on);
    // Cooked echo: write to master, read echo back.
    let wrote=pair.write_master(String.from("abc\n"));
    emit("pair_write",wrote.take());
    let echo_read=pair.read_master(1000);
    let echo_chunk=echo_read.take();
    emit_text("pair_echo_text",
        echo_chunk.data.clone());
    // Drain the slave side input.
    let slave_read=pair.read_slave(1000);
    let slave_chunk=slave_read.take();
    emit_text("pair_slave_text",
        slave_chunk.data.clone());
    // Echo off: no echo, input still arrives.
    let set_off=pair.set_echo(false);
    emit("pair_set_echo_off",set_off.take());
    let wrote2=pair.write_master(String.from("xyz\n"));
    emit("pair_write2",wrote2.take());
    let noecho=pair.read_master(300);
    let noecho_chunk=noecho.take();
    emit("pair_noecho_len",noecho_chunk.data.length());
    let slave_read2=pair.read_slave(1000);
    let slave_chunk2=slave_read2.take();
    emit_text("pair_slave_text2",
        slave_chunk2.data.clone());
    let set_on=pair.set_echo(true);
    emit("pair_set_echo_on",set_on.take());
    // Resize.
    let resized=pair.resize(30,100);
    emit("pair_resize",resized.take());
    let size2_result=pair.size();
    let size2=size2_result.take();
    emit("pair_rows2",size2.rows);
    emit("pair_cols2",size2.cols);
    let bad_resize=pair.resize(0,100);
    emit("pair_bad_resize_err",(long long)bad_resize.take_err());
    pair.close_all();
}
let bad_pair=pty_open_pair(0,80);
emit("bad_pair_err",(long long)bad_pair.take_err());

// ---- spawn: output, size, exit code ----
let spawned=pty_spawn(argv_of("/bin/sh","-c",
    "echo hello-pty; stty size; exit 7"),24,80);
if spawned.is_err() {
    emit("spawn_err",(long long)spawned.take_err());
} else {
    let child=spawned.take();
    emit("spawn_pid_pos",
        (long long)(child.pid()>0));
    let out=collect(child.master());
    emit_text("spawn_out",move out);
    let waited=child.wait(5000);
    emit("spawn_exit",waited.take());
    emit("spawn_exited",
        (long long)child.exited());
    emit("spawn_exit_value",child.exit_code_value());
    let late_signal=child.signal(15);
    emit("spawn_late_signal_err",
        (long long)late_signal.take_err());
    child.close();
}
// Missing program: real errno from the error pipe.
let missing=pty_spawn(
    argv_of("/nonexistent/nx-nope","",""),24,80);
emit("missing_err",(long long)missing.take_err());
// Empty argv and NUL argv rejected.
let empty_argv=Vector<String>();
let empty_spawn=pty_spawn(move empty_argv,24,80);
emit("empty_argv_err",(long long)empty_spawn.take_err());
let nul_argv=Vector<String>();
let nul_arg=String.from("/bin/sh");
nul_arg.append_byte(0);
nul_argv.push(move nul_arg);
let nul_spawn=pty_spawn(move nul_argv,24,80);
emit("nul_argv_err",(long long)nul_spawn.take_err());
let bad_size=pty_spawn(argv_of("/bin/sh","",""),0,80);
emit("bad_size_err",(long long)bad_size.take_err());

// ---- spawn_env: cwd + env override ----
let env=Vector<Vector<String>>();
let pair_env=Vector<String>();
pair_env.push(String.from("NX_MARKER"));
pair_env.push(String.from("marker-42"));
env.push(move pair_env);
let env_spawned=pty_spawn_env(argv_of("/bin/sh","-c",
    "echo $NX_MARKER; pwd; echo $TERM"),24,80,
    "/tmp",move env);
if env_spawned.is_err() {
    emit("env_spawn_err",(long long)env_spawned.take_err());
} else {
    let child=env_spawned.take();
    let out=collect(child.master());
    emit_text("env_out",move out);
    let waited=child.wait(5000);
    emit("env_exit",waited.take());
    child.close();
}
let bad_cwd_env=Vector<Vector<String>>();
let bad_cwd=pty_spawn_env(argv_of("/bin/sh","-c",
    "echo never"),24,80,"/nonexistent/nx-dir",
    move bad_cwd_env);
emit("bad_cwd_err",(long long)bad_cwd.take_err());

// ---- interactive resize ----
let shell=pty_spawn(argv_of("/bin/sh","",""),24,80);
if shell.is_err() {
    emit("shell_err",(long long)shell.take_err());
} else {
    let child=shell.take();
    let sent=child.write_text("stty size\n");
    emit("shell_write",sent.take());
    let first=read_until(child.master(),"24 80");
    emit("shell_size1",
        (long long)(first.find_owned(
            String.from("24 80"),0)>=0));
    let resized=child.resize(30,100);
    emit("shell_resize",resized.take());
    let sent2=child.write_text("stty size\n");
    emit("shell_write2",sent2.take());
    let second=read_until(child.master(),"30 100");
    emit("shell_size2",
        (long long)(second.find_owned(
            String.from("30 100"),0)>=0));
    let sent3=child.write_text("exit 3\n");
    emit("shell_write3",sent3.take());
    let waited=child.wait(5000);
    emit("shell_exit",waited.take());
    child.close();
}

// ---- signals and wait timeout ----
let sleeper=pty_spawn(argv_of("/bin/sh","-c",
    "sleep 30"),24,80);
if sleeper.is_err() {
    emit("sleeper_err",(long long)sleeper.take_err());
} else {
    let child=sleeper.take();
    let polled=child.poll_exit();
    emit("sleeper_poll_none",
        (long long)polled.is_none());
    let timed=child.wait(100);
    emit("sleeper_wait_timeout_err",
        (long long)timed.take_err());
    let termed=child.terminate();
    emit("sleeper_terminate",termed.take());
    let waited=child.wait(5000);
    emit("sleeper_exit",waited.take());
    child.close();
}
let sleeper2=pty_spawn(argv_of("/bin/sh","-c",
    "sleep 30"),24,80);
if sleeper2.is_err() {
    emit("sleeper2_err",(long long)sleeper2.take_err());
} else {
    let child=sleeper2.take();
    let killed=child.kill_child();
    emit("sleeper2_kill",killed.take());
    let waited=child.wait(5000);
    emit("sleeper2_exit",waited.take());
    child.close();
}
let bad_signal_child=pty_spawn(argv_of("/bin/sh","-c",
    "sleep 30"),24,80);
if bad_signal_child.is_err() {
    emit("bad_signal_err",(long long)bad_signal_child.take_err());
} else {
    let child=bad_signal_child.take();
    let bad=child.signal(0);
    emit("bad_signal0_err",(long long)bad.take_err());
    let bad2=child.signal(99);
    emit("bad_signal99_err",(long long)bad2.take_err());
    let killed=child.kill_child();
    emit("bad_signal_kill",killed.take());
    let waited=child.wait(5000);
    emit("bad_signal_exit",waited.take());
    child.close();
}
'''

UI_SRC = r'''
import "std/ui_host.nx";
function emit(name:string,value:long long):void {
    let line=String.from(name);
    line.append("=");
    line.append_i64(value);
    print(line.to_string());
}
function emit_result(name:string,
        result:Result<long long,int>):void {
    if result.is_ok() {
        emit(name,result.take());
    } else {
        let line=String.from(name);
        line.append("=err:");
        line.append_i64((long long)result.take_err());
        print(line.to_string());
    }
}
let mode=arg(1);
if mode=="pure" {
    let urls=Vector<string>();
    urls.push("https://example.com/x?y=1");
    urls.push("http://example.com");
    urls.push("mailto:user@example.com");
    urls.push("javascript:alert(1)");
    urls.push("file:///etc/passwd");
    urls.push("data:text/html,hi");
    urls.push("-https://example.com");
    urls.push("https://exa mple.com");
    urls.push("https:example.com");
    urls.push("//example.com");
    urls.push("example.com");
    urls.push("");
    urls.push("HTTPS://EXAMPLE.COM/x");
    for i in range(0,urls.length()) {
        emit("url", (long long)ui_url_allowed(
            urls.at(i)));
    }
    let scheme=ui_url_scheme("HTTPS://example.com");
    print(scheme.to_string());
    emit("scheme_dark",ui_parse_color_scheme(
        String.from("'prefer-dark'")));
    emit("scheme_light",ui_parse_color_scheme(
        String.from("'prefer-light'")));
    emit("scheme_default",ui_parse_color_scheme(
        String.from("'default'")));
    emit("theme_dark",(long long)
        ui_parse_gtk_theme_dark(
            String.from("'Yaru-dark'")));
    emit("theme_light",(long long)
        ui_parse_gtk_theme_dark(
            String.from("'Yaru'")));
    emit("tray_supported",
        (long long)ui_tray_supported());
    emit_result("tray_tooltip",
        ui_tray_set_tooltip("hi"));
    emit_result("tray_icon",ui_tray_set_icon("i.png"));
    let caps=ui_host_capabilities();
    print(caps.to_string());
    let status=ui_tray_status();
    print(status.to_string());
}
if mode=="tools" {
    emit_result("notify",ui_notify(
        "Title \"; rm -rf / #",
        "Body $(touch /tmp/nx-ui-pwned) `id`"));
    emit_result("notify_urgent",ui_notify_app(
        "MyApp","Heads up","", "critical",5000));
    emit_result("notify_empty_title",
        ui_notify("","body"));
    emit_result("notify_bad_urgency",
        ui_notify_app("A","T","B","bogus",-1));
    emit_result("open_url",ui_open_url(
        "https://example.com/a?b=$(touch${IFS}/tmp/x)"));
    emit_result("open_url_bad",ui_open_url(
        "javascript:alert(1)"));
    emit_result("open_file",ui_open_file(
        "/tmp/some file;rm.txt"));
    emit_result("open_file_dash",ui_open_file("-rf"));
    emit_result("dark",ui_dark_mode());
    emit_result("clip_set",
        ui_clipboard_set_external(
            String.from("clip text 42")));
    let got=ui_clipboard_get_external();
    if got.is_ok() {
        let text=got.take();
        let line=String.from("clip_get=");
        line.append_owned(move text);
        print(line.to_string());
    } else {
        emit("clip_get_err",(long long)got.take_err());
    }
}
if mode=="dark" {
    emit_result("dark",ui_dark_mode());
}
if mode=="notify" {
    emit_result("notify",ui_notify(
        "Title \"; rm -rf / #",
        "Body $(touch /tmp/nx-ui-pwned) `id`"));
}
if mode=="clip" {
    emit_result("clip_set",
        ui_clipboard_set_external(
            String.from("clip stdin text")));
    let got=ui_clipboard_get_external();
    if got.is_ok() {
        let text=got.take();
        let line=String.from("clip_get=");
        line.append_owned(move text);
        print(line.to_string());
    } else {
        emit("clip_get_err",(long long)got.take_err());
    }
}
'''

UI_X11_SRC = r'''
import "std/ui_host.nx";
let mode=arg(1);
let opened=ui_host_open(arg(2));
if opened.is_err() {
    print("open-err");
    print(opened.take_err());
    set_exit_code(1);
} else {
    let session=opened.take();
    if mode=="owner" {
        let set=session.clipboard_set(
            "سلام clipboard 42");
        print(set.is_ok(),flush=true);
        print(session.clipboard_owned(),flush=true);
        let setp=session.clipboard_set_primary(
            "primary text");
        print(setp.is_ok(),flush=true);
        let pumped=session.pump(5000);
        if pumped.is_ok() {
            print(pumped.take());
        } else {
            print(pumped.take_err());
        }
    }
    if mode=="getter" {
        let got=session.clipboard_get(3000);
        if got.is_ok() {
            let text=got.take();
            print(text.to_string());
        } else {
            print("get-err");
            print(got.take_err());
            set_exit_code(1);
        }
        let prim=session.clipboard_get_primary(3000);
        if prim.is_ok() {
            let text=prim.take();
            print(text.to_string());
        } else {
            print("prim-err");
            print(prim.take_err());
            set_exit_code(1);
        }
    }
    if mode=="noowner" {
        let got=session.clipboard_get(800);
        print(got.is_err());
        if got.is_err() {print(got.take_err());}
    }
    session.close();
}
'''


def make_stub(stub_dir, name, body=""):
    """A PATH stub recording argv (one per line) and
    stdin under stub_dir, exiting with the code in
    <name>.exit when present."""
    script = stub_dir / name
    script.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$@" > "{stub_dir}/{name}.argv"\n'
        f'/bin/cat > "{stub_dir}/{name}.stdin"\n'
        + body
        + f'if [ -f "{stub_dir}/{name}.exit" ]; then\n'
        f'  exit "$(/bin/cat "{stub_dir}/{name}.exit")"\n'
        "fi\n"
        "exit 0\n")
    script.chmod(0o755)
    return script


def stub_argv(stub_dir, name):
    path = stub_dir / f"{name}.argv"
    if not path.exists():
        return None
    return path.read_text().splitlines()


def pty_drive(exe, args, steps, rows=24, cols=80):
    """Run exe on a fresh pty; steps is a list of
    (name, bytes-or-callable(master)) actions.
    Returns (chunks dict, status, termios_restored)."""
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ,
                struct.pack("HHHH", rows, cols, 0, 0))
    before = termios.tcgetattr(slave)
    pid = os.fork()
    if pid == 0:
        os.setsid()
        fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
        os.dup2(slave, 0)
        os.dup2(slave, 1)
        os.dup2(slave, 2)
        os.close(master)
        os.close(slave)
        os.execv(str(exe), [Path(exe).name, *args])
    os.close(slave)

    def drain(cap=3.0, quiet=0.4):
        out = b""
        end = time.time() + cap
        quiet_end = time.time() + quiet
        while time.time() < end and time.time() < quiet_end:
            ready, _, _ = select.select(
                [master], [], [], 0.05)
            if ready:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    break
                if not data:
                    break
                out += data
                quiet_end = time.time() + quiet
        return out

    chunks = {}
    chunks["start"] = drain()
    for name, action in steps:
        if callable(action):
            action(master)
        else:
            os.write(master, action)
        chunks[name] = drain()
    status = None
    for _ in range(50):
        wpid, raw = os.waitpid(pid, os.WNOHANG)
        if wpid:
            status = os.waitstatus_to_exitcode(raw)
            break
        time.sleep(0.1)
    if status is None:
        os.kill(pid, 9)
        os.waitpid(pid, 0)
    after = termios.tcgetattr(master)
    os.close(master)
    return chunks, status, before == after
