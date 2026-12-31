# `std/cinterop.nx`

Import: `import "std/cinterop.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 32 top-level, 0 methods.

- `function cinterop_error` — `function cinterop_error():int {return cinterop_last_error;}`
- `function c_varargs_clear` — `function c_varargs_clear():void {`
- `function c_varargs_int` — `function c_varargs_int(value:long long):int {`
- `function c_varargs_double` — `function c_varargs_double(value:double):int {`
- `function c_varargs_string` — `function c_varargs_string(value:string):int {`
- `function c_format` — `function c_format(fmt:string):String {`
- `function c_printf` — `function c_printf(fmt:string):int {`
- `function c_va_register` — `function c_va_register(cb:CVarCallback):int {`
- `function c_va_kind` — `function c_va_kind(at:int):int {`
- `function c_va_int` — `function c_va_int(at:int):long long {`
- `function c_va_double` — `function c_va_double(at:int):double {`
- `function c_va_string` — `function c_va_string(at:int):String {`
- `function c_va_selftest` — `function c_va_selftest():int {`
- `function checkpoint` — `function checkpoint(body:CheckpointBody):int {`
- `function checkpoint_jump` — `function checkpoint_jump(code:int):int {`
- `function checkpoint_depth` — `function checkpoint_depth():int {`
- `function sig_hup` — `function sig_hup():int {return 1;}`
- `function sig_int` — `function sig_int():int {return 2;}`
- `function sig_quit` — `function sig_quit():int {return 3;}`
- `function sig_usr1` — `function sig_usr1():int {return 10;}`
- `function sig_usr2` — `function sig_usr2():int {return 12;}`
- `function sig_pipe` — `function sig_pipe():int {return 13;}`
- `function sig_term` — `function sig_term():int {return 15;}`
- `function sig_chld` — `function sig_chld():int {return 17;}`
- `function signal_install` — `function signal_install(sig:int,mode:int):int {`
- `function signal_count` — `function signal_count(sig:int):int {`
- `function signal_take` — `function signal_take(sig:int):int {`
- `function signal_wait` — `function signal_wait(timeout_ms:long long):int {`
- `function signal_raise` — `function signal_raise(sig:int):int {`
- `function signal_block` — `function signal_block(sig:int):int {`
- `function signal_unblock` — `function signal_unblock(sig:int):int {`
- `function signal_masked` — `function signal_masked(sig:int):int {`
