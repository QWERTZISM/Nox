# nx-mcp-demo — MCP server over stdio (item 13 tranche C)

Runnable Model Context Protocol server built on `std/mcp.nx`
(protocol core) and `std/jsonrpc.nx`. Newline-delimited JSON on
stdin/stdout; diagnostics on stderr only.

```sh
(cd projects/nx-mcp-demo && ../../nx build)
./projects/nx-mcp-demo/build/nx-mcp-demo [sandbox-dir]
```

Tools: `echo{text}`, `add{a,b}`, `read_file{path}` confined to the
sandbox directory (default: current directory). Absolute paths,
`..` escapes and any symlink component are rejected as tool
execution errors (`isError`); directories, files over 1 MiB and
NUL-containing files are rejected too. One static resource
(`demo://about`) and one prompt (`greet`) are registered.
Protocol subset and error mapping are documented in `std/mcp.nx`.
