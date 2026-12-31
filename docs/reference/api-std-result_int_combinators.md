# `std/result_int_combinators.nx`

Import: `import "std/result_int_combinators.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 24 top-level, 0 methods.

- `closure ResultIntFn` — `closure ResultIntFn(x:long long):long long;`
- `closure ResultIntPred` — `closure ResultIntPred(x:long long):bool;`
- `closure ResultIntSupply` — `closure ResultIntSupply():long long;`
- `closure ResultIntErrFn` — `closure ResultIntErrFn(error:int):int;`
- `closure ResultIntErrSupply` — `closure ResultIntErrSupply(error:int):long long;`
- `closure OptionalIntThen` — `closure OptionalIntThen(x:long long):OptionalInt;`
- `closure ResultIntThen` — `closure ResultIntThen(x:long long):ResultInt;`
- `closure ResultIntOr` — `closure ResultIntOr(error:int):ResultInt;`
- `function optional_int_is_some_and` — `function optional_int_is_some_and(item:OptionalInt,pred:ResultIntPred):bool {`
- `function optional_int_map` — `function optional_int_map(item:OptionalInt,f:ResultIntFn):OptionalInt {`
- `function optional_int_and_then` — `function optional_int_and_then(item:OptionalInt,f:OptionalIntThen):OptionalInt {`
- `function optional_int_filter` — `function optional_int_filter(item:OptionalInt,pred:ResultIntPred):OptionalInt {`
- `function optional_int_or_else` — `function optional_int_or_else(item:OptionalInt,f:ResultIntSupply):OptionalInt {`
- `function optional_int_unwrap_or_else` — `function optional_int_unwrap_or_else(item:OptionalInt,f:ResultIntSupply):long long {`
- `function optional_int_expect` — `function optional_int_expect(item:OptionalInt,message:string):long long {`
- `function result_int_is_ok_and` — `function result_int_is_ok_and(item:ResultInt,pred:ResultIntPred):bool {`
- `function result_int_map` — `function result_int_map(item:ResultInt,f:ResultIntFn):ResultInt {`
- `function result_int_map_err` — `function result_int_map_err(item:ResultInt,f:ResultIntErrFn):ResultInt {`
- `function result_int_and_then` — `function result_int_and_then(item:ResultInt,f:ResultIntThen):ResultInt {`
- `function result_int_or_else` — `function result_int_or_else(item:ResultInt,f:ResultIntOr):ResultInt {`
- `function result_int_unwrap_or` — `function result_int_unwrap_or(item:ResultInt,fallback:long long):long long {`
- `function result_int_unwrap_or_else` — `function result_int_unwrap_or_else(item:ResultInt,f:ResultIntErrSupply):long long {`
- `function result_int_expect` — `function result_int_expect(item:ResultInt,message:string):long long {`
- `function result_int_ok` — `function result_int_ok(item:ResultInt):OptionalInt {`
