# 0.89 — Python list/dict literals and indexing

`[a, b]` is `Vector<T>`, `{k: v}` is `HashMap<K,V>`, and
`xs[i]`/`m[k]` read and write. Not stable/1.0.

## How it works

- New frontend layer `bootstrap/frontend_literal.nx` after
  `frontend_expr` (eleven layers now, each <1,200 lines,
  acyclic, checked in `tests/modules.py`).
- Inference: expected type first (annotation, parameter,
  return, field, outer element — the `hint` threaded through
  `expression()`), else the first element/key/value.
  Integer literal infers `long long`, float `double`; a float
  first element admits later integer literals as `double`.
  Empty literals without an expected type and mixed types are
  compile errors naming both types (`literal_pretty` renders
  `Vector<long long>`, not the internal tag). Dict keys stay
  integer/`string`; duplicate keys replace via `put`.
- Desugar is the old form exactly: constructor into a slot,
  then `push`/`put` per element in source order. Annotated
  literals construct before evaluating elements; inferred
  literals evaluate the first element first to learn its type.
  Specialization is programmatic (`literal_specialize` mirrors
  `record_args`: bounds, separate-units nominal encoding, one
  specialization per kind set).
- IR parity: the literal returns a pending placeholder naming
  its slot, not a load. `bind` reuses the slot with no extra
  store, so the canonical let-bound literal is byte-identical
  to constructor + `push`/`put` modulo `@str<offset>` names;
  `typed()` materializes the one aggregate load at any other
  consumption point (return, argument, assignment, element).
  Parity checks live in `tests/literals.py`.
- Temporaries: postfix method/index on a literal (or on a
  record result of one, `[[1]].pop().at(0)`,
  `{"a":1}.get("a").unwrap()`) destroys the receiver exactly
  once after the use; a record result becomes the new
  temporary. Discarded literal statements (`[1, 2];`,
  `[1].push(2);`, `[5, 6][0] = 7;`) destroy once. Destructor
  counts are asserted in the test suite.
- Indexing: bound, field-held (`bag.items[2]`,
  `self.scores["a"]`), closure-captured and temporary
  receivers. Vector read wraps negative indices and guards
  `index out of bounds` before `at`; write goes through
  `set`. HashMap read goes through `get` + `is_none` guard
  (`key not found` panic) + `unwrap`, destroying the
  `Option`; write goes through `put`. Copy-out of move-only
  elements/values rejects like `at`/`get`; `const` receivers
  reject writes.
- Parser plumbing: `parse_tree` skips a literal operand whole
  (balanced delimiters + postfix chain) so binary expressions
  and overload arity counting see one leaf; `syntax_block`
  skips dict literals in statement and flow-header scans
  (a `{` in expression position is a dict, not a block).
- Frontend-only: the C seed rejects literals at parse time
  (SEMANTICS S6.13/S9); the collections were already
  seed-subset. Compiler sources themselves use no literals,
  so the seed still builds the frontend.

## Evidence and limits

`tests/literals.py` (34 checks): basics, inferred kinds,
annotated/empty, nesting, temporaries, duplicate keys,
return/argument/field, move elements, destructor cleanup
counts, header/loop literals, old forms unchanged, 14 reject
diagnostics, 3 panic traps, seed rejection, and 2 IR parity
checks (inferred and annotated). Gates 10,216 PASS /
3 skipped, LLVM 19.1.1; selfhost byte-identical; parity vs
0.88 on existing programs 0 diffs; upgrade+recovery from
0.88 verified.

Limits: no slicing, comprehensions, set literals or
heterogeneous tuples; index reads copy out (move-only needs
`pop`/`remove`/`take`); chained method calls on a bound
receiver's result still need an intermediate binding
(`grid.take("row").take()` is rejected, as before);
assignment to a resource binding stays a reject, so
`xs = [3, 4];` does not rebind a live `Vector`.
