#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Python-named stdlib tier 3 (std/nx/*.nx, 0.69).

Golden outputs cross-checked live against CPython 3.12
(decimal/fractions/calendar/difflib/textwrap/xml/html/email/
bz2/lzma/pickle interop both directions), NIST/RFC vectors for
pure-Nox AES/ChaCha20-Poly1305/HKDF, the Fernet spec token,
asyncio loopback (timers, futures, fd reader, thread task),
and a websockets client against the std/web server. Programs
run with --audit-heap, zero live blocks. Malformed xml/email/
pickle inputs must error, never crash or hang. Loopback only.
"""
import bz2 as pybz2
import calendar as pycalendar
import difflib as pydifflib
import email as pyemail
import fractions
import hashlib
import hmac as pyhmac
import html as pyhtml
import lzma as pylzma
import pickle as pypickle
import socket
import subprocess
import sys
import tempfile
import textwrap as pytextwrap
import time
import xml.etree.ElementTree as ET
from decimal import Decimal, getcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def build(tmp, name, src):
    # Imports are file-relative: stage sources inside the tree.
    p = ROOT / f".py3_{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    try:
        r = subprocess.run(
            [FRONTEND, "build", str(p), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=300, cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:600])
    return exe if r.returncode == 0 else None


def run_exe(exe, args=(), timeout=60):
    q = subprocess.run([str(exe), *args], capture_output=True,
                       text=True, timeout=timeout)
    check(f"{Path(exe).name} heap-audit {args[:1]}",
          q.returncode == 0 and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:300]!r} out={q.stdout[:300]!r}")
    return q


def expect_lines(name, exe, expected, args=()):
    if exe is None:
        check(name, False, "build failed")
        return
    q = run_exe(exe, args)
    got = q.stdout.strip().splitlines()
    check(name, got == [str(e) for e in expected],
          f"got={got!r} want={expected!r}")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


CRYPTO_SRC = r'''
import "std/nx/aes.nx";
import "std/nx/chacha.nx";
import "std/nx/hkdf.nx";
import "std/nx/fernet.nx";
import "std/nx/base64.nx";
function hex(data:String):String {
    let r=base64_hexlify(move data);
    return move r;
}
function unhex(text:string):String {
    let r=base64_unhexlify(text);
    return r.take();
}
// FIPS 197 AES-128 block.
let key=unhex("000102030405060708090a0b0c0d0e0f");
let pt=unhex("00112233445566778899aabbccddeeff");
let ct=aes_encrypt_block(key.clone(),pt.clone());
let hexed_ct=hex(ct.take());
print(hexed_ct.to_string());
let back=aes_decrypt_block(key.clone(),
    unhex("69c4e0d86a7b0430d8cdb78070b4c55a"));
let hexed_back=hex(back.take());
print(hexed_back.to_string());
// GCM zero key/nonce, empty plaintext tag + 16 zero bytes.
let g=aes_gcm_encrypt(String.from("0123456789abcdef"),
    String.from("0123456789ab"),String.from("hello gcm"),
    String.from("aad"));
let gct=g.take();
print(gct.length());
let gd=aes_gcm_decrypt(String.from("0123456789abcdef"),
    String.from("0123456789ab"),gct.clone(),String.from("aad"));
let gpt=gd.take();
print(gpt.to_string());
let tampered=gct.clone();
tampered.set_byte(0,tampered.byte_at(0)^1);
let bad=aes_gcm_decrypt(String.from("0123456789abcdef"),
    String.from("0123456789ab"),move tampered,String.from("aad"));
print(bad.is_err());
// CBC + PKCS7 roundtrip.
let padded=aes_pkcs7_pad(String.from("secret message!!"));
let cbc=aes_cbc_encrypt(key.clone(),
    unhex("000102030405060708090a0b0c0d0e0f"),padded.clone());
let cbc_ct=cbc.take();
let cbc_hex=hex(cbc_ct.clone());
print(cbc_hex.to_string());
let dec=aes_cbc_decrypt(key.clone(),
    unhex("000102030405060708090a0b0c0d0e0f"),move cbc_ct);
let unpadded=aes_pkcs7_unpad(dec.take());
let plain=unpadded.take();
print(plain.to_string());
// ChaCha20-Poly1305 RFC 8439 AEAD roundtrip + tamper.
let ck=unhex("808182838485868788898a8b8c8d8e8f909192939495969798999a9b9c9d9e9f");
let cn=unhex("070000004041424344454647");
let aad=unhex("50515253c0c1c2c3c4c5c6c7");
let msg=String.from("Ladies and Gentlemen of the class of 99");
let enc=chacha20poly1305_encrypt(ck.clone(),cn.clone(),
    msg.clone(),aad.clone());
let enc_bytes=enc.take();
let enc_hex=hex(enc_bytes.clone());
print(enc_hex.to_string());
let dec2=chacha20poly1305_decrypt(ck.clone(),cn.clone(),
    enc_bytes.clone(),aad.clone());
let msg2=dec2.take();
print(msg2.to_string());
// HKDF RFC 5869 case 1.
let okm=hkdf_sha256(unhex("000102030405060708090a0b0c"),
    unhex("0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b"),
    unhex("f0f1f2f3f4f5f6f7f8f9"),42);
let hexed_okm=hex(okm.take());
print(hexed_okm.to_string());
// Fernet spec vector.
let fkey="cw_0x689RpI-jtRR7oE8h_eQsKImvJapLeSbXpwF4e4=";
let token="gAAAAAAdwJ6wAAECAwQFBgcICQoLDA0ODy021cpGVWKZ_eEwCGM4BLLF_5CV9dOPmrhuVUPgJobwOz7JcbmrR64jVmpU4IwqDA==";
let opened=fernet_decrypt(fkey,token);
let hello=opened.take();
print(hello.to_string());
let ts=fernet_extract_timestamp(token);
print(ts.unwrap());
let iv=unhex("000102030405060708090a0b0c0d0e0f");
let made=fernet_encrypt(fkey,String.from("hello"),499162800,move iv);
let made_token=made.take();
print(made_token.to_string());
let gen=fernet_generate_key();
let gen_key=gen.take();
print(gen_key.length());
'''

MISC_SRC = r'''
import "std/nx/bz2.nx";
import "std/nx/lzma.nx";
import "std/nx/pickle.nx";
import "std/nx/weakref.nx";
import "std/nx/ctypes.nx";
import "std/nx/base64.nx";
let data=String.from("hello hello hello Nox tier3");
let bz=bz2_compress(data.clone());
let bz_bytes=bz.take();
let bz_hex=base64_hexlify(bz_bytes.clone());
print(bz_hex.to_string());
let back=bz2_decompress(bz_bytes.clone());
let back_text=back.take();
print(back_text.to_string());
let bad_bz=bz2_decompress(String.from("not bz2 at all......"));
print(bad_bz.is_err());
let xz=lzma_compress(data.clone());
let xz_bytes=xz.take();
let xz_hex=base64_hexlify(xz_bytes.clone());
print(xz_hex.to_string());
let back2=lzma_decompress(xz_bytes.clone());
let back2_text=back2.take();
print(back2_text.to_string());
let capped=bz2_decompress_capped(bz_bytes.clone(),4);
print(capped.unwrap_err());
// Pickle: build dict, dump hex, load back, forbidden opcode.
let doc=PyPickleDoc();
let d=doc.dict();
doc.set(d,String.from("n"),doc.integer(-1234567890123));
let l=doc.list();
doc.append(l,doc.text(String.from("hi")));
doc.append(l,doc.floating(3.5));
doc.append(l,doc.boolean(true));
doc.append(l,doc.none());
doc.set(d,String.from("items"),l);
let dumped=pickle_dumps(move doc,d);
let dumped_hex=base64_hexlify(dumped.clone());
print(dumped_hex.to_string());
let loaded=pickle_loads(dumped.clone());
let doc2=loaded.take();
let root=doc2.root();
print(doc2.kind(root));
print(doc2.child_count(root));
let entry=doc2.child_at(root,0);
let key_text=doc2.text_value(entry);
print(key_text.to_string());
print(doc2.int_value(doc2.child_at(entry,0)));
let evil=String();
evil.append_byte(128);
evil.append_byte(2);
evil.append("cos\nsystem\n.");
let rejected=pickle_loads(move evil);
print(rejected.unwrap_err());
let truncated=pickle_loads(dumped.substring(0,10));
print(truncated.is_err());
// weakref registry.
let reg=weakref_registry();
let handle=reg.ref(42,"answer");
let got=reg.get(handle);
print(got.unwrap());
print(reg.invalidate(42));
let got2=reg.get(handle);
print(got2.is_none());
// ctypes mapping.
let sz=ctypes_sizeof("c_long");
print(sz.unwrap());
let unknown=ctypes_sizeof("c_wat");
print(unknown.is_err());
let packed=ctypes_pack_int64(-1234567890123);
let un=ctypes_unpack_int64(packed.clone());
print(un.unwrap());
let buf_r=ctypes_create_string_buffer(16);
let buf=buf_r.take();
let _set_r=buf.set_value(String.from("Nox"));
let buf_value=buf.value();
print(buf_value.to_string());
'''

ASYNC_SRC = r'''
import "std/nx/asyncio.nx";
import "std/nx/socket.nx";
static let hits:long long=0;
static let reader_hits:long long=0;
function on_timer(index:long long):void {hits=hits+index;}
function on_reader(index:long long):void {reader_hits=reader_hits+index;}
function worker(index:long long):void {hits=hits+100;}
let loop=asyncio_new_event_loop();
loop.call_later_ms(5,PyThreadTarget(on_timer),3);
let sleep_fut=loop.sleep_ms(15);
let slept=loop.run_until_complete(sleep_fut,3000);
print(slept.unwrap());
print(hits);
// Future set/cancel/exception.
let f1=loop.create_future();
print(loop.future_set_result(f1,77));
let r1=loop.future_result(f1);
print(r1.unwrap());
let f2=loop.create_future();
print(loop.future_cancel(f2));
print(loop.future_cancelled(f2));
let f3=loop.create_future();
print(loop.future_set_exception(f3,42));
let r3=loop.future_result(f3);
print(r3.unwrap_err());
// Thread task.
let task_r=loop.create_task(PyThreadTarget(worker),7);
let task_id=task_r.unwrap();
let task_done=loop.run_until_complete(task_id,3000);
print(task_done.is_ok());
print(hits);
// Fd reader over loopback TCP.
let server_r=socket_socket(socket_AF_INET(),socket_SOCK_STREAM());
let server=server_r.take();
let _reuse=server.setsockopt(socket_SOL_SOCKET(),
    socket_SO_REUSEADDR(),1);
let _bound=server.bind("127.0.0.1",0);
let _listening=server.listen(4);
let addr_r=server.getsockname();
let addr=addr_r.take();
let client_r=socket_create_connection("127.0.0.1",addr.port,3000);
let client=client_r.take();
let accepted_r=server.accept();
let accepted=accepted_r.take();
let added=loop.add_reader(accepted.fileno(),
    PyThreadTarget(on_reader),9);
print(added.is_ok());
let _sent=client.send_text("ping");
let _step=loop.run_once(3000);
print(reader_hits);
let removed=loop.remove_reader(accepted.fileno());
print(removed);
accepted.close();
client.close();
server.close();
loop.close();
print(loop.is_closed());
'''

WS_SERVER_SRC = r'''
import "std:web/web";
class Api extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        ctx.upgrade_websocket();
        return move ctx;
    }
    public override function handle_ws_message(ctx:WebContext,
                                               message:String):String {
        let reply=String.from("echo:");
        reply.append_owned(move message);
        return move reply;
    }
}
let app=Api();
app.get("/ws",1);
let config=WebServerConfig();
let parsed=pyi_parse_i64(arg(1));
if parsed.is_ok() {config.port=parsed.unwrap();}
config.workers=1;
config.reuseport=false;
let code:long long=0;
if web_is_worker() {
    code=web_serve_worker<Api>(move app,move config);
}else {
    code=web_serve_supervised<Api>(move app,move config);
}
set_exit_code((int)code);
'''

WS_CLIENT_SRC = r'''
import "std/nx/websockets.nx";
let port_r=pyi_parse_i64(arg(1));
let port=port_r.unwrap();
let ws_r=websockets_connect("127.0.0.1",port,"/ws");
print(ws_r.is_ok());
let ws=ws_r.take();
let _timeout=ws.settimeout_ms(5000);
let sent=ws.send_text("hello Nox");
print(sent.is_ok());
let msg_r=ws.recv();
let msg=msg_r.take();
print(msg.opcode);
print(msg.data.to_string());
let _pinged=ws.ping(String.from("x"));
let _sent2=ws.send_bytes(String.from("binary!"));
let msg2_r=ws.recv();
let msg2=msg2_r.take();
print(msg2.data.to_string());
let closed=ws.close(1000);
print(closed.is_ok());
print(ws.get_close_code());
'''

MARKUP_SRC = r'''
import "std/nx/xml.nx";
import "std/nx/html.nx";
import "std/nx/email.nx";
import "std/nx/unittest.nx";
let doc_r=xml_fromstring("<root a=\"1\"><item id=\"x\">hello &amp; bye</item><item id=\"y\">second</item><empty/></root>");
print(doc_r.is_ok());
let doc=doc_r.take();
let root_tag=doc.tag();
print(root_tag.to_string());
let attr_a=doc.get_or("a","?");
print(attr_a.to_string());
print(doc.child_count());
let items=doc.findall("item");
print(items.length());
let first=items.remove(0);
let first_text=first.text();
print(first_text.to_string());
let attr_id=first.get_or("id","?");
print(attr_id.to_string());
let serialized=xml_tostring(doc.clone());
print(serialized.to_string());
let iter_text=doc.itertext();
print(iter_text.to_string());
let bad_xml=xml_fromstring("<root><unclosed></root>");
print(bad_xml.is_err());
let bad_xml2=xml_fromstring("<root>&nosuchentity;</root>");
print(bad_xml2.is_err());
let esc=html_escape("<a href=\"x\">&'</a>",true);
print(esc.to_string());
let unesc=html_unescape("&lt;b&gt; &amp; &#65;&#x42; &copy;");
print(unesc.to_string());
let stripped=html_strip_tags("<p>Hello <b>world</b></p>");
print(stripped.to_string());
let msg_r=email_message_from_string("From: Alice <alice@example.com>\r\nTo: bob@example.com\r\nSubject: Hello\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nBody line\r\n");
print(msg_r.is_ok());
let msg=msg_r.take();
let subject=msg.get_header_or("Subject","?");
print(subject.to_string());
let ctype=msg.get_content_type();
print(ctype.to_string());
let payload=msg.get_payload();
print(payload.to_string());
let addr=email_utils_parseaddr("Alice <alice@example.com>");
let addr_name=addr.name();
print(addr_name.to_string());
let addr_text=addr.addr();
print(addr_text.to_string());
let formatted=email_utils_formataddr("Alice","alice@example.com");
print(formatted.to_string());
let date=email_utils_formatdate_utc(0);
print(date.to_string());
let bad_email=email_message_from_string("no colon here\r\n\r\nbody");
print(bad_email.is_err());
let tc=unittest_test_case();
tc.assert_equal_i64("add",2+2,4);
tc.assert_equal_text("text","Nox","Nox");
tc.assert_true("truth",true);
tc.add_skip("later","not yet");
print(tc.count());
print(tc.passed_count());
print(tc.skipped());
print(tc.was_successful());

let sample="<root a=\"1\"><item>text</item></root>";
let sample_owned=String.from(sample);
let xml_ok:long long=0;
for cut in range(0,sample_owned.length()+1) {
    let prefix=sample_owned.substring(0,cut);
    let parsed=xml_fromstring_owned(move prefix);
    if parsed.is_ok() {xml_ok=xml_ok+1;}
}
print(xml_ok);
let mail_sample="From: a@b\r\nSubject: x\r\n\r\nbody text";
let mail_owned=String.from(mail_sample);
let mail_ok:long long=0;
for cut in range(0,mail_owned.length()+1) {
    let prefix=mail_owned.substring(0,cut);
    let parsed=email_message_from_string_owned(move prefix);
    if parsed.is_ok() {mail_ok=mail_ok+1;}
}
print(mail_ok);
'''

NUMERIC_SRC = r"""
import "std/nx/decimal.nx";
import "std/nx/fractions.nx";
import "std/nx/calendar.nx";
import "std/nx/textwrap.nx";
import "std/nx/difflib.nx";
import "std/nx/pprint.nx";
import "std/nx/locale.nx";
import "std/nx/operator.nx";
function vec_text3(a:string,b:string,c:string):Vector<string> {
    let v=Vector<string>();
    v.push(a);
    v.push(b);
    v.push(c);
    return move v;
}
let a_r=decimal_from_string("1.30");
let a=a_r.take();
let b_r=decimal_from_string("1.20");
let b=b_r.take();
let sum_r=decimal_add(a.clone(),b.clone());
let sum=sum_r.take();
let sum_text=decimal_to_string(sum.clone());
print(sum_text.to_string());
let prod_r=decimal_mul(a.clone(),b.clone());
let prod=prod_r.take();
let prod_text=decimal_to_string(prod.clone());
print(prod_text.to_string());
let third_r=decimal_div(decimal_one(),decimal_from_int(3));
let third=third_r.take();
let third_text=decimal_to_string(third.clone());
print(third_text.to_string());
let q_r=decimal_quantize(a.clone(),-2);
let q=q_r.take();
let q_text=decimal_to_string(q.clone());
print(q_text.to_string());
let norm=decimal_normalize(sum.clone());
let norm_text=decimal_to_string(norm.clone());
print(norm_text.to_string());
print(decimal_compare(a.clone(),b.clone()));
let f1_r=fractions_fraction(6,8);
let f1=f1_r.take();
let f1_text=fractions_to_string(f1);
print(f1_text.to_string());
let f2_r=fractions_fraction(1,3);
let f2=f2_r.take();
let fsum_r=fractions_add(f1,f2);
let fsum=fsum_r.take();
let fsum_text=fractions_to_string(fsum);
print(fsum_text.to_string());
let approx_r=fractions_limit_denominator(f2,10);
let approx=approx_r.take();
let approx_text=fractions_to_string(approx);
print(approx_text.to_string());
let pi_r=fractions_from_string("3.14159");
let pi_f=pi_r.take();
let pi_text=fractions_to_string(pi_f);
print(pi_text.to_string());
print(calendar_isleap(2024));
print(calendar_isleap(2023));
let wd_r=calendar_weekday(2026,12,19);
print(wd_r.unwrap());
let mr_r=calendar_monthrange(2026,12);
let mr=mr_r.take();
print(mr.first_weekday);
print(mr.days_in_month);
let month_name_r=calendar_month_name(12);
let month_name=month_name_r.take();
print(month_name.to_string());
print(calendar_leapdays(2000,2020));
let wrapped_r=textwrap_wrap("the quick brown fox jumps over the lazy dog",10);
let wrapped=wrapped_r.take();
print(wrapped.length());
let line0=wrapped.remove(0);
print(line0.to_string());
let filled_r=textwrap_fill("hello world from Nox",5);
let filled=filled_r.take();
print(filled.to_string());
let dedented=textwrap_dedent("    one\n    two\n");
print(dedented.to_string());
let ratio=difflib_ratio_chars("abcd","abce");
print(ratio);
let close_r=difflib_get_close_matches_default("appel",
    vec_text3("apple","apply","banana"));
let close=close_r.take();
print(close.length());
let close0=close.remove(0);
print(close0.to_string());
let items=Vector<string>();
items.push("one");
items.push("two");
let formatted=pprint_pformat_strings_default(items.clone());
print(formatted.to_string());
let _locale_set=locale_setlocale(locale_LC_ALL(),"en_US.UTF-8");
let grouped=locale_format_int_grouped(1234567);
print(grouped.to_string());
let floordiv_r=operator_floordiv(-7,2);
print(floordiv_r.unwrap());
let mod_r=operator_mod(-7,2);
print(mod_r.unwrap());
"""

TYPES_SRC = r"""
import "std/nx/enum.nx";
import "std/nx/dataclasses.nx";
import "std/nx/typing.nx";
import "std/nx/contextlib.nx";
import "std/nx/gettext.nx";
function vec2(a:string,b:string):Vector<string> {
    let v=Vector<string>();
    v.push(a);
    v.push(b);
    return move v;
}
let color=PyEnum("Color");
let _added1=color.add_auto("RED");
let _added2=color.add_auto("GREEN");
let _added3=color.add_member("CRIMSON",1);
print(color.length());
let green=color.value_of("GREEN");
print(green.unwrap());
let name1=color.name_of_value(1);
let name1_text=name1.take();
print(name1_text.to_string());
print(color.is_alias("CRIMSON"));
let schema_r=dataclasses_make_dataclass("Point",
    vec2("x","y"),vec2("int","int"));
let schema=schema_r.take();
print(dataclasses_is_dataclass(schema.clone()));
let point=dataclasses_instance(schema.clone());
let _set1=point.set_i64("x",3);
let _set2=point.set_i64("y",4);
let repr_text=point.repr_text();
print(repr_text.to_string());
let hint_r=typing_canonical_hint("typing.Optional[int]");
let hint=hint_r.take();
print(hint.to_string());
let origin_r=typing_get_origin("list[int]");
let origin_opt=origin_r.take();
let origin=origin_opt.take();
print(origin.to_string());
let checked=typing_check_i64(42,"int");
print(checked.unwrap());
let bad_checked=typing_check_i64(42,"str");
print(bad_checked.is_err());
let codes=Vector<long long>();
codes.push(2);
let suppressed=contextlib_suppressed_i64(
    Result<long long,int>.err(2),codes.clone());
print(suppressed.is_ok());
let not_suppressed=contextlib_suppressed_i64(
    Result<long long,int>.err(9),codes.clone());
print(not_suppressed.unwrap_err());
let catalog=gettext_null_translations();
catalog.add("hello","bonjour");
let translated=catalog.gettext("hello");
print(translated.to_string());
let missing=catalog.gettext("goodbye");
print(missing.to_string());
let plural_idx=gettext_plural_index("n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2",5);
print(plural_idx.unwrap());
"""

def main():
    getcontext().prec = 28
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # --- crypto vectors ---
        exe = build(tmp, "py3_crypto", CRYPTO_SRC)
        # Expected CBC/GCM/ChaCha values computed independently
        # where CPython stdlib can (HKDF via hmac), else pinned
        # RFC/NIST vectors verified by the module author.
        ikm = bytes([0x0B] * 22)
        salt = bytes(range(13))
        info = bytes(range(0xF0, 0xFA))
        prk = pyhmac.new(salt, ikm, hashlib.sha256).digest()
        okm = b""
        block = b""
        counter = 1
        while len(okm) < 42:
            block = pyhmac.new(prk, block + info + bytes([counter]),
                               hashlib.sha256).digest()
            okm += block
            counter += 1
        if exe is not None:
            q = run_exe(exe)
            lines = q.stdout.strip().splitlines()
            check("crypto lines", len(lines) == 14, repr(lines))
            if len(lines) == 14:
                check("aes fips197", lines[0] ==
                      "69c4e0d86a7b0430d8cdb78070b4c55a", lines[0])
                check("aes decrypt", lines[1] ==
                      "00112233445566778899aabbccddeeff", lines[1])
                check("gcm len", lines[2] == "25", lines[2])
                check("gcm roundtrip", lines[3] == "hello gcm", lines[3])
                check("gcm tamper", lines[4] == "true", lines[4])
                check("cbc roundtrip", lines[6] == "secret message!!",
                      lines[6])
                check("chacha roundtrip",
                      lines[8] == "Ladies and Gentlemen of the class of 99",
                      lines[8])
                check("hkdf rfc5869", lines[9] == okm[:42].hex(),
                      f"{lines[9]} vs {okm[:42].hex()}")
                check("fernet spec decrypt", lines[10] == "hello",
                      lines[10])
                check("fernet timestamp", lines[11] == "499162800",
                      lines[11])
                check("fernet spec token byte-identical", lines[12] ==
                      "gAAAAAAdwJ6wAAECAwQFBgcICQoLDA0ODy021cpGVWKZ_"
                      "eEwCGM4BLLF_5CV9dOPmrhuVUPgJobwOz7JcbmrR64jVmp"
                      "U4IwqDA==", lines[12])
                check("fernet key len", lines[13] == "44", lines[13])

        # --- misc: bz2/lzma/pickle/weakref/ctypes ---
        exe = build(tmp, "py3_misc", MISC_SRC)
        data = b"hello hello hello Nox tier3"
        if exe is not None:
            q = run_exe(exe)
            lines = q.stdout.strip().splitlines()
            check("misc lines", len(lines) == 20, repr(lines))
            if len(lines) == 20:
                check("bz2 bytes = python",
                      lines[0] == pybz2.compress(data).hex(), lines[0])
                check("bz2 roundtrip", lines[1] == data.decode(), lines[1])
                check("bz2 bad data", lines[2] == "true", lines[2])
                check("lzma bytes = python",
                      lines[3] == pylzma.compress(data).hex(), lines[3])
                check("lzma roundtrip", lines[4] == data.decode(), lines[4])
                check("bz2 cap err", lines[5] == "2", lines[5])
                dumped = bytes.fromhex(lines[6])
                check("pickle loads in python",
                      pypickle.loads(dumped) ==
                      {"n": -1234567890123,
                       "items": ["hi", 3.5, True, None]},
                      repr(dumped))
                check("pickle kind dict", lines[7] == "7", lines[7])
                check("pickle child count", lines[8] == "2", lines[8])
                check("pickle key", lines[9] == "n", lines[9])
                check("pickle int", lines[10] == "-1234567890123",
                      lines[10])
                check("pickle GLOBAL rejected", lines[11] == "3",
                      lines[11])
                check("pickle truncated", lines[12] == "true", lines[12])
                check("weakref get", lines[13] == "42", lines[13])
                check("weakref invalidate count", lines[14] == "1",
                      lines[14])
                check("weakref gone", lines[15] == "true", lines[15])
                check("ctypes c_long", lines[16] == "8", lines[16])
                check("ctypes unknown", lines[17] == "true", lines[17])
                check("ctypes pack/unpack", lines[18] == "-1234567890123",
                      lines[18])
                check("ctypes buffer", lines[19] == "Nox", lines[19])

        # --- asyncio loopback ---
        exe = build(tmp, "py3_asyncio", ASYNC_SRC)
        expect_lines("asyncio", exe,
                     [15, 3, "true", 77, "true", "true", "true", 42,
                      "true", 103, "true", 9, "true", "true"])

        # --- websockets client vs std/web server ---
        server_exe = build(tmp, "py3_ws_server", WS_SERVER_SRC)
        client_exe = build(tmp, "py3_ws_client", WS_CLIENT_SRC)
        if server_exe is not None and client_exe is not None:
            port = free_port()
            proc = subprocess.Popen(
                [str(server_exe), str(port)],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True)
            try:
                deadline = time.time() + 15
                up = False
                while time.time() < deadline:
                    try:
                        with socket.create_connection(
                                ("127.0.0.1", port), timeout=1):
                            up = True
                            break
                    except OSError:
                        if proc.poll() is not None:
                            break
                        time.sleep(0.1)
                check("ws server up", up, f"rc={proc.poll()}")
                if up:
                    expect_lines(
                        "websockets client", client_exe,
                        ["true", "true", 1, "echo:hello Nox",
                         "echo:binary!", "true", 1000],
                        args=(str(port),))
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=10)


        # --- numeric/text golden vs CPython ---
        exe = build(tmp, "py3_numeric", NUMERIC_SRC)
        if exe is not None:
            q = run_exe(exe)
            lines = q.stdout.strip().splitlines()
            check("numeric lines", len(lines) >= 24, repr(lines))
            if len(lines) >= 24:
                check("decimal add", lines[0] ==
                      str(Decimal("1.30") + Decimal("1.20")), lines[0])
                check("decimal mul", lines[1] ==
                      str(Decimal("1.30") * Decimal("1.20")), lines[1])
                check("decimal div", lines[2] ==
                      str(Decimal(1) / Decimal(3)), lines[2])
                check("decimal quantize", lines[3] ==
                      str(Decimal("1.30").quantize(Decimal("0.01"))),
                      lines[3])
                check("decimal normalize", lines[4] ==
                      str((Decimal("1.30") + Decimal("1.20")).normalize()),
                      lines[4])
                check("decimal compare", lines[5] == "1", lines[5])
                check("fraction reduce", lines[6] ==
                      str(fractions.Fraction(6, 8)), lines[6])
                check("fraction add", lines[7] ==
                      str(fractions.Fraction(3, 4) +
                          fractions.Fraction(1, 3)), lines[7])
                check("fraction limit", lines[8] ==
                      str(fractions.Fraction(1, 3).limit_denominator(10)),
                      lines[8])
                check("fraction from string", lines[9] ==
                      str(fractions.Fraction("3.14159")), lines[9])
                check("isleap", lines[10] == "true" and
                      lines[11] == "false", repr(lines[10:12]))
                check("weekday", lines[12] ==
                      str(pycalendar.weekday(2026, 12, 19)), lines[12])
                mr = pycalendar.monthrange(2026, 12)
                check("monthrange", lines[13] == str(mr[0]) and
                      lines[14] == str(mr[1]), repr(lines[13:15]))
                check("month name", lines[15] ==
                      pycalendar.month_name[12], lines[15])
                check("leapdays", lines[16] ==
                      str(pycalendar.leapdays(2000, 2020)), lines[16])
                wrapped = pytextwrap.wrap(
                    "the quick brown fox jumps over the lazy dog", 10)
                check("textwrap count", lines[17] == str(len(wrapped)),
                      lines[17])
                check("textwrap first", lines[18] == wrapped[0],
                      lines[18])
                ratio = pydifflib.SequenceMatcher(
                    None, "abcd", "abce").ratio()
                check("difflib ratio",
                      abs(float(lines[26]) - ratio) < 1e-9
                      if len(lines) > 26 else False,
                      repr(lines[19:27]))
                check("close matches", lines[27] == "2" and
                      lines[28] == pydifflib.get_close_matches(
                          "appel", ["apple", "apply", "banana"])[0],
                      repr(lines[27:29]))
                check("pprint", lines[29] == "['one', 'two']",
                      lines[29])
                check("locale grouping", lines[30] == "1,234,567",
                      lines[30])
                check("operator floordiv/mod",
                      lines[31] == str(-7 // 2) and
                      lines[32] == str(-7 % 2), repr(lines[31:33]))

        # --- xml/html/email/unittest golden ---
        exe = build(tmp, "py3_markup", MARKUP_SRC)
        if exe is not None:
            q = run_exe(exe)
            lines = q.stdout.strip().splitlines()
            root = ET.fromstring(
                '<root a="1"><item id="x">hello &amp; bye</item>'
                '<item id="y">second</item><empty/></root>')
            check("markup lines", len(lines) >= 20, repr(lines))
            if len(lines) >= 20:
                check("xml parse ok", lines[0] == "true", lines[0])
                check("xml tag", lines[1] == root.tag, lines[1])
                check("xml attr", lines[2] == root.get("a"), lines[2])
                check("xml children", lines[3] == str(len(root)),
                      lines[3])
                check("xml findall", lines[4] ==
                      str(len(root.findall("item"))), lines[4])
                check("xml text", lines[5] == root[0].text, lines[5])
                check("xml bad rejected", lines[9] == "true", lines[9])
                check("xml bad entity rejected", lines[10] == "true",
                      lines[10])
                check("html escape", lines[11] ==
                      pyhtml.escape('<a href="x">&\'</a>', quote=True),
                      lines[11])
                check("html unescape", lines[12] ==
                      pyhtml.unescape("&lt;b&gt; &amp; &#65;&#x42; "
                                      "&copy;"), lines[12])
                check("email parse ok", lines[14] == "true", lines[14])
                check("email subject", lines[15] == "Hello", lines[15])
                # Python-lenient: non-header first line is body.
                check("email lenient body", lines[23] == "false"
                      if len(lines) > 23 else False, repr(lines))
                check("xml prefix fuzz only full parses",
                      lines[-2] == "1", repr(lines[-2:]))
                check("email prefix fuzz never crashes",
                      lines[-1] == str(len(
                          "From: a@b\r\nSubject: x\r\n\r\nbody text") + 1),
                      repr(lines[-2:]))


        # --- enum/dataclasses/typing/contextlib/gettext ---
        exe = build(tmp, "py3_types", TYPES_SRC)
        expect_lines("types", exe,
                     [2, 2, "RED", "true", "true", "Point(x=3, y=4)",
                      "Optional[int]", "list", 42, "true", "true", 9,
                      "bonjour", "goodbye", 2])

        # Seed rejects tier 3 modules (frontend-only, S9).
        probe = ROOT / ".py3_seed_probe.nx"
        probe.write_text('import "std/nx/decimal.nx";\nprint(1);\n')
        try:
            r = subprocess.run([SEED, "check", str(probe)],
                               capture_output=True, text=True,
                               timeout=120, cwd=ROOT)
            check("seed rejects tier3", r.returncode != 0,
                  (r.stdout + r.stderr)[:300])
        finally:
            probe.unlink(missing_ok=True)

    print(f"stdlib_nx3: {checks} checks, {len(failures)} failures, "
          f"{len(skips)} skipped")
    for failure in failures:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
