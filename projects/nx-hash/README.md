# nx-hash — checksum CLI (item 13 tranche C)

Dogfoods `std/nx/hashlib.nx` and `std/stream.nx`, sha256sum-shaped.

```sh
(cd projects/nx-hash && ../../nx build)
./projects/nx-hash/build/nx-hash [--sha256|--sha512|--sha1|--md5] [FILE...]
./projects/nx-hash/build/nx-hash -c CHECKSUMFILE
```

Output `<hex>  <name>`; `-c` verifies that shape (and the
`<hex> *<name>` marker), printing `name: OK`/`FAILED`.
No FILE (or `-`) hashes stdin text lines rejoined with `\n`
(labelled: not binary-safe; hash files for exact bytes).
Files stream in 64 KiB chunks, but `PyHash` buffers internally,
so peak memory is near file size. Exit 0 ok / 1 mismatch in
`-c` / 2 usage or IO error.
