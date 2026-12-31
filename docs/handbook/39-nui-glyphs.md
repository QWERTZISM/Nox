# Nui real glyphs: Arabic, Persian and emoji

## The problem

Text is not ASCII. Persian and Arabic letters change shape
depending on their neighbours, read right-to-left, and join
into ligatures; emoji are colour pictures, not letters. A UI
toolkit that draws boxes for both cannot serve those users.

## Why this feature exists

Nui now embeds real glyph data generated from Noto Naskh
Arabic and Noto Color Emoji (SIL Open Font License 1.1):
502 alpha glyphs and 82 colour emoji + 13 clusters in
`std/nui/glyphs.nx`. Shaping lives in `std/nui/textshape.nx`
and runs inside `draw_text`/`text_width`, so every component
— buttons, chat bubbles, text fields — gets correctly shaped
Persian/Arabic and emoji with no app changes.

## What breaks without it

Without shaping, letters render isolated and left-to-right:
unreadable. With it, `سلام دنیا` joins, lam-alef ligates,
ZWNJ in `می‌خواهم` breaks joining exactly where Persian
orthography requires, and digits inside RTL text keep their
order. The honest limits: 82 emoji + 13 clusters is a subset, other ZWJ
sequences/flags/skin tones render as base glyphs, and bidi
is one RTL level (no explicit embeddings).

```Nox
import "std/nui/nui.nx";
let ui=Nui(400,200,1.0);
print(ui.canvas.has_emoji(128640));
print(ui.canvas.text_width("🚀",20.0));
let shaped=nui_arabic_shape("سلام");
print(shaped.length());
```

```output
true
20
9
```

Shaped سلام is three glyphs (seen, lam-alef ligature, meem)
— 9 UTF-8 bytes.

## Exercise

Draw a chat bubble containing Persian text and an emoji,
save it with `save_png`, and check the joining by eye. Then
measure the same string with `text_width` at two sizes and
confirm the width scales linearly.

## Common mistake

Pre-shaping text yourself and passing presentation forms to
`draw_text`: shaping runs inside the renderer, so logical
order text is the input. Passing visual-order text double-
reverses RTL runs.
