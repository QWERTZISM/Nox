# TLS, mTLS, SNI and ACME (0.95)

## The problem

A backend that speaks HTTPS needs more than one
certificate and one handshake: several hostnames on one
port (SNI), clients that prove who they are (mTLS),
certificates that rotate without dropping connections,
session resumption so repeat clients skip the full
handshake, a cipher/version policy you can state and
enforce, and certificates obtained and renewed
automatically (ACME) instead of by hand.

## Why this feature exists

`import "std/tls.nx";` gives the Go `crypto/tls` shapes:
a `TlsConfig` you validate before use, a `TlsCertStore`
that maps hostnames to certificate pairs and reloads
rotated files, `tls_dial`/`tls_listen` helpers, and a
session cache. `import "std/tls_acme.nx";` adds the ACME
client: directory, account, order, http-01 and
tls-alpn-01 challenges, finalize, download. Verification
is on by default; skipping it is an explicit, labelled
opt-out.

## What breaks without it

Hand-rolled TLS policy fails silently: a cipher list
OpenSSL cannot select falls back to defaults, an unknown
SNI hostname gets the wrong certificate, a rotated cert
needs a restart, a client without a certificate is
accepted by a server that meant to require one. Here each
of those is a checked error or a tested behaviour —
`tests/tls.py` proves them on loopback against Python's
TLS stack and a labelled local fake ACME server.

## Try it

```Nox
import "std/tls.nx";
let config=TlsConfig();
config.min_version=13;
config.cipher_suites.append("TLS_AES_256_GCM_SHA384");
config.alpn.append("h2,http/1.1");
let valid=config.validate();
print("config valid",valid.is_ok());
let split_r=config.split_suites();
let split=split_r.take();
print("suites",split.to_string());
let bad=TlsConfig();
bad.min_version=13;
bad.max_version=12;
let bad_r=bad.validate();
print("bad range rejected",bad_r.is_err());
let cache=TlsSessionCache(2);
cache.put("example.test:443",String.from("session-bytes"));
let fetched=cache.fetch("example.test:443");
print("cached",fetched.to_string());
```

```output
config valid true
suites |TLS_AES_256_GCM_SHA384
bad range rejected true
cached session-bytes
```

Serving and dialling use the same config object:
`tls_listen("127.0.0.1",8443,config)` with
`cert_file`/`key_file` set, `tls_dial(host,port,config)`
with `root_ca_file` set. For several hostnames, build a
`TlsCertStore`, `add_sni("a.test",cert,key)` per name, and
`tls_listen_store(...)` — rotated files are reloaded
before each accept. Full contract: TLS.md in the tree
root.

## Exercise

Generate a self-signed pair with `tls_selfsigned`, serve
it with `tls_listen`, and dial it with `tls_dial` using
the cert as `root_ca_file`. Print `info()` on both ends.
Then set `client_auth=2` with a client CA and watch an
anonymous client get rejected while a certificated one
shows up as `peer_subject`.

## Common mistake

Exporting a TLS 1.3 session immediately after the
handshake. Tickets arrive after the handshake, so read
application data first, then `session_export()` — and
check `session_reused()` on the next connection instead
of assuming resumption happened. The same caution applies
to ACME challenge ports: 80/443 are what a public CA
uses; the configurable ports exist for local fake-server
testing only.
