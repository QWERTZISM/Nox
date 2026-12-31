# `std/nx/unittest.nx`

Import: `import "std/nx/unittest.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 18 top-level, 21 methods.

- `class PyAssertResult` — `class PyAssertResult {`
- `function pyi_assert_ok` — `function pyi_assert_ok():PyAssertResult {`
- `function pyi_assert_fail` — `function pyi_assert_fail(message:String):PyAssertResult {`
- `function unittest_assert_true` — `function unittest_assert_true(value:bool):PyAssertResult {`
- `function unittest_assert_false` — `function unittest_assert_false(value:bool):PyAssertResult {`
- `function unittest_assert_equal_i64` — `function unittest_assert_equal_i64(actual:long long, expected:long long):PyAssertResult {`
- `function unittest_assert_not_equal_i64` — `function unittest_assert_not_equal_i64(actual:long long, expected:long long):PyAssertResult {`
- `function unittest_assert_equal_text` — `function unittest_assert_equal_text(actual:string, expected:string):PyAssertResult {`
- `function unittest_assert_not_equal_text` — `function unittest_assert_not_equal_text(actual:string, expected:string):PyAssertResult {`
- `function unittest_assert_almost_equal` — `function unittest_assert_almost_equal(actual:double, expected:double, delta:double):PyAssertResult {`
- `function unittest_assert_almost_equal_places` — `function unittest_assert_almost_equal_places(actual:double, expected:double, places:long long):PyAssertResult {`
- `function unittest_assert_less_i64` — `function unittest_assert_less_i64(actual:long long, bound:long long):PyAssertResult {`
- `function unittest_assert_greater_i64` — `function unittest_assert_greater_i64(actual:long long, bound:long long):PyAssertResult {`
- `function unittest_assert_in_text` — `function unittest_assert_in_text(needle:string, haystack:string):PyAssertResult {`
- `function unittest_assert_is_none_text` — `function unittest_assert_is_none_text(value:Option<String>):PyAssertResult {`
- `function unittest_assert_is_some_text` — `function unittest_assert_is_some_text(value:Option<String>):PyAssertResult {`
- `class PyTestCase` — `class PyTestCase {`
- `function unittest_test_case` — `function unittest_test_case():PyTestCase {return PyTestCase();}`

## Methods

- `passed():bool`
- `message():String`
- `add_test(name:string,passed:bool, message:string):void`
- `add_skip(name:string,reason:string):void`
- `add_error(name:string,message:string):void`
- `check(name:string, result:PyAssertResult):bool`
- `assert_equal_i64(name:string,actual:long long, expected:long long):bool`
- `assert_equal_text(name:string,actual:string, expected:string):bool`
- `assert_true(name:string,value:bool):bool`
- `assert_false(name:string,value:bool):bool`
- `assert_almost_equal(name:string,actual:double, expected:double, delta:double):bool`
- `count():long long`
- `failures():long long`
- `errors():long long`
- `skipped():long long`
- `passed_count():long long`
- `was_successful():bool`
- `name_at(i:long long):String`
- `outcome_at(i:long long):long long`
- `message_at(i:long long):String`
- `run():bool`
