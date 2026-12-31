# 0.77 — Closures

Why: stateful callbacks with checked ownership were the largest
language gap after print; callbacks (function pointers) cannot
capture or own state.
Problem: capture semantics interact with the whole ownership
checker — move/copy legality, borrow aliasing and escape, cleanup
exactly once, generics, and self-hosting (the compiler is written
in Nox and built by the C seed, which has no closures).
How: a new frontend layer, frontend_closure.nx. Inferred literals
are unique generated environment records (inline, direct call);
named closure types are erased fat records {call, cleanup, env,
own} with one heap environment and per-environment trampolines.
Metadata lives in a closure table keyed by type name; conversion
happens in typed() where a named type is expected; borrow entries
track live borrow/borrow_mut captures against binding identities,
so drop/move/scope-exit end a borrow. Closure bodies are captured
as statement trees during indexing and lowered as environment
methods in the instantiation loop, next to generic instances and
record specializations. Frontend-only: the seed rejects closure
syntax (SEMANTICS S9), and compiler sources use no closures.
