# `std/deflate_stream.nx`

Import: `import "std/deflate_stream.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 2 top-level, 0 methods.

- `class DeflateStream` — `class DeflateStream { private let level:long long; private let raw:bool; private let started:bool;`
- `function deflate_stream_open` — `function deflate_stream_open(level:long long, wbits:long long):Result<DeflateStream,int> {`
