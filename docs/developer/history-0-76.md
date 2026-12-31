# 0.76 — Python print/string/list

Why: Python-style surface for print, f-strings, String and Vector
methods, golden-tested against CPython. How: a dedicated frontend
print layer; the seed mirrors print but rejects f-strings (S9).
Plain strings never interpolate, so existing brace literals keep
their meaning.
