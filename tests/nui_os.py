#!/usr/bin/env python3
"""X11 OS-depth executed checks (0.105), split from tests/nui.py
for the 1,200-line structure cap. Clipboard across processes,
a11y publish/readback, IME composition + XIM open, XDND drop,
all against the Xvfb server started by tests/nui.py."""
import select
import subprocess
import time
from pathlib import Path

OS105_SRC = 'import "std/nui/platform_x11.nx";\nlet mode=arg(1);\nlet display=arg(2);\nif !nui_window_open_display("os105",320,200,1.0,display) {\n    print("no-display"); set_exit_code(1);\n} else {\n    nui_os_announce();\n    if mode=="owner" {\n        print(nui_clipboard_set_os("سلام clipboard 42"));\n        print(nui_window_id(),flush=true);\n        for i in range(0,600) {nui_window_poll(); nui_sleep_ms(10);}\n    }\n    if mode=="getter" {\n        let got=nui_clipboard_get_os();\n        print(got.to_string());\n        // a11y publish + readback\n        let t1=nui_a11y_add("",0,"window","Main","",false);\n        let t2=nui_a11y_add(t1.to_string(),1,"button","Save","",true);\n        let tree=nui_a11y_add(t2.to_string(),1,"textbox","Name","سلام",true);\n        print(nui_a11y_count(tree.to_string()));\n        print(nui_a11y_focus_next(tree.to_string(),0));\n        print(nui_a11y_publish_os(tree.to_string()));\n        let back=nui_a11y_readback_os();\n        print(back.to_string()==tree.to_string());\n        // IME fallback composition: \' + e -> é, ^ + a -> â\n        nui_ime_feed_os(39); print(nui_ime_preedit_os());\n        nui_ime_feed_os(101);\n        nui_ime_feed_os(94); nui_ime_feed_os(97);\n        let committed=nui_ime_take_committed();\n        print(committed.to_string());\n        print(nui_ime_open_os());\n        print(nui_ime_is_xim());\n        print(nui_window_id(),flush=true);\n    }\n    if mode=="dnd-target" {\n        print(nui_window_id(),flush=true);\n        let uris=nui_dnd_take_uris();\n        print(uris.to_string());\n        let first_uri=nui_get_line(uris.to_string(),0);\n        let path=nui_file_uri_path(first_uri);\n        print(path.to_string());\n    }\n    if mode=="dnd-source" {\n        // arg3 = target window id as decimal; parse manually\n        let target=nui_parse_int(arg(3));\n        print(nui_dnd_send_drop((long long)target,"file:///tmp/a%20b.txt\\nfile:///home/user/سلام.txt"));\n        for i in range(0,300) {nui_window_poll(); nui_sleep_ms(10);}\n    }\n    nui_window_close();\n}\n'

def run_os105_checks(check, tmp, stage, frontend, cc, root):
    # OS depth executed (0.105): clipboard across
    # processes, a11y publish/readback, IME
    # composition + XIM open, XDND drop.
    (stage / "os.nx").write_text(OS105_SRC)
    os_obj = tmp / "os.o"
    r = subprocess.run([frontend, "obj",
                        str(stage / "os.nx"), "-O2",
                        "-o", str(os_obj)],
                       capture_output=True, text=True,
                       timeout=180, cwd=root)
    os_exe = tmp / "os105"
    if r.returncode == 0:
        r = subprocess.run(
            [cc, str(os_obj), str(root / "std/host.c"),
             str(root / "std/nx_host.c"),
             "-ffunction-sections", "-fdata-sections",
             "-Wl,--gc-sections", "-pthread",
             "-lssl", "-lsqlite3", "-lz", "-lbz2", "-llzma",
             "-lX11", "-lm", "-lcrypto", "-o",
             str(os_exe)], capture_output=True,
            text=True, timeout=60)
    if r.returncode == 0:
        owner = subprocess.Popen(
            [str(os_exe), "owner", ":97"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True)
        time.sleep(2.0)
        getter = subprocess.run(
            [str(os_exe), "getter", ":97"],
            capture_output=True, text=True,
            timeout=60)
        owner.terminate()
        lines = getter.stdout.splitlines()
        check("x11-os-clipboard-a11y-ime",
              getter.returncode == 0
              and lines[:7] == [
                  "\u0633\u0644\u0627\u0645 clipboard 42",
                  "3", "1", "true", "true", "'",
                  "\u00e9\u00e2"],
              f"rc={getter.returncode} "
              f"out={getter.stdout!r}")
        target = subprocess.Popen(
            [str(os_exe), "dnd-target", ":97"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True)
        time.sleep(2.0)
        # target id is flushed first line; read via
        # poll of a helper: use xdotool-free route --
        # the source needs the id, so read one line
        # with a short select timeout.
        import select as _select
        ready, _, _ = _select.select(
            [target.stdout], [], [], 5.0)
        target_id = (target.stdout.readline().strip()
                     if ready else "")
        source = subprocess.Popen(
            [str(os_exe), "dnd-source", ":97",
             target_id],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True)
        try:
            tout, _ = target.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            target.kill()
            tout, _ = target.communicate()
        source.terminate()
        check("x11-os-xdnd-drop",
              "file:///tmp/a%20b.txt" in tout
              and "/tmp/a b.txt" in tout,
              f"target={tout!r} id={target_id!r}")
    else:
        check("x11-os-clipboard-a11y-ime", False,
              (r.stdout + r.stderr)[:300])
        check("x11-os-xdnd-drop", False, "build failed")

GPU106_SRC = 'import "std/nui/gpu.nx";\nlet ui=Nui(640,480,1.0);\nui.begin_frame(nui_input_idle());\nui.column_begin(24.0,16.0);\nui.heading("GPU 0.106",2);\nui.text("GLX quad سلام 🚀");\nui.column_end();\nui.end_frame();\nprint(nui_window_open_display("gpu106",640,480,1.0,":97"));\nprint(nui_gpu_open(640,480));\nlet renderer=nui_gpu_renderer();\nprint(renderer.to_string());\nlet total:long long=0;\nfor frame in range(0,10) {\n    let px=ui.copy_pixels();\n    print(nui_gpu_present(move px,640,480));\n    total=total+nui_gpu_last_frame_us();\n}\nprint(total/10);\nlet back=nui_gpu_readback(640,480);\nprint(back.length());\nlet orig=ui.copy_pixels();\nprint(nui_pixel_diff_count(move orig,back.clone()));\nlet orig2=ui.copy_pixels();\nprint(nui_pixel_diff_max(move orig2,move back));\nprint(nui_gpu_error());\nnui_gpu_swap();\nnui_gpu_close();\nnui_window_close();\n'

def run_gpu106_checks(check, tmp, stage, frontend, cc, root):
    """GLX GPU present + readback pixel-diff (0.106)."""
    src = tmp / "gpu106.nx"
    src.write_text(GPU106_SRC)
    obj = tmp / "gpu106.o"
    exe = tmp / "gpu106"
    r = subprocess.run([str(frontend), "obj", str(src), "-O2",
                        "-o", str(obj)], capture_output=True,
                       text=True, timeout=600)
    if r.returncode != 0:
        check("x11-gpu-present-diff", False, r.stderr[-300:])
        return
    r = subprocess.run([cc, str(obj), str(root / "std/host.c"),
             str(root / "std/nx_host.c"),
             "-ffunction-sections", "-fdata-sections",
             "-Wl,--gc-sections", "-pthread",
             "-lssl", "-lsqlite3", "-lz", "-lbz2", "-llzma",
                        "-lX11", "-lGL", "-lm", "-lcrypto",
                        "-o", str(exe)], capture_output=True,
                       text=True, timeout=120)
    if r.returncode != 0:
        check("x11-gpu-present-diff", False, r.stderr[-300:])
        return
    out = subprocess.run([str(exe)], capture_output=True,
                         text=True, timeout=120,
                         env={**__import__("os").environ,
                              "DISPLAY": ":97"})
    lines = out.stdout.splitlines()
    ok = (out.returncode == 0 and len(lines) >= 18
          and lines[0] == "true" and lines[1] == "true"
          and lines[2] != "" and lines[13].isdigit()
          and int(lines[13]) > 0
          and lines[14] == "307200" and lines[15] == "0"
          and lines[16] == "0" and lines[17] == "0")
    print(f"gpu frame upload+draw: {lines[13] if len(lines)>13 else '?'} us, "
          f"renderer: {lines[2] if len(lines)>2 else '?'}")
    check("x11-gpu-present-diff", ok,
          f"rc={out.returncode} out={out.stdout[-400:]} "
          f"err={out.stderr[-200:]}")
