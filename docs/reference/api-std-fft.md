# `std/fft.nx`

Import: `import "std/fft.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 13 methods.

- `class ComplexArena` — `class ComplexArena {`

## Methods

- `length():long long`
- `reserve(total:long long):void`
- `alloc(n:long long):BorrowedView`
- `view(lo:long long,hi:long long) :BorrowedView`
- `view_all():BorrowedView`
- `set(view:BorrowedView,i:long long, real:double,imag:double):void`
- `get_re(view:BorrowedView, i:long long):double`
- `get_im(view:BorrowedView, i:long long):double`
- `magnitude(view:BorrowedView, i:long long):double`
- `power(view:BorrowedView, i:long long):double`
- `fft(view:BorrowedView,inverse:bool) :long long`
- `fft_forward(view:BorrowedView):long long`
- `ifft(view:BorrowedView):long long`
