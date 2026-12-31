#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate std/regex_unicode_tables.nx (item 13 tranche C).

Sources, all Unicode 15.0.0 to match std/unicode.nx:
  - General_Category ranges: Python unicodedata, asserted
    identical to perl Unicode::UCD prop_invmap.
  - Script ranges + value aliases and the derived binary
    properties Alphabetic/Uppercase/Lowercase/White_Space/
    ID_Start/ID_Continue/XID_Start/XID_Continue: perl
    Unicode::UCD prop_invmap (perl 5.38 ships UCD 15.0).
  - \\d \\w \\s codepoint sets: Python re itself (so the
    engine's perl classes are Python-exact by construction;
    \\w is alphanumeric+underscore, \\s includes U+001C-1F).
  - Simple case folding (CaseFolding C+S): single-codepoint
    casefold when it exists; otherwise, when the full fold
    is multi-codepoint but the simple lowercase mapping is
    a single different codepoint (the Greek ypogegrammeni
    S mappings, asserted below to be the only such case),
    that lowercase mapping; otherwise identity. Full
    foldings that expand (sharp s -> ss) are NOT simple
    folds and stay identity, as in RE2/Python re IGNORECASE.

Record formats (hex blobs, like std/unicode_tables.nx):
  category: 14 chars/record  lo(6) hi(6) cat_id(2)
  script:   14 chars/record  lo(6) hi(6) script_id(2)
  ranges:   12 chars/record  lo(6) hi(6)
  fold:     12 chars/record  cp(6) folded(6)   (fwd, by cp)
            12 chars/record  folded(6) cp(6)   (rev, by folded)
Name blobs are '|'-joined in id order.
"""
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "std" / "regex_unicode_tables.nx"

CATS_FULL = (
    "Lu Ll Lt Lm Lo Mn Mc Me Nd Nl No Pc Pd Ps Pe Pi Pf Po "
    "Sm Sc Sk So Zs Zl Zp Cc Cf Cs Co Cn").split()
assert len(CATS_FULL) == 30, CATS_FULL
_seen = {unicodedata.category(chr(cp)) for cp in range(0x110000)}
assert _seen == set(CATS_FULL), _seen
CAT_LONG = {
    "Lu": "Uppercase_Letter", "Ll": "Lowercase_Letter",
    "Lt": "Titlecase_Letter", "Lm": "Modifier_Letter",
    "Lo": "Other_Letter", "Mn": "Nonspacing_Mark",
    "Mc": "Spacing_Mark", "Me": "Enclosing_Mark",
    "Nd": "Decimal_Number", "Nl": "Letter_Number",
    "No": "Other_Number", "Pc": "Connector_Punctuation",
    "Pd": "Dash_Punctuation", "Ps": "Open_Punctuation",
    "Pe": "Close_Punctuation", "Pi": "Initial_Punctuation",
    "Pf": "Final_Punctuation", "Po": "Other_Punctuation",
    "Sm": "Math_Symbol", "Sc": "Currency_Symbol",
    "Sk": "Modifier_Symbol", "So": "Other_Symbol",
    "Zs": "Space_Separator", "Zl": "Line_Separator",
    "Zp": "Paragraph_Separator", "Cc": "Control",
    "Cf": "Format", "Cs": "Surrogate", "Co": "Private_Use",
    "Cn": "Unassigned",
}
assert set(CAT_LONG) == set(CATS_FULL)


def perl_dump():
    """Return dict prop -> (starts, values) plus script aliases."""
    script = r"""
use Unicode::UCD qw(prop_invmap prop_value_aliases);
for my $p (qw(General_Category Script Alphabetic Uppercase
              Lowercase White_Space ID_Start ID_Continue
              XID_Start XID_Continue)) {
    my @r = prop_invmap($p);
    print "PROP $p\n";
    for my $i (0 .. $#{$r[0]}) {
        print $r[0][$i], " ", $r[1][$i], "\n";
    }
    print "END\n";
}
my @r = prop_invmap("Script");
my %seen; $seen{$_} = 1 for @{$r[1]};
for my $s (sort keys %seen) {
    my @a = prop_value_aliases("Script", $s);
    print "ALIAS $s ", join("|", @a), "\n";
}
"""
    out = subprocess.run(["perl", "-e", script],
                         capture_output=True, text=True,
                         check=True).stdout
    props = {}
    aliases = {}
    current = None
    for line in out.splitlines():
        if line.startswith("PROP "):
            current = line[5:]
            props[current] = ([], [])
        elif line == "END":
            current = None
        elif line.startswith("ALIAS "):
            name, _, rest = line[6:].partition(" ")
            aliases[name] = rest.split("|")
        elif current:
            start, _, value = line.partition(" ")
            props[current][0].append(int(start))
            props[current][1].append(value)
    return props, aliases


def runs_from_starts(starts, values, keep=None):
    """prop_invmap starts -> [(lo, hi, value)] covering all."""
    # prop_invmap ends with a sentinel start at 0x110000.
    pairs = [(lo, v) for lo, v in zip(starts, values)
             if lo <= 0x10FFFF]
    starts = [lo for lo, _ in pairs]
    values = [v for _, v in pairs]
    runs = []
    for i, lo in enumerate(starts):
        hi = (starts[i + 1] - 1 if i + 1 < len(starts)
              else 0x10FFFF)
        if keep is None or values[i] in keep:
            runs.append((lo, hi, values[i]))
    return runs


def merge_ranges(pairs):
    out = []
    for lo, hi in sorted(pairs):
        if out and lo <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def hexblob(records):
    return "".join(records)


def main():
    assert unicodedata.unidata_version == "15.0.0", \
        unicodedata.unidata_version
    props, aliases = perl_dump()

    # --- category: Python runs, asserted == perl runs ---
    cat_id = {c: i for i, c in enumerate(CATS_FULL)}
    py_runs = []
    prev = None
    start = 0
    for cp in range(0x110000):
        cat = unicodedata.category(chr(cp))
        if cat != prev:
            if prev is not None:
                py_runs.append((start, cp - 1, prev))
            start, prev = cp, cat
    py_runs.append((start, 0x10FFFF, prev))
    perl_cat = runs_from_starts(*props["General_Category"])
    # perl uses long-ish value names? prop_invmap returns
    # short values for General_Category in perl 5.38; map
    # long names back if needed.
    long_to_short = {v: k for k, v in CAT_LONG.items()}
    perl_cat = [(lo, hi, long_to_short.get(v, v))
                for lo, hi, v in perl_cat]
    assert perl_cat == py_runs, (
        f"category mismatch perl {len(perl_cat)} "
        f"python {len(py_runs)}")
    cat_blob = hexblob(
        f"{lo:06x}{hi:06x}{cat_id[c]:02x}"
        for lo, hi, c in py_runs)

    # --- script ---
    script_runs = runs_from_starts(*props["Script"])
    script_names = sorted({v for _, _, v in script_runs})
    script_id = {s: i for i, s in enumerate(script_names)}
    assert len(script_names) <= 255
    script_blob = hexblob(
        f"{lo:06x}{hi:06x}{script_id[v]:02x}"
        for lo, hi, v in script_runs)
    # Alias blob parallel to script_names: first alias that
    # is not the long name itself (the 4-letter code).
    script_alias = []
    for name in script_names:
        cands = [a for a in aliases.get(name, [])
                 if a != name]
        script_alias.append(cands[0] if cands else "")

    # --- derived binary properties (Y ranges) ---
    derived = {}
    for prop in ["Alphabetic", "Uppercase", "Lowercase",
                 "White_Space", "ID_Start", "ID_Continue",
                 "XID_Start", "XID_Continue"]:
        runs = runs_from_starts(*props[prop], keep={"Y"})
        derived[prop] = merge_ranges(
            [(lo, hi) for lo, hi, _ in runs])

    # --- Python re perl classes ---
    perl_classes = {}
    for name, pat in [("digit", r"\d"), ("word", r"\w"),
                      ("space", r"\s")]:
        rx = re.compile(pat)
        pairs = []
        run_start = None
        for cp in range(0x110000):
            hit = rx.match(chr(cp)) is not None
            if hit and run_start is None:
                run_start = cp
            if not hit and run_start is not None:
                pairs.append((run_start, cp - 1))
                run_start = None
        if run_start is not None:
            pairs.append((run_start, 0x10FFFF))
        perl_classes[name] = pairs

    # --- simple case folding ---
    fold = {}
    greek_s = []
    for cp in range(0x110000):
        ch = chr(cp)
        folded = ch.casefold()
        if len(folded) == 1:
            target = ord(folded)
        else:
            lower = ch.lower()
            if len(lower) == 1 and ord(lower) != cp:
                target = ord(lower)
                greek_s.append(cp)
            else:
                target = cp
        if target != cp:
            fold[cp] = target
    assert all(cp == 0x1E9E or 0x1F80 <= cp <= 0x1FFF for cp in greek_s), \
        [hex(c) for c in greek_s]
    fold_fwd = hexblob(f"{cp:06x}{fold[cp]:06x}"
                       for cp in sorted(fold))
    fold_rev = hexblob(
        f"{fold[cp]:06x}{cp:06x}"
        for cp in sorted(fold, key=lambda c: (fold[c], c)))

    def range_blob(pairs):
        return hexblob(f"{lo:06x}{hi:06x}" for lo, hi in pairs)

    lines = []
    lines.append("// SPDX-License-Identifier: MIT")
    lines.append(
        "// GENERATED by tools/gen_regex_unicode_tables.py"
        " -- do not edit.")
    lines.append(
        "// Unicode 15.0.0 (matching std/unicode.nx):"
        " General_Category and")
    lines.append(
        "// Script ranges, derived properties, Python-re"
        " \\d\\w\\s sets and")
    lines.append(
        "// simple case folding for std/regex_unicode.nx."
        " Sources and")
    lines.append(
        "// record formats are documented in the generator.")
    lines.append(
        f"// category: {len(py_runs)} records x 14 chars;"
        f" script: {len(script_runs)}")
    lines.append(
        f"// records x 14 chars ({len(script_names)} scripts);"
        f" fold: {len(fold)} mappings")
    lines.append(
        f"// ({len(greek_s)} Greek S mappings);"
        f" word ranges {len(perl_classes['word'])},")
    lines.append(
        f"// digit ranges {len(perl_classes['digit'])},"
        f" space ranges {len(perl_classes['space'])}.")
    lines.append("")

    def emit_fn(name, blob):
        lines.append(f"function {name}():string {{")
        lines.append(f'    return "{blob}";')
        lines.append("}")
        # Length as a constant: len() on a blob is a
        # strlen over tens of KB, paid per table view.
        lines.append(f"function {name}_len():long long {{")
        lines.append(f"    return {len(blob)};")
        lines.append("}")

    emit_fn("ure_table_category", cat_blob)
    emit_fn("ure_table_script", script_blob)
    emit_fn("ure_table_fold_fwd", fold_fwd)
    emit_fn("ure_table_fold_rev", fold_rev)
    # One combined ranges blob, records (lo,hi,prop_id)
    # sorted by (prop_id, lo); offsets blob gives
    # start,count per prop id: 0 digit 1 word 2 space
    # 3 Alphabetic 4 Uppercase 5 Lowercase 6 White_Space
    # 7 ID_Start 8 ID_Continue 9 XID_Start 10 XID_Continue.
    range_props = [perl_classes["digit"],
                   perl_classes["word"],
                   perl_classes["space"],
                   derived["Alphabetic"],
                   derived["Uppercase"],
                   derived["Lowercase"],
                   derived["White_Space"],
                   derived["ID_Start"],
                   derived["ID_Continue"],
                   derived["XID_Start"],
                   derived["XID_Continue"]]
    combined = []
    offsets = []
    at = 0
    for pid, pairs in enumerate(range_props):
        offsets.append(f"{at},{len(pairs)}")
        at += len(pairs)
        combined.extend(
            f"{lo:06x}{hi:06x}{pid:02x}" for lo, hi in pairs)
    emit_fn("ure_table_ranges", "".join(combined))
    emit_fn("ure_ranges_offsets", ";".join(offsets))
    emit_fn("ure_category_names", "|".join(CATS_FULL))
    emit_fn("ure_category_long_names",
            "|".join(CAT_LONG[c] for c in CATS_FULL))
    emit_fn("ure_script_names", "|".join(script_names))
    emit_fn("ure_script_aliases", "|".join(script_alias))
    OUT.write_text("\n".join(lines) + "\n")
    print(f"wrote {OUT} {OUT.stat().st_size} bytes")
    print(f"category runs {len(py_runs)} script runs "
          f"{len(script_runs)} scripts {len(script_names)} "
          f"fold {len(fold)} greek_s {len(greek_s)}")
    for k, v in perl_classes.items():
        print(k, len(v), "ranges")
    for k, v in derived.items():
        print(k, len(v), "ranges")
    return 0


if __name__ == "__main__":
    sys.exit(main())
