# 0.79 — Send/Sync proof

How it was built, why, and what it does not claim.

## Problem

Closures (0.77) and fibers (0.78) made it easy to move values
into tasks and channels, and threads already shared state
through statics and mutex slots. Nothing in the type system
stopped a single-thread value — an `Rc`-style count, a legacy
`string` view, a `Cell` — from crossing into a task, channel
or thread and racing. The state-of-the-art queue asked for the
Rust-direction proof: `Send`/`Sync` marker traits, derived,
with checked boundaries.

## Design fitted to the existing compiler

Type tags are strings; records know their fields; generics
instantiate concretely; closure metadata already records
capture modes and tags; bounds (`T:Integer & Signed`) already
verify at instantiation. So the tranche adds one frontend
layer, `bootstrap/frontend_sendsync.nx` (after
`frontend_types`, before `frontend_records`), with a single
derivation function: `ss_check(tag, trait, seen, depth)`
returns "" or a diagnostic naming the offending
field/capture/type argument. Records recurse field by field
(storage element and base included, cycles coinductive);
scalars/enums/callbacks pass; legacy `string` fails both
markers; a type parameter fails unless bounded, because the
concrete instantiation is where the check belongs.

Three integration points, no new pass:

- Bounds: `builtin_bound` learns `Send|Sync`;
  `resolve_bound` delegates to `ss_check`. Generic functions
  and generic records get the proof for free.
- Erasure: named closure types gain `[send] [sync]` markers in
  their metadata; `typed()` — the one place an inferred
  environment becomes an erased named value — checks captures
  against the declared markers. Unmarked named closures are
  neither marker, so existing local uses keep working and only
  boundary crossings break.
- Boundaries: `invoke_with_receiver` already knows the callee
  key and signature before arguments evaluate;
  `ss_boundary_check(key, signature)` requires `Send` for
  fiber spawn, channel payloads both directions, and thread
  spawn. No class-level bound on channels, so constructing
  `AsyncChannel<Rc<T>>` locally stays legal; crossing is the
  error, as in Rust.

Overrides are explicit and audited: `unsafe impl Send/Sync`
(positive requires `unsafe`, bounds checked per
instantiation) and `impl<T> !Send/!Sync`, one per type and
trait, registered during the indexing pass, listed by
`--audit-send-sync`, flagged by lint L011. The registry is a
string table like every other frontend table; the layer is
plain seed-compilable Nox, so the self-host chain is
unchanged. The seed itself rejects the new syntax (frontend-
only, SEMANTICS S9); its binding guard `MAX` was raised for
the extra layer, following the 0.43/0.47 precedents.

## std/sync.nx

`Mutex<T>`, `RwLock<T>`, `Arc<T>`, `Rc<T>` are cloneable
handles over a heap state block (atomic refcount for
Mutex/RwLock/Arc, plain for Rc) plus an `Option<T>` storage
descriptor stolen/fabricated with `addr_of` — the same layout
pin the async channel payload uses. The value never moves
after construction, so move-only payloads work; copy-out
`get()` rejects move-only `T` at the call site through the
existing copy-out guard, extended to the wrapper types.
`AtomicLong`/`AtomicBool` are handles into a seam atomic table
(12 new `nx2_*` functions: box alloc/free, word read/write,
atomic add-at-address, atomic handle ops; platform-neutral
compiler atomics, seq-cst). `Cell`/`RefCell`/`Local` are
plain `Option<T>` wrappers with negative impls; `RawPtr<T>`
makes an address a value the type system refuses to send,
since raw pointer bindings cannot be stored or passed.

Existing std was classified, not rewritten: `AsyncJob` became
`closure once send`, `AsyncChannel<T>` and the py queues got
`unsafe impl<T:Send> Send/Sync`, `async_select` gained
`T:Send`, py threading locks/events got explicit impls, and
everything else derives. Nui types with `string` fields
derive `!Send/!Sync` — honest UI-thread affinity.

## What breaks, what does not

Only previously accepted racy crossings break: `string`
payloads/captures, unmarked named closures at boundaries,
non-`Send` channel payloads, `interface Send/Sync` names.
MIGRATION.md lists the fixes. IR for existing programs is
unchanged except annotations (parity is a gate item).

## Honest limits

No lifetime-parameterized cross-thread borrows, no guard
types (explicit lock/unlock with runtime owner checks; do not
hold a Mutex across a fiber await), raw statics still need
`--strict-threads`, integer addresses from
`addr_of`/`string_addr` are indistinguishable from integers,
an `unsafe impl` can lie (the audit list is the record), trap
still kills the process, seed programs get no checking. This
is a thread-safety type proof for the named boundaries, not
Rust-class safety overall. Next in the queue: panic UX.
