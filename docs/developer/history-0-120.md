# 0.120 — Performance optimization tranche

Profile-driven hot-path work on top of 0.119. No language,
async API, or safety change; every change is internal and
covered by the existing gate suites.

- JSON: `PyJsonValue.put/get` hoisted `escaped.to_string()`
  out of the key scan (was an arena-retained heap copy per
  comparison, O(n^2) copies per object). `PyBuilder.finish`
  is zero-copy `take()` instead of clone+clear at every
  nesting level; builder integer append delegates to
  `String.append_i64/u64`, and `append_u64` no longer
  heap-allocates a digit buffer.
- Base64/hex: exact-capacity reserve on encode/decode;
  hexlify/b16 write digits directly (was one heap String
  per byte plus a second uppercase pass for b16).
- Channels: ring slot/head arithmetic uses one conditional
  subtract instead of 64-bit modulo division; rendezvous
  (capacity 0) channels skip the futile buffered fast-path
  lock attempt (capacity immutable, slow path rechecks).
- Scheduler: quantum deadline uses the timer thread's
  cached clock (published every 1 ms) instead of a vDSO
  `clock_gettime` per dispatch; single-writer counters
  (`run_gen`, `tasks_run`) use store-increment instead of
  locked RMWs; spawn stack rounding is a mask; completion
  skips `free(NULL)` PLT calls.
- HTTP: `conn_event` no longer removes the fd from the
  index hashmap per request (HashMap.remove rebuilt the
  whole slot table, O(connections) per request); removal
  happens on the close branch so fd reuse is safe.
  `conn_keep` skips `epoll_ctl(MOD)` when the registered
  mask is unchanged (level-triggered, no lost readiness).
- String/Vector: `join` and `extend` drain via
  reverse+pop (linear) instead of `remove(0)` tail shifts.

Honest limits unchanged: legacy text arena is still
monotonic (retention cut, not eliminated); Go still wins
spawn/ping-pong microbenchmarks; not stable/1.0.
