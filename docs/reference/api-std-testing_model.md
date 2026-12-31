# `std/testing_model.nx`

Import: `import "std/testing_model.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 26 methods.

- `closure ModelNextCount` — `closure ModelNextCount(state:long long):long long; closure ModelNextAt(state:long long,index:long long) :long long;`
- `closure ModelPredicate` — `closure ModelPredicate(state:long long):long long; closure ModelKeyNextCount(state:String):long long;`
- `closure ModelKeyNextAt` — `closure ModelKeyNextAt(state:String,index:long long) :String; closure ModelKeyPredicate(state:String):long long;`
- `class DeterministicRng` — `class DeterministicRng {`
- `class SimTrace` — `class SimTrace {`
- `class ModelResult` — `class ModelResult {`
- `class ModelChecker` — `class ModelChecker {`
- `class StringModelChecker` — `class StringModelChecker {`

## Methods

- `next_u64():unsigned long long`
- `next_below(bound:long long) :long long`
- `record(event:string):void`
- `count():long long`
- `text_copy():String`
- `digest():unsigned long long`
- `digest_text():String`
- `set_labels(verdict:string,reason:string,kind:string):void`
- `set_trace_from(walk:Vector<long long>):void`
- `state_count():long long`
- `is_proved():bool`
- `trace_text():String`
- `report():String`
- `add_initial(state:long long):void`
- `set_goal(goal:ModelPredicate):void`
- `set_bounds(depth:long long, states:long long):bool`
- `set_dfs(enabled:bool):void`
- `check():ModelResult`
- `sample(seed:long long, steps:long long):ModelResult`
- `replay( trace:Vector<long long>):long long`
- `add_initial(state:string):void`
- `set_goal( goal:ModelKeyPredicate):void`
- `set_bounds(depth:long long, states:long long):bool`
- `set_dfs(enabled:bool):void`
- `check():ModelResult`
- `replay_keys( trace:Vector<String>):long long`
