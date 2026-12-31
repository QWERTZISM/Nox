# `std/fuzz.nx`

Import: `import "std/fuzz.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 9 top-level, 16 methods.

- `closure send FuzzBody` — `closure send FuzzBody(data:String):long long;`
- `class FuzzResult` — `class FuzzResult {`
- `function fuzz_hex_encode` — `function fuzz_hex_encode(data:String):String {`
- `function fuzz_hex_value` — `function fuzz_hex_value(byte_value:unsigned char):long long {`
- `function fuzz_hex_decode` — `function fuzz_hex_decode(text:String):Result<String,int> {`
- `function fuzz_hash` — `function fuzz_hash(data:String):long long {`
- `function fuzz_hash_name` — `function fuzz_hash_name(data:String):String {`
- `class FuzzEngine` — `class FuzzEngine {`
- `function fuzz_minimize` — `function fuzz_minimize(body:FuzzBody,input:String, code:long long):String {`

## Methods

- `report():String`
- `add_seed(data:String):void`
- `add_seed_text(data:string):void`
- `add_dictionary(word:string):void`
- `set_seed(seed:long long):void`
- `set_max_input(max_input:long long):void`
- `set_corpus_dir(dir:string):void`
- `next_random():unsigned long long`
- `random_below(bound:long long):long long`
- `corpus_length():long long`
- `mutate():String`
- `mutate_once(data:String):String`
- `run(body:FuzzBody,max_iterations:long long, max_ms:long long):FuzzResult`
- `finish_failure(result:FuzzResult, body:FuzzBody,code:long long,input:String, started_ns:long long):FuzzResult`
- `persist(data:String):String`
- `load_corpus(dir:string):Result<long long,int>`
