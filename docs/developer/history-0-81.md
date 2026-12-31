# 0.81 — Completeness

State-of-the-art queue item 5: aggregate ABI + HTTP/2 +
gRPC/protobuf + MySQL.

- Aggregate struct-by-value C ABI coercion (SysV eightbyte
  classification, AAPCS64 HFA/indirect, Win64 size rule, RISC-V
  LP64D FP pairs, AAPCS32) in both frontends; library-mode
  rejection removed. Executed vs C both directions: x86-64,
  aarch64/riscv64/armv7 qemu-user, Win64 Wine; macOS compile-only.
- `std/web/hpack.nx` + `http2.nx`: RFC 9113 client+server, HPACK
  with Huffman encode/decode, multiplexing, flow control. h2c
  loopback; curl/nghttp2 and Node interop executed. TLS ALPN not
  claimed (ssl seam remainder). http2.nx is 1,772 lines (L008
  warning; connection class split is recorded debt).
- `std/web/protobuf.nx` + `tools/proto_codegen.py`: wire format,
  unknown-field preservation, .proto subset codegen.
  `std/web/grpc.nx`: unary + streaming over HTTP/2 loopback;
  real-gRPC interop skipped (no grpc/protoc in VM), identity
  compression only, aggregate handler boundary.
- `std/web/mysql.nx`: HandshakeV10, native + caching_sha2 fast
  auth, prepared statements, pool. Fake-server proof (no live
  mysqld); non-TLS RSA full auth unimplemented (err 1007).
