# `std/blas.nx`

Import: `import "std/blas.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 2 top-level, 51 methods.

- `class BlasArena` — `class BlasArena {`
- `class BlasArena32` — `class BlasArena32 {`

## Methods

- `length():long long`
- `reserve(total:long long):void`
- `alloc(n:long long):BorrowedView`
- `view(lo:long long,hi:long long) :BorrowedView`
- `view_all():BorrowedView`
- `set(view:BorrowedView,i:long long, value:double):void`
- `get(view:BorrowedView, i:long long):double`
- `fill(view:BorrowedView,value:double) :long long`
- `dot(x:BorrowedView,y:BorrowedView) :Result<double,int>`
- `axpy(alpha:double,x:BorrowedView, y:BorrowedView):long long`
- `scal(alpha:double,x:BorrowedView) :long long`
- `copy(x:BorrowedView,y:BorrowedView) :long long`
- `swap(x:BorrowedView,y:BorrowedView) :long long`
- `nrm2(x:BorrowedView) :Result<double,int>`
- `asum(x:BorrowedView) :Result<double,int>`
- `iamax(x:BorrowedView) :Result<long long,int>`
- `gemv(alpha:double,a:BorrowedView, rows:long long,cols:long long,lda:long long, x:BorrowedView,beta:double,y:BorrowedView) :long long`
- `gemm(alpha:double,a:BorrowedView, b:BorrowedView,beta:double,c:BorrowedView, m:long long,n:long long,k:long long, lda:long long,ldb:long long,ldc:long long) :long long`
- `dot_fast(x:BorrowedView,y:BorrowedView) :Result<double,int>`
- `axpy_fast(alpha:double,x:BorrowedView, y:BorrowedView):long long`
- `scal_fast(alpha:double,x:BorrowedView) :long long`
- `nrm2_fast(x:BorrowedView) :Result<double,int>`
- `asum_fast(x:BorrowedView) :Result<double,int>`
- `iamax_fast(x:BorrowedView) :Result<long long,int>`
- `dot_strided(x:BorrowedView, incx:long long,y:BorrowedView,incy:long long, n:long long):Result<double,int>`
- `axpy_strided(alpha:double,x:BorrowedView, incx:long long,y:BorrowedView,incy:long long, n:long long):long long`
- `scal_strided(alpha:double,x:BorrowedView, incx:long long,n:long long):long long`
- `gemv_fast(alpha:double,a:BorrowedView, rows:long long,cols:long long,lda:long long, x:BorrowedView,beta:double,y:BorrowedView) :long long`
- `gemm_fast(alpha:double,a:BorrowedView, b:BorrowedView,beta:double,c:BorrowedView, m:long long,n:long long,k:long long, lda:long long,ldb:long long,ldc:long long) :long long`
- `length():long long`
- `reserve(total:long long):void`
- `alloc(n:long long):BorrowedView`
- `view(lo:long long,hi:long long) :BorrowedView`
- `view_all():BorrowedView`
- `set(view:BorrowedView,i:long long, value:float):void`
- `get(view:BorrowedView, i:long long):float`
- `fill(view:BorrowedView,value:float) :long long`
- `dot(x:BorrowedView,y:BorrowedView) :Result<float,int>`
- `dot_sequential(x:BorrowedView, y:BorrowedView):Result<float,int>`
- `axpy(alpha:float,x:BorrowedView, y:BorrowedView):long long`
- `scal(alpha:float,x:BorrowedView) :long long`
- `copy(x:BorrowedView,y:BorrowedView) :long long`
- `swap(x:BorrowedView,y:BorrowedView) :long long`
- `nrm2(x:BorrowedView) :Result<float,int>`
- `asum(x:BorrowedView) :Result<float,int>`
- `iamax(x:BorrowedView) :Result<long long,int>`
- `dot_strided(x:BorrowedView, incx:long long,y:BorrowedView,incy:long long, n:long long):Result<float,int>`
- `axpy_strided(alpha:float,x:BorrowedView, incx:long long,y:BorrowedView,incy:long long, n:long long):long long`
- `scal_strided(alpha:float,x:BorrowedView, incx:long long,n:long long):long long`
- `gemv(alpha:float,a:BorrowedView, rows:long long,cols:long long,lda:long long, x:BorrowedView,beta:float,y:BorrowedView) :long long`
- `gemm(alpha:float,a:BorrowedView, b:BorrowedView,beta:float,c:BorrowedView, m:long long,n:long long,k:long long, lda:long long,ldb:long long,ldc:long long) :long long`
