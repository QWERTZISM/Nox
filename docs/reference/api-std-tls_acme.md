# `std/tls_acme.nx`

Import: `import "std/tls_acme.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 8 top-level, 7 methods.

- `function acme_b64u` — `function acme_b64u(data: String): String {`
- `function acme_hex_bytes` — `function acme_hex_bytes(hex: String): String {`
- `function acme_json_string` — `function acme_json_string(obj: PyJsonValue, key: string): String {`
- `function acme_json_strings` — `function acme_json_strings(obj: PyJsonValue, key: string) : Vector<String> {`
- `class AcmeResponse` — `class AcmeResponse {`
- `class AcmeResult` — `class AcmeResult {`
- `class AcmeOrder` — `class AcmeOrder {`
- `class AcmeClient` — `class AcmeClient {`

## Methods

- `header(name: string): String`
- `account_url_value(): String`
- `thumbprint_value(): String`
- `fetch_directory(): Result<long long, int>`
- `ensure_account(): Result<long long, int>`
- `key_authorization(token: string): String`
- `obtain(domains: Vector<String>, challenge: string, cert_out: string, key_out: string) : Result<AcmeResult, int>`
