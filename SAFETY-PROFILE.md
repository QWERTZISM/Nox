# Safety / real-time profile (item 20)

Local only, 28 Dec 2026. A tool-level profile, no new
syntax: plain Nox programs checked by two tools.

    python3 tools/safety_profile.py [--json] [--strict]
        [--forbid-unsafe] file.nx...
    python3 tools/wcet.py [--json] [--clock-mhz N] file.nx

## What is checked

- SP001 explicit panic/assert/unreachable/todo: error.
- SP002 panic sites (indexing, division, checked
  arithmetic, unwrap): inventoried proven/unproven;
  unproven warns, `--strict` makes it an error; definite
  panics (divide by literal 0, literal OOB) always error.
- SP003 allocation constructs: error.
- SP004 unbounded loops: error; every loop reported with
  bound/iterations when known.
- SP005 direct/mutual recursion: error, cycle reported.
- SP006 unsafe/extern inventory; `--forbid-unsafe` errors.
- WCET: per-function cycle bound from a documented cost
  model, stack bound from frame estimate + call depth.
  Unknown loop/recursion/unknown call => UNBOUNDED with
  located reasons, never a number.

JSON schemas: `nix-safety/1`, `nix-wcet/1`.

## Demo

`projects/safety-demo/control_loop.nx` (deterministic PID
trace, checksum 778476, final_y 641) and
`control_core.nx` (compute core). Core results: safety OK
(0 allocations, 1 bounded loop bound 32, 0 recursion,
0 unsafe/extern; 22 unproven panic sites warned, strict
rejects -- avoidance rests on the range argument in the
source header, checker proofs are narrow syntactic).
WCET `run()` BOUNDED 6,528 cycles = 408 us at 16 MHz
(4.08% of the 10 ms model period) / 65.28 us at 100 MHz,
stack estimate 152 B. Toplevel is UNBOUNDED because
`print` IO cost is unknown -- labelled, not hidden.
Host measured 854 ns/run in-process (10,000 runs, GHz
host; not comparable to the 16 MHz model, bound is
conservative). AVR freestanding object of the core
compiles (5,304 B); emulator timing not measured this
session (simavr/avr-gcc absent), labelled.

Traceability: `evidence/safety-item20-traceability.md`
(R1-R8 requirement -> code -> test -> proof scope).

## Exclusions, explicit

No certification: no DO-178C/DAL, IEC 61508/SIL,
ISO 26262/ASIL claim. No chip timing proof: WCET/stack
are analytical estimates from a stated model, ignoring
pipelines, caches, wait states, interrupts, compiler
optimisation and runtime. Rocq assurance (274/274)
covers the modelled core subset; it does not prove this
profile, this demo, or generated code allocation-free.
Imports are not followed by the checkers; name-based
detection can over- and under-approximate as documented
in each tool.
