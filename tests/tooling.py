"""P2 item 3 tooling: fmt, lint, doc, LSP, debug info, integration.

Formatter proofs run over the whole examples+std+bootstrap corpus:
idempotent and token-stream preserving per file, plus IR equality
(formatted vs original) for every example the driver accepts.
Lint corpus findings must match the enumerated allowlist exactly.
The gdb session is an explicit SKIP when no debugger is available;
DWARF line-table evidence via readelf always runs.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import nix_tool as tool

checks = 0
skips = 0


def check(condition, why=""):
    global checks
    assert condition, why
    checks += 1


def run(*cmd, cwd=ROOT, ok=True, env=None):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          timeout=60, env=env)
    assert (proc.returncode == 0) == ok, (cmd, proc.returncode,
                                           proc.stdout, proc.stderr)
    return proc


NX = ROOT / "nx"
DRIVER = ROOT / "nxc-self"

# ------------------------------------------------------------ formatter
corpus = sorted(glob.glob(str(ROOT / "examples/*.nx")) +
                glob.glob(str(ROOT / "std/*.nx")) +
                glob.glob(str(ROOT / "bootstrap/*.nx")))
for name in corpus:
    text = Path(name).read_text()
    once = tool.format_text(text, name)
    twice = tool.format_text(once, name)
    # 0.98: contiguous imports are sorted (goimports shape), so
    # token preservation is a multiset comparison, not ordered.
    before = sorted(t[1] for t in tool.tokenize(text, name))
    after = sorted(t[1] for t in tool.tokenize(once, name))
    check(once == twice and before == after,
          f"fmt not idempotent/token-preserving: {name}")

with tempfile.TemporaryDirectory() as tmp:
    messy = Path(tmp) / "messy.nx"
    messy.write_text("function add(a:int,b:int):int{\nlet s=a+b;\n"
                     "return s;}\nprint(add(1,2)); // keep me\n")
    proc = run(NX, "fmt", messy)
    check("function add(a: int, b: int): int {" in proc.stdout
          and "// keep me" in proc.stdout, proc.stdout)
    run(NX, "fmt", "--check", messy, ok=False)
    checks += 1
    run(NX, "fmt", "--write", messy)
    checks += 1
    run(NX, "fmt", "--check", messy)
    checks += 1
    bad = Path(tmp) / "bad.nx"
    bad.write_text('function f():int {\n    return "unterminated;\n}\n')
    proc = run(NX, "fmt", bad, ok=False)
    check("bad.nx:2:" in proc.stderr and proc.stdout == "", proc.stderr)
    bad.write_text("function f():int {\n    return 1;\n")
    proc = run(NX, "fmt", bad, ok=False)
    check("unbalanced" in proc.stderr and proc.stdout == "", proc.stderr)

# --cpu opt-in target levels (0.86): both drivers accept named
# x86-64 levels, reject unknown levels and non-x86 targets.
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "cpu.nx"
    src.write_text("print(40+2);\n")
    for driver in (DRIVER, ROOT / "nixc"):
        exe = Path(tmp) / "cpu-bin"
        if exe.exists():
            exe.unlink()
        proc = run(driver, "build", src, "-O2", "--cpu", "x86-64-v2",
                   "-o", exe)
        check(proc.returncode == 0, proc.stdout + proc.stderr)
        if exe.exists():
            out = subprocess.run([str(exe)], capture_output=True,
                                 text=True, timeout=30)
            check(out.stdout == "42\n", out.stdout + out.stderr)
        proc = run(driver, "build", src, "-O2", "--cpu", "bogus",
                   "-o", Path(tmp) / "cpu-bad", ok=False)
        check("unsupported --cpu" in proc.stderr, proc.stderr)
        proc = run(driver, "obj", src, "-O2", "--target", "aarch64",
                   "--cpu", "x86-64-v3", "-o", Path(tmp) / "cpu-arm.o",
                   ok=False)
        check("unsupported --cpu" in proc.stderr, proc.stderr)

# IR equality: formatted examples compile to identical IR
ir_compared = 0
for name in sorted(glob.glob(str(ROOT / "examples/*.nx"))):
    original = subprocess.run([DRIVER, "ir", name], cwd=ROOT,
                              capture_output=True, text=True, timeout=60)
    if original.returncode != 0:
        continue
    formatted = Path(name).parent / ".fmt-tmp.nx"
    try:
        formatted.write_text(tool.format_text(Path(name).read_text(), name))
        again = subprocess.run([DRIVER, "ir", formatted], cwd=ROOT,
                               capture_output=True, text=True, timeout=60)
    finally:
        formatted.unlink(missing_ok=True)
    # String-constant symbols embed the source byte offset
    # (@str117), which legitimately moves when whitespace changes;
    # panic sites (0.80) embed the source file name and
    # statement line/col, which move for the same reason (the
    # formatted copy also has a different file name). Normalize
    # those, everything else must match.
    def norm(ir):
        ir = re.sub(r"@(str|store|fstr)[0-9]+", "@strN", ir)
        ir = re.sub(r"@nix\.panic\.str[0-9]+", "@nix.panic.strN", ir)
        ir = re.sub(r"(?m)^@nix\.panic\.strN = .*\n", "", ir)
        ir = re.sub(r"(?m)^(@nix\.panic\.site[0-9]+ = .*?)i64 [0-9]+, i64 [0-9]+",
                    r"\1i64 L, i64 C", ir)
        return ir
    check(again.returncode == 0 and norm(again.stdout) == norm(original.stdout),
          f"fmt changed IR: {name}")
    ir_compared += 1
check(ir_compared >= 50, f"only {ir_compared} IR comparisons")

# ----------------------------------------------------------------- lint
fixtures = [
    ("L001", "let unused_name = 1;\nprint(2);\n"),
    ("L003", "function f():int {\n    return 1;\n    print(2);\n}\nprint(f());\n"),
    ("L005", "let text_byt = 1;\nprint(text_byt);\n"),
    ("L006", "let s = \"abc\";\nlen(s);\nprint(s);\n"),
    ("L007", "// TODO: revisit\nprint(1);\n"),
    ("L008", "// pad\n" * 1201 + "print(1);\n"),
    ("L009", "function big():int {\n" + "    let x = 1;\n" * 121 +
     "    return x;\n}\nprint(big());\n"),
    ("L010", "let s = \"abc\";\nprint(text_byte(s, 0, 3));\n"),
    ("L011", "class Foo { public let v:int;\n"
     "    public constructor(v:int){self.v=v;} }\n"
     "unsafe impl Send for Foo;\nprint(1);\n"),
]
for code, text in fixtures:
    found = [f[2] for f in tool.lint_text(text)]
    check(code in found, f"{code} not reported for {text!r}: {found}")
check(tool.lint_text("let used = 1;\nprint(used);\n") == [],
      "clean source linted")
# corpus: exactly the enumerated intentional RAII bindings
# plus accepted linter findings (length caps and extern names)
allowlist = {
    # RAII/disposal pattern (intentional drop)
    ("examples/mini_counter.nx", "old"),
    ("examples/mini_fd.nx", "transferred"),
    ("examples/mini_interrupt.nx", "previous"),
    ("examples/mini_raii.nx", "last"),
    ("std/scoped.nx", "dropped"),
    ("std/stream.nx", "old"),
    ("std/string_map.nx", "off_gone"),
    ("std/string_map.nx", "len_gone"),
    ("std/string_map.nx", "hash_gone"),
    ("std/unicode_collate.nx", "removed"),
    # L004: function length over 120-line cap — tracked debt
    ("bootstrap/frontend_bounds.nx", "adaptive_storage_op"),
    ("bootstrap/frontend_ownership.nx", "storage_op"),
    ("bootstrap/frontend_stmt.nx", "definition"),
    ("bootstrap/frontend_pattern.nx", "lower_switch"),
    ("bootstrap/frontend_pattern.nx", "match_value"),
    ("bootstrap/frontend_vector.nx", "vector_block_step"),
    ("std/cbor.nx", "encode_inner"),
    ("std/unicode_bidi.nx", "process_seq"),
    ("std/unicode_bidi.nx", "resolve"),
    ("std/unicode.nx", "uni_normalize"),
    # mmap extern declarations over 120-line cap — tracked debt
    ("std/mmap.nx", "nx2_mmap_open"),
    ("std/mmap.nx", "nx2_mmap_open_mode"),
    ("std/mmap.nx", "nx2_mmap_length"),
    ("std/mmap.nx", "nx2_mmap_byte"),
    ("std/mmap.nx", "nx2_mmap_copy"),
    ("std/mmap.nx", "nx2_mmap_find_byte"),
    ("std/mmap.nx", "nx2_mmap_write_byte"),
    ("std/mmap.nx", "nx2_mmap_write"),
    ("std/mmap.nx", "nx2_mmap_fill"),
    ("std/mmap.nx", "nx2_mmap_sync"),
    ("std/mmap.nx", "nx2_mmap_resize"),
    ("std/mmap.nx", "nx2_mmap_close"),
    # standardization re-baseline (item 27): L001 RAII/disposal
    # bindings + L009 >120-line functions in std modules added
    # after the allowlist was last updated — tracked debt,
    # enumerated in evidence/standardize-structure.md
    ("bootstrap/frontend_cinterop.nx", "asm_full"),
    ("bootstrap/frontend_cinterop.nx", "asm_vector"),
    ("std/ansi.nx", "dropped_bg"),
    ("std/ansi.nx", "dropped_fg"),
    ("std/ansi_width.nx", "ansi_is_combining"),
    ("std/ansi_width.nx", "ansi_is_wide"),
    ("std/cli.nx", "parse_core"),
    ("std/cli.nx", "removed"),
    ("std/cli_core.nx", "ok2"),
    ("std/cli_core.nx", "validate_spec"),
    ("std/cron.nx", "parse_element"),
    ("std/field_patch.nx", "a"),
    ("std/field_patch.nx", "b"),
    ("std/field_patch.nx", "c"),
    ("std/field_patch.nx", "d"),
    ("std/field_patch.nx", "e"),
    ("std/field_patch.nx", "g"),
    ("std/field_patch.nx", "removed"),
    ("std/grammar_peg.nx", "eval"),
    ("std/http_depth2.nx", "hdi_parse_message"),
    ("std/http_depth2_core.nx", "dropped"),
    ("std/http_depth2_state.nx", "hd_cookie_parse_set_cookie"),
    ("std/http_depth2_state.nx", "purged"),
    ("std/json_codec.nx", "check_value"),
    ("std/json_codec.nx", "used"),
    ("std/mcp.nx", "dropped"),
    ("std/msgpack.nx", "encode_inner"),
    ("std/msgpack.nx", "parse_inner"),
    ("std/option.nx", "dropped"),
    ("std/path.nx", "dropped"),
    ("std/proto_gen.nx", "encode_repeated_lines"),
    ("std/proto_gen_decode.nx", "decode_value_lines"),
    ("std/pty.nx", "disowned"),
    ("std/pty.nx", "sized_ok"),
    ("std/pty.nx", "spawn_env"),
    ("std/regex_unicode_parse.nx", "parse_group_inner"),
    ("std/simd_text.nx", "dropped"),
    ("std/slotmap.nx", "discarded"),
    ("std/task_scope.nx", "previous"),
    ("std/terminal.nx", "ok_value"),
    ("std/testing_property.nx", "locked"),
    ("std/testing_property.nx", "unlocked"),
    ("std/trie.nx", "a"),
    ("std/trie.nx", "c"),
    ("std/trie.nx", "old"),
    ("std/trie.nx", "root"),
    ("std/tui.nx", "c1"),
    ("std/tui.nx", "c2"),
    ("std/tui.nx", "c3"),
    ("std/tui.nx", "c4"),
    ("std/tui.nx", "dropped"),
    ("std/tui.nx", "dropped_widget"),
    ("std/tui.nx", "handle_input_event"),
    ("std/tui_text.nx", "dropped_word"),
    ("std/tui_widget.nx", "dropped"),
    ("std/typed_arena.nx", "discarded"),
    ("std/tz.nx", "tz_parse"),
    ("std/url.nx", "parse"),
    ("std/vt_emulator.nx", "dispatch_csi"),
    ("std/vt_emulator.nx", "dropped"),
    ("std/vt_emulator.nx", "ok_alt"),
    ("std/worklist.nx", "code"),
    ("std/worklist.nx", "dropped"),
    ("std/worklist.nx", "dropped_item"),
    ("std/worklist.nx", "dropped_prio"),
    ("std/worklist.nx", "dropped_seq"),
    ("std/worklist.nx", "fresh"),
    ("std/yaml_core.nx", "yl_resolve_plain"),
    ("std/yaml_parse.nx", "directive"),
    ("std/yaml_parse.nx", "parse_stream"),
    ("std/yaml_scalar.nx", "parse_block_scalar"),
    ("std/yaml_scalar.nx", "parse_quoted"),
    # L005: names one edit from reserved keyword
    ("bootstrap/frontend_vector.nx", "swapn"),
}
found = set()
for name in corpus:
    rel = str(Path(name).relative_to(ROOT))
    for line, col, code, severity, message in \
            tool.lint_text(Path(name).read_text(), name):
        m = re.search(r"'([A-Za-z_][A-Za-z0-9_]*)'", message)
        found.add((rel, m.group(1) if m else code))
check(found == allowlist, f"lint corpus findings {found} != {allowlist}")

# ------------------------------------------------------------------ doc
std_files = sorted(glob.glob(str(ROOT / "std/*.nx")))
markdown, total = tool.doc_markdown(std_files)
again, _ = tool.doc_markdown(std_files)
check(markdown == again, "doc output not deterministic")
recount = 0
for name in std_files:
    for line in Path(name).read_text().split("\n"):
        if tool.DECL_RE.match(line):
            recount += 1
# DECL_RE also matches indented methods; doc counts top-level only,
# so completeness is: every doc entry exists and count is sane.
check(total >= 100 and markdown.count("### ") == total,
      f"doc entries {total}")
check("function popcount32(x: unsigned int): unsigned int" in markdown,
      "doc signature missing")

# ------------------------------------------------------------- debug -g
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "dbg.nx"
    src.write_text("function add(a:int,b:int):int {\n"
                   "    let s=a+b;\n"
                   "    return s*2;\n"
                   "}\n"
                   "print(add(20,1));\n")
    plain = run(DRIVER, "ir", src)
    check("!dbg" not in plain.stdout and "DICompileUnit" not in plain.stdout,
          "default IR carries debug info")
    debug = run(DRIVER, "ir", src, "-g")
    check("!DISubprogram(name: \"add\"" in debug.stdout
          and "!DILocation(line: 2" in debug.stdout
          and "!DICompileUnit" in debug.stdout, debug.stdout[-800:])
    # 0.84 variable locations: params (arg:), locals, retainedNodes
    check('!DILocalVariable(name: "a", arg: 1' in debug.stdout
          and '!DILocalVariable(name: "b", arg: 2' in debug.stdout
          and '!DILocalVariable(name: "s"' in debug.stdout
          and "llvm.dbg.declare" in debug.stdout
          and "retainedNodes: !{" in debug.stdout, debug.stdout[-1200:])
    check("DILocalVariable" not in plain.stdout
          and "dbg.declare" not in plain.stdout,
          "default IR carries variable debug info")
    # struct composite type with member offsets; closure env/self
    src2 = Path(tmp) / "dbg2.nx"
    src2.write_text("struct Point { x:int; y:int; }\n"
                    "closure Adder(x:int):int;\n"
                    "function f(p:Point,a:int):int {\n"
                    "    let s=a+p.x;\n"
                    "    return s;\n"
                    "}\n"
                    "let base:int=40;\n"
                    "let add:Adder=closure [copy base:int] (x:int):int "
                    "{ return x+base; };\n"
                    "print(f(Point(1,2),40)+add(1));\n")
    debug2 = run(DRIVER, "ir", src2, "-g")
    check('DICompositeType(tag: DW_TAG_structure_type, name: "Point"'
          in debug2.stdout
          and 'DW_TAG_member, name: "x"' in debug2.stdout
          and 'DW_TAG_member, name: "y"' in debug2.stdout
          and "offset: 32" in debug2.stdout
          and '!DILocalVariable(name: "p", arg: 1' in debug2.stdout
          and '!DILocalVariable(name: "self", arg: 1' in debug2.stdout
          and '!DISubprogram(name: "closure"' in debug2.stdout,
          debug2.stdout[-1500:])
    exe = Path(tmp) / "dbg"
    run(DRIVER, "build", src, "-g", "-O0", "-o", exe)
    checks += 1
    proc = run(exe)
    check(proc.stdout.strip() == "42", proc.stdout)
    info = run("readelf", "--debug-dump=info", exe)
    check("DW_TAG_formal_parameter" in info.stdout
          and "DW_TAG_variable" in info.stdout
          and re.search(r"DW_AT_name\s+:.*: s\n", info.stdout),
          info.stdout[:2000])
    lines = run("readelf", "--debug-dump=decodedline", exe)
    check("dbg.nx" in lines.stdout
          and re.search(r"dbg\.nx\s+2\s", lines.stdout)
          and re.search(r"dbg\.nx\s+3\s", lines.stdout), lines.stdout)
    gdb = shutil.which("gdb") or os.environ.get("NIX_GDB")
    if gdb:
        env = dict(os.environ)
        proc = run(gdb, "-batch", "-ex", "set debuginfod enabled off",
                   "-ex", "break dbg.nx:2", "-ex", "run", "-ex", "bt",
                   "-ex", "print a", "-ex", "next", "-ex", "print s",
                   "-ex", "bt", exe, env=env)
        check("Breakpoint 1" in proc.stdout and "dbg.nx:2" in proc.stdout
              and "main" in proc.stdout and "dbg.nx:3" in proc.stdout
              and "$1 = 20" in proc.stdout and "$2 = 21" in proc.stdout,
              proc.stdout)
    else:
        skips += 1
        print("SKIP gdb session: no debugger available")

# ------------------------------------------------------------------ LSP
def lsp_session(messages, cwd):
    proc = subprocess.Popen([NX, "lsp"], cwd=cwd,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    payload = b""
    for msg in messages:
        if isinstance(msg, bytes):
            payload += msg
        else:
            body = json.dumps(msg).encode()
            payload += b"Content-Length: %d\r\n\r\n" % len(body) + body
    out, _ = proc.communicate(payload, timeout=60)
    responses = []
    while out:
        head, _, rest = out.partition(b"\r\n\r\n")
        length = int(re.search(rb"Content-Length: (\d+)", head).group(1))
        responses.append(json.loads(rest[:length]))
        out = rest[length:]
    return proc.returncode, responses


with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "main.nx"
    text = ("// Adds two numbers.\n"
            "function add(a:int,b:int):int {\n"
            "    return a+b;\n"
            "}\n"
            "print(add(1,2));\n")
    src.write_text(text)
    uri = src.as_uri()
    rc, responses = lsp_session([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "initialized", "params": {}},
        {"jsonrpc": "2.0", "method": "textDocument/didOpen",
         "params": {"textDocument": {"uri": uri, "text": text}}},
        {"jsonrpc": "2.0", "id": 2, "method": "textDocument/hover",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 7}}},
        {"jsonrpc": "2.0", "id": 3, "method": "textDocument/definition",
         "params": {"textDocument": {"uri": uri},
                    "position": {"line": 4, "character": 7}}},
        {"jsonrpc": "2.0", "id": 4, "method": "textDocument/documentSymbol",
         "params": {"textDocument": {"uri": uri}}},
        {"jsonrpc": "2.0", "id": 5, "method": "textDocument/formatting",
         "params": {"textDocument": {"uri": uri}, "options": {}}},
        b"Content-Length: 5\r\n\r\n{oops",
        {"jsonrpc": "2.0", "id": 6, "method": "shutdown"},
        {"jsonrpc": "2.0", "method": "exit"},
    ], cwd=tmp)
    by_id = {r.get("id"): r for r in responses if "id" in r}
    caps = by_id[1]["result"]["capabilities"]
    check(caps["hoverProvider"] and caps["documentFormattingProvider"],
          str(caps))
    diags = [r for r in responses
             if r.get("method") == "textDocument/publishDiagnostics"]
    check(diags and diags[0]["params"]["diagnostics"] == [], str(diags))
    check("function add" in by_id[2]["result"]["contents"]["value"],
          str(by_id[2]))
    check(by_id[3]["result"]["range"]["start"]["line"] == 1, str(by_id[3]))
    check([s["name"] for s in by_id[4]["result"]] == ["add"],
          str(by_id[4]))
    check("a: int" in by_id[5]["result"][0]["newText"], str(by_id[5]))
    check(any(r.get("error", {}).get("code") == -32700 for r in responses),
          "malformed JSON-RPC not handled")
    check(rc == 0, f"lsp exit code {rc}")
    # diagnostics from the real checker on broken code
    broken = "function f():int {\n    return missing_name;\n}\nprint(f());\n"
    rc, responses = lsp_session([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "textDocument/didOpen",
         "params": {"textDocument": {"uri": uri, "text": broken}}},
        {"jsonrpc": "2.0", "id": 2, "method": "shutdown"},
        {"jsonrpc": "2.0", "method": "exit"},
    ], cwd=tmp)
    diags = [r for r in responses
             if r.get("method") == "textDocument/publishDiagnostics"]
    check(diags and any(d["severity"] == 1
                        for d in diags[0]["params"]["diagnostics"]),
          str(diags))
    # exact range: the diagnostic spans the whole offending name
    named = [d for d in diags[0]["params"]["diagnostics"]
             if d["severity"] == 1]
    check(named and named[0]["range"]["start"] == {"line": 1,
                                                   "character": 11}
          and named[0]["range"]["end"]["character"]
          - named[0]["range"]["start"]["character"]
          == len("missing_name"), str(named))

    # LSP depth: incremental sync, completion, hover depth,
    # references/rename/highlight, semantic tokens, workspace
    # symbols, range formatting, signature help.
    other = Path(tmp) / "other.nx"
    other.write_text("function helper_unique(z:int):int {\n"
                     "    return z;\n}\n")
    deep = ("// Adds two numbers.\n"
            "struct Point { x:int; y:int;\n"
            "    const function lengthSquared():int { return self.x; }\n"
            "}\n"
            "enum Phase { Cold, Warm }\n"
            "function add(a:int,b:int):int {\n"
            "    let total:int = a+b;\n"
            "    return total;\n"
            "}\n"
            "let p = Point(3,4);\n"
            "print(add(p.x, 2));\n")
    src.write_text(deep)
    mood_line = 'let mood = "\U0001F600"; print(mood);'
    # UTF-16 code-unit column of "print" (the emoji counts as 2)
    print_col = len(mood_line[:mood_line.index("print")]
                    .encode("utf-16-le")) // 2
    mood_col = len(mood_line[:mood_line.rindex("mood")]
                   .encode("utf-16-le")) // 2

    def req(req_id, method, params):
        return {"jsonrpc": "2.0", "id": req_id, "method": method,
                "params": params}

    def td(position=None):
        params = {"textDocument": {"uri": uri}}
        if position:
            params["position"] = position
        return params

    rc, responses = lsp_session([
        req(1, "initialize",
            {"rootUri": Path(tmp).as_uri(),
             "workspaceFolders": [{"uri": Path(tmp).as_uri(),
                                   "name": "w"}]}),
        {"jsonrpc": "2.0", "method": "initialized", "params": {}},
        {"jsonrpc": "2.0", "method": "textDocument/didOpen",
         "params": {"textDocument": {"uri": uri, "version": 1,
                                     "text": deep}}},
        req(2, "textDocument/completion",
            td({"line": 10, "character": 12})),  # just after "p."
        req(3, "textDocument/completion",
            td({"line": 7, "character": 11})),
        req(4, "completionItem/resolve",
            {"label": "add", "kind": 3,
             "data": {"documentation": "Adds two numbers."}}),
        req(5, "textDocument/hover", td({"line": 7, "character": 12})),
        req(6, "textDocument/hover", td({"line": 6, "character": 21})),
        req(7, "textDocument/hover", td({"line": 5, "character": 2})),
        req(8, "textDocument/hover", td({"line": 10, "character": 12})),
        req(9, "textDocument/definition",
            td({"line": 10, "character": 7})),
        req(10, "textDocument/references",
            {**td({"line": 7, "character": 12}),
             "context": {"includeDeclaration": True}}),
        req(11, "textDocument/references",
            {**td({"line": 7, "character": 12}),
             "context": {"includeDeclaration": False}}),
        req(12, "textDocument/documentHighlight",
            td({"line": 7, "character": 12})),
        req(13, "textDocument/prepareRename",
            td({"line": 7, "character": 12})),
        req(14, "textDocument/rename",
            {**td({"line": 7, "character": 12}),
             "newName": "sum_total"}),
        req(15, "textDocument/rename",
            {**td({"line": 7, "character": 12}),
             "newName": "function"}),
        req(16, "textDocument/prepareRename",
            td({"line": 5, "character": 2})),
        req(17, "textDocument/documentSymbol", td()),
        req(18, "workspace/symbol", {"query": "helper_unique"}),
        req(19, "workspace/symbol", {"query": "lengthSquared"}),
        req(20, "textDocument/semanticTokens/full", td()),
        req(21, "textDocument/signatureHelp",
            td({"line": 10, "character": 15})),
        req(22, "textDocument/rangeFormatting",
            {**td(), "range": {"start": {"line": 5, "character": 0},
                               "end": {"line": 8, "character": 1}},
             "options": {"tabSize": 4, "insertSpaces": True}}),
        req(23, "bogus/method", {}),
        # incremental edits, applied in order: rename total twice,
        # insert a line whose emoji shifts UTF-16 columns, then a
        # ranged edit addressed in UTF-16 units after the emoji.
        {"jsonrpc": "2.0", "method": "textDocument/didChange",
         "params": {"textDocument": {"uri": uri, "version": 2},
                    "contentChanges": [
                        {"range": {"start": {"line": 6, "character": 8},
                                   "end": {"line": 6, "character": 13}},
                         "text": "grand_total"},
                        {"range": {"start": {"line": 7, "character": 11},
                                   "end": {"line": 7, "character": 16}},
                         "text": "grand_total"},
                        {"range": {"start": {"line": 9, "character": 0},
                                   "end": {"line": 9, "character": 0}},
                         "text": mood_line + "\n"},
                        {"range": {"start": {"line": 9,
                                             "character": print_col},
                                   "end": {"line": 9,
                                           "character": print_col + 11}},
                         "text": "print(mood)"},
                    ]}},
        req(24, "textDocument/hover", td({"line": 7, "character": 13})),
        req(25, "textDocument/completion",
            td({"line": 7, "character": 13})),
        req(26, "textDocument/hover",
            td({"line": 9, "character": mood_col + 1})),
        {"jsonrpc": "2.0", "method": "textDocument/didSave",
         "params": {"textDocument": {"uri": uri}}},
        req(27, "shutdown", {}),
        {"jsonrpc": "2.0", "method": "exit"},
    ], cwd=tmp)
    by_id = {r.get("id"): r for r in responses if "id" in r}
    caps = by_id[1]["result"]["capabilities"]
    check(caps["textDocumentSync"] == {
        "openClose": True, "change": 2,
        "save": {"includeText": False}}, str(caps))
    check(caps["completionProvider"]["triggerCharacters"] == ["."]
          and caps["renameProvider"]["prepareProvider"]
          and caps["workspaceSymbolProvider"]
          and caps["documentRangeFormattingProvider"]
          and caps["referencesProvider"]
          and caps["documentHighlightProvider"]
          and caps["signatureHelpProvider"]["triggerCharacters"]
          == ["(", ","], str(caps))
    legend = caps["semanticTokensProvider"]["legend"]["tokenTypes"]
    check(legend[:3] == ["keyword", "type", "function"]
          and "parameter" in legend and "property" in legend,
          str(legend))
    member_labels = [i["label"] for i in by_id[2]["result"]["items"]]
    check(member_labels == ["x", "y", "lengthSquared"],
          str(member_labels))
    labels = [i["label"] for i in by_id[3]["result"]["items"]]
    check(all(name in labels for name in
              ("a", "b", "total", "add", "Point", "function"))
          and any(label.startswith("function ") and "…" in label
                  for label in labels), str(labels))
    check(by_id[4]["result"]["documentation"]["value"]
          == "Adds two numbers.", str(by_id[4]))
    check("total: int" in by_id[5]["result"]["contents"]["value"],
          str(by_id[5]))
    check("a: int" in by_id[6]["result"]["contents"]["value"]
          and "parameter" in by_id[6]["result"]["contents"]["value"],
          str(by_id[6]))
    check("function" in by_id[7]["result"]["contents"]["value"]
          and "Declares a function"
          in by_id[7]["result"]["contents"]["value"], str(by_id[7]))
    check("x:int" in by_id[8]["result"]["contents"]["value"]
          and "Point" in by_id[8]["result"]["contents"]["value"],
          str(by_id[8]))
    defn = by_id[9]["result"]["range"]
    check(defn == {"start": {"line": 5, "character": 9},
                   "end": {"line": 5, "character": 12}}, str(defn))
    check(len(by_id[10]["result"]) == 2
          and len(by_id[11]["result"]) == 1,
          f"{by_id[10]} {by_id[11]}")
    check([h["kind"] for h in by_id[12]["result"]] == [3, 2],
          str(by_id[12]))
    check(by_id[13]["result"]["placeholder"] == "total"
          and by_id[13]["result"]["range"]["end"]["character"] == 16,
          str(by_id[13]))
    edits = by_id[14]["result"]["changes"][uri]
    check(len(edits) == 2
          and all(e["newText"] == "sum_total" for e in edits),
          str(edits))
    check(by_id[15]["error"]["code"] == -32602, str(by_id[15]))
    check(by_id[16]["error"]["code"] == -32602, str(by_id[16]))
    symbols = {s["name"]: s for s in by_id[17]["result"]}
    check([c["name"] for c in symbols["Point"]["children"]]
          == ["x", "y", "lengthSquared"], str(symbols["Point"]))
    check([c["name"] for c in symbols["Phase"]["children"]]
          == ["Cold", "Warm"], str(symbols["Phase"]))
    check(symbols["add"]["selectionRange"] == defn
          and symbols["add"]["range"]["end"]["line"] == 8,
          str(symbols["add"]))
    found = by_id[18]["result"]
    check(len(found) == 1 and found[0]["name"] == "helper_unique"
          and found[0]["location"]["uri"] == other.as_uri(),
          str(found))
    found = by_id[19]["result"]
    check(len(found) == 1 and found[0].get("containerName") == "Point",
          str(found))
    data = by_id[20]["result"]["data"]
    check(len(data) % 5 == 0 and len(data) >= 50, str(data[:20]))
    decoded, line, char = [], 0, 0
    for i in range(0, len(data), 5):
        d_line, d_char, length, type_i, mods = data[i:i + 5]
        line += d_line
        char = char + d_char if d_line == 0 else d_char
        check(0 <= type_i < len(legend) and length > 0,
              f"semantic token {data[i:i + 5]}")
        decoded.append((line, char, length, legend[type_i], mods))
    check((0, 0, 20, "comment", 0) in decoded, str(decoded[:3]))
    check((5, 0, 8, "keyword", 0) in decoded, str(decoded))
    check((5, 9, 3, "function", 1) in decoded, str(decoded))
    check(any(t[3] == "parameter" for t in decoded)
          and any(t[3] == "property" for t in decoded)
          and any(t[3] == "number" for t in decoded)
          and any(t[3] == "enumMember" for t in decoded),
          str(decoded))
    sig = by_id[21]["result"]
    check(sig["activeParameter"] == 1
          and [p["label"] for p in sig["signatures"][0]["parameters"]]
          == ["a:int", "b:int"], str(sig))
    ranged = by_id[22]["result"]
    check(len(ranged) == 1
          and ranged[0]["range"]["start"]["line"] == 5
          and "function add(a: int, b: int): int {"
          in ranged[0]["newText"]
          and "    let total: int = a + b;" in ranged[0]["newText"],
          str(ranged))
    check(by_id[23]["error"]["code"] == -32601, str(by_id[23]))
    diags = [r for r in responses
             if r.get("method") == "textDocument/publishDiagnostics"]
    check([d["params"].get("version") for d in diags] == [1, 2, 2]
          and all(d["params"]["diagnostics"] == [] for d in diags),
          str(diags))
    check("grand_total: int"
          in by_id[24]["result"]["contents"]["value"], str(by_id[24]))
    labels = [i["label"] for i in by_id[25]["result"]["items"]]
    check("grand_total" in labels and "total" not in labels,
          str(labels))
    check("mood" in by_id[26]["result"]["contents"]["value"],
          str(by_id[26]))
    check(rc == 0, f"lsp depth exit code {rc}")

# ---------------------------------------------------------- integration
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    (base / "math").mkdir()
    (base / "app").mkdir()
    (base / "math/nix.toml").write_text(
        '[package]\nname = "math"\nversion = "1.0.0"\nkind = "lib"\n')
    (base / "math/main.nx").write_text(
        "namespace numbers;\n"
        "// Doubles its argument.\n"
        "public function twice(x:int):int {\n"
        "    return x+x;\n"
        "}\n")
    (base / "app/nix.toml").write_text(
        '[package]\nname = "calculator"\nversion = "0.1.0"\nkind = "app"\n'
        '\n[dependencies]\nmath = { path = "../math", version = "^1.0.0" }\n')
    (base / "app/main.nx").write_text(
        'import "pkg:math" as m;\nprint(m::twice(21));\n')
    run(NX, "fmt", "--write", base / "app/main.nx", base / "math/main.nx")
    checks += 1
    run(NX, "fmt", "--check", base / "app/main.nx", base / "math/main.nx")
    checks += 1
    run(NX, "lint", base / "app/main.nx", base / "math/main.nx")
    checks += 1
    proc = run(NX, "doc", base / "math/main.nx")
    check("twice" in proc.stdout and "Doubles its argument" in proc.stdout,
          proc.stdout)
    run(NX, "lock", cwd=base / "app")
    checks += 1
    proc = run(NX, "run", "--debug", cwd=base / "app")
    check(proc.stdout.strip() == "42", proc.stdout + proc.stderr)
    uri = (base / "app/main.nx").as_uri()
    rc, responses = lsp_session([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "textDocument/didOpen",
         "params": {"textDocument": {
             "uri": uri,
             "text": (base / "app/main.nx").read_text()}}},
        {"jsonrpc": "2.0", "id": 2, "method": "shutdown"},
        {"jsonrpc": "2.0", "method": "exit"},
    ], cwd=base / "app")
    diags = [r for r in responses
             if r.get("method") == "textDocument/publishDiagnostics"]
    check(rc == 0 and diags
          and diags[0]["params"]["diagnostics"] == [], str(diags))

print(f"tooling: {checks} PASS, {skips} skipped "
      f"(fmt corpus {len(corpus)} files, IR compared {ir_compared})")
