#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Resident checker over stdio JSON Lines (4.15/4.16), schema v1.
Request {"v":1,"id":<any>,"method":M,"params":{...}} -> response
{"v":1,"id":<echoed>,"ok":true,"result":{...}} or ok:false with
error {code,message}. Methods: ping, check {paths}|{path,text?},
hover/def {path,text?,line,col} (1-based), symbols, shutdown.
Stdio only, no socket, no file writes; the target is NEVER
executed -- check runs only `<driver> check <file> --diag-json`
(fixed argv, no shell) + lint; hover/def/symbols are lexical
(lsp_analysis, content-hash cached) and labelled. `text` is an
unsaved-buffer overlay for hover/def/symbols; check refuses a
buffer differing from disk (would need a temp file). Unknown
version/method, malformed JSON, missing files: error responses,
never a crash or silent empty result.
Run: python3 tools/tooling/checker_jsonl.py [--driver ./nxc-self]
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    from .lex import ToolError, tokenize
    from .lint import lint_text
    from .lsp_analysis import KEYWORD_DOCS, _analyze, _functions, _locals_in
except ImportError:  # direct path execution
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tooling.lex import ToolError, tokenize
    from tooling.lint import lint_text
    from tooling.lsp_analysis import (KEYWORD_DOCS, _analyze,
                                      _functions, _locals_in)

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = 1
METHODS = ("ping", "check", "hover", "def", "symbols", "shutdown")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
MAX_LINE = 4_000_000  # one request; bigger buffers: use files

class RequestError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message

class Checker:
    def __init__(self, driver=None, timeout=60):
        self.driver = Path(driver) if driver else ROOT / "nxc-self"
        self.timeout = timeout
        self._cache = {}

    def _text(self, params):
        """(path_str, text) from params path[/text]; fail closed."""
        path = params.get("path")
        if not isinstance(path, str) or not path:
            raise RequestError("bad_params", "params.path required")
        text = params.get("text")
        if text is not None:
            if not isinstance(text, str):
                raise RequestError("bad_params", "params.text must be str")
            return path, text
        p = Path(path)
        if not p.is_file():
            raise RequestError("no_file", f"file does not exist: {path}")
        try:
            return path, p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise RequestError("unreadable", f"cannot read {path}: {exc}")

    def _paths(self, params):
        paths = params.get("paths")
        if paths is None and params.get("path"):
            return [params]
        if not isinstance(paths, list) or not paths or \
                not all(isinstance(p, str) and p for p in paths):
            raise RequestError(
                "bad_params", "params.paths must be a non-empty list")
        return [{"path": p} for p in paths]

    def _analysis(self, path, text):
        key = (path, hashlib.sha256(text.encode()).hexdigest())
        if key not in self._cache:
            if len(self._cache) > 64:
                self._cache.clear()
            self._cache[key] = _analyze(text)
        return self._cache[key]

    def _driver_diags(self, path):
        """Driver `check --diag-json` only; never build/run target."""
        if not self.driver.is_file():
            raise RequestError(
                "no_driver",
                f"checker driver not found: {self.driver} "
                "(lexical hover/def/symbols still work)")
        try:
            proc = subprocess.run(
                [str(self.driver), "check", str(path), "--diag-json"],
                capture_output=True, text=True, timeout=self.timeout,
                cwd=ROOT)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RequestError("driver_failed",
                               f"driver cannot run: {exc}")
        diags = []
        for line in (proc.stdout + proc.stderr).splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                # Non-JSON driver output is reported, not dropped.
                diags.append(dict(file=str(path), line=1, col=1,
                                  severity="error", source="driver",
                                  message=f"unstructured driver "
                                          f"output: {line[:200]}"))
                continue
            diags.append(dict(
                file=str(obj.get("file", path)),
                line=int(obj.get("line", 1)), col=int(obj.get("col", 1)),
                severity=str(obj.get("severity", "error")),
                message=str(obj.get("message", "")), source="driver"))
        if proc.returncode not in (0, 1):
            diags.append(dict(file=str(path), line=1, col=1,
                              severity="error", source="driver",
                              message=f"driver exited {proc.returncode}"))
        return diags

    def check(self, params):
        files = []
        for item in self._paths(params):
            path, text = self._text(item)
            if item.get("text") is not None:
                p = Path(path)
                if not p.is_file() or p.read_text(
                        encoding="utf-8", errors="replace") != text:
                    raise RequestError(
                        "unsaved_buffer",
                        "check needs the buffer saved (this tool "
                        "writes no temp files); hover/def/symbols "
                        "accept overlays")
            diags = []
            try:
                tokenize(text, path)
            except ToolError as exc:
                diags.append(dict(file=path, line=exc.line, col=exc.col,
                                  severity="error", source="lex",
                                  message=exc.message))
                files.append(dict(path=path, ok=False,
                                  diagnostics=diags))
                continue
            diags += self._driver_diags(path)
            for line, col, code, severity, message in lint_text(
                    text, path):
                diags.append(dict(file=path, line=line, col=col,
                                  severity=severity, code=code,
                                  source="lint", message=message))
            diags.sort(key=lambda d: (d["line"], d["col"], d["source"]))
            files.append(dict(
                path=path, diagnostics=diags,
                ok=not any(d["severity"] == "error" for d in diags)))
        return dict(files=files, executes_target=False)

    def _word_at(self, text, params):
        line, col = params.get("line"), params.get("col")
        if not isinstance(line, int) or not isinstance(col, int) \
                or line < 1 or col < 1:
            raise RequestError("bad_params",
                               "params.line/col are 1-based ints")
        lines = text.split("\n")
        if line > len(lines):
            raise RequestError("bad_position",
                               f"line {line} past end ({len(lines)})")
        row = lines[line - 1]
        for m in _WORD.finditer(row):
            if m.start() < col <= m.end():
                return m.group(), line, m.start() + 1, m.end() + 1
        return None, line, col, col

    def _find_decl(self, path, text, word, line):
        """Lexical definition lookup: locals of the enclosing
        function, then top-level decls/members in this file.
        Cross-file/import resolution is NOT claimed."""
        analysis = self._analysis(path, text)
        for decl, container in _functions(analysis):
            body = decl.get("body")
            if body:
                code = analysis["code"]
                lo = code[body[0]].line + 1
                hi = code[min(body[1], len(code) - 1)].line + 1
                if lo <= line <= hi:
                    for local in _locals_in(text, code, body,
                                            decl.get("params", [])):
                        if local["name"] == word:
                            tok = local["name_tok"]
                            return dict(path=path, line=tok.line + 1,
                                        col=tok.col + 1,
                                        kind=local["kind"],
                                        signature=local.get(
                                            "signature", word),
                                        doc="", container=None)
        for decl in analysis["decls"]:
            entries = [(decl, None)] + [
                (m, decl) for m in decl.get("members", [])]
            for entry, container in entries:
                if entry["name"] == word:
                    tok = entry["name_tok"]
                    return dict(path=path, line=tok.line + 1,
                                col=tok.col + 1, kind=entry["kind"],
                                signature=entry.get("signature", word),
                                doc=entry.get("doc", ""),
                                container=container["name"]
                                if container else None)
        return None

    def hover(self, params):
        path, text = self._text(params)
        word, line, start, end = self._word_at(text, params)
        if not word:
            return dict(word=None, contents=None, range=None,
                        lexical=True)
        decl = None if word in KEYWORD_DOCS else self._find_decl(
            path, text, word, line)
        if decl:
            contents = f"```Nox\n{decl['signature']}\n```\n\n" \
                       f"{decl['kind']}" + (
                           f" of `{decl['container']}`"
                           if decl["container"] else "")
            if decl["doc"]:
                contents += "\n\n" + decl["doc"]
        elif word in KEYWORD_DOCS:
            contents = f"`{word}` — {KEYWORD_DOCS[word]}"
        else:
            contents = None  # unknown: say so, do not invent a type
        return dict(word=word, contents=contents, lexical=True,
                    range=dict(line=line, col=start, end_col=end))

    def definition(self, params):
        path, text = self._text(params)
        word, line, _s, _e = self._word_at(text, params)
        if not word:
            return dict(word=None, definition=None, lexical=True)
        return dict(word=word, lexical=True,
                    definition=self._find_decl(path, text, word, line))

    def symbols(self, params):
        files = []
        for item in self._paths(params):
            path, text = self._text(item)
            analysis = self._analysis(path, text)
            out = []
            for decl in analysis["decls"]:
                entries = [(decl, None)] + [
                    (m, decl) for m in decl.get("members", [])]
                for entry, container in entries:
                    tok = entry["name_tok"]
                    out.append(dict(
                        name=entry["name"], kind=entry["kind"],
                        line=tok.line + 1, col=tok.col + 1,
                        signature=entry.get("signature", ""),
                        doc=entry.get("doc", ""),
                        container=container["name"] if container
                        else None))
            files.append(dict(path=path, symbols=out))
        return dict(files=files, lexical=True)

    def handle(self, request):
        """One request dict -> (response dict, shutdown?)."""
        req_id = request.get("id") if isinstance(request, dict) else None
        try:
            if not isinstance(request, dict):
                raise RequestError("bad_request", "request must be object")
            if request.get("v") != SCHEMA:
                raise RequestError(
                    "bad_version",
                    f"schema v{request.get('v')!r} unsupported; "
                    f"this checker speaks v{SCHEMA}")
            method = request.get("method")
            params = request.get("params") or {}
            if not isinstance(params, dict):
                raise RequestError("bad_params", "params must be object")
            if method == "ping":
                result = dict(schema=SCHEMA, methods=list(METHODS),
                              driver=str(self.driver),
                              driver_present=self.driver.is_file(),
                              executes_target=False, transport="stdio")
            elif method == "check":
                result = self.check(params)
            elif method == "hover":
                result = self.hover(params)
            elif method == "def":
                result = self.definition(params)
            elif method == "symbols":
                result = self.symbols(params)
            elif method == "shutdown":
                return (dict(v=SCHEMA, id=req_id, ok=True,
                             result=dict(bye=True)), True)
            else:
                raise RequestError(
                    "bad_method",
                    f"unknown method {method!r}; known: {METHODS}")
            return dict(v=SCHEMA, id=req_id, ok=True,
                        result=result), False
        except RequestError as exc:
            return (dict(v=SCHEMA, id=req_id, ok=False,
                         error=dict(code=exc.code,
                                    message=exc.message)), False)

def serve(driver=None, instream=None, outstream=None):
    checker = Checker(driver)
    instream = instream or sys.stdin
    outstream = outstream or sys.stdout
    for raw in instream:
        if len(raw) > MAX_LINE:
            resp = dict(v=SCHEMA, id=None, ok=False, error=dict(
                code="too_large", message="request line too large"))
            shutdown = False
        elif not raw.strip():
            continue
        else:
            try:
                request = json.loads(raw)
            except json.JSONDecodeError as exc:
                resp = dict(v=SCHEMA, id=None, ok=False, error=dict(
                    code="bad_json", message=f"invalid JSON: {exc}"))
                shutdown = False
            else:
                resp, shutdown = checker.handle(request)
        outstream.write(json.dumps(resp) + "\n")
        outstream.flush()
        if shutdown:
            return 0
    return 0  # EOF: resident checker exits cleanly

def main(argv=None):
    ap = argparse.ArgumentParser(prog="checker_jsonl.py",
                                 description=__doc__)
    ap.add_argument("--driver", default=None,
                    help="checker driver (default ./nxc-self); "
                         "only `check --diag-json` is ever run")
    args = ap.parse_args(argv)
    return serve(args.driver)

if __name__ == "__main__":
    sys.exit(main())
