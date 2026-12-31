# `std/nx/random.nx`

Import: `import "std/nx/random.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 18 methods.

- `function pyi_mt_default_state` — `function pyi_mt_default_state():Vector<unsigned long long> {`
- `class PyRandom` — `class PyRandom {`
- `function random_random` — `function random_random(seed:long long):double {`

## Methods

- `seed(value:long long):void`
- `seed_int(seed:long long):void`
- `seed_bytes(data:String):void`
- `seed_os():void`
- `getrandbits32():unsigned long long`
- `getrandbits(k:long long):Result<unsigned long long,int>`
- `random():double`
- `randrange(stop:long long):Result<long long,int>`
- `randrange2(start:long long,stop:long long):Result<long long,int>`
- `randrange_step(start:long long,stop:long long,step:long long):Result<long long,int>`
- `randint(a:long long,b:long long):Result<long long,int>`
- `uniform(a:double,b:double):double`
- `choice_i64(values:Vector<long long>):Result<long long,int>`
- `choice_string(values:Vector<string>):Result<string,int>`
- `shuffle_i64(values:Vector<long long>):Vector<long long>`
- `sample_i64(values:Vector<long long>,k:long long):Result<Vector<long long>,int>`
- `gauss(mu:double,sigma:double):double`
- `randbytes(n:long long):Result<String,int>`
