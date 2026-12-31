# `std/ansi_utf8.nx`

Import: `import "std/ansi_utf8.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 11 methods.

- `class AnsiDecode` — `class AnsiDecode {`
- `class AnsiUtf8Reader` — `class AnsiUtf8Reader {`
- `function ansi_cp_valid` — `function ansi_cp_valid(cp:long long):bool {`
- `function ansi_encode_cp` — `function ansi_encode_cp(cp:long long):String {`

## Methods

- `clone():AnsiDecode`
- `is_ok():bool`
- `length():long long`
- `position():long long`
- `remaining():long long`
- `seek(at:long long):void`
- `byte_at(i:long long) :unsigned char`
- `slice(lo:long long, hi:long long):String`
- `peek():AnsiDecode`
- `next():AnsiDecode`
- `decode_at(at:long long) :AnsiDecode`
