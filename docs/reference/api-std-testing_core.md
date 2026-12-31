# `std/testing_core.nx`

Import: `import "std/testing_core.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 29 top-level, 47 methods.

- `closure once send CleanupFunc` — `closure once send CleanupFunc():void;`
- `function testing_PASS` — `function testing_PASS():long long {return 0;}`
- `function testing_FAIL` — `function testing_FAIL():long long {return 1;}`
- `function testing_SKIP` — `function testing_SKIP():long long {return 2;}`
- `class TestState` — `class TestState {`
- `class TestT` — `class TestT {`
- `function testing_new_t` — `function testing_new_t(name:string):TestT {`
- `closure send TestBody` — `closure send TestBody(t:TestT):void;`
- `closure send TableBody` — `closure send TableBody(t:TestT,input:String):String;`
- `class TestCase` — `class TestCase {`
- `function testing_box_body` — `function testing_box_body(body:TestBody):Option<TestBody> {`
- `class TestOutcome` — `class TestOutcome {`
- `function testing_seconds_text` — `function testing_seconds_text(duration_ms:long long):String {`
- `function testing_indent` — `function testing_indent(depth:long long):String {`
- `function testing_status_word` — `function testing_status_word(status:long long):string {`
- `function testing_merge_child` — `function testing_merge_child(t:TestT, outcome:TestOutcome):bool {`
- `function testing_subtest` — `function testing_subtest(t:TestT,name:string, body:TestBody):bool {`
- `function testing_subtest_parallel` — `function testing_subtest_parallel(t:TestT,name:string, body:TestBody):void {`
- `function testing_finish_parallel` — `function testing_finish_parallel(t:TestT):void {`
- `function testing_run_case` — `function testing_run_case(name:string,body:TestBody, verbose:bool,depth:long long):TestOutcome {`
- `function testing_finish_case` — `function testing_finish_case(t:TestT,name:string, verbose:bool,depth:long long, duration_ms:long long):TestOutcome {`
- `class TestParallelResult` — `class TestParallelResult {`
- `function testing_run_parallel` — `function testing_run_parallel(cases:Vector<TestCase>, verbose:bool,depth:long long):TestParallelResult {`
- `function testing_glob_match` — `function testing_glob_match(pattern:string, name:string):bool {`
- `function testing_glob_at` — `function testing_glob_at(pattern:String,pi:long long, name:String,ni:long long):bool {`
- `function testing_filter_matches` — `function testing_filter_matches(pattern:string, name:string):bool {`
- `class TestReport` — `class TestReport {`
- `class TestTable` — `class TestTable {`
- `class TestRunner` — `class TestRunner {`

## Methods

- `clone():TestT`
- `name():String`
- `take_state():TestState`
- `put_state(state:TestState):void`
- `failed():bool`
- `skipped():bool`
- `status():long long`
- `set_verbose(verbose:bool):void`
- `set_depth(depth:long long):void`
- `set_deadline_ms(ms:long long):void`
- `log(message:string):void`
- `helper():void`
- `error(message:string):void`
- `error_at(file:string,line:long long, message:string):void`
- `fatal(message:string):bool`
- `skip(message:string):bool`
- `skip_if(condition:bool, message:string):bool`
- `cleanup(func:CleanupFunc):void`
- `deadline_remaining_ms():long long`
- `temp_dir():String`
- `setenv(name:string,value:string):void`
- `expect_true(value:bool, message:string):bool`
- `expect_false(value:bool, message:string):bool`
- `expect_eq_long(actual:long long, expected:long long):bool`
- `expect_ne_long(actual:long long, unexpected:long long):bool`
- `expect_eq_text(actual:string, expected:string):bool`
- `expect_contains(haystack:string, needle:string):bool`
- `expect_near(actual:double,expected:double, tolerance:double):bool`
- `require_true(value:bool, message:string):bool`
- `require_eq_long(actual:long long, expected:long long):bool`
- `require_eq_text(actual:string, expected:string):bool`
- `take_body():TestBody`
- `total():long long`
- `ok():bool`
- `exit_code():long long`
- `add(name:string,input:string, expected:string):void`
- `length():long long`
- `add(name:string,body:TestBody):void`
- `add_parallel(name:string, body:TestBody):void`
- `add_table(name:string,table:TestTable, body:TableBody):void`
- `set_verbose(verbose:bool):void`
- `set_filter(pattern:string):void`
- `set_shuffle(seed:long long):void`
- `set_timeout_ms(ms:long long):void`
- `run():TestReport`
- `select_cases():Vector<TestCase>`
- `run_quiet():TestReport`
