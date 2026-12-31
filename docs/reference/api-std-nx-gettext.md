# `std/nx/gettext.nx`

Import: `import "std/nx/gettext.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 5 top-level, 29 methods.

- `class PyPluralExpr` — `class PyPluralExpr {`
- `function gettext_plural_index` — `function gettext_plural_index(expression:string,n:long long):Result<long long,int> {`
- `class PyTranslations` — `class PyTranslations {`
- `function gettext_null_translations` — `function gettext_null_translations():PyTranslations {`
- `function gettext_catalog` — `function gettext_catalog(domain:string,pairs:Vector<Vector<String>>):PyTranslations {`

## Methods

- `clone():PyPluralExpr`
- `has_failed():bool`
- `at_end():bool`
- `skip_space():void`
- `peek():long long`
- `eat(byte:long long):bool`
- `parse_expr():long long`
- `parse_or():long long`
- `parse_and():long long`
- `parse_equality():long long`
- `parse_relational():long long`
- `parse_additive():long long`
- `parse_term():long long`
- `parse_unary():long long`
- `parse_primary():long long`
- `clone():PyTranslations`
- `domain_name():String`
- `length():long long`
- `add(msgid:string,msgstr:string):void`
- `add_plural(msgid:string,forms:Vector<string>):void`
- `set_plural_forms_header(header:string):Result<long long,int>`
- `set_plural_forms(nplurals:long long,expression:string):Result<long long,int>`
- `plural_count():long long`
- `gettext(msgid:string):String`
- `has_translation(msgid:string):bool`
- `add_context(context:string,msgid:string,msgstr:string):void`
- `pgettext(context:string,msgid:string):String`
- `ngettext(singular:string,plural:string,n:long long):String`
- `info():String`
