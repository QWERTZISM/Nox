# `std/sync.nx`

Import: `import "std/sync.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 25 top-level, 50 methods.

- `function synci_trap` — `function synci_trap():void {`
- `function synci_box_new` — `function synci_box_new<T>(value:T):long long {`
- `function synci_box_fabricate` — `function synci_box_fabricate<T>(slot:long long):Option<T> {`
- `function synci_box_disown` — `function synci_box_disown<T>(box:Option<T>):long long {`
- `function synci_box_replace` — `function synci_box_replace<T>(slot:long long,value:T):long long {`
- `function synci_box_take` — `function synci_box_take<T>(slot:long long):T {`
- `function synci_box_destroy` — `function synci_box_destroy<T>(slot:long long):void {`
- `function synci_state_new` — `function synci_state_new(words:long long):long long {`
- `function synci_word` — `function synci_word(state:long long,offset:long long):long long {`
- `function synci_set_word` — `function synci_set_word(state:long long,offset:long long, value:long long):void {`
- `function synci_thread` — `function synci_thread():long long {`
- `function assert_send` — `function assert_send<T:Send>(value:T):T {return move value;}`
- `function assert_sync` — `function assert_sync<T:Sync>(value:T):T {return move value;}`
- `struct AtomicLong` — `struct AtomicLong {`
- `function atomic_long_new` — `function atomic_long_new(initial:long long):AtomicLong {`
- `struct AtomicBool` — `struct AtomicBool {`
- `function atomic_bool_new` — `function atomic_bool_new(initial:bool):AtomicBool {`
- `class Mutex` — `class Mutex<T> {`
- `class RwLock` — `class RwLock<T> {`
- `class Rc` — `class Rc<T> {`
- `class Arc` — `class Arc<T> {`
- `class Cell` — `class Cell<T> {`
- `class RefCell` — `class RefCell<T> {`
- `class Local` — `class Local<T> {`
- `class RawPtr` — `class RawPtr<T> {`

## Methods

- `new(value:T):Mutex<T>`
- `clone():Mutex<T>`
- `strong_count():long long`
- `lock():int`
- `try_lock():bool`
- `unlock():int`
- `is_locked():bool`
- `get():T`
- `set(value:T):void`
- `replace(value:T):T`
- `new(value:T):RwLock<T>`
- `clone():RwLock<T>`
- `strong_count():long long`
- `read_lock():void`
- `try_read_lock():bool`
- `read_unlock():void`
- `write_lock():void`
- `try_write_lock():bool`
- `write_unlock():void`
- `get():T`
- `set(value:T):void`
- `new(value:T):Rc<T>`
- `clone():Rc<T>`
- `strong_count():long long`
- `get():T`
- `replace_if_unique(value:T):bool`
- `new(value:T):Arc<T>`
- `clone():Arc<T>`
- `strong_count():long long`
- `get():T`
- `new(value:T):Cell<T>`
- `get():T`
- `set(value:T):void`
- `replace(value:T):T`
- `take():T`
- `new(value:T):RefCell<T>`
- `begin_borrow():bool`
- `end_borrow():void`
- `begin_borrow_mut():bool`
- `end_borrow_mut():void`
- `borrow_count():long long`
- `get():T`
- `set(value:T):void`
- `new(value:T):Local<T>`
- `get():T`
- `replace(value:T):T`
- `take():T`
- `new(addr:long long):RawPtr<T>`
- `address():long long`
- `is_null():bool`
