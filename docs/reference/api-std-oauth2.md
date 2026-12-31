# `std/oauth2.nx`

Import: `import "std/oauth2.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 19 top-level, 2 methods.

- `function oauth2i_b64url` — `function oauth2i_b64url(data:String):String {`
- `function oauth2_pkce_verifier_valid` — `function oauth2_pkce_verifier_valid(verifier:string):bool {`
- `function oauth2_pkce_generate_verifier` — `function oauth2_pkce_generate_verifier() :Result<String,int> {`
- `function oauth2_pkce_challenge_s256` — `function oauth2_pkce_challenge_s256(verifier:string) :Result<String,int> {`
- `function oauth2_pkce_challenge_plain` — `function oauth2_pkce_challenge_plain(verifier:string) :Result<String,int> {`
- `function oauth2_pkce_verify` — `function oauth2_pkce_verify(verifier:string, challenge:string,method:string):bool {`
- `function oauth2_generate_state` — `function oauth2_generate_state():Result<String,int> {`
- `function oauth2_generate_nonce` — `function oauth2_generate_nonce():Result<String,int> {`
- `class OAuth2Params` — `class OAuth2Params {`
- `function oauth2_authorize_url` — `function oauth2_authorize_url(base:string,client_id:string, redirect_uri:string,scope:string,state:string, code_challenge:string,code_challenge_method:string, nonce:string):String {`
- `function oauth2_token_request_body` — `function oauth2_token_request_body(client_id:string, code:string,redirect_uri:string, code_verifier:string):String {`
- `function oauth2_refresh_request_body` — `function oauth2_refresh_request_body(client_id:string, refresh_token:string,scope:string):String {`
- `function oauth2_client_credentials_body` — `function oauth2_client_credentials_body(client_id:string, scope:string):String {`
- `function oauth2_basic_auth_header` — `function oauth2_basic_auth_header(client_id:string, client_secret:string):String {`
- `class OAuth2Token` — `class OAuth2Token {`
- `class OAuth2Error` — `class OAuth2Error {`
- `function oauth2i_string_field` — `function oauth2i_string_field(value:PyJsonValue,name:string) :String {`
- `function oauth2_parse_token_response` — `function oauth2_parse_token_response(body:string) :Result<OAuth2Token,int> {`
- `function oauth2_parse_error_response` — `function oauth2_parse_error_response(body:string) :Result<OAuth2Error,int> {`

## Methods

- `add(name:string,value:string):void`
- `finish():String`
