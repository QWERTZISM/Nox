# `std/nx/locale.nx`

Import: `import "std/nx/locale.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 30 top-level, 1 methods.

- `function locale_LC_CTYPE` — `function locale_LC_CTYPE():long long {return 0;}`
- `function locale_LC_NUMERIC` — `function locale_LC_NUMERIC():long long {return 1;}`
- `function locale_LC_TIME` — `function locale_LC_TIME():long long {return 2;}`
- `function locale_LC_COLLATE` — `function locale_LC_COLLATE():long long {return 3;}`
- `function locale_LC_MONETARY` — `function locale_LC_MONETARY():long long {return 4;}`
- `function locale_LC_MESSAGES` — `function locale_LC_MESSAGES():long long {return 5;}`
- `function locale_LC_ALL` — `function locale_LC_ALL():long long {return 6;}`
- `function pyi_locale_canonical` — `function pyi_locale_canonical(name:string):string {`
- `function pyi_locale_env_name` — `function pyi_locale_env_name():string {`
- `function locale_setlocale` — `function locale_setlocale(category:long long,name:string):Result<String,int> {`
- `function locale_current` — `function locale_current():String {`
- `function locale_getlocale_language` — `function locale_getlocale_language():Option<String> {`
- `function locale_getlocale_encoding` — `function locale_getlocale_encoding():Option<String> {`
- `function locale_is_en_us` — `function locale_is_en_us():bool {`
- `function pyi_locale_field_text` — `function pyi_locale_field_text(en_us:bool,en_value:string,c_value:string):String {`
- `function pyi_locale_field_int` — `function pyi_locale_field_int(en_us:bool,en_value:long long):long long {`
- `function pyi_locale_grouping` — `function pyi_locale_grouping(en_us:bool):Vector<long long> {`
- `class PyLocaleConv` — `class PyLocaleConv {`
- `function locale_localeconv` — `function locale_localeconv():PyLocaleConv {`
- `function pyi_locale_group_digits` — `function pyi_locale_group_digits(digits:string,sep:string,grouping:Vector<long long>):String {`
- `function locale_format_int_grouped` — `function locale_format_int_grouped(value:long long):String {`
- `function locale_format_int` — `function locale_format_int(value:long long,grouping:bool):String {`
- `function locale_format_double` — `function locale_format_double(value:double,decimals:long long,grouping:bool):Result<String,int> {`
- `function locale_currency` — `function locale_currency(value:double,symbol:bool,grouping:bool):Result<String,int> {`
- `function locale_atof` — `function locale_atof(text:string):Result<double,int> {`
- `function locale_atoi` — `function locale_atoi(text:string):Result<long long,int> {`
- `function locale_strcoll` — `function locale_strcoll(a:string,b:string):long long {`
- `function locale_strxfrm` — `function locale_strxfrm(text:string):String {`
- `function locale_collation_tailoring` — `function locale_collation_tailoring(name:string):long long { let trimmed=pyi_trim(name);`
- `function locale_turkic_lower` — `function locale_turkic_lower(text:string):String { let out=String(); let n=(long long)len(text);`

## Methods

- `clone():PyLocaleConv`
