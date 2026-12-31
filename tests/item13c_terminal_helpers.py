# SPDX-License-Identifier: MIT
"""Helpers for tests/item13c_terminal.py: Nox helper fixture, oracles and input/vt corpora,
extracted verbatim to keep each file under the
1200-line cap. The suite entry point stays
tests/item13c_terminal.py; it imports these names back."""
import re
import unicodedata


HELPERS = r'''
function unhex(text:string):String {
    let out=String();
    let i:long long=0;
    while i+1<(long long)len(text) {
        let hi=hex_digit(text[(int)i]);
        let lo=hex_digit(text[(int)(i+1)]);
        out.append_byte((unsigned char)(hi*16+lo));
        i=i+2;
    }
    return move out;
}
function hex_digit(b:unsigned char):long long {
    if b>=48 && b<=57 {return (long long)b-48;}
    if b>=97 && b<=102 {return (long long)b-87;}
    return (long long)b-55;
}
function hex_of(data:String):String {
    let digits="0123456789abcdef";
    let out=String();
    for i in range(0,data.length()) {
        let b=(long long)data.byte_at(i);
        out.append_byte((unsigned char)digits[
            (int)(b/16)]);
        out.append_byte((unsigned char)digits[
            (int)(b%16)]);
    }
    return move out;
}
function emit(name:string,value:String):void {
    let line=String.from(name);
    line.append("=");
    let encoded=hex_of(move value);
    line.append_owned(move encoded);
    print(line.to_string());
}
function emit_num(name:string,value:long long):void {
    let line=String.from(name);
    line.append("=");
    line.append_i64(value);
    print(line.to_string());
}
'''


def parse_kv(out):
    result = {}
    for line in out.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            result[key] = value
    return result


ESC = b"\x1b"


STRIP_RE = re.compile(
    rb"\x1b\[[0-?]*[ -/]*[@-~]"
    rb"|\x1b\[[0-?]*[ -/]*$"
    rb"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
    rb"|\x1b\][^\x07\x1b]*$"
    rb"|\x1b[PX^_][^\x1b]*(?:\x1b\\)"
    rb"|\x1b[ -/]*[0-~]"
    rb"|\x1b$")


def strip_oracle(data):
    out = STRIP_RE.sub(b"", data)
    return bytes(b for b in out
                 if b in (9, 10) or (b >= 32 and b != 127))


def width_oracle(cp):
    if cp < 32 or 127 <= cp < 160:
        return 0
    ch = chr(cp)
    if (unicodedata.combining(ch) != 0
            or unicodedata.category(ch) in ("Mn", "Me")
            or 0x1160 <= cp <= 0x11FF
            or cp in (0x200B, 0x200C, 0x200D, 0x200E,
                      0x200F, 0xFEFF)
            or 0x202A <= cp <= 0x202E
            or 0x2060 <= cp <= 0x2064
            or 0x2066 <= cp <= 0x206F):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


INPUT_CASES = [
    (b"abc", ["char:97:0", "char:98:0", "char:99:0"]),
    ("سلام".encode(),
     ["char:1587:0", "char:1604:0", "char:1575:0",
      "char:1605:0"]),
    (b"\r", ["key:2:0"]),
    # CRLF in one feed is one Enter; split across
    # feeds it is Enter + Enter(ctrl), labelled in
    # std/terminal.nx -- split check exempt (None).
    (b"\r\n", ["key:2:0", None]),
    (b"\n", ["key:2:4"]),
    (b"\t", ["key:3:0"]),
    (ESC + b"[Z", ["key:3:1"]),
    (b"\x7f", ["key:4:0"]),
    (b"\x08", ["key:4:4"]),
    (b"\x01\x03\x1a",
     ["char:97:4", "char:99:4", "char:122:4"]),
    (b"\x00", ["char:32:4"]),
    (ESC + b"[A" + ESC + b"[B" + ESC + b"[C"
     + ESC + b"[D",
     ["key:11:0", "key:12:0", "key:14:0", "key:13:0"]),
    (ESC + b"[1;5A", ["key:11:4"]),
    (ESC + b"[1;2D", ["key:13:1"]),
    (ESC + b"[3~", ["key:5:0"]),
    (ESC + b"[3;5~", ["key:5:4"]),
    (ESC + b"[2~" + ESC + b"[5~" + ESC + b"[6~",
     ["key:6:0", "key:9:0", "key:10:0"]),
    (ESC + b"[H" + ESC + b"[F", ["key:7:0", "key:8:0"]),
    (ESC + b"[1~" + ESC + b"[4~", ["key:7:0", "key:8:0"]),
    (ESC + b"OP" + ESC + b"OQ" + ESC + b"OR"
     + ESC + b"OS",
     ["key:20:0", "key:21:0", "key:22:0", "key:23:0"]),
    (ESC + b"[11~" + ESC + b"[15~" + ESC + b"[17~"
     + ESC + b"[24~",
     ["key:20:0", "key:24:0", "key:25:0", "key:31:0"]),
    (ESC + b"[<0;10;5M", ["mouse:1:9:4:0:0"]),
    (ESC + b"[<0;10;5m", ["mouse:0:9:4:0:0"]),
    (ESC + b"[<2;1;1M", ["mouse:1:0:0:2:0"]),
    (ESC + b"[<64;3;4M", ["mouse:1:2:3:64:0"]),
    (ESC + b"[<65;3;4M", ["mouse:1:2:3:65:0"]),
    (ESC + b"[<32;7;8M", ["mouse:2:6:7:0:0"]),
    (ESC + b"[<16;7;8M", ["mouse:1:6:7:0:4"]),
    (ESC + b"[200~hello world" + ESC + b"[201~",
     ["paste:11"]),
    (ESC + b"[200~a\x1b[31mb" + ESC + b"[201~x",
     ["paste:7", "char:120:0"]),
    (ESC + b"[I" + ESC + b"[O", ["focus:1", "focus:0"]),
    (ESC + b"[24;80R", ["report:6:79:23:0:0"]),
    (ESC + b"[1;5R", ["key:22:4"]),
    (ESC + b"a", ["char:97:2"]),
    (ESC + b"\r", ["key:2:2"]),
    (ESC + "سلام".encode(), ["char:1587:2",
                                "char:1604:0",
                                "char:1575:0",
                                "char:1605:0"]),
    (ESC + b"[97;5u", ["char:97:4"]),
    (ESC + b"[97;5:3u", ["char:97:68"]),
    (ESC + b"[27u", ["key:1:0"]),
    (ESC + b"[27;5;97~", ["char:97:4"]),
    (ESC + b"[?62;22c", ["unknown:0:0"]),
    (ESC + b"]0;title\x07", ["unknown:0:0"]),
    (b"\xff\xfe", ["char:65533:0", "char:65533:0"]),
]


# (w, h, input, expected lines, cursor x, cursor y)
VT_CASES = [
    (10, 3, b"hello", ["hello"], 5, 0),
    (10, 3, b"hello\r\nworld", ["hello", "world"], 5, 1),
    (10, 3, b"hello\nworld", ["hello", "     world"],
     10 - 1, 1),
    (5, 3, b"abcdefgh", ["abcde", "fgh"], 3, 1),
    (5, 2, b"abcde", ["abcde"], 4, 0),  # wrap pending
    (5, 2, b"abcde\rX", ["Xbcde"], 1, 0),
    (5, 2, b"abcde\x08X", ["abcXe"], 4, 0),
    (5, 3, b"abcdeZ", ["abcde", "Z"], 1, 1),
    (5, 2, ESC + b"[?7labcdefg", ["abcdg"], 4, 0),
    (10, 3, b"ab\tc", ["ab      c"], 9, 0),
    (10, 3, b"abc\x08\x08X", ["aXc"], 2, 0),
    (10, 3, ESC + b"[2;3HX", ["", "  X"], 3, 1),
    (10, 3, b"hello" + ESC + b"[2D X", ["hel X"], 5, 0),
    (10, 3, b"line1\r\nline2\r\nline3\r\nline4",
     ["line2", "line3", "line4"], 5, 2),
    (10, 3, ESC + b"[31mred" + ESC + b"[0m plain",
     ["red plain"], 9, 0),
    (10, 3, b"abcdef" + ESC + b"[3D" + ESC + b"[K",
     ["abc"], 3, 0),
    (10, 3, b"abcdef\r" + ESC + b"[2KX", ["X"], 1, 0),
    (10, 3, b"aaa\r\nbbb\r\nccc" + ESC + b"[H"
     + ESC + b"[J", [""], 0, 0),
    (10, 3, b"aaa\r\nbbb" + ESC + b"[2J", ["", ""],
     3, 1),
    (10, 4, b"r0\r\nr1\r\nr2\r\nr3" + ESC + b"[2;3r"
     + ESC + b"[2;1H" + ESC + b"[L",
     ["r0", "", "r1", "r3"], 0, 1),
    (10, 4, b"r0\r\nr1\r\nr2\r\nr3" + ESC + b"[2;3r"
     + ESC + b"[2;1H" + ESC + b"[M",
     ["r0", "r2", "", "r3"], 0, 1),
    (10, 3, b"abcdef\r" + ESC + b"[2P", ["cdef"], 0, 0),
    (10, 3, b"abcdef\r" + ESC + b"[2@", ["  abcdef"],
     0, 0),
    (10, 3, b"abcdef\r" + ESC + b"[2X", ["  cdef"],
     0, 0),
    (10, 3, b"abc" + ESC + b"7\r\nXY" + ESC + b"8Z",
     ["abcZ", "XY"], 4, 0),
    (10, 3, b"abc" + ESC + b"[s\r\nXY" + ESC + b"[uZ",
     ["abcZ", "XY"], 4, 0),
    (10, 3, b"main" + ESC + b"[?1049hALT"
     + ESC + b"[?1049l", ["main"], 4, 0),
    (10, 3, b"main" + ESC + b"[?1049hALT",
     ["ALT"], 3, 0),
    (10, 3, b"main" + ESC + b"[?47h" + ESC + b"[Halt"
     + ESC + b"[?47l", ["main"], 4, 0),
    (10, 4, b"r0\r\nr1\r\nr2\r\nr3" + ESC + b"[2;3r"
     + ESC + b"[3;1H\n", ["r0", "r2", "", "r3"], 0, 2),
    (10, 4, b"r0\r\nr1\r\nr2\r\nr3" + ESC + b"[2;3r"
     + ESC + b"[2;1H" + ESC + b"M",
     ["r0", "", "r1", "r3"], 0, 1),
    (10, 3, ESC + b"[4habc\rX" + ESC + b"[4l",
     ["Xabc"], 1, 0),
    (10, 3, "中文x".encode(), ["中文x"], 5, 0),
    (4, 3, "ab中文".encode(), ["ab中", "文"], 2, 1),
    (10, 3, "e\u0301!".encode(), ["e\u0301!"], 2, 0),
    (10, 3, "سلام".encode(), ["سلام"], 4, 0),
    (10, 3, ESC + b"(0lqk" + ESC + b"(B",
     ["┌─┐"], 3, 0),
    (10, 3, b"abc" + ESC + b"cXY", ["XY"], 2, 0),
    (10, 3, b"ab" + ESC + b"Ecd", ["ab", "cd"], 2, 1),
    (10, 3, b"ab\r\ncd" + ESC + b"MZ",
     ["abZ", "cd"], 3, 0),
    (10, 4, b"r0\r\nr1\r\nr2\r\nr3" + ESC + b"[S",
     ["r1", "r2", "r3", ""], 2, 3),
    (10, 4, b"r0\r\nr1\r\nr2\r\nr3" + ESC + b"[T",
     ["", "r0", "r1", "r2"], 2, 3),
    (10, 3, ESC + b"[2;3r" + ESC + b"[?6h"
     + ESC + b"[1;1HX", ["", "X"], 1, 1),
    (10, 3, b"\x07\x07hi", ["hi"], 2, 0),
    (10, 3, ESC + b"[31;1mX" + ESC + b"[22mY"
     + ESC + b"[39mZ", ["XYZ"], 3, 0),
]
