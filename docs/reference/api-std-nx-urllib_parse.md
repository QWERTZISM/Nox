# `std/nx/urllib_parse.nx`

Import: `import "std/nx/urllib_parse.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 15 top-level, 1 methods.

- `function pyi_url_unreserved` — `function pyi_url_unreserved(b:unsigned char):bool {`
- `function urllib_parse_quote` — `function urllib_parse_quote(text:string):String {`
- `function urllib_parse_quote_safe` — `function urllib_parse_quote_safe(text:string,safe:string):String {`
- `function urllib_parse_quote_owned` — `function urllib_parse_quote_owned(text:String):String {`
- `function urllib_parse_quote_plus` — `function urllib_parse_quote_plus(text:string):String {`
- `function urllib_parse_unquote` — `function urllib_parse_unquote(text:string):String {`
- `function urllib_parse_unquote_plus` — `function urllib_parse_unquote_plus(text:string):String {`
- `class PyUrlParts` — `class PyUrlParts {`
- `function urllib_parse_urlparse` — `function urllib_parse_urlparse(url:string):PyUrlParts {`
- `function urllib_parse_urlunparse` — `function urllib_parse_urlunparse(parts:PyUrlParts):String {`
- `function urllib_parse_parse_qsl` — `function urllib_parse_parse_qsl(query:string):Vector<Vector<String>> {`
- `function urllib_parse_parse_qs` — `function urllib_parse_parse_qs(query:string):HashMap<string,Vector<String>> {`
- `function urllib_parse_urlencode` — `function urllib_parse_urlencode(pairs:Vector<Vector<String>>):String {`
- `function urllib_parse_urljoin` — `function urllib_parse_urljoin(base:string,url:string):String {`
- `function pyi_url_normalize_path` — `function pyi_url_normalize_path(path:String):String {`

## Methods

- `clone():PyUrlParts`
