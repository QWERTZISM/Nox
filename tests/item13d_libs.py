#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche D group 2: cheap missing libs.

std/utf16.nx, std/worklist.nx, std/graph.nx,
std/trie.nx, std/msgpack.nx and std/field_patch.nx
(the matrix "patch" row is a three-state FieldPatch,
not RFC 6902 JSON Patch; see the module header)
against independent Python oracles:

- UTF-16: Python utf-16/utf-16-le/utf-16-be codecs
  (Persian, astral, BOM forms) plus strict error
  code/position cases and the WTF-8 lossless pair
  against utf-8/surrogatepass.
- Worklist/IdSet: seeded random operation sequences
  against a Python model of the documented
  priority/FIFO/dedup/visited rules, plus fixpoint
  driver runs.
- Graph: seeded random directed/undirected graphs
  against Python BFS/DFS/Dijkstra/topo/cycle/SCC
  oracles using the documented determinism rules.
- Trie: seeded random insert/delete/get/prefix
  operations against a dict model, node-count
  invariant included.
- Msgpack: hand-derived spec vectors, a from-spec
  Python encoder oracle (the msgpack package is not
  importable here; checked at runtime and labelled),
  random roundtrip/sorted-encode properties, and
  limit/error cases.
- FieldPatch: three-state algebra table plus seeded
  random RecordPatch operations against a Python
  model, JSON wire form compared through json.loads.

All Nox programs build with ./nxc-self --audit-heap
and must report 0 live blocks. A plain hello build
must stay 6120 bytes.
"""
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import item13d_libs_helpers as helpers
from item13d_libs_helpers import (HEX_HELPERS,
    GraphModel, ROOT, WorklistModel, _mp_length,
    build, build_rejected, check, mp_encode, nix_int, nix_mp_value,
    nix_str, partition_text, run_trace)

try:
    import msgpack  # noqa: F401
    MSGPACK_PKG = "available (not used; oracle is from-spec)"
except ImportError:
    MSGPACK_PKG = "not importable (labelled, not used)"

# ---------------- utf16 ----------------

def utf16_cases(tmp):
    texts = ["", "a", "hello", "héllo", "سلام دنیا",
              "می‌خواهم", "😀🎉", "a😀b", "﻿x",
              "é", "𝄞", "𐍈", "mix سلام 😀 end",
              "\x00\x01", "Ω≈ç√", "ＡＢＣ"]
    lines = ['import "std/utf16.nx";', HEX_HELPERS]
    expected = []
    for t in texts:
        raw = t.encode("utf-8").hex()
        for be, bom, codec in [
                (False, False, "utf-16-le"),
                (True, False, "utf-16-be"),
                (False, True, None), (True, True, None)]:
            lines.append(
                f'let r=utf16_encode(mkbytes("{raw}"),'
                f'{"true" if be else "false"},'
                f'{"true" if bom else "false"});'
                f'print(hexof(r.take()));')
            want = t.encode(
                "utf-16-be" if be else "utf-16-le")
            if bom:
                want = ("﻿".encode(
                    "utf-16-be" if be else "utf-16-le")
                    + want)
            expected.append(want.hex())
        lines.append(
            f'let r=utf16_encode_auto(mkbytes("{raw}"));'
            f'print(hexof(r.take()));')
        expected.append(t.encode("utf-16").hex())
        for be in (False, True):
            data = t.encode(
                "utf-16-be" if be else "utf-16-le")
            lines.append(
                f'let r=utf16_decode(mkbytes('
                f'"{data.hex()}"),'
                f'{"true" if be else "false"});'
                f'print(hexof(r.take()));')
            expected.append(raw)
        lines.append(
            f'let r=utf16_decode_auto(mkbytes('
            f'"{t.encode("utf-16").hex()}"));'
            f'print(hexof(r.take()));')
        expected.append(raw)
        # units + codepoints
        units = struct.unpack(
            "<%dH" % (len(t.encode("utf-16-le")) // 2),
            t.encode("utf-16-le"))
        lines.append(
            f'let r=utf16_units(mkbytes("{raw}"),false);'
            f'print(show_vec(r.take()));')
        expected.append(",".join(map(str, units)))
        lines.append(
            f'let r=utf16_count_codepoints(mkbytes('
            f'"{t.encode("utf-16-le").hex()}"),false);'
            f'print(r.unwrap());')
        expected.append(str(len(t)))
    # decode_auto: BE BOM, no BOM (LE default), empty
    for data in [b"\xfe\xff\x00a\x00\xe9", b"a\x00",
                 b"", b"\xff\xfe", b"\xfe\xff"]:
        lines.append(
            f'let r=utf16_decode_auto(mkbytes('
            f'"{data.hex()}"));'
            f'print(hexof(r.take()));')
        expected.append(
            data.decode("utf-16").encode("utf-8").hex())
    # strict decode errors: (hex, be, code, pos)
    err_cases = [
        ("61", False, 1, 0), ("610062", False, 1, 2),
        ("00d8", False, 2, 0), ("3dd800de", False, 0, -1),
        ("00d86100", False, 2, 0), ("00dc", False, 3, 0),
        ("610000dc", False, 3, 2), ("d800", True, 2, 0),
        ("dc00", True, 3, 0), ("00d800d8", False, 2, 0),
        ("00dc00dc", False, 3, 0),
    ]
    for hx, be, code, pos in err_cases:
        lines.append(
            f'let r=utf16_decode(mkbytes("{hx}"),'
            f'{"true" if be else "false"});'
            f'if r.is_ok() {{let s=String.from("ok:");'
            f's.append(hexof(r.take()));'
            f'print(s.to_string());}}'
            f'if r.is_err() {{let e=r.take_err();'
            f'print(e.code);print(e.pos);}}')
        if code == 0:
            expected.append(
                "ok:" + bytes.fromhex(hx).decode(
                    "utf-16-be" if be else "utf-16-le")
                .encode("utf-8").hex())
        else:
            expected += [str(code), str(pos)]
        lines.append(
            f'print(utf16_first_invalid(mkbytes("{hx}"),'
            f'{"true" if be else "false"}));')
        expected.append(str(pos))
        lines.append(
            f'print(utf16_validate(mkbytes("{hx}"),'
            f'{"true" if be else "false"}));')
        expected.append("true" if code == 0 else "false")
    # strict encode errors (invalid utf8 input)
    for hx, code, pos in [("ff", 4, 0), ("c080", 4, 0),
                          ("eda080", 4, 0), ("61c3", 4, 1),
                          ("f4908080", 4, 0),
                          ("e282", 4, 0), ("8061", 4, 0)]:
        lines.append(
            f'let r=utf16_encode_le(mkbytes("{hx}"));'
            f'let e=r.take_err();print(e.code);'
            f'print(e.pos);')
        expected += [str(code), str(pos)]
    # WTF-8 lossless: lone surrogates round-trip
    unit_seqs = [[0xD800], [0xDC00], [0x61, 0xD800, 0x62],
                 [0xD83D, 0xDE00], [0xD800, 0xD800],
                 [0xDC00, 0xD800], [0xFEFF, 0xDFFF]]
    for units in unit_seqs:
        data = struct.pack("<%dH" % len(units), *units)
        py = data.decode("utf-16-le", "surrogatepass")
        wtf8 = py.encode("utf-8", "surrogatepass")
        lines.append(
            f'let r=utf16_decode_to_wtf8(mkbytes('
            f'"{data.hex()}"),false);'
            f'print(hexof(r.take()));')
        expected.append(wtf8.hex())
        lines.append(
            f'let r=utf16_encode_wtf8(mkbytes('
            f'"{wtf8.hex()}"),false,false);'
            f'print(hexof(r.take()));')
        expected.append(data.hex())
        lines.append(
            f'print(utf16_validate_wtf8(mkbytes('
            f'"{wtf8.hex()}")));')
        expected.append("true")
    for hx in ["c080", "ff", "f4908080", "61eda0"]:
        lines.append(
            f'print(utf16_validate_wtf8(mkbytes("{hx}")));')
        expected.append("false")
    # from_units / codepoints errors and success
    lines.append(
        'let u=Vector<long long>();u.push(97);'
        'u.push(55357);u.push(56832);'
        'let r=utf16_from_units(move u,false,true);'
        'print(hexof(r.take()));')
    expected.append(
        b"\xff\xfea\x00=\xd8\x00\xde".hex())
    for units, code, idx in [([0xD800], 2, 0),
                             ([97, 0xDC00], 3, 1),
                             ([65536], 5, 0), ([-1], 5, 0)]:
        pushes = "".join(f"u.push({nix_int(x)});"
                         for x in units)
        lines.append(
            f'let u=Vector<long long>();{pushes}'
            f'let r=utf16_from_units(move u,false,false);'
            f'let e=r.take_err();print(e.code);'
            f'print(e.pos);')
        expected += [str(code), str(idx)]
    for cps, code, idx in [([0x110000], 5, 0),
                           ([97, 0xD800], 5, 1),
                           ([-5], 5, 0)]:
        pushes = "".join(f"u.push({nix_int(x)});"
                         for x in cps)
        lines.append(
            f'let u=Vector<long long>();{pushes}'
            f'let r=utf16_encode_codepoints(move u,'
            f'false,false);let e=r.take_err();'
            f'print(e.code);print(e.pos);')
        expected += [str(code), str(idx)]
    run_trace(tmp, "utf16", "\n".join(lines) + "\n",
              expected)
    return len(expected)

# ---------------- worklist ----------------

def worklist_cases(tmp):
    rng = random.Random(20261228)
    lines = ['import "std/worklist.nx";', HEX_HELPERS,
             'let wl=Worklist<long long>();']
    expected = []
    model = WorklistModel()
    for step in range(500):
        op = rng.random()
        item = rng.randrange(0, 40)
        if op < 0.55:
            prio = rng.randrange(-2, 6)
            lines.append(
                f"print(wl.push({item},{nix_int(prio)}));")
            expected.append(str(model.push(item, prio)))
        elif op < 0.8:
            lines.append(
                'let o=wl.pop();'
                'if o.is_none() {print("none");}'
                'if o.is_some() {print(o.unwrap());}')
            got = model.pop()
            expected.append("none" if got is None
                            else str(got))
        elif op < 0.85:
            lines.append(f"print(wl.forget({item}));")
            was = item in model.visited
            if was:
                model.visited.remove(item)
            expected.append("true" if was else "false")
        elif op < 0.9:
            lines.append(
                "print(show_vec(wl.pending_in_order()));")
            expected.append(",".join(
                map(str, model.pending_order())))
        elif op < 0.95:
            lines.append(
                "print(show_vec(wl.visited_items()));")
            expected.append(",".join(
                map(str, model.visited)))
        else:
            lines.append(
                "print(wl.length());"
                "print(wl.visited_count());")
            expected.append(str(len(model.pending)))
            expected.append(str(len(model.visited)))
    lines.append(
        "print(wl.inserted_count());"
        "print(wl.upgraded_count());"
        "print(wl.kept_count());"
        "print(wl.suppressed_count());"
        "print(wl.popped_count());")
    expected += [str(x) for x in model.stats]
    # IdSet random ops vs list model
    lines.append('let ids=IdSet<long long>();')
    id_model = []
    for step in range(200):
        item = rng.randrange(0, 30)
        op = rng.random()
        if op < 0.5:
            lines.append(f"print(ids.insert({item}));")
            expected.append(
                "false" if item in id_model else "true")
            if item not in id_model:
                id_model.append(item)
        elif op < 0.75:
            lines.append(f"print(ids.remove({item}));")
            expected.append(
                "true" if item in id_model else "false")
            if item in id_model:
                id_model.remove(item)
        else:
            lines.append(f"print(ids.index_of({item}));")
            expected.append(str(
                id_model.index(item)
                if item in id_model else -1))
    lines.append("print(show_vec(ids.items()));")
    expected.append(",".join(map(str, id_model)))
    run_trace(tmp, "worklist", "\n".join(lines) + "\n",
              expected)
    total = len(expected)

    # Fixpoint driver: reachability over a fixed graph
    adj = {0: [1, 2], 1: [3], 2: [3, 4], 3: [5],
           4: [5, 0], 5: [6], 6: [], 7: [0]}
    lines = ['import "std/worklist.nx";', HEX_HELPERS,
             'closure Expand(x:long long)'
             ':WorklistExpansion<long long>;']
    expected = []
    for start, prio_mode in [(0, 0), (7, 0), (2, 1)]:
        arms = []
        for node, succs in adj.items():
            adds = "".join(
                f"e.add({s},{s if prio_mode else 0});"
                for s in succs)
            arms.append(f"if x=={node} {{{adds}}}")
        lines.append(
            'let wl=Worklist<long long>();'
            f'let c=wl.push({start},0);'
            'let r=wl.run<Expand>(closure '
            '(x:long long):WorklistExpansion<long long> {'
            'let e=WorklistExpansion<long long>();'
            + "".join(arms) +
            'return move e;},1000);'
            'print(r.unwrap());'
            'print(show_vec(wl.visited_items()));'
            'print(wl.suppressed_count());'
            'print(wl.length());')
        # Python simulation of the same driver
        m = WorklistModel()
        m.push(start, 0)
        processed = 0
        while True:
            item = m.pop()
            if item is None:
                break
            processed += 1
            for s in adj[item]:
                m.push(s, s if prio_mode else 0)
        expected += [str(processed),
                     ",".join(map(str, m.visited)),
                     str(m.stats[3]), "0"]
    # dedup off + cap: self-loop hits err 1, state kept
    lines.append(
        'let wl=Worklist<long long>.with_dedup(false);'
        'let c=wl.push_fifo(1);'
        'let r=wl.run<Expand>(closure '
        '(x:long long):WorklistExpansion<long long> {'
        'let e=WorklistExpansion<long long>();'
        'e.add_fifo(x);e.add_fifo(x);return move e;},10);'
        'print(r.is_err());print(r.unwrap_err());'
        'print(wl.popped_count());print(wl.length());')
    expected += ["true", "1", "10", "11"]
    lines.append(
        'let wl=Worklist<long long>();'
        'let r=wl.run<Expand>(closure '
        '(x:long long):WorklistExpansion<long long> {'
        'let e=WorklistExpansion<long long>();'
        'return move e;},(0-1));'
        'print(r.unwrap_err());')
    expected.append("2")
    run_trace(tmp, "worklist_fixpoint",
              "\n".join(lines) + "\n", expected)
    return total + len(expected)

# ---------------- graph ----------------

def graph_cases(tmp):
    rng = random.Random(987654)
    header = ['import "std/graph.nx";', HEX_HELPERS, r'''
function show_partition(comp:Vector<long long>):string {
    let out=String();
    let done=Vector<bool>();
    for i in range(0,comp.length()) {done.push(false);}
    let first_group=true;
    for s in range(0,comp.length()) {
        if done.at(s) {continue;}
        if !first_group {out.append(";");}
        first_group=false;
        let first=true;
        for i in range(0,comp.length()) {
            if comp.at(i)==comp.at(s) {
                if !first {out.append(",");}
                first=false;
                out.append_i64(i);
                done.set(i,true);
            }
        }
    }
    return out.to_string();
}
''']
    expected = []
    lines = list(header)
    total = 0
    chunk = 0
    graphs = []
    for gi in range(48):
        directed = gi % 2 == 0
        n = rng.randrange(1, 13)
        m = rng.randrange(0, n * 2 + 4)
        edges = [(rng.randrange(n), rng.randrange(n),
                  rng.randrange(0, 9)) for _ in range(m)]
        graphs.append((directed, n, edges))
    # hand cases: empty, single self-loop, parallel
    graphs += [(True, 0, []), (True, 1, [(0, 0, 3)]),
               (False, 2, [(0, 1, 1), (0, 1, 2)]),
               (False, 3, [(0, 1, 1), (1, 2, 1)]),
               (True, 4, [(0, 1, 1), (0, 2, 1),
                          (1, 3, 1), (2, 3, 1)])]
    for idx, (directed, n, edges) in enumerate(graphs):
        if idx % 6 == 0:
            lines = list(header)
            expected = []
        model = GraphModel(directed, n, edges)
        ctor = ("Graph.directed_graph()" if directed
                else "Graph.undirected_graph()")
        lines.append(f"let g={ctor};")
        if n:
            lines.append(
                f"let added=g.add_nodes({n});"
                f"print(added.unwrap());")
            expected.append("0")
        for u, v, w in edges:
            lines.append(
                f"let e=g.add_weighted_edge({u},{v},{w});"
                f"print(e.unwrap());")
            expected.append("true")
        lines.append("print(g.node_count());"
                     "print(g.edge_count());"
                     "print(g.has_cycle());")
        expected += [str(n), str(len(edges)),
                     "true" if model.has_cycle()
                     else "false"]
        lines.append(
            "print(show_partition(g.scc()));"
            "print(show_partition("
            "g.connected_components()));"
            "print(g.scc_count());"
            "print(g.component_count());")
        # Nox partition order is discovery order; the
        # oracle canonicalises by smallest member, and
        # the Nox helper emits groups in first-member
        # scan order, which is the same order.
        expected.append(partition_text(model.scc()))
        expected.append(partition_text(model.components()))
        expected.append(str(len(set(model.scc()))))
        expected.append(str(len(set(model.components()))))
        topo = model.topo()
        lines.append(
            "let t=g.topo_sort();"
            "if t.is_ok() {print(show_vec(t.take()));}"
            "if t.is_err() {print(t.unwrap_err());}")
        expected.append(
            ",".join(map(str, topo[1]))
            if topo[0] == "ok" else str(topo[1]))
        if n:
            s = rng.randrange(n)
            tnode = rng.randrange(n)
            order, dist = model.bfs(s)
            ddist, parent = model.dijkstra(s)
            lines.append(
                f"let b=g.bfs({s});"
                f"print(show_vec(b.take()));"
                f"let bd=g.bfs_distances({s});"
                f"print(show_vec(bd.take()));"
                f"let d=g.dfs({s});"
                f"print(show_vec(d.take()));"
                f"let dp=g.dfs_postorder({s});"
                f"print(show_vec(dp.take()));"
                f"let dj=g.dijkstra({s});"
                f"print(show_vec(dj.take()));"
                f"let sp=g.shortest_path({s},{tnode});"
                f"print(show_vec(sp.take()));"
                f"let wp=g.dijkstra_path({s},{tnode});"
                f"print(show_vec(wp.take()));"
                f"let nb=g.neighbors({s});"
                f"print(show_vec(nb.take()));"
                f"let dg=g.degree({s});"
                f"print(dg.unwrap());"
                f"let od=g.out_degree({s});"
                f"print(od.unwrap());"
                f"let idg=g.in_degree({s});"
                f"print(idg.unwrap());")
            # shortest path parent: BFS tree
            bparent = [-1] * n
            seen = {s}
            queue = [s]
            while queue:
                u = queue.pop(0)
                if u == tnode:
                    break
                for v in model.neighbors(u):
                    if v not in seen:
                        seen.add(v)
                        bparent[v] = u
                        queue.append(v)
            expected.append(",".join(map(str, order)))
            expected.append(",".join(map(str, dist)))
            expected.append(",".join(
                map(str, model.dfs(s))))
            expected.append(",".join(
                map(str, model.dfs(s, post=True))))
            expected.append(",".join(map(str, ddist)))
            expected.append(",".join(map(str, model.path(
                bparent, dist, s, tnode))))
            expected.append(",".join(map(str, model.path(
                parent, ddist, s, tnode))))
            expected.append(",".join(
                map(str, model.neighbors(s))))
            deg = sum(2 if f == t == s else
                      1 if s in (f, t) else 0
                      for f, t, w in edges)
            expected.append(str(deg))
            expected.append(str(len(model.neighbors(s))))
            if directed:
                expected.append(str(sum(
                    1 for f, t, w in edges if t == s)))
            else:
                expected.append(str(deg))
        if idx % 6 == 5:
            run_trace(tmp, f"graph{chunk}",
                      "\n".join(lines) + "\n", expected)
            total += len(expected)
            chunk += 1
    # error cases
    lines.append(
        "let g=Graph.directed_graph();"
        "let a=g.add_nodes(2);print(a.unwrap());"
        "let e=g.add_edge(0,5);print(e.unwrap_err());"
        "let e2=g.add_weighted_edge(0,1,(0-3));"
        "print(e2.unwrap_err());"
        "let b=g.bfs(9);print(b.unwrap_err());"
        "let d=g.dijkstra((0-1));print(d.unwrap_err());"
        "print(g.remove_edge(0,1));"
        "let e3=g.add_edge(0,1);print(e3.unwrap());"
        "print(g.has_edge(0,1));print(g.has_edge(1,0));"
        "print(g.remove_edge(0,1));"
        "print(g.edge_count());")
    expected += ["0", "1", "3", "1", "1", "false",
                 "true", "true", "false", "true", "0"]
    run_trace(tmp, f"graph{chunk}",
              "\n".join(lines) + "\n", expected)
    return total + len(expected)


# ---------------- trie ----------------

def trie_cases(tmp):
    rng = random.Random(13579)
    alphabet = "abc"
    keys = ["", "a", "ab", "abc", "abd", "b", "ba",
            "سلام", "سلامت", "تهران", "car", "card",
            "care", "dog"]
    for _ in range(40):
        keys.append("".join(rng.choice(alphabet)
                            for _ in range(
                                rng.randrange(1, 6))))
    lines = ['import "std/trie.nx";', HEX_HELPERS, r'''
function show_keys(v:Vector<string>):string {
    let out=String();
    for i in range(0,v.length()) {
        if i>0 {out.append("|");}
        out.append(v.at(i));
    }
    return out.to_string();
}
let t=Trie<long long>();
''']
    expected = []
    model = {}

    def node_count():
        prefixes = set()
        for k in model:
            raw = k.encode("utf-8")
            for i in range(1, len(raw) + 1):
                prefixes.add(raw[:i])
        return 1 + len(prefixes)

    for step in range(600):
        key = rng.choice(keys)
        op = rng.random()
        if op < 0.45:
            value = rng.randrange(-100, 1000)
            lines.append(
                f"print(t.insert({nix_str(key)},"
                f"{nix_int(value)}));")
            expected.append(
                "false" if key in model else "true")
            model[key] = value
        elif op < 0.65:
            lines.append(
                f"let o=t.get({nix_str(key)});"
                f'if o.is_none() {{print("none");}}'
                f"if o.is_some() {{print(o.unwrap());}}")
            expected.append(str(model[key])
                            if key in model else "none")
        elif op < 0.8:
            lines.append(
                f"let o=t.remove({nix_str(key)});"
                f'if o.is_none() {{print("none");}}'
                f"if o.is_some() {{print(o.unwrap());}}")
            expected.append(str(model.pop(key))
                            if key in model else "none")
        elif op < 0.9:
            prefix = key[:rng.randrange(len(key) + 1)]
            lines.append(
                f"print(t.prefix_count({nix_str(prefix)}));"
                f"print(show_keys(t.keys_with_prefix("
                f"{nix_str(prefix)},0)));")
            matched = sorted(
                (k for k in model
                 if k.encode().startswith(
                     prefix.encode())),
                key=lambda k: k.encode())
            expected.append(str(len(matched)))
            expected.append("|".join(matched))
        else:
            text = key + rng.choice(["x", "yz", ""])
            lines.append(
                f"let o=t.longest_prefix_of("
                f"{nix_str(text)});"
                f'if o.is_none() {{print("none");}}'
                f"if o.is_some() {{print(o.unwrap());}}")
            cands = [k for k in model
                     if text.encode().startswith(
                         k.encode())]
            expected.append(
                max(cands, key=lambda k: len(k.encode()))
                if cands else "none")
        if step % 100 == 99:
            lines.append(
                "print(t.length());print(t.node_count());"
                "print(show_keys(t.keys()));")
            expected.append(str(len(model)))
            expected.append(str(node_count()))
            expected.append("|".join(sorted(
                model, key=lambda k: k.encode())))
    # limit + clear + move-only value
    lines.append(
        "print(show_keys(t.keys_with_prefix(\"\",3)));"
        "t.clear();print(t.length());"
        "print(t.node_count());print(t.is_empty());")
    expected.append("|".join(sorted(
        model, key=lambda k: k.encode())[:3]))
    expected += ["0", "1", "true"]
    lines.append(
        "let ts=Trie<String>();"
        "print(ts.insert(\"k\",String.from(\"v\")));"
        "let o=ts.take(\"k\");"
        "let s=o.take();print(s.to_string());"
        "print(ts.length());")
    expected += ["true", "v", "0"]
    run_trace(tmp, "trie", "\n".join(lines) + "\n",
              expected)
    return len(expected)


# ---------------- msgpack ----------------

def msgpack_cases(tmp):
    lines = ['import "std/msgpack.nx";', HEX_HELPERS]
    expected = []
    scalars = [None, True, False, 0, 1, 127, 128, 255,
               256, 65535, 65536, 2**32 - 1, 2**32,
               2**63 - 1, -1, -32, -33, -128, -129,
               -32768, -32769, -2**31, -2**31 - 1,
               -2**63, ("uint", 2**63),
               ("uint", 2**64 - 1), 0.0, -0.0, 1.5,
               -2.25, 1e300, float("inf"),
               float("-inf"), ("f32", 1.5),
               ("f32", 0.1), "", "a", "héllo سلام",
               "x" * 31, "x" * 32, "y" * 255,
               "y" * 256, b"", b"\x00\xff",
               bytes(range(256)), b"z" * 300,
               ("ext", 1, b"\x01"),
               ("ext", -128, b"\x01\x02"),
               ("ext", 127, b"1234"),
               ("ext", 5, b"12345678"),
               ("ext", 5, b"0123456789abcdef"),
               ("ext", 5, b"abc"),
               ("ext", 5, bytes(300))]
    containers = [
        [], [1, 2, 3], list(range(15)), list(range(16)),
        {}, {"a": 1}, {"compact": True, "schema": 0},
        {"nested": {"list": [1, [2, [3]]], "s": "سلام"}},
        {1: "int key", (2): [True, None]},
        ["mixed", 42, 3.5, b"\x01", {"k": [[]]}],
    ]
    for idx, value in enumerate(scalars + containers):
        lines += nix_mp_value(value, f"v{idx}")
        lines.append(
            f"print(hexof(v{idx}.encode()));"
            f"print(v{idx}.kind);")
        expected.append(mp_encode(value).hex())
        kind = {type(None): 0, bool: 1, int: 2,
                float: 4, str: 5, bytes: 6, list: 7,
                dict: 8}.get(type(value))
        if isinstance(value, tuple):
            kind = {"uint": 3, "f32": 4, "ext": 9}[value[0]]
        expected.append(str(kind))
    # NaN: encode then decode, bits preserved
    lines.append(
        "let nanv=MsgpackValue.from_double(0.0/0.0);"
        "print(hexof(nanv.encode()));")
    expected.append(
        (b"\xcb" + struct.pack(">d", float("nan"))).hex()
        if struct.pack(">d", float("nan"))[0] == 0x7F
        else "cb7ff8000000000000")
    # hand-derived spec vectors: wire -> canonical
    vectors = [
        ("00", "00"), ("7f", "7f"), ("cc80", "cc80"),
        ("ccff", "ccff"), ("cd0100", "cd0100"),
        ("ce00010000", "ce00010000"),
        ("cfffffffffffffffff", "cfffffffffffffffff"),
        ("ff", "ff"), ("e0", "e0"), ("d0df", "d0df"),
        ("d1ff7f", "d1ff7f"), ("d2fffeffff", "d2fffeffff"),
        ("d3ffffffffffffffff", "ff"),
        ("c0", "c0"), ("c2", "c2"), ("c3", "c3"),
        ("ca3fc00000", "ca3fc00000"),
        ("cb3ff8000000000000", "cb3ff8000000000000"),
        ("a0", "a0"), ("a3616263", "a3616263"),
        ("d903616263", "a3616263"),  # non-canonical str8
        ("cc05", "05"),              # non-canonical uint8
        ("d005", "05"),              # non-canonical int8
        ("cd0005", "05"),
        ("c403010203", "c403010203"),
        ("c50003010203", "c403010203"),
        ("90", "90"), ("93010203", "93010203"),
        ("dc0003010203", "93010203"),
        ("80", "80"), ("81a16101", "81a16101"),
        ("de0001a16101", "81a16101"),
        ("d401ff", "d401ff"), ("d5fe0102", "d5fe0102"),
        ("c70301010203", "c70301010203"),
        ("92a161a162", "92a161a162"),
        # timestamp forms (ext -1)
        ("d6ff00000000", "d6ff00000000"),
        ("d7ff0000000100000000", "d7ff0000000100000000"),
        ("c70cff00000000ffffffffffffffff",
         "c70cff00000000ffffffffffffffff"),
        # duplicate map keys preserved on the wire
        ("82a16101a16102", "82a16101a16102"),
    ]
    for wire, canonical in vectors:
        lines.append(
            f'let r=msgpack_decode(mkbytes("{wire}"));'
            f'let v=r.take();print(hexof(v.encode()));'
            f'print(v.length());')
        expected.append(canonical)
        expected.append(str(
            len(bytes.fromhex(canonical)) and
            _mp_length(bytes.fromhex(wire))))
    # timestamp constructors/accessors
    for sec, nanos in [(0, 0), (1700000000, 0),
                       (1700000000, 123456789),
                       (2**34 - 1, 999999999),
                       (2**34, 1), (-1, 500), (-62135596800, 0)]:
        lines.append(
            f"let r=MsgpackValue.timestamp({nix_int(sec)},"
            f"{nanos});let v=r.take();"
            f"print(hexof(v.encode()));"
            f"let t_r=v.as_timestamp();let t=t_r.take();"
            f"print(t.seconds);print(t.nanos);")
        if nanos == 0 and 0 <= sec <= 2**32 - 1:
            payload = struct.pack(">I", sec)
        elif 0 <= sec < 2**34:
            payload = struct.pack(
                ">Q", nanos * 2**34 + sec)
        else:
            payload = (struct.pack(">I", nanos)
                       + struct.pack(">q", sec))
        expected.append(
            mp_encode(("ext", -1, payload)).hex())
        expected += [str(sec), str(nanos)]
    # errors
    err_wires = [("", 1), ("c1", 2), ("92", 1),
                 ("a36162", 5), ("0102", 3),
                 ("dbffffffff", 5), ("ddffffffff", 5),
                 ("dfffffffff", 5), ("a1ff", 6),
                 ("c4ff00", 5), ("ca3fc0", 1)]
    for wire, code in err_wires:
        lines.append(
            f'let r=msgpack_decode(mkbytes("{wire}"));'
            f'print(r.unwrap_err());')
        expected.append(str(code))
    # depth: 128 nested arrays ok, 129 err 4
    for depth, want in [(128, "ok"), (129, "4")]:
        wire = (b"\x91" * depth + b"\x01").hex()
        lines.append(
            f'let r=msgpack_decode(mkbytes("{wire}"));'
            f'if r.is_ok() {{print("ok");}}'
            f'if r.is_err() {{print(r.unwrap_err());}}')
        expected.append(want)
    # concatenated values via decoder
    lines.append(
        'let dec=MsgpackDecoder(mkbytes("01a161920102"));'
        'let a=dec.parse_value();let av=a.take();print(av.kind);'
        'print(dec.position());'
        'let b=dec.parse_value();let bv=b.take();'
        'print(bv.kind);print(dec.position());'
        'let c=dec.parse_value();let cv=c.take();'
        'print(cv.length());print(dec.at_end());')
    expected += ["2", "1", "5", "3", "2", "true"]
    # constructor validation
    lines.append(
        'let r=MsgpackValue.from_ext(128,mkbytes("00"));'
        'print(r.unwrap_err());'
        'let r2=MsgpackValue.timestamp(0,1000000000);'
        'print(r2.unwrap_err());'
        'let r3=MsgpackValue.from_text_checked('
        'mkbytes("ff"));print(r3.unwrap_err());'
        'let v=MsgpackValue.from_int(5);'
        'print(v.append(MsgpackValue.from_int(1)));'
        'let m=MsgpackValue.map_value();'
        'print(m.put_text(String.from("k"),'
        'MsgpackValue.from_int(1)));'
        'print(m.put_text(String.from("k"),'
        'MsgpackValue.from_int(2)));'
        'print(m.length());'
        'let got=m.get_text("k");let gv=got.take();'
        'let gi=gv.as_int();print(gi.unwrap());')
    expected += ["8", "8", "6", "false", "true",
                 "true", "1", "2"]
    run_trace(tmp, "msgpack", "\n".join(lines) + "\n",
              expected)
    total = len(expected)

    # random roundtrip + sorted encode property
    rng = random.Random(424242)

    def rand_value(depth):
        choices = ["none", "bool", "int", "float",
                   "str", "bytes", "ext"]
        if depth < 4:
            choices += ["list", "dict"]
        kind = rng.choice(choices)
        if kind == "none":
            return None
        if kind == "bool":
            return rng.random() < 0.5
        if kind == "int":
            return rng.choice([
                rng.randrange(-2**63, 2**63),
                rng.randrange(-200, 200),
                ("uint", rng.randrange(2**63, 2**64))])
        if kind == "float":
            return rng.choice([
                rng.uniform(-1e6, 1e6), 0.0,
                ("f32", rng.uniform(-100, 100))])
        if kind == "str":
            return "".join(rng.choice("abcسلامé ")
                           for _ in range(
                               rng.randrange(0, 20)))
        if kind == "bytes":
            return bytes(rng.randrange(256)
                         for _ in range(
                             rng.randrange(0, 20)))
        if kind == "ext":
            return ("ext", rng.randrange(-128, 128),
                    bytes(rng.randrange(256)
                          for _ in range(
                              rng.choice([1, 2, 3, 4,
                                          8, 16]))))
        if kind == "list":
            return [rand_value(depth + 1)
                    for _ in range(rng.randrange(0, 5))]
        return {rng.choice(["a", "bb", "ccc", "سلام",
                            "x", "yy"]):
                rand_value(depth + 1)
                for _ in range(rng.randrange(0, 4))}

    lines = ['import "std/msgpack.nx";', HEX_HELPERS]
    expected = []
    for i in range(200):
        value = rand_value(0)
        wire = mp_encode(value)
        lines.append(
            f'let r=msgpack_decode(mkbytes("{wire.hex()}"));'
            f'let v=r.take();print(hexof(v.encode()));'
            f'print(hexof(v.encode_sorted()));')
        expected.append(wire.hex())
        expected.append(
            mp_encode(value, sorted_keys=True).hex())
    run_trace(tmp, "msgpack_random",
              "\n".join(lines) + "\n", expected)
    return total + len(expected)


# ---------------- field_patch ----------------

def field_patch_cases(tmp):
    lines = ['import "std/field_patch.nx";', HEX_HELPERS,
             'closure Inc(x:long long):long long;']
    expected = []
    # three-state algebra: apply table
    patches = [("omit", "FieldPatch<long long>.omit()"),
               ("clear", "FieldPatch<long long>.clear()"),
               ("value", "FieldPatch<long long>.of(9)")]
    for name, ctor in patches:
        for current in ["some<long long>(4)",
                        "none<long long>()"]:
            lines.append(
                f"let p={ctor};"
                f"let r=p.apply({current});"
                f'if r.is_none() {{print("none");}}'
                f"if r.is_some() {{print(r.unwrap());}}"
                f"print(p.is_omit());")
            if name == "omit":
                want = "4" if "some" in current else "none"
            elif name == "clear":
                want = "none"
            else:
                want = "9"
            expected += [want,
                         "false" if name == "clear"
                         else "true"]
    # merge: first non-omit wins
    ctors = {"omit": "FieldPatch<long long>.omit()",
             "clear": "FieldPatch<long long>.clear()",
             "v9": "FieldPatch<long long>.of(9)",
             "v7": "FieldPatch<long long>.of(7)"}
    for a in ctors:
        for b in ctors:
            lines.append(
                f"let p={ctors[a]};"
                f"let m=p.merge({ctors[b]});"
                f"print(m.state_code());"
                f"let v=m.take_value();"
                f'if v.is_none() {{print("none");}}'
                f"if v.is_some() {{print(v.unwrap());}}")
            winner = a if a != "omit" else b
            state = {"omit": 0, "clear": 1}.get(winner, 2)
            expected.append(str(state))
            expected.append(
                {"v9": "9", "v7": "7"}.get(winner, "none"))
    # map / from_option / clone / value_or
    lines.append(
        "let p=FieldPatch<long long>.of(41);"
        "let m=p.map<long long,Inc>(closure "
        "(x:long long):long long {return x+1;});"
        "let v=m.take_value();print(v.unwrap());"
        "let q=FieldPatch<long long>.clear();"
        "let m2=q.map<long long,Inc>(closure "
        "(x:long long):long long {return x+1;});"
        "print(m2.state_code());"
        "let f1=FieldPatch<long long>.from_option("
        "false,some<long long>(3));print(f1.state_code());"
        "let f2=FieldPatch<long long>.from_option("
        "true,none<long long>());print(f2.state_code());"
        "let f3=FieldPatch<long long>.from_option("
        "true,some<long long>(3));print(f3.state_code());"
        "let fv=f3.take_value();print(fv.unwrap());"
        "let g=FieldPatch<long long>.omit();"
        "print(g.value_or(12));")
    expected += ["42", "1", "0", "1", "2", "3", "12"]

    # RecordPatch random ops vs Python model.
    # Model entries: ordered dict name -> (state, kind,
    # value); kind 0 int 1 double 2 bool 3 text.
    rng = random.Random(777)
    names = ["name", "age", "city", "score", "admin",
             "note"]
    lines.append("let patch=RecordPatch();"
                 "let rec=PatchRecord();")
    model_patch = {}
    model_rec = {}

    def set_entry(model, name, entry):
        model[name] = entry

    for step in range(300):
        name = rng.choice(names)
        op = rng.random()
        if op < 0.5:
            kind = rng.randrange(4)
            if kind == 0:
                value = rng.randrange(-50, 500)
                lines.append(
                    f'print(patch.set_int("{name}",'
                    f"{nix_int(value)}));")
                entry = (2, 0, value)
            elif kind == 1:
                value = rng.choice([0.5, 1.5, -2.25, 3.0])
                lines.append(
                    f'print(patch.set_double("{name}",'
                    f"{value!r}));")
                entry = (2, 1, value)
            elif kind == 2:
                value = rng.random() < 0.5
                lines.append(
                    f'print(patch.set_bool("{name}",'
                    f"{'true' if value else 'false'}));")
                entry = (2, 2, value)
            else:
                value = rng.choice(
                    ["sara", "تهران", "x y", ""])
                lines.append(
                    f'print(patch.set_text("{name}",'
                    f"{nix_str(value)}));")
                entry = (2, 3, value)
            expected.append(
                "false" if name in model_patch
                else "true")
            set_entry(model_patch, name, entry)
        elif op < 0.65:
            state = rng.choice([0, 1])
            fn = "set_omit" if state == 0 else "set_clear"
            lines.append(f'print(patch.{fn}("{name}"));')
            expected.append(
                "false" if name in model_patch
                else "true")
            set_entry(model_patch, name, (state, 0, 0))
        elif op < 0.75:
            lines.append(
                f'print(patch.state_of("{name}"));'
                f'print(patch.kind_of("{name}"));')
            entry = model_patch.get(name)
            expected.append(str(entry[0]) if entry
                            else "-1")
            expected.append(
                str(entry[1])
                if entry and entry[0] == 2 else "-1")
        elif op < 0.85:
            # set a record field directly
            value = rng.randrange(0, 100)
            lines.append(
                f'print(rec.set_int("{name}",{value}));')
            expected.append(
                "false" if name in model_rec else "true")
            model_rec[name] = (2, 0, value)
        else:
            # apply patch to record, print JSON; the
            # patch itself is unchanged by apply_to
            lines.append(
                "let rec2=patch.apply_to(rec.clone());"
                "let j=rec2.to_json();"
                "print(j.to_string());")
            applied = dict(model_rec)
            for fname, (state, kind, value) in \
                    model_patch.items():
                if state == 1:
                    applied.pop(fname, None)
                elif state == 2:
                    applied[fname] = (state, kind, value)
            expected.append(json.dumps(
                {k: v[2] for k, v in applied.items()},
                ensure_ascii=False))
    lines.append("let j=patch.to_json();"
                 "print(j.to_string());")
    expected.append(json.dumps(
        {k: (None if v[0] == 1 else v[2])
         for k, v in model_patch.items() if v[0] != 0},
        ensure_ascii=False))
    run_trace(tmp, "field_patch", "\n".join(lines) + "\n",
              expected)
    total = len(expected)

    # merge / strict / JSON errors, hand cases
    lines = ['import "std/field_patch.nx";', HEX_HELPERS]
    expected = []
    lines.append(
        "let base=RecordPatch();"
        'let a=base.set_text("name","default");'
        'let b=base.set_int("age",1);'
        "let over=RecordPatch();"
        'let c=over.set_clear("age");'
        'let d=over.set_omit("name");'
        'let e=over.set_text("city","Qom");'
        "let merged=base.merge(move over);"
        "let j=merged.to_json();print(j.to_string());"
        "let rec=PatchRecord();"
        'let f=rec.set_text("name","sara");'
        'let g=rec.set_int("age",30);'
        "let rec2=merged.apply_to(move rec);"
        "let j2=rec2.to_json();print(j2.to_string());")
    expected.append(json.dumps(
        {"name": "default", "age": None, "city": "Qom"},
        ensure_ascii=False))
    expected.append(json.dumps(
        {"name": "default", "city": "Qom"},
        ensure_ascii=False))
    lines.append(
        "let p=RecordPatch();"
        'let a=p.set_clear("missing");'
        "let rec=PatchRecord();"
        "let r=p.apply_strict(rec.clone());"
        "print(r.unwrap_err());"
        "let p2=RecordPatch();"
        'let b=p2.set_text("age","old");'
        'let c=rec.set_int("age",30);'
        "let r2=p2.apply_strict(rec.clone());"
        "print(r2.unwrap_err());"
        "let p3=RecordPatch();"
        'let d=p3.set_int("age",31);'
        "let r3=p3.apply_strict(move rec);"
        "let rec3=r3.take();"
        "let j=rec3.to_json();print(j.to_string());")
    expected += ["1", "2", json.dumps({"age": 31})]
    json_cases = [
        ('{"a":null,"b":2,"c":"سلام","d":true,'
         '"e":1.5}', None),
        ('{"a":{"nested":1}}', 4),
        ('{"a":[1]}', 4),
        ('[1,2]', 5),
        ('{"a":}', 5),
        ('{}', None),
        ('{"a":1,"a":2}', None),
    ]
    for text, err in json_cases:
        lines.append(
            f"let r=RecordPatch.from_json("
            f"String.from({nix_str(text)}));"
            f"if r.is_err() {{print(r.unwrap_err());}}"
            f"if r.is_ok() {{let p=r.take();"
            f"let j=p.to_json();print(j.to_string());}}")
        if err is not None:
            expected.append(str(err))
        else:
            expected.append(json.dumps(
                json.loads(text), ensure_ascii=False))
    lines.append(
        'let r=PatchRecord.from_json(String.from('
        '"{\\"a\\":null}"));print(r.unwrap_err());'
        'let r2=PatchRecord.from_json(String.from('
        '"{\\"a\\":1}"));let rec=r2.take();'
        'let g=rec.get_int("a");let gv=g.take();'
        'print(gv.unwrap());'
        'let g2=rec.get_text("a");print(g2.unwrap_err());'
        'let g3=rec.get_int("zzz");let g3v=g3.take();'
        'print(g3v.is_none());')
    expected += ["3", "1", "2", "true"]
    run_trace(tmp, "field_patch_json",
              "\n".join(lines) + "\n", expected)
    return total + len(expected)


# ---------------- rejects + hello ----------------

def rejects_and_hello(tmp):
    # must-use Result cannot be discarded
    exe = None if build_rejected(tmp, "reject_mustuse",
                'import "std/utf16.nx";\n'
                'utf16_encode_le(String.from("a"));\n') \
        else True
    check("must-use Result discard rejected",
          exe is None)
    # move-only trie value: get() copy-out rejected
    exe = None if build_rejected(tmp, "reject_trie_get",
                'import "std/trie.nx";\n'
                'let t=Trie<String>();\n'
                'let o=t.get("k");\n') else True
    check("trie get on move-only V rejected",
          exe is None)
    exe = build(tmp, "hello", 'print("hello");\n',
                audit=False)
    if exe is not None:
        size = exe.stat().st_size
        check("hello 6120 bytes", size == 6120,
              f"size {size}")
        q = subprocess.run([str(exe)],
                           capture_output=True,
                           text=True, timeout=60, cwd=tmp)
        check("hello output",
              q.stdout.strip() == "hello", q.stdout)


def main():
    counts = {}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shutil.copytree(ROOT / "std", tmp / "std")
        counts["utf16"] = utf16_cases(tmp)
        counts["worklist"] = worklist_cases(tmp)
        counts["graph"] = graph_cases(tmp)
        counts["trie"] = trie_cases(tmp)
        counts["msgpack"] = msgpack_cases(tmp)
        counts["field_patch"] = field_patch_cases(tmp)
        rejects_and_hello(tmp)
    print(f"item13d: {helpers.checks} checks, "
          f"{len(helpers.failures)} failures; "
          + " ".join(f"{k}_lines={v}"
                     for k, v in counts.items())
          + f"; msgpack_pkg={MSGPACK_PKG}")
    return 1 if helpers.failures else 0


if __name__ == "__main__":
    sys.exit(main())
