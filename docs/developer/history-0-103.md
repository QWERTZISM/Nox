# 0.103 — restored website design

Why: the official website had drifted from the owner's
original HTML design across content updates. The owner
chose restoring that design (dark background, silver
gradient headline, glass cards, glow orbs, orbiting rings,
bento grid, performance rows, big CTA) while keeping
current content.

What changed: website/index.html replaced with the restored
design; numbers updated to the 0.100 benchmark (1.093x C
9-kernel geomean checked, six 1.038x, RSS 14.4 MiB,
16.3 KiB, compile 0.098s) and 0.102 gates (11,970 PASS,
4 skipped); Go parity queue 0.91-0.99 complete, remaining
C things 0.101 and formal ownership model 0.102 (verified
model, not verified compiler) stated; honest limits kept
and gated (badge equals driver version, limit needles in
tests/docs_examples.py); zero external references;
desktop/mobile screenshots verified; publish-local website
copy mirrored. No language/stdlib change.

Gates 11,971 PASS, 4 skipped; parity vs 0.102 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; selfhost
byte-identical; upgrade+recovery from 0.102 verified.
