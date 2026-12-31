# 0.75 — Senior refactor review

Why: STYLE.md and lint L009 tracked three frontend functions
over the 120-line cap (definition 220, statement 211, primary
124) as allowlisted debt from the 0.73 split.
Problem: the largest, most-edited functions in the compiler
were exactly the ones a reader could not hold in one view;
every other debt candidate (seed/frontend duplication, std/py
duplicate helpers, string-backed tables, newline-encoded Nui
lists, trusted-length primitives, long functions outside the
lint corpus) needed an evidence-based keep/fix call, not churn.
How: extract named helpers at seams with explicit inputs and
outputs only. primary_number takes the literal token and hint.
statement_branch/statement_return/statement_declare_or_assign
keep dispatch order identical. definition is reentrant —
generic instantiation calls it during body lowering — so its
helpers take explicit values and return small structs
(DefinitionHeader/DefinitionParams, the Operand precedent)
instead of new global state or string packing:
definition_type_params, definition_params,
definition_validate_member, definition_index,
definition_emit_header, definition_bind_params. Each extraction
was parity-checked against 0.74 before the next (examples+std
83 files, 0 IR/diagnostic diffs); the L009 allowlist is empty.
Kept with documented reasons: seed/frontend duplication (the
bootstrap chain requires it), std/py duplicate helpers
(independent importability; ct_equal is security-sensitive),
string tables/Nui lists (shared parsers already encapsulate
them), trusted-length (reserved names, L010, safe String API;
a runtime check would defeat the primitive), long protocol/
component functions outside the lint corpus.
