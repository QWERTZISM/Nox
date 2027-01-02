#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Docs stage gate (0.70): every ```Nox example in docs/ is extracted,
compiled with the real driver and run (check-only blocks labelled with
`// docs:check-only` are only checked). Expected stdout comes from the
following ```output block when present. Internal markdown links must
resolve; generated reference must cover every std module; search index
must be non-trivial. Numbers on the docs index are cross-checked.
"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
DRIVER = ROOT / "nxc-self"
checks = 0


def check(cond, why=""):
    global checks
    assert cond, why
    checks += 1


# Structure
for rel in ["index.md", "reference/index.md", "handbook/index.md",
            "developer/index.md", "reference/search-index.json",
            "developer/ownership-visualizer.html",
            "developer/cfg-explorer.html", "developer/pipeline.html"]:
    check((DOCS / rel).is_file(), f"missing docs/{rel}")
handbook = sorted((DOCS / "handbook").glob("[0-9]*.md"))
check(len(handbook) >= 16, f"handbook chapters {len(handbook)}")
for page in handbook:
    text = page.read_text()
    for needle in ["## The problem", "## Why this feature exists",
                   "## What breaks without it", "## Exercise",
                   "## Common mistake"]:
        check(needle in text, f"{page.name} missing {needle}")
history = sorted((DOCS / "developer").glob("history-*.md"))
check(len(history) >= 20, f"developer history pages {len(history)}")

# Generated reference covers every std module
modules = []
for base in ["std", "std/nx", "std/web", "std/nui"]:
    modules += sorted((ROOT / base).glob("*.nx"))
for mod in modules:
    rel = mod.relative_to(ROOT).as_posix()
    page = DOCS / "reference" / ("api-" + rel.replace("/", "-").replace(".nx", "") + ".md")
    check(page.is_file(), f"reference missing {rel}")
index_doc = json.loads(
    (DOCS / "reference/search-index.json").read_text())
check(index_doc.get("schema") == "nix-search-index/1",
      "search index schema")
index = index_doc["entries"]
check(len(index) > 1000, f"search index entries {len(index)}")
bad_index = [e for e in index
             if e["level"] not in ("supported", "optional",
                                   "experimental", "internal")
             or e["visibility"] not in ("public", "private",
                                        "protected")
             or not e["signature"]
             or not (DOCS / "reference" / e["page"]).is_file()]
check(not bad_index, f"search index bad entries {bad_index[:3]}")

# Internal links resolve
for page in DOCS.rglob("*.md"):
    for target in re.findall(r"\]\(([^)#]+)\)", page.read_text()):
        if "://" in target:
            continue
        check((page.parent / target).exists(),
              f"{page.relative_to(ROOT)} links missing {target}")

# Honest-numbers cross-check on docs index
idx = (DOCS / "index.md").read_text()
for needle in ["0.122.3", "not stable/1.0", "not Rust-class"]:
    check(needle in idx, f"docs index missing {needle}")

# Extract and run examples
block_re = re.compile(r"```Nox\n(.*?)```(?:\s*```output\n(.*?)```)?", re.S)
examples = []
for page in sorted(DOCS.rglob("*.md")):
    for m in block_re.finditer(page.read_text()):
        examples.append((page, m.group(1), m.group(2)))
check(len(examples) >= 40, f"docs examples {len(examples)}")

with tempfile.TemporaryDirectory(dir=ROOT) as td:
    tmp = Path(td)
    (tmp / "std").symlink_to(ROOT / "std", target_is_directory=True)
    for i, (page, code, expected) in enumerate(examples):
        src = tmp / f"ex{i}.nx"
        src.write_text(code)
        check_only = "// docs:check-only" in code
        if check_only:
            r = subprocess.run([str(DRIVER), "check", str(src)],
                               capture_output=True, text=True, timeout=120,
                               cwd=ROOT)
            check(r.returncode == 0,
                  f"{page.name} ex{i} check failed: {r.stdout}{r.stderr}")
            continue
        exe = tmp / f"ex{i}"
        r = subprocess.run([str(DRIVER), "build", str(src), "-O2",
                            "-o", str(exe)],
                           capture_output=True, text=True, timeout=120,
                           cwd=ROOT)
        check(r.returncode == 0,
              f"{page.name} ex{i} build failed: {r.stdout}{r.stderr}\n{code}")
        q = subprocess.run([str(exe)], capture_output=True, text=True,
                           timeout=60, cwd=tmp)
        check(q.returncode == 0, f"{page.name} ex{i} run rc={q.returncode}")
        if expected is not None and not expected.startswith("("):
            check(q.stdout.rstrip("\n") == expected.rstrip("\n"),
                  f"{page.name} ex{i} output {q.stdout!r} != {expected!r}")

    # Website + tutorial claims are gated too (0.100): badge must
    # match the driver version, honest limits must stay on the
    # page, and every tutorial lesson solution must compile, run
    # and produce exactly the output the page promises.
    site = (ROOT / "website/index.html").read_text()
    ver = subprocess.run([str(DRIVER), "--version"], capture_output=True,
                         text=True, timeout=60, cwd=ROOT).stdout
    m = re.search(r"Nox driver (\d+\.\d+\.\d+)", ver)
    check(m is not None, f"driver version unparsable: {ver!r}")
    check(f'<span class="badge">{m.group(1)}</span>' in site,
          f"website badge stale vs driver {m.group(1)}")
    for needle in ["not stable/1.0", "Go parity queue",
                   "Python-client ceiling", "contended",
                   "RSS", "zero external users",
                   "Native Windows and macOS smoke tests", "Linux ARM tests use QEMU",
                   "no third-party module ecosystem"]:
        check(needle in site, f"website missing honest claim {needle!r}")
    tut = (ROOT / "website/tutorial.html").read_text()
    check(f'<span class="badge">{m.group(1)}</span>' in tut,
          "tutorial badge stale vs driver")
    lesson_re = re.compile(
        r'\[("(?:[^"\\]|\\.)*"),\s*("(?:[^"\\]|\\.)*"),'
        r'\s*("(?:[^"\\]|\\.)*"),\s*("(?:[^"\\]|\\.)*")\]')
    lessons = lesson_re.findall(tut)
    check(len(lessons) >= 8, f"tutorial lessons {len(lessons)}")
    for j, (_title, _task, code_js, out_js) in enumerate(lessons):
        code = json.loads(code_js) + "\n"
        expected = json.loads(out_js)
        src = tmp / f"tut{j}.nx"
        src.write_text(code)
        exe = tmp / f"tut{j}"
        r = subprocess.run([str(DRIVER), "build", str(src), "-O2",
                            "-o", str(exe)],
                           capture_output=True, text=True, timeout=120,
                           cwd=ROOT)
        check(r.returncode == 0,
              f"tutorial lesson {j} build failed: {r.stdout}{r.stderr}\n{code}")
        q = subprocess.run([str(exe)], capture_output=True, text=True,
                           timeout=60, cwd=tmp)
        check(q.returncode == 0, f"tutorial lesson {j} run rc={q.returncode}")
        check(q.stdout.rstrip("\n") == expected.rstrip("\n"),
              f"tutorial lesson {j} output {q.stdout!r} != {expected!r}")

print(f"docs_examples: {checks} PASS ({len(examples)} examples, "
      f"{len(handbook)} handbook chapters, {len(modules)} modules, "
      f"{len(index)} search entries)")
