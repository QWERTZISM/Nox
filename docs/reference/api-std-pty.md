# `std/pty.nx`

Import: `import "std/pty.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 30 top-level, 29 methods.

- `function pty_sighup` — `function pty_sighup():long long {return 1;}`
- `function pty_sigint` — `function pty_sigint():long long {return 2;}`
- `function pty_sigquit` — `function pty_sigquit():long long {return 3;}`
- `function pty_sigkill` — `function pty_sigkill():long long {return 9;}`
- `function pty_sigterm` — `function pty_sigterm():long long {return 15;}`
- `function pty_sigcont` — `function pty_sigcont():long long {return 18;}`
- `function pty_sigstop` — `function pty_sigstop():long long {return 19;}`
- `function pty_sigwinch` — `function pty_sigwinch():long long {return 28;}`
- `function pty_status_exited` — `function pty_status_exited(status:long long):bool {`
- `function pty_status_signaled` — `function pty_status_signaled(status:long long):bool {`
- `function pty_status_signal` — `function pty_status_signal(status:long long):long long {`
- `function pty_status_exit_code` — `function pty_status_exit_code(status:long long) :long long {`
- `function ptyi_errno` — `function ptyi_errno():int {`
- `function ptyi_close` — `function ptyi_close(fd:int):void {`
- `function ptyi_fd_flags` — `function ptyi_fd_flags(fd:int,nonblocking:bool):bool {`
- `function ptyi_raise_above_stdio` — `function ptyi_raise_above_stdio(fd:int):int {`
- `function ptyi_size_valid` — `function ptyi_size_valid(rows:long long, cols:long long):bool {`
- `function pty_set_winsize` — `function pty_set_winsize(fd:int,rows:long long, cols:long long):Result<long long,int> {`
- `function pty_get_winsize` — `function pty_get_winsize(fd:int) :Result<TermSize,int> {`
- `function pty_set_echo` — `function pty_set_echo(fd:int,on:bool) :Result<long long,int> {`
- `function pty_echo_enabled` — `function pty_echo_enabled(fd:int):Result<bool,int> {`
- `class PtyPair` — `class PtyPair {`
- `function ptyi_read` — `function ptyi_read(fd:int,timeout_ms:long long) :Result<TermRead,int> {`
- `function pty_open_pair` — `function pty_open_pair(rows:long long,cols:long long) :Result<PtyPair,int> {`
- `class PtyChild` — `class PtyChild {`
- `function ptyi_status_word` — `function ptyi_status_word(status:String):long long {`
- `function ptyi_reset_signals` — `function ptyi_reset_signals():void {`
- `function ptyi_has_nul` — `function ptyi_has_nul(data:String):bool {`
- `function pty_spawn_env` — `function pty_spawn_env(argv:Vector<String>, rows:long long,cols:long long,cwd:string, env:Vector<Vector<String>>) :Result<PtyChild,int> {`
- `function pty_spawn` — `function pty_spawn(argv:Vector<String>,rows:long long, cols:long long):Result<PtyChild,int> {`

## Methods

- `master():int`
- `slave():int`
- `name():String`
- `resize(rows:long long, cols:long long):Result<long long,int>`
- `size() :Result<TermSize,int>`
- `set_echo(on:bool) :Result<long long,int>`
- `read_master(timeout_ms:long long) :Result<TermRead,int>`
- `write_master(data:String) :Result<long long,int>`
- `read_slave(timeout_ms:long long) :Result<TermRead,int>`
- `write_slave(data:String) :Result<long long,int>`
- `close_master():void`
- `close_slave():void`
- `take_master_for_spawn():int`
- `close_all():void`
- `pid():long long`
- `master():int`
- `exited():bool`
- `exit_code_value():long long`
- `read(timeout_ms:long long) :Result<TermRead,int>`
- `write(data:String) :Result<long long,int>`
- `write_text(text:string) :Result<long long,int>`
- `resize(rows:long long, cols:long long):Result<long long,int>`
- `size() :Result<TermSize,int>`
- `poll_exit():Option<long long>`
- `wait(timeout_ms:long long) :Result<long long,int>`
- `signal(sig:long long) :Result<long long,int>`
- `terminate():Result<long long,int>`
- `kill_child():Result<long long,int>`
- `close():void`
