# `std/observability.nx`

Import: `import "std/observability.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 0 methods.

- `function obs_VERSION` — `function obs_VERSION():string {return "0.96.0";}`
- `function obs_init` — `function obs_init(service_name:string):TracerProvider {`
- `function obs_shutdown` — `function obs_shutdown(provider:TracerProvider, exporter:OtlpExporter):Result<long long,int> {`
- `function obs_shutdown_globals` — `function obs_shutdown_globals():void {`
