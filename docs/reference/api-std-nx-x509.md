# `std/nx/x509.nx`

Import: `import "std/nx/x509.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 21 top-level, 2 methods.

- `class X509Certificate` — `class X509Certificate {`
- `function x5i_oid_name` — `function x5i_oid_name(oid:String):String {`
- `function x5i_name_string` — `function x5i_name_string(name_der:String):String {`
- `function x5i_alg_oid` — `function x5i_alg_oid(alg_der:String):Result<String,int> {`
- `function x5i_join` — `function x5i_join(existing:String,item:String):String {`
- `function x5i_ip_string` — `function x5i_ip_string(content:String):String {`
- `function x509_parse_der` — `function x509_parse_der(der:String) :Result<X509Certificate,int> {`
- `class X509ExtInfo` — `class X509ExtInfo {`
- `function x5i_parse_extension` — `function x5i_parse_extension(oid:String,value:String) :Result<X509ExtInfo,int> {`
- `function x509_parse_pem` — `function x509_parse_pem(pem:String) :Result<X509Certificate,int> {`
- `function x5i_sig_hash` — `function x5i_sig_hash(oid:String):string {`
- `function x509_verify_signature` — `function x509_verify_signature(cert:X509Certificate, issuer_spki_der:String):Result<bool,int> {`
- `function x509_is_self_signed` — `function x509_is_self_signed(cert:X509Certificate) :Result<bool,int> {`
- `function x5i_lower` — `function x5i_lower(text:String):String {`
- `function x5i_dns_match` — `function x5i_dns_match(pattern:String,hostname:String):bool {`
- `function x509_verify_hostname` — `function x509_verify_hostname(cert:X509Certificate, hostname:String):bool {`
- `class X5iPssParams` — `class X5iPssParams {`
- `function x5i_hash_oid_name` — `function x5i_hash_oid_name(oid:String):string {`
- `function x5i_pss_params` — `function x5i_pss_params(alg_der:String) :Result<X5iPssParams,int> {`
- `function x5i_pem_bundle_ders` — `function x5i_pem_bundle_ders(pem:String) :Result<Vector<String>,int> {`
- `function x509_verify_chain` — `function x509_verify_chain(leaf_der:String, intermediates_pem:String,roots_pem:String, epoch:long long,hostname:String):Result<bool,int> {`

## Methods

- `valid_at(epoch:long long):bool`
- `fingerprint_sha256():String`
