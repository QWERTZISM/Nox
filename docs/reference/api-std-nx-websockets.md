# `std/nx/websockets.nx`

Import: `import "std/nx/websockets.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 11 methods.

- `class PyWebSocketMessage` — `class PyWebSocketMessage {`
- `class PyWebSocket` — `class PyWebSocket {`
- `function websockets_connect` — `function websockets_connect(host:string,port:long long, path:string):Result<PyWebSocket,int> {`

## Methods

- `is_text():bool`
- `is_binary():bool`
- `is_close():bool`
- `is_closed():bool`
- `get_close_code():long long`
- `settimeout_ms(ms:long long):Result<long long,int>`
- `send_text(text:string):Result<long long,int>`
- `send_bytes(data:String):Result<long long,int>`
- `ping(payload:String):Result<long long,int>`
- `recv():Result<PyWebSocketMessage,int>`
- `close(code:long long):Result<long long,int>`
