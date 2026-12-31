# `std/web/jobs.nx`

Import: `import "std/web/jobs.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 4 top-level, 13 methods.

- `class WebJob` — `class WebJob {`
- `function web_jobs_text_param` — `function web_jobs_text_param(value:String):PySqlValue {`
- `class WebJobQueue` — `class WebJobQueue {`
- `function web_jobs_open` — `function web_jobs_open(path:string, durable:bool):Result<WebJobQueue,int> {`

## Methods

- `clone():WebJob`
- `config_value(name:string):Result<long long,int>`
- `set_busy_timeout(ms:long long):Result<long long,int>`
- `enqueue(payload:String):Result<long long,int>`
- `claim_batch(limit:long long, now_ms:long long):Result<Vector<WebJob>,int>`
- `complete(id:long long, result:String):Result<long long,int>`
- `complete_batch(jobs:Vector<WebJob>):Result<long long,int>`
- `requeue(id:long long):Result<long long,int>`
- `reclaim_expired(now_ms:long long, lease_ms:long long):Result<long long,int>`
- `get(id:long long):Result<Option<WebJob>,int>`
- `count_status(status:string):Result<long long,int>`
- `checkpoint():Result<long long,int>`
- `close():void`
