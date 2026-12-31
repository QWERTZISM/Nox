# `std/sort.nx`

Import: `import "std/sort.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 38 top-level, 16 methods.

- `struct IndexRange` — `struct IndexRange {`
- `class Partitioned` — `class Partitioned<T> {`
- `class SortWork` — `class SortWork<T> {`
- `class SortByWork` — `class SortByWork<T,F> {`
- `function sort_depth_budget` — `function sort_depth_budget(n:long long):long long {`
- `function sort_stable` — `function sort_stable<T>(items:Vector<T>):Vector<T> {`
- `function sort_stable_desc` — `function sort_stable_desc<T>(items:Vector<T>) :Vector<T> {`
- `function sort_unstable` — `function sort_unstable<T>(items:Vector<T>):Vector<T> {`
- `function sort_unstable_desc` — `function sort_unstable_desc<T>(items:Vector<T>) :Vector<T> {`
- `function sort_by` — `function sort_by<T,F>(items:Vector<T>,cmp:F) :Vector<T> {`
- `function sort_unstable_by` — `function sort_unstable_by<T,F>(items:Vector<T>,cmp:F) :Vector<T> {`
- `function sort_by_key` — `function sort_by_key<T,K,F>(items:Vector<T>,key:F) :Vector<T> {`
- `closure DoubleOrderCmp` — `closure DoubleOrderCmp(a:double,b:double):long long;`
- `function sort_double_nan_last` — `function sort_double_nan_last(items:Vector<double>) :Vector<double> {`
- `function is_sorted` — `function is_sorted<T>(items:Vector<T>):bool {`
- `function is_sorted_desc` — `function is_sorted_desc<T>(items:Vector<T>):bool {`
- `function is_sorted_by` — `function is_sorted_by<T,F>(items:Vector<T>,cmp:F) :bool {`
- `function vector_reverse` — `function vector_reverse<T>(items:Vector<T>):Vector<T> {`
- `function dedup` — `function dedup<T>(items:Vector<T>):Vector<T> {`
- `function merge_sorted` — `function merge_sorted<T>(left:Vector<T>,right:Vector<T>) :Vector<T> {`
- `function merge_sorted_by` — `function merge_sorted_by<T,F>(left:Vector<T>, right:Vector<T>,cmp:F):Vector<T> {`
- `function partition` — `function partition<T,F>(items:Vector<T>,pred:F) :Partitioned<T> {`
- `function nth_element` — `function nth_element<T>(items:Vector<T>,n:long long) :Result<Vector<T>,int> {`
- `function nth_element_by` — `function nth_element_by<T,F>(items:Vector<T>, n:long long,cmp:F):Result<Vector<T>,int> {`
- `function kth_smallest` — `function kth_smallest<T>(items:Vector<T>,k:long long) :Result<T,int> {`
- `function lower_bound` — `function lower_bound<T>(items:Vector<T>,value:T) :long long {`
- `function upper_bound` — `function upper_bound<T>(items:Vector<T>,value:T) :long long {`
- `function equal_range` — `function equal_range<T>(items:Vector<T>,value:T) :IndexRange {`
- `function binary_search` — `function binary_search<T>(items:Vector<T>,value:T) :Result<long long,long long> {`
- `function lower_bound_by` — `function lower_bound_by<T,F>(items:Vector<T>,value:T, cmp:F):long long {`
- `function upper_bound_by` — `function upper_bound_by<T,F>(items:Vector<T>,value:T, cmp:F):long long {`
- `function binary_search_by` — `function binary_search_by<T,F>(items:Vector<T>, value:T,cmp:F):Result<long long,long long> {`
- `function slice_sort_stable` — `function slice_sort_stable<T>(items:Slice<T>):Slice<T> {`
- `function slice_sort_unstable` — `function slice_sort_unstable<T>(items:Slice<T>) :Slice<T> {`
- `function slice_is_sorted` — `function slice_is_sorted<T>(items:Slice<T>):bool {`
- `function slice_lower_bound` — `function slice_lower_bound<T>(items:Slice<T>,value:T) :long long {`
- `function slice_upper_bound` — `function slice_upper_bound<T>(items:Slice<T>,value:T) :long long {`
- `function slice_binary_search` — `function slice_binary_search<T>(items:Slice<T>,value:T) :Result<long long,long long> {`

## Methods

- `swap_at(i:long long,j:long long) :void`
- `insertion_range(lo:long long, hi:long long,descending:bool):void`
- `heap_range(lo:long long, hi:long long,descending:bool):void`
- `partition_range(lo:long long, hi:long long,descending:bool):long long`
- `introsort_range(lo:long long, hi:long long,depth:long long, descending:bool):void`
- `merge_sort(descending:bool):void`
- `select(k:long long, descending:bool):void`
- `take_items():Vector<T>`
- `swap_at(i:long long,j:long long) :void`
- `insertion_range(lo:long long, hi:long long):void`
- `heap_range(lo:long long, hi:long long):void`
- `partition_range(lo:long long, hi:long long):long long`
- `introsort_range(lo:long long, hi:long long,depth:long long):void`
- `merge_sort():void`
- `select(k:long long):void`
- `take_items():Vector<T>`
