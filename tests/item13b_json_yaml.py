#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche B: JSON derive codec + YAML.

std/json_codec.nx: explicit field-spec arena (no macro/
derive syntax exists), typed encode/decode over
PyJsonValue with defaults, optional/nullable, rename,
range/length/choices, nested object and array-of-object
specs, strict unknown-field policy (codec level with
per-spec override), and field-path errors ($.user.age).
Differential vs CPython json: seeded random values
through the raw parser/emitter the codec delegates to,
seeded valid User objects against a Python model of
the normalization, and a hand error corpus with exact
codes and paths.

std/yaml.nx: YAML 1.2 core-subset parser/emitter over
PyJsonValue: block/flow styles, plain/single/double
quoted and literal/folded block scalars, anchors/
aliases, merge keys, explicit keys, multi-document,
core tags applied and other tags rejected, duplicate
keys rejected by default, alias-expansion cap
(billion-laughs guard), line:col errors. Differential
vs PyYAML (importable here; if absent the hand corpus
still runs against the spec expectations and the
PyYAML checks are skipped, never pip-installed):
hand corpus, seeded structures dumped by PyYAML then
loaded by Nox, Nox-emitted YAML loaded back by PyYAML,
and emit->parse round-trips. Labelled divergences
(YAML 1.1 forms in PyYAML) are asserted as such.

Programs run via ./nxc-self --audit-heap, 0 live.
Hello binary size is checked at 6120 bytes.
"""
import json
import math
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import yaml as pyyaml
except ImportError:  # spec corpus still runs
    pyyaml = None

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


DRIVER = r'''
import "std/json_codec.nx";
import "std/yaml.nx";
import "std/encoding_json.nx";
import "std/nx/sys.nx";

function make_codec():JsonCodec {
    let codec=json_codec("User");
    let root=codec.root_spec();
    let addr=codec.add_spec("Address");
    let city=codec.field(addr,"city","string");
    let zip=codec.optional_field(addr,"zip","string");
    let addr_strict=codec.spec_strict_unknown(addr,false);
    let item=codec.add_spec("Item");
    let sku=codec.field(item,"sku","string");
    let qty=codec.field(item,"qty","int");
    let qty_range=codec.field_range(qty,1,999);
    let name=codec.field(root,"name","string");
    let name_len=codec.field_length(name,1,50);
    let age=codec.field(root,"age","int");
    let age_range=codec.field_range(age,0,150);
    let score=codec.field(root,"score","float");
    let role=codec.field_default(root,"role","string",
                                 "\"user\"");
    let role_choices=codec.field_choices(
        role,"[\"user\",\"admin\"]");
    let nick=codec.optional_field(root,"nick","string");
    let nick_null=codec.field_nullable(nick,true);
    let tags=codec.array_field(root,"tags","string");
    let home=codec.object_field(root,"home",addr);
    let items=codec.array_object_field(root,"items",item);
    let active=codec.field_default(root,"active","bool",
                                   "true");
    let meta=codec.optional_field(root,"meta","any");
    let email=codec.field_renamed(root,"email_address",
                                  "email","string");
    let email_opt=codec.field_required(email,false);
    codec.set_strict_unknown(true);
    return move codec;
}
function print_result(label:string,
                      result:Result<PyJsonValue,int>,
                      error_text:String):void {
    if result.is_err() {
        print(label,"err",result.unwrap_err());
        print(error_text.to_string());
        return;
    }
    let value=result.take();
    let dumped=json_dumps(move value);
    print(label,"ok",dumped.to_string());
}
function unit():void {
    // Builder + getters + encode forms.
    let codec=make_codec();
    let builder=json_object_builder();
    builder.set_string("name","Ada");
    builder.set_int("age",36);
    builder.set_float("score",2.5);
    let tags=json_array();
    tags.append(json_string(String.from("x")));
    builder.set_value("tags",move tags);
    let home_builder=json_object_builder();
    home_builder.set_string("city","Tehran");
    builder.set_value("home",home_builder.build());
    let items=json_array();
    let item_builder=json_object_builder();
    item_builder.set_string("sku","s1");
    item_builder.set_int("qty",2);
    items.append(item_builder.build());
    builder.set_value("items",move items);
    let built=builder.build();
    let encoded=codec.encode(built.clone());
    let encoded_text=encoded.take();
    print("builder-encode",encoded_text.to_string());
    let decoded=codec.decode(encoded_text.to_string());
    let value=decoded.take();
    let got_name=jc_get_string(value.clone(),"name");
    let name_text=got_name.take();
    print("getter-name",name_text.to_string());
    let got_age=jc_get_int(value.clone(),"age");
    print("getter-age",got_age.unwrap());
    let got_score=jc_get_float(value.clone(),"score");
    print("getter-score",got_score.unwrap());
    let got_role=jc_get_string(value.clone(),"role");
    let role_text=got_role.take();
    print("getter-role",role_text.to_string());
    print("has-nick",jc_has(value.clone(),"nick"));
    let missing=jc_get_int(value.clone(),"nick");
    print("getter-missing",missing.unwrap_err());
    let wrong=jc_get_int(value.clone(),"name");
    print("getter-wrong",wrong.unwrap_err());
    let home=jc_get_object(value.clone(),"home");
    let home_value=home.take();
    let city=jc_get_string(move home_value,"city");
    let city_text=city.take();
    print("getter-city",city_text.to_string());
    let utf8=codec.encode_utf8(built.clone());
    let utf8_text=utf8.take();
    print("encode-utf8-len",utf8_text.length());
    let indented=codec.encode_indent(built.clone(),2);
    let indented_text=indented.take();
    print("encode-indent-lines",
          indented_text.count("\n"));
    let owned_decoded=codec.decode_owned(
        encoded_text.clone());
    print("decode-owned",owned_decoded.is_ok());
    let addr_builder=json_object_builder();
    addr_builder.set_string("city","Shiraz");
    let spec_encoded=codec.encode_spec(
        1,addr_builder.build());
    let spec_text=spec_encoded.take();
    print("encode-spec",spec_text.to_string());
    // Clone keeps the spec.
    let cloned=codec.clone();
    let cloned_decoded=cloned.decode(
        encoded_text.to_string());
    print("clone-decode",cloned_decoded.is_ok());
    // Spec errors.
    let bad1=json_codec("Bad");
    let f1=bad1.field(0,"x","nonsense");
    let v1=bad1.validate_spec();
    print("spec-bad-kind",v1.unwrap_err());
    let e1=bad1.last_error(); print(e1.to_string());
    let bad2=json_codec("Bad2");
    let f2=bad2.field(0,"x","int");
    let f3=bad2.field(0,"x","int");
    let v2=bad2.validate_spec();
    print("spec-dup-wire",v2.unwrap_err());
    let bad3=json_codec("Bad3");
    let f4=bad3.field_default(0,"x","int","\"text\"");
    let v3=bad3.validate_spec();
    print("spec-bad-default",v3.unwrap_err());
    let bad4=json_codec("Bad4");
    let f5=bad4.field(0,"x","int");
    let r5=bad4.field_range(f5,10,1);
    let v4=bad4.validate_spec();
    print("spec-bad-range",v4.unwrap_err());
    let bad5=json_codec("Bad5");
    let f6=bad5.object_field(0,"x",99);
    let v5=bad5.validate_spec();
    print("spec-bad-child",v5.unwrap_err());
    let bad6=json_codec("Bad6");
    let f7=bad6.field(7,"x","int");
    print("spec-bad-spec-index",f7);
    // Non-finite encode rejection at depth.
    let meta_builder=json_object_builder();
    meta_builder.set_string("name","Bo");
    meta_builder.set_int("age",1);
    meta_builder.set_float("score",0.5);
    meta_builder.set_value("tags",json_array());
    let hb=json_object_builder();
    hb.set_string("city","Qom");
    meta_builder.set_value("home",hb.build());
    meta_builder.set_value("items",json_array());
    let meta=json_array();
    meta.append(json_double(1.0e308*10.0));
    meta_builder.set_value("meta",move meta);
    let nonfinite=codec.encode(meta_builder.build());
    print("encode-nonfinite",nonfinite.unwrap_err());
    let e6=codec.last_error(); print(e6.to_string());
    // YAML free functions, clone, dump_all/load_all.
    let free_loaded=yaml_load("a: [1, 2]\n");
    print("yaml-free-load",free_loaded.is_ok());
    let free_value=free_loaded.take();
    let free_dumped=yaml_dump(move free_value);
    let free_text=free_dumped.take();
    print("yaml-free-dump-len",free_text.length());
    let ycodec=yaml_codec();
    ycodec.set_alias_cap(50);
    let yclone=ycodec.clone();
    let capped=yclone.load(
        "a: &a [x, x, x, x, x, x, x, x, x]\nb: &b [*a, *a, *a, *a, *a, *a, *a, *a, *a]\nc: [*b, *b]\n");
    print("yaml-clone-cap",capped.unwrap_err());
    let docs=yaml_load_all("---\n1\n---\n2\n");
    let docs_value=docs.take();
    let dumped_all=yaml_dump_all(docs_value.clone());
    let dumped_text=dumped_all.take();
    print("yaml-dump-all",dumped_text.length());
    let empty_docs=yaml_load_all("");
    let empty_value=empty_docs.take();
    print("yaml-empty-all",empty_value.length());
    let empty_doc=yaml_load("");
    let empty_single=empty_doc.take();
    print("yaml-empty-single-kind",empty_single.kind);
    let inf_obj=json_object();
    inf_obj.put(String.from("x"),
                json_double(1.0e308*10.0));
    let inf_dumped=ycodec.dump(move inf_obj);
    let inf_text=inf_dumped.take();
    print("yaml-dump-inf",inf_text.to_string());
    let bad_dump=yaml_dump_all(json_int(1));
    print("yaml-dump-all-bad",bad_dump.unwrap_err());
}

let mode=arg(1);
if mode=="unit" {
    unit();
}else {
    let payload=arg(2);
    if mode=="json-decode" {
        let codec=make_codec();
        let result=codec.decode(payload);
        let error_text=codec.last_error();
        print_result("json",move result,move error_text);
    }
    if mode=="json-encode" {
        let codec=make_codec();
        let parsed=json_loads(payload);
        if parsed.is_err() {
            print("json","parse-err",parsed.unwrap_err());
        }else {
            let encoded=codec.encode(parsed.take());
            if encoded.is_err() {
                print("json","err",encoded.unwrap_err());
                let error_text=codec.last_error();
                print(error_text.to_string());
            }else {
                let text=encoded.take();
                print("json","ok",text.to_string());
            }
        }
    }
    if mode=="json-raw" {
        let parsed=json_loads(payload);
        if parsed.is_err() {
            print("json","err",parsed.unwrap_err());
        }else {
            let value=parsed.take();
            let dumped=json_dumps(move value);
            print("json","ok",dumped.to_string());
        }
    }
    if mode=="yaml-load" || mode=="yaml-load-all"
            || mode=="yaml-cap" || mode=="yaml-dup-allow" {
        let codec=yaml_codec();
        if mode=="yaml-cap" {
            let cap=pyi_parse_i64(arg(3));
            codec.set_alias_cap(cap.unwrap());
        }
        if mode=="yaml-dup-allow" {
            codec.set_duplicate_last_wins(true);
        }
        if mode=="yaml-load-all" {
            let result=codec.load_all(payload);
            let error_text=codec.last_error();
            print_result("yaml",move result,move error_text);
        }else {
            let result=codec.load(payload);
            let error_text=codec.last_error();
            print_result("yaml",move result,move error_text);
        }
    }
    if mode=="yaml-dump" {
        let parsed=json_loads(payload);
        let codec=yaml_codec();
        let dumped=codec.dump(parsed.take());
        if dumped.is_err() {
            print("yaml","err",dumped.unwrap_err());
            let error_text=codec.last_error();
            print(error_text.to_string());
        }else {
            let text=dumped.take();
            print("<<YAML>>");
            print(text.to_string());
            print("<<END>>");
        }
    }
    if mode=="yaml-roundtrip" {
        let codec=yaml_codec();
        let first=codec.load(payload);
        if first.is_err() {
            print("yaml","err",first.unwrap_err());
            let error_text=codec.last_error();
            print(error_text.to_string());
        }else {
            let value=first.take();
            let dumped=codec.dump(value.clone());
            let yaml_text=dumped.take();
            let second=codec.load(yaml_text.to_string());
            if second.is_err() {
                print("yaml","reparse-err",
                      second.unwrap_err());
                let error_text=codec.last_error();
                print(error_text.to_string());
            }else {
                let value2=second.take();
                let text1=json_dumps(value.clone());
                let text2=json_dumps(move value2);
                print("yaml","ok",text1.to_string());
                print("yaml","roundtrip",text2.to_string());
                print("<<YAML>>");
                print(yaml_text.to_string());
                print("<<END>>");
            }
        }
    }
}
'''

REJECT_JSON = """
import "std/json_codec.nx";
let codec=json_codec("User");
codec.decode("{}");
"""
REJECT_YAML = """
import "std/yaml.nx";
yaml_load("a: 1\\n");
"""
HELLO = 'print("hello");\n'


def build(src_text, src_name, exe):
    src = ROOT / src_name
    src.write_text(src_text)
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    try:
        if Path(exe).exists():
            Path(exe).unlink()
        return subprocess.run(
            [FRONTEND, "build", str(src), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=300, cwd=ROOT,
            env=env)
    finally:
        src.unlink(missing_ok=True)


def run_driver(exe, mode, payload=None, extra=None):
    args = [str(exe), mode]
    if payload is not None:
        args.append(payload)
    if extra is not None:
        args.append(extra)
    q = subprocess.run(args, capture_output=True, text=True,
                       timeout=60, cwd=ROOT)
    if q.returncode != 0 or "0 live blocks" not in q.stderr:
        return None, q
    return q.stdout, q


def extract_yaml(out):
    """Driver prints <<YAML>> then the YAML text (which
    ends with a newline) via print(), adding one more
    newline, then <<END>>."""
    start = out.index("<<YAML>>\n") + len("<<YAML>>\n")
    end = out.index("<<END>>")
    emitted = out[start:end]
    if emitted.endswith("\n\n"):
        emitted = emitted[:-1]
    return emitted

def canon(value):
    """Type- and order-sensitive canonical form."""
    if value is None:
        return ("null",)
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, int):
        return ("int", value)
    if isinstance(value, float):
        return ("float", repr(value))
    if isinstance(value, str):
        return ("str", value)
    if isinstance(value, list):
        return ("list", tuple(canon(v) for v in value))
    if isinstance(value, dict):
        return ("dict", tuple((k, canon(v))
                               for k, v in value.items()))
    return ("other", repr(value))


def canon_unordered(value):
    """canon() with dict order ignored (PyYAML merge
    key order differs; values must agree)."""
    if isinstance(value, dict):
        return ("dict", tuple(sorted(
            (k, canon_unordered(v)) for k, v in value.items())))
    if isinstance(value, list):
        return ("list", tuple(canon_unordered(v)
                               for v in value))
    return canon(value)


def parse_driver_ok(out, label):
    lines = out.splitlines()
    head = lines[0]
    prefix = f"{label} ok "
    if not head.startswith(prefix):
        return None
    return json.loads(head[len(prefix):])


# ---------------- JSON differential ----------------

STRING_POOL = [
    "", "a", "hello world", "سلام", "emoji 😀🎉", "tab\there",
    "new\nline", 'quote"back\\slash', "ctrl",
    "éè", "𝄞 music", "a/b", "key: value", "trailing ",
    " leading", "null", "true", "123", "-4.5", "yes",
]
FLOAT_POOL = [0.0, -0.0, 1.0, -1.5, 0.1, 3.141592653589793,
              1e16, 1e-5, 1.5e300, 5e-324, 123456789.123456789,
              2.5, 100.0, 1e21, 0.30000000000000004]
INT_POOL = [0, 1, -1, 42, -9223372036854775808,
            9223372036854775807, 1000000, -999]


def random_json(rng, depth=0):
    choices = ["null", "bool", "int", "float", "str"]
    if depth < 4:
        choices += ["list", "dict", "list", "dict"]
    kind = rng.choice(choices)
    if kind == "null":
        return None
    if kind == "bool":
        return rng.choice([True, False])
    if kind == "int":
        return rng.choice(INT_POOL + [rng.randrange(-10**6, 10**6)])
    if kind == "float":
        return rng.choice(FLOAT_POOL)
    if kind == "str":
        return rng.choice(STRING_POOL)
    if kind == "list":
        return [random_json(rng, depth + 1)
                for _ in range(rng.randrange(0, 5))]
    return {rng.choice(STRING_POOL[1:12]) + str(i):
            random_json(rng, depth + 1)
            for i in range(rng.randrange(0, 5))}


def normalize_user(obj):
    """Python model of the driver codec normalization."""
    out = {}
    out["name"] = obj["name"]
    out["age"] = obj["age"]
    out["score"] = float(obj["score"])
    out["role"] = obj.get("role", "user")
    if "nick" in obj:
        out["nick"] = obj["nick"]
    out["tags"] = obj["tags"]
    home = {"city": obj["home"]["city"]}
    if "zip" in obj["home"]:
        home["zip"] = obj["home"]["zip"]
    for key, value in obj["home"].items():
        if key not in home:
            home[key] = value
    out["home"] = home
    out["items"] = [{"sku": it["sku"], "qty": it["qty"]}
                    for it in obj["items"]]
    out["active"] = obj.get("active", True)
    if "meta" in obj:
        out["meta"] = obj["meta"]
    if "email" in obj:
        out["email"] = obj["email"]
    return out


def random_user(rng):
    obj = {
        "name": rng.choice(["Ada", "سلام", "Bo 😀", "x" * 50]),
        "age": rng.randrange(0, 151),
        "score": rng.choice(FLOAT_POOL + [1, 0, 7]),
        "tags": [rng.choice(STRING_POOL)
                 for _ in range(rng.randrange(0, 4))],
        "home": {"city": rng.choice(["Tehran", "Qom", "é"])},
        "items": [{"sku": f"s{i}", "qty": rng.randrange(1, 1000)}
                  for i in range(rng.randrange(0, 4))],
    }
    if rng.random() < 0.5:
        obj["role"] = rng.choice(["user", "admin"])
    if rng.random() < 0.5:
        obj["nick"] = rng.choice([None, "nick", ""])
    if rng.random() < 0.5:
        obj["home"]["zip"] = "12345"
    if rng.random() < 0.3:
        obj["home"]["extra_nested"] = {"deep": [1, 2.5, "x"]}
    if rng.random() < 0.5:
        obj["active"] = rng.choice([True, False])
    if rng.random() < 0.4:
        obj["meta"] = random_json(rng, depth=2)
    if rng.random() < 0.5:
        obj["email"] = "a@example.com"
    # Shuffle input key order: normalization is spec order.
    items = list(obj.items())
    rng.shuffle(items)
    return dict(items)


JSON_ERRORS = [
    # (payload, code, path/message substring)
    ('{"age":1,"score":1.0,"tags":[],"home":{"city":"x"},'
     '"items":[]}', 3, "$.name: missing required field"),
    ('{"name":"x","age":"old","score":1.0,"tags":[],'
     '"home":{"city":"x"},"items":[]}',
     2, "$.age: expected int, got string"),
    ('{"name":"x","age":36.0,"score":1.0,"tags":[],'
     '"home":{"city":"x"},"items":[]}',
     2, "$.age: expected int, got float"),
    ('{"name":"x","age":151,"score":1.0,"tags":[],'
     '"home":{"city":"x"},"items":[]}',
     5, "$.age: int 151 out of range [0, 150]"),
    ('{"name":"x","age":-1,"score":1.0,"tags":[],'
     '"home":{"city":"x"},"items":[]}',
     5, "$.age: int -1 out of range [0, 150]"),
    ('{"name":"","age":1,"score":1.0,"tags":[],'
     '"home":{"city":"x"},"items":[]}',
     5, "$.name: string length 0 out of bounds [1, 50]"),
    ('{"name":"x","age":1,"score":1.0,"role":"root",'
     '"tags":[],"home":{"city":"x"},"items":[]}',
     5, '$.role: value "root" is not one of'),
    ('{"name":"x","age":1,"score":1.0,"tags":[],'
     '"home":{"city":"x"},"items":[],"extra":1}',
     4, "$.extra: unknown field"),
    ('{"name":"x","age":1,"score":1.0,"tags":[],'
     '"home":{"city":"x"},"items":'
     '[{"sku":"a","qty":1},{"sku":"b","qty":0}]}',
     5, "$.items[1].qty: int 0 out of range [1, 999]"),
    ('{"name":"x","age":1,"score":1.0,"tags":["a",2],'
     '"home":{"city":"x"},"items":[]}',
     2, "$.tags[1]: expected string, got int"),
    ('{"name":"x","age":1,"score":1.0,"tags":[],'
     '"home":{},"items":[]}',
     3, "$.home.city: missing required field"),
    ('{"name":"x","age":1,"score":1.0,"nick":5,"tags":[],'
     '"home":{"city":"x"},"items":[]}',
     2, "$.nick: expected string, got int"),
    ('{"name":"x","age":9223372036854775808,"score":1.0,'
     '"tags":[],"home":{"city":"x"},"items":[]}',
     2, "$.age: expected int, got float"),
    ('[1,2,3]', 2, "$: expected object, got array"),
    ('{"name":"x",}', 1, "$: invalid JSON at byte"),
    ("{'name':'x'}", 1, "$: invalid JSON at byte"),
    ('{"name":"\\ud83d lone","age":1,"score":1.0,'
     '"tags":[],"home":{"city":"x"},"items":[]}',
     1, "$: invalid JSON at byte"),
    ('{"name":"x","age":1,"score":NaN,"tags":[],'
     '"home":{"city":"x"},"items":[]}',
     1, "$: invalid JSON at byte"),
    ('{"name":"x","age":1,"score":1.0,"tags":[],'
     '"home":{"city":"x"},"items":[{"sku":"a","qty":1,'
     '"bogus":true}]}',
     4, "$.items[0].bogus: unknown field"),
]

# ---------------- YAML corpus ----------------
# (yaml text, expected value) -- all also checked against
# PyYAML when importable, plus emit->parse round-trip.
YAML_CASES = [
    ("name: Ada\nage: 36\n", {"name": "Ada", "age": 36}),
    ("a: [1, 2.5, true, null, x]\n",
     {"a": [1, 2.5, True, None, "x"]}),
    ("a: {b: {c: [[]]}}\n", {"a": {"b": {"c": [[]]}}}),
    ("- name: a\n  age: 1\n- name: b\n  age: 2\n",
     [{"name": "a", "age": 1}, {"name": "b", "age": 2}]),
    ("a:\n- 1\n- 2\nb: 3\n", {"a": [1, 2], "b": 3}),
    ("- - 1\n  - 2\n- - 3\n", [[1, 2], [3]]),
    ("a: &x 1\nb: *x\n", {"a": 1, "b": 1}),
    ("base: &b\n  x: 1\n  y: 2\nderived:\n  <<: *b\n"
     "  y: 3\n  z: 4\n",
     {"base": {"x": 1, "y": 2},
      "derived": {"x": 1, "y": 3, "z": 4}}),
    ("a: &a {p: 1, q: 2}\nb: &b {q: 9, r: 3}\n"
     "c:\n  <<: [*a, *b]\n  s: 4\n",
     {"a": {"p": 1, "q": 2}, "b": {"q": 9, "r": 3},
      "c": {"p": 1, "q": 2, "r": 3, "s": 4}}),
    ("lit: |\n  line1\n  line2\nstrip: |-\n  x\n"
     "keep: |+\n  y\n\n\nfold: >\n  a b\n  c\n\n  d\n",
     {"lit": "line1\nline2\n", "strip": "x",
      "keep": "y\n\n\n", "fold": "a b c\nd\n"}),
    ("a: |2\n   x\n  y\n", {"a": " x\ny\n"}),
    ("a: >-\n  one\n  two\n\n  three\n",
     {"a": "one two\nthree"}),
    ("a: 'it''s'\nb: \"tab\\there\"\n"
     "c: \"\\u00e9\\U0001f600\"\n",
     {"a": "it's", "b": "tab\there", "c": "é😀"}),
    ("a: 'one\n  two'\nb: \"three\n  four\"\n",
     {"a": "one two", "b": "three four"}),
    ("a: plain scalar\n  continued here\nb: next\n",
     {"a": "plain scalar continued here", "b": "next"}),
    ("a: http://example.com/x?y=1\n",
     {"a": "http://example.com/x?y=1"}),
    ("? explicit\n: 1\nother: 2\n",
     {"explicit": 1, "other": 2}),
    ("'quoted key': 1\n\"dq key\": 2\n",
     {"quoted key": 1, "dq key": 2}),
    ("a: !!str 123\nb: !!int '42'\nc: !!float 3\n"
     "d: !!bool 'true'\ne: !!null ''\n",
     {"a": "123", "b": 42, "c": 3.0, "d": True,
      "e": None}),
    ("a: !!seq [1, 2]\nb: !!map {x: 1}\n",
     {"a": [1, 2], "b": {"x": 1}}),
    ("%YAML 1.2\n---\na: 1\n", {"a": 1}),
    ("--- just a scalar\n", "just a scalar"),
    ("a: 1\n...\n", {"a": 1}),
    ("# comment only\n\n# more\n", None),
    ("", None),
    ("a:\nb: ~\nc: Null\nd: TRUE\ne: False\n",
     {"a": None, "b": None, "c": None, "d": True,
      "e": False}),
    ("a: 0x1F\nc: -42\nd: +7\n",
     {"a": 31, "c": -42, "d": 7}),
    ("a: 1.0\nb: .5\nc: -2.5e+3\nd: 1.0e+16\n",
     {"a": 1.0, "b": 0.5, "c": -2500.0, "d": 1e16}),
    ("a: .inf\nb: -.inf\nc: .nan\n",
     {"a": float("inf"), "b": float("-inf"),
      "c": float("nan")}),
    ("a: [1,\n  2,\n  3]\nb: {x: 1,\n  y: 2}\n",
     {"a": [1, 2, 3], "b": {"x": 1, "y": 2}}),
    ("a: [key: value, other: 2]\n",
     {"a": [{"key": "value"}, {"other": 2}]}),
    ("a: [1, 2,]\nb: {x: 1,}\n",
     {"a": [1, 2], "b": {"x": 1}}),
    ("a: []\nb: {}\nc: ''\n", {"a": [], "b": {}, "c": ""}),
    ("- &item\n  name: anchored\n- *item\n",
     [{"name": "anchored"}, {"name": "anchored"}]),
    ("a: &list [1, 2]\nb: [*list, 3]\n",
     {"a": [1, 2], "b": [[1, 2], 3]}),
    ("key: value # trailing comment\n"
     "other: '# not comment'\n",
     {"key": "value", "other": "# not comment"}),
    ("سلام: دنیا\nemoji: 😀\n",
     {"سلام": "دنیا", "emoji": "😀"}),
    ("a:\n  b:\n    c:\n      - deep\n",
     {"a": {"b": {"c": ["deep"]}}}),
    ("- |\n  block in seq\n- >\n  folded in seq\n",
     ["block in seq\n", "folded in seq\n"]),
    ("a: \"line\\nbreak\\ttab\\\\backslash\\\"quote\"\n",
     {"a": 'line\nbreak\ttab\\backslash"quote'}),
    ("plain top scalar\n", "plain top scalar"),
    ("42\n", 42),
    ("- a\n-\n- b\n", ["a", None, "b"]),
    ("a: &x\n  b: 1\nc: *x\n",
     {"a": {"b": 1}, "c": {"b": 1}}),
    ("&a\nkey: 1\n", {"key": 1}),
    ("- &a\n  name: x\n- *a\n",
     [{"name": "x"}, {"name": "x"}]),
    ("a: [&x 1, *x]\n", {"a": [1, 1]}),
    ("a:\n- b:\n  - 1\n  - 2\n",
     {"a": [{"b": [1, 2]}]}),
    ("a: 1\r\nb: 2\r\n", {"a": 1, "b": 2}),
    ("? a\n: - 1\n  - 2\n", {"a": [1, 2]}),
    ("? a\n: b: 1\n  c: 2\n", {"a": {"b": 1, "c": 2}}),
    ("a: >\n  normal\n    indented\n  normal\n",
     {"a": "normal\n  indented\nnormal\n"}),
    ("- key:\n  - 1\n  - 2\n- key2: v\n",
     [{"key": [1, 2]}, {"key2": "v"}]),
    ("a: plain:with:colons\n",
     {"a": "plain:with:colons"}),
]

YAML_ERRORS = [
    # (yaml, code, "line:col" prefix)
    ("a: 1\na: 2\n", 2, "2:1:"),
    ("a: {x: 1, x: 2}\n", 2, "1:"),
    ("a:\n\tb: 1\n", 6, "2:1:"),
    ("a: *missing\n", 3, "1:4:"),
    ("a: !custom 1\n", 5, "1:4:"),
    ("a: !!set {1: null}\n", 5, "1:4:"),
    ("a: !!timestamp 2024-01-01\n", 5, "1:4:"),
    ("%TAG !e! tag:example.com,2024:\n---\na: 1\n",
     5, "1:1:"),
    ("a:\n  <<: 42\n", 10, "2:3:"),
    ("a: \"bad \\q escape\"\n", 7, "1:"),
    ("a: \"unterminated\n", 7, "1:"),
    ("a: [1, 2\n", 1, "1:"),
    ("a: [1,, 2]\n", 1, "1:"),
    ("---\na: 1\n---\nb: 2\n", 8, "1:1:"),
    ("? [complex, key]\n: 1\n", 1, "1:"),
    ("a: |\n   x\n  y\n", 1, "3:"),
    ("a: plain\n  b: c\n", 1, "2:"),
    ("a: 'quoted' trailing\n", 1, "1:"),
    ("...\n", 1, "1:1:"),
    ("a: &bad!name 1\n", 1, "1:"),
    ("- a\nb: 1\n", 1, "2:"),
    ("a: !!int notanint\n", 7, "1:"),
    ("a: \"\\ud83d lone\"\n", 7, "1:"),
    ("a: &x first\nb: &x second\n", 1, "2:"),
    ("a: &a {x: .inf}\nb:\n  <<: *a\n", 7, "3:"),
]

# Labelled divergences from PyYAML (YAML 1.1 forms):
# (yaml, our value, pyyaml value or "error"/"date")
YAML_DIVERGENCES = [
    ("a: yes\nb: on\nc: off\n",
     {"a": "yes", "b": "on", "c": "off"},
     {"a": True, "b": True, "c": False}),
    ("a: 0123\n", {"a": 123}, {"a": 83}),
    ("a: 1_000\n", {"a": "1_000"}, {"a": 1000}),
    ("a: 2024-01-01\n", {"a": "2024-01-01"}, "date"),
    ("a: 1e+16\n", {"a": 1e16}, {"a": "1e+16"}),
    ("a: 0o17\n", {"a": 15}, {"a": "0o17"}),
    ("a: -2.5e3\n", {"a": -2500.0}, {"a": "-2.5e3"}),
    ("1: one\ntrue: yes-bool\n",
     {"1": "one", "true": "yes-bool"},
     {1: "one", True: "yes-bool"}),
]


def random_yaml_value(rng, depth=0):
    choices = ["null", "bool", "int", "float", "str"]
    if depth < 3:
        choices += ["list", "dict"]
    kind = rng.choice(choices)
    if kind == "null":
        return None
    if kind == "bool":
        return rng.choice([True, False])
    if kind == "int":
        return rng.choice(INT_POOL)
    if kind == "float":
        return rng.choice(FLOAT_POOL + [float("inf"),
                                         float("-inf")])
    if kind == "str":
        return rng.choice(STRING_POOL + [
            "yes", "no", "on", "2024-01-01", "a: b", "#hash",
            "- dash", "? q", "[bracket]", "{brace}", "a,b",
            "it's", 'say "hi"', "back\\slash", "line1\nline2",
            "tab\there", "", " ", "null", "~", "1.5", "0x10",
            "x" * 80, "سلام دنیا",
        ])
    if kind == "list":
        return [random_yaml_value(rng, depth + 1)
                for _ in range(rng.randrange(0, 5))]
    keys = ["a", "b", "key", "123", "y", "a: b", "", "سلام",
            "true", "x y"]
    rng.shuffle(keys)
    return {keys[i]: random_yaml_value(rng, depth + 1)
            for i in range(rng.randrange(0, 5))}


def main():
    for module in ("std/json_codec.nx", "std/yaml.nx"):
        lines = len((ROOT / module).read_text().splitlines())
        print(f"{module} {lines} lines")
        check(f"{module} present", lines > 300, f"{lines}")
    print("PyYAML", pyyaml.__version__ if pyyaml else "absent")
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe = tmp / "driver"
        r = build(DRIVER, ".item13b-driver.nx", exe)
        check("driver build", r.returncode == 0,
              (r.stdout + r.stderr)[:3000])
        if r.returncode != 0:
            return finish()
        # ---- unit program ----
        out, q = run_driver(exe, "unit")
        check("unit rc/heap", out is not None,
              q.stderr[-300:] + q.stdout[-500:])
        if out:
            print(out)
            for needle in [
                    "getter-age 36", "getter-role user",
                    "has-nick false", "getter-missing 3",
                    "getter-wrong 2", "getter-city Tehran",
                    "decode-owned true",
                    'encode-spec {"city": "Shiraz"}',
                    "clone-decode true", "spec-bad-kind 6",
                    "spec-dup-wire 6", "spec-bad-default 6",
                    "spec-bad-range 6", "spec-bad-child 6",
                    "spec-bad-spec-index -1",
                    "encode-nonfinite 7",
                    "$: non-finite float is not valid JSON",
                    "yaml-free-load true", "yaml-clone-cap 4",
                    "yaml-empty-all 0",
                    "yaml-empty-single-kind 0",
                    "yaml-dump-inf x: .inf",
                    "yaml-dump-all-bad 11"]:
                check(f"unit {needle}", needle in out, out)
        # ---- JSON raw differential vs CPython json ----
        rng = random.Random(20261228)
        mismatches = []
        for i in range(250):
            value = random_json(rng)
            payload = json.dumps(value, ensure_ascii=bool(i % 2))
            out, q = run_driver(exe, "json-raw", payload)
            want = json.dumps(value, ensure_ascii=True)
            got = None
            if out and out.startswith("json ok "):
                got = out.splitlines()[0][len("json ok "):]
            if got != want:
                mismatches.append(
                    f"{payload!r}: Nox={got!r} py={want!r}")
        check("json raw differential (250 seeded)",
              not mismatches, "\n".join(mismatches[:10]))
        print(f"json raw differential 250 cases, "
              f"{len(mismatches)} mismatches")
        # Float formatting round-trip, exact text.
        float_bad = []
        for value in FLOAT_POOL:
            payload = repr(value)
            out, q = run_driver(exe, "json-raw", payload)
            got = out.splitlines()[0][len("json ok "):] \
                if out else None
            if got != json.dumps(value):
                float_bad.append(f"{payload}: {got!r}")
        check("json float round-trip text", not float_bad,
              "; ".join(float_bad))
        # ---- JSON codec differential (valid users) ----
        mismatches = []
        for i in range(150):
            obj = random_user(rng)
            payload = json.dumps(obj, ensure_ascii=bool(i % 3))
            out, q = run_driver(exe, "json-decode", payload)
            got = parse_driver_ok(out, "json") if out else None
            want = normalize_user(obj)
            if canon(got) != canon(want):
                mismatches.append(
                    f"{payload}: Nox={got!r} want={want!r} "
                    f"out={out!r}")
                continue
            # Encode the normalized form back: identical.
            out2, q2 = run_driver(
                exe, "json-encode",
                json.dumps(want, ensure_ascii=False))
            got2 = parse_driver_ok(out2, "json") if out2 else None
            if canon(got2) != canon(want):
                mismatches.append(
                    f"encode {want!r}: Nox={got2!r} {out2!r}")
        check("json codec differential (150 seeded users)",
              not mismatches, "\n".join(mismatches[:8]))
        print(f"json codec differential 150 cases, "
              f"{len(mismatches)} mismatches")
        # ---- JSON error corpus ----
        for payload, code, needle in JSON_ERRORS:
            out, q = run_driver(exe, "json-decode", payload)
            ok = bool(out) and f"json err {code}" in out \
                and needle in out
            check(f"json error {needle}", ok, repr(out))
        print(f"json error corpus {len(JSON_ERRORS)} cases")
        # ---- YAML hand corpus + PyYAML + round-trip ----
        for text, want in YAML_CASES:
            out, q = run_driver(exe, "yaml-roundtrip", text)
            got = parse_driver_ok(out, "yaml") if out else None
            roundtrip = None
            if out:
                for line in out.splitlines():
                    if line.startswith("yaml roundtrip "):
                        roundtrip = json.loads(
                            line[len("yaml roundtrip "):])
            check(f"yaml case {text[:30]!r}",
                  canon(got) == canon(want)
                  and canon(roundtrip) == canon(want),
                  f"Nox={got!r} rt={roundtrip!r} want={want!r} "
                  f"out={out!r}")
            if pyyaml is not None:
                py_value = pyyaml.safe_load(text)
                check(f"pyyaml agrees {text[:30]!r}",
                      canon_unordered(py_value)
                      == canon_unordered(want),
                      f"py={py_value!r} want={want!r}")
                # Our emitted YAML (after the two json
                # lines) must load in PyYAML to the same.
                if out:
                    emitted = extract_yaml(out)
                    py_round = pyyaml.safe_load(emitted)
                    check(f"pyyaml reads our emit "
                          f"{text[:30]!r}",
                          canon_unordered(py_round)
                          == canon_unordered(want),
                          f"emitted={emitted!r} py={py_round!r}")
        print(f"yaml hand corpus {len(YAML_CASES)} cases")
        # Multi-document.
        out, q = run_driver(
            exe, "yaml-load-all",
            "---\na: 1\n---\n- x\n- y\n...\n---\nscalar\n")
        got = parse_driver_ok(out, "yaml") if out else None
        check("yaml load_all multi",
              canon(got) == canon([{"a": 1}, ["x", "y"],
                                   "scalar"]),
              repr(out))
        if pyyaml is not None:
            py_docs = list(pyyaml.safe_load_all(
                "---\na: 1\n---\n- x\n- y\n...\n---\nscalar\n"))
            check("pyyaml load_all agrees",
                  canon_unordered(py_docs)
                  == canon_unordered(got), repr(py_docs))
        out, q = run_driver(exe, "yaml-load-all",
                            "---\n...\n---\nb: 2\n")
        got = parse_driver_ok(out, "yaml") if out else None
        check("yaml load_all empty first doc",
              canon(got) == canon([None, {"b": 2}]),
              repr(out))
        deep = "[" * 200 + "]" * 200 + "\n"
        out, q = run_driver(exe, "yaml-load", deep)
        check("yaml deep nesting err 9",
              bool(out) and "yaml err 9" in out, repr(out))
        # ---- YAML error corpus ----
        for text, code, prefix in YAML_ERRORS:
            out, q = run_driver(exe, "yaml-load", text)
            ok = bool(out) and f"yaml err {code}" in out \
                and prefix in out
            check(f"yaml error {text[:30]!r} -> {code}",
                  ok, repr(out))
        print(f"yaml error corpus {len(YAML_ERRORS)} cases")
        # Alias cap: billion laughs, default cap and small.
        bomb = (
            'a: &a ["lol","lol","lol","lol","lol","lol",'
            '"lol","lol","lol"]\n'
            'b: &b [*a,*a,*a,*a,*a,*a,*a,*a,*a]\n'
            'c: &c [*b,*b,*b,*b,*b,*b,*b,*b,*b]\n'
            'd: &d [*c,*c,*c,*c,*c,*c,*c,*c,*c]\n'
            'e: &e [*d,*d,*d,*d,*d,*d,*d,*d,*d]\n'
            'f: &f [*e,*e,*e,*e,*e,*e,*e,*e,*e]\n'
            'g: [*f,*f,*f,*f,*f,*f,*f,*f,*f]\n')
        out, q = run_driver(exe, "yaml-load", bomb)
        check("yaml billion-laughs default cap",
              bool(out) and "yaml err 4" in out, repr(out))
        out, q = run_driver(exe, "yaml-cap", bomb, "100")
        check("yaml billion-laughs small cap",
              bool(out) and "yaml err 4" in out, repr(out))
        # A modest alias use under the cap still works.
        out, q = run_driver(
            exe, "yaml-cap",
            "a: &a [1, 2]\nb: *a\nc: *a\n", "100")
        got = parse_driver_ok(out, "yaml") if out else None
        check("yaml alias under cap",
              canon(got) == canon({"a": [1, 2], "b": [1, 2],
                                   "c": [1, 2]}),
              repr(out))
        # Duplicate policy: reject default, allow matches
        # PyYAML last-wins.
        out, q = run_driver(exe, "yaml-dup-allow",
                            "a: 1\na: 2\n")
        got = parse_driver_ok(out, "yaml") if out else None
        check("yaml duplicate last-wins option",
              canon(got) == canon({"a": 2}), repr(out))
        # ---- labelled divergences ----
        for text, ours, theirs in YAML_DIVERGENCES:
            out, q = run_driver(exe, "yaml-load", text)
            got = parse_driver_ok(out, "yaml") if out else None
            check(f"yaml divergence ours {text[:24]!r}",
                  canon(got) == canon(ours),
                  f"Nox={got!r} want={ours!r}")
            if pyyaml is not None and theirs != "date":
                py_value = pyyaml.safe_load(text)
                check(f"yaml divergence pyyaml {text[:24]!r}",
                      canon(py_value) == canon(theirs),
                      f"py={py_value!r} want={theirs!r}")
            if pyyaml is not None and theirs == "date":
                py_value = pyyaml.safe_load(text)
                check("yaml divergence pyyaml date",
                      type(py_value["a"]).__name__ == "date",
                      repr(py_value))
        print(f"yaml divergences {len(YAML_DIVERGENCES)} cases")
        # ---- YAML seeded differential ----
        if pyyaml is not None:
            mismatches = []
            for i in range(150):
                value = random_yaml_value(rng)
                if not isinstance(value, (dict, list)):
                    value = {"root": value}
                text = pyyaml.safe_dump(
                    value, allow_unicode=True, sort_keys=False,
                    default_flow_style=bool(i % 4 == 0))
                out, q = run_driver(exe, "yaml-load", text)
                got = parse_driver_ok(out, "yaml") if out else None
                if canon(got) != canon(value):
                    mismatches.append(
                        f"pyyaml->Nox {text!r}: Nox={got!r} "
                        f"want={value!r} out={out!r}")
                    continue
                # Nox emit -> PyYAML load (roundtrip mode:
                # a JSON payload cannot carry .inf/.nan).
                out2, q2 = run_driver(
                    exe, "yaml-roundtrip", text)
                if not out2:
                    mismatches.append(f"Nox dump failed {value!r}")
                    continue
                emitted = extract_yaml(out2)
                py_back = pyyaml.safe_load(emitted)
                if canon_unordered(py_back) \
                        != canon_unordered(value):
                    mismatches.append(
                        f"nix->pyyaml {emitted!r}: "
                        f"py={py_back!r} want={value!r}")
            check("yaml seeded differential (150 structures)",
                  not mismatches, "\n".join(mismatches[:8]))
            print(f"yaml seeded differential 150 cases, "
                  f"{len(mismatches)} mismatches")
        else:
            print("SKIP yaml seeded differential "
                  "(PyYAML not importable; hand corpus ran)")
        # ---- must-use Result enforcement ----
        for name, src in (("json", REJECT_JSON),
                          ("yaml", REJECT_YAML)):
            reject_exe = tmp / f"reject-{name}"
            r = build(src, f".item13b-reject-{name}.nx",
                      reject_exe)
            check(f"must-use Result enforced ({name})",
                  r.returncode != 0
                  and "Result must be used"
                  in (r.stdout + r.stderr),
                  f"rc={r.returncode} "
                  f"out={(r.stdout + r.stderr)[:300]!r}")
        # ---- hello size ----
        hello = tmp / "hello"
        r = build(HELLO, ".item13b-hello.nx", hello)
        check("hello build", r.returncode == 0,
              (r.stdout + r.stderr)[:500])
        if r.returncode == 0:
            size = hello.stat().st_size
            print(f"hello {size} bytes")
            check("hello 6120", size == 6120, f"{size}")
    return finish()


def finish():
    if failures:
        print(f"{checks - len(failures)}/{checks} "
              "item13b_json_yaml checks passed")
        for failure in failures:
            print("FAIL", failure)
        return 1
    print(checks, "item13b_json_yaml checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
