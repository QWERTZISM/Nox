# 0.86 — Optimization/performance (measured only)

Tranche 2/3: optimization. Four measured changes kept, nine
experiments killed with numbers; checked arithmetic, ownership
and panic semantics unchanged. Not stable/1.0.

Kept, each measured interleaved against 0.85 with correctness
gates:

- Hashmap probe no longer divides (power-of-two mask,
  wrap-by-select; map kernel ~3% faster; non-power-of-two and
  cap=1 covered). Both emitters (seed table.h + frontend).
- Text arena chunk 64 KiB -> 1 MiB: checking compiler.nx
  1.78 s/841 MiB -> ~1.0 s/605 MiB. 4 MiB chunk was worse.
- Bulk `Vector<unsigned char>.extend_bytes(text,n)` frontend
  builtin used by `String.append`/`append_repeat`: large
  appends ~39% faster, HPACK encode loop ~2x.
- Opt-in `--cpu generic|x86-64-v2|x86-64-v3|x86-64-v4` on
  both drivers; default remains generic (default v3 killed on
  compatibility); x86-64-v3 map ~7-11% faster on the bench
  host, binaries then require that CPU level; bogus level or
  non-x86 target exits 2.

Killed after measurement: O3 passes, O1/trimmed pass pipelines
(runtime regressions), nounwind attributes, alwaysinline probe,
stack-allocated alloc (recursion-depth semantics), Vector
initial capacity (`capacity()` is observable).

Bench honesty: nine-kernel geomean 1.094x C (six 1.040x) in
the 0.86 run vs 1.065x (six 1.002x) at 0.84 — headline
improvement not demonstrated; cross-run ratios are not
comparable (C ran less contended; interleaved A/B 0.85 vs 0.86
identical). Fastest checked language in the set (Zig
ReleaseSafe 1.313x), compile median 0.100 s, binaries ~16.7 KB.
Gates 10,095 PASS / 3 skipped, LLVM 19.1.1.
