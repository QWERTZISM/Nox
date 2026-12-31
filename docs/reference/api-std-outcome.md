# `std/outcome.nx`

Import: `import "std/outcome.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 5 top-level, 28 methods.

- `class Result` — `class Result<T,E> {`
- `function option_transpose` — `function option_transpose<T,E>(item:Option<Result<T,E>>) :Result<Option<T>,E> {`
- `function result_transpose` — `function result_transpose<T,E>(item:Result<Option<T>,E>) :Option<Result<T,E>> {`
- `function option_ok_or` — `function option_ok_or<T,E>(item:Option<T>,error:E):Result<T,E> {`
- `function option_ok_or_else` — `function option_ok_or_else<T,E,F>(item:Option<T>,f:F):Result<T,E> {`

## Methods

- `ok(value:T):Result<T,E>`
- `err(error:E):Result<T,E>`
- `is_ok():bool`
- `is_err():bool`
- `unwrap():T`
- `unwrap_err():E`
- `take():T`
- `take_err():E`
- `unwrap_or(fallback:T):T`
- `expect(message:string):T`
- `expect_err(message:string):E`
- `is_ok_and<F>(pred:F):bool`
- `is_err_and<F>(pred:F):bool`
- `inspect<F>(f:F):Result<T,E>`
- `inspect_err<F>(f:F):Result<T,E>`
- `map<U,F>(f:F):Result<U,E>`
- `map_err<G,F>(f:F):Result<T,G>`
- `and_then<U,F>(f:F):Result<U,E>`
- `or_else<G,F>(f:F):Result<T,G>`
- `and<U>(other:Result<U,E>):Result<U,E>`
- `or<G>(other:Result<T,G>):Result<T,G>`
- `unwrap_or_else<F>(f:F):T`
- `map_or<U,F>(fallback:U,f:F):U`
- `map_or_else<U,F,G>(fallback:F,f:G):U`
- `ok():Option<T>`
- `err():Option<E>`
- `transpose<U>():Option<Result<U,E>>`
- `flatten<U>():Result<U,E>`
