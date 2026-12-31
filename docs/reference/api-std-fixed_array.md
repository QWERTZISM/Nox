# `std/fixed_array.nx`

Import: `import "std/fixed_array.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 11 top-level, 0 methods.

- `struct FixedSplit` — `struct FixedSplit { left:BorrowedView; right:BorrowedView; }`
- `class FixedArray` — `class FixedArray<T> { private let n:long long; private let elems:Vector<T>;`
- `function set` — `public function set(i:long long,value:T) :Result<long long,int> { if i<0 || i>=self.n {`
- `function fill` — `public function fill(value:T):void { for i in range(0,self.n) {self.elems.set(i,value);} }`
- `function swap` — `public function swap(i:long long,j:long long) :Result<long long,int> { if i<0 || i>=self.n || j<0 || j>=self.n {`
- `function reverse` — `public function reverse():void {self.elems.reverse();}`
- `function rotate_left` — `public function rotate_left(k:long long):void { if self.n<=1 {return;} let shift=((k%self.n)+self.n)%self.n;`
- `function view_set` — `public function view_set(view:BorrowedView,i:long long, value:T):Result<long long,int> {`
- `function bitfield_mask` — `function bitfield_mask(width:long long) :Result<long long,int> { if width<1 || width>64 {`
- `function bitfield_set_checked` — `function bitfield_set_checked(word:long long,offset:long long, width:long long,value:long long) :Result<long long,int> {`
- `class TaggedValue` — `class TaggedValue { public let kind:long long; private let i:long long; private let f:double;`
