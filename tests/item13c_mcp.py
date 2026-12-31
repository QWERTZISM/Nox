#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche C: JSON-RPC + MCP server + dogfood apps.

std/jsonrpc.nx: parse/validate single + batch messages,
notifications, id types, error codes -32700/-32600 and
serializers for -32601/-32602/-32603 shapes.
std/mcp.nx + projects/nx-mcp-demo: a Python client speaks
spec-example-shaped MCP over stdio (initialize handshake,
notifications/initialized, ping, tools/list+call with
inputSchema validation, resources/list+read,
prompts/list+get, unknown method/tool, invalid params,
batch, sandboxed read_file traversal/symlink negatives).
Dogfood apps: nx-grep (walk+gitignore+linear regex,
differential vs a Python oracle and GNU grep), nx-json
(jq-subset, differential vs jq), nx-hash (differential
vs hashlib/sha256sum shapes, -c verify).

Programs run via ./nxc-self --audit-heap, 0 live blocks.
Hello binary size is checked at 6120 bytes. One project
is also built through ./nx build and run.
"""
import hashlib
import json
import os
import random
import select
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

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


def build_source(src_text, src_name, exe):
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


def build_app(project, exe):
    main = ROOT / "projects" / project / "main.nx"
    return build_source(main.read_text(),
                        f".item13c-{project}.nx", exe)


def run_app(exe, args, inp=None, cwd=None):
    q = subprocess.run([str(exe)] + args, input=inp,
                       capture_output=True, text=True,
                       timeout=60, cwd=cwd or ROOT)
    check(f"heap0 {Path(exe).name} {args[:2]}",
          "0 live blocks" in q.stderr, q.stderr[-200:])
    return q


# ---------------- jsonrpc unit driver ----------------

JSONRPC_DRIVER = r'''
import "std/jsonrpc.nx";
import "std:nx/sys";

function summarize(text:string):void {
    let message=jsonrpc_parse_message(text);
    let out=String.from("batch=");
    if message.is_batch {out.append("1");}else {
        out.append("0");
    }
    while message.entries.length()>0 {
        let entry=message.entries.remove(0);
        out.append(" | ");
        if entry.is_error {
            out.append("err ");
            out.append_i64(entry.error_code);
            out.append(" id=");
            let id_text=json_dumps_utf8(entry.id.clone());
            out.append(id_text.to_string());
        }else {
            if entry.is_notification() {
                out.append("notif ");
            }else {
                out.append("req ");
            }
            out.append(entry.method.to_string());
            out.append(" id=");
            let id_text=json_dumps_utf8(entry.id.clone());
            out.append(id_text.to_string());
            out.append(" params=");
            if entry.has_params {
                let p_text=json_dumps_utf8(
                    entry.params.clone());
                out.append(p_text.to_string());
            }else {
                out.append("-");
            }
        }
    }
    print(out.to_string());
}

let lines=Vector<string>();
while true {
    let line_opt=sys_stdin_readline();
    if line_opt.is_none() {break;}
    let line=line_opt.take();
    while line.length()>0
        && line.byte_at(line.length()-1)==10 {
        line.truncate(line.length()-1);
    }
    if line.length()==0 {continue;}
    lines.push(line.to_string());
}
for i in range(0,lines.length()) {
    summarize(lines.at(i));
}
// Serializers.
let r1=jsonrpc_result_text(json_int(7),
    json_string(String.from("ok")));
print("result",r1.to_string());
let e1=jsonrpc_error_text(json_string(String.from("a")),
    jsonrpc_method_not_found_code(),"Method not found");
print("error",e1.to_string());
let data=json_object();
data.put(String.from("uri"),
    json_string(String.from("x://y")));
let e2=jsonrpc_error_data_text(json_null(),
    jsonrpc_invalid_params_code(),"Invalid params",
    move data);
print("error-data",e2.to_string());
let e3=jsonrpc_error_text(json_int(1),
    jsonrpc_internal_error_code(),"Internal error");
print("error-internal",e3.to_string());
let params=json_object();
params.put(String.from("name"),
    json_string(String.from("echo")));
let q1=jsonrpc_request_text("tools/call",move params,
    json_int(3));
print("request",q1.to_string());
let n1=jsonrpc_notification_text(
    "notifications/initialized",json_object());
print("notification",n1.to_string());
let empty=Vector<String>();
let joined_empty=jsonrpc_join_batch(move empty);
print("join-empty",joined_empty.length());
let parts=Vector<String>();
parts.push(String.from("{\"a\":1}"));
parts.push(String.from("{\"b\":2}"));
let joined=jsonrpc_join_batch(move parts);
print("join",joined.to_string());
print("codes",jsonrpc_parse_error_code(),
    jsonrpc_invalid_request_code(),
    jsonrpc_method_not_found_code(),
    jsonrpc_invalid_params_code(),
    jsonrpc_internal_error_code());
'''

JSONRPC_CASES = [
    ('{"jsonrpc":"2.0","id":1,"method":"ping"}',
     'batch=0 | req ping id=1 params=-'),
    ('{"jsonrpc":"2.0","id":"abc","method":"m","params":{"x":1}}',
     'batch=0 | req m id="abc" params={"x": 1}'),
    ('{"jsonrpc":"2.0","id":null,"method":"m"}',
     'batch=0 | req m id=null params=-'),
    ('{"jsonrpc":"2.0","method":"notifications/initialized"}',
     'batch=0 | notif notifications/initialized id=null params=-'),
    ('{"jsonrpc":"2.0","id":2,"method":"subtract","params":[42,23]}',
     'batch=0 | req subtract id=2 params=[42, 23]'),
    ('{"jsonrpc":"2.0","id":3,"method":"m","extra":true}',
     'batch=0 | req m id=3 params=-'),
    ('not json', 'batch=0 | err -32700 id=null'),
    ('{"jsonrpc":"2.0","id":1,"method":}',
     'batch=0 | err -32700 id=null'),
    ('42', 'batch=0 | err -32600 id=null'),
    ('"text"', 'batch=0 | err -32600 id=null'),
    ('{"id":9,"method":"m"}', 'batch=0 | err -32600 id=9'),
    ('{"jsonrpc":"1.0","id":9,"method":"m"}',
     'batch=0 | err -32600 id=9'),
    ('{"jsonrpc":2.0,"id":9,"method":"m"}',
     'batch=0 | err -32600 id=9'),
    ('{"jsonrpc":"2.0","id":9}',
     'batch=0 | err -32600 id=9'),
    ('{"jsonrpc":"2.0","id":9,"method":42}',
     'batch=0 | err -32600 id=9'),
    ('{"jsonrpc":"2.0","id":9,"method":""}',
     'batch=0 | err -32600 id=9'),
    ('{"jsonrpc":"2.0","id":9,"method":"m","params":42}',
     'batch=0 | err -32600 id=9'),
    ('{"jsonrpc":"2.0","id":true,"method":"m"}',
     'batch=0 | err -32600 id=null'),
    ('{"jsonrpc":"2.0","id":1.5,"method":"m"}',
     'batch=0 | err -32600 id=null'),
    ('{"jsonrpc":"2.0","id":{"x":1},"method":"m"}',
     'batch=0 | err -32600 id=null'),
    ('[]', 'batch=1 | err -32600 id=null'),
    ('[{"jsonrpc":"2.0","id":1,"method":"a"},'
     '{"jsonrpc":"2.0","method":"n"},42,'
     '{"jsonrpc":"2.0","id":"z","method":"b"}]',
     'batch=1 | req a id=1 params=- | notif n id=null '
     'params=- | err -32600 id=null | req b id="z" params=-'),
    ('[{"jsonrpc":"2.0","method":"n1"},'
     '{"jsonrpc":"2.0","method":"n2"}]',
     'batch=1 | notif n1 id=null params=- | notif n2 '
     'id=null params=-'),
]


REGISTRATION_DRIVER = r'''
import "std/mcp.nx";
let server=McpServer("reg","0.1.0");
print(server.add_tool("echo","d","{\"type\":\"object\"}"));
print(server.add_tool("echo","dup","{\"type\":\"object\"}"));
print(server.add_tool("bad","d","not json"));
print(server.add_tool("bad2","d","[1]"));
print(server.add_tool("","d","{}"));
print(server.add_resource("x://a","a","d","text/plain","t"));
print(server.add_resource("x://a","dup","d","text/plain","t"));
print(server.add_prompt("p","d","[]","hi"));
print(server.add_prompt("p","dup","[]","hi"));
print(server.add_prompt("q","d","{}","hi"));
print(server.tool_count(),server.resource_count(),
    server.prompt_count());
print(mcp_latest_protocol_version(),
    mcp_resource_not_found_code());
'''

REJECT_MUST_USE = """
import "std/mcp.nx";
json_loads("{}");
"""


class McpClient:
    def __init__(self, exe, sandbox):
        self.proc = subprocess.Popen(
            [str(exe), str(sandbox)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, cwd=ROOT)
        self.next_id = 0

    def send_raw(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def read_msg(self, timeout=10):
        ready, _, _ = select.select([self.proc.stdout], [],
                                    [], timeout)
        if not ready:
            raise TimeoutError("no MCP response")
        line = self.proc.stdout.readline()
        if not line:
            raise EOFError("MCP server closed stdout")
        return json.loads(line)

    def request(self, method, params=None, req_id=None):
        self.next_id += 1
        rid = self.next_id if req_id is None else req_id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        self.send_raw(json.dumps(msg))
        return rid, self.read_msg()

    def notify(self, method, params=None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.send_raw(json.dumps(msg))

    def close(self):
        self.proc.stdin.close()
        err = self.proc.stderr.read()
        rc = self.proc.wait(timeout=30)
        return rc, err


def expect_error(name, resp, rid, code):
    check(name, resp.get("id") == rid
          and resp.get("error", {}).get("code") == code,
          json.dumps(resp)[:300])


def tool_text(resp):
    return resp["result"]["content"][0]["text"]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="item13c-"))
    try:
        # ---- jsonrpc driver ----
        exe = tmp / "jsonrpc-driver"
        r = build_source(JSONRPC_DRIVER, ".item13c-jsonrpc.nx",
                         exe)
        check("jsonrpc driver build", r.returncode == 0,
              r.stdout + r.stderr)
        inp = "\n".join(c for c, _ in JSONRPC_CASES) + "\n"
        q = run_app(exe, [], inp=inp)
        lines = q.stdout.splitlines()
        check("jsonrpc case count",
              len(lines) >= len(JSONRPC_CASES),
              f"{len(lines)} lines")
        for idx, (case, expected) in enumerate(JSONRPC_CASES):
            got = lines[idx] if idx < len(lines) else "<none>"
            check(f"jsonrpc[{idx}] {case[:40]}",
                  got == expected, f"got {got!r}")
        rest = lines[len(JSONRPC_CASES):]
        expected_rest = [
            'result {"jsonrpc": "2.0", "id": 7, "result": "ok"}',
            'error {"jsonrpc": "2.0", "id": "a", "error": '
            '{"code": -32601, "message": "Method not found"}}',
            'error-data {"jsonrpc": "2.0", "id": null, "error": '
            '{"code": -32602, "message": "Invalid params", '
            '"data": {"uri": "x://y"}}}',
            'error-internal {"jsonrpc": "2.0", "id": 1, '
            '"error": {"code": -32603, '
            '"message": "Internal error"}}',
            'request {"jsonrpc": "2.0", "id": 3, "method": '
            '"tools/call", "params": {"name": "echo"}}',
            'notification {"jsonrpc": "2.0", "method": '
            '"notifications/initialized", "params": {}}',
            'join-empty 0',
            'join [{"a":1},{"b":2}]',
            'codes -32700 -32600 -32601 -32602 -32603',
        ]
        check("jsonrpc serializers", rest == expected_rest,
              repr(rest))

        # ---- registration rejections ----
        exe = tmp / "registration-driver"
        r = build_source(REGISTRATION_DRIVER,
                         ".item13c-registration.nx", exe)
        check("registration driver build",
              r.returncode == 0, r.stdout + r.stderr)
        q = run_app(exe, [])
        check("registration rejections",
              q.stdout.splitlines() == [
                  "true", "false", "false", "false", "false",
                  "true", "false", "true", "false", "false",
                  "1 1 1", "2025-06-18 -32002"],
              q.stdout)

        # ---- must-use rejection ----
        r = build_source(REJECT_MUST_USE, ".item13c-reject.nx",
                         tmp / "reject")
        check("must-use discard rejected", r.returncode != 0,
              r.stdout + r.stderr)

        # ---- MCP demo over stdio ----
        demo = tmp / "nx-mcp-demo"
        r = build_app("nx-mcp-demo", demo)
        check("demo build", r.returncode == 0,
              r.stdout + r.stderr)
        sandbox = tmp / "sandbox"
        (sandbox / "sub").mkdir(parents=True)
        (sandbox / "sub" / "a.txt").write_text("hello file\n")
        (sandbox / "top.txt").write_text("top\n")
        secret = tmp / "secret.txt"
        secret.write_text("secret\n")
        os.symlink(secret, sandbox / "link.txt")
        os.symlink(tmp, sandbox / "dirlink")

        client = McpClient(demo, sandbox)
        # Before initialize: tools/list rejected, ping ok.
        rid, resp = client.request("tools/list")
        expect_error("pre-init tools/list", resp, rid, -32600)
        rid, resp = client.request("ping")
        check("pre-init ping", resp.get("result") == {},
              json.dumps(resp))
        rid, resp = client.request("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {"roots": {"listChanged": True}},
            "clientInfo": {"name": "item13c-client",
                           "version": "1.0"}})
        result = resp.get("result", {})
        check("initialize version",
              result.get("protocolVersion") == "2025-06-18",
              json.dumps(resp)[:300])
        check("initialize serverInfo",
              result.get("serverInfo") ==
              {"name": "nx-mcp-demo", "version": "0.1.0"},
              json.dumps(result.get("serverInfo")))
        check("initialize capabilities",
              result.get("capabilities") == {
                  "tools": {"listChanged": False},
                  "resources": {"subscribe": False,
                                "listChanged": False},
                  "prompts": {"listChanged": False}},
              json.dumps(result.get("capabilities")))
        check("initialize instructions",
              "read_file" in result.get("instructions", ""),
              json.dumps(result)[:200])
        client.notify("notifications/initialized")
        client.send_raw("")  # blank line ignored
        rid, resp = client.request("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "c", "version": "1"}})
        expect_error("second initialize", resp, rid, -32600)

        rid, resp = client.request("tools/list")
        tools = resp["result"]["tools"]
        check("tools/list names",
              [t["name"] for t in tools] ==
              ["echo", "add", "read_file"], json.dumps(tools))
        check("tools/list schema",
              tools[0]["inputSchema"]["required"] == ["text"]
              and tools[2]["inputSchema"]["properties"]
              ["path"]["type"] == "string",
              json.dumps(tools[0]))
        rid, resp = client.request("tools/list",
                                   {"cursor": "x"})
        expect_error("tools/list cursor", resp, rid, -32602)

        def call(name, arguments, req_id=None):
            return client.request(
                "tools/call",
                {"name": name, "arguments": arguments},
                req_id=req_id)

        rid, resp = call("echo", {"text": "héllo MCP"})
        check("echo", tool_text(resp) == "héllo MCP"
              and resp["result"]["isError"] is False,
              json.dumps(resp))
        rid, resp = call("add", {"a": 2, "b": 3})
        check("add int", tool_text(resp) == "5",
              json.dumps(resp))
        rid, resp = call("add", {"a": 1.5, "b": 2.25})
        check("add float", tool_text(resp) == "3.75",
              json.dumps(resp))
        rid, resp = call("add", {"a": 9223372036854775807,
                                 "b": 1})
        check("add overflow isError",
              resp["result"]["isError"] is True
              and tool_text(resp) == "overflow",
              json.dumps(resp))
        rid, resp = call("nope", {})
        expect_error("unknown tool", resp, rid, -32602)
        rid, resp = call("echo", {})
        expect_error("missing arg", resp, rid, -32602)
        rid, resp = call("echo", {"text": 42})
        expect_error("wrong arg type", resp, rid, -32602)
        rid, resp = call("echo", {"text": "x", "extra": 1})
        expect_error("additional arg", resp, rid, -32602)
        rid, resp = client.request(
            "tools/call", {"name": "echo", "arguments": [1]})
        expect_error("arguments non-object", resp, rid, -32602)
        rid, resp = client.request("tools/call", {})
        expect_error("call missing name", resp, rid, -32602)

        rid, resp = call("read_file", {"path": "sub/a.txt"})
        check("read_file ok",
              tool_text(resp) == "hello file\n",
              json.dumps(resp))
        rid, resp = call("read_file",
                         {"path": "sub/../top.txt"})
        check("read_file normalized inside",
              tool_text(resp) == "top\n", json.dumps(resp))
        for label, path in [
                ("dotdot", "../secret.txt"),
                ("dotdot-deep", "sub/../../secret.txt"),
                ("absolute", str(secret)),
                ("symlink-file", "link.txt"),
                ("symlink-dir", "dirlink/secret.txt"),
                ("directory", "sub"),
                ("missing", "nope.txt"),
                ("empty", "")]:
            rid, resp = call("read_file", {"path": path})
            check(f"read_file reject {label}",
                  resp["result"]["isError"] is True
                  and "secret" not in tool_text(resp),
                  json.dumps(resp))

        rid, resp = client.request("resources/list")
        resources = resp["result"]["resources"]
        check("resources/list",
              len(resources) == 1
              and resources[0]["uri"] == "demo://about"
              and resources[0]["mimeType"] == "text/plain",
              json.dumps(resources))
        rid, resp = client.request(
            "resources/read", {"uri": "demo://about"})
        contents = resp["result"]["contents"]
        check("resources/read",
              contents[0]["uri"] == "demo://about"
              and "nx-mcp-demo" in contents[0]["text"],
              json.dumps(contents))
        rid, resp = client.request(
            "resources/read", {"uri": "demo://nope"})
        expect_error("resources/read unknown", resp, rid,
                     -32002)
        check("resources/read unknown data",
              resp["error"].get("data") ==
              {"uri": "demo://nope"}, json.dumps(resp))
        rid, resp = client.request("resources/templates/list")
        check("templates empty",
              resp["result"] == {"resourceTemplates": []},
              json.dumps(resp))

        rid, resp = client.request("prompts/list")
        prompts = resp["result"]["prompts"]
        check("prompts/list",
              [p["name"] for p in prompts] == ["greet"]
              and prompts[0]["arguments"][0]["required"]
              is True, json.dumps(prompts))
        rid, resp = client.request(
            "prompts/get",
            {"name": "greet", "arguments": {"who": "Ada"}})
        check("prompts/get",
              resp["result"]["messages"][0]["content"]
              ["text"] == "Please greet Ada warmly."
              and resp["result"]["messages"][0]["role"]
              == "user", json.dumps(resp))
        rid, resp = client.request(
            "prompts/get", {"name": "greet", "arguments": {}})
        expect_error("prompts/get missing arg", resp, rid,
                     -32602)
        rid, resp = client.request(
            "prompts/get", {"name": "nope", "arguments": {}})
        expect_error("prompts/get unknown", resp, rid, -32602)

        rid, resp = client.request("unknown/method")
        expect_error("unknown method", resp, rid, -32601)
        client.notify("notifications/cancelled",
                      {"requestId": 999, "reason": "test"})
        client.notify("notifications/unknown")
        rid, resp = client.request("ping", req_id="str-id")
        check("string id ping + notif silence",
              resp.get("id") == "str-id"
              and resp.get("result") == {}, json.dumps(resp))
        client.send_raw("this is not json")
        resp = client.read_msg()
        expect_error("parse error", resp, None, -32700)
        client.send_raw('{"jsonrpc":"2.0","id":77}')
        resp = client.read_msg()
        expect_error("invalid request", resp, 77, -32600)
        # Batch: ping + tool call + notification.
        client.send_raw(json.dumps([
            {"jsonrpc": "2.0", "id": 100, "method": "ping"},
            {"jsonrpc": "2.0", "id": 101,
             "method": "tools/call",
             "params": {"name": "echo",
                        "arguments": {"text": "batch"}}},
            {"jsonrpc": "2.0",
             "method": "notifications/cancelled",
             "params": {"requestId": 100}}]))
        resp = client.read_msg()
        check("batch responses",
              isinstance(resp, list) and len(resp) == 2
              and resp[0]["id"] == 100
              and resp[1]["id"] == 101
              and tool_text(resp[1]) == "batch",
              json.dumps(resp))
        client.send_raw("[]")
        resp = client.read_msg()
        check("empty batch",
              isinstance(resp, list) and len(resp) == 1
              and resp[0]["error"]["code"] == -32600,
              json.dumps(resp))
        rc, err = client.close()
        check("demo exit 0 heap0",
              rc == 0 and "0 live blocks" in err,
              f"rc={rc} err={err[-200:]}")

        # Version negotiation on fresh servers.
        for requested, expected in [
                ("2024-11-05", "2024-11-05"),
                ("2025-03-26", "2025-03-26"),
                ("1999-01-01", "2025-06-18")]:
            c = McpClient(demo, sandbox)
            rid, resp = c.request("initialize", {
                "protocolVersion": requested,
                "capabilities": {},
                "clientInfo": {"name": "c", "version": "1"}})
            check(f"negotiate {requested}",
                  resp["result"]["protocolVersion"] == expected,
                  json.dumps(resp)[:200])
            rc, err = c.close()
            check(f"negotiate {requested} heap0",
                  rc == 0 and "0 live blocks" in err, err[-200:])
        c = McpClient(demo, sandbox)
        rid, resp = c.request("initialize", {"capabilities": {}})
        expect_error("initialize missing version", resp, rid,
                     -32602)
        rc, err = c.close()
        check("initialize missing version heap0",
              rc == 0 and "0 live blocks" in err, err[-200:])

        # ---- nx build path for the demo project ----
        proj = ROOT / "projects" / "nx-mcp-demo"
        q = subprocess.run(["../../nx", "build"], cwd=proj,
                           capture_output=True, text=True,
                           timeout=300)
        built = proj / "build" / "nx-mcp-demo"
        check("nx build demo", q.returncode == 0
              and built.exists(), q.stdout + q.stderr)
        if built.exists():
            c = McpClient(built, sandbox)
            rid, resp = c.request("initialize", {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "c", "version": "1"}})
            check("nx-built demo initialize",
                  resp["result"]["serverInfo"]["name"]
                  == "nx-mcp-demo", json.dumps(resp)[:200])
            rc, err = c.close()
            check("nx-built demo exit", rc == 0, err[-200:])
        shutil.rmtree(proj / "build", ignore_errors=True)

        # ---- nx-grep differential ----
        grep_exe = tmp / "nx-grep"
        r = build_app("nx-grep", grep_exe)
        check("nx-grep build", r.returncode == 0,
              r.stdout + r.stderr)
        tree = tmp / "tree"
        (tree / "sub" / "deep").mkdir(parents=True)
        (tree / ".git").mkdir()
        (tree / "a.txt").write_text(
            "hello world\nHELLO again\nbye hello\n")
        (tree / "sub" / "b.txt").write_text(
            "hello sub\nnothing\n")
        (tree / "sub" / "deep" / "c.log").write_text(
            "deep hello\n")
        (tree / "ignored.txt").write_text("hello ignored\n")
        (tree / ".gitignore").write_text("ignored.txt\n*.log\n")
        (tree / ".git" / "config").write_text("hello git\n")
        (tree / "bin.dat").write_bytes(b"a\x00hello bin\n")
        (tree / "empty.txt").write_text("")

        def grep_oracle(pattern, ignore_case=False,
                        fixed=False, invert=False,
                        no_ignore=False, max_depth=-1):
            import re as pyre
            files = []
            for base, dirs, names in os.walk(tree):
                dirs.sort()
                rel = Path(base).relative_to(tree)
                depth = 0 if str(rel) == "." else \
                    len(rel.parts)
                if not no_ignore and ".git" in dirs:
                    dirs.remove(".git")
                if max_depth >= 0 and depth >= max_depth:
                    dirs[:] = []
                for name in sorted(names):
                    path = Path(base) / name
                    relp = path.relative_to(tree)
                    if max_depth >= 0 and \
                            len(relp.parts) > max_depth:
                        continue
                    if not no_ignore:
                        if name == "ignored.txt" or \
                                name.endswith(".log"):
                            continue
                    files.append(path)
            # walk order: depth-first, byte-sorted siblings
            ordered = []

            def visit(directory, depth):
                entries = sorted(os.listdir(directory))
                for name in entries:
                    path = Path(directory) / name
                    relp = path.relative_to(tree)
                    if not no_ignore and name == ".git" \
                            and path.is_dir():
                        continue
                    if max_depth >= 0 and \
                            len(relp.parts) > max_depth:
                        continue
                    if path.is_dir():
                        visit(path, depth + 1)
                    else:
                        if not no_ignore and (
                                name == "ignored.txt" or
                                name.endswith(".log")):
                            continue
                        ordered.append(path)
            visit(tree, 1)
            out = []
            for path in ordered:
                data = path.read_bytes()
                if b"\x00" in data:
                    continue
                text = data.decode()
                lines = text.split("\n")
                if text.endswith("\n"):
                    lines = lines[:-1]
                if text == "":
                    lines = []
                for idx, line in enumerate(lines, 1):
                    if fixed:
                        matched = (pattern.lower() in
                                   line.lower()) if ignore_case \
                            else pattern in line
                    else:
                        flags = pyre.IGNORECASE if \
                            ignore_case else 0
                        matched = pyre.search(
                            pattern, line, flags) is not None
                    if invert:
                        matched = not matched
                    if matched:
                        out.append(f"{path}:{idx}:{line}")
            return out

        grep_cases = [
            (["hello", str(tree)], {}),
            (["-i", "hello", str(tree)],
             {"ignore_case": True}),
            (["-F", "hello sub", str(tree)], {"fixed": True}),
            (["-v", "hello", str(tree)], {"invert": True}),
            (["--no-ignore", "hello", str(tree)],
             {"no_ignore": True}),
            (["--max-depth", "1", "hello", str(tree)],
             {"max_depth": 1}),
            (["^hello", str(tree)], {}),
            (["h.llo|bye", str(tree)], {}),
            (["[0-9]+", str(tree)], {}),
        ]
        for args, kw in grep_cases:
            pattern = args[-2] if args[-1] == str(tree) \
                else args[0]
            # pattern is the arg before the tree path
            pattern = args[args.index(str(tree)) - 1]
            expected = grep_oracle(pattern, **kw)
            q = run_app(grep_exe, args)
            got = q.stdout.splitlines()
            check(f"nx-grep {args}",
                  got == expected
                  and q.returncode == (0 if expected else 1),
                  f"rc={q.returncode} got={got} exp={expected}")
        # -c / -l shapes
        q = run_app(grep_exe, ["-c", "hello", str(tree)])
        counts = dict(line.rsplit(":", 1)
                      for line in q.stdout.splitlines())
        check("nx-grep -c",
              counts.get(str(tree / "a.txt")) == "2"
              and counts.get(str(tree / "sub" / "b.txt"))
              == "1", q.stdout)
        q = run_app(grep_exe, ["-l", "hello", str(tree)])
        check("nx-grep -l",
              q.stdout.splitlines() ==
              [str(tree / "a.txt"),
               str(tree / "sub" / "b.txt")], q.stdout)
        q = run_app(grep_exe,
                    ["--no-line-number", "hello",
                     str(tree / "a.txt")])
        check("nx-grep file + no-line-number",
              q.stdout.splitlines() ==
              [f"{tree}/a.txt:hello world",
               f"{tree}/a.txt:bye hello"], q.stdout)
        q = run_app(grep_exe, ["-a", "hello",
                               str(tree / "bin.dat")])
        check("nx-grep -a binary",
              q.returncode == 0
              and q.stdout.startswith(
                  f"{tree}/bin.dat:1:a"), q.stdout)
        q = run_app(grep_exe, ["hello", str(tree / "bin.dat")])
        check("nx-grep binary skipped",
              q.returncode == 1 and q.stdout == "", q.stdout)
        q = run_app(grep_exe, ["hello", str(tmp / "nope")])
        check("nx-grep missing path exit2",
              q.returncode == 2, str(q.returncode))
        q = run_app(grep_exe, ["[", str(tree)])
        check("nx-grep bad regex exit2",
              q.returncode == 2, str(q.returncode))
        q = run_app(grep_exe, ["-Z", "hello", str(tree)])
        check("nx-grep bad flag exit2",
              q.returncode == 2, str(q.returncode))
        # GNU grep differential on explicit files.
        files = [str(tree / "a.txt"),
                 str(tree / "sub" / "b.txt")]
        q = run_app(grep_exe, ["hello"] + files)
        g = subprocess.run(["grep", "-n", "hello"] + files,
                           capture_output=True, text=True)
        check("nx-grep vs GNU grep",
              q.stdout == g.stdout,
              f"{q.stdout!r} vs {g.stdout!r}")

        # ---- nx-json differential vs jq ----
        json_exe = tmp / "nx-json"
        r = build_app("nx-json", json_exe)
        check("nx-json build", r.returncode == 0,
              r.stdout + r.stderr)
        docs = [
            {"a": {"b": [1, 2, {"c": "x"}]}, "n": 3,
             "s": "héllo", "t": True, "z": None},
            [10, 20, [30], {"k": "v"}],
            {"b": 2, "a": 1, "c": [3, 1]},
            "plain string",
            42,
            {"a b": 7, "arr": []},
        ]
        filters = [".", ".a", ".a.b", ".a.b[2].c", ".a.b[]",
                   ".[0]", ".[-1]", ".[]", "length", "keys",
                   "type", ".s | length", ".a | type",
                   '.["a b"]', ".missing", ".missing.deep",
                   ".arr[]", ".n | length"]
        jq_cases = 0
        for doc in docs:
            text = json.dumps(doc, ensure_ascii=False)
            for filt in filters:
                jq = subprocess.run(
                    ["jq", "-c", filt], input=text,
                    capture_output=True, text=True)
                q = run_app(json_exe, ["-c", filt], inp=text)
                jq_cases += 1
                if jq.returncode != 0:
                    check(f"nx-json err {filt} on {text[:30]}",
                          q.returncode == 5,
                          f"jq rc={jq.returncode} "
                          f"nx rc={q.returncode} {q.stdout}")
                else:
                    expected = [json.loads(line) for line in
                                jq.stdout.splitlines()]
                    got = [json.loads(line) for line in
                           q.stdout.splitlines()]
                    check(f"nx-json {filt} on {text[:30]}",
                          q.returncode == 0 and got == expected,
                          f"got={got} exp={expected}")
        print(f"nx-json jq differential cases: {jq_cases}")
        q = run_app(json_exe, [".a"], inp='{"a":1}')
        check("nx-json pretty scalar", q.stdout == "1\n",
              repr(q.stdout))
        q = run_app(json_exe, ["."], inp='{"b":[1,2]}')
        check("nx-json pretty object",
              q.stdout == '{\n  "b": [\n    1,\n    2\n  ]\n}\n',
              repr(q.stdout))
        q = run_app(json_exe, ["-r", ".s"],
                    inp='{"s":"raw text"}')
        check("nx-json -r", q.stdout == "raw text\n",
              repr(q.stdout))
        q = run_app(json_exe, ["-e", ".[0]"], inp="[]")
        check("nx-json -e null exit1", q.returncode == 1,
              str(q.returncode))
        q = run_app(json_exe, ["-e", ".a"], inp='{"a":true}')
        check("nx-json -e true exit0", q.returncode == 0,
              str(q.returncode))
        q = run_app(json_exe, ["."], inp="{bad")
        check("nx-json parse error exit3",
              q.returncode == 3, str(q.returncode))
        q = run_app(json_exe, [".a + 1"], inp='{"a":1}')
        check("nx-json unsupported exit5",
              q.returncode == 5, str(q.returncode))
        doc_file = tmp / "doc.json"
        doc_file.write_text('{"x": [5, 6]}')
        q = run_app(json_exe, [".x[1]", str(doc_file)])
        check("nx-json file input", q.stdout == "6\n",
              repr(q.stdout))

        # ---- nx-hash differential ----
        hash_exe = tmp / "nx-hash"
        r = build_app("nx-hash", hash_exe)
        check("nx-hash build", r.returncode == 0,
              r.stdout + r.stderr)
        rng = random.Random(20261228)
        hash_files = {}
        for name, data in [
                ("empty.bin", b""),
                ("abc.txt", b"abc"),
                ("bin.dat", bytes(range(256)) * 40),
                ("big.bin", rng.randbytes(1024 * 1024)),
                ("فارسی.txt", "سلام دنیا\n".encode())]:
            path = tmp / name
            path.write_bytes(data)
            hash_files[path] = data
        for algo in ["sha256", "sha512", "sha1", "md5"]:
            q = run_app(hash_exe,
                        [f"--{algo}"] +
                        [str(p) for p in hash_files])
            expected = "".join(
                f"{hashlib.new(algo, data).hexdigest()}  {p}\n"
                for p, data in hash_files.items())
            check(f"nx-hash {algo}",
                  q.returncode == 0 and q.stdout == expected,
                  q.stdout[:200])
        q = run_app(hash_exe, [], inp="hello\nworld\n")
        check("nx-hash stdin",
              q.stdout == hashlib.sha256(
                  b"hello\nworld\n").hexdigest() + "  -\n",
              q.stdout)
        sums = tmp / "sums.txt"
        q = run_app(hash_exe, [str(p) for p in hash_files])
        sums.write_text(q.stdout)
        q = run_app(hash_exe, ["-c", str(sums)])
        check("nx-hash -c ok",
              q.returncode == 0
              and q.stdout.count(": OK") == len(hash_files),
              q.stdout)
        bad_sums = tmp / "bad-sums.txt"
        lines = sums.read_text().splitlines()
        lines[1] = "0" * 64 + lines[1][64:]
        lines.append("garbage line")
        lines.append("a" * 64 + "  " + str(tmp / "missing"))
        bad_sums.write_text("\n".join(lines) + "\n")
        q = run_app(hash_exe, ["-c", str(bad_sums)])
        check("nx-hash -c failures",
              q.returncode == 1
              and ": FAILED\n" in q.stdout
              and "FAILED open or read" in q.stdout,
              q.stdout)
        q = run_app(hash_exe, ["--sha999", str(tmp / "abc.txt")])
        check("nx-hash bad option exit2",
              q.returncode == 2, str(q.returncode))
        q = run_app(hash_exe, [str(tmp / "missing")])
        check("nx-hash missing exit2",
              q.returncode == 2, str(q.returncode))

        # ---- labelled single-run benchmarks ----
        bench_tree = tmp / "bench-tree"
        bench_tree.mkdir()
        for idx in range(200):
            (bench_tree / f"f{idx:03d}.txt").write_text(
                "alpha beta gamma\n" * 50
                + ("needle here\n" if idx % 10 == 0 else ""))
        start = time.perf_counter()
        q = run_app(grep_exe, ["-c", "needle", str(bench_tree)])
        nx_grep_s = time.perf_counter() - start
        start = time.perf_counter()
        g = subprocess.run(["grep", "-r", "-c", "needle",
                            str(bench_tree)],
                           capture_output=True, text=True)
        gnu_s = time.perf_counter() - start
        nx_total = sum(int(line.rsplit(":", 1)[1])
                       for line in q.stdout.splitlines())
        gnu_total = sum(int(line.rsplit(":", 1)[1])
                        for line in g.stdout.splitlines())
        check("bench grep totals agree",
              nx_total == gnu_total == 20,
              f"{nx_total} vs {gnu_total}")
        print(f"bench (single run, shared host): nx-grep "
              f"{nx_grep_s:.3f}s vs GNU grep {gnu_s:.3f}s "
              f"on 200 files")
        big = tmp / "bench.bin"
        big.write_bytes(rng.randbytes(8 * 1024 * 1024))
        start = time.perf_counter()
        q = run_app(hash_exe, [str(big)])
        nx_hash_s = time.perf_counter() - start
        start = time.perf_counter()
        g = subprocess.run(["sha256sum", str(big)],
                           capture_output=True, text=True)
        gnu_s = time.perf_counter() - start
        check("bench hash agree", q.stdout == g.stdout,
              q.stdout)
        print(f"bench (single run, shared host): nx-hash "
              f"{nx_hash_s:.3f}s vs sha256sum {gnu_s:.3f}s "
              f"on 8 MiB")

        # ---- hello size ----
        hello = tmp / "hello"
        r = build_source('print("hello");\n',
                         ".item13c-hello.nx", hello)
        check("hello build", r.returncode == 0,
              r.stdout + r.stderr)
        if r.returncode == 0:
            size = hello.stat().st_size
            print(f"hello {size} bytes")
            check("hello 6120", size == 6120, str(size))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"item13c_mcp: {checks} checks, "
          f"{len(failures)} failures")
    if failures:
        for failure in failures:
            print("FAIL", failure)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
