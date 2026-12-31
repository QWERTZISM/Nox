#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""MySQL client (std/web/mysql.nx, 0.81 completeness).

Evidence label, exact: there is no mysqld/mariadbd on this
machine (checked at runtime below), so there is NO live
server proof. The proof is (a) golden packet vectors whose
expected bytes are computed independently here with
hashlib/struct, and (b) a fake server in this file speaking
real MySQL protocol bytes over loopback TCP (the Redis
precedent in tests/web.py), verifying the client's exact
handshake-response/auth/execute bytes and feeding it real
text/binary result sets, ERR packets, auth switch,
caching_sha2 fast + full-auth refusal, and pool reconnect
after a killed idle connection. If a server binary ever
appears, the live check still only reports SKIP: a live
harness is not claimed by this file.
"""
import hashlib
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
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


def build(tmp, name, src):
    p = ROOT / f".mysql-test-{name}.nx"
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
    return exe if r.returncode == 0 else None


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


# ---- protocol constants / independent byte builders ----
SALT = b"12345678abcdefgh1234"          # 20 bytes
SALT2 = b"ABCDEFGH87654321hgfedcba"[:20]
PASSWORD = "secret"
CAP_LONG_PASSWORD = 1
CAP_FOUND_ROWS = 2
CAP_LONG_FLAG = 4
CAP_CONNECT_WITH_DB = 8
CAP_SSL = 2048
CAP_PROTOCOL_41 = 512
CAP_TRANSACTIONS = 8192
CAP_SECURE = 32768
CAP_MULTI_RESULTS = 131072
CAP_PLUGIN_AUTH = 524288
CAP_CONNECT_ATTRS = 1048576
CAP_LENENC_DATA = 2097152
CAP_DEPRECATE_EOF = 16777216
SERVER_CAPS = (CAP_LONG_PASSWORD | CAP_FOUND_ROWS
               | CAP_LONG_FLAG | CAP_CONNECT_WITH_DB | CAP_SSL
               | CAP_PROTOCOL_41 | CAP_TRANSACTIONS
               | CAP_SECURE | CAP_MULTI_RESULTS
               | CAP_PLUGIN_AUTH | CAP_CONNECT_ATTRS
               | CAP_LENENC_DATA | CAP_DEPRECATE_EOF)
CLIENT_CAPS_DB = (CAP_LONG_PASSWORD | CAP_LONG_FLAG
                  | CAP_CONNECT_WITH_DB | CAP_PROTOCOL_41
                  | CAP_TRANSACTIONS | CAP_SECURE
                  | CAP_PLUGIN_AUTH | CAP_CONNECT_ATTRS
                  | CAP_LENENC_DATA)

TYPE_DECIMAL, TYPE_TINY, TYPE_SHORT, TYPE_LONG = 0, 1, 2, 3
TYPE_FLOAT, TYPE_DOUBLE, TYPE_NULL, TYPE_TIMESTAMP = 4, 5, 6, 7
TYPE_LONGLONG, TYPE_INT24, TYPE_DATE, TYPE_TIME = 8, 9, 10, 11
TYPE_DATETIME, TYPE_YEAR, TYPE_BIT = 12, 13, 16
TYPE_JSON, TYPE_NEWDECIMAL = 245, 246
TYPE_BLOB, TYPE_VAR_STRING = 252, 253
FLAG_UNSIGNED = 32
FLAG_BINARY = 128


def lenenc(value):
    if value < 251:
        return bytes([value])
    if value < 65536:
        return b"\xfc" + struct.pack("<H", value)
    if value < 16777216:
        return b"\xfd" + value.to_bytes(3, "little")
    return b"\xfe" + struct.pack("<Q", value)


def lenenc_str(data):
    if isinstance(data, str):
        data = data.encode()
    return lenenc(len(data)) + data


def packet(payload, seq):
    out = b""
    while True:
        chunk, payload = payload[:0xFFFFFF], payload[0xFFFFFF:]
        out += len(chunk).to_bytes(3, "little")
        out += bytes([seq & 0xFF]) + chunk
        seq += 1
        if len(chunk) < 0xFFFFFF:
            return out


def handshake_payload(plugin, salt=SALT, version=b"8.0.36-fake",
                      conn_id=42):
    payload = bytes([10]) + version + b"\x00"
    payload += struct.pack("<I", conn_id)
    payload += salt[:8] + b"\x00"
    payload += struct.pack("<H", SERVER_CAPS & 0xFFFF)
    payload += bytes([45])                      # charset
    payload += struct.pack("<H", 2)             # status
    payload += struct.pack("<H", SERVER_CAPS >> 16)
    payload += bytes([21])                      # auth data len
    payload += b"\x00" * 10
    payload += salt[8:] + b"\x00"               # 13 bytes
    payload += plugin.encode() + b"\x00"
    return payload


def native_token(password, salt):
    if not password:
        return b""
    stage1 = hashlib.sha1(password.encode()).digest()
    stage2 = hashlib.sha1(stage1).digest()
    scramble = hashlib.sha1(salt + stage2).digest()
    return bytes(a ^ b for a, b in zip(stage1, scramble))


def caching_token(password, salt):
    if not password:
        return b""
    stage1 = hashlib.sha256(password.encode()).digest()
    stage2 = hashlib.sha256(stage1).digest()
    stage3 = hashlib.sha256(stage2).digest()
    scramble = hashlib.sha256(stage3 + salt).digest()
    return bytes(a ^ b for a, b in zip(stage1, scramble))


def expected_handshake_response(user, token, database, plugin):
    out = struct.pack("<I", CLIENT_CAPS_DB)
    out += struct.pack("<I", 67108864)
    out += bytes([45]) + b"\x00" * 23
    out += user.encode() + b"\x00"
    out += lenenc_str(token)
    out += database.encode() + b"\x00"
    out += plugin.encode() + b"\x00"
    attrs = lenenc_str("_client_name") + lenenc_str("nix-mysql")
    out += lenenc_str(attrs)
    return out


def expected_execute(stmt_id, params):
    """params: list of (kind, value); kind names as in Nox."""
    type_codes = {"null": 6, "int": 8, "uint": 8, "double": 5,
                  "string": 253, "blob": 252, "bool": 1}
    types = b""
    values = b""
    for kind, value in params:
        types += bytes([type_codes[kind],
                        128 if kind == "uint" else 0])
        if kind == "int":
            values += struct.pack("<q", value)
        elif kind == "uint":
            values += struct.pack("<Q", value)
        elif kind == "double":
            values += struct.pack("<d", value)
        elif kind in ("string", "blob"):
            values += lenenc_str(value)
        elif kind == "bool":
            values += bytes([1 if value else 0])
    out = bytes([23]) + struct.pack("<I", stmt_id)
    out += bytes([0]) + struct.pack("<I", 1)
    if params:
        bitmap = bytearray((len(params) + 7) // 8)
        for i, (kind, _) in enumerate(params):
            if kind == "null":
                bitmap[i // 8] |= 1 << (i % 8)
        out += bytes(bitmap) + bytes([1]) + types + values
    return out


# ---- golden-vector unit program ----
def unit_source():
    hs = handshake_payload("caching_sha2_password")
    appends = "\n".join(
        f"hs_bytes.append_byte({b});" for b in hs)
    return r'''
import "std:web/mysql";
function hex_of(data:String):String {
    let digits=String.from("0123456789abcdef");
    let out=String();
    for i in range(0,data.length()) {
        let byte=(long long)data.byte_at(i);
        out.append_byte(digits.byte_at(byte/16));
        out.append_byte(digits.byte_at(byte%16));
    }
    return move out;
}
function show_hex(data:String):void {
    let text=hex_of(data.clone());
    print(text.to_string());
}
let salt=String.from("12345678abcdefgh1234");
show_hex(mysql_native_token("secret",salt.clone()));
show_hex(mysql_caching_sha2_token("secret",salt.clone()));
let empty_native=mysql_native_token("",salt.clone());
print(empty_native.length());
let empty_caching=mysql_caching_sha2_token("",salt.clone());
print(empty_caching.length());
show_hex(mysql_lenenc_int(250));
show_hex(mysql_lenenc_int(251));
show_hex(mysql_lenenc_int(65535));
show_hex(mysql_lenenc_int(65536));
show_hex(mysql_lenenc_int(16777215));
show_hex(mysql_lenenc_int(16777216));
show_hex(mysql_packet(String.from("abc"),1));
let caps=mysql_client_caps(true,false) & SERVER_CAPS_VALUE;
print(caps);
let token=mysql_native_token("secret",salt.clone());
show_hex(mysql_handshake_response(caps,"Nox",move token,
    "app",String.from("mysql_native_password")));
let hs_bytes=String();
HS_APPENDS
let hs_r=mysql_parse_handshake(hs_bytes.clone());
let hs=hs_r.take();
print(hs.protocol);
print(hs.server_version.to_string());
print(hs.connection_id);
show_hex(hs.salt.clone());
print(hs.caps);
print(hs.charset);
print(hs.auth_plugin.to_string());
let params=Vector<MySqlParam>();
params.push(mysql_param_int(-5));
params.push(mysql_param_string("o'clock"));
params.push(mysql_param_null());
params.push(mysql_param_double(2.5));
let blob=String();
blob.append_byte(0);
blob.append_byte(255);
params.push(mysql_param_blob(move blob));
params.push(mysql_param_bool(true));
params.push(mysql_param_uint(18446744073709551615));
show_hex(mysql_stmt_execute_payload(7,move params));
let no_params=Vector<MySqlParam>();
show_hex(mysql_stmt_execute_payload(9,move no_params));
let type1=mysql_type_name(246);
print(type1.to_string());
let type2=mysql_type_name(252);
print(type2.to_string());
let type3=mysql_type_name(12);
print(type3.to_string());
let rows=MySqlRows();
rows.columns.push("n");
rows.columns.push("x");
rows.append_cell(String.from("-42"));
rows.append_null();
rows.append_cell(String.from("2.5"));
rows.append_cell(String.from("7"));
print(rows.row_count());
let cell_int_r=rows.cell_int(0,0);
print(cell_int_r.unwrap());
print(rows.is_null(0,1));
let cell_double_r=rows.cell_double(1,0);
print(cell_double_r.unwrap());
let cell_err_r=rows.cell_int(0,1);
print(cell_err_r.is_err());
'''.replace("SERVER_CAPS_VALUE", str(SERVER_CAPS)) \
   .replace("HS_APPENDS", appends)


def run_unit(tmp):
    exe = build(tmp, "mysql_unit", unit_source())
    if not exe:
        return
    r = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=120)
    check("unit rc", r.returncode == 0, r.stderr[:400])
    check("unit heap", "0 live blocks" in r.stderr,
          r.stderr[:200])
    token_n = native_token(PASSWORD, SALT)
    expected = [
        token_n.hex(),
        caching_token(PASSWORD, SALT).hex(),
        "0", "0",
        lenenc(250).hex(), lenenc(251).hex(),
        lenenc(65535).hex(), lenenc(65536).hex(),
        lenenc(16777215).hex(), lenenc(16777216).hex(),
        packet(b"abc", 1).hex(),
        str(CLIENT_CAPS_DB),
        expected_handshake_response(
            "Nox", token_n, "app",
            "mysql_native_password").hex(),
        "10", "8.0.36-fake", "42", SALT.hex(),
        str(SERVER_CAPS), "45", "caching_sha2_password",
        expected_execute(7, [
            ("int", -5), ("string", "o'clock"),
            ("null", None), ("double", 2.5),
            ("blob", b"\x00\xff"), ("bool", True),
            ("uint", 18446744073709551615)]).hex(),
        expected_execute(9, []).hex(),
        "NEWDECIMAL", "BLOB", "DATETIME",
        "2", "-42", "true", "2.5", "true",
    ]
    got = r.stdout.splitlines()
    check("unit golden lines", got == expected,
          f"got {got!r}\nwant {expected!r}")


# ---- client program driven against the fake server ----
CLIENT = r'''
import "std:web/mysql";
import "std:nx/time";
function hex_of(data:String):String {
    let digits=String.from("0123456789abcdef");
    let out=String();
    for i in range(0,data.length()) {
        let byte=(long long)data.byte_at(i);
        out.append_byte(digits.byte_at(byte/16));
        out.append_byte(digits.byte_at(byte%16));
    }
    return move out;
}
function show(cell:Option<String>):void {
    if cell.is_none() {
        print("NULL");
        return;
    }
    let text=cell.take();
    print(text.to_string());
}
function show_result(result:Result<long long,int>):void {
    print(result.unwrap());
}
function show_hex(cell:Option<String>):void {
    if cell.is_none() {
        print("NULL");
        return;
    }
    let text=hex_of(cell.take());
    print(text.to_string());
}
let mode=arg(1);
let parsed=pyi_parse_i64(arg(2));
let port=parsed.unwrap();
if mode=="native" {
    let client_r=mysql_connect("127.0.0.1",port,"Nox",
                               "secret","app",5000);
    let client=client_r.take();
    print(client.server_version.to_string());
    print(client.connection_id);
    print(client.auth_plugin.to_string());
    let rows_r=client.query("SELECT id,name,amount,created,data,score,note FROM t");
    let rows=rows_r.take();
    print(rows.row_count());
    print(rows.columns.at(2));
    let amount_type=mysql_type_name(rows.col_types.at(2));
    print(amount_type.to_string());
    show(rows.cell(0,0));
    show(rows.cell(0,1));
    show(rows.cell(0,2));
    show(rows.cell(0,3));
    show_hex(rows.cell(0,4));
    show(rows.cell(0,5));
    print(rows.is_null(0,6));
    show(rows.cell(0,7));
    show(rows.cell(1,1));
    let note=rows.cell(1,6);
    let note_text=note.take();
    print(note_text.length());
    print(rows.warnings);
    let inserted_r=client.query("INSERT INTO t VALUES(1)");
    let inserted=inserted_r.take();
    print(inserted.affected);
    print(inserted.insert_id);
    let bad=client.query("SELECT * FROM nope");
    print(bad.is_err());
    print(bad.unwrap_err());
    print(client.last_error_code);
    print(client.last_sqlstate.to_string());
    print(client.last_error.to_string());
    let stmt_r=client.prepare("SELECT a FROM t WHERE id=? AND name=?");
    let stmt=stmt_r.take();
    print(stmt.id);
    print(stmt.num_params);
    print(stmt.num_columns);
    let params=Vector<MySqlParam>();
    params.push(mysql_param_int(7));
    params.push(mysql_param_string("o'clock"));
    let brows_r=client.execute_stmt(stmt,move params);
    let brows=brows_r.take();
    print(brows.row_count());
    show(brows.cell(0,0));
    show(brows.cell(0,1));
    show(brows.cell(0,2));
    show(brows.cell(0,3));
    show_hex(brows.cell(0,4));
    print(brows.is_null(0,5));
    show(brows.cell(0,6));
    show(brows.cell(0,7));
    show(brows.cell(0,8));
    show(brows.cell(0,9));
    show(brows.cell(0,10));
    show(brows.cell(0,11));
    show(brows.cell(0,12));
    show(brows.cell(0,13));
    show(brows.cell(0,14));
    show(brows.cell(0,15));
    show(brows.cell(1,0));
    show(brows.cell(1,1));
    show(brows.cell(1,3));
    show(brows.cell(1,8));
    show(brows.cell(1,9));
    show(brows.cell(1,10));
    client.close_stmt(stmt);
    let istmt_r=client.prepare("INSERT INTO t VALUES(?,?,?)");
    let istmt=istmt_r.take();
    print(istmt.id);
    print(istmt.num_params);
    print(istmt.num_columns);
    let iparams=Vector<MySqlParam>();
    iparams.push(mysql_param_null());
    iparams.push(mysql_param_double(2.5));
    let blob=String();
    blob.append_byte(0);
    blob.append_byte(255);
    iparams.push(mysql_param_blob(move blob));
    let irows_r=client.execute_stmt(istmt,move iparams);
    let irows=irows_r.take();
    print(irows.affected);
    print(irows.insert_id);
    let reset=client.reset_stmt(istmt);
    print(reset.unwrap());
    client.close_stmt(istmt);
    show_result(client.ping());
    show_result(client.use_db("other"));
    show_result(client.begin());
    show_result(client.commit());
    let qparams=Vector<MySqlParam>();
    qparams.push(mysql_param_int(99));
    let qrows_r=client.query_params("SELECT ?",move qparams);
    let qrows=qrows_r.take();
    show(qrows.cell(0,0));
    let mstmt_r=client.prepare("SELECT ?");
    let mstmt=mstmt_r.take();
    let wrong=Vector<MySqlParam>();
    let mismatch=client.execute_stmt(mstmt,move wrong);
    print(mismatch.unwrap_err());
    client.close_stmt(mstmt);
    let big_sql=String.from("SELECT /*");
    big_sql.append_repeat("x",16777220);
    big_sql.append("*/ 1");
    let big_r=client.query(big_sql.to_string());
    let big=big_r.take();
    print(big.affected);
    let bigrow_r=client.query("SELECT BIG");
    let bigrow=bigrow_r.take();
    let bigcell=bigrow.cell(0,0);
    let bigtext=bigcell.take();
    print(bigtext.length());
    print(bigtext.byte_at(0));
    print(bigtext.byte_at(bigtext.length()-1));
    client.close();
}
if mode=="caching" || mode=="switch" {
    let client_r=mysql_connect("127.0.0.1",port,"Nox",
                               "secret","app",5000);
    let client=client_r.take();
    print(client.auth_plugin.to_string());
    let rows_r=client.query("SELECT 1");
    let rows=rows_r.take();
    show(rows.cell(0,0));
    show_result(client.ping());
    client.close();
}
if mode=="fullauth" || mode=="badpass" {
    let client_r=mysql_connect("127.0.0.1",port,"Nox",
                               "secret","app",5000);
    print(client_r.is_err());
    print(client_r.unwrap_err());
}
if mode=="pool" {
    let pool=MySqlPool("127.0.0.1",port,"Nox","secret",
                       "app",2);
    let c1_r=pool.checkout();
    let c1=c1_r.take();
    let r1_r=c1.query("SELECT 1");
    let r1=r1_r.take();
    show(r1.cell(0,0));
    pool.checkin(move c1);
    let c2_r=pool.checkout();
    let c2=c2_r.take();
    show_result(c2.ping());
    pool.checkin(move c2);
    let c3_r=pool.checkout();
    let c3=c3_r.take();
    let c4_r=pool.checkout();
    let c4=c4_r.take();
    let c5=pool.checkout();
    print(c5.unwrap_err());
    pool.checkin(move c3);
    pool.checkin(move c4);
    let c6_r=pool.checkout();
    let c6=c6_r.take();
    let killed=c6.execute("KILLME");
    print(killed.unwrap());
    pool.checkin(move c6);
    let _slept=time_sleep(0.3);
    let c7_r=pool.checkout();
    let c7=c7_r.take();
    let r7_r=c7.query("SELECT 1");
    let r7=r7_r.take();
    show(r7.cell(0,0));
    pool.checkin(move c7);
    print(pool.created);
}
'''


# ---- fake MySQL server (real protocol bytes) ----
def ok_packet(affected=0, insert_id=0, status=2, warnings=0):
    return (b"\x00" + lenenc(affected) + lenenc(insert_id)
            + struct.pack("<HH", status, warnings))


def err_packet(code, state, message):
    return (b"\xff" + struct.pack("<H", code) + b"#"
            + state.encode() + message.encode())


def eof_packet(status=2, warnings=0):
    return b"\xfe" + struct.pack("<HH", warnings, status)


def column_def(name, type_code, flags=0, charset=45,
               collen=255, decimals=0):
    out = b""
    for field in ("def", "app", "t", "t", name, name):
        out += lenenc_str(field)
    out += lenenc(12)
    out += struct.pack("<H", charset)
    out += struct.pack("<I", collen)
    out += bytes([type_code])
    out += struct.pack("<H", flags)
    out += bytes([decimals]) + b"\x00\x00"
    return out


def result_set(columns, rows, binary=False, warnings=0):
    """columns: [(name,type,flags)]; rows: list of value
    lists (text: str/bytes/None; binary: typed values)."""
    packets = [lenenc(len(columns))]
    packets += [column_def(n, t, f) for n, t, f in columns]
    packets.append(eof_packet())
    for row in rows:
        if binary:
            packets.append(binary_row(columns, row))
        else:
            packets.append(b"".join(
                b"\xfb" if v is None else lenenc_str(v)
                for v in row))
    packets.append(eof_packet(warnings=warnings))
    return packets


def binary_value(type_code, value):
    if type_code == TYPE_TINY:
        return struct.pack("<B", value & 0xFF)
    if type_code in (TYPE_SHORT, TYPE_YEAR):
        return struct.pack("<H", value & 0xFFFF)
    if type_code in (TYPE_LONG, TYPE_INT24):
        return struct.pack("<I", value & 0xFFFFFFFF)
    if type_code == TYPE_LONGLONG:
        return struct.pack("<Q", value & 0xFFFFFFFFFFFFFFFF)
    if type_code == TYPE_FLOAT:
        return struct.pack("<f", value)
    if type_code == TYPE_DOUBLE:
        return struct.pack("<d", value)
    if type_code in (TYPE_DATE, TYPE_DATETIME,
                     TYPE_TIMESTAMP, TYPE_TIME):
        return bytes([len(value)]) + value
    return lenenc_str(value)


def binary_row(columns, values):
    bitmap = bytearray((len(columns) + 7 + 2) // 8)
    body = b""
    for i, ((_, type_code, _), value) in enumerate(
            zip(columns, values)):
        if value is None:
            bit = i + 2
            bitmap[bit // 8] |= 1 << (bit % 8)
        else:
            body += binary_value(type_code, value)
    return b"\x00" + bytes(bitmap) + body


def datetime_bytes(y, mo, d, h=None, mi=0, s=0, micros=None):
    out = struct.pack("<HBBB", y, mo, d, 0)[:4]
    out = struct.pack("<H", y) + bytes([mo, d])
    if h is None:
        return out
    out += bytes([h, mi, s])
    if micros is not None:
        out += struct.pack("<I", micros)
    return out


def time_bytes(sign, days, h, mi, s, micros=None):
    out = bytes([sign]) + struct.pack("<I", days)
    out += bytes([h, mi, s])
    if micros is not None:
        out += struct.pack("<I", micros)
    return out


class FakeConn:
    """One connection; records protocol violations."""

    def __init__(self, conn, errors, events):
        self.conn = conn
        self.errors = errors
        self.events = events
        self.buf = b""
        self.seq = 0

    def expect(self, cond, what):
        if not cond:
            self.errors.append(what)
        return cond

    def _read_exactly(self, n):
        while len(self.buf) < n:
            chunk = self.conn.recv(262144)
            if not chunk:
                raise ConnectionError("client closed early")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def read_packet(self):
        payload = b""
        while True:
            head = self._read_exactly(4)
            length = int.from_bytes(head[:3], "little")
            self.expect(head[3] == self.seq,
                        f"client seq {head[3]} != {self.seq}")
            self.seq = (self.seq + 1) % 256
            payload += self._read_exactly(length)
            if length < 0xFFFFFF:
                return payload

    def send_packet(self, payload):
        self.conn.sendall(packet(payload, self.seq))
        # advance by physical packet count
        n = len(payload)
        count = n // 0xFFFFFF + 1
        self.seq = (self.seq + count) % 256

    def send_packets(self, payloads):
        for payload in payloads:
            self.send_packet(payload)

    def command(self):
        """Read one command (seq resets to 0)."""
        self.seq = 0
        payload = self.read_packet()
        return payload

    def reply(self, payloads):
        if isinstance(payloads, bytes):
            payloads = [payloads]
        self.send_packets(payloads)

    def handshake(self, plugin, salt=SALT):
        self.seq = 0
        self.send_packet(handshake_payload(plugin, salt))
        response = self.read_packet()
        self.verify_response(response, plugin, salt)
        return response

    def verify_response(self, response, plugin, salt):
        token_fn = (native_token if plugin
                    == "mysql_native_password"
                    else caching_token)
        expected = expected_handshake_response(
            "Nox", token_fn(PASSWORD, salt), "app", plugin)
        self.expect(response == expected,
                    "handshake response bytes differ: "
                    f"{response.hex()} != {expected.hex()}")
        caps = struct.unpack("<I", response[:4])[0]
        self.expect(not caps & CAP_DEPRECATE_EOF,
                    "client requested DEPRECATE_EOF")
        self.expect(not caps & CAP_MULTI_RESULTS,
                    "client requested MULTI_RESULTS")
        self.events.append(f"auth:{plugin}")

    def auth_ok(self):
        self.send_packet(ok_packet())


def serve_once(handler, errors, events):
    """Run handler on one accepted connection; return port
    and thread. Handler receives a FakeConn."""
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    srv.settimeout(30)
    port = srv.getsockname()[1]

    def run():
        try:
            conn, _ = srv.accept()
            conn.settimeout(30)
            try:
                handler(FakeConn(conn, errors, events))
            except (ConnectionError, OSError) as exc:
                errors.append(f"server conn: {exc!r}")
            finally:
                conn.close()
        except OSError as exc:
            errors.append(f"server accept: {exc!r}")
        finally:
            srv.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return port, thread


TEXT_COLUMNS = [
    ("id", TYPE_LONGLONG, FLAG_UNSIGNED),
    ("name", TYPE_VAR_STRING, 0),
    ("amount", TYPE_NEWDECIMAL, 0),
    ("created", TYPE_DATETIME, 0),
    ("data", TYPE_BLOB, FLAG_BINARY),
    ("score", TYPE_DOUBLE, 0),
    ("note", TYPE_VAR_STRING, 0),
    ("flags_bit", TYPE_BIT, 0),
]
BINARY_COLUMNS = [
    ("a", TYPE_LONGLONG, 0), ("b", TYPE_DOUBLE, 0),
    ("c", TYPE_NEWDECIMAL, 0), ("d", TYPE_DATETIME, 0),
    ("e", TYPE_BLOB, FLAG_BINARY),
    ("f", TYPE_VAR_STRING, 0),
    ("g", TYPE_TINY, FLAG_UNSIGNED), ("h", TYPE_FLOAT, 0),
    ("i", TYPE_DATE, 0), ("j", TYPE_TIME, 0),
    ("k", TYPE_TIMESTAMP, 0), ("l", TYPE_BIT, 0),
    ("m", TYPE_JSON, 0), ("n", TYPE_YEAR, 0),
    ("o", TYPE_INT24, 0), ("p", TYPE_SHORT, FLAG_UNSIGNED),
]


def prepare_reply(fc, stmt_id, params, columns):
    packets = [b"\x00" + struct.pack("<IHH", stmt_id,
                                     len(columns), params)
               + b"\x00" + struct.pack("<H", 0)]
    if params:
        packets += [column_def("?", TYPE_VAR_STRING, 0)] * params
        packets.append(eof_packet())
    if columns:
        packets += [column_def(n, t, f)
                    for n, t, f in columns]
        packets.append(eof_packet())
    fc.reply(packets)


def native_handler(fc):
    fc.handshake("mysql_native_password")
    fc.auth_ok()
    while True:
        payload = fc.command()
        code = payload[0]
        if code == 1:                       # COM_QUIT
            fc.events.append("quit")
            return
        if code == 14:                      # COM_PING
            fc.reply(ok_packet())
            continue
        if code == 2:                       # COM_INIT_DB
            fc.events.append("init_db:"
                             + payload[1:].decode())
            fc.reply(ok_packet())
            continue
        if code == 25:                      # COM_STMT_CLOSE
            stmt_id = struct.unpack("<I", payload[1:5])[0]
            fc.events.append(f"close:{stmt_id}")
            continue
        if code == 26:                      # COM_STMT_RESET
            stmt_id = struct.unpack("<I", payload[1:5])[0]
            fc.events.append(f"reset:{stmt_id}")
            fc.reply(ok_packet())
            continue
        if code == 22:                      # COM_STMT_PREPARE
            sql = payload[1:].decode()
            fc.events.append("prepare:" + sql)
            if sql.startswith("SELECT a FROM t"):
                prepare_reply(fc, 7, 2, BINARY_COLUMNS)
            elif sql.startswith("INSERT INTO t VALUES(?,"):
                prepare_reply(fc, 8, 3, [])
            elif sql == "SELECT ?":
                prepare_reply(fc, 9, 1,
                              [("x", TYPE_LONG, 0)])
            else:
                fc.expect(False, f"unexpected prepare {sql!r}")
                fc.reply(err_packet(1064, "42000", "syntax"))
            continue
        if code == 23:                      # COM_STMT_EXECUTE
            stmt_id = struct.unpack("<I", payload[1:5])[0]
            fc.events.append(f"execute:{stmt_id}")
            if stmt_id == 7:
                fc.expect(payload == expected_execute(7, [
                    ("int", 7), ("string", "o'clock")]),
                    "execute 7 payload bytes differ")
                fc.reply(result_set(BINARY_COLUMNS, [
                    [-5, 2.5, "123.4500",
                     datetime_bytes(2026, 12, 19, 17, 19,
                                    23, 123456),
                     b"\x00\x01\xff", None, 200, 1.5,
                     datetime_bytes(2026, 12, 19),
                     time_bytes(1, 1, 2, 3, 4, 500000),
                     datetime_bytes(2026, 1, 2, 3, 4, 5),
                     b"\x01\x00", '{"a":1}', 2026,
                     -8388608, 65535],
                    [-9223372036854775808, 0.1, "0.0000",
                     b"", b"", "hi", 0, 0.5, b"", b"",
                     datetime_bytes(2026, 1, 2), b"\x00",
                     "null", 0, 8388607, 0],
                ], binary=True))
            elif stmt_id == 8:
                fc.expect(payload == expected_execute(8, [
                    ("null", None), ("double", 2.5),
                    ("blob", b"\x00\xff")]),
                    "execute 8 payload bytes differ")
                fc.reply(ok_packet(affected=3, insert_id=99))
            elif stmt_id == 9:
                fc.expect(payload == expected_execute(
                    9, [("int", 99)]),
                    "execute 9 payload bytes differ")
                fc.reply(result_set(
                    [("x", TYPE_LONG, 0)], [[99]],
                    binary=True))
            else:
                fc.expect(False,
                          f"unexpected execute {stmt_id}")
                fc.reply(err_packet(1243, "HY000", "no stmt"))
            continue
        if code == 3:                       # COM_QUERY
            sql = payload[1:].decode(errors="replace")
            if sql.startswith("SELECT id,name"):
                fc.reply(result_set(TEXT_COLUMNS, [
                    ["18446744073709551615", "o'clock",
                     "123.4500", "2026-12-19 17:19:23",
                     b"\x00\xffblob", "2.5", None,
                     b"\x01\x00"],
                    ["7", "x", "-0.01",
                     "2026-12-19 17:19:23", b"", "0.1", "",
                     b"\x00"],
                ], warnings=1))
            elif sql == "INSERT INTO t VALUES(1)":
                fc.reply(ok_packet(affected=1, insert_id=42))
            elif sql == "SELECT * FROM nope":
                fc.reply(err_packet(
                    1146, "42S02",
                    "Table 'app.nope' doesn't exist"))
            elif sql in ("BEGIN", "COMMIT"):
                fc.events.append(sql.lower())
                fc.reply(ok_packet())
            elif sql == "SELECT BIG":
                fc.reply(result_set(
                    [("data", TYPE_BLOB, FLAG_BINARY)],
                    [[b"ab" * 8388610]]))
            elif sql.startswith("SELECT /*"):
                fc.expect(len(payload) > 0xFFFFFF,
                          "big query was not split/assembled")
                fc.events.append("big-query")
                fc.reply(ok_packet())
            else:
                fc.expect(False, f"unexpected query {sql!r}")
                fc.reply(err_packet(1064, "42000", "syntax"))
            continue
        fc.expect(False, f"unexpected command {code}")
        return


def simple_loop(fc):
    while True:
        payload = fc.command()
        if payload[0] == 1:
            fc.events.append("quit")
            return
        if payload[0] == 14:
            fc.reply(ok_packet())
        elif payload == b"\x03SELECT 1":
            fc.reply(result_set(
                [("1", TYPE_LONGLONG, 0)], [["1"]]))
        else:
            fc.expect(False, f"unexpected {payload!r}")
            return


def caching_handler(fc):
    fc.handshake("caching_sha2_password")
    fc.send_packet(b"\x01\x03")             # fast auth ok
    fc.auth_ok()
    simple_loop(fc)


def switch_handler(fc):
    fc.handshake("mysql_native_password")
    fc.send_packet(b"\xfe" + b"caching_sha2_password\x00"
                   + SALT2 + b"\x00")
    token = fc.read_packet()
    fc.expect(token == caching_token(PASSWORD, SALT2),
              "auth-switch token bytes differ")
    fc.events.append("auth-switch")
    fc.send_packet(b"\x01\x03")
    fc.auth_ok()
    simple_loop(fc)


def fullauth_handler(fc):
    fc.handshake("caching_sha2_password")
    fc.send_packet(b"\x01\x04")             # full auth (RSA)
    try:
        fc.read_packet()
        fc.expect(False, "client answered full-auth request")
    except (ConnectionError, OSError):
        fc.events.append("fullauth-refused")


def badpass_handler(fc):
    fc.handshake("mysql_native_password")
    fc.send_packet(err_packet(
        1045, "28000",
        "Access denied for user 'Nox'@'%' (using password: YES)"))
    try:
        fc.read_packet()
        fc.expect(False, "client continued after ERR")
    except (ConnectionError, OSError):
        fc.events.append("denied")


def pool_handler(fc):
    fc.events.append("conn")
    fc.handshake("mysql_native_password")
    fc.auth_ok()
    while True:
        payload = fc.command()
        if payload[0] == 1:
            return
        if payload[0] == 14:
            fc.reply(ok_packet())
        elif payload == b"\x03SELECT 1":
            fc.reply(result_set(
                [("1", TYPE_LONGLONG, 0)], [["1"]]))
        elif payload == b"\x03KILLME":
            fc.reply(ok_packet())
            fc.events.append("killed-idle")
            return                          # socket closes
        else:
            fc.expect(False, f"pool unexpected {payload!r}")
            return


def run_scenario(exe, mode, handler, expected_lines,
                 expected_events=None):
    errors, events = [], []
    port, thread = serve_once(handler, errors, events)
    r = subprocess.run([str(exe), mode, str(port)],
                       capture_output=True, text=True,
                       timeout=120)
    thread.join(10)
    check(f"{mode} rc", r.returncode == 0, r.stderr[:400])
    check(f"{mode} heap", "0 live blocks" in r.stderr,
          r.stderr[:200])
    check(f"{mode} lines",
          r.stdout.splitlines() == expected_lines,
          f"got {r.stdout.splitlines()!r}")
    check(f"{mode} server protocol", errors == [],
          "; ".join(errors))
    if expected_events is not None:
        check(f"{mode} server events",
              events == expected_events, f"got {events!r}")


def run_pool(exe):
    errors, events = [], []
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    srv.settimeout(30)
    port = srv.getsockname()[1]
    threads = []

    def accept_loop():
        try:
            while True:
                conn, _ = srv.accept()
                conn.settimeout(30)

                def run(conn=conn):
                    try:
                        pool_handler(FakeConn(conn, errors,
                                              events))
                    except (ConnectionError, OSError):
                        pass
                    finally:
                        conn.close()
                t = threading.Thread(target=run, daemon=True)
                t.start()
                threads.append(t)
        except OSError:
            pass

    acceptor = threading.Thread(target=accept_loop,
                                daemon=True)
    acceptor.start()
    r = subprocess.run([str(exe), "pool", str(port)],
                       capture_output=True, text=True,
                       timeout=120)
    srv.close()
    for t in threads:
        t.join(5)
    check("pool rc", r.returncode == 0, r.stderr[:400])
    check("pool heap", "0 live blocks" in r.stderr,
          r.stderr[:200])
    check("pool lines",
          r.stdout.splitlines() == ["1", "0", "11", "0",
                                    "1", "2"],
          f"got {r.stdout.splitlines()!r}")
    check("pool server protocol", errors == [],
          "; ".join(errors))
    check("pool connections (reuse+exhaust+reconnect=3)",
          events.count("conn") == 3
          and "killed-idle" in events,
          f"got {events!r}")


def main():
    mysqld = shutil.which("mysqld") or shutil.which("mariadbd")
    if mysqld:
        skip("mysql live",
             f"{mysqld} present but live harness not run; "
             "fake-server proof only")
    else:
        skip("mysql live",
             "mysqld/mariadbd absent; fake-server proof only")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        run_unit(tmp)
        exe = build(tmp, "mysql_client", CLIENT)
        if exe:
            run_scenario(exe, "native", native_handler, [
                "8.0.36-fake", "42", "mysql_native_password",
                "2", "amount", "NEWDECIMAL",
                "18446744073709551615", "o'clock", "123.4500",
                "2026-12-19 17:19:23", "00ff626c6f62", "2.5",
                "true", "256", "x", "0", "1",
                "1", "42", "true", "1004", "1146", "42S02",
                "Table 'app.nope' doesn't exist",
                "7", "2", "16", "2",
                "-5", "2.5", "123.4500",
                "2026-12-19 17:19:23.123456", "0001ff",
                "true", "200", "1.5", "2026-12-19",
                "-26:03:04.500000", "2026-01-02 03:04:05",
                "256", '{"a":1}', "2026", "-8388608", "65535",
                "-9223372036854775808", "0.1",
                "0000-00-00 00:00:00", "0000-00-00",
                "00:00:00", "2026-01-02 00:00:00",
                "8", "3", "0", "3", "99",
                "0", "0", "0", "0", "0",
                "99", "22", "0", "16777220", "97", "98",
            ], expected_events=[
                "auth:mysql_native_password",
                "prepare:SELECT a FROM t WHERE id=? AND name=?",
                "execute:7", "close:7",
                "prepare:INSERT INTO t VALUES(?,?,?)",
                "execute:8", "reset:8", "close:8",
                "init_db:other", "begin", "commit",
                "prepare:SELECT ?", "execute:9", "close:9",
                "prepare:SELECT ?", "close:9",
                "big-query", "quit",
            ])
            run_scenario(exe, "caching", caching_handler,
                         ["caching_sha2_password", "1", "0"],
                         ["auth:caching_sha2_password", "quit"])
            run_scenario(exe, "switch", switch_handler,
                         ["caching_sha2_password", "1", "0"],
                         ["auth:mysql_native_password",
                          "auth-switch", "quit"])
            run_scenario(exe, "fullauth", fullauth_handler,
                         ["true", "1007"],
                         ["auth:caching_sha2_password",
                          "fullauth-refused"])
            run_scenario(exe, "badpass", badpass_handler,
                         ["true", "1004"],
                         ["auth:mysql_native_password",
                          "denied"])
            run_pool(exe)
    print(f"mysql: {checks} checks, {len(failures)} failures, "
          f"{len(skips)} skipped (fake-server proof; "
          f"no live mysqld)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
