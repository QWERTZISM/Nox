#!/usr/bin/env python3
"""R6: machine-generated theorem/axiom inventory.

Parses theories/*.v for Theorem/Lemma/Example declarations,
then asks coqc itself (Print Assumptions for EVERY declaration,
not only headlines) whether each is closed. Writes INVENTORY.md
and inventory.json next to this tool's parent directory.
Exit 0 iff: no Admitted/Axiom/Parameter/Hypothesis in sources
and every declaration reports "Closed under the global context".
Exit 3 if coqc absent (proofs NOT checked, never a pass).
"""
import json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEORIES = os.path.join(ROOT, "theories")
ORDER = ["Core", "Soundness", "Correspondence",
         "TranslationValidation", "Concurrency", "RealIR",
         "F2", "Checker", "Cache", "Codegen", "Targets",
         "StdTools", "Expansion28", "Performance"]
DECL = re.compile(r"^(Theorem|Lemma|Example|Corollary|Proposition)\s+"
                  r"([A-Za-z0-9_']+)\s*:?(.*)$")
FORBIDDEN = re.compile(r"(^|[\s.])(Admitted|Axiom|Parameter|Hypothesis)([\s.]|$)")

def find_coqc():
    env = os.environ.get("NIX_COQC")
    if env and os.access(env, os.X_OK):
        return env
    for cand in ("coqc", os.path.expanduser(
            "~/workspace/toolchains/coq-8.18/coqc")):
        if os.access(cand, os.X_OK) or subprocess.run(
                ["which", cand], capture_output=True).returncode == 0:
            return cand
    return None

def parse():
    decls, forbidden = [], []
    files = [f for f in ORDER
             if os.path.exists(os.path.join(THEORIES, f + ".v"))]
    files += sorted(f[:-2] for f in os.listdir(THEORIES)
                    if f.endswith(".v") and f[:-2] not in files)
    for mod in files:
        path = os.path.join(THEORIES, mod + ".v")
        lines = open(path).read().splitlines()
        for i, line in enumerate(lines):
            if FORBIDDEN.match(line):
                forbidden.append(f"{mod}.v:{i+1}: {line.strip()}")
            m = DECL.match(line)
            if not m:
                continue
            kind, name, rest = m.groups()
            stmt = [rest.strip()]
            j = i + 1
            while j < len(lines) and not re.match(
                    r"^\s*(Proof\.|Qed\.|Defined\.)", lines[j]) \
                    and ":=" not in " ".join(stmt) \
                    and not " ".join(stmt).rstrip().endswith("."):
                stmt.append(lines[j].strip())
                j += 1
                if j - i > 12:
                    break
            summary = " ".join(s for s in stmt if s)
            summary = summary.split(":=")[0].strip()
            if len(summary) > 150:
                summary = summary[:147] + "..."
            decls.append({"kind": kind, "name": name, "module": mod,
                          "file": f"theories/{mod}.v", "line": i + 1,
                          "statement": summary})
    return decls, forbidden

def check_assumptions(coqc, decls):
    mods = sorted({d["module"] for d in decls},
                  key=lambda m: ORDER.index(m) if m in ORDER else 99)
    src = "".join(f"Require Import Nox.{m}.\n" for m in mods)
    src += "".join(f"Print Assumptions Nox.{d['module']}.{d['name']}.\n"
                   for d in decls)
    for m in mods:  # ensure .vo current before Require
        r = subprocess.run([coqc, "-Q", THEORIES, "Nox",
                            os.path.join(THEORIES, m + ".v")],
                           capture_output=True, text=True, timeout=1200)
        if r.returncode != 0:
            print(f"FAIL compiling {m}.v\n{r.stdout}{r.stderr}")
            sys.exit(1)
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "AssumptionsCheck.v")
        open(p, "w").write(src)
        r = subprocess.run([coqc, "-Q", THEORIES, "Nox", p],
                           capture_output=True, text=True, timeout=1200)
    out = r.stdout + r.stderr
    # Each Print Assumptions emits exactly one block: either the
    # closed line, or "Axioms:"/"Variables:" followed by entries.
    blocks = re.split(r"(?=Closed under the global context|"
                      r"Axioms:|Variables:)", out)
    blocks = [b.strip() for b in blocks
              if b.strip().startswith(("Closed under", "Axioms:",
                                       "Variables:"))]
    if r.returncode != 0 or len(blocks) != len(decls):
        print(f"FAIL: coqc rc={r.returncode}, assumption blocks "
              f"{len(blocks)} != declarations {len(decls)}")
        print(out[-3000:])
        sys.exit(1)
    for d, b in zip(decls, blocks):
        d["assumptions"] = ("closed" if b.startswith("Closed under")
                            else b.splitlines()[0] + " " +
                            " ".join(b.splitlines()[1:])[:200])
    return out

def main():
    decls, forbidden = parse()
    coqc = find_coqc()
    if not coqc:
        print("inventory: coqc not found -- assumptions NOT checked")
        sys.exit(3)
    ver = subprocess.run([coqc, "--version"], capture_output=True,
                         text=True).stdout.strip().splitlines()[0]
    check_assumptions(coqc, decls)
    counts = {}
    for d in decls:
        counts[d["kind"]] = counts.get(d["kind"], 0) + 1
    closed = sum(1 for d in decls if d["assumptions"] == "closed")
    lines = {}
    for mod in sorted({d["module"] for d in decls}):
        lines[mod] = len(open(os.path.join(
            THEORIES, mod + ".v")).read().splitlines())
    data = {"coq_version": ver, "counts": counts,
            "total": len(decls), "closed": closed,
            "forbidden_hits": forbidden, "file_lines": lines,
            "declarations": decls}
    with open(os.path.join(ROOT, "inventory.json"), "w") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    md = ["# Theorem/axiom inventory (R6, machine-generated)",
          "",
          "Generated by `tools/inventory.py`: declarations parsed",
          "from `theories/*.v`; assumptions status from coqc",
          "`Print Assumptions` run on EVERY declaration (not only",
          "headlines). Regenerate: `python3 tools/inventory.py`.",
          "",
          f"- Toolchain: {ver}",
          f"- Totals: {counts.get('Theorem',0)} theorems + "
          f"{counts.get('Lemma',0)} lemmas + "
          f"{counts.get('Example',0)} examples + "
          f"{counts.get('Corollary',0)} corollaries = {len(decls)}",
          f"- Assumptions closed: {closed}/{len(decls)}",
          f"- Admitted/Axiom/Parameter/Hypothesis hits: "
          f"{len(forbidden)}",
          "- File lines: " + ", ".join(
              f"{m}.v {lines[m]}" for m in ORDER if m in lines) +
          f" (total {sum(lines.values())})",
          ""]
    for mod in ORDER:
        ds = [d for d in decls if d["module"] == mod]
        if not ds:
            continue
        md += [f"## theories/{mod}.v ({len(ds)} declarations)", "",
               "| Kind | Name | Line | Assumptions | Statement |",
               "|---|---|---|---|---|"]
        for d in ds:
            stmt = d["statement"].replace("|", "\\|")
            md.append(f"| {d['kind']} | `{d['name']}` | {d['line']} "
                      f"| {d['assumptions']} | {stmt} |")
        md.append("")
    with open(os.path.join(ROOT, "INVENTORY.md"), "w") as f:
        f.write("\n".join(md))
    print(f"inventory: {len(decls)} declarations "
          f"({counts}), closed {closed}/{len(decls)}, "
          f"forbidden hits {len(forbidden)}")
    if forbidden or closed != len(decls):
        for h in forbidden:
            print("FORBIDDEN", h)
        sys.exit(1)

if __name__ == "__main__":
    main()
