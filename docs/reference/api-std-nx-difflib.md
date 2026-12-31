# `std/nx/difflib.nx`

Import: `import "std/nx/difflib.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 18 top-level, 10 methods.

- `struct PyDiffMatch` — `struct PyDiffMatch { a:long long; b:long long; size:long long; }`
- `struct PyOpcode` — `struct PyOpcode {`
- `function pyi_diff_longest` — `function pyi_diff_longest(a:Vector<string>,a_lo:long long,a_hi:long long,b:Vector<string>,b_lo:long long,b_hi:long long):PyDiffMatch {`
- `function pyi_diff_blocks` — `function pyi_diff_blocks(a:Vector<string>,a_lo:long long,a_hi:long long,b:Vector<string>,b_lo:long long,b_hi:long long):Vector<PyDiffMatch> {`
- `class PySequenceMatcher` — `class PySequenceMatcher {`
- `function difflib_sequence_matcher` — `function difflib_sequence_matcher(a:Vector<string>,b:Vector<string>):PySequenceMatcher {`
- `function pyi_diff_chars` — `function pyi_diff_chars(text:string):Vector<string> {`
- `function difflib_matcher_chars` — `function difflib_matcher_chars(a:string,b:string):PySequenceMatcher {`
- `function difflib_ratio_lines` — `function difflib_ratio_lines(a:Vector<string>,b:Vector<string>):double {`
- `function difflib_ratio_chars` — `function difflib_ratio_chars(a:string,b:string):double {`
- `function difflib_get_close_matches` — `function difflib_get_close_matches(word:string,possibilities:Vector<string>,n:long long,cutoff:double):Result<Vector<String>,int> {`
- `function difflib_get_close_matches_default` — `function difflib_get_close_matches_default(word:string,possibilities:Vector<string>):Result<Vector<String>,int> {`
- `function pyi_diff_grouped_opcodes` — `function pyi_diff_grouped_opcodes(opcodes:Vector<PyOpcode>,n:long long):Vector<Vector<PyOpcode>> {`
- `function pyi_diff_format_range_unified` — `function pyi_diff_format_range_unified(start:long long,stop:long long):String {`
- `function difflib_unified_diff` — `function difflib_unified_diff(a:Vector<string>,b:Vector<string>,fromfile:string,tofile:string,n:long long):Vector<String> {`
- `function difflib_unified_diff_default` — `function difflib_unified_diff_default(a:Vector<string>,b:Vector<string>):Vector<String> {`
- `function pyi_diff_format_range_context` — `function pyi_diff_format_range_context(start:long long,stop:long long):String {`
- `function difflib_context_diff` — `function difflib_context_diff(a:Vector<string>,b:Vector<string>,fromfile:string,tofile:string,n:long long):Vector<String> {`

## Methods

- `clone():PySequenceMatcher`
- `set_seqs(a:Vector<string>,b:Vector<string>):PySequenceMatcher`
- `length_a():long long`
- `length_b():long long`
- `get_matching_blocks():Vector<PyDiffMatch>`
- `find_longest_match():PyDiffMatch`
- `ratio():double`
- `real_quick_ratio():double`
- `quick_ratio():double`
- `get_opcodes():Vector<PyOpcode>`
