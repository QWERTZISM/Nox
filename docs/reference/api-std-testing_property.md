# `std/testing_property.nx`

Import: `import "std/testing_property.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 27 top-level, 24 methods.

- `function prop_bits_of_i64` — `function prop_bits_of_i64(value:long long):unsigned long long {`
- `function prop_i64_of_bits` — `function prop_i64_of_bits(value:unsigned long long):long long {`
- `class PropToken` — `class PropToken {`
- `function prop_token_encode` — `function prop_token_encode(seed:long long, tape:Vector<unsigned long long>):String {`
- `class PropParse` — `class PropParse {`
- `function prop_parse_unsigned` — `function prop_parse_unsigned(text:String,start:long long):PropParse {`
- `function prop_byte_is` — `function prop_byte_is(text:String,pos:long long,byte_value:long long):bool {`
- `function prop_token_decode` — `function prop_token_decode(token:String):Result<PropToken,int> {`
- `function prop_token_decode_text` — `function prop_token_decode_text(token:string):Result<PropToken,int> {`
- `function prop_tape_shortlex_less` — `function prop_tape_shortlex_less(a:Vector<unsigned long long>, b:Vector<unsigned long long>):bool {`
- `function prop_tape_prefix` — `function prop_tape_prefix(tape:Vector<unsigned long long>, count:long long):Vector<unsigned long long> {`
- `function prop_case_state` — `function prop_case_state(seed:long long, case_index:long long):unsigned long long {`
- `class DrawState` — `class DrawState {`
- `class Draw` — `class Draw {`
- `closure PropBody` — `closure PropBody(draw:Draw):long long;`
- `class Gen` — `class Gen {`
- `class PropResult` — `class PropResult {`
- `class PropEval` — `class PropEval {`
- `function prop_eval` — `function prop_eval(body:PropBody, tape:Vector<unsigned long long>):PropEval {`
- `function prop_box_body` — `function prop_box_body(body:PropBody):Option<PropBody> {`
- `class PropBodyBox` — `class PropBodyBox {`
- `class PropShrinkResult` — `class PropShrinkResult {`
- `function prop_shrink_tape` — `function prop_shrink_tape(body:PropBody, tape:Vector<unsigned long long>,code:long long, budget:long long):PropShrinkResult {`
- `function prop_run_budget` — `function prop_run_budget(body:PropBody,seed:long long, cases:long long,budget:long long):PropResult {`
- `function prop_run` — `function prop_run(body:PropBody,seed:long long, cases:long long):PropResult {`
- `function prop_replay` — `function prop_replay(body:PropBody,token:String) :Result<PropResult,int> {`
- `function prop_replay_text` — `function prop_replay_text(body:PropBody,token:string) :Result<PropResult,int> {`

## Methods

- `seeded(seed:long long):Draw`
- `for_case(seed:long long, case_index:long long):Draw`
- `from_tape(tape:Vector<unsigned long long>):Draw`
- `from_token(token:String):Result<Draw,int>`
- `clone():Draw`
- `raw():unsigned long long`
- `int_range(lo:long long,hi:long long):long long`
- `int_below(n:long long):long long`
- `draw_bool():bool`
- `choice(count:long long):long long`
- `draw_count(min_len:long long, max_len:long long):long long`
- `vector_ints(min_len:long long,max_len:long long, lo:long long,hi:long long):Vector<long long>`
- `string_bytes(min_len:long long, max_len:long long):String`
- `string_ascii(min_len:long long, max_len:long long):String`
- `consumed():long long`
- `overran():bool`
- `is_replay():bool`
- `recorded_tape():Vector<unsigned long long>`
- `seed():long long`
- `cases_started():long long`
- `next_draw():Draw`
- `draw_for_case(case_index:long long):Draw`
- `report():String`
- `eval(tape:Vector<unsigned long long>):PropEval`
