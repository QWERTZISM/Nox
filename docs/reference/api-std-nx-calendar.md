# `std/nx/calendar.nx`

Import: `import "std/nx/calendar.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 28 top-level, 0 methods.

- `function calendar_MONDAY` — `function calendar_MONDAY():long long {return 0;}`
- `function calendar_TUESDAY` — `function calendar_TUESDAY():long long {return 1;}`
- `function calendar_WEDNESDAY` — `function calendar_WEDNESDAY():long long {return 2;}`
- `function calendar_THURSDAY` — `function calendar_THURSDAY():long long {return 3;}`
- `function calendar_FRIDAY` — `function calendar_FRIDAY():long long {return 4;}`
- `function calendar_SATURDAY` — `function calendar_SATURDAY():long long {return 5;}`
- `function calendar_SUNDAY` — `function calendar_SUNDAY():long long {return 6;}`
- `function calendar_setfirstweekday` — `function calendar_setfirstweekday(weekday:long long):Result<long long,int> {`
- `function calendar_firstweekday` — `function calendar_firstweekday():long long {`
- `function calendar_isleap` — `function calendar_isleap(year:long long):bool {`
- `function pyi_cal_floor_div` — `function pyi_cal_floor_div(a:long long,b:long long):long long {`
- `function calendar_leapdays` — `function calendar_leapdays(y1:long long,y2:long long):long long {`
- `function pyi_cal_valid_year` — `function pyi_cal_valid_year(year:long long):bool {`
- `function calendar_weekday` — `function calendar_weekday(year:long long,month:long long,day:long long):Result<long long,int> {`
- `struct PyMonthRange` — `struct PyMonthRange { first_weekday:long long; days_in_month:long long; }`
- `function calendar_monthrange` — `function calendar_monthrange(year:long long,month:long long):Result<PyMonthRange,int> {`
- `function calendar_monthlen` — `function calendar_monthlen(year:long long,month:long long):Result<long long,int> {`
- `function calendar_monthcalendar_firstweekday` — `function calendar_monthcalendar_firstweekday(year:long long,month:long long,firstweekday:long long):Result<Vector<Vector<long long>>,int> {`
- `function calendar_monthcalendar` — `function calendar_monthcalendar(year:long long,month:long long):Result<Vector<Vector<long long>>,int> {`
- `function calendar_itermonthdays` — `function calendar_itermonthdays(year:long long,month:long long):Result<Vector<long long>,int> {`
- `function calendar_month_name` — `function calendar_month_name(month:long long):Result<String,int> {`
- `function calendar_month_abbr` — `function calendar_month_abbr(month:long long):Result<String,int> {`
- `function calendar_day_name` — `function calendar_day_name(weekday:long long):Result<String,int> {`
- `function calendar_day_abbr` — `function calendar_day_abbr(weekday:long long):Result<String,int> {`
- `function calendar_weekheader` — `function calendar_weekheader(width:long long):Result<String,int> {`
- `function calendar_month_text` — `function calendar_month_text(year:long long,month:long long):Result<String,int> {`
- `function calendar_timegm` — `function calendar_timegm(year:long long,month:long long,day:long long,hour:long long,minute:long long,second:long long):Result<long long,int> {`
- `function calendar_timegm_struct` — `function calendar_timegm_struct(t:PyStructTime):Result<long long,int> {`
