# `std/nx/base64.nx`

Import: `import "std/nx/base64.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 18 top-level, 0 methods.

- `function pyi_b64_char` — `function pyi_b64_char(v:long long,urlsafe:bool):unsigned char {`
- `function pyi_b64_value` — `function pyi_b64_value(b:unsigned char,urlsafe:bool):long long {`
- `function base64_b64encode` — `function base64_b64encode(data:String):String {`
- `function base64_urlsafe_b64encode` — `function base64_urlsafe_b64encode(data:String):String {`
- `function base64_b64encode_alt` — `function base64_b64encode_alt(data:String,urlsafe:bool):String {`
- `function base64_b64decode` — `function base64_b64decode(text:string):Result<String,int> {`
- `function base64_urlsafe_b64decode` — `function base64_urlsafe_b64decode(text:string):Result<String,int> {`
- `function pyi_b64_table` — `function pyi_b64_table(urlsafe:bool):String {`
- `function base64_b64decode_alt` — `function base64_b64decode_alt(text:string,urlsafe:bool):Result<String,int> {`
- `function pyi_b64decode_clean` — `function pyi_b64decode_clean(clean:String,table:String) :Result<String,int> {`
- `function base64_b64decode_owned` — `function base64_b64decode_owned(text:String):Result<String,int> {`
- `function base64_b32encode` — `function base64_b32encode(data:String):String {`
- `function base64_b32decode` — `function base64_b32decode(text:string):Result<String,int> {`
- `function base64_b16encode` — `function base64_b16encode(data:String):String {`
- `function pyi_ascii_upper_owned` — `function pyi_ascii_upper_owned(s:String):String {`
- `function base64_b16decode` — `function base64_b16decode(text:string):Result<String,int> {`
- `function base64_hexlify` — `function base64_hexlify(data:String):String {`
- `function base64_unhexlify` — `function base64_unhexlify(text:string):Result<String,int> {`
