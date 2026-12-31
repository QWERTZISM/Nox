# `std/proto_gen_service.nx`

Import: `import "std/proto_gen_service.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 2 top-level, 4 methods.

- `function g_rpc_method_name` — `function g_rpc_method_name(name:string):string {`
- `class GGenerator` — `class GGenerator extends GGeneratorDecode {`

## Methods

- `generate_all():bool`
- `gen_service( service:GService):bool`
- `gen_client_rpc(rpc:GRpc, pkg_path:string):bool`
- `gen_dispatch_rpc(rpc:GRpc, pkg_path:string):void`
