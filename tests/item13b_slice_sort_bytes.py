#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche B group 1: slice surface, sort
contract, bytes/text depth (std/slice.nx,
std/sort.nx, std/bytes_text.nx).

Differential tests: seeded random cases are
executed by compiled Nox programs (./nxc-self
build --audit-heap, 0 live blocks asserted) and
the full printed trace is compared line-for-line
with a Python oracle (list slicing/chunking,
sorted/bisect, bytes/codecs/base64). Stability is
proven with key+index pairs against Python's
stable sorted. Plus tape property tests via
std/testing_property.nx, scripted edge/error/
snapshot-independence cases, trap-exit checks,
compile-rejection checks (must-use Result,
move-only Slice element), scale checks, and the
hello binary size (6120 bytes expected unchanged).
"""
import base64
import bisect
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from item13b_slice_sort_bytes_helpers import (B64URL_CASES, B64_CASES,
    HEX_CASES, bytes_expected, bytes_program, codec_expected,
    codec_program, pairs_expected, pairs_program, slice_expected,
    slice_program, sort_expected, sort_program, utf8_expected,
    utf8_program,)

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []
diff_cases = 0


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def run_program(tmp, name, code, expected_lines):
    src = tmp / f"{name}.nx"
    exe = tmp / f"{name}.bin"
    src.write_text(code)
    build = subprocess.run(
        [str(ROOT / "nxc-self"), "build", str(src),
         "--audit-heap", "-O2", "-o", str(exe)],
        capture_output=True, text=True, timeout=180, cwd=tmp)
    check(f"{name} builds", build.returncode == 0,
          build.stdout + build.stderr)
    if build.returncode != 0:
        return
    run = subprocess.run([str(exe)], capture_output=True,
                         text=True, timeout=120, cwd=tmp)
    check(f"{name} exits 0", run.returncode == 0,
          run.stdout[-2000:] + run.stderr)
    check(f"{name} heap audit 0 live",
          "0 live blocks, 0 live bytes" in run.stderr,
          run.stderr)
    got = run.stdout.splitlines()
    check(f"{name} trace exact ({len(expected_lines)} lines)",
          got == expected_lines,
          next((f"line {i}: got {g!r} want {w!r}"
                for i, (g, w) in enumerate(
                    zip(got, expected_lines)) if g != w),
               f"length got {len(got)} "
               f"want {len(expected_lines)}"))


# ---------------------------------------------------------------- edges
EDGE_PROGRAM = r'''
import "std/slice.nx";
import "std/sort.nx";
import "std/bytes_text.nx";
closure CmpLL(a:long long,b:long long):long long;
function show_hex(name:string,b:Bytes):void {
    let encoded=b.hex_encode();
    if b.is_empty() {print(name,0,"-");}
    else {print(name,b.length(),encoded.to_string());}
}
// Slice snapshot independence in both directions.
let owner=Vector<long long>();
owner.push(10); owner.push(20); owner.push(30); owner.push(40);
let snap_r=slice_of<long long>(owner.clone(),1,3);
let snap=snap_r.take();
owner.set(1,999); owner.pop(); owner.clear();
print("snapshot_after_owner_clear",snap.length(),
    snap.at(0),snap.at(1));
snap.set(0,777);
let owner2=Vector<long long>(); owner2.push(1); owner2.push(2);
print("owner_untouched_by_slice",owner2.at(0),owner2.at(1));
// BorrowedView snapshot through slice_from_view.
let view_owner=Vector<long long>();
view_owner.push(5); view_owner.push(6); view_owner.push(7);
let view=view_owner.view(1,3);
let view_snap=slice_from_view<long long>(
    view_owner.clone(),view);
view_owner.set(1,999);
print("view_snapshot",view_snap.length(),view_snap.at(0),
    view_owner.at(view,0));
let empty_slice=Slice<long long>.empty();
print("empty_slice",empty_slice.is_empty(),
    empty_slice.length());
let empty_first=empty_slice.first();
print("empty_first_none",empty_first.is_none());
let repeated_r=Slice<long long>.repeat(7,3);
let repeated=repeated_r.take();
print("repeated",repeated.length(),repeated.at(2),
    repeated.count_of(7));
let bad_range=Slice<long long>.from_range(
    Vector<long long>(),0,1);
print("bad_range",bad_range.is_err(),bad_range.unwrap_err());
let words=Vector<string>();
words.push("pear"); words.push("apple"); words.push("fig");
let word_slice=Slice<string>.from_vector(move words);
print("word_slice",word_slice.contains("fig"),
    word_slice.index_of("apple"));
let word_min=word_slice.min();
print("word_min",word_min.unwrap());
// Sort edges: empty/single, strings, doubles with
// NaN, inconsistent comparator still permutes.
let empty_vec=Vector<long long>();
let empty_stable=sort_stable<long long>(empty_vec.clone());
let empty_unstable=sort_unstable<long long>(
    empty_vec.clone());
print("empty_sort",empty_stable.length(),
    empty_unstable.length(),
    is_sorted<long long>(empty_vec.clone()));
let empty_found=binary_search<long long>(
    empty_vec.clone(),5);
print("empty_search",empty_found.is_err(),
    empty_found.unwrap_err());
let single:Vector<long long>=[42];
let single_kth=kth_smallest<long long>(single.clone(),0);
print("single_nth",single_kth.unwrap());
let str_vec:Vector<string>=["pear","apple","fig","apple"];
let str_sorted=sort_unstable<string>(move str_vec);
for i in range(0,str_sorted.length()) {
    print("str_sorted",str_sorted.at(i));
}
let dbl:Vector<double>=[2.5,0.0/0.0,-1.0,0.0/0.0,3.0,
    -0.0,0.0];
let dbl_sorted=sort_double_nan_last(move dbl);
for i in range(0,dbl_sorted.length()) {
    let x=dbl_sorted.at(i);
    print("dbl_nan_last",x,x!=x);
}
let nan_vec:Vector<double>=[1.0,0.0/0.0,2.0];
print("is_sorted_nan_vacuous",
    is_sorted<double>(nan_vec.clone()));
let bad_cmp_vec:Vector<long long>=[5,3,9,1,7,3];
let bad_sorted=sort_by<long long,CmpLL>(
    bad_cmp_vec.clone(),
    closure (a:long long,b:long long):long long {
        return 1;});
let bad_sum:long long=0;
for i in range(0,bad_sorted.length()) {
    bad_sum=bad_sum+bad_sorted.at(i);
}
print("bad_cmp_permutation",bad_sorted.length(),bad_sum);
let bad_unstable=sort_unstable_by<long long,CmpLL>(
    bad_cmp_vec.clone(),
    closure (a:long long,b:long long):long long {
        return -1;});
let bad_sum2:long long=0;
for i in range(0,bad_unstable.length()) {
    bad_sum2=bad_sum2+bad_unstable.at(i);
}
print("bad_cmp_unstable_permutation",
    bad_unstable.length(),bad_sum2);
// Bytes edges: NUL content, caps, empty split sep,
// cursor seek/peek, append_codepoint errors.
let nul_bytes=Bytes();
nul_bytes.push_byte(65); nul_bytes.push_byte(0);
nul_bytes.push_byte(66);
print("nul_len",nul_bytes.length(),
    nul_bytes.index_of_byte(0));
let nul_text=nul_bytes.try_to_text();
print("nul_try_to_text",nul_text.is_err(),
    nul_text.unwrap_err());
let plain=Bytes.from_text("abc");
let plain_text=plain.try_to_text();
print("plain_try_to_text",plain_text.is_ok(),
    plain_text.unwrap());
let bad_repeat=plain.repeat(-1);
print("bytes_bad_repeat",bad_repeat.is_err(),
    bad_repeat.unwrap_err());
let huge_repeat=plain.repeat(100000000);
print("bytes_huge_repeat",huge_repeat.is_err(),
    huge_repeat.unwrap_err());
let bad_pad=plain.pad_left(-1,32);
print("bytes_bad_pad",bad_pad.is_err());
let huge_pad=plain.pad_right(300000000,32);
print("bytes_huge_pad",huge_pad.is_err(),
    huge_pad.unwrap_err());
let empty_sep_split=plain.split(Bytes());
print("empty_sep_split",empty_sep_split.is_err(),
    empty_sep_split.unwrap_err());
let grown=Bytes();
let appended=grown.append_codepoint(8594);
print("append_codepoint",appended.unwrap(),
    grown.length());
let bad_cp=grown.append_codepoint(55296);
print("append_surrogate",bad_cp.is_err(),
    bad_cp.unwrap_err(),grown.length());
let bad_cp2=grown.append_codepoint(1114112);
print("append_too_big",bad_cp2.is_err());
let cursor_src=Bytes.from_text("a");
let cursor=Utf8Cursor(move cursor_src);
let peeked=cursor.peek_codepoint();
print("cursor_peek",peeked.unwrap(),cursor.position());
let stepped=cursor.next_codepoint();
print("cursor_next",stepped.unwrap(),cursor.position(),
    cursor.remaining());
let at_end=cursor.next_codepoint();
print("cursor_at_end",at_end.is_err(),at_end.unwrap_err());
print("cursor_seek",cursor.seek_byte(0),
    cursor.seek_byte(5),cursor.position());
let comma_sep=Bytes.from_text(",");
let joined_empty_r=comma_sep.join(Vector<Bytes>());
show_hex("join_no_parts",joined_empty_r.take());
let count_empty=plain.count(Bytes());
print("count_empty_needle",count_empty,
    plain.find(Bytes()));
let split_fields=plain.split_byte(98);
print("split_byte_fields",split_fields.length());
while split_fields.length()>0 {
    let field=split_fields.remove(0);
    show_hex("split_byte_field",move field);
}
'''

EDGE_EXPECTED = [
    "snapshot_after_owner_clear 2 20 30",
    "owner_untouched_by_slice 1 2",
    "view_snapshot 2 6 999",
    "empty_slice true 0",
    "empty_first_none true",
    "repeated 3 7 3",
    "bad_range true 1",
    "word_slice true 1",
    "word_min apple",
    "empty_sort 0 0 true",
    "empty_search true 0",
    "single_nth 42",
    "str_sorted apple",
    "str_sorted apple",
    "str_sorted fig",
    "str_sorted pear",
    "dbl_nan_last -1 false",
    "dbl_nan_last -0 false",
    "dbl_nan_last 0 false",
    "dbl_nan_last 2.5 false",
    "dbl_nan_last 3 false",
    "dbl_nan_last nan true",
    "dbl_nan_last nan true",
    "is_sorted_nan_vacuous true",
    "bad_cmp_permutation 6 28",
    "bad_cmp_unstable_permutation 6 28",
    "nul_len 3 1",
    "nul_try_to_text true 1",
    "plain_try_to_text true abc",
    "bytes_bad_repeat true 1",
    "bytes_huge_repeat true 3",
    "bytes_bad_pad true",
    "bytes_huge_pad true 3",
    "empty_sep_split true 1",
    "append_codepoint 3 3",
    "append_surrogate true 1 3",
    "append_too_big true",
    "cursor_peek 97 0",
    "cursor_next 97 1 0",
    "cursor_at_end true 0",
    "cursor_seek true false 0",
    "join_no_parts 0 -",
    "count_empty_needle 4 0",
    "split_byte_fields 2",
    "split_byte_field 1 61",
    "split_byte_field 1 63",
]

PROP_PROGRAM = r'''
import "std/testing_property.nx";
import "std/slice.nx";
import "std/sort.nx";
import "std/bytes_text.nx";
closure Even(x:long long):bool;
function show(name:string,r:PropResult):void {
    print(name,r.passed,r.cases_run,r.failure_code);
}
let sort_body:PropBody=closure (d:Draw):long long {
    let v=d.vector_ints(0,40,-20,20);
    let sum:long long=0;
    for i in range(0,v.length()) {sum=sum+v.at(i);}
    let sorted=sort_stable<long long>(v.clone());
    if !is_sorted<long long>(sorted.clone()) {return 1;}
    let sorted_sum:long long=0;
    for i in range(0,sorted.length()) {
        sorted_sum=sorted_sum+sorted.at(i);
    }
    if sorted_sum!=sum {return 2;}
    let unstable=sort_unstable<long long>(v.clone());
    if !is_sorted<long long>(unstable.clone()) {return 3;}
    for i in range(0,sorted.length()) {
        if sorted.at(i)!=unstable.at(i) {return 4;}
    }
    let needle=d.int_range(-25,25);
    let lo=lower_bound<long long>(sorted.clone(),needle);
    let hi=upper_bound<long long>(sorted.clone(),needle);
    if lo>hi {return 5;}
    for i in range(0,lo) {
        if sorted.at(i)>=needle {return 6;}
    }
    for i in range(lo,hi) {
        if sorted.at(i)!=needle {return 7;}
    }
    for i in range(hi,sorted.length()) {
        if sorted.at(i)<=needle {return 8;}
    }
    if v.length()>0 {
        let k=d.int_below(v.length());
        let kth_r=kth_smallest<long long>(v.clone(),k);
        if kth_r.is_err() {return 9;}
        if kth_r.unwrap()!=sorted.at(k) {return 10;}
    }
    return 0;
};
show("sort_laws",prop_run(sort_body,31,200));
let slice_body:PropBody=closure (d:Draw):long long {
    let v=d.vector_ints(0,30,-50,50);
    let s=Slice<long long>.from_vector(v.clone());
    let chunk=d.int_range(1,7);
    let chunks_r=s.chunks(chunk);
    if chunks_r.is_err() {return 11;}
    let chunks=chunks_r.take();
    let total:long long=0;
    let sum:long long=0;
    while chunks.length()>0 {
        let part=chunks.remove(0);
        if part.length()>chunk {return 12;}
        total=total+part.length();
        for i in range(0,part.length()) {
            sum=sum+part.at(i);
        }
    }
    if total!=v.length() {return 13;}
    let expected_sum:long long=0;
    for i in range(0,v.length()) {
        expected_sum=expected_sum+v.at(i);
    }
    if sum!=expected_sum {return 14;}
    let mid=d.int_below(v.length()+1);
    let split_r=s.split_at(mid);
    if split_r.is_err() {return 15;}
    let pair=split_r.take();
    let cat=slice_concat<long long>(pair.first.clone(),
        pair.second.clone());
    if !cat.equals(s.clone()) {return 16;}
    let window=d.int_range(1,9);
    let windows_r=s.windows(window);
    if windows_r.is_err() {return 17;}
    let windows=windows_r.take();
    let expected_windows:long long=0;
    if window<=v.length() {
        expected_windows=v.length()-window+1;
    }
    if windows.length()!=expected_windows {return 18;}
    let rotated=s.clone();
    let rot_r=rotated.rotate_left(3);
    if rot_r.is_err() {return 19;}
    let back_r=rotated.rotate_right(3);
    if back_r.is_err() {return 20;}
    if !rotated.equals(s.clone()) {return 21;}
    let rev_once=s.reversed();
    let rev_twice=rev_once.reversed();
    if !rev_twice.equals(s.clone()) {
        return 22;
    }
    return 0;
};
show("slice_laws",prop_run(slice_body,37,200));
let bytes_body:PropBody=closure (d:Draw):long long {
    let raw=d.vector_ints(0,40,0,255);
    let b=Bytes();
    for i in range(0,raw.length()) {
        b.push_byte((unsigned char)raw.at(i));
    }
    let hex=b.hex_encode();
    let hex_back_r=Bytes.from_hex(hex.to_string());
    if hex_back_r.is_err() {return 31;}
    let hex_back=hex_back_r.take();
    if !hex_back.equals(b.clone()) {return 32;}
    let b64=b.base64_encode();
    let b64_back_r=Bytes.from_base64(b64.to_string());
    if b64_back_r.is_err() {return 33;}
    let b64_back=b64_back_r.take();
    if !b64_back.equals(b.clone()) {return 34;}
    let b64u=b.base64_encode_urlsafe();
    let b64u_back_r=Bytes.from_base64_urlsafe(
        b64u.to_string());
    if b64u_back_r.is_err() {return 35;}
    let b64u_back=b64u_back_r.take();
    if !b64u_back.equals(b.clone()) {return 36;}
    let brev_once=b.reversed();
    let brev_twice=brev_once.reversed();
    if !brev_twice.equals(b.clone()) {
        return 37;
    }
    let upper=b.ascii_upper();
    let upper_lower=upper.ascii_lower();
    if !upper_lower.equals(b.ascii_lower()) {
        return 38;
    }
    let ascii_raw=d.vector_ints(0,30,0,127);
    let ascii=Bytes();
    for i in range(0,ascii_raw.length()) {
        ascii.push_byte((unsigned char)ascii_raw.at(i));
    }
    if !ascii.utf8_validate() {return 39;}
    let cps_r=ascii.utf8_codepoints();
    if cps_r.is_err() {return 40;}
    let back_r=bytes_from_codepoints(cps_r.take());
    if back_r.is_err() {return 41;}
    let ascii_back=back_r.take();
    if !ascii_back.equals(ascii.clone()) {return 42;}
    return 0;
};
show("bytes_laws",prop_run(bytes_body,41,200));
let partition_body:PropBody=closure (d:Draw):long long {
    let v=d.vector_ints(0,40,-30,30);
    let part=partition<long long,Even>(v.clone(),
        closure (x:long long):bool {return x%2==0;});
    if part.matched.length()+part.rest.length()!=
            v.length() {return 51;}
    for i in range(0,part.matched.length()) {
        if part.matched.at(i)%2!=0 {return 52;}
    }
    for i in range(0,part.rest.length()) {
        if part.rest.at(i)%2==0 {return 53;}
    }
    // Stability: matched is a subsequence of v.
    let at:long long=0;
    for i in range(0,v.length()) {
        if at<part.matched.length() &&
                v.at(i)==part.matched.at(at) &&
                v.at(i)%2==0 {
            at=at+1;
        }
    }
    if at!=part.matched.length() {return 54;}
    return 0;
};
show("partition_laws",prop_run(partition_body,43,200));
'''

PROP_EXPECTED = [
    "sort_laws true 200 0",
    "slice_laws true 200 0",
    "bytes_laws true 200 0",
    "partition_laws true 200 0",
]

SCALE_PROGRAM = r'''
import "std/slice.nx";
import "std/sort.nx";
import "std/bytes_text.nx";
let v=Vector<long long>();
let sum:long long=0;
for i in range(0,50000) {
    let value=(i*2654435761)%1000003;
    v.push(value); sum=sum+value;
}
let stable=sort_stable<long long>(v.clone());
let stable_sum:long long=0;
for i in range(0,stable.length()) {
    stable_sum=stable_sum+stable.at(i);
}
print("sort_scale_stable",stable.length(),
    is_sorted<long long>(stable.clone()),stable_sum==sum);
let unstable=sort_unstable<long long>(v.clone());
print("sort_scale_unstable",unstable.length(),
    is_sorted<long long>(unstable.clone()),
    unstable.at(0)==stable.at(0),
    unstable.at(49999)==stable.at(49999));
let equal_vec=Vector<long long>();
for i in range(0,20000) {equal_vec.push(7);}
let equal_sorted=sort_unstable<long long>(move equal_vec);
print("sort_scale_all_equal",equal_sorted.length(),
    equal_sorted.at(0),equal_sorted.at(19999));
let reverse_vec=Vector<long long>();
for i in range(0,20000) {reverse_vec.push(20000-i);}
let reverse_sorted=sort_unstable<long long>(
    reverse_vec.clone());
print("sort_scale_reverse",
    is_sorted<long long>(reverse_sorted.clone()),
    reverse_sorted.at(0),reverse_sorted.at(19999));
let organ=Vector<long long>();
for i in range(0,10000) {organ.push(i);}
for i in range(0,10000) {organ.push(10000-i);}
let organ_sorted=sort_unstable<long long>(move organ);
print("sort_scale_organ_pipe",
    is_sorted<long long>(organ_sorted.clone()),
    organ_sorted.at(0),organ_sorted.at(19999));
let kth_r=kth_smallest<long long>(v.clone(),25000);
print("select_scale",kth_r.unwrap()==stable.at(25000));
let big_slice=Slice<long long>.from_vector(v.clone());
let chunks_r=big_slice.chunks(1000);
let chunks=chunks_r.take();
print("slice_scale_chunks",chunks.length());
let a_src=Bytes.from_text("a");
let haystack_r=a_src.repeat(200000);
let haystack=haystack_r.take();
let needle_r=a_src.repeat(999);
let needle=needle_r.take();
needle.push_byte(98);
print("bytes_scale_kmp_miss",haystack.find(needle.clone()),
    haystack.count(Bytes.from_text("aa")));
let big_hex=haystack.hex_encode();
let big_hex_back_r=Bytes.from_hex(big_hex.to_string());
let big_hex_back=big_hex_back_r.take();
print("bytes_scale_hex_roundtrip",
    big_hex_back.equals(haystack.clone()));
let big_b64=haystack.base64_encode();
let big_b64_back_r=Bytes.from_base64(big_b64.to_string());
let big_b64_back=big_b64_back_r.take();
print("bytes_scale_b64_roundtrip",
    big_b64_back.equals(haystack.clone()));
'''
SCALE_EXPECTED = [
    "sort_scale_stable 50000 true true",
    "sort_scale_unstable 50000 true true true",
    "sort_scale_all_equal 20000 7 7",
    "sort_scale_reverse true 1 20000",
    "sort_scale_organ_pipe true 0 10000",
    "select_scale true",
    "slice_scale_chunks 50",
    "bytes_scale_kmp_miss -1 100000",
    "bytes_scale_hex_roundtrip true",
    "bytes_scale_b64_roundtrip true",
]

TRAPS = [
    ("slice_at_oob",
     'import "std/slice.nx";\n'
     'let s=Slice<long long>.empty();\nprint(s.at(0));\n'),
    ("slice_sub_slice_oob",
     'import "std/slice.nx";\n'
     'let v:Vector<long long>=[1,2];\n'
     'let s=Slice<long long>.from_vector(move v);\n'
     'let t=s.sub_slice(0,3);\nprint(t.length());\n'),
    ("stale_view_snapshot",
     'import "std/slice.nx";\n'
     'let v:Vector<long long>=[1,2,3];\n'
     'let view=v.view(0,3);\n'
     'v.pop();\n'
     'let s=slice_from_view<long long>(v.clone(),view);\n'
     'print(s.length());\n'),
    ("bytes_to_text_nul",
     'import "std/bytes_text.nx";\n'
     'let b=Bytes();\nb.push_byte(0);\n'
     'print(b.to_text());\n'),
    ("bytes_at_oob",
     'import "std/bytes_text.nx";\n'
     'let b=Bytes();\nprint((long long)b.at(0));\n'),
]

REJECTS = [
    ("must_use_slice_try_sub_slice",
     'import "std/slice.nx";\n'
     'let s=Slice<long long>.empty();\ns.try_sub_slice(0,0);\n'),
    ("must_use_nth_element",
     'import "std/sort.nx";\n'
     'let v:Vector<long long>=[1];\n'
     'nth_element<long long>(move v,0);\n'),
    ("must_use_bytes_from_hex",
     'import "std/bytes_text.nx";\nBytes.from_hex("00");\n'),
    ("must_use_bytes_split",
     'import "std/bytes_text.nx";\n'
     'let b=Bytes.from_text("a,b");\n'
     'b.split(Bytes.from_text(","));\n'),
    ("move_only_slice_element",
     'import "std/slice.nx";\n'
     'let s=Slice<Vector<long long>>.empty();\n'
     'print(s.length());\n'),
    ("move_only_sort_element",
     'import "std/sort.nx";\n'
     'let v=Vector<Vector<long long>>();\n'
     'let s=sort_stable<Vector<long long>>(move v);\n'
     'print(s.length());\n'),
]


def main():
    global diff_cases
    rng = random.Random(13013)

    slice_cases = []
    scripted = [[], [7], [3, 1], [5, 5, 5], [9, 7, 5, 3, 1],
                [1, 2, 3, 4], [2, -1, 2, -1, 2]]
    for elems in scripted:
        n = len(elems)
        slice_cases.append(
            (elems, 0, n, 2, 2, 1, elems[0] if elems else 3,
             n // 2))
    for _ in range(90):
        n = rng.randint(0, 24)
        elems = [rng.randint(-9, 9) for _ in range(n)]
        lo = rng.randint(0, n)
        hi = rng.randint(lo, n)
        slice_cases.append(
            (elems, lo, hi, rng.randint(1, 6),
             rng.randint(1, 8), rng.randint(0, 30),
             rng.randint(-9, 9), rng.randint(0, n)))
    diff_cases += len(slice_cases)

    sort_cases = []
    for elems in scripted + [[0], [2, 1], list(range(20, 0, -1)),
                             [4] * 17, list(range(17))]:
        sort_cases.append(
            (elems, elems[0] if elems else 5,
             len(elems) // 2))
    for _ in range(90):
        n = rng.choice([0, 1, 2, 3, 5, 16, 17, 18, 33,
                        rng.randint(0, 60)])
        elems = [rng.randint(-15, 15) for _ in range(n)]
        sort_cases.append(
            (elems, rng.randint(-16, 16),
             rng.randrange(n) if n else 0))
    diff_cases += len(sort_cases)

    pairs_cases = [[], [0], [1, 0, 1, 0, 1],
                   [2, 2, 2, 2], list(range(9, -1, -1))]
    for _ in range(40):
        n = rng.randint(0, 30)
        pairs_cases.append([rng.randint(0, 3)
                            for _ in range(n)])
    diff_cases += len(pairs_cases)

    bytes_cases = []
    scripted_bytes = [b"", b"a", b"Hello, World!", b"\x00\xff\x00",
                      b"  padded  ", b"a,,b,", b"aaaa",
                      b"AbC xYz 123", b"\xc3\xa9\xe2\x86\x92"]
    for data in scripted_bytes:
        bytes_cases.append((data, b",", len(data) + 3, 46))
    for _ in range(80):
        n = rng.randint(0, 28)
        alphabet = rng.choice([
            bytes(range(256)),
            b"abcXYZ 09,.\t",
            b"aaab",
            bytes(range(128)),
        ])
        data = bytes(rng.choice(alphabet) for _ in range(n))
        sep_len = rng.randint(1, 3)
        sep = bytes(rng.choice(b"ab,.") for _ in range(sep_len))
        if rng.random() < 0.3 and n >= 2:
            start = rng.randrange(n - 1)
            sep = data[start:start + rng.randint(1, 2)]
            if not sep:
                sep = b"a"
        bytes_cases.append(
            (data, sep, rng.randint(0, n + 6),
             rng.choice(b" .0*")))
    diff_cases += len(bytes_cases)

    utf8_cases = [
        b"", b"hello", "héllo→".encode(), "𝄞".encode(),
        bytes([0xC2, 0x80]), bytes([0xDF, 0xBF]),
        bytes([0xE0, 0xA0, 0x80]), bytes([0xED, 0x9F, 0xBF]),
        bytes([0xEE, 0x80, 0x80]), bytes([0xEF, 0xBF, 0xBF]),
        bytes([0xF0, 0x90, 0x80, 0x80]),
        bytes([0xF4, 0x8F, 0xBF, 0xBF]),
        bytes([0xC0, 0x80]), bytes([0xC1, 0xBF]),
        bytes([0xE0, 0x80, 0x80]), bytes([0xE0, 0x9F, 0xBF]),
        bytes([0xED, 0xA0, 0x80]), bytes([0xED, 0xBF, 0xBF]),
        bytes([0xF0, 0x80, 0x80, 0x80]),
        bytes([0xF0, 0x8F, 0xBF, 0xBF]),
        bytes([0xF4, 0x90, 0x80, 0x80]),
        bytes([0xF5, 0x80, 0x80, 0x80]),
        bytes([0x80]), bytes([0xBF]), bytes([0xC2]),
        bytes([0xE2, 0x82]), bytes([0xF0, 0x9F, 0x92]),
        b"ok" + bytes([0xFF]) + b"no",
        b"ok" + bytes([0xC2, 0x41]),
        bytes([0xE2, 0x28, 0xA1]),
        bytes([0xF0, 0x28, 0x8C, 0x28]),
    ]
    for _ in range(60):
        n = rng.randint(0, 14)
        utf8_cases.append(bytes(rng.randrange(256)
                                for _ in range(n)))
    for _ in range(30):
        cps = [rng.choice([rng.randint(0, 127),
                           rng.randint(128, 2047),
                           rng.randint(2048, 65535),
                           rng.randint(65536, 0x10FFFF)])
               for _ in range(rng.randint(0, 8))]
        cps = [cp if not 0xD800 <= cp <= 0xDFFF else 0xFFFD
               for cp in cps]
        utf8_cases.append(
            "".join(chr(cp) for cp in cps).encode("utf-8"))
    diff_cases += len(utf8_cases)

    codepoint_cases = [
        [], [0], [127], [128], [2047], [2048], [65535],
        [65536], [0x10FFFF], [104, 233, 8594],
        [-1], [0xD800], [0xDFFF], [0x110000],
        [65, 0xD800, 66], [65, 66, -5],
    ]
    for _ in range(30):
        codepoint_cases.append(
            [rng.randint(0, 0x2FFFF)
             for _ in range(rng.randint(0, 6))])
    diff_cases += len(codepoint_cases)
    diff_cases += len(HEX_CASES) + len(B64_CASES) + \
        len(B64URL_CASES)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        run_program(tmp, "slice_diff",
                    slice_program(slice_cases),
                    slice_expected(slice_cases))
        run_program(tmp, "sort_diff",
                    sort_program(sort_cases),
                    sort_expected(sort_cases))
        run_program(tmp, "pairs_diff",
                    pairs_program(pairs_cases),
                    pairs_expected(pairs_cases))
        run_program(tmp, "bytes_diff",
                    bytes_program(bytes_cases),
                    bytes_expected(bytes_cases))
        run_program(tmp, "utf8_diff",
                    utf8_program(utf8_cases, codepoint_cases),
                    utf8_expected(utf8_cases, codepoint_cases))
        run_program(tmp, "codec_diff", codec_program(),
                    codec_expected())
        run_program(tmp, "edges", EDGE_PROGRAM, EDGE_EXPECTED)
        run_program(tmp, "property", PROP_PROGRAM,
                    PROP_EXPECTED)
        run_program(tmp, "scale", SCALE_PROGRAM,
                    SCALE_EXPECTED)
        for name, code in TRAPS:
            src = tmp / f"trap_{name}.nx"
            exe = tmp / f"trap_{name}.bin"
            src.write_text(code)
            build = subprocess.run(
                [str(ROOT / "nxc-self"), "build", str(src),
                 "--audit-heap", "-O2", "-o", str(exe)],
                capture_output=True, text=True, timeout=120,
                cwd=tmp)
            check(f"trap {name} builds",
                  build.returncode == 0,
                  build.stdout + build.stderr)
            if build.returncode == 0:
                run = subprocess.run(
                    [str(exe)], capture_output=True,
                    text=True, timeout=60, cwd=tmp)
                check(f"trap {name} exits 101",
                      run.returncode == 101,
                      f"exit {run.returncode} "
                      f"{run.stdout} {run.stderr}")
        for name, code in REJECTS:
            src = tmp / f"reject_{name}.nx"
            src.write_text(code)
            proc = subprocess.run(
                [str(ROOT / "nxc-self"), "check", str(src)],
                capture_output=True, text=True, timeout=120,
                cwd=tmp)
            check(f"reject {name}", proc.returncode != 0,
                  proc.stdout + proc.stderr)
        hello_src = tmp / "hello.nx"
        hello_exe = tmp / "hello.bin"
        hello_src.write_text('print("hello");\n')
        build = subprocess.run(
            [str(ROOT / "nxc-self"), "build", str(hello_src),
             "-O2", "-o", str(hello_exe)],
            capture_output=True, text=True, timeout=120,
            cwd=tmp)
        check("hello builds", build.returncode == 0,
              build.stdout + build.stderr)
        hello_size = hello_exe.stat().st_size \
            if hello_exe.exists() else -1
        check("hello size 6120", hello_size == 6120,
              f"actual {hello_size}")
        if hello_exe.exists():
            run = subprocess.run(
                [str(hello_exe)], capture_output=True,
                text=True, timeout=60, cwd=tmp)
            check("hello runs", run.stdout == "hello\n",
                  run.stdout + run.stderr)
    print(f"item13b: {checks} checks, {len(failures)} "
          f"failures; differential_cases={diff_cases} "
          f"slice_cases={len(slice_cases)} "
          f"sort_cases={len(sort_cases)} "
          f"pairs_cases={len(pairs_cases)} "
          f"bytes_cases={len(bytes_cases)} "
          f"utf8_cases={len(utf8_cases)} "
          f"codepoint_cases={len(codepoint_cases)} "
          f"codec_cases={len(HEX_CASES) + len(B64_CASES) + len(B64URL_CASES)} "
          f"property_cases=800 hello_size={hello_size}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
