# `std/cron.nx`

Import: `import "std/cron.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 23 top-level, 29 methods.

- `function cron_max_expr_len` — `function cron_max_expr_len():long long {return 1024;}`
- `function cron_search_days` — `function cron_search_days():long long {return 4400;}`
- `function cron_max_next_n` — `function cron_max_next_n():long long {return 10000;}`
- `function cron_min_epoch` — `function cron_min_epoch():long long {return 0-62135596800;}`
- `function cron_max_epoch` — `function cron_max_epoch():long long {return 253402300799;}`
- `class CronError` — `class CronError {`
- `function cron_zero_masks` — `function cron_zero_masks(n:long long):Vector<long long> {`
- `class CronSchedule` — `class CronSchedule {`
- `class CronIterator` — `class CronIterator {`
- `function cron_iterator` — `function cron_iterator(schedule:CronSchedule, start_epoch:long long,offset:long long) :CronIterator {`
- `function cron_epoch_ok` — `function cron_epoch_ok(epoch:long long):bool {`
- `function cron_offset_ok` — `function cron_offset_ok(offset:long long):bool {`
- `function cron_floor_div` — `function cron_floor_div(a:long long,b:long long):long long {`
- `function cron_dow_of_days` — `function cron_dow_of_days(days:long long):long long {`
- `function cron_search_tz_many` — `function cron_search_tz_many(schedule:CronSchedule, epoch:long long,n:long long,zone:TzZone, dir:long long):Result<Vector<long long>,int> {`
- `function cron_field_min` — `function cron_field_min(kind:long long):long long {`
- `function cron_field_max` — `function cron_field_max(kind:long long):long long {`
- `function cron_upper` — `function cron_upper(b:long long):long long {`
- `function cron_month_name` — `function cron_month_name(i:long long):string {`
- `function cron_dow_name` — `function cron_dow_name(i:long long):string {`
- `class CronParser` — `class CronParser {`
- `function cron_alias_expansion` — `function cron_alias_expansion(expr:String):String {`
- `function cron_parse` — `function cron_parse(expr:string) :Result<CronSchedule,CronError> {`

## Methods

- `clone():CronSchedule`
- `matches_fields(year:long long, month:long long,day:long long,hour:long long, minute:long long,second:long long, dow:long long):bool`
- `day_matches(year:long long, month:long long,day:long long, dow:long long):bool`
- `matches(epoch:long long, offset:long long):bool`
- `matches_utc(epoch:long long):bool`
- `next_after(epoch:long long, offset:long long):Result<long long,int>`
- `next_after_utc(epoch:long long) :Result<long long,int>`
- `prev_before(epoch:long long, offset:long long):Result<long long,int>`
- `prev_before_utc(epoch:long long) :Result<long long,int>`
- `next_n(epoch:long long, n:long long,offset:long long) :Result<Vector<long long>,int>`
- `prev_n(epoch:long long, n:long long,offset:long long) :Result<Vector<long long>,int>`
- `matches_tz(epoch:long long, zone:TzZone):bool`
- `next_after_tz(epoch:long long, zone:TzZone):Result<long long,int>`
- `prev_before_tz(epoch:long long, zone:TzZone):Result<long long,int>`
- `next_n_tz(epoch:long long, n:long long,zone:TzZone) :Result<Vector<long long>,int>`
- `search_tz(epoch:long long, zone:TzZone,dir:long long) :Result<long long,int>`
- `search_local(start:long long, dir:long long):Result<long long,int>`
- `tod_search(bound:long long, dir:long long):long long`
- `next():Result<long long,int>`
- `take(n:long long) :Result<Vector<long long>,int>`
- `fail(code:long long,pos:long long, message:string):bool`
- `byte(i:long long):long long`
- `name_eq(lo:long long, hi:long long,name:string):bool`
- `name_value(kind:long long, lo:long long,hi:long long):long long`
- `parse_value(kind:long long, lo:long long,hi:long long):long long`
- `parse_number(lo:long long, hi:long long):long long`
- `parse_field(kind:long long, lo:long long, hi:long long):long long`
- `parse_element(kind:long long, lo:long long,hi:long long, fmin:long long,fmax:long long):long long`
- `parse_dow_special(lo:long long, hi:long long):long long`
