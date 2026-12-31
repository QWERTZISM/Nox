# `std/grammar_peg.nx`

Import: `import "std/grammar_peg.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 63 methods.

- `class PegGrammar` — `class PegGrammar {`

## Methods

- `node_count():long long`
- `rule_count():long long`
- `add_node(kind:long long,a:long long, b:long long,text:string):long long`
- `lit(text:string):long long`
- `char_class(spec:string):long long`
- `add_node_owned(kind:long long, a:long long,text:String):long long`
- `lit_owned(text:String):long long`
- `char_class_owned(spec:String) :long long`
- `any_char():long long`
- `eof():long long`
- `empty():long long`
- `seq(a:long long,b:long long) :long long`
- `seq3(a:long long,b:long long, c:long long):long long`
- `seq4(a:long long,b:long long, c:long long,d:long long):long long`
- `choice(a:long long,b:long long) :long long`
- `choice3(a:long long,b:long long, c:long long):long long`
- `choice4(a:long long,b:long long, c:long long,d:long long):long long`
- `star(a:long long):long long`
- `plus(a:long long):long long`
- `opt(a:long long):long long`
- `and_pred(a:long long):long long`
- `not_pred(a:long long):long long`
- `repeat_of(a:long long,min:long long, max:long long):long long`
- `capture(name:string,a:long long) :long long`
- `rule_ref(name:string):long long`
- `digit():long long`
- `alpha():long long`
- `alnum():long long`
- `space_char():long long`
- `ws():long long`
- `define_rule(name:string, node:long long):Result<long long,int>`
- `find_rule(name:string) :long long`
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
- `match_class(node:long long, b:long long):bool`
- `rollback(roots_len:long long, arena_len:long long,children_len:long long, blob_len:long long):void`
- `record_expected(pos:long long, label:String):void`
- `expected_joined():String`
- `set_fatal(code:long long, pos:long long):long long`
- `eval(node:long long,pos:long long, depth:long long):long long`
- `eval_repeat(child:long long, pos:long long,depth:long long,min:long long, max:long long):long long`
- `eval_rule(rule:long long, pos:long long,depth:long long):long long`
- `copy_to_memo(tidx:long long) :long long`
- `copy_from_memo(midx:long long) :long long`
- `parse(rule:string,input:string) :Result<PegTree,PegError>`
- `parse_owned(rule:string, input:String):Result<PegTree,PegError>`
- `parse_all(rule:string,input:string) :Result<PegTree,PegError>`
- `parse_all_owned(rule:string, input:String):Result<PegTree,PegError>`
- `parse_node(node:long long, input:string):Result<PegTree,PegError>`
- `parse_node_owned(node:long long, input:String):Result<PegTree,PegError>`
- `parse_node_all(node:long long, input:string):Result<PegTree,PegError>`
- `parse_node_all_owned( node:long long,input:String) :Result<PegTree,PegError>`
- `parse_impl(rule:long long, node:long long,input:String, require_all:bool) :Result<PegTree,PegError>`
