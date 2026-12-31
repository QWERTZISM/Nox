# `std/unicode.nx`

Import: `import "std/unicode.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 43 top-level, 23 methods.

- `function unicode_is_scalar` — `function unicode_is_scalar(cp:long long):bool {`
- `class UnicodeReader` — `class UnicodeReader {`
- `function unicode_validate` — `function unicode_validate(data:String):bool {`
- `function unicode_validate_text` — `function unicode_validate_text(text:string):bool {`
- `function unicode_first_invalid` — `function unicode_first_invalid(data:String):long long {`
- `function unicode_count` — `function unicode_count(data:String) :Result<long long,long long> {`
- `function unicode_codepoints` — `function unicode_codepoints(data:String) :Result<Vector<long long>,long long> {`
- `class UniBuilder` — `class UniBuilder {`
- `function unicode_encode` — `function unicode_encode(cp:long long):Result<String,int> {`
- `function uni_blob_hex24` — `function uni_blob_hex24(blob:string,at:long long):long long {`
- `class UniTable` — `class UniTable {`
- `function uni_case_map` — `function uni_case_map(data:String,kind:long long) :Result<String,long long> {`
- `function unicode_lower` — `function unicode_lower(data:String) :Result<String,long long> {`
- `function unicode_upper` — `function unicode_upper(data:String) :Result<String,long long> {`
- `function unicode_casefold` — `function unicode_casefold(data:String) :Result<String,long long> {`
- `function unicode_lower_text` — `function unicode_lower_text(text:string) :Result<string,long long> {`
- `function unicode_upper_text` — `function unicode_upper_text(text:string) :Result<string,long long> {`
- `function unicode_casefold_text` — `function unicode_casefold_text(text:string) :Result<string,long long> {`
- `function unicode_is_cased` — `function unicode_is_cased(cp:long long):bool {`
- `function uni_title_map` — `function uni_title_map(data:String) :Result<String,long long> {`
- `function unicode_title` — `function unicode_title(data:String) :Result<String,long long> {`
- `function unicode_title_text` — `function unicode_title_text(text:string) :Result<string,long long> {`
- `function unicode_combining_class` — `function unicode_combining_class(cp:long long):long long {`
- `function uni_normalize` — `function uni_normalize(data:String,form:long long) :Result<String,long long> {`
- `function unicode_nfd` — `function unicode_nfd(data:String):Result<String,long long> {`
- `function unicode_nfc` — `function unicode_nfc(data:String):Result<String,long long> {`
- `function unicode_nfkd` — `function unicode_nfkd(data:String) :Result<String,long long> {`
- `function unicode_nfkc` — `function unicode_nfkc(data:String) :Result<String,long long> {`
- `function uni_normalize_text` — `function uni_normalize_text(text:string,form:long long) :Result<string,long long> {`
- `function unicode_nfd_text` — `function unicode_nfd_text(text:string) :Result<string,long long> {`
- `function unicode_nfc_text` — `function unicode_nfc_text(text:string) :Result<string,long long> {`
- `function unicode_nfkd_text` — `function unicode_nfkd_text(text:string) :Result<string,long long> {`
- `function unicode_nfkc_text` — `function unicode_nfkc_text(text:string) :Result<string,long long> {`
- `function uni_is_normalized` — `function uni_is_normalized(data:String,form:long long) :Result<bool,long long> {`
- `function unicode_is_normalized_nfd` — `function unicode_is_normalized_nfd(data:String) :Result<bool,long long> {`
- `function unicode_is_normalized_nfc` — `function unicode_is_normalized_nfc(data:String) :Result<bool,long long> {`
- `function unicode_is_normalized_nfkd` — `function unicode_is_normalized_nfkd(data:String) :Result<bool,long long> {`
- `function unicode_is_normalized_nfkc` — `function unicode_is_normalized_nfkc(data:String) :Result<bool,long long> {`
- `function uni_grapheme_break_local` — `function uni_grapheme_break_local(prev:long long, cur:long long):long long {`
- `function unicode_indic_conjunct_break` — `function unicode_indic_conjunct_break(cp:long long) :long long {`
- `function unicode_grapheme_boundaries` — `function unicode_grapheme_boundaries(data:String) :Result<Vector<long long>,long long> {`
- `function unicode_grapheme_count` — `function unicode_grapheme_count(data:String) :Result<long long,long long> {`
- `function unicode_graphemes` — `function unicode_graphemes(data:String) :Result<Vector<String>,long long> {`

## Methods

- `length():long long`
- `position():long long`
- `remaining():long long`
- `seek_byte(offset:long long):bool`
- `byte_at(i:long long):unsigned char`
- `substring(lo:long long,hi:long long) :String`
- `next_codepoint():Result<long long,int>`
- `peek_codepoint():Result<long long,int>`
- `reserve(total:long long):void`
- `append_cp(cp:long long):void`
- `append_owned(other:String):void`
- `finish():String`
- `lookup_delta(cp:long long) :long long`
- `lookup_multi(cp:long long) :long long`
- `multi_out(index:long long, i:long long):long long`
- `in_ranges(cp:long long):bool`
- `field(index:long long, field_no:long long):long long`
- `ccc(cp:long long):long long`
- `indic_conjunct_break(cp:long long) :long long`
- `record_count():long long`
- `hex_field(at:long long, width:long long):long long`
- `lookup_pair(first:long long, second:long long):long long`
- `grapheme_class(cp:long long) :long long`
