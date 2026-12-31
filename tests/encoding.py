#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Go encoding parity (0.94): JSON streaming/schema, gob +
binary, CSV/XML/multipart, base64/hex/base32/ascii85/
quoted-printable.

Evidence labels, exact: golden vectors below were produced
by Go 1.22 (fresh process per value, since gob type ids are
process-history dependent) and Python 3.12 stdlib; when a
Go toolchain is obtainable (PATH or the user-local bench
copy) the suite also cross-checks live: Go re-encodes the
golden values and decodes the bytes this build produces.
When Go is absent those checks print SKIP and are not
counted. Python checks always run (stdlib only).
"""
import base64
import csv
import io
import json
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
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


def build_run(tmp, name, src):
    p = ROOT / f".encoding-test-{name}.nx"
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
    check(f"{name} exit", q.returncode == 0, q.stderr[:300])
    return q.stdout


def expect_lines(name, out, expected):
    if out is None:
        check(name, False, "no output")
        return
    lines = out.splitlines()
    check(name, lines == expected,
          f"got {lines!r} want {expected!r}")


JSON_PROG = r'''
import "std/encoding.nx";
let v=json_object();
v.put(String.from("a"),json_string(String.from("<b>&")));
v.put(String.from("n"),json_double(2.0));
let m=json_marshal(v.clone()); let mt=m.take();
print(mt.to_string());
let m2=json_marshal_noescape(v.clone()); let m2t=m2.take();
print(m2t.to_string());
let enc=JsonEncoder();
enc.set_indent("","  ");
let _w=enc.encode(v.clone());
let out=enc.take_output();
print(out.length());
let dec=JsonDecoder();
dec.feed_text("{\"x\":[1,2");
let first=dec.decode(); let fv=first.take();
print("needmore",fv.is_none());
dec.feed_text("]} {\"y\":true} 42 ");
let a=dec.decode(); let av=a.take(); let avv=av.take();
let ad=json_dumps(move avv); print(ad.to_string());
let b=dec.decode(); let bv=b.take(); let bvv=bv.take();
let bd=json_dumps(move bvv); print(bd.to_string());
print("more",dec.more());
let c=dec.decode(); let cv=c.take(); let cvv=cv.take();
let cd=json_dumps(move cvv);
print(cd.to_string(),dec.input_offset());
let td=JsonDecoder();
td.feed_text("{\"a\":[1,\"x\",null]}");
td.finish();
let tokens=String();
while true {
  let tr=td.token();
  if tr.is_err() {tokens.append("ERR");break;}
  let tv=tr.take();
  if tv.is_none() {break;}
  let tok=tv.take();
  if tok.kind==0 {tokens.append_byte(tok.delim);}
  else {
    if tok.kind==1 {
      let s=tok.as_string();
      tokens.append("S:");
      tokens.append_owned(s.clone());
      tokens.append(";");
    }else {
      if tok.kind==2 {
        tokens.append("I:");
        tokens.append_owned(pyi_i64_text(tok.int_value));
        tokens.append(";");
      }else {tokens.append("N;");}
    }
  }
}
print(tokens.to_string());
print("valid",json_valid("{\"a\":1}"),json_valid("{bad}"),
      json_valid("NaN"));
let comp=json_compact("{ \"a\" : [ 1.50 , 2 ] }");
let compt=comp.take(); print(compt.to_string());
let ind=json_indent("{\"a\":[1,{}]}","","  ");
let indt=ind.take();
print(indt.length());
let schema=JsonSchema.of_type("object");
schema.require("name");
schema.property("name",JsonSchema.of_type("string"));
let age_schema=JsonSchema.of_type("integer");
age_schema.minimum(0.0);
schema.property("age",move age_schema);
schema.additional_properties(false);
let bad=json_decode_schema("{\"age\":-1,\"extra\":1}",move schema);
let errs=bad.take_err();
while errs.length()>0 {let e=errs.remove(0);print(e.to_string());}
let schema2=JsonSchema.of_type("array");
schema2.items(JsonSchema.of_type("string"));
schema2.min_items(2);
let bad2=json_decode_schema("[1]",move schema2);
let errs2=bad2.take_err();
while errs2.length()>0 {let e=errs2.remove(0);print(e.to_string());}
let nan_result=json_marshal(json_double(0.0/0.0));
print("nan",nan_result.is_err(),nan_result.unwrap_err());
let big=json_marshal(json_double(1.0e20));
let bigt=big.take(); print(bigt.to_string());
let small=json_marshal(json_double(1.5e-7));
let smallt=small.take(); print(smallt.to_string());
let raw=String(); raw.append_byte(255);
let invalid=json_marshal(json_string(raw.clone()));
let invalidt=invalid.take(); print(invalidt.to_string());
let allowed=Vector<String>();
allowed.push(String.from("name"));
let obj=json_object();
obj.put(String.from("name"),json_string(String.from("ada")));
obj.put(String.from("zzz"),json_int(1));
let unknown=json_unknown_fields(obj.clone(),move allowed);
while unknown.length()>0 {
  let e=unknown.remove(0); print(e.to_string());
}
'''

GOB_PROG = r'''
import "std/encoding.nx";
function hexof(data:String):String {return hex_encode(move data);}
let p=gob_struct("P");
p.field("Name",gob_string("ada"));
p.field("Age",gob_int(36));
p.field("Admin",gob_bool(true));
p.field("Score",gob_float(2.5));
let enc=GobEncoder();
let _w1=enc.encode(p.clone());
let p2=gob_struct("P");
p2.field("Name",gob_string("bob"));
p2.field("Age",gob_int(2));
p2.field("Admin",gob_bool(false));
p2.field("Score",gob_float(0.0));
let _w2=enc.encode(p2.clone());
let bytes=enc.take_output();
let hx=hexof(bytes.clone()); print(hx.to_string());
let slice=gob_slice_of(gob_int(0));
slice.append(gob_int(1));
slice.append(gob_int(2));
slice.append(gob_int(300));
let sb=gob_encode(slice.clone()); let sbt=sb.take();
let sh=hexof(sbt.clone()); print(sh.to_string());
let m=gob_map(); m.put("a",gob_int(1));
let mb=gob_encode(m.clone()); let mbt=mb.take();
let mh=hexof(mbt.clone()); print(mh.to_string());
let outer=gob_struct("Outer");
outer.field("In",p.clone());
let list=gob_slice_of(gob_string(""));
list.append(gob_string("x"));
outer.field("List",list.clone());
outer.field("M",m.clone());
outer.field("U",gob_uint(9));
let blob=String(); blob.append_byte(1);
outer.field("B",gob_bytes(blob.clone()));
outer.field("F",gob_float(1.5));
let ob=gob_encode(outer.clone()); let obt=ob.take();
let oh=hexof(obt.clone()); print(oh.to_string());
// Decode Go-produced bytes (fresh-process golden vectors).
let go_outer=hex_decode("3d7f030101054f7574657201ff800001060102496e01ff820001044c69737401ff840001014d01ff8600010155010600010142010a00010146010800000034ff81030101015001ff8200010401044e616d65010c000103416765010400010541646d696e010200010553636f7265010800000016ff83020101085b5d737472696e6701ff8400010c00001eff850401010e6d61705b737472696e675d696e7401ff8600010c0104000024ff800101036164610148010101fe044000010101780101016102010901010101fef83f00");
let go_bytes=go_outer.take();
let decoded=gob_decode(go_bytes.clone());
let value=decoded.take();
let in_option=value.get("In"); let in_value=in_option.take();
let name_option=in_value.get("Name");
let name_value=name_option.take();
let name_text=name_value.as_string();
let list_option=value.get("List"); let list_value=list_option.take();
let first_option=list_value.at(0); let first_value=first_option.take();
let first_text=first_value.as_string();
let u_option=value.get("U"); let u_value=u_option.take();
print("go-outer",name_text.to_string(),first_text.to_string(),
      (long long)u_value.uint_value);
// Streaming decode in two chunks.
let stream=GobDecoder();
stream.feed(bytes.substring(0,10));
let partial=stream.decode(); let partial_value=partial.take();
print("partial",partial_value.is_none());
stream.feed(bytes.substring(10,bytes.length()));
stream.finish();
let r1=stream.decode(); let v1o=r1.take(); let v1=v1o.take();
let age_option=v1.get("Age"); let age_value=age_option.take();
print("stream-age",age_value.int_value);
// Binary.
let be=binary_big_endian();
let u32=be.put_u32(305419896);
let u32h=hexof(u32.clone()); print(u32h.to_string());
let back=be.get_u32(u32.clone(),0); print(back.unwrap());
let le=binary_little_endian();
let i64v=le.put_i64(-2);
let i64h=hexof(i64v.clone()); print(i64h.to_string());
let var=binary_put_varint(-300);
let vh=hexof(var.clone()); print(vh.to_string());
let vr=binary_get_varint(var.clone(),0);
let vrv=vr.take(); print(vrv.int_value,vrv.next_pos);
let uvar=binary_put_uvarint(300);
let uvh=hexof(uvar.clone()); print(uvh.to_string());
let overflow_data=String();
for i in range(0,10) {overflow_data.append_byte(255);}
let overflow=binary_get_uvarint(overflow_data.clone(),0);
print("overflow",overflow.is_err());
let truncated=gob_decode(bytes.substring(0,5));
print("truncated",truncated.is_err(),truncated.unwrap_err());
'''

TEXT_PROG = r'''
import "std/encoding.nx";
let reader=CsvReader(String.from(
    "a,b\r\n\"x\ny\",2\n#skip\nc,3\n"));
reader.comment=35;
reader.fields_per_record=2;
let records=reader.read_all();
let recs=records.take();
print("records",recs.length());
while recs.length()>0 {
  let row=recs.remove(0);
  let line=String();
  while row.length()>0 {
    let f=row.remove(0);
    if line.length()>0 {line.append("|");}
    line.append_owned(f.clone());
  }
  print(line.to_string());
}
let writer=CsvWriter();
let row=Vector<String>();
row.push(String.from("a"));
row.push(String.from("b,c"));
row.push(String.from("q\"q"));
row.push(String.from("line\nbreak"));
row.push(String.from(""));
writer.write(move row);
let csv_out=writer.flush();
print(csv_out.to_string());
let bad_reader=CsvReader(String.from("a,b\nc\n"));
let bad=bad_reader.read_all();
print("fieldcount",bad.is_err(),bad.unwrap_err(),
      bad_reader.error_line);
let quote_reader=CsvReader(String.from("a\"b,c\n"));
let quote_bad=quote_reader.read();
print("barequote",quote_bad.is_err(),quote_bad.unwrap_err());
let doc=xml_fromstring(
    "<person name=\"a&lt;&amp;\"><age>3</age><empty/></person>");
let elem=doc.take();
let marshaled=xml_marshal(elem.clone());
print(marshaled.to_string());
let indented=xml_marshal_indent(elem.clone(),"","  ");
print(indented.to_string());
let xdec=XmlDecoder();
xdec.feed(String.from("<a x=\"1\">hi<b/>there</a>"));
xdec.finish();
let summary=String();
while true {
  let tr=xdec.token();
  if tr.is_err() {summary.append("ERR");break;}
  let tv=tr.take();
  if tv.is_none() {break;}
  let tok=tv.take();
  summary.append_owned(pyi_i64_text(tok.kind));
  summary.append(":");
  let nm=tok.name_clone();
  summary.append_owned(nm.clone());
  let tx=tok.text_clone();
  summary.append_owned(tx.clone());
  summary.append(";");
}
print(summary.to_string());
let strict_dec=XmlDecoder();
strict_dec.feed(String.from("<a></b>"));
strict_dec.finish();
let t1=strict_dec.token(); let t1v=t1.take();
let t2=strict_dec.token();
print("mismatch",t2.is_err(),t2.unwrap_err());
let lax=XmlDecoder();
lax.strict=false;
lax.set_entity("Nox","Nox");
lax.feed(String.from("<a>&Nox;<b></a>"));
lax.finish();
let lax_summary=String();
while true {
  let tr=lax.token();
  if tr.is_err() {lax_summary.append("ERR");break;}
  let tv=tr.take();
  if tv.is_none() {break;}
  let tok=tv.take();
  lax_summary.append_owned(pyi_i64_text(tok.kind));
  lax_summary.append(":");
  let nm=tok.name_clone();
  lax_summary.append_owned(nm.clone());
  let tx=tok.text_clone();
  lax_summary.append_owned(tx.clone());
  lax_summary.append(";");
}
print(lax_summary.to_string());
let mw=MultipartWriter("BOUNDARY");
let _w1=mw.create_form_file("f","a.txt","text/plain",
                           String.from("hello"));
let _w2=mw.write_field("x","1");
mw.close();
let body=mw.take_output();
let expected=String.from("--BOUNDARY\r\nContent-Disposition: form-data; name=\"f\"; filename=\"a.txt\"\r\nContent-Type: text/plain\r\n\r\nhello\r\n--BOUNDARY\r\nContent-Disposition: form-data; name=\"x\"\r\n\r\n1\r\n--BOUNDARY--\r\n");
print("multipart-exact",body.equals_owned(expected.clone()));
let boundary=multipart_parse_boundary(
    "multipart/form-data; boundary=\"BOUNDARY\"");
print(boundary.to_string());
let mr=MultipartReader(boundary.to_string());
mr.feed(String.from("preamble\r\n"));
mr.feed(body.clone());
mr.finish();
let form=mr.read_form();
let parts=form.take();
print("parts",parts.length());
while parts.length()>0 {
  let part=parts.remove(0);
  let nm=part.form_name(); let fn=part.file_name();
  let ct=part.content_type(); let bd=part.body_clone();
  print(nm.to_string(),fn.to_string(),ct.to_string(),
        bd.to_string());
}
print("bad-boundary",multipart_valid_boundary(""),
      multipart_valid_boundary("ok-boundary_1"));
'''

ASCII_PROG = r'''
import "std/encoding.nx";
let raw=base64_raw_url_encoding();
let data=String(); data.append_byte(251); data.append_byte(255);
let enc=raw.encode(data.clone());
print(enc.to_string(),raw.encoded_len(2));
let dec=raw.decode("-_8"); let dv=dec.take();
print(dv.length(),(long long)dv.byte_at(0));
let std_enc=base64_std_encoding();
let strict=std_enc.strict_on();
let bad=strict.decode("Zh==");
print("strict",bad.is_err(),bad.unwrap_err());
let good=strict.decode("Zg=="); let gv=good.take();
print(gv.to_string());
let corrupt=std_enc.decode("Zg$=");
print("corrupt",corrupt.is_err(),corrupt.unwrap_err());
let hx=hex_decode("00ff"); let hv=hx.take();
print("hex",hv.length());
let hbad=hex_decode("0g");
print("hexerr",hbad.unwrap_err());
let hodd=hex_decode("abc");
print("hexodd",hodd.unwrap_err());
let dump=hex_dump(String.from("hello"));
print(dump.length());
let b32=base32_encode(String.from("foobar"),false,true);
print(b32.to_string());
let b32d=base32_decode("MZXW6YTBOI======",false,true);
let b32v=b32d.take(); print(b32v.to_string());
let b32h=base32_encode(String.from("foobar"),true,false);
print(b32h.to_string());
let a85=ascii85_encode(String.from("hello"));
print(a85.to_string());
let a85d=ascii85_decode("BOu!rDZ"); let a85v=a85d.take();
print(a85v.to_string());
let zero_data=String();
for i in range(0,4) {zero_data.append_byte(0);}
let a85z=ascii85_encode(zero_data.clone());
print(a85z.to_string());
let qp=qp_encode(String.from("a=b c"));
print(qp.to_string());
let qpd=qp_decode("a=3Db=20c=\r\nnext");
let qpv=qpd.take(); print(qpv.to_string());
'''

GOB_STRUCT_HEX = (
    "337f030101015001ff8000010401044e616d65010c000103416765"
    "010400010541646d696e010200010553636f7265010800000010"
    "ff8001036164610148010101fe0440000aff800103626f62010400")
GOB_SLICE_HEX = "0b7f020102ff80000104000009ff8000030204fe0258"
GOB_MAP_HEX = "0d7f040102ff8000010c0104000007ff800001016102"


def main():
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        out = build_run(tmp, "json", JSON_PROG)
        expect_lines("json program", out, [
            '{"a":"\\u003cb\\u003e\\u0026","n":2}',
            '{"a":"<b>&","n":2}',
            "43",
            "needmore true",
            '{"x": [1, 2]}',
            '{"y": true}',
            "more true",
            "42 25",
            "{S:a;[I:1;S:x;N;]}",
            "valid true false false",
            '{"a":[1.50,2]}',
            "30",
            "$: missing required name",
            "$.age: below minimum",
            "$.extra: unknown field",
            "$: fewer than minItems",
            "$[0]: expected string, got integer",
            "nan true 3001",
            "100000000000000000000",
            "1.5e-7",
            '"\\ufffd"',
            "unknown field: zzz",
        ])
        gob_out = build_run(tmp, "gob", GOB_PROG)
        gob_lines = gob_out.splitlines() if gob_out else []
        check("gob struct golden",
              gob_lines[:1] == [GOB_STRUCT_HEX], str(gob_lines[:1]))
        check("gob slice golden",
              gob_lines[1:2] == [GOB_SLICE_HEX], str(gob_lines[1:2]))
        check("gob map golden",
              gob_lines[2:3] == [GOB_MAP_HEX], str(gob_lines[2:3]))
        expect_lines("gob program tail", "\n".join(gob_lines[4:]), [
            "go-outer ada x 9",
            "partial true",
            "stream-age 36",
            "12345678",
            "305419896",
            "feffffffffffffff",
            "d704",
            "-300 2",
            "ac02",
            "overflow true",
            "truncated true 3103",
        ])
        out = build_run(tmp, "text", TEXT_PROG)
        expect_lines("text program", out, [
            "records 3",
            "a|b",
            "x",
            "y|2",
            "c|3",
            'a,"b,c","q""q","line',
            'break",',
            "",
            "fieldcount true 3203 2",
            "barequote true 3201",
            '<person name="a&lt;&amp;"><age>3</age>'
            "<empty></empty></person>",
            '<person name="a&lt;&amp;">',
            "  <age>3</age>",
            "  <empty></empty>",
            "</person>",
            "0:a;2:hi;0:b;1:b;2:there;1:a;",
            "mismatch true 3404",
            "0:a;2:Nox;0:b;1:b;1:a;",
            "multipart-exact true",
            "BOUNDARY",
            "parts 2",
            "f a.txt text/plain hello",
            "x   1",
            "bad-boundary false true",
        ])
        out = build_run(tmp, "ascii", ASCII_PROG)
        expect_lines("ascii program", out, [
            "-_8 3",
            "2 251",
            "strict true 2",
            "f",
            "corrupt true 3",
            "hex 2",
            "hexerr 2",
            "hexodd 3",
            "68",
            "MZXW6YTBOI======",
            "foobar",
            "CPNMUOJ1E8",
            "BOu!rDZ",
            "hello",
            "z",
            "a=3Db c",
            "a=b cnext",
        ])

        # Python stdlib golden cross-checks (always run).
        check("python json golden",
              json.dumps({"a": "<b>&", "n": 2.0},
                         separators=(",", ":"))
              == '{"a":"<b>&","n":2.0}')
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerow(
            ["a", "b,c", 'q"q', "line\nbreak", ""])
        check("python csv golden",
              buf.getvalue()
              == 'a,"b,c","q""q","line\nbreak",\n')
        check("python base64 golden",
              base64.urlsafe_b64encode(bytes([251, 255]))
              == b"-_8=")
        check("python base32 golden",
              base64.b32encode(b"foobar")
              == b"MZXW6YTBOI======")
        check("python ascii85 golden",
              base64.a85encode(b"hello") == b"BOu!rDZ")
        root = ET.fromstring(
            '<person name="a&lt;&amp;"><age>3</age></person>')
        check("python xml golden",
              root.attrib["name"] == "a<&"
              and root[0].text == "3")

        # Live Go cross-checks when obtainable.
        go = shutil.which("go")
        if not go:
            candidate = (Path.home() / "workspace"
                         / "ni-bench-2026-12-15" / "bin" / "go")
            if candidate.is_file():
                go = str(candidate)
        if not go:
            skip("go cross-check", "no Go toolchain found")
        else:
            outer_hex = gob_lines[3] if len(gob_lines) > 3 else ""
            go_src = tmp / "cross.go"
            go_src.write_text(r'''
package main

import (
    "bytes"
    "encoding/csv"
    "encoding/gob"
    "encoding/hex"
    "encoding/json"
    "encoding/xml"
    "fmt"
    "os"
)

type P struct {
    Name  string
    Age   int
    Admin bool
    Score float64
}
type Outer struct {
    In   P
    List []string
    M    map[string]int
    U    uint64
    B    []byte
    F    float64
}

func main() {
    var buf bytes.Buffer
    gob.NewEncoder(&buf).Encode(P{"ada", 36, true, 2.5})
    fmt.Println("struct-first", hex.EncodeToString(buf.Bytes()))
    // Decode Nox-produced bytes passed as hex arguments.
    for i, arg := range os.Args[1:] {
        raw, err := hex.DecodeString(arg)
        if err != nil {
            fmt.Println("badhex", err)
            continue
        }
        dec := gob.NewDecoder(bytes.NewReader(raw))
        switch i {
        case 0:
            var first, second P
            err1 := dec.Decode(&first)
            err2 := dec.Decode(&second)
            fmt.Println("nix-struct", first, second, err1, err2)
        case 1:
            var slice []int
            err := dec.Decode(&slice)
            fmt.Println("nix-slice", slice, err)
        case 2:
            var m map[string]int
            err := dec.Decode(&m)
            fmt.Println("nix-map", m, err)
        case 3:
            var outer Outer
            err := dec.Decode(&outer)
            fmt.Println("nix-outer", outer.In, outer.List,
                outer.M, outer.U, outer.B, outer.F, err)
        }
    }
    data, _ := json.Marshal(map[string]any{"a": "<b>&"})
    fmt.Println("json", string(data))
    var cb bytes.Buffer
    w := csv.NewWriter(&cb)
    w.Write([]string{"a", "b,c", `q"q`, "line\nbreak", ""})
    w.Flush()
    fmt.Printf("csv %q\n", cb.String())
    type X struct {
        XMLName xml.Name `xml:"person"`
        Name    string   `xml:"name,attr"`
        Age     int      `xml:"age"`
    }
    xb, _ := xml.Marshal(X{Name: "a<&", Age: 3})
    fmt.Println("xml", string(xb))
}
''')
            env = dict(os.environ)
            env.setdefault("GOFLAGS", "-mod=mod")
            env.setdefault("GOCACHE", str(tmp / "gocache"))
            r = subprocess.run(
                [go, "run", str(go_src), GOB_STRUCT_HEX,
                 GOB_SLICE_HEX, GOB_MAP_HEX, outer_hex],
                capture_output=True, text=True, timeout=300,
                env=env, cwd=tmp)
            check("go cross-check runs", r.returncode == 0,
                  (r.stdout + r.stderr)[:800])
            lines = r.stdout.splitlines()
            # struct-first in this Go process is the first
            # composite type, so it must equal the Nox golden
            # for the first encode (without the second value).
            first_only = GOB_STRUCT_HEX[:len(GOB_STRUCT_HEX) - 22]
            check("go struct golden matches Nox",
                  f"struct-first {first_only}" in lines,
                  str(lines))
            check("go decodes Nox struct",
                  "nix-struct {ada 36 true 2.5} "
                  "{bob 2 false 0} <nil> <nil>" in lines,
                  str(lines))
            check("go decodes Nox slice",
                  "nix-slice [1 2 300] <nil>" in lines, str(lines))
            check("go decodes Nox map",
                  "nix-map map[a:1] <nil>" in lines, str(lines))
            check("go decodes Nox outer",
                  "nix-outer {ada 36 true 2.5} [x] map[a:1] "
                  "9 [1] 1.5 <nil>" in lines, str(lines))
            check("go json html escape",
                  'json {"a":"\\u003cb\\u003e\\u0026"}' in lines,
                  str(lines))
            check("go csv golden",
                  'csv "a,\\"b,c\\",\\"q\\"\\"q\\",'
                  '\\"line\\nbreak\\",\\n"' in lines, str(lines))
            check("go xml golden",
                  'xml <person name="a&lt;&amp;">'
                  "<age>3</age></person>" in lines, str(lines))

    print(f"encoding: {checks} PASS, {len(failures)} FAIL, "
          f"{len(skips)} skipped")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
