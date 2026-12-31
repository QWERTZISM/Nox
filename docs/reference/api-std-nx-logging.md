# `std/nx/logging.nx`

Import: `import "std/nx/logging.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 11 methods.

- `function logging_DEBUG` — `function logging_DEBUG():long long {return 10;}`
- `function logging_INFO` — `function logging_INFO():long long {return 20;}`
- `function logging_WARNING` — `function logging_WARNING():long long {return 30;}`
- `function logging_ERROR` — `function logging_ERROR():long long {return 40;}`
- `function logging_CRITICAL` — `function logging_CRITICAL():long long {return 50;}`
- `function logging_level_name` — `function logging_level_name(level:long long):string {`
- `function logging_basic_config` — `function logging_basic_config(level:long long,filename:string, format:string):void {`
- `class PyLogger` — `class PyLogger {`
- `function logging_get_logger` — `function logging_get_logger(name:string):PyLogger {`
- `function logging_basic_config_level` — `function logging_basic_config_level(level:long long):void {`

## Methods

- `set_level(level:long long):void`
- `level():long long`
- `is_enabled_for(level:long long):bool`
- `format_record(level:long long, message:string):String`
- `log(level:long long,message:string):void`
- `debug(message:string):void`
- `info(message:string):void`
- `warning(message:string):void`
- `error(message:string):void`
- `critical(message:string):void`
- `exception(message:string):void`
