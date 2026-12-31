# `std/nx/x509_issue.nx`

Import: `import "std/nx/x509_issue.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 13 top-level, 0 methods.

- `function x509_name` — `function x509_name(cn:String,org:String,country:String) :Result<String,int> {`
- `function x5ii_rdn` — `function x5ii_rdn(oid_text:string,value_der:String):String {`
- `class X509CertParams` — `class X509CertParams {`
- `function x5ii_extension` — `function x5ii_extension(oid_text:string,critical:bool, value:String):String {`
- `function x5ii_split_csv` — `function x5ii_split_csv(text:String):Vector<String> {`
- `function x5ii_ip_bytes` — `function x5ii_ip_bytes(text:String):String {`
- `function x5ii_extensions` — `function x5ii_extensions(params:X509CertParams, subject_spki_der:String):String {`
- `function x5ii_tbs` — `function x5ii_tbs(params:X509CertParams, subject_spki_der:String,alg_der:String):String {`
- `function x5ii_alg_der` — `function x5ii_alg_der(oid_text:string,with_null:bool):String {`
- `function x5ii_assemble` — `function x5ii_assemble(tbs:String,alg_der:String, signature:String):String {`
- `function x509_issue_rsa` — `function x509_issue_rsa(params:X509CertParams, subject_spki_der:String,ca_key:RsaPrivateKey) :Result<String,int> {`
- `function x509_issue_ecdsa` — `function x509_issue_ecdsa(params:X509CertParams, subject_spki_der:String,curve_name:string, ca_private_key:String):Result<String,int> {`
- `function x509_issue_ed25519` — `function x509_issue_ed25519(params:X509CertParams, subject_spki_der:String,ca_seed:String) :Result<String,int> {`
