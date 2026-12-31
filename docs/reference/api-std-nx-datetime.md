# `std/nx/datetime.nx`

Import: `import "std/nx/datetime.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 28 top-level, 0 methods.

- `struct PyDate` — `struct PyDate { year:long long; month:long long; day:long long; }`
- `struct PyTimeOfDay` — `struct PyTimeOfDay {`
- `struct PyDateTime` — `struct PyDateTime {`
- `struct PyTimedelta` — `struct PyTimedelta { days:long long; seconds:long long; microseconds:long long; }`
- `function datetime_date` — `function datetime_date(y:long long,m:long long,d:long long):Result<PyDate,int> {`
- `function datetime_time` — `function datetime_time(h:long long,mi:long long,s:long long,us:long long):Result<PyTimeOfDay,int> {`
- `function datetime_datetime` — `function datetime_datetime(y:long long,mo:long long,d:long long,h:long long,mi:long long,s:long long,us:long long):Result<PyDateTime,int> {`
- `function datetime_timedelta` — `function datetime_timedelta(days:long long,seconds:long long,microseconds:long long):PyTimedelta {`
- `function datetime_timedelta_total_seconds` — `function datetime_timedelta_total_seconds(td:PyTimedelta):double {`
- `function datetime_date_today_utc` — `function datetime_date_today_utc():PyDate {`
- `function datetime_date_today_local` — `function datetime_date_today_local():PyDate {`
- `function datetime_now_utc` — `function datetime_now_utc():PyDateTime {`
- `function datetime_fromtimestamp_utc` — `function datetime_fromtimestamp_utc(epoch:long long):PyDateTime {`
- `function datetime_timestamp_utc` — `function datetime_timestamp_utc(dt:PyDateTime):double {`
- `function datetime_date_weekday` — `function datetime_date_weekday(d:PyDate):long long {`
- `function datetime_date_isoweekday` — `function datetime_date_isoweekday(d:PyDate):long long {`
- `function datetime_date_toordinal` — `function datetime_date_toordinal(d:PyDate):long long {`
- `function datetime_date_fromordinal` — `function datetime_date_fromordinal(n:long long):Result<PyDate,int> {`
- `function datetime_date_add` — `function datetime_date_add(d:PyDate,td:PyTimedelta):PyDate {`
- `function datetime_date_sub` — `function datetime_date_sub(a:PyDate,b:PyDate):PyTimedelta {`
- `function datetime_add` — `function datetime_add(dt:PyDateTime,td:PyTimedelta):PyDateTime {`
- `function datetime_sub` — `function datetime_sub(a:PyDateTime,b:PyDateTime):PyTimedelta {`
- `function pyi_year_text` — `function pyi_year_text(y:long long):String {`
- `function datetime_date_isoformat` — `function datetime_date_isoformat(d:PyDate):String {`
- `function datetime_isoformat` — `function datetime_isoformat(dt:PyDateTime):String {`
- `function datetime_date_fromisoformat` — `function datetime_date_fromisoformat(text:string):Result<PyDate,int> {`
- `function datetime_fromisoformat` — `function datetime_fromisoformat(text:string):Result<PyDateTime,int> {`
- `function datetime_strftime` — `function datetime_strftime(format:string,dt:PyDateTime):String {`
