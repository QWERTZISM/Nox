#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Nox profiler tooling (0.110): `nx profile ...`.

Subcommands:
  run [--hz N] [--heap-rate N] [--out DIR] -- CMD...
      Run CMD with NIX_PROFILE=cpu,heap,block autostart (the
      program must link the std seam, i.e. import a tier-2 or
      std/profile module), then render flame.svg/flame.html
      from cpu.folded and print the top CPU functions.
  flame FOLDED [-o OUT.svg] [--html OUT.html] [--title T]
      Render a flamegraph from folded stacks (the format
      every *_folded profile dump emits).
  top FILE [--limit N]
      Top functions from a .folded file or a .pprof file
      (gzip pprof protobuf, decoded here; `go tool pprof`
      reads the same files when Go is present).

Folded format: "root;...;leaf value" per line, '#' comments.
See PROFILE.md for the full contract and limits.
"""
import gzip
import html
import os
import subprocess
import sys
from pathlib import Path


def parse_folded(text):
    stacks = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        stack, _, value = line.rpartition(" ")
        try:
            count = int(value)
        except ValueError:
            continue
        if stack and count > 0:
            stacks.append((stack.split(";"), count))
    return stacks


class Node:
    __slots__ = ("name", "total", "children")

    def __init__(self, name):
        self.name = name
        self.total = 0
        self.children = {}


def build_tree(stacks):
    root = Node("all")
    for frames, value in stacks:
        node = root
        node.total += value
        for frame in frames:
            node = node.children.setdefault(frame, Node(frame))
            node.total += value
    return root


def max_depth(node):
    if not node.children:
        return 0
    return 1 + max(max_depth(child)
                   for child in node.children.values())


def color(name):
    h = 5381
    for byte in name.encode():
        h = (h * 33 + byte) % (1 << 40)
    return f"rgb({205 + h % 50},{(h // 50) % 230}," \
           f"{(h // 11500) % 55})"


def flame_svg(stacks, title):
    root = build_tree(stacks)
    width, row = 1200, 16
    height = 40 + (max_depth(root) + 1) * row
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" '
        f'fill="#f5f5f5"/>',
        f'<text x="10" y="15" font-size="14" '
        f'font-family="Verdana">{html.escape(title)}</text>',
    ]

    def render(node, x, depth):
        if root.total <= 0:
            return
        w = node.total * width / root.total
        if w < 0.1:
            return
        y = 20 + depth * row
        pct = node.total * 100.0 / root.total
        parts.append(
            f"<g><title>{html.escape(node.name)} "
            f"{node.total} ({pct:.1f}%)</title>"
            f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" '
            f'height="15" fill="{color(node.name)}"/></g>')
        if w > 40:
            label = node.name[:int(w // 7)]
            parts.append(
                f'<text x="{x + 3:.1f}" y="{y + 12}" '
                f'font-size="11" font-family="Verdana" '
                f'fill="#000">{html.escape(label)}</text>')
        child_x = x
        for child in sorted(node.children.values(),
                            key=lambda c: -c.total):
            render(child, child_x, depth + 1)
            child_x += child.total * width / root.total

    render(root, 0.0, 0)
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def flame_html(stacks, title):
    root = build_tree(stacks)
    totals = {}

    def walk(node):
        for child in node.children.values():
            totals[child.name] = max(
                totals.get(child.name, 0), child.total)
            walk(child)

    walk(root)
    rows = []
    for name, value in sorted(totals.items(),
                              key=lambda kv: -kv[1])[:30]:
        pct = value * 100.0 / root.total if root.total else 0
        rows.append(f"<tr><td>{html.escape(name)}</td>"
                    f"<td>{value}</td><td>{pct:.1f}%</td></tr>")
    return ("<!DOCTYPE html>\n<html><head>"
            '<meta charset="utf-8">'
            f"<title>{html.escape(title)}</title></head>"
            f"<body><h1>{html.escape(title)}</h1>\n"
            + flame_svg(stacks, title)
            + "<table><tr><th>function</th><th>value</th>"
              "<th>percent</th></tr>"
            + "".join(rows)
            + "</table></body></html>\n")


def top_folded(stacks, limit):
    flat = {}
    cumulative = {}
    total = 0
    for frames, value in stacks:
        total += value
        flat[frames[-1]] = flat.get(frames[-1], 0) + value
        for frame in set(frames):
            cumulative[frame] = cumulative.get(frame, 0) + value
    lines = [f"total {total}"]
    for name, value in sorted(flat.items(),
                              key=lambda kv: -kv[1])[:limit]:
        pct = value * 100.0 / total if total else 0
        lines.append(f"{value:>12} {pct:6.2f}%  "
                     f"cum {cumulative[name]:>12}  {name}")
    return "\n".join(lines)


# Minimal pprof protobuf reader for `top` (field numbers from
# google/pprof profile.proto; see PROFILE.md).
def _varint(data, at):
    result = shift = 0
    while True:
        byte = data[at]
        at += 1
        result |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return result, at


def _fields(data):
    at = 0
    while at < len(data):
        tag, at = _varint(data, at)
        field, wire = tag >> 3, tag & 7
        if wire == 0:
            value, at = _varint(data, at)
            yield field, value
        elif wire == 2:
            size, at = _varint(data, at)
            yield field, data[at:at + size]
            at += size
        else:
            raise ValueError(f"bad wire type {wire}")


def parse_pprof(raw):
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    strings, functions, locations = [], {}, {}
    samples, sample_types = [], []
    for field, value in _fields(raw):
        if field == 1:
            pair = dict(_fields(value))
            sample_types.append((pair.get(1, 0), pair.get(2, 0)))
        elif field == 2:
            samples.append(value)
        elif field == 4:
            loc = dict()
            lines = []
            for f, v in _fields(value):
                if f == 4:
                    lines.append(dict(_fields(v)).get(1, 0))
                else:
                    loc[f] = v
            locations[loc.get(1, 0)] = lines
        elif field == 5:
            fn = dict(_fields(value))
            functions[fn.get(1, 0)] = fn.get(2, 0)
        elif field == 6:
            strings.append(value.decode(errors="replace"))
    stacks = []
    for sample in samples:
        location_ids, values = [], []
        for f, v in _fields(sample):
            if f == 1:
                at = 0
                while at < len(v):
                    ident, at = _varint(v, at)
                    location_ids.append(ident)
            elif f == 2:
                at = 0
                while at < len(v):
                    number, at = _varint(v, at)
                    if number >= (1 << 63):
                        number -= 1 << 64
                    values.append(number)
        frames = []
        for ident in reversed(location_ids):
            for fn_id in locations.get(ident, []):
                name_id = functions.get(fn_id, 0)
                frames.append(strings[name_id]
                              if name_id < len(strings) else "?")
        if frames and values:
            stacks.append((frames, values[0]))
    types = [(strings[t] if t < len(strings) else "?",
              strings[u] if u < len(strings) else "?")
             for t, u in sample_types]
    return stacks, types


def cmd_flame(args):
    title = "flamegraph"
    out = html_out = None
    source = None
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "-o":
            i += 1
            out = args[i]
        elif arg == "--html":
            i += 1
            html_out = args[i]
        elif arg == "--title":
            i += 1
            title = args[i]
        else:
            source = arg
        i += 1
    if not source:
        print("nx profile flame: missing folded file",
              file=sys.stderr)
        return 2
    stacks = parse_folded(Path(source).read_text())
    if not stacks:
        print(f"nx profile flame: no stacks in {source}",
              file=sys.stderr)
        return 1
    svg = flame_svg(stacks, title)
    if out:
        Path(out).write_text(svg)
        print(out)
    else:
        sys.stdout.write(svg)
    if html_out:
        Path(html_out).write_text(flame_html(stacks, title))
        print(html_out)
    return 0


def cmd_top(args):
    limit = 20
    source = None
    i = 0
    while i < len(args):
        if args[i] == "--limit":
            i += 1
            limit = int(args[i])
        else:
            source = args[i]
        i += 1
    if not source:
        print("nx profile top: missing file", file=sys.stderr)
        return 2
    path = Path(source)
    if path.suffix == ".pprof" or path.name.endswith(".pb.gz"):
        stacks, types = parse_pprof(path.read_bytes())
        print("sample types:", ", ".join(
            f"{t}/{u}" for t, u in types))
    else:
        stacks = parse_folded(path.read_text())
    if not stacks:
        print(f"nx profile top: no samples in {source}",
              file=sys.stderr)
        return 1
    print(top_folded(stacks, limit))
    return 0


def cmd_run(args):
    hz, rate, out_dir = "100", "1", "profile-out"
    i = 0
    while i < len(args) and args[i] != "--":
        if args[i] == "--hz":
            i += 1
            hz = args[i]
        elif args[i] == "--heap-rate":
            i += 1
            rate = args[i]
        elif args[i] == "--out":
            i += 1
            out_dir = args[i]
        else:
            print(f"nx profile run: unknown option {args[i]}",
                  file=sys.stderr)
            return 2
        i += 1
    command = args[i + 1:] if i < len(args) else []
    if not command:
        print("nx profile run: missing -- CMD", file=sys.stderr)
        return 2
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["NIX_PROFILE"] = "cpu,heap,block"
    env["NIX_PROFILE_DIR"] = str(out.resolve())
    env["NIX_PROFILE_HZ"] = hz
    env["NIX_PROFILE_HEAP_RATE"] = rate
    result = subprocess.run(command, env=env)
    folded = out / "cpu.folded"
    if folded.is_file():
        stacks = parse_folded(folded.read_text())
        if stacks:
            (out / "flame.svg").write_text(
                flame_svg(stacks, "cpu flamegraph"))
            (out / "flame.html").write_text(
                flame_html(stacks, "cpu flamegraph"))
            print(top_folded(stacks, 10))
    else:
        print("nx profile run: no cpu.folded produced; the "
              "program must link the std seam (import "
              "std/profile.nx or a tier-2 module)",
              file=sys.stderr)
    print(f"profiles in {out}/")
    return result.returncode


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0 if argv else 2
    action, args = argv[0], argv[1:]
    try:
        if action == "flame":
            return cmd_flame(args)
        if action == "top":
            return cmd_top(args)
        if action == "run":
            return cmd_run(args)
    except (OSError, ValueError, IndexError) as exc:
        print(f"nx profile {action}: {exc}", file=sys.stderr)
        return 1
    print(f"nx profile: unknown subcommand {action}",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
