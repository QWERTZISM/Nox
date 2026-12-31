#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate std/nui/glyphs.nx data (0.104).

Arabic/Persian presentation-form alpha glyphs from Noto Naskh
Arabic Regular and colour emoji glyphs from Noto Color Emoji,
both SIL Open Font License 1.1 (attribution in NUI.md / NOTICE).
Run on a box with those fonts + Pillow; output is checked in, so
building Nox never needs the fonts.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ARABIC_FONT = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"
LATIN_FONT = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
AR_SIZE = 40          # rendered px, stored in 40px master space
EM_SIZE = 32          # stored emoji bitmap edge

# Presentation forms derived from Unicode decomposition data:
# standard Arabic letters plus Persian/Urdu letters. Forms are
# isolated/final/initial/medial as available.
import unicodedata as _u
AR_BASES = (list(range(0x0621, 0x064B))
            + [0x0671,0x0679,0x067A,0x067B,0x067E,0x067F,0x0680,
               0x0683,0x0684,0x0686,0x0687,0x0688,0x068C,0x068D,
               0x068E,0x0691,0x0698,0x06A4,0x06A6,0x06A9,0x06AD,
               0x06AF,0x06B1,0x06B3,0x06BA,0x06BB,0x06BE,0x06C0,
               0x06C1,0x06C6,0x06C7,0x06C8,0x06CB,0x06CC,0x06D0,
               0x06D2,0x06D3])
FORMS = {}
for _cp in range(0xFB50, 0xFF00):
    _d = _u.decomposition(chr(_cp)).split()
    if len(_d) == 2 and _d[0].startswith("<"):
        _base = int(_d[1], 16)
        if _base in AR_BASES:
            FORMS.setdefault(_base, {})[_d[0][1:-1]] = _cp
AR_CODES = (
    [f for forms in FORMS.values() for f in forms.values()]
    + list(range(0xFEF5, 0xFEFD))      # lam-alef ligatures
    + [0xFDF2, 0xFDFC]                 # Allah, rial sign
    + list(range(0x0660, 0x066A))      # Arabic-Indic digits
    + list(range(0x06F0, 0x06FA))      # Extended (Persian) digits
    + [0x060C, 0x061B, 0x061F, 0x066A, 0x066B, 0x066C, 0x066D,
       0x0640]                         # punct + tatweel
    + list(range(0x064B, 0x0656))      # vowel marks (zero advance)
    + [0x0670, 0x0654, 0x0655]
)
ZERO_ADV = (set(range(0x064B, 0x0656)) | {0x0670, 0x0654, 0x0655}
            | set(range(0x0300, 0x0360)))
LATIN_CODES = (list(range(0x00A0, 0x0100))
               + list(range(0x0300, 0x0360))
               + list(range(0x2010, 0x2028))
               + [0x20AC, 0x2026])

EMOJI = [
    0x1F600,0x1F601,0x1F602,0x1F923,0x1F60A,0x1F60D,0x1F618,0x1F60E,
    0x1F914,0x1F634,0x1F62D,0x1F621,0x1F973,0x1F607,0x1F92F,0x1F644,
    0x2764,0x1F525,0x2B50,0x2728,0x1F389,0x1F680,0x1F4A1,0x2705,
    0x274C,0x26A0,0x1F44D,0x1F44E,0x1F44F,0x1F64F,0x1F44B,0x1F4AA,
    0x1F431,0x1F436,0x1F98A,0x1F41D,0x1F338,0x1F333,0x2600,0x1F319,
    0x1F34E,0x1F355,0x2615,0x1F382,0x26BD,0x1F3C6,0x1F3A8,0x1F3B5,
    0x1F4BB,0x1F4F1,0x1F4DA,0x2709,0x1F512,0x1F511,0x2699,0x1F527,
    0x1F697,0x2708,0x1F3E0,0x2764,0x1F499,0x1F49A,0x1F49B,0x1F9E1,
]
EMOJI += [0x1F609,0x1F62E,0x1F622,0x2795,0x1F514,0x26A1,0x2601,
          0x2744,0x1F426,0x1F41F,0x1F343,0x1F347,0x1F4F7,0x1F3AE,
          0x1F381,0x1F970,0x1F917,0x1F92D,0x1F92B,0x1F973]
EMOJI = sorted(set(EMOJI))
# Multi-codepoint clusters rendered as one glyph (ZWJ, skin
# tone, flags): each entry is a tuple of codepoints.
CLUSTERS = [
    (0x1F468, 0x200D, 0x1F4BB),          # man technologist
    (0x1F469, 0x200D, 0x1F4BB),          # woman technologist
    (0x1F468, 0x200D, 0x1F469, 0x200D, 0x1F467),  # family
    (0x1F3F3, 0xFE0F, 0x200D, 0x1F308),  # rainbow flag
    (0x1F44D, 0x1F3FD),                  # thumbs up medium skin
    (0x1F44B, 0x1F3FD),                  # wave medium skin
    (0x1F64F, 0x1F3FD),                  # folded hands medium
    (0x1F1EE, 0x1F1F7),                  # flag Iran
    (0x1F1FA, 0x1F1F8),                  # flag US
    (0x1F1EC, 0x1F1E7),                  # flag UK
    (0x1F1E9, 0x1F1EA),                  # flag Germany
    (0x1F1EB, 0x1F1F7),                  # flag France
    (0x1F1EF, 0x1F1F5),                  # flag Japan
]

def arabic_glyph(font, cp):
    ch = chr(cp)
    adv = font.getlength(ch)
    im = Image.new("L", (160, 160), 0)
    d = ImageDraw.Draw(im)
    d.text((40, 40), ch, font=font, fill=255)  # anchor la: ascender top
    bbox = im.getbbox()
    if bbox is None:
        return (0, 0, 0, 0, 0, b"")
    x0, y0, x1, y1 = bbox
    ascent, _ = font.getmetrics()
    baseline = 40 + ascent
    # Master space: ascent 39 above baseline (font.nx).
    bearing_x = x0 - 40
    bearing_y = 39 - (baseline - y0)
    w, h = x1 - x0, y1 - y0
    px = im.crop(bbox).load()
    alpha = bytes(px[x, y] >> 4 for y in range(h) for x in range(w))
    adv4 = 0 if cp in ZERO_ADV else int(round(adv * 4))
    if cp in ZERO_ADV:
        bearing_x -= int(round(adv))  # overlay previous letter
    return (adv4, bearing_x, bearing_y, w, h, alpha)

def emoji_glyph(cp):
    text = cp if isinstance(cp, str) else chr(cp)
    font = ImageFont.truetype(EMOJI_FONT, 109)
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((10, 10), text, font=font, embedded_color=True)
    bbox = im.getbbox()
    if bbox is None:
        raise SystemExit(f"emoji {text!r} rendered empty")
    glyph = im.crop(bbox)
    glyph.thumbnail((EM_SIZE, EM_SIZE), Image.LANCZOS)
    canvas = Image.new("RGBA", (EM_SIZE, EM_SIZE), (0, 0, 0, 0))
    canvas.alpha_composite(glyph, ((EM_SIZE - glyph.width) // 2,
                                    (EM_SIZE - glyph.height) // 2))
    # 16-colour palette (RGBA4444) + 4-bit indices.
    q = canvas.quantize(colors=16, method=Image.FASTOCTREE)
    pal = q.getpalette()[:64]
    # quantize drops alpha; rebuild palette alpha from nearest pixels
    src = canvas.load(); idx = q.load()
    sums = [[0, 0, 0, 0, 0] for _ in range(16)]
    for y in range(EM_SIZE):
        for x in range(EM_SIZE):
            r, g, b, a = src[x, y]; s = sums[idx[x, y]]
            s[0] += r; s[1] += g; s[2] += b; s[3] += a; s[4] += 1
    palette = []
    for s in sums:
        if s[4] == 0:
            palette.append((0, 0, 0, 0))
        else:
            palette.append(tuple(v // s[4] for v in s[:4]))
    # Reserve the lowest-alpha palette slot as fully transparent
    # and snap near-transparent pixels to it (quantize merges
    # transparent background with pale colours otherwise).
    tslot = min(range(16), key=lambda i: palette[i][3])
    palette[tslot] = (0, 0, 0, 0)
    indices = bytes(
        tslot if src[x, y][3] < 24 else idx[x, y]
        for y in range(EM_SIZE) for x in range(EM_SIZE))
    return palette, indices

def pack_nibbles(data):
    if len(data) % 2:
        data = data + b"\x00"
    return bytes((data[i] << 4) | data[i+1]
                 for i in range(0, len(data), 2)).hex()

def pack_rle(data):
    # (value, run-1) nibble pairs, run capped at 16: alpha and
    # emoji index data are mostly background, so this is ~3.5x
    # smaller than packed nibbles and keeps the combined Nui
    # source under the 1 MiB cap (0.104 acceptance).
    out = bytearray()
    i = 0
    while i < len(data):
        run = 1
        while (i + run < len(data) and data[i + run] == data[i]
               and run < 16):
            run += 1
        out.append((data[i] << 4) | (run - 1))
        i += run
    return out.hex()

def hex_chunks(data_hex, name, out):
    # Decode chunk by chunk: building one huge string with
    # concat is O(n^2) and timed out under qemu-arm (0.104).
    for i in range(0, len(data_hex), 3200):
        out.append(f'    s="{data_hex[i:i+3200]}";')
        out.append('    for i in range(0,(long long)len(s)/2) {'
                   'let val=nui_hex_value((int)s[i*2]);'
                   'let run=nui_hex_value((int)s[i*2+1])+1;'
                   'for k in range(0,run) {v.push(val);}}')

def main():
    font = ImageFont.truetype(ARABIC_FONT, AR_SIZE)
    latin = ImageFont.truetype(LATIN_FONT, AR_SIZE)
    codes, glyphs, alpha_all = [], [], bytearray()
    for cp in sorted(set(AR_CODES) | set(LATIN_CODES)):
        font = latin if cp in LATIN_CODES else \
            ImageFont.truetype(ARABIC_FONT, AR_SIZE)
        adv4, bx, by, w, h, alpha = arabic_glyph(font, cp)
        if w == 0 and cp not in ZERO_ADV:
            print(f"skip empty U+{cp:04X}")
            continue
        codes.append(cp)
        glyphs.append((adv4, bx, by, w, h, len(alpha_all)))
        alpha_all += alpha
    print(f"arabic glyphs {len(codes)} alpha bytes {len(alpha_all)}")
    em_pal, em_idx = [], bytearray()
    for cp in EMOJI:
        pal, idx = emoji_glyph(cp)
        em_pal.append(pal); em_idx += idx
    for cluster in CLUSTERS:
        pal, idx = emoji_glyph("".join(chr(c) for c in cluster))
        em_pal.append(pal); em_idx += idx
    print(f"emoji glyphs {len(EMOJI)} + {len(CLUSTERS)} clusters "
          f"index bytes {len(em_idx)}")

    out = []
    out.append("// SPDX-License-Identifier: MIT")
    out.append("// GENERATED by tools/gen_nui_glyphs.py -- do not edit.")
    out.append("// Arabic/Persian alpha glyphs: Noto Naskh Arabic")
    out.append("// Regular; colour emoji: Noto Color Emoji. Both")
    out.append("// SIL Open Font License 1.1 (see NUI.md, NOTICE).")
    out.append('import "font.nx";')
    out.append('import "theme.nx";')
    out.append("")
    out.append("function nui_ext_codes():Vector<int> {")
    out.append("    let v=Vector<int>();")
    for i in range(0, len(codes), 12):
        row = "".join(f"v.push({c});" for c in codes[i:i+12])
        out.append("    " + row)
    out.append("    return move v;")
    out.append("}")
    out.append("function nui_ext_glyphs():Vector<NuiGlyph> {")
    out.append("    let g=Vector<NuiGlyph>();")
    for adv4, bx, by, w, h, off in glyphs:
        out.append(f"    g.push(NuiGlyph({adv4},{bx},{by},{w},{h},{off}));")
    out.append("    return move g;")
    out.append("}")
    out.append("function nui_ext_alpha_table():Vector<int> {")
    out.append("    let v=Vector<int>();")
    out.append(f"    v.reserve({len(alpha_all)});")
    out.append('    let s="";')
    hex_chunks(pack_rle(alpha_all), "alpha", out)
    out.append("    return move v;")
    out.append("}")
    out.append("function nui_emoji_codes():Vector<int> {")
    out.append("    let v=Vector<int>();")
    for i in range(0, len(EMOJI), 12):
        row = "".join(f"v.push({c});" for c in EMOJI[i:i+12])
        out.append("    " + row)
    out.append("    return move v;")
    out.append("}")
    pal_hex = "".join(
        "".join(f"{r>>4:x}{g>>4:x}{b>>4:x}{a>>4:x}"
                for (r, g, b, a) in pal) for pal in em_pal)
    out.append("function nui_emoji_palette_table():Vector<int> {")
    out.append("    let v=Vector<int>();")
    out.append('    let s="";')
    for i in range(0, len(pal_hex), 3200):
        out.append(f'    s="{pal_hex[i:i+3200]}";')
        out.append('    for i in range(0,(long long)len(s)/4) {'
                   'v.push(nui_rgba('
                   'nui_hex_value((int)s[i*4])*17,'
                   'nui_hex_value((int)s[i*4+1])*17,'
                   'nui_hex_value((int)s[i*4+2])*17,'
                   'nui_hex_value((int)s[i*4+3])*17));}')
    out.append("    return move v;")
    out.append("}")
    out.append("function nui_emoji_index_table():Vector<int> {")
    out.append("    let v=Vector<int>();")
    out.append(f"    v.reserve({len(em_idx)});")
    out.append('    let s="";')
    hex_chunks(pack_rle(em_idx), "idx", out)
    out.append("    return move v;")
    out.append("}")
    out.append("// Flattened cluster table: [len, cp..., glyph]")
    out.append("// per cluster; glyph indexes the emoji tables")
    out.append("// after the single-codepoint emoji.")
    out.append("function nui_emoji_clusters():Vector<int> {")
    out.append("    let v=Vector<int>();")
    for gi, cluster in enumerate(CLUSTERS):
        row = [len(cluster), *cluster, len(EMOJI) + gi]
        out.append("    " + "".join(f"v.push({x});" for x in row))
    out.append("    return move v;")
    out.append("}")
    out.append("// form: 0 isolated, 1 final, 2 initial, 3 medial;")
    out.append("// missing forms fall back to isolated/final.")
    out.append("function nui_arabic_form(cp:int,form:int):int {")
    for base in sorted(FORMS):
        f = FORMS[base]
        iso = f.get("isolated", f.get("final", base))
        fin = f.get("final", iso)
        ini = f.get("initial", iso)
        med = f.get("medial", fin)
        out.append(f"    if cp=={base} {{if form==1 {{return {fin};}}"
                   f" if form==2 {{return {ini};}}"
                   f" if form==3 {{return {med};}} return {iso};}}")
    out.append("    return -1;")
    out.append("}")
    out.append("function nui_arabic_dual(cp:int):bool {")
    dual = [b for b in sorted(FORMS) if "initial" in FORMS[b]]
    for i in range(0, len(dual), 6):
        cond = " || ".join(f"cp=={b}" for b in dual[i:i+6])
        out.append(f"    if {cond} {{return true;}}")
    out.append("    return false;")
    out.append("}")
    text = "\n".join(out) + "\n"
    print(f"glyphs.nx {len(text)} bytes {len(out)} lines")
    out_path = Path(__file__).resolve().parent.parent / "std/nui/glyphs.nx"
    with open(out_path, "w") as f:
        f.write(text)

if __name__ == "__main__":
    main()
