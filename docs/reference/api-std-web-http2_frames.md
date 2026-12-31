# `std/web/http2_frames.nx`

Internal frames layer of the HTTP/2 module,
split from `std/web/http2.nx` in 0.85. Import the
facade instead: `import "std/web/http2.nx";`. The
public declarations are also documented on the
[http2 reference page](api-std-web-http2.md).

Import: `import "std/web/http2_frames.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 1 methods.

- `class H2ConnectionFrames` — `abstract class H2ConnectionFrames extends H2ConnectionCore {`

## Methods

- `pump_once():Result<long long,int>`
