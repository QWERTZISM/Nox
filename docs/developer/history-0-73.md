# 0.73 — Frontend split + clean code

Why: frontend.nx was a 5,668-line god module; Nui's 0.66 split
proved the pattern. Problem: every feature touched one file,
review and navigation suffered, STYLE.md cap had a known
exception. How: seven contiguous responsibility layers imported
in original source order by a facade, so declaration order is
unchanged; dead skip_fields/binding_id_of removed; lint L008
(file >1,200) + L009 (function >120) added. Proof: parity vs
0.72, 83 files, 0 diffs; selfhost byte-identical; dense900 no
regression. Seed duplication audited, not reduced (parity risk).
