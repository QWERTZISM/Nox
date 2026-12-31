# `std/nx/ftplib.nx`

Import: `import "std/nx/ftplib.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 16 methods.

- `class PyFtpReply` — `class PyFtpReply {`
- `class PyFtp` — `class PyFtp {`
- `function ftplib_ftp` — `function ftplib_ftp(timeout_ms:long long):PyFtp {`

## Methods

- `getwelcome():String`
- `close():void`
- `sendcmd(command:string):Result<PyFtpReply,int>`
- `connect(host:string, port:long long):Result<PyFtpReply,int>`
- `login(user:string, password:string):Result<PyFtpReply,int>`
- `pwd():Result<String,int>`
- `cwd(path:string):Result<PyFtpReply,int>`
- `nlst(path:string):Result<Vector<String>,int>`
- `retrbinary(name:string):Result<String,int>`
- `storbinary(name:string, data:String):Result<PyFtpReply,int>`
- `delete(name:string):Result<PyFtpReply,int>`
- `mkd(path:string):Result<PyFtpReply,int>`
- `rmd(path:string):Result<PyFtpReply,int>`
- `rename(from_name:string, to_name:string):Result<PyFtpReply,int>`
- `size(name:string):Result<long long,int>`
- `quit():Result<PyFtpReply,int>`
