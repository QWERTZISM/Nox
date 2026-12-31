#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate std/unicode_tables.nx and
std/unicode_collate_tables.nx (tranche C, 0.122).

Sources (recorded in the generated headers):
  * Case mappings (lower/upper/casefold/title, full mappings):
    Python stdlib unicodedata (str.lower/upper/casefold/title
    per codepoint; the title table is the per-codepoint full
    titlecase mapping -- digraphs such as U+01C6 -> U+01C5,
    U+00DF -> "Ss", U+FB00 -> "Ff" -- and std/unicode.nx
    combines it with the lower table and the Cased ranges to
    reproduce Python str.title() word state).
  * Normalization (NFD/NFKD decomposition, canonical combining
    class, primary composition): Python unicodedata
    (normalize/decomposition/combining per codepoint). The
    composition table is derived, not copied: a pair (a, b)
    composes to c iff c's canonical decomposition is exactly
    [a, b] and unicodedata.normalize("NFC", a+b) == c, which
    is exactly the Full_Composition_Exclusion filter. Hangul
    decomposition/composition is algorithmic in std/unicode.nx
    and excluded from the blobs; asserted here for every
    syllable.
  * Grapheme_Cluster_Break ranges (incl. Extended_Pictographic,
    which perl's UCD folds into the GCB invmap as ExtPict_XX):
    perl Unicode::UCD prop_invmap. Python's unicodedata does not
    expose Grapheme_Cluster_Break, so without perl this script
    falls back to a category-derived approximation and says so
    in the generated header (never silently).
  * Indic_Conjunct_Break ranges (GB9c, Unicode 15.1) and the
    DUCET collation table (UTS #10 root): the local UCD data
    files DerivedCoreProperties.txt and allkeys.txt, found in
    $UNICODE_DATA_DIR or /usr/share/unicode (Debian
    unicode-data). Perl/Python here are Unicode 15.0 and do
    not carry InCB or a current DUCET, so there is no honest
    fallback for these two: generation fails loudly if the
    files are absent rather than emitting stale or
    approximate tables. The generated .nx tables are in the
    tree; only regeneration needs the data files.

Hangul L/V/T/LV/LVT classes are algorithmic in std/unicode.nx
and are excluded from the range blob; the generator asserts the
algorithm against the perl ranges when perl is present.

Record formats (hex-encoded blobs, big-endian fields):
  *_single: 6 bytes  cp:3, delta:3 (signed 24-bit, out = cp+delta)
  *_multi:  12 bytes cp:3, out1:3, out2:3, out3:3 (0xFFFFFF =
            absent; full mappings are at most 3 codepoints)
  grapheme: 7 bytes  start:3, end:3, class:1
            class ids: 1 CR, 2 LF, 3 Control, 4 Extend, 5 ZWJ,
            6 Regional_Indicator, 7 Prepend, 8 SpacingMark,
            14 Extended_Pictographic (GCB Other). 0 = Other
            (default, not stored); 9-13 Hangul, algorithmic.
  cased / case_ignorable: 6 bytes start:3, end:3 (Final_Sigma
            context for lowercasing U+03A3 and the titlecase
            previous-is-cased state, from perl UCD).
  nfd/nfkd_index: 6 bytes cp:3, packed:3 where
            packed = data_offset*32 + count (count <= 18);
            the fully expanded decomposition of cp is
            data[data_offset .. data_offset+count].
  nfd/nfkd_data: 3 bytes per output codepoint, concatenated
            in index order. Only codepoints whose expanded
            decomposition differs from themselves are stored
            (Hangul syllables excluded, algorithmic).
  ccc_ranges: 7 bytes start:3, end:3, ccc:1 (only ccc != 0).
  composition: 9 bytes first:3, second:3, result:3, sorted
            by (first, second); Hangul pairs excluded.
  incb_ranges: 7 bytes start:3, end:3, value:1 (1 Consonant,
            2 Linker, 3 Extend; 0 None is the default).

Collation records (std/unicode_collate_tables.nx, DUCET):
  collate_runs: 11 bytes start:3, end:3, primary:2,
            secondary:2, tertiary:1 (tertiary | 0x80 if the
            collation element is variable-weighted). A run
            covers consecutive codepoints whose single
            collation element has consecutive primary weights
            (or all-zero weights) and equal secondary/
            tertiary/variable flag; this compresses the CJK
            and alphabet blocks. Sorted by start.
  collate_multi_index: 6 bytes cp:3, packed:3
            (ce_offset*32 + ce_count) for single codepoints
            with more than one collation element (expansions).
  collate_contractions: 12 bytes cp1:3, cp2:3, cp3:3
            (0xFFFFFF = absent, two-codepoint contraction),
            packed:3 as above. Sorted by (cp1, cp2, cp3).
  collate_ces: 5 bytes per collation element: primary:2,
            secondary:2, tertiary:1 (| 0x80 if variable),
            concatenated in multi-index then contraction
            order; offsets are in collation-element units.
Implicit weights (CJK, Tangut/Nushu/Khitan, unassigned) are
algorithmic in std/unicode_collate.nx; the generator asserts
the allkeys @implicitweights lines match the ranges coded
there, so a DUCET update that changes them fails loudly.
"""
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "std" / "unicode_tables.nx"
COLLATE_OUT = ROOT / "std" / "unicode_collate_tables.nx"

CLASS_ID = {
    "CR": 1, "LF": 2, "Control": 3, "Extend": 4, "ZWJ": 5,
    "Regional_Indicator": 6, "Prepend": 7, "SpacingMark": 8,
    "ExtPict_XX": 14,
}
HANGUL = {"L", "V", "T", "LV", "LVT"}


def case_tables(kind):
    single, multi = [], []
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        out = getattr(chr(cp), kind)()
        if out == chr(cp):
            continue
        if len(out) == 1:
            single.append((cp, ord(out) - cp))
        else:
            assert len(out) <= 3, (kind, hex(cp), out)
            multi.append((cp, [ord(c) for c in out]))
    return single, multi


def hangul_class(cp):
    if 0x1100 <= cp <= 0x115F or 0xA960 <= cp <= 0xA97C:
        return "L"
    if 0x1160 <= cp <= 0x11A7 or 0xD7B0 <= cp <= 0xD7C6:
        return "V"
    if 0x11A8 <= cp <= 0x11FF or 0xD7CB <= cp <= 0xD7FB:
        return "T"
    if 0xAC00 <= cp <= 0xD7A3:
        return "LV" if (cp - 0xAC00) % 28 == 0 else "LVT"
    return None


def grapheme_ranges_perl():
    """Return (ranges, version) or None if perl UCD is absent.

    ranges: list of (start, end, class_name), Other excluded.
    """
    script = r"""
use Unicode::UCD;
print Unicode::UCD::UnicodeVersion(), "\n";
my ($starts, $values, $default) =
    Unicode::UCD::prop_invmap("Grapheme_Cluster_Break");
for my $i (0 .. $#$starts) {
    my $end = $i < $#$starts ? $starts->[$i + 1] - 1 : 0x10FFFF;
    printf "%X %X %s\n", $starts->[$i], $end, $values->[$i];
}
"""
    try:
        r = subprocess.run(["perl", "-e", script], capture_output=True,
                           text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    lines = r.stdout.splitlines()
    version = lines[0].strip()
    ranges = []
    for line in lines[1:]:
        start, end, name = line.split()
        start, end = int(start, 16), int(end, 16)
        if name in HANGUL:
            for cp in (start, end, (start + end) // 2):
                assert hangul_class(cp) == name, (hex(cp), name)
            continue
        if name == "Other":
            assert hangul_class(start) is None
            continue
        assert name in CLASS_ID, name
        ranges.append((start, end, name))
    # Merge adjacent ranges of the same class.
    merged = []
    for start, end, name in ranges:
        if merged and merged[-1][2] == name and merged[-1][1] + 1 == start:
            merged[-1] = (merged[-1][0], end, name)
        else:
            merged.append((start, end, name))
    return merged, version


def property_ranges_perl(prop):
    """(ranges, version) for a binary property, or None."""
    script = r"""
use Unicode::UCD;
print Unicode::UCD::UnicodeVersion(), "\n";
my ($starts, $values, $default) =
    Unicode::UCD::prop_invmap($ARGV[0]);
for my $i (0 .. $#$starts) {
    next unless $values->[$i] eq "Y";
    my $end = $i < $#$starts ? $starts->[$i + 1] - 1 : 0x10FFFF;
    printf "%X %X\n", $starts->[$i], $end;
}
"""
    try:
        r = subprocess.run(["perl", "-e", script, prop],
                           capture_output=True, text=True,
                           timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    lines = r.stdout.splitlines()
    ranges = []
    for line in lines[1:]:
        start, end = line.split()
        start, end = int(start, 16), int(end, 16)
        if ranges and ranges[-1][1] + 1 == start:
            ranges[-1] = (ranges[-1][0], end)
        else:
            ranges.append((start, end))
    return ranges, lines[0].strip()


def property_ranges_fallback(prop):
    """Category-derived approximation (documented, lossy)."""
    def member(cp):
        cat = unicodedata.category(chr(cp))
        if prop == "Cased":
            return cat in ("Lu", "Ll", "Lt")
        return cat in ("Mn", "Me", "Cf", "Lm", "Sk") or cp in (
            0x0027, 0x002E, 0x00B7, 0x0387, 0x05F3, 0x05F4,
            0x2019, 0x2024, 0xFE52, 0xFE55, 0xFF07, 0xFF0E)

    ranges, start = [], None
    for cp in range(0x110001):
        ok = cp < 0x110000 and not 0xD800 <= cp <= 0xDFFF \
            and member(cp)
        if ok and start is None:
            start = cp
        if not ok and start is not None:
            ranges.append((start, cp - 1))
            start = None
    return ranges


def grapheme_ranges_fallback():
    """Category-derived approximation (documented, lossy).

    Extend ~= Mn/Me + ZWNJ + tag chars + skin tones;
    SpacingMark ~= Mc; Control ~= Cc/Cf/Zl/Zp minus ZWJ/ZWNJ;
    Prepend/Extended_Pictographic: small explicit sets only.
    """
    def classify(cp):
        if cp == 0x0D:
            return "CR"
        if cp == 0x0A:
            return "LF"
        if cp == 0x200D:
            return "ZWJ"
        if 0x1F1E6 <= cp <= 0x1F1FF:
            return "Regional_Indicator"
        if cp in (0x0600, 0x0601, 0x0602, 0x0603, 0x0604, 0x0605,
                  0x06DD, 0x070F, 0x08E2, 0x0D4E, 0x110BD, 0x110CD):
            return "Prepend"
        if (cp == 0x200C or 0xE0020 <= cp <= 0xE007F
                or 0x1F3FB <= cp <= 0x1F3FF):
            return "Extend"
        cat = unicodedata.category(chr(cp))
        if cat in ("Mn", "Me"):
            return "Extend"
        if cat == "Mc":
            return "SpacingMark"
        if cat in ("Cc", "Cf", "Zl", "Zp"):
            return "Control"
        if cat == "So" or 0x1F000 <= cp <= 0x1FAFF:
            return "ExtPict_XX"
        return None

    ranges, start, cur = [], None, None
    for cp in range(0x110001):
        name = None
        if cp < 0x110000 and not 0xD800 <= cp <= 0xDFFF \
                and hangul_class(cp) is None:
            name = classify(cp)
        if name != cur:
            if cur is not None:
                ranges.append((start, cp - 1, cur))
            start, cur = cp, name
    return ranges


def blob_fn(name, data, comment):
    hexs = data.hex()
    lines = [f"// {comment}",
             f"function {name}():string {{"]
    # Adjacent-literal concatenation is not assumed; emit one
    # literal per function, wrapped only in the source by
    # keeping lines long (generated table, not hand style).
    lines.append(f'    return "{hexs}";')
    lines.append("}")
    return lines


def hangul_decompose(cp):
    """(L, V, T-or-0) for a Hangul syllable, else None."""
    if not 0xAC00 <= cp <= 0xD7A3:
        return None
    index = cp - 0xAC00
    lead = 0x1100 + index // 588
    vowel = 0x1161 + (index % 588) // 28
    tail = index % 28
    return lead, vowel, 0x11A7 + tail if tail else 0


def normalization_tables():
    """(tables, counts) for NFD/NFKD/CCC/composition.

    Decomposition rows are the fully expanded form
    (unicodedata.normalize per codepoint), so the .nx side
    needs no recursion: decompose each codepoint, canonically
    reorder, and (for NFC/NFKC) compose. Self-checks assert
    the Hangul algorithm and the composition derivation
    against unicodedata before anything is emitted."""
    tables, counts = {}, {}
    for form in ("NFD", "NFKD"):
        rows = []
        for cp in range(0x110000):
            if 0xD800 <= cp <= 0xDFFF:
                continue
            if hangul_decompose(cp) is not None:
                continue
            out = unicodedata.normalize(form, chr(cp))
            if out != chr(cp):
                rows.append((cp, [ord(c) for c in out]))
        index_buf, data_buf = bytearray(), bytearray()
        offset = 0
        for cp, outs in rows:
            assert 1 <= len(outs) <= 18, (form, hex(cp), outs)
            assert offset < 0x80000, (form, offset)
            index_buf += cp.to_bytes(3, "big")
            index_buf += (offset * 32 + len(outs)).to_bytes(
                3, "big")
            for out_cp in outs:
                data_buf += out_cp.to_bytes(3, "big")
            offset += len(outs)
        name = form.lower()
        tables[f"uni_table_{name}_index"] = (
            bytes(index_buf),
            f"{form} decomposition index: {len(rows)} records "
            f"x 6 bytes (cp, data_offset*32+count). Hangul "
            f"syllables are algorithmic, not stored.")
        tables[f"uni_table_{name}_data"] = (
            bytes(data_buf),
            f"{form} decomposition data: {offset} codepoints "
            f"x 3 bytes, in index order.")
        counts[form] = (len(rows), offset)
    # Hangul algorithm vs unicodedata, every syllable.
    for cp in range(0xAC00, 0xD7A4):
        lead, vowel, tail = hangul_decompose(cp)
        parts = [lead, vowel] + ([tail] if tail else [])
        assert unicodedata.normalize("NFD", chr(cp)) == \
            "".join(map(chr, parts)), hex(cp)
        assert unicodedata.normalize(
            "NFC", "".join(map(chr, parts))) == chr(cp), hex(cp)
    # Canonical combining class ranges (ccc != 0 only).
    ranges = []
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        ccc = unicodedata.combining(chr(cp))
        if not ccc:
            continue
        assert ccc <= 255
        if ranges and ranges[-1][1] + 1 == cp \
                and ranges[-1][2] == ccc:
            ranges[-1] = (ranges[-1][0], cp, ccc)
        else:
            ranges.append((cp, cp, ccc))
    buf = bytearray()
    for start, end, ccc in ranges:
        buf += start.to_bytes(3, "big")
        buf += end.to_bytes(3, "big")
        buf += bytes([ccc])
    tables["uni_table_ccc_ranges"] = (
        bytes(buf),
        f"Canonical combining class ranges: {len(ranges)} "
        f"records x 7 bytes (start, end, ccc). ccc=0 (starters "
        f"and unassigned) is the default, not stored.")
    counts["ccc"] = len(ranges)
    # Primary composition pairs, derived (see module docstring).
    pairs = []
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        decomp = unicodedata.decomposition(chr(cp))
        parts = decomp.split()
        if len(parts) != 2 or parts[0].startswith("<"):
            continue
        first, second = (int(x, 16) for x in parts)
        pair_text = chr(first) + chr(second)
        if unicodedata.normalize("NFC", pair_text) == chr(cp):
            pairs.append((first, second, cp))
        else:
            # Composition-excluded: NFC must not produce cp.
            assert unicodedata.normalize(
                "NFC", pair_text) != chr(cp)
    pairs.sort()
    assert len(pairs) == len({(a, b) for a, b, _ in pairs})
    buf = bytearray()
    for first, second, result in pairs:
        buf += first.to_bytes(3, "big")
        buf += second.to_bytes(3, "big")
        buf += result.to_bytes(3, "big")
    tables["uni_table_composition"] = (
        bytes(buf),
        f"Primary composition pairs: {len(pairs)} records "
        f"x 9 bytes (first, second, result), sorted by "
        f"(first, second). Hangul composition is algorithmic.")
    counts["composition"] = len(pairs)
    return tables, counts


def ucd_file(name):
    """Locate a local UCD data file or fail loudly."""
    candidates = []
    env_dir = os.environ.get("UNICODE_DATA_DIR")
    if env_dir:
        candidates.append(Path(env_dir) / name)
    candidates.append(Path("/usr/share/unicode") / name)
    for path in candidates:
        if path.is_file():
            return path
    raise SystemExit(
        f"gen_unicode_tables: {name} not found in "
        f"$UNICODE_DATA_DIR or /usr/share/unicode; "
        f"Indic_Conjunct_Break (15.1) and DUCET collation "
        f"tables cannot be generated without the UCD data "
        f"files (install unicode-data or set "
        f"UNICODE_DATA_DIR). Refusing to emit stale or "
        f"approximate tables.")


INCB_ID = {"Consonant": 1, "Linker": 2, "Extend": 3}


def incb_ranges():
    """(ranges, version) for Indic_Conjunct_Break.

    ranges: list of (start, end, value_name), None excluded,
    adjacent equal values merged."""
    path = ucd_file("DerivedCoreProperties.txt")
    version = "unknown"
    ranges = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# DerivedCoreProperties-"):
            version = line.split("-", 1)[1].split(".txt")[0]
        parts = [p.strip()
                 for p in line.split("#")[0].split(";")]
        if len(parts) != 3 or parts[1] != "InCB":
            continue
        rng, value = parts[0], parts[2]
        assert value in INCB_ID, (rng, value)
        if ".." in rng:
            start, end = (int(x, 16) for x in rng.split(".."))
        else:
            start = end = int(rng, 16)
        ranges.append((start, end, value))
    assert ranges, "no InCB ranges parsed"
    ranges.sort()
    merged = []
    for start, end, value in ranges:
        if merged and merged[-1][2] == value \
                and merged[-1][1] + 1 == start:
            merged[-1] = (merged[-1][0], end, value)
        else:
            merged.append((start, end, value))
    # Known examples (UAX #29 GB9c): Devanagari ka/virama/ssa,
    # ZWJ is InCB Extend, ASCII is None.
    def value_of(cp):
        for start, end, value in merged:
            if start <= cp <= end:
                return value
        return "None"
    assert value_of(0x0915) == "Consonant"
    assert value_of(0x094D) == "Linker"
    assert value_of(0x0937) == "Consonant"
    assert value_of(0x200D) == "Extend"
    assert value_of(0x0041) == "None"
    return merged, version


# @implicitweights ranges coded in std/unicode_collate.nx;
# generation fails if a future allkeys.txt changes them.
EXPECTED_IMPLICIT = [
    (0x17000, 0x18AFF, 0xFB00),
    (0x18D00, 0x18D8F, 0xFB00),
    (0x1B170, 0x1B2FF, 0xFB01),
    (0x18B00, 0x18CFF, 0xFB02),
]


def collation_tables():
    """(tables, counts, version) for the DUCET root table.

    Parses allkeys.txt, splits entries into run-compressed
    single-CE singles, multi-CE singles (expansions) and
    contractions, then round-trip-verifies the encoding by
    decoding it back and comparing every entry."""
    path = ucd_file("allkeys.txt")
    version = "unknown"
    implicit = []
    entries = []  # (cps tuple, [(variable, p, s, t), ...])
    ce_re = re.compile(r"\[([.*])(\w+)\.(\w+)\.(\w+)\]")
    for line in path.read_text(encoding="utf-8").splitlines():
        body = line.split("#")[0].strip()
        if not body:
            continue
        if body.startswith("@version"):
            version = body.split()[1]
            continue
        if body.startswith("@implicitweights"):
            # "@implicitweights 17000..18AFF; FB00"
            rng = body.split()[1].rstrip(";")
            base = body.split()[2]
            start, end = (int(x, 16) for x in rng.split(".."))
            implicit.append((start, end, int(base, 16)))
            continue
        assert not body.startswith("@"), body
        left, right = body.split(";")
        cps = tuple(int(x, 16) for x in left.split())
        ces = [(m[0] == "*", int(m[1], 16), int(m[2], 16),
                int(m[3], 16)) for m in ce_re.findall(right)]
        assert 1 <= len(cps) <= 3, (cps, body)
        assert ces, body
        for variable, primary, secondary, tertiary in ces:
            assert primary <= 0xFFFF
            assert secondary <= 0xFFFF
            assert tertiary <= 0x1F, (cps, tertiary)
        entries.append((cps, ces))
    assert implicit == EXPECTED_IMPLICIT, implicit
    assert len({cps for cps, _ in entries}) == len(entries)

    singles = sorted((cps[0], ces) for cps, ces in entries
                     if len(cps) == 1)
    contractions = sorted(
        (cps, ces) for cps, ces in entries if len(cps) > 1)
    # Run-compress single-CE singles.
    runs = []  # [start, end, primary0, secondary, tertiary|var]
    multi = []  # (cp, ces)
    for cp, ces in singles:
        if len(ces) != 1:
            multi.append((cp, ces))
            continue
        variable, primary, secondary, tertiary = ces[0]
        ter_byte = tertiary | (0x80 if variable else 0)
        if runs:
            start, end, primary0, sec0, ter0 = runs[-1]
            if cp == end + 1 and secondary == sec0 \
                    and ter_byte == ter0 and (
                        primary == primary0 + (cp - start)
                        or (primary == 0 and primary0 == 0)):
                runs[-1][1] = cp
                continue
        runs.append([cp, cp, primary, secondary, ter_byte])
    # CE blob: multi expansions first, then contractions.
    ce_buf = bytearray()
    ce_count = 0

    def pack_ces(ces):
        nonlocal ce_count
        assert 1 <= len(ces) <= 31, ces
        packed = ce_count * 32 + len(ces)
        for variable, primary, secondary, tertiary in ces:
            ce_buf.extend(primary.to_bytes(2, "big"))
            ce_buf.extend(secondary.to_bytes(2, "big"))
            ce_buf.append(tertiary | (0x80 if variable else 0))
            ce_count += 1
        return packed

    multi_packed = [(cp, pack_ces(ces)) for cp, ces in multi]
    contraction_packed = []
    for cps, ces in contractions:
        padded = cps + (0xFFFFFF,) * (3 - len(cps))
        contraction_packed.append((padded, pack_ces(ces)))
    contraction_packed.sort()

    run_buf = bytearray()
    for start, end, primary, secondary, ter_byte in runs:
        run_buf.extend(start.to_bytes(3, "big"))
        run_buf.extend(end.to_bytes(3, "big"))
        run_buf.extend(primary.to_bytes(2, "big"))
        run_buf.extend(secondary.to_bytes(2, "big"))
        run_buf.append(ter_byte)
    multi_buf = bytearray()
    for cp, packed in multi_packed:
        multi_buf.extend(cp.to_bytes(3, "big"))
        multi_buf.extend(packed.to_bytes(3, "big"))
    contraction_buf = bytearray()
    for padded, packed in contraction_packed:
        for cp in padded:
            contraction_buf.extend(cp.to_bytes(3, "big"))
        contraction_buf.extend(packed.to_bytes(3, "big"))

    # Round-trip check: decode the three tables exactly as
    # std/unicode_collate.nx will and compare every entry.
    def decode_ces(packed):
        offset, count = packed // 32, packed % 32
        out = []
        for i in range(count):
            at = (offset + i) * 5
            ter_byte = ce_buf[at + 4]
            out.append((bool(ter_byte & 0x80),
                        int.from_bytes(ce_buf[at:at + 2], "big"),
                        int.from_bytes(ce_buf[at + 2:at + 4],
                                       "big"),
                        ter_byte & 0x7F))
        return out

    decoded = {}
    for start, end, primary0, secondary, ter_byte in runs:
        for cp in range(start, end + 1):
            primary = 0 if primary0 == 0 \
                else primary0 + (cp - start)
            decoded[(cp,)] = [(bool(ter_byte & 0x80), primary,
                               secondary, ter_byte & 0x7F)]
    for cp, packed in multi_packed:
        assert (cp,) not in decoded
        decoded[(cp,)] = decode_ces(packed)
    for padded, packed in contraction_packed:
        cps = tuple(cp for cp in padded if cp != 0xFFFFFF)
        decoded[cps] = decode_ces(packed)
    assert decoded == dict(entries), "collation round-trip"

    tables = {
        "uni_table_collate_runs": (
            bytes(run_buf),
            f"DUCET single-CE runs: {len(runs)} records x 11 "
            f"bytes (start, end, primary, secondary, "
            f"tertiary|variable<<7), covering "
            f"{sum(e - s + 1 for s, e, *_ in runs)} codepoints."),
        "uni_table_collate_multi_index": (
            bytes(multi_buf),
            f"DUCET expansion index: {len(multi)} records x 6 "
            f"bytes (cp, ce_offset*32+ce_count)."),
        "uni_table_collate_contractions": (
            bytes(contraction_buf),
            f"DUCET contractions: {len(contractions)} records "
            f"x 12 bytes (cp1, cp2, cp3-or-FFFFFF, "
            f"ce_offset*32+ce_count), sorted by key."),
        "uni_table_collate_ces": (
            bytes(ce_buf),
            f"DUCET collation elements: {ce_count} x 5 bytes "
            f"(primary, secondary, tertiary|variable<<7), "
            f"expansions first, then contractions."),
    }
    counts = (len(entries), len(runs), len(multi),
              len(contractions), ce_count)
    return tables, counts, version


def main():
    tables = {}
    counts = {}
    for kind in ("lower", "upper", "casefold", "title"):
        single, multi = case_tables(kind)
        counts[kind] = (len(single), len(multi))
        buf = bytearray()
        for cp, delta in single:
            buf += cp.to_bytes(3, "big")
            buf += (delta & 0xFFFFFF).to_bytes(3, "big")
        tables[f"uni_table_{kind}_single"] = (
            bytes(buf),
            f"{kind} single-codepoint mappings: {len(single)} "
            f"records x 6 bytes (cp, signed delta).")
        buf = bytearray()
        for cp, outs in multi:
            buf += cp.to_bytes(3, "big")
            for i in range(3):
                buf += (outs[i] if i < len(outs)
                        else 0xFFFFFF).to_bytes(3, "big")
        tables[f"uni_table_{kind}_multi"] = (
            bytes(buf),
            f"{kind} multi-codepoint mappings: {len(multi)} "
            f"records x 12 bytes (cp, out1..out3).")

    perl = grapheme_ranges_perl()
    if perl is not None:
        ranges, gcb_source = perl[0], \
            f"perl Unicode::UCD {perl[1]} prop_invmap"
    else:
        ranges = grapheme_ranges_fallback()
        gcb_source = ("CATEGORY-DERIVED APPROXIMATION (perl UCD "
                      "absent at generation time)")
        print("WARNING: perl UCD absent; grapheme ranges are "
              "approximate", file=sys.stderr)
    buf = bytearray()
    for start, end, name in ranges:
        buf += start.to_bytes(3, "big")
        buf += end.to_bytes(3, "big")
        buf += bytes([CLASS_ID[name]])
    tables["uni_table_grapheme_ranges"] = (
        bytes(buf),
        f"Grapheme_Cluster_Break ranges: {len(ranges)} records "
        f"x 7 bytes (start, end, class). Hangul classes and "
        f"Other are not stored (algorithmic/default).")

    # Final_Sigma context (SpecialCasing): Cased and
    # Case_Ignorable range sets, 6 bytes/record (start, end).
    for prop, fn in (("Cased", "uni_table_cased_ranges"),
                     ("Case_Ignorable",
                      "uni_table_case_ignorable_ranges")):
        got = property_ranges_perl(prop)
        if got is not None:
            prop_ranges, src = got[0], \
                f"perl Unicode::UCD {got[1]}"
        else:
            prop_ranges = property_ranges_fallback(prop)
            src = "category-derived approximation"
            print(f"WARNING: perl UCD absent; {prop} ranges "
                  f"are approximate", file=sys.stderr)
        buf = bytearray()
        for start, end in prop_ranges:
            buf += start.to_bytes(3, "big")
            buf += end.to_bytes(3, "big")
        tables[fn] = (
            bytes(buf),
            f"{prop} ranges ({src}): {len(prop_ranges)} "
            f"records x 6 bytes (start, end).")

    norm_tables, norm_counts = normalization_tables()
    tables.update(norm_tables)

    # Indic_Conjunct_Break (GB9c) from UCD 15.1 data files;
    # fails loudly when absent (see module docstring).
    incb, incb_version = incb_ranges()
    buf = bytearray()
    for start, end, value in incb:
        buf += start.to_bytes(3, "big")
        buf += end.to_bytes(3, "big")
        buf += bytes([INCB_ID[value]])
    tables["uni_table_incb_ranges"] = (
        bytes(buf),
        f"Indic_Conjunct_Break ranges: {len(incb)} records "
        f"x 7 bytes (start, end, value: 1 Consonant, "
        f"2 Linker, 3 Extend). None is the default, "
        f"not stored.")

    collate_tables_map, collate_counts, collate_version = \
        collation_tables()

    out = [
        "// SPDX-License-Identifier: MIT",
        "// GENERATED by tools/gen_unicode_tables.py -- do not edit.",
        f"// Case mappings: Python unicodedata "
        f"{unicodedata.unidata_version} full "
        f"lower/upper/casefold/title.",
        f"// Normalization: Python unicodedata "
        f"{unicodedata.unidata_version} decomposition/ccc, "
        f"derived composition (see generator).",
        f"// Grapheme ranges: {gcb_source}.",
        f"// Indic_Conjunct_Break ranges: UCD "
        f"{incb_version} DerivedCoreProperties.txt "
        f"(GB9c; the rest of this file is "
        f"{unicodedata.unidata_version}).",
        "// Record formats are documented in the generator and in",
        "// std/unicode.nx. Blobs are hex-encoded big-endian fields",
        "// in legacy string literals (no NUL bytes, no init cost;",
        "// binary-searched in place).",
        "",
    ]
    for name, (data, comment) in tables.items():
        out += blob_fn(name, data, comment)
        out.append("")
    OUT.write_text("\n".join(out))
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")

    collate_out = [
        "// SPDX-License-Identifier: MIT",
        "// GENERATED by tools/gen_unicode_tables.py -- do not edit.",
        f"// DUCET root collation table: allkeys.txt "
        f"{collate_version} (UTS #10), parsed and "
        f"round-trip-verified by the generator.",
        "// Record formats are documented in the generator and in",
        "// std/unicode_collate.nx. Blobs are hex-encoded",
        "// big-endian fields in legacy string literals",
        "// (binary-searched in place). Kept in a separate file",
        "// so only collation users pay its compile/binary cost.",
        "",
    ]
    for name, (data, comment) in collate_tables_map.items():
        collate_out += blob_fn(name, data, comment)
        collate_out.append("")
    COLLATE_OUT.write_text("\n".join(collate_out))
    print(f"wrote {COLLATE_OUT} "
          f"({COLLATE_OUT.stat().st_size} bytes)")
    for kind, (s, m) in counts.items():
        print(f"  {kind}: {s} single + {m} multi mappings")
    print(f"  grapheme ranges: {len(ranges)} ({gcb_source})")
    for form in ("NFD", "NFKD"):
        rows, outs = norm_counts[form]
        print(f"  {form}: {rows} decompositions, {outs} outputs")
    print(f"  ccc ranges: {norm_counts['ccc']}, "
          f"composition pairs: {norm_counts['composition']}")
    print(f"  incb ranges: {len(incb)} (UCD {incb_version})")
    print(f"  collation: {collate_counts[0]} DUCET entries "
          f"({collate_counts[1]} runs, {collate_counts[2]} "
          f"expansions, {collate_counts[3]} contractions, "
          f"{collate_counts[4]} CEs; allkeys "
          f"{collate_version})")


if __name__ == "__main__":
    main()
