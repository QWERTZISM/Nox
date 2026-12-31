# 0.104 — Nui real glyphs (Arabic/Persian + emoji)

Why: Nui's embedded font was ASCII-only; Arabic shaping
existed but drew glyph boxes, and emoji were vector-drawn
faces. Persian/Arabic users and emoji in chat UIs need real
glyphs.

What changed: tools/gen_nui_glyphs.py generates
std/nui/glyphs.nx from Noto Naskh Arabic Regular (502
Arabic/Persian/Latin alpha glyphs, 40px master, 4-bit alpha, RLE)
and Noto Color Emoji (82 glyphs + 13 clusters, 32px, 16-colour palette +
4-bit indices), both SIL OFL 1.1 with attribution in NUI.md
and NOTICE; shaping form tables are derived from Unicode
decomposition data in the same generator. New
std/nui/textshape.nx: contextual shaping (isolated/final/
initial/medial), lam-alef ligatures, ZWNJ breaks joining,
ZWJ forces it, combining marks attach, basic bidi visual
order (one RTL level, digit runs stay LTR). render.nx
shapes inside draw_text/text_width, draws ext glyphs through
the scaled-glyph cache and emoji as bilinear palette samples.
complete3 emoji picker/rtl_text use real glyphs; the old
shaping code moved out of complete3. Limits labelled:
ZWJ sequences, flags and skin-tone variants render as base
glyphs; no explicit bidi embeddings; one font weight.

Gates 11,991 PASS, 3 skipped (real-gRPC interop, live MySQL x2; LLVM 19.1.1); selfhost byte-identical; parity vs 0.103 and upgrade+recovery from 0.103 verified (see release report).
