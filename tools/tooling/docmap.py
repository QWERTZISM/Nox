#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Doc semantic map generator (4.25): symbols <-> doc sections
<-> S<n>.<m> semantics rules, with undocumented-symbol and
uncited/undefined-rule lists. Lexical, labelled: a mention is the
symbol name as a word in a section (proves written down, not
correct); undocumented = no doc comment and no mention. Missing/
empty inputs fail closed (exit 2). Defaults: LANGUAGE.md
STDLIB.md SEMANTICS.md TOOLING.md docs/handbook std/nx.
  docmap.py [--format json|md] [--out FILE]
            [--max-undocumented N] [paths...]  (exit 1 if over N)
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    from .lsp_analysis import _analyze
except ImportError:  # direct path execution
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tooling.lsp_analysis import _analyze

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATHS = ("LANGUAGE.md", "STDLIB.md", "SEMANTICS.md",
                 "TOOLING.md", "docs/handbook", "std/nx")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_RULE = re.compile(r"\bS\d+\.\d+\b")
_RULE_DEF = re.compile(r"\*\*(S\d+\.\d+)\*\*")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

class FailClosed(Exception):
    pass

def _expand(paths):
    if not paths:
        raise FailClosed("no input paths (empty map never passes)")
    md, nx = [], []
    for raw in paths:
        p = Path(raw)
        if not p.is_absolute():
            p = ROOT / raw if (ROOT / raw).exists() else p
        if not p.exists():
            raise FailClosed(f"input path does not exist: {raw}")
        files = sorted(q for q in p.rglob("*")
                       if q.is_file() and "__pycache__" not in q.parts) \
            if p.is_dir() else [p]
        for f in files:
            if f.suffix == ".md":
                md.append(f)
            elif f.suffix == ".nx":
                nx.append(f)
    if not md and not nx:
        raise FailClosed(f"no .md/.nx files under {paths}")
    return sorted(set(md)), sorted(set(nx))

def _rel(p):
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)

def _slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

def parse_doc(path):
    """Sections: heading, anchor, line, rule refs, words mentioned."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise FailClosed(f"cannot read {path}: {exc}") from exc
    sections, current = [], None
    in_fence = False
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else _HEADING.match(line)
        if m:
            current = dict(file=_rel(path), title=m.group(2),
                           anchor=_slug(m.group(2)),
                           level=len(m.group(1)), line=n,
                           rules=set(), words=set())
            sections.append(current)
        if current is None:  # preamble before first heading
            current = dict(file=_rel(path), title="(preamble)",
                           anchor="", level=0, line=1,
                           rules=set(), words=set())
            sections.append(current)
        current["rules"] |= set(_RULE.findall(line))
        current["words"] |= set(_WORD.findall(line))
    defined = set(_RULE_DEF.findall(text)) \
        if Path(path).name == "SEMANTICS.md" else set()
    return sections, defined

def parse_symbols(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise FailClosed(f"cannot read {path}: {exc}") from exc
    out = []
    for decl in _analyze(text)["decls"]:
        entries = [(decl, None)] + [(m, decl) for m in
                                     decl.get("members", [])]
        for entry, container in entries:
            tok = entry["name_tok"]
            out.append(dict(
                name=entry["name"], kind=entry["kind"],
                file=_rel(path), line=tok.line + 1,
                signature=entry.get("signature", ""),
                doc=entry.get("doc", ""),
                container=container["name"] if container else None,
                qualified=(f"{container['name']}.{entry['name']}"
                           if container else entry["name"])))
    return out

def build_map(paths=DEFAULT_PATHS):
    md_files, nx_files = _expand(list(paths))
    sections, defined_rules = [], set()
    for p in md_files:
        secs, defined = parse_doc(p)
        sections += secs
        defined_rules |= defined
    symbols = []
    for p in nx_files:
        symbols += parse_symbols(p)
    # name -> sections mentioning it (word match, lexical)
    mentions = {}
    for sec in sections:
        for word in sec["words"]:
            mentions.setdefault(word, []).append(
                f"{sec['file']}#{sec['anchor']}" if sec["anchor"]
                else sec["file"])
    for sym in symbols:
        sym["mentioned_in"] = sorted(set(
            mentions.get(sym["name"], [])))
        sym["documented"] = bool(sym["doc"] or sym["mentioned_in"])
    cited = {}
    for sec in sections:
        if Path(sec["file"]).name == "SEMANTICS.md":
            continue  # definition site is not a citation
        for rule in sec["rules"]:
            cited.setdefault(rule, []).append(
                f"{sec['file']}#{sec['anchor']}")
    key = lambda r: [int(x) for x in r[1:].split(".")]  # noqa: E731
    undocumented = sorted(s["qualified"] for s in symbols
                          if not s["documented"])
    return dict(
        schema=1,
        counts=dict(doc_files=len(md_files), code_files=len(nx_files),
                    sections=len(sections), symbols=len(symbols),
                    documented=len(symbols) - len(undocumented),
                    undocumented=len(undocumented),
                    rules_defined=len(defined_rules),
                    rules_cited_in_docs=len(
                        set(cited) & defined_rules)
                    if defined_rules else len(cited)),
        symbols=sorted(symbols, key=lambda s: (s["file"], s["line"])),
        sections=[dict(file=s["file"], title=s["title"],
                       anchor=s["anchor"], level=s["level"],
                       line=s["line"], rules=sorted(s["rules"], key=key))
                  for s in sections],
        rules=dict(
            defined=sorted(defined_rules, key=key),
            cited_in={r: sorted(set(cited[r]))
                      for r in sorted(cited, key=key)},
            defined_but_uncited_in_docs=sorted(
                defined_rules - set(cited), key=key),
            cited_but_undefined=sorted(
                set(cited) - defined_rules, key=key)
            if defined_rules else []),
        undocumented=undocumented,
        note="lexical: mention = symbol name as a word in a doc "
             "section; proves written down, not correct")

def render_markdown(docmap):
    c = docmap["counts"]
    out = ["# Doc semantic map", "",
           f"{c['symbols']} symbols in {c['code_files']} code files; "
           f"{c['sections']} sections in {c['doc_files']} doc files; "
           f"{c['documented']} documented, {c['undocumented']} "
           f"undocumented; {c['rules_defined']} semantics rules "
           f"defined, {c['rules_cited_in_docs']} cited in docs.",
           "", docmap["note"] + ".", "", "## Undocumented symbols", ""]
    out += [f"- `{name}`" for name in docmap["undocumented"]] or \
        ["_None._"]
    out += ["", "## Rules defined but uncited in docs", ""]
    out += [f"- {r}" for r in
            docmap["rules"]["defined_but_uncited_in_docs"]] or ["_None._"]
    out += ["", "## Symbols by file", ""]
    current = None
    for sym in docmap["symbols"]:
        if sym["file"] != current:
            current = sym["file"]
            out += [f"### `{current}`", ""]
        mark = "" if sym["documented"] else " **(undocumented)**"
        where = f" — {', '.join(sym['mentioned_in'][:3])}" \
            if sym["mentioned_in"] else ""
        out.append(f"- {sym['kind']} `{sym['qualified']}` "
                   f"(line {sym['line']}){mark}{where}")
    return "\n".join(out) + "\n"

def main(argv=None):
    ap = argparse.ArgumentParser(prog="docmap.py",
                                 description=__doc__)
    ap.add_argument("paths", nargs="*", default=list(DEFAULT_PATHS))
    ap.add_argument("--format", choices=("json", "md"), default="json")
    ap.add_argument("--out", help="write here instead of stdout")
    ap.add_argument("--max-undocumented", type=int, default=None,
                    help="exit 1 if undocumented symbols exceed N")
    args = ap.parse_args(argv)
    try:
        docmap = build_map(args.paths)
    except FailClosed as exc:
        print(f"docmap: FAIL-CLOSED: {exc}", file=sys.stderr)
        return 2
    text = render_markdown(docmap) if args.format == "md" else \
        json.dumps(docmap, indent=2, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text if text.endswith("\n")
                                  else text + "\n")
        print(json.dumps(docmap["counts"], sort_keys=True))
    else:
        try:
            print(text)
        except BrokenPipeError:
            pass
    if args.max_undocumented is not None and \
            docmap["counts"]["undocumented"] > args.max_undocumented:
        print(f"docmap: {docmap['counts']['undocumented']} "
              f"undocumented > {args.max_undocumented}",
              file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
