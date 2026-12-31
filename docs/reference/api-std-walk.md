# `std/walk.nx`

Import: `import "std/walk.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 19 top-level, 7 methods.

- `function walki_errno` — `function walki_errno():int {`
- `function walki_list_dir` — `function walki_list_dir(path:string) :Result<Vector<string>,int> {`
- `function walki_readlink` — `function walki_readlink(path:string):Option<String> {`
- `function walki_stat_flag` — `function walki_stat_flag(path:string,field:int):bool {`
- `class GitignoreRule` — `class GitignoreRule {`
- `class Gitignore` — `class Gitignore {`
- `function gitignore_parse` — `function gitignore_parse(text:string,base_rel:string) :Gitignore {`
- `function walki_rule_matches` — `function walki_rule_matches(rule:GitignoreRule, rel:string,is_dir:bool):bool {`
- `function walki_segments_match` — `function walki_segments_match(patterns:Vector<string>, pi:long long,segments:Vector<string>, si:long long,is_dir:bool):bool {`
- `function walki_segment_match` — `function walki_segment_match(pattern:string, text:string):bool {`
- `function walki_glob_at` — `function walki_glob_at(pattern:string,pi:long long, text:string,ti:long long):bool {`
- `function walki_class_end` — `function walki_class_end(pattern:string,at:long long) :long long {`
- `function walki_class_match` — `function walki_class_match(pattern:string,lo:long long, hi:long long,ch:int):bool {`
- `function walki_posix_class` — `function walki_posix_class(name:string,ch:int):bool {`
- `class WalkEntry` — `class WalkEntry {`
- `function walk_list` — `function walk_list(root:string,max_depth:long long, follow_symlinks:bool,respect_gitignore:bool) :Result<Vector<WalkEntry>,int> {`
- `function walki_join` — `function walki_join(parent:string,name:string):String {`
- `function walki_link_loops` — `function walki_link_loops(parent_rel:string, child_rel:string,target:string):bool {`
- `function walki_walk_dir` — `function walki_walk_dir(fs_path:string,rel:string, depth:long long,max_depth:long long, follow_symlinks:bool,respect_gitignore:bool, rules:Gitignore) :Result<Vector<WalkEntry>,int> {`

## Methods

- `clone():GitignoreRule`
- `rule_count():long long`
- `duplicate():Gitignore`
- `add_text(text:string, base_rel:string):void`
- `extend(other:Gitignore):void`
- `is_ignored(rel:string,is_dir:bool) :bool`
- `clone():WalkEntry`
