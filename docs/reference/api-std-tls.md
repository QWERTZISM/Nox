# `std/tls.nx`

Import: `import "std/tls.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 23 top-level, 22 methods.

- `function tls_VERSION_TLS12` — `function tls_VERSION_TLS12():long long {return 12;}`
- `function tls_VERSION_TLS13` — `function tls_VERSION_TLS13():long long {return 13;}`
- `function tls_NO_CLIENT_CERT` — `function tls_NO_CLIENT_CERT():long long {return 0;}`
- `function tls_REQUEST_CLIENT_CERT` — `function tls_REQUEST_CLIENT_CERT():long long {return 1;}`
- `function tls_REQUIRE_CLIENT_CERT` — `function tls_REQUIRE_CLIENT_CERT():long long {return 2;}`
- `function tls_cipher_openssl_name` — `function tls_cipher_openssl_name(go_name:string):Result<String,int> {`
- `function tls_is_tls13_suite` — `function tls_is_tls13_suite(name:string):bool {`
- `function tls_info_value` — `function tls_info_value(info:String,key:string):String {`
- `class TlsCertInfo` — `class TlsCertInfo {`
- `function tls_parse_cert_info` — `function tls_parse_cert_info(text:String):TlsCertInfo {`
- `function tls_inspect_cert_file` — `function tls_inspect_cert_file(path:string):Result<TlsCertInfo,int> {`
- `function tls_inspect_cert_pem` — `function tls_inspect_cert_pem(pem:String):Result<TlsCertInfo,int> {`
- `class TlsCertificate` — `class TlsCertificate {`
- `function tls_load_key_pair` — `function tls_load_key_pair(cert_file:string,key_file:string) :Result<TlsCertificate,int> {`
- `function tls_selfsigned` — `function tls_selfsigned(cert_out:string,key_out:string,cn:string, sans:string,days:long long) :Result<TlsCertificate,int> {`
- `class TlsConfig` — `class TlsConfig {`
- `class TlsCertStore` — `class TlsCertStore {`
- `class TlsSessionCache` — `class TlsSessionCache {`
- `function tls_dial` — `function tls_dial(host:string,port:long long,config:TlsConfig) :Result<PyTlsSocket,int> {`
- `function tls_dial_session` — `function tls_dial_session(host:string,port:long long, config:TlsConfig,session:String) :Result<PyTlsSocket,int> {`
- `class TlsListener` — `class TlsListener {`
- `function tls_listen` — `function tls_listen(host:string,port:long long,config:TlsConfig) :Result<TlsListener,int> {`
- `function tls_listen_store` — `function tls_listen_store(host:string,port:long long, config:TlsConfig,store:TlsCertStore, use_store:bool) :Result<TlsListener,int> {`

## Methods

- `clone():TlsCertInfo`
- `valid_at(epoch:long long):bool`
- `clone():TlsCertificate`
- `reload():Result<long long,int>`
- `clone():TlsConfig`
- `validate():Result<long long,int>`
- `split_suites():Result<String,int>`
- `build_client_context() :Result<PySslContext,int>`
- `build_server_context() :Result<PySslContext,int>`
- `sni_count():long long`
- `add_sni(hostname:string,cert_file:string, key_file:string) :Result<long long,int>`
- `apply(ctx_handle:int) :Result<long long,int>`
- `reload(ctx_handle:int) :Result<long long,int>`
- `reload_if_changed(ctx_handle:int) :Result<long long,int>`
- `changed():bool`
- `length():long long`
- `fetch(key:string):String`
- `put(key:string,session:String):void`
- `set_accept_timeout_ms(ms:long long) :Result<long long,int>`
- `accept():Result<PyTlsSocket,int>`
- `rotate_ticket_keys():Result<long long,int>`
- `close():void`
