# `std/nx/time.nx`

Import: `import "std/nx/time.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 25 top-level, 0 methods.

- `struct PyStructTime` — `struct PyStructTime {`
- `function time_time` — `function time_time():double {`
- `function time_time_ns` — `function time_time_ns():long long {`
- `function time_monotonic` — `function time_monotonic():double {`
- `function time_monotonic_ns` — `function time_monotonic_ns():long long {`
- `function time_perf_counter` — `function time_perf_counter():double {return time_monotonic();}`
- `function time_perf_counter_ns` — `function time_perf_counter_ns():long long {return time_monotonic_ns();}`
- `function time_process_time` — `function time_process_time():double {`
- `function time_sleep` — `function time_sleep(seconds:double):Result<long long,int> {`
- `function pyi_days_from_civil` — `function pyi_days_from_civil(y:long long,m:long long,d:long long):long long {`
- `struct PyCivil` — `struct PyCivil { year:long long; month:long long; day:long long; }`
- `function pyi_civil_from_days` — `function pyi_civil_from_days(z:long long):PyCivil {`
- `function pyi_is_leap` — `function pyi_is_leap(y:long long):bool {`
- `function pyi_days_in_month` — `function pyi_days_in_month(y:long long,m:long long):long long {`
- `function time_gmtime` — `function time_gmtime(epoch:long long):PyStructTime {`
- `function time_localtime` — `function time_localtime(epoch:long long):PyStructTime {`
- `function time_mktime_utc` — `function time_mktime_utc(t:PyStructTime):long long {`
- `function pyi_pad2` — `function pyi_pad2(v:long long):String {`
- `function time_strftime` — `function time_strftime(format:string,t:PyStructTime):String {`
- `function pyi_weekday_short` — `function pyi_weekday_short(w:long long):string {`
- `function pyi_weekday_long` — `function pyi_weekday_long(w:long long):string {`
- `function pyi_month_short` — `function pyi_month_short(m:long long):string {`
- `function pyi_month_long` — `function pyi_month_long(m:long long):string {`
- `function time_asctime` — `function time_asctime(t:PyStructTime):String {`
- `function time_ctime` — `function time_ctime(epoch:long long):String {`
