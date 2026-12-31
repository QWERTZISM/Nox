#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 25C differential harness: formal cache model
(formal/rocq/theories/Cache.v) against the real item-8 /
item-22 cache (tools/tooling/incremental.py Store,
tools/tooling/defcache.py).

Store cases: a hit only on byte-identical recorded inputs
(closure path/content, toolchain, flags, target, kind);
corrupt, torn, swapped, coherently forged and wrong-secret
entries are rejected and rebuilt (counted); a foreign secret
and an unavailable secret fail closed.

Defcache cases: SSA renumbering makes the same define
identical across programs (same sealed-unit key, a real hit),
quoted inline-asm registers are untouched, unreachable
defines are dropped and the live set is call-closed.
Constant-global renaming by content (item 26 fix): panic/
string globals are renamed to nixdef.g<content-hash> names,
so units referencing them are byte-identical across programs
whose numbering differs. Regression cases cover a genuine
self-reference, a mutually referencing pair, duplicate
contents (distinct suffixed names, never merged), a quoted
"@name" inside string data (not a reference), and an
external constant (keeps its name for linkage).
"""
import hashlib
import hmac
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from tooling.incremental import Store, canonical_key  # noqa: E402
from tooling.defcache import _Module, _normalize, _reachable, _units  # noqa: E402

checks = 0
failures = []
rejected = 0
rebuilt = 0
component_misses = 0


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(name)
        print(f"FAIL {name} {detail}")


BASE_INPUTS = {
    "reads": [["main.nx", "a" * 64], ["std/hashmap.nx", "b" * 64]],
    "toolchain": ["nxc-self", "c" * 64, "llvm-19.1.1"],
    "flags": ["-O2"],
    "extra": {"target": "x86_64-unknown-linux-gnu"},
}
PAYLOAD = b"sealed-object-bytes\x00\x01\x02"


def store_cases(tmp):
    global rejected, rebuilt, component_misses
    env = {"NIX_CACHE_KEY_FILE": str(tmp / "key")}
    store = Store(tmp / "cache", env=env)
    kind, inputs = "defobj", BASE_INPUTS
    key = canonical_key(kind, inputs)
    artifact = tmp / "cache" / (key + ".out")
    stamp = tmp / "cache" / (key + ".json")

    def fresh():
        for path in (artifact, stamp):
            if path.is_symlink() or path.exists():
                path.unlink()
        assert store.put(kind, inputs, PAYLOAD)
        assert store.get(kind, inputs) == PAYLOAD

    def expect_reject_rebuild(name):
        global rejected, rebuilt
        got = store.get(kind, inputs)
        check(name + " rejected", got is None, repr(got))
        if got is None:
            rejected += 1
        check(name + " rebuilt", bool(store.put(kind, inputs, PAYLOAD))
              and store.get(kind, inputs) == PAYLOAD)
        rebuilt += 1

    check("baseline miss", store.get(kind, inputs) is None)
    fresh()
    check("baseline hit", store.get(kind, inputs) == PAYLOAD)

    # Every recorded component is in the key: changing any one
    # misses, and the original entry still hits afterwards.
    variants = {
        "closure content": {**inputs, "reads":
                            [["main.nx", "d" * 64],
                             ["std/hashmap.nx", "b" * 64]]},
        "closure path": {**inputs, "reads":
                         [["other.nx", "a" * 64],
                          ["std/hashmap.nx", "b" * 64]]},
        "toolchain": {**inputs, "toolchain":
                      ["nxc-self", "e" * 64, "llvm-19.1.1"]},
        "flags": {**inputs, "flags": ["-O0"]},
        "target": {**inputs, "extra": {"target": "aarch64-linux-gnu"}},
    }
    for name, changed in variants.items():
        got = store.get(kind, changed)
        check(f"changed {name} misses", got is None)
        if got is None:
            component_misses += 1
    check("changed kind misses", store.get("check", inputs) is None)
    component_misses += 1
    check("original still hits after component misses",
          store.get(kind, inputs) == PAYLOAD)

    # Corruption / torn pairs / forgery: rejected, then rebuilt.
    fresh()
    data = bytearray(artifact.read_bytes())
    data[0] ^= 0xFF
    artifact.write_bytes(bytes(data))
    expect_reject_rebuild("payload byte flip")

    fresh()
    artifact.write_bytes(PAYLOAD[:-3])
    expect_reject_rebuild("payload truncated")

    fresh()
    other_inputs = {**inputs, "flags": ["-O3"]}
    store.put(kind, other_inputs, b"other-object")
    other_key = canonical_key(kind, other_inputs)
    artifact.write_bytes(
        (tmp / "cache" / (other_key + ".out")).read_bytes())
    expect_reject_rebuild("payload swapped from other entry")

    fresh()
    stamp.write_bytes(b"{not json")
    expect_reject_rebuild("manifest not json")

    fresh()
    artifact.unlink()
    expect_reject_rebuild("torn pair: payload missing")

    fresh()
    stamp.unlink()
    expect_reject_rebuild("torn pair: manifest missing")

    fresh()
    manifest = json.loads(stamp.read_text())
    artifact.write_bytes(b"evil-object")
    manifest["sha256"] = hashlib.sha256(b"evil-object").hexdigest()
    manifest["size"] = len(b"evil-object")
    stamp.write_text(json.dumps(manifest, sort_keys=True))
    expect_reject_rebuild("coherent forgery without secret")

    fresh()
    manifest = json.loads(stamp.read_text())
    artifact.write_bytes(b"evil-object")
    manifest["sha256"] = hashlib.sha256(b"evil-object").hexdigest()
    manifest["size"] = len(b"evil-object")
    body = {k: v for k, v in manifest.items() if k != "hmac"}
    manifest["hmac"] = hmac.new(
        b"x" * 32,
        json.dumps(body, sort_keys=True,
                   separators=(",", ":")).encode(),
        hashlib.sha256).hexdigest()
    stamp.write_text(json.dumps(manifest, sort_keys=True))
    expect_reject_rebuild("forgery sealed with wrong secret")

    for name, mutate in (
            ("manifest inputs tampered",
             lambda m: m["inputs"].update(flags=["-O0"])),
            ("manifest key tampered",
             lambda m: m.update(key="0" * 64)),
            ("manifest kind tampered",
             lambda m: m.update(kind="check")),
            ("manifest format tampered",
             lambda m: m.update(format=2)),
            ("manifest size tampered",
             lambda m: m.update(size=m["size"] + 1)),
            ("manifest digest tampered",
             lambda m: m.update(sha256="f" * 64))):
        fresh()
        manifest = json.loads(stamp.read_text())
        mutate(manifest)
        stamp.write_text(json.dumps(manifest, sort_keys=True))
        expect_reject_rebuild(name)

    fresh()
    target = tmp / "elsewhere.out"
    target.write_bytes(PAYLOAD)
    artifact.unlink()
    artifact.symlink_to(target)
    expect_reject_rebuild("payload replaced by symlink")

    # Foreign secret (cache restored from another user): miss,
    # never a delivered payload; the owner's entry still hits.
    fresh()
    foreign = Store(tmp / "cache",
                    env={"NIX_CACHE_KEY_FILE": str(tmp / "key2")})
    check("foreign secret misses", foreign.get(kind, inputs) is None)
    rejected += 1
    check("owner still hits after foreign miss",
          store.get(kind, inputs) == PAYLOAD)

    # Unavailable/corrupt secret: fail closed, cache disabled.
    bad_key = tmp / "badkey"
    bad_key.write_bytes(b"garbage")
    disabled = Store(tmp / "cache",
                     env={"NIX_CACHE_KEY_FILE": str(bad_key)})
    check("corrupt secret disables cache",
          disabled.get(kind, inputs) is None
          and disabled.put(kind, inputs, PAYLOAD) is None)


IR1 = """
target triple = "x86_64-unknown-linux-gnu"
@str6 = private constant [6 x i8] c"hello\\00"
@nix.panic.site17 = private constant [4 x i8] c"boom"
@counter = global i32 0
define hidden i32 @used(i32 %p330) {
  %p331 = add i32 %p330, 1
  %p332 = load i32, ptr @counter
  ret i32 %p331
}
define hidden i32 @unused(i32 %p9) {
  ret i32 99
}
define i32 @main() {
  %p400 = call i32 @used(i32 41)
  %p401 = ptrtoint ptr @str6 to i64
  %p402 = ptrtoint ptr @nix.panic.site17 to i64
  ret i32 %p400
}
"""

# Same program as another build would emit it: panic/string
# globals and SSA values numbered differently, same contents.
IR2 = (IR1.replace("@str6", "@str99")
          .replace("@nix.panic.site17", "@nix.panic.site3")
          .replace("%p330", "%p7").replace("%p331", "%p8")
          .replace("%p332", "%p10").replace("%p400", "%q1")
          .replace("%p401", "%q2").replace("%p402", "%q3"))


def defcache_cases(tmp):
    mod1, mod2 = _Module(IR1), _Module(IR2)
    live1, live2 = _reachable(mod1), _reachable(mod2)
    units1 = dict(_units(mod1, *live1))
    units2 = dict(_units(mod2, *live2))

    # SSA renumbering: the shared define is byte-identical
    # across programs, so its sealed-unit key is identical and
    # the second program really hits the first program's entry.
    check("SSA renumber: shared define identical",
          units1["def:used"] == units2["def:used"],
          units1["def:used"] + "---" + units2["def:used"])

    def unit_inputs(name, text):
        return {"unit": name,
                "ir": hashlib.sha256(text.encode()).hexdigest(),
                "triple": "x86_64-unknown-linux-gnu", "opt": 2,
                "backend": "llvm", "fingerprint": "fp", "v": 1}

    store = Store(tmp / "defcache",
                  env={"NIX_CACHE_KEY_FILE": str(tmp / "dkey")})
    store.put("defobj", unit_inputs("def:used", units1["def:used"]),
              b"used-object")
    check("cross-program sealed unit hit",
          store.get("defobj",
                    unit_inputs("def:used", units2["def:used"]))
          == b"used-object")

    # Renumbering is injective on the renamed locals and never
    # touches quoted text (inline-asm registers, format strings).
    renamed = _normalize(
        '%p1 = add i32 %p2, %p10\n%q7 = add i32 %p1, 1\n'
        '%p9 = call i32 asm "mov %xmm0, %eax", "=r"()\n')
    check("SSA renumber injective, quotes untouched",
          renamed == '%v0 = add i32 %v1, %v2\n'
                     '%v3 = add i32 %v0, 1\n'
                     '%v4 = call i32 asm "mov %xmm0, %eax", "=r"()\n',
          repr(renamed))
    labelled = _normalize("%p5 = add i32 1, 2\nbb9:\n"
                          "  br label %bb9\n")
    check("label renumber consistent with reference",
          labelled == "%v0 = add i32 1, 2\nv1:\n"
                      "  br label %v1\n", repr(labelled))

    # Constant-global renaming by content (item 26): both
    # panic/string globals renamed, so the main units are now
    # byte-identical across the renumbered programs and share
    # a sealed-unit key.
    renamed_globals = [name for name in mod1.globals
                       if name.startswith("nixdef.g")]
    print(f"defcache: constant globals renamed by content: "
          f"{len(renamed_globals)}/2 "
          f"(names now {sorted(mod1.globals)})")
    check("global renaming renames 2/2 panic/string globals",
          len(renamed_globals) == 2
          and set(mod1.globals) == set(mod2.globals))
    check("mutable global keeps its name and stays live",
          "counter" in mod1.globals and "counter" in live1[1])
    check("main units identical after global renaming",
          units1["def:main"] == units2["def:main"],
          units1["def:main"] + "---" + units2["def:main"])
    check("main unit keys equal (cross-program hit)",
          canonical_key("defobj",
                        unit_inputs("def:main", units1["def:main"]))
          == canonical_key("defobj",
                           unit_inputs("def:main",
                                       units2["def:main"])))

    # Item 26 edge cases: genuine self-reference, mutual
    # cycle, duplicate contents, quoted "@name" data, and an
    # external constant. A renumbered twin must produce
    # identical units.
    edge = (
        'target triple = "x86_64-unknown-linux-gnu"\n'
        '@str6 = private constant [6 x i8] c"hello\\00"\n'
        '@str7 = private constant [6 x i8] c"hello\\00"\n'
        '@site = private constant {ptr,i64} '
        '{ptr @str6, i64 3}\n'
        '@selfy = private constant ptr @selfy\n'
        '@mut1 = private constant ptr @mut2\n'
        '@mut2 = private constant {ptr,i64} '
        '{ptr @mut1, i64 1}\n'
        '@quoted = private constant [8 x i8] '
        'c"@str6\\00\\00\\00"\n'
        '@extc = external constant i32\n'
        'define i32 @main() {\n'
        '  %p1 = ptrtoint ptr @str6 to i64\n'
        '  %p2 = ptrtoint ptr @str7 to i64\n'
        '  %p3 = ptrtoint ptr @site to i64\n'
        '  %p4 = ptrtoint ptr @selfy to i64\n'
        '  %p5 = ptrtoint ptr @mut1 to i64\n'
        '  %p6 = ptrtoint ptr @quoted to i64\n'
        '  %p7 = load i32, ptr @extc\n'
        '  ret i32 0\n}\n')
    twin = (edge.replace("@str6", "@str99")
                .replace("@str7", "@str100")
                .replace("@site", "@nix.panic.site3")
                .replace("@selfy", "@loop9")
                .replace("@mut1", "@x1")
                .replace("@mut2", "@x2")
                .replace("@quoted", "@q5")
                .replace('c"@str99', 'c"@str6'))
    emod, tmod = _Module(edge), _Module(twin)
    eunits = dict(_units(emod, *_reachable(emod)))
    tunits = dict(_units(tmod, *_reachable(tmod)))
    check("self/mutual-cycle constants renamed, twin identical",
          eunits == tunits
          and set(emod.globals) == set(tmod.globals),
          f"{sorted(emod.globals)} vs {sorted(tmod.globals)}")
    dupes = [n for n in emod.globals if n.endswith(".1")]
    check("duplicate contents keep distinct suffixed names",
          len(dupes) == 1
          and sum(1 for line in emod.globals.values()
                  if 'c"hello\\00"' in line) == 2)
    check("quoted @name data untouched, external keeps name",
          any('c"@str6\\00\\00\\00"' in line
              for line in emod.globals.values())
          and "extc" in emod.globals)

    # Unreachable-define dropping: unused is gone, the live
    # set is closed under define/global references.
    live_defs, live_globals = live1
    check("unreachable define dropped",
          "unused" not in live_defs
          and "def:unused" not in units1
          and live_defs == {"main", "used"})
    closed = True
    for name in live_defs:
        for ref in mod1.refs("\n".join(mod1.defines[name])):
            if ref in mod1.defines and ref not in live_defs:
                closed = False
            if ref in mod1.globals and ref not in live_globals:
                closed = False
    check("live set closed under references", closed)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        store_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        defcache_cases(Path(tmp))
    print(f"item25c_cache: {checks} checks, {len(failures)} failures; "
          f"component misses {component_misses}, "
          f"tampered entries rejected {rejected}, "
          f"rebuilt {rebuilt}")
    if failures:
        print("failures:", failures)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
