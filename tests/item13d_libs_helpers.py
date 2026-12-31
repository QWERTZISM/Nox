#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Oracles/models for tests/item13d_libs.py: worklist
model, graph model, and the from-spec MessagePack
encoder (msgpack package not importable here)."""
import heapq
import json
import os
import struct
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def build(tmp, name, src, audit=True):
    p = tmp / f"{name}.nx"
    p.write_text(src, encoding="utf-8")
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    cmd = [str(ROOT / "nxc-self"), "build", str(p)]
    if audit:
        cmd.append("--audit-heap")
    cmd += ["-O2", "-o", str(exe)]
    env = dict(os.environ)
    env["LIBRARY_PATH"] = str(
        Path.home() / "workspace/llvm-local/root/usr/lib"
        / "x86_64-linux-gnu")
    r = subprocess.run(cmd, capture_output=True,
                       text=True, timeout=300, cwd=tmp,
                       env=env)
    check(f"{name} builds", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    return exe if r.returncode == 0 else None


def run_trace(tmp, name, src, expected):
    """Build+run; compare each output line as a check."""
    exe = build(tmp, name, rename_generated(src))
    if exe is None:
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=300, cwd=tmp)
    check(f"{name} exits 0", q.returncode == 0,
          (q.stdout + q.stderr)[:800])
    check(f"{name} heap audit 0 live",
          "0 live blocks, 0 live bytes" in q.stderr,
          q.stderr[:400])
    got = q.stdout.splitlines()
    check(f"{name} line count", len(got) == len(expected),
          f"got {len(got)} want {len(expected)}")
    for i, (g, w) in enumerate(zip(got, expected)):
        check(f"{name} line {i}", g == w,
              f"got {g!r} want {w!r}")


import re as _re

def rename_generated(src):
    """Nox has no shadowing: give every `let` a unique
    name and rewrite later uses (outside strings,
    comments and function bodies) to match."""
    token_re = _re.compile(
        r'"(?:\\.|[^"\\])*"|//[^\n]*'
        r'|[A-Za-z_][A-Za-z0-9_]*|\s+|.', _re.S)
    tokens = token_re.findall(src)
    out = []
    mapping = {}
    counter = [0]
    i = 0
    prev_sig = ""
    while i < len(tokens):
        tok = tokens[i]
        if tok == "function" and prev_sig in ("", ";", "}"):
            # copy function declaration + body verbatim
            depth = 0
            started = False
            while i < len(tokens):
                t = tokens[i]
                out.append(t)
                i += 1
                if t == "{":
                    depth += 1
                    started = True
                elif t == "}":
                    depth -= 1
                    if started and depth == 0:
                        break
            prev_sig = "}"
            continue
        if tok in ("let", "for"):
            out.append(tok)
            i += 1
            # copy whitespace, then rename the name
            while i < len(tokens) and tokens[i].isspace():
                out.append(tokens[i]); i += 1
            if i < len(tokens) and _re.fullmatch(
                    r'[A-Za-z_][A-Za-z0-9_]*', tokens[i]):
                name = tokens[i]
                if tok == "for" or True:
                    counter[0] += 1
                    mapping[name] = f"{name}_{counter[0]}"
                out.append(mapping[name])
                i += 1
            prev_sig = tok
            continue
        if _re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', tok) \
                and tok in mapping and prev_sig != ".":
            out.append(mapping[tok])
        else:
            out.append(tok)
        if not tok.isspace():
            prev_sig = tok
        i += 1
    return "".join(out)



def nix_str(s):
    return json.dumps(s, ensure_ascii=False)


HEX_HELPERS = r'''
import "std/string.nx";
function hexval(c:long long):long long {
    if c>=48 && c<=57 {return c-48;}
    if c>=97 && c<=102 {return c-87;}
    return c-55;
}
function mkbytes(hex:string):String {
    let data=String.from(hex);
    let out=String();
    let i:long long=0;
    while i<data.length() {
        let hi=hexval((long long)data.byte_at(i));
        let lo=hexval((long long)data.byte_at(i+1));
        out.append_byte((unsigned char)(hi*16+lo));
        i=i+2;
    }
    return move out;
}
function hexof(data:String):string {
    let digits="0123456789abcdef";
    let table=String.from(digits);
    let out=String();
    for i in range(0,data.length()) {
        let b=(long long)data.byte_at(i);
        out.append_byte(table.byte_at(b/16));
        out.append_byte(table.byte_at(b%16));
    }
    return out.to_string();
}
function show_vec(v:Vector<long long>):string {
    let out=String();
    for i in range(0,v.length()) {
        if i>0 {out.append(",");}
        out.append_i64(v.at(i));
    }
    return out.to_string();
}
'''



def nix_int(v):
    return f"(0-{-v})" if v < 0 else str(v)



class WorklistModel:
    def __init__(self, dedup=True):
        self.dedup = dedup
        self.pending = {}  # item -> (prio, seq)
        self.heap = []     # (-prio, seq, item) lazy
        self.visited = []
        self.seq = 0
        self.stats = [0, 0, 0, 0, 0]  # ins upg kept sup pop

    def push(self, item, prio):
        if self.dedup:
            if item in self.visited:
                self.stats[3] += 1
                return 0
            if item in self.pending:
                old_prio, seq = self.pending[item]
                if prio > old_prio:
                    self.pending[item] = (prio, seq)
                    heapq.heappush(self.heap,
                                   (-prio, seq, item))
                    self.stats[1] += 1
                    return 2
                self.stats[2] += 1
                return 3
        self.pending[item] = (prio, self.seq)
        heapq.heappush(self.heap, (-prio, self.seq, item))
        self.seq += 1
        self.stats[0] += 1
        return 1

    def pop(self):
        while self.heap:
            negp, seq, item = heapq.heappop(self.heap)
            if self.pending.get(item) == (-negp, seq):
                del self.pending[item]
                if item not in self.visited:
                    self.visited.append(item)
                self.stats[4] += 1
                return item
        return None

    def pending_order(self):
        return [item for item, _ in sorted(
            self.pending.items(),
            key=lambda kv: (-kv[1][0], kv[1][1]))]



class GraphModel:
    def __init__(self, directed, n, edges):
        self.directed = directed
        self.n = n
        self.edges = edges  # (u, v, w) insertion order

    def neighbors(self, u):
        out = []
        for f, t, w in self.edges:
            if f == u:
                out.append(t)
            elif not self.directed and t == u:
                out.append(f)
        return out

    def bfs(self, s):
        seen = {s}
        order = []
        queue = [s]
        dist = [-1] * self.n
        dist[s] = 0
        while queue:
            u = queue.pop(0)
            order.append(u)
            for v in self.neighbors(u):
                if v not in seen:
                    seen.add(v)
                    dist[v] = dist[u] + 1
                    queue.append(v)
        return order, dist

    def dfs(self, s, post=False):
        order = []
        seen = set()

        def visit(u):
            seen.add(u)
            if not post:
                order.append(u)
            for v in self.neighbors(u):
                if v not in seen:
                    visit(v)
            if post:
                order.append(u)
        visit(s)
        return order

    def dijkstra(self, s):
        dist = [-1] * self.n
        parent = [-1] * self.n
        done = [False] * self.n
        dist[s] = 0
        for _ in range(self.n):
            u = -1
            for i in range(self.n):
                if done[i] or dist[i] < 0:
                    continue
                if u < 0 or dist[i] < dist[u]:
                    u = i
            if u < 0:
                break
            done[u] = True
            for f, t, w in self.edges:
                v = -1
                if f == u:
                    v = t
                elif not self.directed and t == u:
                    v = f
                if v < 0 or done[v]:
                    continue
                cand = dist[u] + w
                if dist[v] < 0 or cand < dist[v]:
                    dist[v] = cand
                    parent[v] = u
        return dist, parent

    def path(self, parent, dist, s, t):
        if dist[t] < 0:
            return []
        out = []
        cur = t
        while cur >= 0:
            out.append(cur)
            if cur == s:
                break
            cur = parent[cur]
        return out[::-1]

    def has_cycle(self):
        if self.directed:
            color = [0] * self.n

            def visit(u):
                color[u] = 1
                for v in self.neighbors(u):
                    if color[v] == 1:
                        return True
                    if color[v] == 0 and visit(v):
                        return True
                color[u] = 2
                return False
            return any(color[s] == 0 and visit(s)
                       for s in range(self.n))
        seen = [False] * self.n

        def visit(u, parent_edge):
            seen[u] = True
            for ei, (f, t, w) in enumerate(self.edges):
                if ei == parent_edge:
                    continue
                if f == u and t == u:
                    return True
                v = -1
                if f == u:
                    v = t
                elif t == u:
                    v = f
                if v < 0:
                    continue
                if seen[v]:
                    return True
                if visit(v, ei):
                    return True
            return False
        return any(not seen[s] and visit(s, -1)
                   for s in range(self.n))

    def topo(self):
        if not self.directed:
            return ("err", 4)
        indeg = [0] * self.n
        for f, t, w in self.edges:
            indeg[t] += 1
        taken = [False] * self.n
        out = []
        for _ in range(self.n):
            u = -1
            for i in range(self.n):
                if not taken[i] and indeg[i] == 0:
                    u = i
                    break
            if u < 0:
                return ("err", 2)
            taken[u] = True
            out.append(u)
            for v in self.neighbors(u):
                indeg[v] -= 1
        return ("ok", out)

    def components(self):
        comp = [-1] * self.n
        nxt = 0
        for s in range(self.n):
            if comp[s] >= 0:
                continue
            queue = [s]
            comp[s] = nxt
            while queue:
                u = queue.pop(0)
                for f, t, w in self.edges:
                    v = -1
                    if f == u:
                        v = t
                    if t == u:
                        v = f
                    if v >= 0 and comp[v] < 0:
                        comp[v] = nxt
                        queue.append(v)
            nxt += 1
        return comp

    def scc(self):
        if not self.directed:
            return self.components()
        # Kosaraju partition (ids canonicalised later)
        seen = [False] * self.n
        finish = []

        def visit(u):
            seen[u] = True
            for v in self.neighbors(u):
                if not seen[v]:
                    visit(v)
            finish.append(u)
        for s in range(self.n):
            if not seen[s]:
                visit(s)
        rev = GraphModel(True, self.n,
                         [(t, f, w) for f, t, w
                          in self.edges])
        comp = [-1] * self.n
        nxt = 0
        for s in reversed(finish):
            if comp[s] >= 0:
                continue
            queue = [s]
            comp[s] = nxt
            while queue:
                u = queue.pop(0)
                for v in rev.neighbors(u):
                    if comp[v] < 0:
                        comp[v] = nxt
                        queue.append(v)
            nxt += 1
        return comp


def partition_text(comp):
    groups = {}
    for node, c in enumerate(comp):
        groups.setdefault(c, []).append(node)
    parts = sorted(sorted(g) for g in groups.values())
    return ";".join(",".join(map(str, g)) for g in parts)



def mp_encode(value, sorted_keys=False):
    """From-spec MessagePack encoder oracle.

    Values: None/bool/int/float/str/bytes/list/dict,
    ("uint", n), ("f32", x), ("ext", type, payload).
    """
    if value is None:
        return b"\xc0"
    if value is True:
        return b"\xc3"
    if value is False:
        return b"\xc2"
    if isinstance(value, tuple) and value[0] == "uint":
        n = value[1]
        if n < 128:
            return bytes([n])
        if n < 256:
            return b"\xcc" + struct.pack(">B", n)
        if n < 65536:
            return b"\xcd" + struct.pack(">H", n)
        if n < 2**32:
            return b"\xce" + struct.pack(">I", n)
        return b"\xcf" + struct.pack(">Q", n)
    if isinstance(value, tuple) and value[0] == "f32":
        return b"\xca" + struct.pack(">f", value[1])
    if isinstance(value, tuple) and value[0] == "ext":
        _, etype, payload = value
        n = len(payload)
        fixed = {1: 0xd4, 2: 0xd5, 4: 0xd6, 8: 0xd7,
                 16: 0xd8}
        if n in fixed:
            head = bytes([fixed[n]])
        elif n < 256:
            head = b"\xc7" + struct.pack(">B", n)
        elif n < 65536:
            head = b"\xc8" + struct.pack(">H", n)
        else:
            head = b"\xc9" + struct.pack(">I", n)
        return head + struct.pack(">b", etype) + payload
    if isinstance(value, int):
        if value >= 0:
            return mp_encode(("uint", value))
        if value >= -32:
            return bytes([256 + value])
        if value >= -128:
            return b"\xd0" + struct.pack(">b", value)
        if value >= -32768:
            return b"\xd1" + struct.pack(">h", value)
        if value >= -2**31:
            return b"\xd2" + struct.pack(">i", value)
        return b"\xd3" + struct.pack(">q", value)
    if isinstance(value, float):
        return b"\xcb" + struct.pack(">d", value)
    if isinstance(value, str):
        raw = value.encode("utf-8")
        n = len(raw)
        if n < 32:
            head = bytes([0xa0 + n])
        elif n < 256:
            head = b"\xd9" + struct.pack(">B", n)
        elif n < 65536:
            head = b"\xda" + struct.pack(">H", n)
        else:
            head = b"\xdb" + struct.pack(">I", n)
        return head + raw
    if isinstance(value, bytes):
        n = len(value)
        if n < 256:
            head = b"\xc4" + struct.pack(">B", n)
        elif n < 65536:
            head = b"\xc5" + struct.pack(">H", n)
        else:
            head = b"\xc6" + struct.pack(">I", n)
        return head + value
    if isinstance(value, list):
        n = len(value)
        if n < 16:
            head = bytes([0x90 + n])
        elif n < 65536:
            head = b"\xdc" + struct.pack(">H", n)
        else:
            head = b"\xdd" + struct.pack(">I", n)
        return head + b"".join(
            mp_encode(v, sorted_keys) for v in value)
    if isinstance(value, dict):
        items = list(value.items())
        if sorted_keys:
            items.sort(key=lambda kv: mp_encode(
                kv[0], sorted_keys))
        n = len(items)
        if n < 16:
            head = bytes([0x80 + n])
        elif n < 65536:
            head = b"\xde" + struct.pack(">H", n)
        else:
            head = b"\xdf" + struct.pack(">I", n)
        return head + b"".join(
            mp_encode(k, sorted_keys)
            + mp_encode(v, sorted_keys)
            for k, v in items)
    raise TypeError(value)


def nix_mp_value(value, var):
    """Nox statements building value into var."""
    lines = []
    if value is None:
        lines.append(f"let {var}=MsgpackValue.nil_value();")
    elif isinstance(value, bool):
        lines.append(
            f"let {var}=MsgpackValue.from_bool("
            f"{'true' if value else 'false'});")
    elif isinstance(value, tuple) and value[0] == "uint":
        lines.append(
            f"let {var}=MsgpackValue.from_uint({value[1]});")
    elif isinstance(value, tuple) and value[0] == "f32":
        lines.append(
            f"let {var}=MsgpackValue.from_float32("
            f"{value[1]!r});")
    elif isinstance(value, tuple) and value[0] == "ext":
        lines.append(
            f'let {var}_r=MsgpackValue.from_ext('
            f'{nix_int(value[1])},'
            f'mkbytes("{value[2].hex()}"));'
            f"let {var}={var}_r.take();")
    elif isinstance(value, int):
        if value == -2**63:
            lit = "(0-9223372036854775807-1)"
        else:
            lit = nix_int(value)
        lines.append(
            f"let {var}=MsgpackValue.from_int({lit});")
    elif isinstance(value, float):
        if value != value:
            lit = "(0.0/0.0)"
        elif value == float("inf"):
            lit = "(1.0/0.0)"
        elif value == float("-inf"):
            lit = "(0.0-1.0/0.0)"
        else:
            lit = repr(value)
        lines.append(
            f"let {var}=MsgpackValue.from_double({lit});")
    elif isinstance(value, str):
        lines.append(
            f"let {var}=MsgpackValue.from_text("
            f'mkbytes("{value.encode().hex()}"));')
    elif isinstance(value, bytes):
        lines.append(
            f"let {var}=MsgpackValue.from_bytes("
            f'mkbytes("{value.hex()}"));')
    elif isinstance(value, list):
        lines.append(
            f"let {var}=MsgpackValue.array_value();")
        for i, item in enumerate(value):
            lines += nix_mp_value(item, f"{var}_{i}")
            lines.append(
                f"let {var}_a{i}={var}.append("
                f"move {var}_{i});")
    elif isinstance(value, dict):
        lines.append(
            f"let {var}=MsgpackValue.map_value();")
        for i, (k, v) in enumerate(value.items()):
            lines += nix_mp_value(k, f"{var}_k{i}")
            lines += nix_mp_value(v, f"{var}_v{i}")
            lines.append(
                f"let {var}_p{i}={var}.put("
                f"move {var}_k{i},move {var}_v{i});")
    else:
        raise TypeError(value)
    return lines



def _mp_length(wire):
    """Length() semantics for the vector table."""
    marker = wire[0]
    if 0x80 <= marker < 0x90 or 0x90 <= marker < 0xA0:
        return marker & 0x0F
    if 0xA0 <= marker < 0xC0:
        return marker & 0x1F
    if marker in (0xC4, 0xC5, 0xC6, 0xD9, 0xDA, 0xDB):
        # payload length from header (small vectors)
        if marker in (0xC4, 0xD9):
            return wire[1]
        if marker in (0xC5, 0xDA):
            return struct.unpack(">H", wire[1:3])[0]
        return struct.unpack(">I", wire[1:5])[0]
    if marker in (0xDC, 0xDE):
        return struct.unpack(">H", wire[1:3])[0]
    if marker in (0xDD, 0xDF):
        return struct.unpack(">I", wire[1:5])[0]
    if marker in (0xD4, 0xD5, 0xD6, 0xD7, 0xD8):
        return {0xD4: 1, 0xD5: 2, 0xD6: 4, 0xD7: 8,
                0xD8: 16}[marker]
    if marker in (0xC7, 0xC8, 0xC9):
        if marker == 0xC7:
            return wire[1]
        if marker == 0xC8:
            return struct.unpack(">H", wire[1:3])[0]
        return struct.unpack(">I", wire[1:5])[0]
    return 0


def build_rejected(tmp, name, src):
    p = tmp / f"{name}.nx"
    p.write_text(src, encoding="utf-8")
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    env = dict(os.environ)
    env["LIBRARY_PATH"] = str(
        Path.home() / "workspace/llvm-local/root/usr/lib"
        / "x86_64-linux-gnu")
    r = subprocess.run(
        [str(ROOT / "nxc-self"), "build", str(p),
         "--audit-heap", "-O2", "-o", str(exe)],
        capture_output=True, text=True, timeout=300,
        cwd=tmp, env=env)
    return r.returncode != 0


