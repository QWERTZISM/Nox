"""c2nix_pkg -- implementation of the c2nix C-to-Nox transpiler.

The public entry point is tools/c2nix.py, a thin shim whose
docstring is the exact definition of the supported C subset
(subset version 1) and whose CLI is:

    python3 tools/c2nix.py INPUT.c [-o OUT.nx] [--report R.json] [--main]

This package is that single file split mechanically by section so
every source file stays under the 1,200-line structure cap
(tests/structure.py).  Module map:

  common        SUBSET_VERSION, Unsupported, err
  lexer         Tok, lex
  preprocessor  Preprocessor, PPExprParser, parse_int_literal
  types         C type tuples/helpers, StructInfo, AST node()
  parser        Parser, number_node, int_literal_type
  semantics     constant evaluation and struct layout
  libc          libc mapping tables (LIBC_*)
  helpers_a/b   runtime-helper Nox templates (HELPERS halves)
  helpers       HELPERS = HELPERS_A | HELPERS_B (+ calloc fixup)
  emitter_core  Sym/Place/E, line helpers, EmitterCoreMixin
  emitter_expr  EmitterExprMixin (expression emission)
  emitter_decl_stmt  EmitterDeclStmtMixin (decls/init/statements)
  emitter_call  EmitterCallMixin (calls, printf/sprintf rendering)
  emitter_program   EmitterProgramMixin (ctype/libc misc, program)
  emitter       Emitter assembled from the mixins above
  driver        transpile(), main(argv, doc)
"""
