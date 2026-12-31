# `std/simd_hw.nx`

Import: `import "std/simd_hw.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 28 top-level, 24 methods.

- `function i32x4_add_hw_checked` — `function i32x4_add_hw_checked(x:I32x4,y:I32x4):I32x4 {`
- `function i32x4_sub_hw_checked` — `function i32x4_sub_hw_checked(x:I32x4,y:I32x4):I32x4 {`
- `function i32x4_mul_hw_checked` — `function i32x4_mul_hw_checked(x:I32x4,y:I32x4):I32x4 {`
- `function i32x4_xor_hw` — `function i32x4_xor_hw(x:I32x4,y:I32x4):I32x4 {`
- `function i32x4_dot_hw_checked` — `function i32x4_dot_hw_checked(x:I32x4,y:I32x4):int {`
- `function f32x4_add_hw` — `function f32x4_add_hw(x:F32x4,y:F32x4):F32x4 {`
- `function f32x4_sub_hw` — `function f32x4_sub_hw(x:F32x4,y:F32x4):F32x4 {`
- `function f32x4_mul_hw` — `function f32x4_mul_hw(x:F32x4,y:F32x4):F32x4 {`
- `function i32x4_add_wrapping_hw` — `function i32x4_add_wrapping_hw(x:I32x4,y:I32x4):I32x4 {`
- `function i32x4_sub_wrapping_hw` — `function i32x4_sub_wrapping_hw(x:I32x4,y:I32x4):I32x4 {`
- `function i32x4_mul_wrapping_hw` — `function i32x4_mul_wrapping_hw(x:I32x4,y:I32x4):I32x4 {`
- `function simdhw_any_nan` — `function simdhw_any_nan(x:F32x4,y:F32x4):bool {`
- `function f32x4_min_hw` — `function f32x4_min_hw(x:F32x4,y:F32x4):F32x4 {`
- `function f32x4_max_hw` — `function f32x4_max_hw(x:F32x4,y:F32x4):F32x4 {`
- `function simdhw_compress_mask` — `function simdhw_compress_mask(byte_mask:int):int {`
- `function i32x4_mask_eq_hw` — `function i32x4_mask_eq_hw(x:I32x4,y:I32x4):int {`
- `function f32x4_mask_eq_hw` — `function f32x4_mask_eq_hw(x:F32x4,y:F32x4):int {`
- `function i32x4_reverse_hw` — `function i32x4_reverse_hw(x:I32x4):I32x4 {`
- `function f32x4_reverse_hw` — `function f32x4_reverse_hw(x:F32x4):F32x4 {`
- `function i32x4_select_mask_hw` — `function i32x4_select_mask_hw(mask:int,x:I32x4,y:I32x4):I32x4 {`
- `function f32x4_select_mask_hw` — `function f32x4_select_mask_hw(mask:int,x:F32x4,y:F32x4):F32x4 {`
- `class SimdI32Buffer` — `class SimdI32Buffer {`
- `class SimdF32Buffer` — `class SimdF32Buffer {`
- `function simdhw_pack4` — `function simdhw_pack4(b0:unsigned char,b1:unsigned char, b2:unsigned char,b3:unsigned char):int {`
- `function simdhw_find16` — `function simdhw_find16(chunk:U8x16, target:unsigned char):long long {`
- `function u8x16_load_string` — `function u8x16_load_string(text:String, off:long long):U8x16 {`
- `function u8_find_byte_string_hw` — `function u8_find_byte_string_hw(text:String, target:unsigned char,start:long long):long long {`
- `class SimdU8Buffer` — `class SimdU8Buffer {`

## Methods

- `length():long long`
- `push(value:int):void`
- `at(i:long long):int`
- `set(i:long long,value:int):void`
- `view(lo:long long,hi:long long) :BorrowedView`
- `view_all():BorrowedView`
- `load4(view:BorrowedView, off:long long):I32x4`
- `store4(view:BorrowedView,off:long long, value:I32x4):void`
- `add_checked_hw(dst:BorrowedView, src:BorrowedView):long long`
- `add_wrapping_hw(dst:BorrowedView, src:BorrowedView):long long`
- `length():long long`
- `push(value:float):void`
- `at(i:long long):float`
- `set(i:long long,value:float):void`
- `view(lo:long long,hi:long long) :BorrowedView`
- `view_all():BorrowedView`
- `load4(view:BorrowedView, off:long long):F32x4`
- `store4(view:BorrowedView,off:long long, value:F32x4):void`
- `add_hw(dst:BorrowedView, src:BorrowedView):long long`
- `length():long long`
- `push(value:unsigned char):void`
- `at(i:long long):unsigned char`
- `load16(off:long long):U8x16`
- `find_byte(target:unsigned char, start:long long):long long`
