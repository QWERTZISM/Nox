# `std/nui/devtools.nx`

Import: `import "std/nui/devtools.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 10 methods.

- `class NuiDevtools` — `class NuiDevtools extends NuiConversation {`

## Methods

- `trace_viewer(title:string,spans_text:string, height:double):int`
- `network_waterfall(title:string, requests_text:string,height:double):int`
- `flame_graph(title:string,frames_text:string, height:double):int`
- `dependency_graph(nodes_text:string, edges_text:string,height:double):int`
- `commit_graph(commits_text:string, height:double):int`
- `ci_pipeline(stages_text:string, statuses:string):int`
- `test_explorer(tests_text:string,selected:int, height:double):int`
- `regex_tester(pattern:string,text:string):int`
- `query_builder(fields_text:string,selected:int, operator_text:string,value_text:string):int`
- `hex_viewer(data:string,height:double):void`
