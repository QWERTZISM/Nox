# `std/encoding_ascii.nx`

Import: `import "std/encoding_ascii.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 16 top-level, 5 methods.

- `class Base64Encoding` — `class Base64Encoding {`
- `function base64_std_encoding` — `function base64_std_encoding():Base64Encoding {`
- `function base64_url_encoding` — `function base64_url_encoding():Base64Encoding {`
- `function base64_raw_std_encoding` — `function base64_raw_std_encoding():Base64Encoding {`
- `function base64_raw_url_encoding` — `function base64_raw_url_encoding():Base64Encoding {`
- `function hex_encode` — `function hex_encode(data:String):String {`
- `function hex_encode_upper` — `function hex_encode_upper(data:String):String {`
- `function hex_decode` — `function hex_decode(text:string):Result<String,long long> {`
- `function hex_dump` — `function hex_dump(data:String):String {`
- `function enc_b32_alphabet` — `function enc_b32_alphabet(hex_alphabet:bool):string {`
- `function base32_encode` — `function base32_encode(data:String,hex_alphabet:bool, padding:bool):String {`
- `function base32_decode` — `function base32_decode(text:string,hex_alphabet:bool, padding:bool):Result<String,long long> {`
- `function ascii85_encode` — `function ascii85_encode(data:String):String {`
- `function ascii85_decode` — `function ascii85_decode(text:string):Result<String,long long> {`
- `function qp_encode` — `function qp_encode(data:String):String {`
- `function qp_decode` — `function qp_decode(text:string):Result<String,int> {`

## Methods

- `with_padding(on:bool):Base64Encoding`
- `strict_on():Base64Encoding`
- `encoded_len(n:long long):long long`
- `encode(data:String):String`
- `decode(text:string) :Result<String,long long>`
