#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 14 group B: simple derive + SoA columns.

tools/tooling/derive.py (wired as `nx derive`): no language
syntax change, no reflection (SEMANTICS S6.16). A
`// derive: eq, hash, clone, debug, json, cli` comment
before a struct/class generates ordinary checked-in Nox in
the same file (const methods for classes, free functions
for structs, JSON via std/json_codec.nx field specs, CLI
via std/cli.nx). Generated code is compiled and run with
the real compiler here; unsupported shapes must fail with
a located error and leave the file unchanged.

std/soa.nx: hand-written generic Column<T> / Soa2 / Soa3 /
Soa4 structure-of-arrays containers, differential-tested
against a Python row model over seeded operations.

Programs run via ./nxc-self --audit-heap, 0 live.
Standalone: coordinator wires the Makefile entry.
"""
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
sys.path.insert(0, str(ROOT / "tools"))
from tooling.derive import transform  # noqa: E402
from tooling.format import format_text  # noqa: E402
from tooling.lex import ToolError  # noqa: E402

checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def build_run(src_text, tag):
    src = ROOT / f"item14_{tag}_tmp.nx"
    exe = Path(tempfile.gettempdir()) / f"item14_{tag}_exe"
    src.write_text(src_text)
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    try:
        if exe.exists():
            exe.unlink()
        built = subprocess.run(
            [FRONTEND, "build", str(src), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=300, cwd=ROOT,
            env=env)
        if built.returncode != 0:
            return None, built
        ran = subprocess.run([str(exe)], capture_output=True,
                             text=True, timeout=60, cwd=ROOT,
                             env=env)
        return ran, built
    finally:
        src.unlink(missing_ok=True)
        if exe.exists():
            exe.unlink()


def expect_program(tag, model, main, expected_lines):
    generated, stats = transform(model + main, f"{tag}.nx")
    ran, built = build_run(generated, tag)
    check(f"{tag} compiles", ran is not None,
          (built.stdout + built.stderr)[:2000])
    if ran is None:
        return stats
    check(f"{tag} exit 0", ran.returncode == 0,
          ran.stderr[:2000])
    check(f"{tag} heap 0 live",
          "0 live blocks" in ran.stderr, ran.stderr[:500])
    got = ran.stdout.splitlines()
    check(f"{tag} exact stdout", got == expected_lines,
          f"got {got!r} want {expected_lines!r}")
    return stats


MODEL1 = r'''
// derive: eq, hash, clone, debug, json, cli
struct Point { x: int; y: int; }

// derive: eq, hash, clone, debug, json, cli
class User {
    public let name: string;
    public let age: int;
    public let score: double;
    public let active: bool;
    public let home: Point;
    public let tags: Vector<string>;
    public let nick: Option<string>;
    public constructor(name: string, age: int, score: double,
            active: bool, home: Point, tags: Vector<string>,
            nick: Option<string>) {
        self.name = name; self.age = age; self.score = score;
        self.active = active; self.home = home;
        self.tags = move tags; self.nick = move nick;
    }
}
'''

MAIN1 = r'''
let tags = Vector<string>();
tags.push("سلام");
tags.push("b");
let nick = Option<string>();
nick.replace("نیک");
let user = User("سلام", 30, 1.5, true, Point(3, 4), move tags,
                move nick);
let copy = user.clone();
print(user.hash() == copy.hash());
print(user.eq(move copy));
let other_tags = Vector<string>();
other_tags.push("سلام");
let no_nick = Option<string>();
let other = User("سلام", 30, 1.5, true, Point(3, 4),
                 move other_tags, move no_nick);
print(user.hash() != other.hash());
print(user.eq(move other));
let dbg = user.debug();
print(dbg.to_string());
let json = user.to_json();
print(json.is_ok());
let json_text = json.take();
print(json_text.to_string());
let back = user_from_json(json_text.to_string());
print(back.is_ok());
let back_user = back.take();
print(back_user.name);
print(back_user.age);
print(back_user.home.y);
print(back_user.tags.at(0));
print(back_user.nick.unwrap_or("none"));
let bad_unknown = user_from_json("{\"name\":\"x\",\"age\":1,\"score\":1.5,\"active\":true,\"home\":{\"x\":1,\"y\":2},\"tags\":[],\"zzz\":1}");
print(bad_unknown.is_err());
print(bad_unknown.unwrap_err());
let bad_missing = user_from_json("{\"name\":\"x\"}");
print(bad_missing.unwrap_err());
let bad_type = user_from_json("{\"name\":\"x\",\"age\":\"old\",\"score\":1.5,\"active\":true,\"home\":{\"x\":1,\"y\":2},\"tags\":[]}");
print(bad_type.unwrap_err());
print(point_eq(Point(1, 2), Point(1, 2)));
print(point_eq(Point(1, 2), Point(1, 3)));
print(point_hash(Point(1, 2)) == point_hash(Point(1, 2)));
print(point_hash(Point(1, 2)) != point_hash(Point(2, 1)));
let cloned_point = point_clone(Point(7, 8));
print(cloned_point.x + cloned_point.y);
let pdbg = point_debug(Point(1, 2));
print(pdbg.to_string());
let pjson = point_to_json(Point(1, 2));
let pjson_text = pjson.take();
print(pjson_text.to_string());
let pback = point_from_json("{\"x\":-5,\"y\":6}");
let pback_value = pback.take();
print(pback_value.x);
print(pback_value.y);
let esc_tags = Vector<string>();
let esc_nick = Option<string>();
let esc = User("a\"b\\c\nd", 1, 0.5, false, Point(0, 0),
               move esc_tags, move esc_nick);
let esc_dbg = esc.debug();
print(esc_dbg.to_string());
let app = user_cli_app("tool", "1.0", "demo");
let argv = Vector<String>();
argv.push(String.from("--name"));
argv.push(String.from("سلام"));
argv.push(String.from("--age"));
argv.push(String.from("41"));
argv.push(String.from("--score"));
argv.push(String.from("2.5"));
argv.push(String.from("--active"));
argv.push(String.from("--home-x"));
argv.push(String.from("7"));
argv.push(String.from("--home-y"));
argv.push(String.from("8"));
argv.push(String.from("--tags"));
argv.push(String.from("x"));
argv.push(String.from("--tags=y"));
argv.push(String.from("--nick"));
argv.push(String.from("نیک"));
let parsed = app.parse(move argv);
print(parsed.is_ok());
let cli_user = user_from_cli(parsed.take());
print(cli_user.is_ok());
let cu = cli_user.take();
print(cu.name);
print(cu.age);
print(cu.score);
print(cu.active);
print(cu.home.x);
print(cu.home.y);
print(cu.tags.length());
print(cu.tags.at(1));
print(cu.nick.unwrap_or("none"));
let app2 = user_cli_app("tool", "1.0", "demo");
let argv2 = Vector<String>();
argv2.push(String.from("--name"));
argv2.push(String.from("x"));
let parsed2 = app2.parse(move argv2);
print(parsed2.is_err());
print(parsed2.unwrap_err());
'''

EXPECTED1 = [
    "true", "true", "true", "false",
    'User { name: "سلام", age: 30, score: 1.5, active: true, '
    'home: Point { x: 3, y: 4 }, tags: ["سلام", "b"], '
    'nick: Some("نیک") }',
    "true",
    '{"name": "سلام", "age": 30, "score": 1.5, '
    '"active": true, "home": {"x": 3, "y": 4}, '
    '"tags": ["سلام", "b"], "nick": "نیک"}',
    "true", "سلام", "30", "4", "سلام", "نیک",
    "true", "4", "3", "2",
    "true", "false", "true", "true", "15",
    "Point { x: 1, y: 2 }",
    '{"x": 1, "y": 2}',
    "-5", "6",
    'User { name: "a\\"b\\\\c\\nd", age: 1, score: 0.5, '
    'active: false, home: Point { x: 0, y: 0 }, tags: [], '
    'nick: None }',
    "true", "true", "سلام", "41", "2.5", "true", "7", "8",
    "2", "y", "نیک",
    "true", "2",
]

MODEL2 = r'''
// derive: eq, hash, clone, debug, json, cli
struct Item { sku: string; qty: unsigned char; }

class Inner {
    public let v: int;
    public let label: string;
    public constructor(v: int, label: string) {
        self.v = v; self.label = label;
    }
}

// derive: eq, hash, clone, debug, json, cli
class Outer {
    public let inner: Inner;
    public let count: long long;
    public constructor(inner: Inner, count: long long) {
        self.inner = move inner; self.count = count;
    }
}

// derive: eq, hash, clone, debug, json
class Order {
    public let id: long long;
    public let title: String;
    public let items: Vector<Item>;
    public let note: Option<Item>;
    public let scores: Vector<int>;
    public let limit: Option<int>;
    public let ratio: float;
    public constructor(id: long long, title: String,
            items: Vector<Item>, note: Option<Item>,
            scores: Vector<int>, limit: Option<int>,
            ratio: float) {
        self.id = id; self.title = move title;
        self.items = move items; self.note = move note;
        self.scores = move scores; self.limit = move limit;
        self.ratio = ratio;
    }
}
'''

MAIN2 = r'''
print(item_eq(Item("a", 2), Item("a", 2)));
let idbg = item_debug(Item("سلام", 255));
print(idbg.to_string());
let ijson = item_to_json(Item("a", 2));
let ijson_text = ijson.take();
print(ijson_text.to_string());
let ibad = item_from_json("{\"sku\":\"a\",\"qty\":300}");
print(ibad.is_err());
print(ibad.unwrap_err());
let ineg = item_from_json("{\"sku\":\"a\",\"qty\":-1}");
print(ineg.unwrap_err());
let outer = Outer(Inner(5, "درون"), 9);
let outer_copy = outer.clone();
print(outer.hash() == outer_copy.hash());
print(outer.eq(move outer_copy));
let odbg = outer.debug();
print(odbg.to_string());
let ojson = outer.to_json();
let ojson_text = ojson.take();
print(ojson_text.to_string());
let oback = outer_from_json(ojson_text.to_string());
let oback_value = oback.take();
print(oback_value.inner.label);
print(oback_value.count);
let oapp = outer_cli_app("tool", "1.0", "demo");
let oargv = Vector<String>();
oargv.push(String.from("--inner-v"));
oargv.push(String.from("11"));
oargv.push(String.from("--inner-label"));
oargv.push(String.from("برچسب"));
oargv.push(String.from("--count"));
oargv.push(String.from("12"));
let oparsed = oapp.parse(move oargv);
print(oparsed.is_ok());
let ocli = outer_from_cli(oparsed.take());
let ocli_value = ocli.take();
print(ocli_value.inner.v);
print(ocli_value.inner.label);
print(ocli_value.count);
let items = Vector<Item>();
items.push(Item("a", 1));
items.push(Item("b", 2));
let note = Option<Item>();
note.replace(Item("n", 3));
let score_values = Vector<int>();
score_values.push(10);
score_values.push(20);
let limit = Option<int>();
limit.replace(99);
let order = Order(42, String.from("سفارش"), move items,
                  move note, move score_values, move limit,
                  0.5);
let order_copy = order.clone();
print(order.eq(move order_copy));
let order_dbg = order.debug();
print(order_dbg.to_string());
let order_json = order.to_json();
print(order_json.is_ok());
let order_text = order_json.take();
print(order_text.to_string());
let order_back = order_from_json(order_text.to_string());
print(order_back.is_ok());
let order_value = order_back.take();
let title_text = order_value.title.to_string();
print(title_text);
print(order_value.items.length());
let second_item = order_value.items.at(1);
print(second_item.sku);
print(order_value.note.is_some());
let note_value = order_value.note.unwrap();
print(note_value.qty);
print(order_value.scores.length());
print(order_value.scores.at(1));
print(order_value.limit.unwrap_or(0));
print(order_value.ratio);
'''

EXPECTED2 = [
    "true",
    'Item { sku: "سلام", qty: 255 }',
    '{"sku": "a", "qty": 2}',
    "true", "5", "5",
    "true", "true",
    'Outer { inner: Inner { v: 5, label: "درون" }, '
    'count: 9 }',
    '{"inner": {"v": 5, "label": "درون"}, "count": 9}',
    "درون", "9",
    "true", "11", "برچسب", "12",
    "true",
    'Order { id: 42, title: "سفارش", items: '
    '[Item { sku: "a", qty: 1 }, Item { sku: "b", qty: 2 }], '
    'note: Some(Item { sku: "n", qty: 3 }), '
    'scores: [10, 20], limit: Some(99), ratio: 0.5 }',
    "true",
    '{"id": 42, "title": "سفارش", "items": '
    '[{"sku": "a", "qty": 1}, {"sku": "b", "qty": 2}], '
    '"note": {"sku": "n", "qty": 3}, "scores": [10, 20], '
    '"limit": 99, "ratio": 0.5}',
    "true", "سفارش", "2", "b", "true", "3", "2", "20", "99",
    "0.5",
]


MODEL3 = r'''
// derive: eq, hash, clone, debug, json, cli
struct Metrics { total: unsigned long long; ratio: float; }

// derive: eq, debug, json
packed struct Wire { tag: unsigned char; value: unsigned int; }

// derive: eq, hash, clone, debug, json, cli
class Flags {
    public let verbose: bool;
    public let maybe: Option<bool>;
    public let levels: Vector<int>;
    public constructor(verbose: bool, maybe: Option<bool>,
            levels: Vector<int>) {
        self.verbose = verbose; self.maybe = move maybe;
        self.levels = move levels;
    }
}
'''

MAIN3 = r'''
print(metrics_hash(Metrics(5, -0.0)) ==
      metrics_hash(Metrics(5, 0.0)));
print(metrics_eq(Metrics(5, -0.0), Metrics(5, 0.0)));
let mdbg = metrics_debug(Metrics(5, 0.5));
print(mdbg.to_string());
let big = metrics_to_json(
    Metrics(18446744073709551615, 0.5));
print(big.is_err());
print(big.unwrap_err());
let small = metrics_to_json(Metrics(5, 0.5));
let small_text = small.take();
print(small_text.to_string());
let wdbg = wire_debug(Wire(1, 70000));
print(wdbg.to_string());
print(wire_eq(Wire(1, 2), Wire(1, 2)));
let wjson = wire_to_json(Wire(1, 70000));
let wjson_text = wjson.take();
print(wjson_text.to_string());
let wback = wire_from_json(wjson_text.to_string());
let wback_value = wback.take();
print(wback_value.value);
let fapp = flags_cli_app("tool", "1.0", "demo");
let fargv = Vector<String>();
fargv.push(String.from("--verbose"));
fargv.push(String.from("--maybe"));
fargv.push(String.from("false"));
fargv.push(String.from("--levels"));
fargv.push(String.from("1"));
fargv.push(String.from("--levels=-2"));
fargv.push(String.from("--levels"));
fargv.push(String.from("3"));
let fparsed = fapp.parse(move fargv);
print(fparsed.is_ok());
let fcli = flags_from_cli(fparsed.take());
print(fcli.is_ok());
let fvalue = fcli.take();
print(fvalue.verbose);
print(fvalue.maybe.is_some());
print(fvalue.maybe.unwrap());
print(fvalue.levels.length());
print(fvalue.levels.at(1));
let fjson = fvalue.to_json();
let fjson_text = fjson.take();
print(fjson_text.to_string());
let fback = flags_from_json(fjson_text.to_string());
let fback_value = fback.take();
print(fback_value.levels.at(2));
'''

EXPECTED3 = [
    "true", "true",
    "Metrics { total: 5, ratio: 0.5 }",
    "true", "5",
    '{"total": 5, "ratio": 0.5}',
    "Wire { tag: 1, value: 70000 }",
    "true",
    '{"tag": 1, "value": 70000}',
    "70000",
    "true", "true", "true", "true", "false", "3", "-2",
    '{"verbose": true, "maybe": false, '
    '"levels": [1, -2, 3]}',
    "3",
]


def negative_cases():
    cases = [
        ("unknown derive",
         "// derive: eq, teleport\nstruct P { x: int; }\n",
         "unknown derive"),
        ("duplicate derive",
         "// derive: eq, eq\nstruct P { x: int; }\n",
         "duplicate derive"),
        ("empty derive",
         "// derive:\nstruct P { x: int; }\n",
         "empty derive list"),
        ("duplicate annotation",
         "// derive: eq\n// derive: hash\n"
         "struct P { x: int; }\n",
         "duplicate annotation"),
        ("annotation not followed",
         "// derive: eq\nlet x = 1;\n",
         "not followed"),
        ("unsupported HashMap field",
         "import \"std/hashmap.nx\";\n// derive: eq\n"
         "class P { public let m: HashMap<string, int>; "
         "public constructor(m: HashMap<string, int>) "
         "{ self.m = move m; } }\n",
         "unsupported field type"),
        ("Vector<String> move-only element",
         "import \"std/string.nx\";\n// derive: eq\n"
         "class P { public let v: Vector<String>; "
         "public constructor(v: Vector<String>) "
         "{ self.v = move v; } }\n",
         "move-only"),
        ("Option<class> move-only element",
         "import \"std/string.nx\";\n"
         "class Q { public let x: int; "
         "public constructor(x: int) { self.x = x; } }\n"
         "// derive: eq\n"
         "class P { public let q: Option<Q>; "
         "public constructor(q: Option<Q>) "
         "{ self.q = move q; } }\n",
         "move-only"),
        ("private field",
         "// derive: eq\n"
         "class P { private let x: int; "
         "public constructor(x: int) { self.x = x; } }\n",
         "private"),
        ("generic struct",
         "// derive: eq\nstruct P<T> { x: T; }\n",
         "generic"),
        ("recursive type",
         "import \"std/string.nx\";\n// derive: eq\n"
         "class P { public let next: P; "
         "public constructor(next: P) "
         "{ self.next = move next; } }\n",
         "recursive"),
        ("enum derive",
         "// derive: eq\nenum State { Idle, Ready }\n",
         "enums are not supported"),
        ("constructor mismatch",
         "// derive: clone\n"
         "class P { public let x: int; public let y: int; "
         "public constructor(x: int) { self.x = x; "
         "self.y = 0; } }\n",
         "constructor of P"),
        ("existing method collision",
         "// derive: clone\n"
         "class P { public let x: int; "
         "public constructor(x: int) { self.x = x; } "
         "public const function clone(): P "
         "{ return P(self.x); } }\n",
         "already defines clone"),
        ("existing function collision",
         "// derive: eq\nstruct P { x: int; }\n"
         "function p_eq(value: P, other: P): bool "
         "{ return true; }\n",
         "already defined"),
        ("cli Vector<struct>",
         "import \"std/string.nx\";\n"
         "struct Item { sku: string; }\n"
         "// derive: cli\n"
         "class P { public let items: Vector<Item>; "
         "public constructor(items: Vector<Item>) "
         "{ self.items = move items; } }\n",
         "cli cannot flatten"),
        ("zero fields",
         "// derive: eq\nclass P { "
         "public constructor() { } }\n",
         "no fields"),
        ("unknown nested type",
         "// derive: eq\nstruct P { x: Missing; }\n",
         "unsupported field type"),
    ]
    for name, source, needle in cases:
        try:
            transform(source, "neg.nx")
            check(f"negative {name}", False, "no error raised")
        except ToolError as exc:
            rendered = exc.render()
            check(f"negative {name}",
                  needle in rendered
                  and rendered.startswith("neg.nx:"),
                  rendered)


def idempotence_and_format():
    source = MODEL1 + MAIN1
    once, stats = transform(source, "model.nx")
    twice, _ = transform(once, "model.nx")
    check("idempotent regeneration", once == twice)
    check("boilerplate stats",
          stats["types"] == 2
          and stats["annotation_lines"] == 2
          and stats["generated_lines"] > 200, str(stats))
    # Generated regions are formatter fixed points.
    lines = once.split("\n")
    regions = []
    current = None
    for line in lines:
        if "derive:begin" in line:
            current = []
        elif "derive:end" in line and current is not None:
            regions.append(current)
            current = None
        elif current is not None:
            current.append(line)
    check("generated regions present", len(regions) == 2,
          str(len(regions)))
    for pos, region in enumerate(regions):
        text = "\n".join(region) + "\n"
        if region and region[0].startswith("    "):
            wrapped = "class Fmt {\n" + text + "}\n"
            check(f"region {pos} formatter-clean",
                  format_text(wrapped, "fmt.nx") == wrapped)
        else:
            check(f"region {pos} formatter-clean",
                  format_text(text, "fmt.nx") == text)
    # nx derive wiring: --check stale then fresh.
    probe = ROOT / "item14_wire_tmp.nx"
    try:
        probe.write_text(MODEL1)
        stale = subprocess.run(
            [str(ROOT / "nx"), "derive", "--check", str(probe)],
            capture_output=True, text=True, cwd=ROOT, timeout=60)
        check("nx derive --check stale", stale.returncode == 1,
              stale.stdout + stale.stderr)
        ran = subprocess.run(
            [str(ROOT / "nx"), "derive", str(probe)],
            capture_output=True, text=True, cwd=ROOT, timeout=60)
        check("nx derive runs", ran.returncode == 0,
              ran.stdout + ran.stderr)
        fresh = subprocess.run(
            [str(ROOT / "nx"), "derive", "--check", str(probe)],
            capture_output=True, text=True, cwd=ROOT, timeout=60)
        check("nx derive --check fresh", fresh.returncode == 0,
              fresh.stdout + fresh.stderr)
    finally:
        probe.unlink(missing_ok=True)


def soa_differential():
    rng = random.Random(20261228)
    rows = []
    code = ['import "std/soa.nx";',
            "let table = Soa3<long long, long long, string>();"]
    expected = []
    words = ["سلام", "a", "b", "درون", "x"]
    ops = 0
    for step in range(300):
        action = rng.choice(
            ["push", "push", "push", "set", "remove",
             "swap_remove", "try_pop", "get", "clear"])
        if action == "push" or not rows:
            row = (rng.randint(-99, 99), rng.randint(0, 9),
                   rng.choice(words))
            rows.append(row)
            code.append(f'table.push({row[0]}, {row[1]}, '
                        f'"{row[2]}");')
        elif action == "set":
            i = rng.randrange(len(rows))
            col = rng.choice("abc")
            if col == "c":
                value = rng.choice(words)
                rows[i] = (rows[i][0], rows[i][1], value)
                code.append(f'table.set_c({i}, "{value}");')
            else:
                value = rng.randint(-99, 99)
                rows[i] = ((value, rows[i][1], rows[i][2])
                           if col == "a" else
                           (rows[i][0], value, rows[i][2]))
                code.append(f"table.set_{col}({i}, {value});")
        elif action == "remove":
            i = rng.randrange(len(rows))
            row = rows.pop(i)
            code.append(f"let removed{step} = "
                        f"table.remove({i});")
            code.append(f"print(removed{step}.a);")
            code.append(f"print(removed{step}.c);")
            expected += [str(row[0]), row[2]]
        elif action == "swap_remove":
            i = rng.randrange(len(rows))
            row = rows[i]
            rows[i] = rows[-1]
            rows.pop()
            code.append(f"let swapped{step} = "
                        f"table.swap_remove({i});")
            code.append(f"print(swapped{step}.b);")
            expected.append(str(row[1]))
        elif action == "try_pop":
            row = rows.pop()
            code.append(f"let popped{step} = table.try_pop();")
            code.append(f"print(popped{step}.is_some());")
            code.append(f"let prow{step} = "
                        f"popped{step}.unwrap();")
            code.append(f"print(prow{step}.a);")
            expected += ["true", str(row[0])]
        elif action == "get":
            i = rng.randrange(len(rows))
            code.append(f"print(table.get_a({i}));")
            code.append(f"print(table.get_c({i}));")
            expected += [str(rows[i][0]), rows[i][2]]
        elif action == "clear" and rng.random() < 0.3:
            rows = []
            code.append("table.clear();")
        ops += 1
    code.append("print(table.length());")
    expected.append(str(len(rows)))
    code.append("let col_a = table.column_a();")
    code.append("let sum_a: long long = 0;")
    code.append("for i in range(0, col_a.length()) "
                "{ sum_a = sum_a + col_a.at(i); }")
    code.append("print(sum_a);")
    expected.append(str(sum(r[0] for r in rows)))
    for i, row in enumerate(rows):
        code.append(f"print(table.get_a({i}));")
        code.append(f"print(table.get_b({i}));")
        code.append(f"print(table.get_c({i}));")
        expected += [str(row[0]), str(row[1]), row[2]]
    # Column / Soa2 / Soa4 smoke with exact values.
    code += [
        "let col = Column<double>();",
        "col.push(1.5); col.push(2.5);",
        "print(col.length());",
        "print(col.get(0) + col.get(1));",
        "col.set(0, 10.5);",
        "print(col.get(0));",
        "let pair = Soa2<long long, string>();",
        "print(pair.is_empty());",
        "let none_row = pair.try_pop();",
        "print(none_row.is_none());",
        'pair.push(7, "هفت");',
        "print(pair.get_b(0));",
        "let quad = Soa4<int, bool, double, string>();",
        'quad.push(1, true, 0.5, "q");',
        'quad.push(2, false, 1.5, "r");',
        "print(quad.length());",
        "print(quad.get_b(1));",
        "print(quad.get_c(0));",
        "quad.set_d(1, \"s\");",
        "print(quad.get_d(1));",
        "let qrow = quad.remove(0);",
        "print(qrow.a);",
        "print(quad.get_a(0));",
    ]
    expected += ["2", "4", "10.5", "true", "true", "هفت",
                 "2", "false", "0.5", "s", "1", "2"]
    ran, built = build_run("\n".join(code) + "\n", "soa")
    check("soa compiles", ran is not None,
          (built.stdout + built.stderr)[:2000])
    if ran is None:
        return
    check("soa exit 0", ran.returncode == 0, ran.stderr[:2000])
    check("soa heap 0 live", "0 live blocks" in ran.stderr,
          ran.stderr[:500])
    got = ran.stdout.splitlines()
    check(f"soa differential ({ops} ops)", got == expected,
          f"got {got[:20]!r} want {expected[:20]!r} "
          f"lens {len(got)}/{len(expected)}")


def main():
    stats1 = expect_program("user", MODEL1, MAIN1, EXPECTED1)
    stats2 = expect_program("order", MODEL2, MAIN2, EXPECTED2)
    stats3 = expect_program("flags", MODEL3, MAIN3, EXPECTED3)
    print(f"boilerplate: model1 {stats1}, model2 {stats2}, "
          f"model3 {stats3}")
    negative_cases()
    idempotence_and_format()
    soa_differential()
    print(f"item14_derive: {checks} checks, "
          f"{len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
