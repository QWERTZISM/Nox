# `std/option.nx`

Import: `import "std/option.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 26 methods.

- `struct Tuple2` — `struct Tuple2<A,B> {`
- `class Option` — `class Option<T> {`
- `function none` — `function none<T>():Option<T> {return Option<T>();}`
- `function some` — `function some<T>(value:T):Option<T> {`

## Methods

- `is_some():bool`
- `is_none():bool`
- `unwrap():T`
- `take():T`
- `unwrap_or(fallback:T):T`
- `replace(value:T):void`
- `clear():void`
- `expect(message:string):T`
- `is_some_and<F>(pred:F):bool`
- `is_none_or<F>(pred:F):bool`
- `inspect<F>(f:F):Option<T>`
- `map<U,F>(f:F):Option<U>`
- `and_then<U,F>(f:F):Option<U>`
- `or_else<F>(f:F):Option<T>`
- `or(other:Option<T>):Option<T>`
- `and<U>(other:Option<U>):Option<U>`
- `filter<F>(pred:F):Option<T>`
- `zip<U>(other:Option<U>):Option<Tuple2<T,U>>`
- `flatten<U>():Option<U>`
- `unwrap_or_else<F>(f:F):T`
- `map_or<U,F>(fallback:U,f:F):U`
- `map_or_else<U,F,G>(fallback:F,f:G):U`
- `get_or_insert(value:T):T`
- `get_or_insert_with<F>(f:F):T`
- `take_if<F>(pred:F):Option<T>`
- `swap(value:T):Option<T>`
