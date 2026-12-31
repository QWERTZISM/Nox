# `std/unicode_collate.nx`

Import: `import "std/unicode_collate.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 10 top-level, 4 methods.

- `function uni_collate_pack` — `function uni_collate_pack(primary:long long, secondary:long long,ter_byte:long long):long long {`
- `function uni_collate_level_text` — `function uni_collate_level_text(weights:Vector<long long>, separator:bool):String {`
- `class UnicodeCollator` — `class UnicodeCollator {`
- `function unicode_collation_key` — `function unicode_collation_key(data:String) :Result<String,long long> {`
- `function unicode_collate_compare` — `function unicode_collate_compare(a:String,b:String) :Result<long long,long long> {`
- `function unicode_collate_compare_text` — `function unicode_collate_compare_text(a:string,b:string) :Result<long long,long long> {`
- `function unicode_collate_locale_id` — `function unicode_collate_locale_id(name:string):long long {`
- `function unicode_collation_key_locale` — `function unicode_collation_key_locale(data:String, locale:long long):Result<String,long long> {`
- `function unicode_collate_compare_locale` — `function unicode_collate_compare_locale(a:String,b:String, locale:long long):Result<long long,long long> {`
- `function unicode_collate_compare_locale_text` — `function unicode_collate_compare_locale_text(a:string, b:string,locale_name:string) :Result<long long,long long> {`

## Methods

- `set_locale(id:long long):bool`
- `locale_id():long long`
- `collation_key(data:String) :Result<String,long long>`
- `compare(a:String,b:String) :Result<long long,long long>`
