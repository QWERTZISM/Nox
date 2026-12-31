#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche C: terminal stack.

std/ansi.nx, std/terminal.nx, std/vt.nx, std/tui.nx
plus the projects/tui-demo app, against independent
oracles:

- ansi: exact byte expectations for SGR (16/256/
  truecolor), cursor, erase, modes, OSC 8/52/title;
  strip differential vs a Python regex oracle;
  char width differential over ALL codepoints vs a
  unicodedata oracle implementing the documented
  policy (combining/Mn/Me + format controls + Hangul
  Jamo = 0, EastAsianWidth W/F = 2, else 1), plus
  Persian/Arabic/CJK/combining string widths.
- terminal: screen buffer ops, diff-encoder exact
  bytes and minimality vs full redraw, input parser
  corpus (keys/mouse SGR/paste/focus/kitty-u/alt/
  ctrl/F-keys/CPR) fed whole and split at every
  byte position.
- vt: curated differential corpus of known escape
  sequences with hand-derived screen/cursor/style/
  reply expectations, plus byte-by-byte feed
  equivalence on a subset. No pyte in this
  environment (checked at runtime, labelled), so
  the corpus expectations are the oracle.
- tui: retained widget tree layout rects, rendered
  snapshots, event dispatch (focus cycle, list,
  input editing, paste, mouse).
- demo: built from projects/tui-demo (staged import
  rewrite, the projects/ convention) and driven
  under a real pty: navigate list, select, Tab,
  type, add item, quit with q; termios restoration
  and heap audit checked; capture written to
  evidence/item13c-tui-capture.txt.

All Nox programs build with ./nxc-self --audit-heap
and must report 0 live blocks. Hello stays 6120 B.
"""
import fcntl
import os
import pty
import re
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from item13c_terminal_helpers import (ESC, HELPERS, INPUT_CASES,
    VT_CASES, parse_kv, strip_oracle, width_oracle,)

try:
    import pyte  # noqa: F401
    PYTE = "available"
except ImportError:
    PYTE = "not importable (labelled, not used)"

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []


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
        cwd=tmp)
    check(f"{name} builds", r.returncode == 0,
          (r.stdout + r.stderr)[:1000])
    return exe if r.returncode == 0 else None


def run_exe(exe, args=(), timeout=300):
    q = subprocess.run([str(exe), *args],
                       capture_output=True, text=True,
                       timeout=timeout)
    check(f"{Path(exe).name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:400]!r} "
          f"out={q.stdout[:400]!r}")
    return q.stdout


def ansi_cases(tmp):
    cases = [
        ("sgr_default", "ansi_sgr(ansi_style_default())",
         ESC + b"[0m"),
        ("sgr_bold_red",
         "ansi_sgr(AnsiStyle(2,0,ansi_attr_bold()))",
         ESC + b"[1;31m"),
        ("sgr_bright_bg",
         "ansi_sgr(AnsiStyle(0,10,0))", ESC + b"[101m"),
        ("sgr_indexed",
         "ansi_sgr(AnsiStyle(17+196,17+240,0))",
         ESC + b"[38;5;196;48;5;240m"),
        ("sgr_rgb",
         "ansi_sgr(AnsiStyle(273+255*65536+128*256,0,"
         "ansi_attr_italic()+ansi_attr_underline()))",
         ESC + b"[3;4;38;2;255;128;0m"),
        ("sgr_attrs",
         "ansi_sgr(AnsiStyle(0,0,255))",
         ESC + b"[1;2;3;4;5;7;8;9m"),
        ("reset", "ansi_reset()", ESC + b"[0m"),
        ("wrap", 'ansi_wrap_text("hi",AnsiStyle(2,0,0))',
         ESC + b"[31mhi" + ESC + b"[0m"),
        ("cursor_to", "ansi_cursor_to(3,7)",
         ESC + b"[3;7H"),
        ("cursor_to_clamp", "ansi_cursor_to(0,-2)",
         ESC + b"[1;1H"),
        ("cursor_up", "ansi_cursor_up(2)", ESC + b"[2A"),
        ("cursor_up_zero", "ansi_cursor_up(0)", b""),
        ("cursor_down", "ansi_cursor_down(1)",
         ESC + b"[1B"),
        ("cursor_fwd", "ansi_cursor_forward(4)",
         ESC + b"[4C"),
        ("cursor_back", "ansi_cursor_back(4)",
         ESC + b"[4D"),
        ("cursor_next", "ansi_cursor_next_line(2)",
         ESC + b"[2E"),
        ("cursor_prev", "ansi_cursor_prev_line(2)",
         ESC + b"[2F"),
        ("cursor_col", "ansi_cursor_column(9)",
         ESC + b"[9G"),
        ("cursor_row", "ansi_cursor_row(9)",
         ESC + b"[9d"),
        ("save", "ansi_save_cursor()", ESC + b"7"),
        ("restore", "ansi_restore_cursor()", ESC + b"8"),
        ("save_sco", "ansi_save_cursor_sco()",
         ESC + b"[s"),
        ("hide", "ansi_cursor_hide()", ESC + b"[?25l"),
        ("show", "ansi_cursor_show()", ESC + b"[?25h"),
        ("clear", "ansi_clear_screen()",
         ESC + b"[2J" + ESC + b"[H"),
        ("scroll_up", "ansi_scroll_up(3)", ESC + b"[3S"),
        ("scroll_down", "ansi_scroll_down(3)",
         ESC + b"[3T"),
        ("ins_lines", "ansi_insert_lines(2)",
         ESC + b"[2L"),
        ("del_lines", "ansi_delete_lines(2)",
         ESC + b"[2M"),
        ("ins_chars", "ansi_insert_chars(2)",
         ESC + b"[2@"),
        ("del_chars", "ansi_delete_chars(2)",
         ESC + b"[2P"),
        ("erase_chars", "ansi_erase_chars(2)",
         ESC + b"[2X"),
        ("scroll_region", "ansi_scroll_region(2,20)",
         ESC + b"[2;20r"),
        ("alt_enter", "ansi_alt_screen_enter()",
         ESC + b"[?1049h"),
        ("alt_leave", "ansi_alt_screen_leave()",
         ESC + b"[?1049l"),
        ("paste_on", "ansi_bracketed_paste(true)",
         ESC + b"[?2004h"),
        ("mouse_on", "ansi_mouse_sgr(true)",
         ESC + b"[?1000h" + ESC + b"[?1002h"
         + ESC + b"[?1006h"),
        ("mouse_off", "ansi_mouse_sgr(false)",
         ESC + b"[?1000l" + ESC + b"[?1002l"
         + ESC + b"[?1006l"),
        ("focus_on", "ansi_focus_events(true)",
         ESC + b"[?1004h"),
        ("app_keys", "ansi_app_cursor_keys(true)",
         ESC + b"[?1h"),
        ("autowrap_off", "ansi_autowrap(false)",
         ESC + b"[?7l"),
        ("insert_mode", "ansi_insert_mode(true)",
         ESC + b"[4h"),
        ("title", 'ansi_osc_title_text("hello")',
         ESC + b"]0;hello\x07"),
        ("title_sanitize",
         'ansi_osc_title(unhex("6107621b63"))',
         ESC + b"]0;abc\x07"),
        ("hyperlink",
         'ansi_hyperlink(String.from("site"),'
         'String.from("https://example.com"))',
         ESC + b"]8;;https://example.com\x07site"
         + ESC + b"]8;;\x07"),
        ("hyperlink_id",
         'ansi_hyperlink_open_id(String.from("x1"),'
         'String.from("https://e.com"))',
         ESC + b"]8;id=x1;https://e.com\x07"),
        ("osc52", 'ansi_osc52_copy(String.from("hello"))',
         ESC + b"]52;c;aGVsbG8=\x07"),
        ("osc52_empty", "ansi_osc52_copy(String())",
         ESC + b"]52;c;\x07"),
    ]
    lines = ['import "std/ansi.nx";', HELPERS]
    for name, expr, _ in cases:
        lines.append(f'emit("{name}",{expr});')
    # Result-returning builders + error paths.
    lines.append(r'''
let shape=ansi_cursor_shape(5);
emit("shape5",shape.take());
let shape_bad=ansi_cursor_shape(9);
emit_num("shape_bad_err",(long long)shape_bad.take_err());
let ed=ansi_erase_display(2);
emit("erase_display2",ed.take());
let ed_bad=ansi_erase_display(4);
emit_num("erase_display_bad",(long long)ed_bad.take_err());
let el=ansi_erase_line(1);
emit("erase_line1",el.take());
let c16=ansi_color_ansi16(15);
emit_num("color_ansi16_15",c16.take());
let c16_bad=ansi_color_ansi16(16);
emit_num("color_ansi16_bad",(long long)c16_bad.take_err());
let c256=ansi_color_indexed(255);
emit_num("color_indexed_255",c256.take());
let crgb=ansi_color_rgb(1,2,3);
emit_num("color_rgb_123",crgb.take());
let crgb_bad=ansi_color_rgb(256,0,0);
emit_num("color_rgb_bad",(long long)crgb_bad.take_err());
emit_num("color_kind_rgb",ansi_color_kind(273+66051));
emit_num("color_value_rgb",ansi_color_value(273+66051));
emit_num("color_kind_bad",ansi_color_kind(-5));
''')
    exe = build(tmp, "ansi_builders", "\n".join(lines))
    if exe is None:
        return 0
    got = parse_kv(run_exe(exe))
    for name, _, expected in cases:
        check(f"ansi {name}",
              got.get(name) == expected.hex(),
              f"got {got.get(name)} want {expected.hex()}")
    extra = {
        "shape5": (ESC + b"[5 q").hex(),
        "shape_bad_err": "22",
        "erase_display2": (ESC + b"[2J").hex(),
        "erase_display_bad": "22",
        "erase_line1": (ESC + b"[1K").hex(),
        "color_ansi16_15": "16",
        "color_ansi16_bad": "22",
        "color_indexed_255": "272",
        "color_rgb_123": str(273 + 65536 + 512 + 3),
        "color_rgb_bad": "22",
        "color_kind_rgb": "3",
        "color_value_rgb": "66051",
        "color_kind_bad": "-1",
    }
    for name, expected in extra.items():
        check(f"ansi {name}", got.get(name) == expected,
              f"got {got.get(name)} want {expected}")
    return len(cases) + len(extra)


def ansi_strip_width(tmp):
    corpus = [
        b"plain text",
        ESC + b"[31mred" + ESC + b"[0m plain",
        ESC + b"[1;38;5;196mX" + ESC + b"[48;2;1;2;3mY",
        ESC + b"]8;;https://example.com\x07link"
        + ESC + b"]8;;\x07",
        ESC + b"]0;title\x07after",
        ESC + b"Pz$rg\x1b\\after",
        ESC + b"_Gq=1\x1b\\after",
        ESC + b"(Babc" + ESC + b"7def" + ESC + b"8",
        b"tab\there\nnewline\x07bell\x00nul\x7fdel",
        "سلام دنیا".encode() + ESC + b"[32m"
        + "中文".encode() + ESC + b"[0m",
        ESC + b"[?1049h" + ESC + b"[2J" + ESC + b"[Hhi",
        b"unterminated" + ESC + b"[31",
        b"lone" + ESC,
        ESC + b"[31m" + "e\u0301".encode() + ESC + b"[0m",
    ]
    lines = ['import "std/ansi.nx";', HELPERS]
    for i, data in enumerate(corpus):
        lines.append(
            f'emit("strip{i}",ansi_strip('
            f'unhex("{data.hex()}")));')
    # String widths: (text, expected) hand-derived
    # from the documented policy.
    widths = [
        ("hello", 5),
        ("سلام", 4),          # Persian, 1 per cp
        ("دنیا", 4),
        ("می‌خواهم", 7),   # ZWNJ is width 0
        ("بِسْم", 3),       # Arabic vowel marks 0
        ("中文测试", 8),       # wide CJK
        ("a中b", 4),
        ("e\u0301", 1),        # combining acute
        ("ＡＢＣ", 6),         # fullwidth
        ("한글", 4),
        ("😀", 2),
        ("a\tb", 2),           # tab counts 0
        ("", 0),
    ]
    for i, (text, _) in enumerate(widths):
        lines.append(
            f'emit_num("width{i}",ansi_width('
            f'unhex("{text.encode().hex()}")));')
    lines.append(r'''
emit_num("width_invalid",ansi_width(unhex("61ff62")));
let strict_ok=ansi_width_strict(unhex("61e4b8ad62"));
emit_num("width_strict_ok",strict_ok.take());
let strict_bad=ansi_width_strict(unhex("61ff"));
emit_num("width_strict_bad",(long long)strict_bad.take_err());
emit("truncate_wide",ansi_truncate(unhex("61e4b8ad62"),2));
emit("truncate_wide2",ansi_truncate(unhex("61e4b8ad62"),3));
emit("pad_right",ansi_pad_right(String.from("hi"),5));
emit("pad_left",ansi_pad_left(String.from("hi"),5));
emit("pad_center",ansi_pad_center(String.from("hi"),6));
emit("trunc_styled",ansi_truncate_styled(
    unhex("1b5b33316d6162636465661b5b306d"),3));
let has_esc=ansi_contains_escape(unhex("1b5b306d"));
let has_esc_num:long long=0;
if has_esc {has_esc_num=1;}
emit_num("contains_esc",has_esc_num);
''')
    exe = build(tmp, "ansi_strip_width", "\n".join(lines))
    if exe is None:
        return 0
    got = parse_kv(run_exe(exe))
    for i, data in enumerate(corpus):
        expected = strip_oracle(data)
        check(f"strip[{i}]",
              got.get(f"strip{i}") == expected.hex(),
              f"got {got.get(f'strip{i}')} "
              f"want {expected.hex()} for {data!r}")
    for i, (text, expected) in enumerate(widths):
        check(f"width {text!r}",
              got.get(f"width{i}") == str(expected),
              f"got {got.get(f'width{i}')} want {expected}")
    extra = {
        "width_invalid": "3",
        "width_strict_ok": "4",
        "width_strict_bad": "22",
        "truncate_wide": b"a ".hex(),
        "truncate_wide2": "a中".encode().hex(),
        "pad_right": b"hi   ".hex(),
        "pad_left": b"   hi".hex(),
        "pad_center": b"  hi  ".hex(),
        "trunc_styled": (ESC + b"[31mabc"
                         + ESC + b"[0m").hex(),
        "contains_esc": "1",
    }
    for name, expected in extra.items():
        check(f"ansi {name}", got.get(name) == expected,
              f"got {got.get(name)} want {expected}")
    return len(corpus) + len(widths) + len(extra)


def ansi_width_all(tmp):
    src = r'''
import "std/ansi.nx";
let out=String();
for cp in range(0,1114112) {
    out.append_byte((unsigned char)(
        48+ansi_char_width(cp)));
    if out.length()>=65536 {
        print(out.to_string());
        out.clear();
    }
}
if out.length()>0 {print(out.to_string());}
'''
    exe = build(tmp, "ansi_width_all", src)
    if exe is None:
        return 0
    got = run_exe(exe).replace("\n", "")
    expected = "".join(str(width_oracle(cp))
                       for cp in range(0x110000))
    check("width all codepoints (UCD "
          + unicodedata.unidata_version + ")",
          got == expected,
          f"len got {len(got)} want {len(expected)}; "
          + next((f"first diff cp {i:#x} got {g} "
                  f"want {w}"
                  for i, (g, w) in enumerate(
                      zip(got, expected)) if g != w),
                 ""))
    return 0x110000


def terminal_input(tmp):
    lines = ['import "std/terminal.nx";', HELPERS, r'''
function describe_all(events:Vector<TermEvent>):String {
    let out=String();
    let first=true;
    while events.length()>0 {
        let event=events.remove(0);
        if !first {out.append(",");}
        first=false;
        let text=event.describe();
        out.append_owned(move text);
    }
    return move out;
}
function case_result(data:String):String {
    let parser=TermInputParser();
    let events=parser.feed(data.clone());
    let flushed=parser.flush();
    events.extend(move flushed);
    let whole=describe_all(move events);
    // Split at every byte position must agree.
    let splits_ok:long long=1;
    for at in range(0,data.length()+1) {
        let split_parser=TermInputParser();
        let head=data.substring(0,at);
        let tail=data.substring(at,data.length());
        let part=split_parser.feed(move head);
        let rest=split_parser.feed(move tail);
        part.extend(move rest);
        let flushed2=split_parser.flush();
        part.extend(move flushed2);
        let joined=describe_all(move part);
        if !joined.equals_owned(whole.clone()) {
            splits_ok=0;
        }
    }
    let out=whole.clone();
    out.append("|");
    out.append_i64(splits_ok);
    return move out;
}
''']
    for i, (data, _) in enumerate(INPUT_CASES):
        lines.append(
            f'emit("input{i}",case_result('
            f'unhex("{data.hex()}")));')
    exe = build(tmp, "terminal_input", "\n".join(lines))
    if exe is None:
        return 0
    got = parse_kv(run_exe(exe))
    splits = 0
    for i, (data, expected) in enumerate(INPUT_CASES):
        split_ok = "1"
        if expected and expected[-1] is None:
            expected = expected[:-1]
            split_ok = "0"
        want = (",".join(expected) + "|" + split_ok) \
            .encode().hex()
        splits += len(data) + 1
        check(f"input[{i}] {data!r}",
              got.get(f"input{i}") == want,
              f"got {bytes.fromhex(got.get(f'input{i}', '') or '00')!r} "
              f"want {','.join(expected)}|1")
    return len(INPUT_CASES) + splits


def terminal_screen(tmp):
    src = r'''
import "std/terminal.nx";
''' + HELPERS + r'''
let made=term_screen_new(10,3);
let screen=made.take();
let end_x=screen.write_text_at(0,0,String.from("hi"),
    AnsiStyle(2,0,ansi_attr_bold()));
emit_num("write_end",end_x);
emit("line0",screen.line_text(0));
let wide_end=screen.write_text_at(0,1,
    unhex("e4b8ade69687"),ansi_style_default());
emit_num("wide_end",wide_end);
emit("line1",screen.line_text(1));
let comb_end=screen.write_text_at(0,2,
    unhex("65cc81"),ansi_style_default());
emit("line2",screen.line_text(2));
let cell_found=screen.cell_at(0,2);
let cell=cell_found.take();
emit_num("comb_cp",cell.cp);
emit_num("comb_mark",cell.comb);
let cont_found=screen.cell_at(1,1);
let cont=cont_found.take();
emit_num("continuation_cp",cont.cp);
// Overwriting a wide lead blanks the continuation.
let placed=screen.set_cell(0,1,term_cell_char(88,
    ansi_style_default()));
emit("line1_after",screen.line_text(1));
// Diff: one cell changes.
let prev=screen.clone();
let placed2=screen.set_cell(5,0,term_cell_char(90,
    ansi_style_default()));
let diff=screen.diff_encode(prev.clone());
emit("diff_one",diff.clone());
emit_num("diff_one_len",diff.length());
let full=screen.full_encode();
emit_num("full_len",full.length());
let same_diff=screen.diff_encode(screen.clone());
emit_num("diff_same_len",same_diff.length());
// Trailing blank run uses ESC[K.
let prev2=screen.clone();
let blanked=screen.write_text_at(0,0,
    String.from("          "),ansi_style_default());
let diff2=screen.diff_encode(move prev2);
emit("diff_erase",diff2.clone());
// Insert/delete chars and lines.
let made2=term_screen_new(6,3);
let s2=made2.take();
let e1=s2.write_text_at(0,0,String.from("abcdef"),
    ansi_style_default());
s2.delete_chars_at(1,0,2,ansi_style_default());
emit("del_chars",s2.line_text(0));
s2.insert_chars_at(1,0,2,ansi_style_default());
emit("ins_chars",s2.line_text(0));
let e2=s2.write_text_at(0,1,String.from("row1"),
    ansi_style_default());
let e3=s2.write_text_at(0,2,String.from("row2"),
    ansi_style_default());
s2.insert_lines_at(1,0,2,1,ansi_style_default());
emit("ins_lines_1",s2.line_text(1));
emit("ins_lines_2",s2.line_text(2));
s2.delete_lines_at(1,0,2,1,ansi_style_default());
emit("del_lines_1",s2.line_text(1));
s2.scroll_up_region(0,2,1,ansi_style_default());
emit("scroll_up_0",s2.line_text(0));
emit("scroll_up_2",s2.line_text(2));
// Resize keeps overlap.
let resized=s2.resize(4,2);
emit("resized_0",s2.line_text(0));
emit_num("resized_w",s2.width());
let bad=term_screen_new(0,5);
emit_num("bad_size_err",(long long)bad.take_err());
let bad2=term_screen_new(3000,3000);
emit_num("bad_size2_err",(long long)bad2.take_err());
'''
    exe = build(tmp, "terminal_screen", src)
    if exe is None:
        return 0
    got = parse_kv(run_exe(exe))

    def hx(text):
        return text.encode().hex()

    expected = {
        "write_end": "2",
        "line0": hx("hi"),
        "wide_end": "4",
        "line1": hx("中文"),
        "line2": hx("e\u0301"),
        "comb_cp": "101",
        "comb_mark": "769",
        "continuation_cp": "-1",
        "line1_after": hx("X 文"),
        "diff_one": (ESC + b"[1;6H" + ESC + b"[0mZ").hex(),
        "diff_same_len": "0",
        "del_chars": hx("adef"),
        "ins_chars": hx("a  def"),
        "ins_lines_1": "",
        "ins_lines_2": hx("row1"),
        "del_lines_1": hx("row1"),
        "scroll_up_0": hx("row1"),
        "scroll_up_2": "",
        "resized_0": hx("row1"),
        "resized_w": "4",
        "bad_size_err": "22",
        "bad_size2_err": "22",
    }
    for name, want in expected.items():
        check(f"screen {name}", got.get(name) == want,
              f"got {got.get(name)} want {want}")
    diff_len = int(got.get("diff_one_len", "999"))
    full_len = int(got.get("full_len", "0"))
    check("diff minimal vs full",
          diff_len < full_len // 2,
          f"diff {diff_len} full {full_len}")
    erase = bytes.fromhex(got.get("diff_erase", ""))
    check("diff trailing erase uses ESC[K",
          b"[K" in erase, repr(erase))
    return len(expected) + 2


def vt_corpus(tmp):
    lines = ['import "std/vt.nx";', HELPERS, r'''
function vt_snapshot(vt:VtEmulator):String {
    let out=String();
    for row in range(0,vt.height()) {
        if row>0 {out.append("|");}
        let line=vt.line_text(row);
        out.append_owned(move line);
    }
    out.append("@");
    out.append_i64(vt.cursor_x());
    out.append(",");
    out.append_i64(vt.cursor_y());
    return move out;
}
function vt_case(w:long long,h:long long,
        data:String):String {
    let made=vt_new(w,h);
    let vt=made.take();
    vt.feed(data.clone());
    let whole=vt_snapshot(vt.clone());
    // Byte-by-byte feed must agree.
    let made2=vt_new(w,h);
    let vt2=made2.take();
    for i in range(0,data.length()) {
        let one=data.substring(i,i+1);
        vt2.feed(move one);
    }
    let split=vt_snapshot(vt2.clone());
    let ok:long long=0;
    if split.equals_owned(whole.clone()) {ok=1;}
    let out=whole.clone();
    out.append("#");
    out.append_i64(ok);
    return move out;
}
''']
    # VtEmulator clone does not exist; snapshot takes
    # by value. Fix the template: pass clones via a
    # screen-based snapshot instead.
    lines[-1] = lines[-1].replace(
        "vt_snapshot(vt.clone())", "vt_snapshot(move vt)")
    lines[-1] = lines[-1].replace(
        "vt_snapshot(vt2.clone())",
        "vt_snapshot(move vt2)")
    for i, (w, h, data, _, _, _) in enumerate(VT_CASES):
        lines.append(
            f'emit("vt{i}",vt_case({w},{h},'
            f'unhex("{data.hex()}")));')
    lines.append(r'''
let made=vt_new(20,4);
let vt=made.take();
vt.feed(unhex("1b5d303b6d79207469746c6507"));
emit("vt_title",vt.title_text());
vt.feed(unhex("1b5b356e1b5b366e1b5b63"));
emit("vt_replies",vt.take_replies());
let drained=vt.take_replies();
emit_num("vt_replies_drained",drained.length());
vt.feed(unhex("1b5d383b3b68747470733a2f2f652e636f6d07"));
emit("vt_link",vt.hyperlink_uri());
vt.feed(unhex("1b5d35323b633b614756736247383d07"));
emit_num("vt_clipboard",vt.clipboard_payloads());
vt.feed(unhex("1b50313471241b5c"));
emit_num("vt_ignored_sixel",vt.ignored());
let made2=vt_new(10,2);
let vt2=made2.take();
vt2.feed(unhex("1b5b33383b353b3139363b34383b323b313b323b336d58"));
let found=vt2.cell_at(0,0);
let cell=found.take();
emit_num("vt_sgr_fg",cell.fg);
emit_num("vt_sgr_bg",cell.bg);
vt2.feed(unhex("1b5b33383a323a3a3235353a303a306d59"));
let found2=vt2.cell_at(1,0);
let cell2=found2.take();
emit_num("vt_sgr_colon_fg",cell2.fg);
vt2.feed(unhex("1b5b3f32356c"));
let visible_num:long long=1;
if !vt2.is_cursor_visible() {visible_num=0;}
emit_num("vt_cursor_hidden",visible_num);
''')
    exe = build(tmp, "vt_corpus", "\n".join(lines))
    if exe is None:
        return 0
    got = parse_kv(run_exe(exe))
    for i, (w, h, data, exp_lines, cx, cy) in \
            enumerate(VT_CASES):
        padded = exp_lines + [""] * (h - len(exp_lines))
        want = ("|".join(padded) + f"@{cx},{cy}#1")
        check(f"vt[{i}] {data!r}",
              got.get(f"vt{i}") == want.encode().hex(),
              f"got {bytes.fromhex(got.get(f'vt{i}', '') or '00')!r} "
              f"want {want!r}")
    extra = {
        "vt_title": b"my title".hex(),
        "vt_replies": (ESC + b"[0n" + ESC + b"[1;1R"
                       + ESC + b"[?62;22c").hex(),
        "vt_replies_drained": "0",
        "vt_link": b"https://e.com".hex(),
        "vt_clipboard": "1",
        "vt_ignored_sixel": "1",
        "vt_sgr_fg": str(17 + 196),
        "vt_sgr_bg": str(273 + 65536 + 512 + 3),
        "vt_sgr_colon_fg": str(273 + 255 * 65536),
        "vt_cursor_hidden": "0",
    }
    for name, want in extra.items():
        check(f"vt {name}", got.get(name) == want,
              f"got {got.get(name)} want {want}")
    return len(VT_CASES) + len(extra)


def tui_cases(tmp):
    return tui_cases_program(tmp)


def tui_cases_program(tmp):
    # The app lives inside a holder class so event
    # sending and snapshots are methods (the same
    # ownership shape the demo uses).
    src = r'''
import "std/tui.nx";
''' + HELPERS + r'''
class Harness {
    public let app:TuiApp;
    public constructor(app:TuiApp) {
        self.app=move app;
    }
    public function snapshot():String {
        let screen=self.app.screen_clone();
        let out=String();
        for row in range(0,screen.height()) {
            if row>0 {out.append("|");}
            let line=screen.line_text(row);
            out.append_owned(move line);
        }
        return move out;
    }
    public function send(data:String):void {
        let parser=TermInputParser();
        let events=parser.feed(move data);
        let flushed=parser.flush();
        events.extend(move flushed);
        while events.length()>0 {
            let event=events.remove(0);
            let consumed=self.app.handle_event(
                move event);
        }
    }
}
let app=tui_new();
let root=app.root_index();
let sized=app.set_size(30,10);
let header=app.add_text(root,String.from("Title"));
app.set_fixed(header,1);
let middle=app.add_row(root);
let list_box=app.add_box(middle,String.from("Items"));
app.set_flex(list_box,2);
let list=app.add_list(list_box);
let c1=app.list_add_item(list,String.from("alpha"));
let c2=app.list_add_item(list,String.from("beta"));
let c3=app.list_add_item(list,String.from("gamma"));
let side=app.add_col(middle);
app.set_flex(side,1);
let help=app.add_text(side,String.from(
    "help text wraps here"));
let progress=app.add_progress(side);
app.set_fixed(progress,1);
app.set_progress(progress,500);
let input=app.add_input(root,String.from("type here"));
app.set_fixed(input,1);
let harness=Harness(move app);
harness.app.render_frame();
emit("snap0",harness.snapshot());
emit("rect_list_box",harness.app.rect_of(list_box));
emit("rect_side",harness.app.rect_of(side));
emit("rect_input",harness.app.rect_of(input));
emit_num("focus0",harness.app.focus_index());
harness.send(unhex("1b5b42"));
emit_num("selected_down",
    harness.app.list_selected(list));
harness.send(unhex("6a"));
emit_num("selected_j",harness.app.list_selected(list));
harness.send(unhex("6b"));
emit_num("selected_k",harness.app.list_selected(list));
harness.send(unhex("0d"));
emit("action_activate",harness.app.last_action_text());
harness.app.clear_action();
harness.send(unhex("09"));
emit_num("focus_input",harness.app.focus_index());
harness.send(String.from("hello"));
emit("input_text",harness.app.text_of(input));
harness.send(unhex("7f"));
emit("input_backspace",harness.app.text_of(input));
harness.send(unhex("1b5b44"));
harness.send(String.from("X"));
emit("input_mid_insert",harness.app.text_of(input));
harness.send(unhex("01"));
harness.send(String.from("Y"));
emit("input_ctrl_a",harness.app.text_of(input));
harness.send(unhex(
    "1b5b3230307e7061737465641b5b3230317e"));
emit("input_paste",harness.app.text_of(input));
harness.send(unhex("0d"));
emit("action_submit",harness.app.last_action_text());
harness.app.clear_action();
harness.app.render_frame();
emit("snap1",harness.snapshot());
let cursor_visible_num:long long=0;
if harness.app.app_cursor_visible() {
    cursor_visible_num=1;
}
emit_num("cursor_visible",cursor_visible_num);
emit_num("cursor_x",harness.app.app_cursor_x());
emit_num("cursor_y",harness.app.app_cursor_y());
harness.send(unhex("1b5b3c303b343b344d"));
emit_num("mouse_focus",harness.app.focus_index());
emit_num("mouse_selected",
    harness.app.list_selected(list));
harness.send(unhex("03"));
let quit_num:long long=0;
if harness.app.quit_requested() {quit_num=1;}
emit_num("ctrl_c_quit",quit_num);
'''
    exe = build(tmp, "tui_cases", src)
    if exe is None:
        return 0
    got = parse_kv(run_exe(exe))

    def hx(text):
        return text.encode().hex()

    expected = {
        "rect_list_box": hx("0,1,20,8"),
        "rect_side": hx("20,1,10,8"),
        "rect_input": hx("0,9,30,1"),
        "focus0": str(4),
        "selected_down": "1",
        "selected_j": "2",
        "selected_k": "1",
        "action_activate": hx("activate:4:1"),
        "focus_input": str(8),
        "input_text": hx("hello"),
        "input_backspace": hx("hell"),
        "input_mid_insert": hx("helXl"),
        "input_ctrl_a": hx("YhelXl"),
        "input_paste": hx("YpastedhelXl"),
        "action_submit": hx("submit:8"),
        "cursor_visible": "1",
        "cursor_y": "9",
        "cursor_x": "7",
        "mouse_focus": str(4),
        "mouse_selected": "1",
        "ctrl_c_quit": "1",
    }
    for name, want in expected.items():
        check(f"tui {name}", got.get(name) == want,
              f"got {got.get(name)} want {want}")
    snap0 = bytes.fromhex(got.get("snap0", "")).decode(
        "utf-8", "replace")
    check("tui snap0 header/box/list",
          snap0.startswith("Title|")
          and "┌─ Items" in snap0
          and "> alpha" in snap0
          and "beta" in snap0
          and "50%" in snap0
          and "type here" in snap0,
          snap0)
    snap1 = bytes.fromhex(got.get("snap1", "")).decode(
        "utf-8", "replace")
    check("tui snap1 input text shown",
          "YpastedhelXl" in snap1, snap1)
    return len(expected) + 2


def pty_drive(exe, keys_list, rows=24, cols=80):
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
        os.execv(str(exe), [Path(exe).name])
    os.close(slave)

    def drain(cap=2.0, quiet=0.35):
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

    chunks = [drain()]
    for keys in keys_list:
        os.write(master, keys)
        chunks.append(drain())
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


def demo_pty(tmp):
    demo_src = (ROOT / "projects/tui-demo/main.nx") \
        .read_text(encoding="utf-8")
    staged = demo_src.replace('import "std:tui";',
                              'import "std/tui.nx";')
    check("demo staged import rewritten",
          staged != demo_src, "std:tui import not found")
    exe = build(tmp, "tui_demo", staged)
    if exe is None:
        return 0
    keys = [b"\x1b[B", b"\x1b[B", b"\r", b"\t",
            b"zeta", b"\r", b"\t", b"q"]
    chunks, status, restored = pty_drive(exe, keys)
    capture = b"".join(chunks)
    check("demo exits 0 on q", status == 0,
          f"status {status}")
    check("demo termios restored", restored,
          "slave termios differs after exit")
    check("demo alt screen enter/leave",
          b"\x1b[?1049h" in capture
          and b"\x1b[?1049l" in capture,
          repr(capture[:200]))
    check("demo mouse+paste modes",
          b"\x1b[?1006h" in capture
          and b"\x1b[?2004h" in capture, "")
    check("demo list rendered",
          b"alpha" in capture and b"epsilon" in capture,
          "")
    # Status updates arrive as minimal diffs, so the
    # full string need not appear contiguously.
    check("demo selection status",
          b"lected:" in capture and b"gamma" in capture,
          "")
    check("demo typed item added",
          b"zeta" in capture and b"d: zeta" in capture,
          "")
    check("demo summary line",
          b"tui-demo: selected=gamma input=" in capture,
          repr(capture[-300:]))
    check("demo heap audit 0 live",
          b"0 live blocks, 0 live bytes" in capture, "")
    # Text capture evidence: keystroke script, the
    # raw output with escapes made visible, and the
    # plain-text tail after leaving the alt screen.
    evidence = ROOT / "evidence" / \
        "item13c-tui-capture.txt"
    lines = [
        "tui-demo pty capture (item 13 tranche C)",
        "pty size: 80x24",
        "keys: Down Down Enter Tab 'zeta' Enter Tab q",
        f"exit status: {status}",
        f"termios restored: {restored}",
        f"captured bytes: {len(capture)}",
        "",
        "--- raw output, escapes visible ---",
        repr(capture),
        "",
        "--- plain text after strip ---",
        strip_oracle(capture).decode("utf-8", "replace"),
    ]
    evidence.write_text("\n".join(lines) + "\n",
                        encoding="utf-8")
    return len(keys)


def raw_mode_pty(tmp):
    src = r'''
import "std/terminal.nx";
''' + HELPERS + r'''
let size_result=term_size(1);
let size=size_result.take();
emit_num("rows",size.rows);
emit_num("cols",size.cols);
let tty_num:long long=0;
if term_is_tty(0) {tty_num=1;}
emit_num("is_tty",tty_num);
let raw_result=term_raw_enter(0);
let raw=raw_result.take();
let active_num:long long=0;
if raw.is_active() {active_num=1;}
emit_num("raw_active",active_num);
let read_result=term_read(0,50);
let chunk=read_result.take();
emit_num("read_timeout_len",chunk.data.length());
let eof_num:long long=0;
if chunk.eof {eof_num=1;}
emit_num("read_timeout_eof",eof_num);
let restored=raw.restore();
emit_num("restore_ok",restored.take());
let restored2=raw.restore();
emit_num("restore_idempotent",restored2.take());
let active2:long long=0;
if raw.is_active() {active2=1;}
emit_num("raw_inactive",active2);
'''
    exe = build(tmp, "raw_mode", src)
    if exe is None:
        return 0
    chunks, status, restored = pty_drive(exe, [],
                                          rows=33, cols=111)
    out = b"".join(chunks).decode("utf-8", "replace")
    got = parse_kv(out.replace("\r", ""))
    expected = {
        "rows": "33", "cols": "111", "is_tty": "1",
        "raw_active": "1", "read_timeout_len": "0",
        "read_timeout_eof": "0", "restore_ok": "0",
        "restore_idempotent": "0", "raw_inactive": "0",
    }
    for name, want in expected.items():
        check(f"raw {name}", got.get(name) == want,
              f"got {got.get(name)} want {want} "
              f"out={out!r}")
    check("raw pty exits 0", status == 0,
          f"status {status}")
    check("raw pty termios restored", restored, "")
    check("raw heap audit",
          "0 live blocks, 0 live bytes" in out, out)
    # Non-tty size/raw must error, not crash.
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=60)
    check("raw non-tty does not hang/crash silently",
          q.returncode != 0, f"rc={q.returncode}")
    return len(expected) + 4


def rejects_and_hello(tmp):
    rejects = [
        ("must_use_color", 'import "std/ansi.nx";\n'
         "ansi_color_rgb(1,2,3);\n"),
        ("must_use_raw", 'import "std/terminal.nx";\n'
         "term_raw_enter(0);\n"),
        ("must_use_screen", 'import "std/terminal.nx";\n'
         "term_screen_new(10,10);\n"),
        ("must_use_vt", 'import "std/vt.nx";\n'
         "vt_new(10,10);\n"),
    ]
    for name, src in rejects:
        p = tmp / f"{name}.nx"
        p.write_text(src, encoding="utf-8")
        r = subprocess.run(
            [str(ROOT / "nxc-self"), "build", str(p),
             "-O2", "-o", str(tmp / name)],
            capture_output=True, text=True, timeout=300,
            cwd=tmp)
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
        cwd=tmp)
    check("hello builds", r.returncode == 0,
          (r.stdout + r.stderr)[:400])
    size = hello_exe.stat().st_size \
        if hello_exe.exists() else -1
    check("hello 6120 bytes", size == 6120,
          f"size {size}")
    return len(rejects) + 2


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shutil.copytree(ROOT / "std", tmp / "std")
        ansi_n = ansi_cases(tmp)
        strip_n = ansi_strip_width(tmp)
        width_n = ansi_width_all(tmp)
        input_n = terminal_input(tmp)
        screen_n = terminal_screen(tmp)
        vt_n = vt_corpus(tmp)
        tui_n = tui_cases(tmp)
        demo_n = demo_pty(tmp)
        raw_n = raw_mode_pty(tmp)
        reject_n = rejects_and_hello(tmp)
    print(f"item13c: {checks} checks, "
          f"{len(failures)} failures; "
          f"ansi_cases={ansi_n} strip_width={strip_n} "
          f"width_codepoints={width_n} "
          f"input_cases_and_splits={input_n} "
          f"screen_cases={screen_n} vt_cases={vt_n} "
          f"tui_cases={tui_n} demo_keys={demo_n} "
          f"raw_cases={raw_n} rejects={reject_n} "
          f"pyte={PYTE}")
    for failure in failures[:40]:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
