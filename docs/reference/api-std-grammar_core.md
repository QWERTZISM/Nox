# `std/grammar_core.nx`

Import: `import "std/grammar_core.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 31 top-level, 24 methods.

- `function peg_max_input` — `function peg_max_input():long long {return 65536;}`
- `function peg_max_nodes` — `function peg_max_nodes():long long {return 4096;}`
- `function peg_max_rules` — `function peg_max_rules():long long {return 256;}`
- `function peg_max_depth` — `function peg_max_depth():long long {return 4096;}`
- `function peg_max_steps` — `function peg_max_steps():long long {return 4000000;}`
- `function peg_max_tree_nodes` — `function peg_max_tree_nodes():long long {return 262144;}`
- `function peg_kind_lit` — `function peg_kind_lit():long long {return 0;}`
- `function peg_kind_class` — `function peg_kind_class():long long {return 1;}`
- `function peg_kind_any` — `function peg_kind_any():long long {return 2;}`
- `function peg_kind_seq` — `function peg_kind_seq():long long {return 3;}`
- `function peg_kind_choice` — `function peg_kind_choice():long long {return 4;}`
- `function peg_kind_star` — `function peg_kind_star():long long {return 5;}`
- `function peg_kind_plus` — `function peg_kind_plus():long long {return 6;}`
- `function peg_kind_opt` — `function peg_kind_opt():long long {return 7;}`
- `function peg_kind_and` — `function peg_kind_and():long long {return 8;}`
- `function peg_kind_not` — `function peg_kind_not():long long {return 9;}`
- `function peg_kind_ref` — `function peg_kind_ref():long long {return 10;}`
- `function peg_kind_capture` — `function peg_kind_capture():long long {return 11;}`
- `function peg_kind_empty` — `function peg_kind_empty():long long {return 12;}`
- `function peg_kind_eof` — `function peg_kind_eof():long long {return 13;}`
- `function peg_kind_repeat` — `function peg_kind_repeat():long long {return 14;}`
- `class PegError` — `class PegError {`
- `class PegTree` — `class PegTree {`
- `function peg_hex_digit` — `function peg_hex_digit(v:long long):long long {`
- `function peg_escape_text` — `function peg_escape_text(raw:String):String {`
- `class PegiClass` — `class PegiClass {`
- `function pegi_cls_escape_char` — `function pegi_cls_escape_char(e:long long):long long {`
- `function pegi_cls_is_escape_class` — `function pegi_cls_is_escape_class(e:long long):bool {`
- `function pegi_escape_ranges` — `function pegi_escape_ranges(e:long long):PegiClass {`
- `function pegi_decode_spec` — `function pegi_decode_spec(spec:String):PegiClass {`
- `class PegiValidator` — `class PegiValidator {`

## Methods

- `end_position():long long`
- `node_count():long long`
- `root_count():long long`
- `root(i:long long):long long`
- `name(node:long long):String`
- `text(node:long long):String`
- `start_of(node:long long) :long long`
- `end_of(node:long long) :long long`
- `child_count_of(node:long long) :long long`
- `child(node:long long, i:long long):long long`
- `to_sexp():String`
- `sexp_node_text(node:long long) :String`
- `ref_rule(node:long long) :long long`
- `node_text(node:long long) :String`
- `validate():Result<long long,int>`
- `compute_nullable():void`
- `node_is_nullable( node:long long):bool`
- `collect_left(node:long long):void`
- `dfs_left(rule:long long):bool`
- `cls_add(lo:long long, hi:long long):void`
- `cls_add_escape_class( e:long long):void`
- `cls_escape_char( e:long long):long long`
- `cls_is_escape_class( e:long long):bool`
- `decode_class(node:long long):bool`
