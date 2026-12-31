# Safety demo — deterministic control loop (item 20)

Local only, 28 Dec 2026. One file, `control_loop.nx`: a
fixed-period PID-ish control loop written in the restricted
style the item-20 safety / real-time profile is meant to
check. It exists so the profile checker, the WCET estimator
and the traceability matrix have a concrete, runnable
program to point at, instead of only abstract rules.

**Honest scope first.** This is a demonstration, not a
certified safety component. It drives no hardware, reads no
sensor, and its 10 ms period is simulated model time (one
iteration = one period), not a measured or guaranteed
wall-clock period. Nothing here is a DO-178C, IEC 61508 or
ISO 26262 claim, and no chip timing is proved. The full
requirement-by-requirement mapping, including what is not
proved, is in `evidence/safety-item20-traceability.md`.

## What the program does

All quantities are integer milli-units; there is no floating
point anywhere, so there are no rounding modes, no NaN cases
and no target-dependent FP results to reason about. The loop
runs exactly 32 steps. The setpoint is 1000 for steps 0–19
and steps down to 600 at step 20; a −150 load disturbance is
applied at steps 12–13. Each step computes
`error = setpoint − y`, accumulates a clamped integral
(anti-windup, ±8000), takes the derivative as the error
difference, forms `u = clamp((600·error + 180·integral +
80·derivative) / 1000, −1500, 1500)`, and advances a
first-order plant model `y += (u + disturbance − y) / 4`.
Every step prints one trace line, and the program ends with
the final plant value and a rolling checksum over the trace
(a change detector, not a cryptographic hash).

The trace shows the behaviour you would want from such a
loop: `y` rises toward 1000 and is at 987 by step 19, dips
under the disturbance at steps 12–13 and recovers, then
settles toward the new 600 setpoint, ending at 641 after
step 31. That is an observed trace of this fixed scenario,
not a proved stability or settling-time property for other
inputs — the program takes no input at all, which is exactly
what makes its output reproducible.

## Rules exercised, by construction

- **Bounded iterations.** One `while` loop, counter strictly
  increasing from 0 to the literal bound 32. No other loop
  exists in the file.
- **Fixed-size arrays, no allocation in the loop.** The two
  schedules are `int[32]` literals indexed only by the loop
  counter; all other state is scalar locals. There are no
  imports, no `Vector`/`HashMap`/owned-`String` growth, no
  `concat`/`substr`. This is a source-level statement: the
  hosted `print` runtime is trusted code outside the
  profile, and a freestanding variant would replace `print`
  with a UART HAL in the style of `embedded/` (item 19).
- **No recursion, no `unsafe`, no `extern`.** The only
  function is `clamp`, called from the top level; the call
  graph is one level deep. A text search for those keywords
  matches only the explanatory comments, which is why any
  profile lint must strip comments and string literals
  before counting (the item-5 unsafe audit did exactly
  that).
- **No panic path reachable by construction.** The header
  comment in `control_loop.nx` carries the full range
  argument: `y` stays in [−1650, 1500], `error` in
  [−900, 2650], the PID numerator within about
  [−2,264,000, 3,314,000] (far inside i32), both divisions
  are by non-zero literals, and every array index is the
  loop counter in [0, 32). The compiler's checked arithmetic
  and bounds checks are still emitted as a backstop; the
  argument says they can never fire for this program, it
  does not remove them.
- **Determinism.** No clock, randomness, input or
  environment is read. The same source produces the same
  35-line trace and the same checksum on every run.

## Build and run (verified 28 Dec 2026)

From the work-tree root, using the existing compiler
binaries (nothing was rebuilt for this demo):

```sh
./nxc-self check projects/safety-demo/control_loop.nx
./nxc-self build projects/safety-demo/control_loop.nx -o /tmp/safety-demo-control-loop
/tmp/safety-demo-control-loop
```

Verified result: `check` exit 0, `build` exit 0, run exit 0.
The seed compiler agrees: `./nixc build
projects/safety-demo/control_loop.nx -o /tmp/safety-demo-seed`
produces byte-identical stdout. Two consecutive runs are
byte-identical; stdout SHA-256 is
`27865c8b8396e2d7e0e6edd9c30a26543596bbd2801853feae242dcf6e26fa29`
(35 lines), and `control_loop.nx` itself is SHA-256
`854981c858524f63249d3069c2aa8ae0d07d07202a47ca959038a4a577b03def`.

Exact output (machine-generated from the verified run,
not hand-transcribed):

```text
safety-demo control_loop period_ms 10 steps 32
step 0 t_ms 0 sp 1000 err 1000 u 860 y 215
step 1 t_ms 10 sp 1000 err 785 u 775 y 355
step 2 t_ms 20 sp 1000 err 645 u 813 y 469
step 3 t_ms 30 sp 1000 err 531 u 842 y 562
step 4 t_ms 40 sp 1000 err 438 u 867 y 638
step 5 t_ms 50 sp 1000 err 362 u 888 y 700
step 6 t_ms 60 sp 1000 err 300 u 906 y 751
step 7 t_ms 70 sp 1000 err 249 u 921 y 793
step 8 t_ms 80 sp 1000 err 207 u 933 y 828
step 9 t_ms 90 sp 1000 err 172 u 944 y 857
step 10 t_ms 100 sp 1000 err 143 u 953 y 881
step 11 t_ms 110 sp 1000 err 119 u 960 y 900
step 12 t_ms 120 sp 1000 err 100 u 967 y 880
step 13 t_ms 130 sp 1000 err 120 u 1004 y 874
step 14 t_ms 140 sp 1000 err 126 u 1029 y 912
step 15 t_ms 150 sp 1000 err 88 u 1019 y 938
step 16 t_ms 160 sp 1000 err 62 u 1015 y 957
step 17 t_ms 170 sp 1000 err 43 u 1012 y 970
step 18 t_ms 180 sp 1000 err 30 u 1010 y 980
step 19 t_ms 190 sp 1000 err 20 u 1008 y 987
step 20 t_ms 200 sp 600 err -387 u 662 y 906
step 21 t_ms 210 sp 600 err -306 u 695 y 854
step 22 t_ms 220 sp 600 err -254 u 678 y 810
step 23 t_ms 230 sp 600 err -210 u 666 y 774
step 24 t_ms 240 sp 600 err -174 u 656 y 745
step 25 t_ms 250 sp 600 err -145 u 646 y 721
step 26 t_ms 260 sp 600 err -121 u 639 y 701
step 27 t_ms 270 sp 600 err -101 u 632 y 684
step 28 t_ms 280 sp 600 err -84 u 627 y 670
step 29 t_ms 290 sp 600 err -70 u 622 y 658
step 30 t_ms 300 sp 600 err -58 u 619 y 649
step 31 t_ms 310 sp 600 err -49 u 615 y 641
final_y 641
checksum 778476
```

## What this demo does not show

It does not show that the profile checker accepts this file
or rejects violations of it (that is `tools/safety_profile.py`,
planned, with its `tests/item20_*.py` suite), it does not
measure or bound execution time on any chip
(`tools/wcet.py`, planned, can only ever give an analytical
bound — see the traceability matrix), and it does not prove
the controller stable. It shows one program, written in the
restricted style, compiling with the existing compilers and
producing a reproducible trace with checksum `778476`.
