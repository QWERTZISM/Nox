# `std/nx/os.nx`

Import: `import "std/nx/os.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 41 top-level, 0 methods.

- `function os_name` — `function os_name():string {return "posix";}`
- `function os_sep` — `function os_sep():string {return "/";}`
- `function os_linesep` — `function os_linesep():string {return "\n";}`
- `function os_pathsep` — `function os_pathsep():string {return ":";}`
- `function os_devnull` — `function os_devnull():string {return "/dev/null";}`
- `function os_getcwd` — `function os_getcwd():Result<String,int> {`
- `function os_chdir` — `function os_chdir(path:string):Result<long long,int> {`
- `function os_listdir` — `function os_listdir(path:string):Result<Vector<String>,int> {`
- `function os_mkdir` — `function os_mkdir(path:string):Result<long long,int> {`
- `function os_makedirs` — `function os_makedirs(path:string):Result<long long,int> {`
- `function os_remove` — `function os_remove(path:string):Result<long long,int> {`
- `function os_unlink` — `function os_unlink(path:string):Result<long long,int> {return os_remove(path);}`
- `function os_rmdir` — `function os_rmdir(path:string):Result<long long,int> {`
- `function os_rename` — `function os_rename(src:string,dst:string):Result<long long,int> {`
- `function os_replace` — `function os_replace(src:string,dst:string):Result<long long,int> {`
- `function os_getenv` — `function os_getenv(name:string):Option<String> {`
- `function os_getenv_or` — `function os_getenv_or(name:string,fallback:string):String {`
- `function os_putenv` — `function os_putenv(name:string,value:string):Result<long long,int> {`
- `function os_unsetenv` — `function os_unsetenv(name:string):Result<long long,int> {`
- `function os_environ` — `function os_environ():HashMap<string,string> {`
- `function os_getpid` — `function os_getpid():long long {`
- `function os_getuid` — `function os_getuid():long long {`
- `function os_geteuid` — `function os_geteuid():long long {`
- `function os_cpu_count` — `function os_cpu_count():long long {`
- `function os_urandom` — `function os_urandom(count:long long):Result<String,int> {`
- `function os_access` — `function os_access(path:string,mode:int):bool {`
- `struct PyStat` — `struct PyStat {`
- `function os_stat` — `function os_stat(path:string):Result<PyStat,int> {`
- `function os_path_join` — `function os_path_join(a:string,b:string):String {`
- `function os_path_basename` — `function os_path_basename(path:string):String {`
- `function os_path_dirname` — `function os_path_dirname(path:string):String {`
- `function os_path_splitext` — `function os_path_splitext(path:string):Vector<String> {`
- `function os_path_exists` — `function os_path_exists(path:string):bool {return path_exists(path);}`
- `function os_path_isfile` — `function os_path_isfile(path:string):bool {`
- `function os_path_isdir` — `function os_path_isdir(path:string):bool {`
- `function os_path_getsize` — `function os_path_getsize(path:string):Result<long long,int> {`
- `function os_path_getmtime` — `function os_path_getmtime(path:string):Result<double,int> {`
- `function os_path_isabs` — `function os_path_isabs(path:string):bool {`
- `function os_path_normpath` — `function os_path_normpath(path:string):String {`
- `function os_path_abspath` — `function os_path_abspath(path:string):String {`
- `function os_path_expanduser` — `function os_path_expanduser(path:string):String {`
