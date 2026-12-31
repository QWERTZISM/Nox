# `std/watch.nx`

Import: `import "std/watch.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 22 top-level, 19 methods.

- `function watch_mask_access` — `function watch_mask_access():long long {return 1;}`
- `function watch_mask_modify` — `function watch_mask_modify():long long {return 2;}`
- `function watch_mask_attrib` — `function watch_mask_attrib():long long {return 4;}`
- `function watch_mask_close_write` — `function watch_mask_close_write():long long {return 8;}`
- `function watch_mask_close_nowrite` — `function watch_mask_close_nowrite():long long {`
- `function watch_mask_open` — `function watch_mask_open():long long {return 32;}`
- `function watch_mask_moved_from` — `function watch_mask_moved_from():long long {return 64;}`
- `function watch_mask_moved_to` — `function watch_mask_moved_to():long long {return 128;}`
- `function watch_mask_create` — `function watch_mask_create():long long {return 256;}`
- `function watch_mask_delete` — `function watch_mask_delete():long long {return 512;}`
- `function watch_mask_delete_self` — `function watch_mask_delete_self():long long {`
- `function watch_mask_move_self` — `function watch_mask_move_self():long long {`
- `function watch_mask_isdir` — `function watch_mask_isdir():long long {`
- `function watch_mask_overflow` — `function watch_mask_overflow():long long {return 16384;}`
- `function watch_mask_ignored` — `function watch_mask_ignored():long long {return 32768;}`
- `function watch_mask_default` — `function watch_mask_default():long long {`
- `function watchi_errno` — `function watchi_errno():int {`
- `function watchi_u32` — `function watchi_u32(buf:String,at:long long):long long {`
- `class WatchEvent` — `class WatchEvent {`
- `class WatchEntry` — `class WatchEntry {`
- `class Watcher` — `class Watcher {`
- `function watch_open` — `function watch_open():Result<Watcher,int> {`

## Methods

- `clone():WatchEvent`
- `is_create():bool`
- `is_delete():bool`
- `is_modify():bool`
- `is_attrib():bool`
- `is_moved_from():bool`
- `is_moved_to():bool`
- `is_move_self():bool`
- `is_dir():bool`
- `is_overflow():bool`
- `is_ignored():bool`
- `clone():WatchEntry`
- `is_closed():bool`
- `watch_count():long long`
- `add(path:string,mask:long long) :Result<long long,int>`
- `remove(wd:long long) :Result<long long,int>`
- `poll_events(timeout_ms:long long) :Result<Vector<WatchEvent>,int>`
- `close():Result<long long,int>`
- `open():Result<Watcher,int>`
