#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Coverage report tool (0.97): merge a cover profile
written by std/coverage.nx (cover_write_profile) against
.nx sources and report line/branch coverage.

Nox has no compiler coverage instrumentation yet, so the
denominator comes from scanning sources here: executable
lines and branch arms are enumerated heuristically (the
rules below), and a point counts as covered when the
profile has a hit for that file:line (or file:line
#branch:arm). This is the `go tool cover -func` shape
with labelled limits: the scan is lexical, not semantic,
so multi-statement lines count once and declarations are
excluded by the rules in executable_lines().

Usage:
  nx cover PROFILE SOURCE... [--min-line PCT]
                             [--min-branch PCT]
                             [--format text|json]
Exit status is 1 when a --min threshold is not met.
"""
import json
import re
import sys
from pathlib import Path

PROFILE_RE = re.compile(
    r"^(?P<file>.+):(?P<line>\d+)\.\d+,\d+\.\d+ "
    r"\d+ (?P<count>\d+)(?: #branch:(?P<arm>\S+))?$")


def strip_noise(line):
    """Remove string literals and // comments for scanning."""
    out = []
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == '"':
            i += 1
            while i < len(line) and line[i] != '"':
                if line[i] == "\\":
                    i += 1
                i += 1
            i += 1
            out.append('""')
            continue
        if ch == "/" and i + 1 < len(line) and line[i + 1] == "/":
            break
        out.append(ch)
        i += 1
    return "".join(out)


DECL_RE = re.compile(
    r"^\s*(import|class|struct|enum|interface|closure|"
    r"extern|public let|private let|let [A-Za-z_][\w]*\s*[:=][^=]*$|"
    r"public (static |virtual |override |const )*function|"
    r"private (static |const )*function|"
    r"(static )?function|constructor|destructor)\b")


def executable_lines(text):
    """Return (line_numbers, branch_points) for one source.

    A line is executable when, after stripping strings and
    comments, it is non-empty, is not only braces, and is
    not a declaration line. Branch points are (line, arm):
    if -> then/else, while/for -> body/exit, match arm
    lines (containing =>) -> arm.
    """
    lines = []
    branches = []
    for number, raw in enumerate(text.splitlines(), 1):
        code = strip_noise(raw).strip()
        if not code:
            continue
        if set(code) <= set("{}();"):
            continue
        if DECL_RE.match(code):
            continue
        if re.match(r"^(public|private)?\s*(let|const)\b.*;\s*$",
                    code) and "=" not in code:
            continue
        lines.append(number)
        if re.search(r"\bif\b", code):
            branches.append((number, "then"))
            branches.append((number, "else"))
        if re.search(r"\b(while|for)\b", code):
            branches.append((number, "body"))
            branches.append((number, "exit"))
        if "=>" in code:
            branches.append((number, "arm"))
    return lines, branches


def parse_profile(text):
    """Return {(file, line, arm_or_None): count}."""
    points = {}
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("mode:"):
            continue
        match = PROFILE_RE.match(raw)
        if not match:
            continue
        key = (match.group("file"), int(match.group("line")),
               match.group("arm"))
        points[key] = points.get(key, 0) + int(
            match.group("count"))
    return points


def profile_lookup(points, source_path, line, arm):
    """Match a scanned source against profile file names by
    exact path, suffix, or basename (instrumented code
    registers whatever path string it was given)."""
    candidates = [source_path.as_posix(), source_path.name]
    total = 0
    for (file, point_line, point_arm), count in points.items():
        if point_line != line or point_arm != arm:
            continue
        if file in candidates or source_path.as_posix().endswith(
                "/" + file) or file.endswith(
                "/" + source_path.name):
            total += count
    return total


def report(profile_text, sources):
    points = parse_profile(profile_text)
    files = []
    total_line_hit = total_line = 0
    total_branch_hit = total_branch = 0
    for source in sources:
        text = source.read_text(errors="replace")
        lines, branches = executable_lines(text)
        uncovered_lines = [
            n for n in lines
            if profile_lookup(points, source, n, None) == 0]
        uncovered_branches = [
            (n, arm) for (n, arm) in branches
            if profile_lookup(points, source, n, arm) == 0]
        line_hit = len(lines) - len(uncovered_lines)
        branch_hit = len(branches) - len(uncovered_branches)
        files.append({
            "file": source.as_posix(),
            "lines_hit": line_hit,
            "lines_total": len(lines),
            "line_percent": (100.0 * line_hit / len(lines)
                             if lines else 100.0),
            "branches_hit": branch_hit,
            "branches_total": len(branches),
            "branch_percent": (100.0 * branch_hit / len(branches)
                               if branches else 100.0),
            "uncovered_lines": uncovered_lines,
            "uncovered_branches": [
                f"{n}:{arm}" for (n, arm) in uncovered_branches],
        })
        total_line_hit += line_hit
        total_line += len(lines)
        total_branch_hit += branch_hit
        total_branch += len(branches)
    return {
        "files": files,
        "lines_hit": total_line_hit,
        "lines_total": total_line,
        "line_percent": (100.0 * total_line_hit / total_line
                         if total_line else 100.0),
        "branches_hit": total_branch_hit,
        "branches_total": total_branch,
        "branch_percent": (100.0 * total_branch_hit / total_branch
                           if total_branch else 100.0),
    }


def main(argv):
    args = list(argv[1:])
    if args and args[0] == "cover":
        args = args[1:]
    min_line = None
    min_branch = None
    fmt = "text"
    positional = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--min-line" and i + 1 < len(args):
            min_line = float(args[i + 1])
            i += 2
        elif arg == "--min-branch" and i + 1 < len(args):
            min_branch = float(args[i + 1])
            i += 2
        elif arg == "--format" and i + 1 < len(args):
            fmt = args[i + 1]
            i += 2
        else:
            positional.append(arg)
            i += 1
    if len(positional) < 2:
        print("usage: nx cover PROFILE SOURCE... "
              "[--min-line PCT] [--min-branch PCT] "
              "[--format text|json]", file=sys.stderr)
        return 2
    profile = Path(positional[0])
    if not profile.is_file():
        print(f"nx cover: profile not found: {profile}",
              file=sys.stderr)
        return 2
    sources = []
    for item in positional[1:]:
        path = Path(item)
        if path.is_dir():
            sources.extend(sorted(path.rglob("*.nx")))
        elif path.is_file():
            sources.append(path)
        else:
            print(f"nx cover: source not found: {path}",
                  file=sys.stderr)
            return 2
    result = report(profile.read_text(errors="replace"), sources)
    if fmt == "json":
        print(json.dumps(result, indent=2))
    else:
        for entry in result["files"]:
            print(f"{entry['file']}: lines "
                  f"{entry['line_percent']:.1f}% "
                  f"({entry['lines_hit']}/{entry['lines_total']}) "
                  f"branches {entry['branch_percent']:.1f}% "
                  f"({entry['branches_hit']}/"
                  f"{entry['branches_total']})")
            for line in entry["uncovered_lines"]:
                print(f"uncovered {entry['file']}:{line}")
            for branch in entry["uncovered_branches"]:
                print(f"uncovered {entry['file']}:{branch} "
                      f"branch")
        print(f"total: lines {result['line_percent']:.1f}% "
              f"branches {result['branch_percent']:.1f}%")
    if min_line is not None and result["line_percent"] < min_line:
        print(f"nx cover: line coverage "
              f"{result['line_percent']:.1f}% below "
              f"{min_line:.1f}%", file=sys.stderr)
        return 1
    if (min_branch is not None
            and result["branch_percent"] < min_branch):
        print(f"nx cover: branch coverage "
              f"{result['branch_percent']:.1f}% below "
              f"{min_branch:.1f}%", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
