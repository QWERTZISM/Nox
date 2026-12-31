# `std/nx/smtplib.nx`

Import: `import "std/nx/smtplib.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 3 top-level, 15 methods.

- `class PySmtpReply` — `class PySmtpReply {`
- `class PySmtp` — `class PySmtp {`
- `function smtplib_smtp` — `function smtplib_smtp(timeout_ms:long long):PySmtp {`

## Methods

- `close():void`
- `command(line:string):Result<PySmtpReply,int>`
- `connect(host:string, port:long long):Result<PySmtpReply,int>`
- `connect_tls(host:string,port:long long, context:PySslContext):Result<PySmtpReply,int>`
- `ehlo(name:string):Result<PySmtpReply,int>`
- `has_extn(name:string):bool`
- `starttls(context:PySslContext):Result<PySmtpReply,int>`
- `login(user:string, password:string):Result<PySmtpReply,int>`
- `mail(from_addr:string):Result<PySmtpReply,int>`
- `rcpt(to_addr:string):Result<PySmtpReply,int>`
- `data(message:String):Result<PySmtpReply,int>`
- `sendmail(from_addr:string, recipients:Vector<String>, message:String):Result<PySmtpReply,int>`
- `noop():Result<PySmtpReply,int>`
- `rset():Result<PySmtpReply,int>`
- `quit():Result<PySmtpReply,int>`
