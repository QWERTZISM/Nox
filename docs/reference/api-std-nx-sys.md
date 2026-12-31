# `std/nx/sys.nx`

Import: `import "std/nx/sys.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 14 top-level, 0 methods.

- `function sys_argv` — `function sys_argv():Vector<String> {`
- `function sys_argc` — `function sys_argc():long long {return (long long)argc();}`
- `function sys_exit` — `function sys_exit(code:int):void {`
- `function sys_version` — `function sys_version():string {return "3.12 (Nox stdlib tier 1 compatibility)";}`
- `function sys_platform` — `function sys_platform():string {return "linux";}`
- `function sys_byteorder` — `function sys_byteorder():string {return "little";}`
- `function sys_maxsize` — `function sys_maxsize():long long {return 9223372036854775807;}`
- `function sys_executable` — `function sys_executable():String {`
- `function sys_stdout_write` — `function sys_stdout_write(text:string):long long {`
- `function sys_stderr_write` — `function sys_stderr_write(text:string):long long {`
- `function sys_stdin_readline` — `function sys_stdin_readline():Option<String> {`
- `function sys_stdout_isatty` — `function sys_stdout_isatty():bool {`
- `function sys_stderr_isatty` — `function sys_stderr_isatty():bool {`
- `function sys_getsizeof_string` — `function sys_getsizeof_string(s:String):long long {`
