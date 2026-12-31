# `std/nx/socket.nx`

Import: `import "std/nx/socket.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 26 top-level, 32 methods.

- `function socket_AF_INET` — `function socket_AF_INET():long long {return 2;}`
- `function socket_AF_INET6` — `function socket_AF_INET6():long long {return 10;}`
- `function socket_AF_UNSPEC` — `function socket_AF_UNSPEC():long long {return 0;}`
- `function socket_SOCK_STREAM` — `function socket_SOCK_STREAM():long long {return 1;}`
- `function socket_SOCK_DGRAM` — `function socket_SOCK_DGRAM():long long {return 2;}`
- `function socket_SHUT_RD` — `function socket_SHUT_RD():long long {return 0;}`
- `function socket_SHUT_WR` — `function socket_SHUT_WR():long long {return 1;}`
- `function socket_SHUT_RDWR` — `function socket_SHUT_RDWR():long long {return 2;}`
- `function socket_SOL_SOCKET` — `function socket_SOL_SOCKET():long long {return 1;}`
- `function socket_SO_REUSEADDR` — `function socket_SO_REUSEADDR():long long {return 2;}`
- `function socket_IPPROTO_TCP` — `function socket_IPPROTO_TCP():long long {return 6;}`
- `function socket_TCP_NODELAY` — `function socket_TCP_NODELAY():long long {return 1;}`
- `class PySockAddr` — `class PySockAddr {`
- `class PyDatagram` — `class PyDatagram {`
- `class PyAddrInfo` — `class PyAddrInfo {`
- `function pyi2_parse_addr` — `function pyi2_parse_addr(text:String):PySockAddr {`
- `class PySocket` — `class PySocket {`
- `function socket_socket` — `function socket_socket(family:long long,type:long long):Result<PySocket,int> {`
- `function socket_create_connection` — `function socket_create_connection(host:string,port:long long,timeout_ms:long long):Result<PySocket,int> {`
- `function socket_getaddrinfo` — `function socket_getaddrinfo(host:string,port:long long,socktype:long long):Result<Vector<PyAddrInfo>,int> {`
- `function socket_gethostbyname` — `function socket_gethostbyname(host:string):Result<String,int> {`
- `function socket_gethostname` — `function socket_gethostname():String {`
- `class PyPollEvent` — `class PyPollEvent {`
- `class PyPoll` — `class PyPoll {`
- `function socket_select_readable` — `function socket_select_readable(fds:Vector<long long>,timeout_ms:long long):Result<Vector<long long>,int> {`
- `function socket_borrowed` — `function socket_borrowed(fd:long long):PySocket {`

## Methods

- `clone():PySockAddr`
- `fileno():long long`
- `family():long long`
- `type():long long`
- `is_closed():bool`
- `gettimeout_ms():long long`
- `disown():void`
- `close():void`
- `detach_fd():int`
- `settimeout_ms(ms:long long):Result<long long,int>`
- `settimeout(seconds:double):Result<long long,int>`
- `setblocking(blocking:bool):Result<long long,int>`
- `setsockopt(level:long long,opt:long long,value:long long):Result<long long,int>`
- `bind(host:string,port:long long):Result<long long,int>`
- `listen(backlog:long long):Result<long long,int>`
- `accept():Result<PySocket,int>`
- `connect(host:string,port:long long):Result<long long,int>`
- `connect_ex(host:string,port:long long):long long`
- `close_graceful():void`
- `shutdown(how:long long):Result<long long,int>`
- `send(data:String):Result<long long,int>`
- `sendall(data:String):Result<long long,int>`
- `send_text(text:string):Result<long long,int>`
- `recv(max:long long):Result<String,int>`
- `recv_line(limit:long long):Result<String,int>`
- `recv_exactly(n:long long):Result<String,int>`
- `sendto(data:String,host:string,port:long long):Result<long long,int>`
- `recvfrom(max:long long):Result<PyDatagram,int>`
- `getsockname():Result<PySockAddr,int>`
- `getpeername():Result<PySockAddr,int>`
- `register(fd:long long,events:long long):void`
- `poll(timeout_ms:long long):Result<Vector<PyPollEvent>,int>`
