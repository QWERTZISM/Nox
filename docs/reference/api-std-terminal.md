# `std/terminal.nx`

Import: `import "std/terminal.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 9 top-level, 7 methods.

- `function termi_errno` — `function termi_errno():int {`
- `class TermSize` — `class TermSize {`
- `function term_is_tty` — `function term_is_tty(fd:int):bool {`
- `function term_size` — `function term_size(fd:int):Result<TermSize,int> {`
- `class RawTerminal` — `class RawTerminal {`
- `function term_raw_enter` — `function term_raw_enter(fd:int) :Result<RawTerminal,int> {`
- `function term_write` — `function term_write(fd:int,data:String) :Result<long long,int> {`
- `class TermRead` — `class TermRead {`
- `function term_read` — `function term_read(fd:int,timeout_ms:long long) :Result<TermRead,int> {`

## Methods

- `clone():TermSize`
- `is_active():bool`
- `fd_value():int`
- `apply_raw():Result<long long,int>`
- `restore():Result<long long,int>`
- `enter(fd:int) :Result<RawTerminal,int>`
- `clone():TermRead`
