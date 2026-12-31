# `std/context.nx`

Import: `import "std/context.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 39 top-level, 20 methods.

- `function ctxi_now_ms` — `function ctxi_now_ms():long long {`
- `function ctxi_deadline_from` — `function ctxi_deadline_from(timeout_ms:long long) :long long {`
- `function ctxi_word` — `function ctxi_word(state:long long,offset:long long):long long {`
- `function ctxi_set_word` — `function ctxi_set_word(state:long long,offset:long long, value:long long):void {`
- `function ctxi_box_new` — `function ctxi_box_new<T>(value:T):long long {`
- `function ctxi_box_fabricate` — `function ctxi_box_fabricate<T>(slot:long long):Option<T> {`
- `function ctxi_box_disown` — `function ctxi_box_disown<T>(box:Option<T>):long long {`
- `class CtxValues` — `class CtxValues {`
- `function ctxi_state_new` — `function ctxi_state_new(parent:long long,deadline_ms:long long, detached:bool):long long {`
- `function ctxi_incref` — `function ctxi_incref(state:long long):void {`
- `function ctxi_decref` — `function ctxi_decref(state:long long):void {`
- `function ctxi_lock` — `function ctxi_lock(state:long long):void {`
- `function ctxi_unlock` — `function ctxi_unlock(state:long long):void {`
- `function ctxi_cancel` — `function ctxi_cancel(state:long long,code:long long, cause:string):bool {`
- `function ctxi_own_err` — `function ctxi_own_err(state:long long):long long {`
- `function ctxi_err` — `function ctxi_err(state:long long):long long {`
- `function ctxi_cause` — `function ctxi_cause(state:long long):String {`
- `function ctxi_deadline` — `function ctxi_deadline(state:long long):long long {`
- `class Context` — `class Context {`
- `class CancelFunc` — `class CancelFunc {`
- `class ContextPair` — `class ContextPair {`
- `function ctxi_pair` — `function ctxi_pair(parent:Context,deadline_ms:long long ):ContextPair {`
- `function context_background` — `function context_background():Context {`
- `function context_todo` — `function context_todo():Context {`
- `function context_with_cancel` — `function context_with_cancel(parent:Context):ContextPair {`
- `function context_cancel_root` — `function context_cancel_root():ContextPair {`
- `function context_install_current` — `function context_install_current(ctx:Context):void {`
- `function context_with_timeout` — `function context_with_timeout(parent:Context, timeout_ms:long long ):ContextPair {`
- `function context_with_deadline` — `function context_with_deadline(parent:Context, deadline_ms:long long ):ContextPair {`
- `function context_now_ms` — `function context_now_ms():long long {return ctxi_now_ms();}`
- `function ctxi_child_with` — `function ctxi_child_with(parent:Context,name:string, text:string,num:long long, is_num:bool):Context {`
- `function context_with_value` — `function context_with_value(parent:Context,name:string, value:string):Context {`
- `function context_with_value_long` — `function context_with_value_long(parent:Context,name:string, value:long long):Context {`
- `function context_without_cancel` — `function context_without_cancel(parent:Context):Context {`
- `function context_has_current` — `function context_has_current():bool {`
- `function context_current` — `function context_current():Context {`
- `function context_set_current` — `function context_set_current(ctx:Context):Context {`
- `function context_clear_current` — `function context_clear_current():void {`
- `function context_client_err` — `function context_client_err(ctx:Context):int {`

## Methods

- `from_state(state:long long):Context`
- `clone():Context`
- `assign(other:Context):void`
- `raw_state():long long`
- `is_done():bool`
- `err():long long`
- `check():Result<long long,int>`
- `cause():String`
- `deadline_ms():long long`
- `remaining_ms():long long`
- `wait(timeout_ms:long long):bool`
- `value(name:string):Option<String>`
- `value_long( name:string):Option<long long>`
- `value_or(name:string, fallback:string):String`
- `from_state( state:long long):CancelFunc`
- `clone():CancelFunc`
- `assign(other:CancelFunc):void`
- `cancel():bool`
- `cancel_cause(cause:string):bool`
- `assign(other:ContextPair):void`
