#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""LSP protocol server (diagnostics from checker + lint)."""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .format import _space_between, format_text
from .lex import RESERVED, ToolError, tokenize
from .lint import lint_text
from .lsp_analysis import (
    _analyze, _base_type, _functions, _index_to_u16, _line_starts,
    _locals_in, _span_range, _tok_range, _toks, _u16_len,
    _u16_to_index, _uri_to_path, BUILTIN_TYPES, KEYWORD_DOCS,
    LSP_KEYWORDS, SEMANTIC_MODIFIERS, SEMANTIC_TYPES, _COMPLETION_KINDS,
    _MODIFIERS, _SNIPPETS, _SYMBOL_KINDS,
)


class LspServer:
    def __init__(self, driver, instream, outstream):
        self.driver = driver
        self.instream = instream
        self.outstream = outstream
        self.docs = {}        # uri -> {"text": str, "version": int|None}
        self.roots = []       # workspace root Paths from initialize
        self.shutdown = False
        self._cache = {}      # uri -> (text, analysis)

    def send(self, payload):
        body = json.dumps(payload).encode()
        self.outstream.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
        self.outstream.flush()

    def reply(self, req_id, result):
        self.send({"jsonrpc": "2.0", "id": req_id, "result": result})

    def reply_error(self, req_id, code, message):
        self.send({"jsonrpc": "2.0", "id": req_id,
                   "error": {"code": code, "message": message}})

    def notify(self, method, params):
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def text_of(self, uri):
        doc = self.docs.get(uri)
        return doc["text"] if doc else ""

    def analysis(self, uri):
        text = self.text_of(uri)
        cached = self._cache.get(uri)
        if cached and cached[0] == text:
            return cached[1]
        result = _analyze(text)
        self._cache[uri] = (text, result)
        return result

    # ------------------------------------------------------ diagnostics
    def _diag_range(self, text, row, col):
        """Exact range: span the token/word at 1-based row/col."""
        lines = text.split("\n")
        if row < 1 or row > len(lines):
            return {"start": {"line": max(row - 1, 0), "character": 0},
                    "end": {"line": max(row - 1, 0), "character": 1}}
        line = lines[row - 1]
        idx = max(0, min(col - 1, len(line)))
        start = end = idx
        if idx < len(line) and (line[idx].isalnum() or line[idx] == "_"):
            while start > 0 and (line[start - 1].isalnum()
                                 or line[start - 1] == "_"):
                start -= 1
            end = idx
            while end < len(line) and (line[end].isalnum()
                                       or line[end] == "_"):
                end += 1
        else:
            for tok in _toks(line):
                if tok.col <= idx < tok.col + len(tok.value) \
                        and tok.kind != "comment":
                    start, end = tok.col, tok.col + len(tok.value)
                    break
            if start == end:
                m = re.search(r"\b(TODO|FIXME)\b", line)
                if m:
                    start, end = m.start(), m.end()
                else:
                    end = min(idx + 1, len(line)) or idx + 1
        return {"start": {"line": row - 1,
                          "character": _index_to_u16(line, start)},
                "end": {"line": row - 1,
                        "character": _index_to_u16(line, end)}}

    def diagnostics(self, uri, text):
        path = _uri_to_path(uri)
        diags, seen = [], set()

        def add(row, col, severity, source, message, code=None):
            rng = self._diag_range(text, row, col)
            key = (rng["start"]["line"], rng["start"]["character"],
                   rng["end"]["character"], message)
            if key in seen:
                return
            seen.add(key)
            diag = {"range": rng, "severity": severity,
                    "source": source, "message": message}
            if code:
                diag["code"] = code
            diags.append(diag)

        try:
            tokenize(text, str(path))
        except ToolError as exc:
            add(exc.line, exc.col, 1, "nix-fmt", exc.message)
            return diags
        nx = Path(__file__).resolve().parent.parent.parent / "nx"
        cmd = cwd = None
        tmp = None
        try:
            saved = (nx.is_file() and (path.parent / "nix.toml").is_file()
                     and path.is_file() and path.read_text(encoding="utf-8") == text)
        except (OSError, UnicodeError):
            saved = False
        if saved or (self.driver and path.parent.is_dir()):
            try:
                cwd = str(path.parent)
                if saved:
                    cmd = [sys.executable, str(nx), "check"]
                else:
                    # Keep relative imports working. Never reuse a user path,
                    # and close the handle before launching on Windows.
                    with tempfile.NamedTemporaryFile(
                            mode="w", encoding="utf-8", dir=cwd,
                            prefix=".nix-lsp-", suffix=".nx", delete=False) as f:
                        tmp = Path(f.name)
                        f.write(text)
                    cmd = [str(self.driver), "check", tmp.name, "--diag-json"]
                proc = subprocess.run(cmd, cwd=cwd, capture_output=True,
                                      text=True, timeout=60)
                for line in (proc.stdout + proc.stderr).splitlines():
                    # nix-diag/1: char_col is the code-point
                    # column; byte col would misplace ranges
                    # after non-ASCII text. Diagnostics for
                    # other files are not misattributed here.
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        m = re.match(
                            r".*:(\d+):(\d+): (error|note): (.*)",
                            line)
                        if m:
                            add(int(m.group(1)),
                                int(m.group(2)),
                                1 if m.group(3) == "error" else 3,
                                "nxc-self", m.group(4))
                        continue
                    if not isinstance(obj, dict) or not {
                            "line", "col", "severity", "message"} <= obj.keys():
                        continue
                    if tmp is not None and Path(str(obj.get("file", ""))).name != tmp.name:
                        continue
                    add(obj["line"],
                        obj.get("char_col", obj["col"]),
                        1 if obj["severity"] == "error" else 3,
                        "nxc-self", obj["message"])
                if proc.returncode and not diags:
                    add(1, 1, 2, "nxc-self",
                        f"Check failed (exit {proc.returncode}). See compiler output.")
            except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
                add(1, 1, 2, "nxc-self", f"Check unavailable ({type(exc).__name__})")
            finally:
                if tmp is not None:
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
        for line, col, code, severity, message in lint_text(text, str(path)):
            add(line, col, 2 if severity == "warning" else 3,
                "nix-lint", message, code)
        return diags

    def publish(self, uri):
        doc = self.docs.get(uri)
        if doc is None:
            return
        params = {"uri": uri,
                  "diagnostics": self.diagnostics(uri, doc["text"])}
        if doc.get("version") is not None:
            params["version"] = doc["version"]
        self.notify("textDocument/publishDiagnostics", params)

    # --------------------------------------------------------- positions
    def offset_at(self, uri, position):
        text = self.text_of(uri)
        lines = text.split("\n")
        row = max(0, min(position.get("line", 0), len(lines) - 1))
        idx = _u16_to_index(lines[row], position.get("character", 0))
        return _line_starts(text)[row] + idx

    def word_span(self, uri, position):
        """(word, start_offset, end_offset) at an LSP position."""
        text = self.text_of(uri)
        lines = text.split("\n")
        row = position.get("line", 0)
        if row >= len(lines):
            return "", 0, 0
        line = lines[row]
        col = _u16_to_index(line, position.get("character", 0))
        start = col
        while start > 0 and (line[start - 1].isalnum()
                             or line[start - 1] == "_"):
            start -= 1
        end = col
        while end < len(line) and (line[end].isalnum() or line[end] == "_"):
            end += 1
        base = _line_starts(text)[row]
        return line[start:end], base + start, base + end

    def word_at(self, uri, position):
        return self.word_span(uri, position)[0]

    def enclosing(self, uri, offset):
        """(function_or_method, container_decl|None, locals) or Nones."""
        text, analysis = self.text_of(uri), self.analysis(uri)
        best = (None, None, [])
        best_span = None
        for func, container in _functions(analysis):
            body = func.get("body")
            if not body:
                continue
            code = analysis["code"]
            lo, hi = code[body[0]].offset, code[body[1]].end
            if lo <= offset <= hi and (best_span is None
                                       or hi - lo < best_span):
                best_span = hi - lo
                best = (func, container,
                        _locals_in(text, code, body, func["params"]))
        return best

    def find_decl(self, uri, word, offset, before_dot):
        """Resolve a name to (decl_or_local, container|None)."""
        analysis = self.analysis(uri)
        _func, _container, locals_ = self.enclosing(uri, offset)
        if not before_dot:
            for local in locals_:
                if local["name"] == word:
                    return local, None
            for decl in analysis["decls"]:
                if decl["name"] == word:
                    return decl, None
        for decl in analysis["decls"]:
            for member in decl.get("members", []):
                if member["name"] == word:
                    return member, decl
        if before_dot:
            for decl in analysis["decls"]:
                if decl["name"] == word:
                    return decl, None
        # local in some other function (hover on its declaration)
        text, code = self.text_of(uri), analysis["code"]
        for func, _c in _functions(analysis):
            for local in _locals_in(text, code, func.get("body"),
                                    func["params"]):
                if local["name"] == word:
                    return local, None
        return None, None

    def occurrences(self, uri, word):
        return [t for t in self.analysis(uri)["code"]
                if t.kind == "ident" and t.value == word]

    def declaration_offsets(self, uri, word):
        analysis = self.analysis(uri)
        offsets = set()
        for decl in analysis["decls"]:
            if decl["name"] == word:
                offsets.add(decl["name_tok"].offset)
            for member in decl.get("members", []):
                if member["name"] == word:
                    offsets.add(member["name_tok"].offset)
        text, code = self.text_of(uri), analysis["code"]
        for func, _c in _functions(analysis):
            for local in _locals_in(text, code, func.get("body"),
                                    func["params"]):
                if local["name"] == word:
                    offsets.add(local["name_tok"].offset)
        return offsets

    # ---------------------------------------------------------- handlers
    def handle(self, msg):
        method = msg.get("method", "")
        req_id = msg.get("id")
        params = msg.get("params") or {}
        try:
            return self._dispatch(method, req_id, params)
        except Exception as exc:  # keep the server alive on bad input
            if req_id is not None:
                self.reply_error(req_id, -32603, f"internal error: {exc}")
            return True

    def _dispatch(self, method, req_id, params):
        if method == "initialize":
            roots = []
            for folder in params.get("workspaceFolders") or []:
                if folder.get("uri"):
                    roots.append(_uri_to_path(folder["uri"]))
            if params.get("rootUri"):
                roots.append(_uri_to_path(params["rootUri"]))
            elif params.get("rootPath"):
                roots.append(Path(params["rootPath"]))
            self.roots = roots
            self.reply(req_id, {
                "capabilities": {
                    "positionEncoding": "utf-16",
                    "textDocumentSync": {
                        "openClose": True, "change": 2,
                        "save": {"includeText": False}},
                    "completionProvider": {
                        "triggerCharacters": ["."],
                        "resolveProvider": True},
                    "hoverProvider": True,
                    "definitionProvider": True,
                    "referencesProvider": True,
                    "documentHighlightProvider": True,
                    "documentSymbolProvider": True,
                    "workspaceSymbolProvider": True,
                    "documentFormattingProvider": True,
                    "documentRangeFormattingProvider": True,
                    "renameProvider": {"prepareProvider": True},
                    "signatureHelpProvider": {
                        "triggerCharacters": ["(", ","],
                        "retriggerCharacters": [","]},
                    "semanticTokensProvider": {
                        "legend": {"tokenTypes": SEMANTIC_TYPES,
                                   "tokenModifiers": SEMANTIC_MODIFIERS},
                        "full": True, "range": True},
                },
                "serverInfo": {"name": "nix-lsp", "version": "0.122.2"},
            })
        elif method in ("initialized", "workspace/didChangeConfiguration",
                        "workspace/didChangeWatchedFiles", "$/cancelRequest",
                        "$/setTrace"):
            pass
        elif method == "shutdown":
            self.shutdown = True
            self.reply(req_id, None)
        elif method == "exit":
            return False
        elif method == "textDocument/didOpen":
            doc = params.get("textDocument", {})
            uri = doc.get("uri", "")
            self.docs[uri] = {"text": doc.get("text", ""),
                              "version": doc.get("version")}
            self.publish(uri)
        elif method == "textDocument/didChange":
            doc = params.get("textDocument", {})
            uri = doc.get("uri", "")
            current = self.docs.get(uri, {"text": "", "version": None})
            text = current["text"]
            for change in params.get("contentChanges") or []:
                if "range" in change and change["range"]:
                    starts = _line_starts(text)
                    lines = text.split("\n")

                    def to_offset(pos):
                        row = max(0, min(pos.get("line", 0),
                                         len(lines) - 1))
                        return starts[row] + _u16_to_index(
                            lines[row], pos.get("character", 0))
                    lo = to_offset(change["range"]["start"])
                    hi = to_offset(change["range"]["end"])
                    text = text[:lo] + change.get("text", "") + text[hi:]
                else:
                    text = change.get("text", text)
            self.docs[uri] = {"text": text,
                              "version": doc.get("version",
                                                 current.get("version"))}
            self.publish(uri)
        elif method == "textDocument/didSave":
            uri = params.get("textDocument", {}).get("uri", "")
            if uri in self.docs and params.get("text") is not None:
                self.docs[uri]["text"] = params["text"]
            self.publish(uri)
        elif method == "textDocument/didClose":
            uri = params.get("textDocument", {}).get("uri", "")
            self.docs.pop(uri, None)
            self._cache.pop(uri, None)
            self.notify("textDocument/publishDiagnostics",
                        {"uri": uri, "diagnostics": []})
        elif method == "textDocument/hover":
            self._hover(req_id, params)
        elif method == "textDocument/definition":
            uri = params["textDocument"]["uri"]
            word, start, _end = self.word_span(uri, params.get("position", {}))
            text = self.text_of(uri)
            before_dot = text[:start].rstrip().endswith(".")
            decl, _c = self.find_decl(uri, word, start, before_dot) \
                if word else (None, None)
            if decl is None:
                self.reply(req_id, None)
            else:
                analysis = self.analysis(uri)
                self.reply(req_id, {
                    "uri": uri,
                    "range": _tok_range(text, analysis["starts"],
                                        decl["name_tok"])})
        elif method in ("textDocument/references",
                        "textDocument/documentHighlight"):
            uri = params["textDocument"]["uri"]
            word, _s, _e = self.word_span(uri, params.get("position", {}))
            text, analysis = self.text_of(uri), self.analysis(uri)
            occ = self.occurrences(uri, word) if word \
                and word not in LSP_KEYWORDS else []
            if method.endswith("references"):
                if not (params.get("context") or {}).get(
                        "includeDeclaration", True):
                    decl_off = self.declaration_offsets(uri, word)
                    occ = [t for t in occ if t.offset not in decl_off]
                self.reply(req_id, [
                    {"uri": uri,
                     "range": _tok_range(text, analysis["starts"], t)}
                    for t in occ])
            else:
                code = analysis["code"]
                index = {t.offset: i for i, t in enumerate(code)}
                highlights = []
                for tok in occ:
                    i = index.get(tok.offset, -1)
                    nxt = code[i + 1].value if 0 <= i + 1 < len(code) else ""
                    kind = 3 if nxt in ("=", "+=", "-=", "*=", "/=",
                                        "%=", ":") else 2
                    highlights.append({
                        "range": _tok_range(text, analysis["starts"], tok),
                        "kind": kind})
                self.reply(req_id, highlights)
        elif method in ("textDocument/prepareRename",
                        "textDocument/rename"):
            uri = params["textDocument"]["uri"]
            word, start, end = self.word_span(uri,
                                              params.get("position", {}))
            if not word or word in LSP_KEYWORDS \
                    or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", word):
                self.reply_error(req_id, -32602,
                                 f"cannot rename {word!r}")
                return True
            text, analysis = self.text_of(uri), self.analysis(uri)
            occurrences = self.occurrences(uri, word)
            # Lexical edits are safe to offer only for a known, unambiguous
            # declaration and an actual identifier under the cursor.
            if (not any(t.offset == start for t in occurrences)
                    or len(self.declaration_offsets(uri, word)) != 1):
                self.reply_error(req_id, -32602,
                                 f"unresolved or ambiguous name {word!r}")
                return True
            if method.endswith("prepareRename"):
                self.reply(req_id, {
                    "range": _span_range(text, analysis["starts"],
                                         start, end),
                    "placeholder": word})
            else:
                new_name = params.get("newName", "")
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", new_name) \
                        or new_name in LSP_KEYWORDS \
                        or new_name in RESERVED \
                        or (new_name != word and self.occurrences(uri, new_name)):
                    self.reply_error(req_id, -32602,
                                     f"invalid new name {new_name!r}")
                    return True
                edits = [{"range": _tok_range(text, analysis["starts"], t),
                          "newText": new_name}
                         for t in occurrences]
                self.reply(req_id, {"changes": {uri: edits}})
        elif method == "textDocument/completion":
            self._completion(req_id, params)
        elif method == "completionItem/resolve":
            item = dict(params)
            data = item.pop("data", None) or {}
            if data.get("documentation"):
                item["documentation"] = {"kind": "markdown",
                                         "value": data["documentation"]}
            self.reply(req_id, item)
        elif method == "textDocument/signatureHelp":
            self._signature_help(req_id, params)
        elif method == "textDocument/documentSymbol":
            uri = params["textDocument"]["uri"]
            self.reply(req_id, self._document_symbols(uri))
        elif method == "workspace/symbol":
            self.reply(req_id, self._workspace_symbols(
                params.get("query", "")))
        elif method in ("textDocument/semanticTokens/full",
                        "textDocument/semanticTokens/range"):
            uri = params["textDocument"]["uri"]
            rng = params.get("range") if method.endswith("range") else None
            self.reply(req_id, {"data": self._semantic_tokens(uri, rng)})
        elif method == "textDocument/formatting":
            uri = params["textDocument"]["uri"]
            text = self.text_of(uri)
            try:
                formatted = format_text(text, str(_uri_to_path(uri)))
            except ToolError:
                self.reply(req_id, [])
                return True
            lines = text.split("\n")
            self.reply(req_id, [{
                "range": {"start": {"line": 0, "character": 0},
                          "end": {"line": len(lines) - 1,
                                  "character": _u16_len(lines[-1])}},
                "newText": formatted}])
        elif method == "textDocument/rangeFormatting":
            self._range_formatting(req_id, params)
        elif req_id is not None:
            self.reply_error(req_id, -32601, f"method not found: {method}")
        return True

    # ------------------------------------------------------------- hover
    def _hover(self, req_id, params):
        uri = params["textDocument"]["uri"]
        word, start, end = self.word_span(uri, params.get("position", {}))
        text = self.text_of(uri)
        if not word:
            self.reply(req_id, None)
            return
        value = None
        before_dot = text[:start].rstrip().endswith(".")
        decl, container = (None, None) if word in KEYWORD_DOCS \
            and not before_dot else self.find_decl(uri, word, start,
                                                   before_dot)
        if decl is not None:
            if decl["kind"] in ("parameter", "let", "const"):
                label = decl["kind"]
                sig = decl.get("signature") or word
                if decl.get("type"):
                    sig = f"{word}: {decl['type']}"
                value = f"```Nox\n{sig}\n```\n\n{label}" + (
                    f" of type `{decl['type']}`" if decl.get("type")
                    else " (type not annotated/inferred)")
            else:
                value = f"```Nox\n{decl['signature']}\n```"
                if container is not None:
                    value += f"\n\n{decl['kind']} of " \
                             f"`{container['kind']} {container['name']}`"
                    if decl.get("type") and decl["kind"] == "field":
                        value += f", type `{decl['type']}`"
                if decl.get("doc"):
                    value += "\n\n" + decl["doc"]
        elif word in KEYWORD_DOCS:
            value = f"`{word}` — {KEYWORD_DOCS[word]}"
        if value is None:
            self.reply(req_id, None)
        else:
            analysis = self.analysis(uri)
            self.reply(req_id, {
                "contents": {"kind": "markdown", "value": value},
                "range": _span_range(text, analysis["starts"], start, end)})

    # -------------------------------------------------------- completion
    def _receiver_type(self, uri, offset):
        """Type name of the `a.b.c.` receiver ending at offset, or ''."""
        text = self.text_of(uri)
        m = re.search(r"([A-Za-z_][A-Za-z0-9_]*(?:\s*\.\s*"
                      r"[A-Za-z_][A-Za-z0-9_]*)*)\s*\.\s*$",
                      text[:offset])
        if not m:
            return None  # not a member completion
        chain = [part.strip() for part in m.group(1).split(".")]
        analysis = self.analysis(uri)
        by_name = {d["name"]: d for d in analysis["decls"]}
        _func, container, locals_ = self.enclosing(uri, offset)
        first = chain[0]
        if first == "self":
            type_name = container["name"] if container else ""
        elif first in by_name and by_name[first]["kind"] != "variable":
            type_name = first
        else:
            type_name = ""
            for local in locals_:
                if local["name"] == first:
                    type_name = _base_type(local.get("type", ""))
                    break
            if not type_name and first in by_name:
                type_name = _base_type(by_name[first].get("type", ""))
        for segment in chain[1:]:
            decl = by_name.get(type_name)
            type_name = ""
            if decl:
                for member in decl.get("members", []):
                    if member["name"] == segment:
                        type_name = _base_type(member.get("type", ""))
                        break
        return type_name

    def _completion(self, req_id, params):
        uri = params["textDocument"]["uri"]
        offset = self.offset_at(uri, params.get("position", {}))
        text, analysis = self.text_of(uri), self.analysis(uri)
        # strip the partial word being typed before looking for '.'
        head = text[:offset]
        partial = re.search(r"[A-Za-z_][A-Za-z0-9_]*$", head)
        probe = offset - (len(partial.group(0)) if partial else 0)
        receiver = self._receiver_type(uri, probe)
        items = []

        def add(label, kind, detail="", doc="", snippet=None):
            item = {"label": label, "kind": kind}
            if detail:
                item["detail"] = detail
            if doc:
                item["documentation"] = {"kind": "markdown", "value": doc}
                item["data"] = {"documentation": doc}
            if snippet is not None:
                item["insertText"] = snippet
                item["insertTextFormat"] = 2
            items.append(item)

        if receiver is not None:
            for decl in analysis["decls"]:
                if decl["name"] != receiver:
                    continue
                for member in decl.get("members", []):
                    snippet = None
                    if member["kind"] in ("method", "constructor"):
                        snippet = member["name"] + "($1)"
                    add(member["name"],
                        _COMPLETION_KINDS.get(member["kind"], 6),
                        member["signature"], member.get("doc", ""),
                        snippet)
            self.reply(req_id, {"isIncomplete": False, "items": items})
            return
        _func, _container, locals_ = self.enclosing(uri, offset)
        seen = set()
        for local in locals_:
            if local["name"] in seen:
                continue
            seen.add(local["name"])
            add(local["name"], 6,
                f"{local['kind']} {local['name']}"
                + (f": {local['type']}" if local.get("type") else ""))
        for decl in analysis["decls"]:
            snippet = decl["name"] + "($1)" \
                if decl["kind"] == "function" else None
            add(decl["name"], _COMPLETION_KINDS.get(decl["kind"], 6),
                decl["signature"], decl.get("doc", ""), snippet)
        for name in ("print", "len", "alloc", "slice", "panic",
                     "assert"):
            add(name, 3, "builtin", KEYWORD_DOCS.get(name, ""),
                name + "($1)")
        for keyword in sorted(LSP_KEYWORDS):
            add(keyword, 14, "keyword", KEYWORD_DOCS.get(keyword, ""))
        for label, body in _SNIPPETS:
            add(label + " …", 15, "snippet", "", body)
        self.reply(req_id, {"isIncomplete": False, "items": items})

    # ----------------------------------------------------- signature help
    def _signature_help(self, req_id, params):
        uri = params["textDocument"]["uri"]
        offset = self.offset_at(uri, params.get("position", {}))
        text, analysis = self.text_of(uri), self.analysis(uri)
        code = [t for t in analysis["code"] if t.offset < offset]
        depth, active, open_i = 0, 0, None
        for i in range(len(code) - 1, -1, -1):
            value = code[i].value
            if value in (")", "]", "}"):
                depth += 1
            elif value in ("(", "[", "{"):
                if depth == 0:
                    if value == "(":
                        open_i = i
                    break
                depth -= 1
            elif value == "," and depth == 0:
                active += 1
        if open_i is None or open_i == 0:
            self.reply(req_id, None)
            return
        name_tok = code[open_i - 1]
        if name_tok.kind != "ident":
            self.reply(req_id, None)
            return
        before_dot = open_i >= 2 and code[open_i - 2].value == "."
        decl, _c = self.find_decl(uri, name_tok.value, name_tok.offset,
                                  before_dot)
        if decl is None or "params" not in decl:
            self.reply(req_id, None)
            return
        params_list = decl.get("params") or []
        signature = {
            "label": decl["signature"],
            "parameters": [{"label": label}
                           for _n, _t, label, _tok in params_list],
        }
        if decl.get("doc"):
            signature["documentation"] = {"kind": "markdown",
                                          "value": decl["doc"]}
        self.reply(req_id, {
            "signatures": [signature], "activeSignature": 0,
            "activeParameter": min(active, len(params_list) - 1)
            if params_list else 0})

    # ------------------------------------------------------------ symbols
    def _symbol(self, text, analysis, decl):
        code = analysis["code"]
        start_tok = code[decl["start"]]
        end_tok = code[min(decl["end"], len(code) - 1)]
        symbol = {
            "name": decl["name"],
            "kind": _SYMBOL_KINDS.get(decl["kind"], 13),
            "detail": decl.get("signature", ""),
            "range": _span_range(text, analysis["starts"],
                                 start_tok.offset, end_tok.end),
            "selectionRange": _tok_range(text, analysis["starts"],
                                         decl["name_tok"]),
        }
        children = [self._symbol(text, analysis, m)
                    for m in decl.get("members", [])]
        if children:
            symbol["children"] = children
        return symbol

    def _document_symbols(self, uri):
        text, analysis = self.text_of(uri), self.analysis(uri)
        return [self._symbol(text, analysis, decl)
                for decl in analysis["decls"]]

    def _workspace_symbols(self, query):
        query = (query or "").lower()
        results, seen = [], set()

        def collect(uri, text):
            analysis = _analyze(text)
            for decl in analysis["decls"]:
                entries = [(decl, None)] + [
                    (m, decl) for m in decl.get("members", [])]
                for entry, container in entries:
                    if query and query not in entry["name"].lower():
                        continue
                    rng = _tok_range(text, analysis["starts"],
                                     entry["name_tok"])
                    key = (uri, entry["name"], rng["start"]["line"],
                           rng["start"]["character"])
                    if key in seen or len(results) >= 500:
                        continue
                    seen.add(key)
                    symbol = {"name": entry["name"],
                              "kind": _SYMBOL_KINDS.get(entry["kind"], 13),
                              "location": {"uri": uri, "range": rng}}
                    if container is not None:
                        symbol["containerName"] = container["name"]
                    results.append(symbol)

        for uri in list(self.docs):
            collect(uri, self.text_of(uri))
        skip = {".git", "__pycache__", "dist", "node_modules",
                "target", ".hg", ".svn"}
        scanned = 0
        for root in self.roots:
            if not root.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = sorted(d for d in dirnames
                                     if d not in skip
                                     and not d.startswith("."))
                for name in sorted(filenames):
                    if not name.endswith(".nx") or scanned >= 2000 \
                            or len(results) >= 500:
                        continue
                    path = Path(dirpath) / name
                    scanned += 1
                    try:
                        if path.stat().st_size > 1_000_000:
                            continue
                        collect(path.as_uri(), path.read_text(
                            errors="replace"))
                    except OSError:
                        continue
        return results

    # ----------------------------------------------------- semantic tokens
    def _semantic_tokens(self, uri, rng=None):
        text, analysis = self.text_of(uri), self.analysis(uri)
        code, toks = analysis["code"], analysis["toks"]
        type_names = set(BUILTIN_TYPES) | {
            d["name"] for d in analysis["decls"]
            if d["kind"] in ("struct", "class", "interface", "trait",
                             "enum")}
        enum_members = {m["name"] for d in analysis["decls"]
                        for m in d.get("members", [])
                        if m["kind"] == "enumMember"}
        decl_offsets = {}
        for decl in analysis["decls"]:
            decl_offsets[decl["name_tok"].offset] = decl["kind"]
            for member in decl.get("members", []):
                decl_offsets[member["name_tok"].offset] = member["kind"]
        param_scopes = []
        for func, _c in _functions(analysis):
            if func.get("body"):
                param_scopes.append((
                    code[func["body"][0]].offset,
                    code[func["body"][1]].end,
                    {name for name, _t, _l, _tok in func["params"]}))
        code_index = {t.offset: i for i, t in enumerate(code)}
        lines = text.split("\n")
        classified = []
        for tok in toks:
            kind = None
            modifiers = 0
            if tok.kind == "comment":
                kind = "comment"
            elif tok.kind in ("string", "char"):
                kind = "string"
            elif tok.kind == "number":
                kind = "number"
            elif tok.kind in ("op", "punct") and tok.value in (
                    "+", "-", "*", "/", "%", "=", "==", "!=", "<",
                    ">", "<=", ">=", "&&", "||", "!", "&", "|", "^",
                    "~", "<<", ">>", "+=", "-=", "*=", "/=", "%=",
                    "?", ":", "::", ".."):
                kind = "operator"
            elif tok.kind == "ident":
                i = code_index.get(tok.offset, -1)
                prev = code[i - 1].value if i > 0 else ""
                nxt = code[i + 1].value if 0 <= i + 1 < len(code) else ""
                if tok.offset in decl_offsets:
                    modifiers |= 1
                    decl_kind = decl_offsets[tok.offset]
                    kind = {"function": "function", "method": "function",
                            "constructor": "function",
                            "destructor": "function", "field": "property",
                            "enumMember": "enumMember",
                            "variable": "variable"}.get(decl_kind, "type")
                elif tok.value in LSP_KEYWORDS and tok.value not in (
                        "true", "false"):
                    kind = "keyword"
                elif tok.value in ("true", "false"):
                    kind = "keyword"
                elif prev in (".", "::"):
                    kind = "function" if nxt == "(" else "property"
                elif tok.value in type_names or prev == ":" \
                        or (tok.value[:1].isupper() and nxt in ("(", "<")):
                    kind = "type"
                elif any(lo <= tok.offset <= hi and tok.value in names
                         for lo, hi, names in param_scopes):
                    kind = "parameter"
                elif tok.value in enum_members:
                    kind = "enumMember"
                elif nxt == "(":
                    kind = "function"
                else:
                    kind = "variable"
            if kind is None:
                continue
            if rng and not (rng["start"]["line"] <= tok.line
                            <= rng["end"]["line"]):
                continue
            line_text = lines[tok.line] if tok.line < len(lines) else ""
            length = _u16_len(tok.value.split("\n", 1)[0])
            classified.append((tok.line,
                               _index_to_u16(line_text, tok.col),
                               length, SEMANTIC_TYPES.index(kind),
                               modifiers))
        classified.sort()
        data, prev_line, prev_char = [], 0, 0
        for line, char, length, type_i, modifiers in classified:
            delta_line = line - prev_line
            delta_char = char - prev_char if delta_line == 0 else char
            data.extend([delta_line, delta_char, length, type_i,
                         modifiers])
            prev_line, prev_char = line, char
        return data

    # --------------------------------------------------- range formatting
    def _range_formatting(self, req_id, params):
        uri = params["textDocument"]["uri"]
        text = self.text_of(uri)
        lines = text.split("\n")
        rng = params.get("range") or {}
        start_line = max(0, rng.get("start", {}).get("line", 0))
        end_line = min(len(lines) - 1, rng.get("end", {}).get("line", 0))
        if rng.get("end", {}).get("character", 0) == 0 \
                and end_line > start_line:
            end_line -= 1
        options = params.get("options") or {}
        tab_size = options.get("tabSize", 4)
        unit = " " * tab_size if options.get("insertSpaces", True) \
            else "\t"
        # brace depth before the range, from code tokens
        depth = 0
        for tok in self.analysis(uri)["code"]:
            if tok.line >= start_line:
                break
            if tok.value == "{":
                depth += 1
            elif tok.value == "}":
                depth = max(0, depth - 1)
        fragment = lines[start_line:end_line + 1]
        by_line = {}
        for tok in _toks("\n".join(fragment)):
            by_line.setdefault(tok.line, []).append(tok)
        out, paren_depth, blank_run = [], 0, 0
        for lineno in range(len(fragment)):
            toks = by_line.get(lineno, [])
            if not toks:
                blank_run += 1
                if out and blank_run == 1:
                    out.append("")
                continue
            blank_run = 0
            lead = 0
            for tok in toks:
                if tok.value == "}":
                    lead += 1
                else:
                    break
            indent = unit * max(depth - lead, 0)
            if paren_depth > 0 and toks[0].value not in (")", "]"):
                indent += unit
            parts = []
            simple = [(t.kind, t.value) for t in toks]
            for i, tok in enumerate(toks):
                if i and _space_between(
                        (toks[i - 1].kind, toks[i - 1].value),
                        (tok.kind, tok.value),
                        (toks[i - 2].kind, toks[i - 2].value)
                        if i >= 2 else None, simple, i):
                    parts.append(" ")
                parts.append(tok.value)
                if tok.value == "{":
                    depth += 1
                elif tok.value == "}":
                    depth = max(0, depth - 1)
                elif tok.value in ("(", "["):
                    paren_depth += 1
                elif tok.value in (")", "]"):
                    paren_depth -= 1
            out.append(indent + "".join(parts))
        while out and out[-1] == "":
            out.pop()
        self.reply(req_id, [{
            "range": {"start": {"line": start_line, "character": 0},
                      "end": {"line": end_line,
                              "character": _u16_len(lines[end_line])}},
            "newText": "\n".join(out)}])

    def serve(self):
        while True:
            headers = {}
            while True:
                line = self.instream.readline()
                if not line:
                    return 0 if self.shutdown else 1
                line = line.strip()
                if not line:
                    break
                if b":" in line:
                    key, value = line.split(b":", 1)
                    headers[key.strip().lower()] = value.strip()
            try:
                length = int(headers.get(b"content-length", b"0"))
            except ValueError:
                length = 0
            body = self.instream.read(length) if length > 0 else b""
            try:
                msg = json.loads(body.decode("utf-8", "replace"))
                if not isinstance(msg, dict):
                    raise ValueError("not an object")
            except ValueError:
                self.reply_error(None, -32700, "parse error")
                continue
            if not self.handle(msg):
                return 0 if self.shutdown else 1


