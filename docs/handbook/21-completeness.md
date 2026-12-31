# Completeness: HTTP/2, gRPC, MySQL, C structs by value

## The problem

Four gaps blocked common production shapes: C libraries taking
structs by value could not be called, HTTP/2 and gRPC services
could not be spoken, and MySQL databases could not be reached.

## Why this feature exists

Each piece is pure Nox over the existing socket seam, so a
backend needs no foreign runtime: aggregate ABI coercion in the
compiler, HTTP/2 with HPACK, protobuf wire format with .proto
codegen, gRPC over HTTP/2, and the MySQL wire protocol.

## What breaks without it

Without aggregate coercion, struct-by-value C APIs need hand
written scalar wrappers. Without HTTP/2/gRPC, modern service
meshes are unreachable. Without MySQL, a large class of existing
databases is unreachable.

## Syntax

```Nox
import "std:web/http2";
import "std:web/grpc";
import "std:web/mysql";
```

Library-mode and `extern` signatures may pass and return structs;
the compiler emits the target C ABI coercion (SysV, AAPCS64,
Win64, RISC-V, AAPCS32). Classes and closures cannot cross.

HTTP/2 is h2c (cleartext prior knowledge); TLS ALPN is not
claimed yet. gRPC supports unary and streaming calls with
identity compression. MySQL supports prepared statements and a
pool; proof is fake-server based and non-TLS RSA full auth is
not implemented.

## Exercise

Generate stubs from a one-message .proto file with
`tools/proto_codegen.py` and encode a message with the generated
class; check the bytes against the protobuf golden vectors in
`tests/http2_grpc.py`.

## Common mistake

Assuming HTTP/2 implies TLS: browsers require ALPN over TLS,
which the ssl seam does not select yet — use h2c behind a proxy
or a direct client until ALPN lands.
