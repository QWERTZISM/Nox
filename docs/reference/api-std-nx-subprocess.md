# `std/nx/subprocess.nx`

Import: `import "std/nx/subprocess.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 11 top-level, 9 methods.

- `class PyCompletedProcess` — `class PyCompletedProcess {`
- `function pyi2_proc_setup` — `function pyi2_proc_setup(argv:Vector<String>,input:String,cwd:string, env:Vector<Vector<String>>):Result<long long,int> {`
- `class PyPopen` — `class PyPopen {`
- `function subprocess_popen` — `function subprocess_popen(argv:Vector<String>,input:String,cwd:string, env:Vector<Vector<String>>):Result<PyPopen,int> {`
- `function subprocess_run` — `function subprocess_run(argv:Vector<String>,input:String, timeout_ms:long long,cwd:string, env:Vector<Vector<String>>):Result<PyCompletedProcess,int> {`
- `function subprocess_run_simple` — `function subprocess_run_simple(argv:Vector<String>):Result<PyCompletedProcess,int> {`
- `function subprocess_call` — `function subprocess_call(argv:Vector<String>,timeout_ms:long long):Result<long long,int> {`
- `function subprocess_check_output` — `function subprocess_check_output(argv:Vector<String>,input:String, timeout_ms:long long):Result<String,int> {`
- `function subprocess_DEVNULL` — `function subprocess_DEVNULL():long long {return -3;}`
- `function subprocess_PIPE` — `function subprocess_PIPE():long long {return -1;}`
- `function subprocess_STDOUT` — `function subprocess_STDOUT():long long {return -2;}`

## Methods

- `check_returncode():Result<long long,int>`
- `pid():long long`
- `poll():Option<long long>`
- `wait(timeout_ms:long long):Result<long long,int>`
- `kill():Result<long long,int>`
- `terminate():Result<long long,int>`
- `send_signal(sig:long long):Result<long long,int>`
- `communicate(timeout_ms:long long):Result<PyCompletedProcess,int>`
- `close():void`
