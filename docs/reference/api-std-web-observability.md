# `std/web/observability.nx`

Import: `import "std/web/observability.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 7 top-level, 2 methods.

- `function web_is_health_path` — `function web_is_health_path(path:string):bool {`
- `function web_obs_health` — `function web_obs_health(ctx:WebContext):WebContext {`
- `function web_obs_metrics` — `function web_obs_metrics(ctx:WebContext):WebContext {`
- `class WebObsConfig` — `class WebObsConfig {`
- `class WebObsStart` — `class WebObsStart {`
- `function web_obs_start` — `function web_obs_start(app:WebObsConfig,ctx:WebContext, request_ctx:Context):WebObsStart {`
- `function web_obs_finish` — `function web_obs_finish(app:WebObsConfig,ctx:WebContext, span:TraceSpan,tracing:bool,obs_endpoint:bool, elapsed_ms:long long):WebContext {`

## Methods

- `clone():WebObsConfig`
- `take_ctx():WebContext`
