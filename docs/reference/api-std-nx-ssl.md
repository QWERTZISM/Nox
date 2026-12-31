# `std/nx/ssl.nx`

Import: `import "std/nx/ssl.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 21 top-level, 45 methods.

- `function ssl_CERT_NONE` — `function ssl_CERT_NONE():long long {return 0;}`
- `function ssl_CERT_OPTIONAL` — `function ssl_CERT_OPTIONAL():long long {return 1;}`
- `function ssl_CERT_REQUIRED` — `function ssl_CERT_REQUIRED():long long {return 2;}`
- `function ssl_last_error` — `function ssl_last_error():String {`
- `function ssl_last_verify_code` — `function ssl_last_verify_code():long long {`
- `class PyTlsSocket` — `class PyTlsSocket {`
- `class PySslContext` — `class PySslContext {`
- `function ssl_create_default_context` — `function ssl_create_default_context():Result<PySslContext,int> {`
- `function ssl_client_context` — `function ssl_client_context(verify_mode:long long):Result<PySslContext,int> {`
- `function ssl_server_context` — `function ssl_server_context(certfile:string,keyfile:string):Result<PySslContext,int> {`
- `function ssl_create_unverified_context` — `function ssl_create_unverified_context():Result<PySslContext,int> {`
- `function ssl_server_context_mtls` — `function ssl_server_context_mtls(certfile:string,keyfile:string,verify_mode:long long,cafile:string):Result<PySslContext,int> {`
- `function ssl_client_context_cert` — `function ssl_client_context_cert(verify_mode:long long,certfile:string,keyfile:string):Result<PySslContext,int> {`
- `function ssl_x509_inspect_file` — `function ssl_x509_inspect_file(path:string):Result<String,int> {`
- `function ssl_x509_inspect_pem` — `function ssl_x509_inspect_pem(pem:String):Result<String,int> {`
- `function ssl_x509_verify_pair` — `function ssl_x509_verify_pair(certfile:string,keyfile:string):Result<long long,int> {`
- `function ssl_x509_selfsigned` — `function ssl_x509_selfsigned(cert_out:string,key_out:string,cn:string,sans:string,days:long long,acme_hex:string):Result<long long,int> {`
- `function ssl_x509_csr` — `function ssl_x509_csr(key_out:string,cn:string,sans:string):Result<String,int> {`
- `function ssl_ec_account_key` — `function ssl_ec_account_key(path:string):Result<String,int> {`
- `function ssl_ec_sign` — `function ssl_ec_sign(path:string,message:String):Result<String,int> {`
- `function ssl_context_borrowed` — `function ssl_context_borrowed(handle:int,server:bool,verify_mode:long long):PySslContext {`

## Methods

- `fileno():long long`
- `is_closed():bool`
- `close():void`
- `send(data:String):Result<long long,int>`
- `sendall(data:String):Result<long long,int>`
- `send_text(text:string):Result<long long,int>`
- `recv(max:long long):Result<String,int>`
- `recv_line(limit:long long):Result<String,int>`
- `recv_exactly(n:long long):Result<String,int>`
- `version():String`
- `cipher():String`
- `peer_subject():String`
- `alpn():String`
- `session_export():String`
- `session_reused():bool`
- `info():String`
- `sni_hostname():String`
- `settimeout_ms(ms:long long) :Result<long long,int>`
- `verify_result():long long`
- `handle():int`
- `disown():void`
- `is_server():bool`
- `verify_mode_value():long long`
- `close():void`
- `load_verify_locations(cafile:string):Result<long long,int>`
- `load_cert_chain(certfile:string,keyfile:string):Result<long long,int>`
- `set_min_version(version:long long):Result<long long,int>`
- `set_alpn_protocols(protocols:string) :Result<long long,int>`
- `set_max_version(version:long long):Result<long long,int>`
- `set_ciphers(list:string):Result<long long,int>`
- `set_ciphersuites(list:string):Result<long long,int>`
- `set_groups(list:string):Result<long long,int>`
- `set_verify_mode(mode:long long):Result<long long,int>`
- `set_client_ca(cafile:string):Result<long long,int>`
- `set_session_tickets(on:bool):Result<long long,int>`
- `set_session_cache(mode:long long,timeout_s:long long):Result<long long,int>`
- `rotate_ticket_keys():Result<long long,int>`
- `add_sni_cert(hostname:string,certfile:string,keyfile:string):Result<long long,int>`
- `clear_sni_certs():Result<long long,int>`
- `set_sni_strict(on:bool):Result<long long,int>`
- `load_cert_chain_mem(pem:String):Result<long long,int>`
- `load_key_file(keyfile:string):Result<long long,int>`
- `load_key_mem(pem:String):Result<long long,int>`
- `wrap_socket_session(sock:PySocket,server_hostname:string,session:String):Result<PyTlsSocket,int>`
- `wrap_socket(sock:PySocket,server_hostname:string):Result<PyTlsSocket,int>`
