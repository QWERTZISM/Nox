# `std/nui/planning.nx`

Import: `import "std/nui/planning.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 5 methods.

- `class NuiPlanning` — `class NuiPlanning extends NuiCode {`

## Methods

- `kanban(columns:string,cards:string, height:double):String`
- `calendar_month(year:int,month:int,day:int, events:string,height:double):NuiDate`
- `calendar_week(year:int,month:int,day:int, events:string,height:double):int`
- `gantt(tasks:string,today:double, height:double):void`
- `node_editor(nodes:string,edges:string, height:double):String`
