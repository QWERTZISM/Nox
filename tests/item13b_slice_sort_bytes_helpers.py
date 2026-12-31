# SPDX-License-Identifier: MIT
"""Helpers for tests/item13b_slice_sort_bytes.py: program builders and Python oracles,
extracted verbatim to keep each file under the
1200-line cap. The suite entry point stays
tests/item13b_slice_sort_bytes.py; it imports these names back."""
import base64
import bisect


def flat_literal(values):
    return "[" + ",".join(str(v) for v in values) + "]"


def bstr(v):
    return "true" if v else "false"


def vec_lines(name, values):
    return [f"{name} {len(values)}"] + [str(v) for v in values]


# ---------------------------------------------------------------- slice
def slice_program(cases):
    flat = []
    for elems, lo, hi, chunk, window, rot, value, mid in cases:
        flat += [len(elems)] + elems + [lo, hi, chunk,
                                        window, rot, value, mid]
    return r'''
import "std/slice.nx";
closure Inc(x:long long):long long;
closure Even(x:long long):bool;
closure Add(acc:long long,x:long long):long long;
function show_slice(name:string,s:Slice<long long>):void {
    print(name,s.length(),s.is_empty());
    for i in range(0,s.length()) {print(s.at(i));}
}
function show_parts(name:string,parts:Vector<Slice<long long>>):void {
    print(name,parts.length());
    while parts.length()>0 {
        let part=parts.remove(0);
        show_slice("part",move part);
    }
}
let data:Vector<long long>=''' + flat_literal(flat) + r''';
let pos:long long=0;
let case_index:long long=0;
while pos<data.length() {
    let n=data.at(pos); pos=pos+1;
    let v=Vector<long long>();
    for i in range(0,n) {v.push(data.at(pos)); pos=pos+1;}
    let lo=data.at(pos); let hi=data.at(pos+1);
    let chunk=data.at(pos+2); let window=data.at(pos+3);
    let rot=data.at(pos+4); let value=data.at(pos+5);
    let mid=data.at(pos+6); pos=pos+7;
    let s=Slice<long long>.from_vector(move v);
    print("case",case_index,s.length(),s.is_empty());
    case_index=case_index+1;
    let first_o=s.first(); let last_o=s.last();
    let first_v:long long=-999; let last_v:long long=-999;
    if first_o.is_some() {first_v=first_o.unwrap();}
    if last_o.is_some() {last_v=last_o.unwrap();}
    let min_o=s.min(); let max_o=s.max();
    let min_v:long long=-999; let max_v:long long=-999;
    if min_o.is_some() {min_v=min_o.unwrap();}
    if max_o.is_some() {max_v=max_o.unwrap();}
    print("ends",first_v,last_v,min_v,max_v);
    print("search",s.contains(value),s.index_of(value),
        s.rindex_of(value),s.count_of(value));
    show_slice("sub",s.sub_slice(lo,hi));
    let bad_sub=s.try_sub_slice(0,n+1);
    print("bad_sub",bad_sub.is_err(),bad_sub.unwrap_err());
    let chunks_r=s.chunks(chunk);
    show_parts("chunks",chunks_r.take());
    let rchunks_r=s.rchunks(chunk);
    show_parts("rchunks",rchunks_r.take());
    let windows_r=s.windows(window);
    show_parts("windows",windows_r.take());
    let split_r=s.split_at(mid); let pair=split_r.take();
    show_slice("split_left",pair.first.clone());
    show_slice("split_right",pair.second.clone());
    let cat=slice_concat<long long>(pair.first.clone(),
        pair.second.clone());
    print("split_concat_equals",cat.equals(s.clone()));
    let rotated=s.clone();
    let rot_r=rotated.rotate_left(rot);
    print("rotated_amount",rot_r.unwrap());
    show_slice("rotated",rotated.clone());
    let back_r=rotated.rotate_right(rot);
    print("rotate_back",back_r.unwrap(),
        rotated.equals(s.clone()));
    show_slice("reversed",s.reversed());
    let prefix_r=s.prefix(hi-lo);
    show_slice("prefix",prefix_r.take());
    let suffix_r=s.suffix(hi-lo);
    show_slice("suffix",suffix_r.take());
    print("affix",s.starts_with(s.sub_slice(lo,hi)),
        s.ends_with(s.sub_slice(lo,hi)),
        s.compare(s.reversed()),s.equals(s.clone()));
    let mapped=s.map<long long,Inc>(
        closure (x:long long):long long {return x+1;});
    show_slice("mapped",move mapped);
    let filtered=s.filter<Even>(
        closure (x:long long):bool {return x%2==0;});
    show_slice("filtered",move filtered);
    print("fold_any_all_find",
        s.fold<long long,Add>(0,
            closure (a:long long,x:long long):long long {
                return a+x;}),
        s.any<Even>(closure [copy value:long long]
            (x:long long):bool {return x==value;}),
        s.all<Even>(closure (x:long long):bool {
            return x>=-100;}),
        s.find_position<Even>(
            closure [copy value:long long]
                (x:long long):bool {
                    return x==value;}));
    let bad_chunks=s.chunks(0);
    print("bad_chunks",bad_chunks.is_err());
    let bad_windows=s.windows(-1);
    print("bad_windows",bad_windows.is_err());
    let bad_split=s.split_at(n+1);
    print("bad_split",bad_split.is_err());
    let clone_for_err=s.clone();
    let bad_rot=clone_for_err.rotate_left(-1);
    print("bad_rotate",bad_rot.is_err());
    let bad_set=clone_for_err.try_set(n,0);
    print("bad_set",bad_set.is_err());
    let bad_swap=clone_for_err.swap(0,n);
    print("bad_swap",bad_swap.is_err());
    let bad_repeat=Slice<long long>.repeat(7,-1);
    print("bad_repeat",bad_repeat.is_err());
    let taken=s.clone();
    let taken_vec=taken.take_vector();
    let taken_sum:long long=0;
    for i in range(0,taken_vec.length()) {
        taken_sum=taken_sum+taken_vec.at(i);
    }
    print("take_vector",taken_vec.length(),taken.length(),
        taken_sum);
}
'''


def slice_expected(cases):
    out = []
    for idx, (elems, lo, hi, chunk, window, rot,
              value, mid) in enumerate(cases):
        def show(name, vals):
            out.append(f"{name} {len(vals)} {bstr(not vals)}")
            out.extend(str(v) for v in vals)

        def show_parts(name, parts):
            out.append(f"{name} {len(parts)}")
            for part in parts:
                show("part", part)

        out.append(f"case {idx} {len(elems)} "
                   f"{bstr(not elems)}")
        out.append(
            f"ends {elems[0] if elems else -999} "
            f"{elems[-1] if elems else -999} "
            f"{min(elems) if elems else -999} "
            f"{max(elems) if elems else -999}")
        out.append(
            f"search {bstr(value in elems)} "
            f"{elems.index(value) if value in elems else -1} "
            f"{len(elems)-1-elems[::-1].index(value) if value in elems else -1} "
            f"{elems.count(value)}")
        show("sub", elems[lo:hi])
        out.append("bad_sub true 1")
        show_parts("chunks",
                   [elems[i:i + chunk]
                    for i in range(0, len(elems), chunk)])
        if elems:
            first_len = len(elems) % chunk or chunk
            rparts = [elems[:first_len]] + [
                elems[i:i + chunk]
                for i in range(first_len, len(elems), chunk)]
        else:
            rparts = []
        show_parts("rchunks", rparts)
        show_parts("windows",
                   [elems[i:i + window]
                    for i in range(0, len(elems) - window + 1)]
                   if window <= len(elems) else [])
        show("split_left", elems[:mid])
        show("split_right", elems[mid:])
        out.append("split_concat_equals true")
        amount = rot % len(elems) if len(elems) >= 2 else 0
        out.append(f"rotated_amount {amount}")
        rotated = (elems[amount:] + elems[:amount]
                   if elems else [])
        show("rotated", rotated)
        # rotate_right(rot) rotates left by n-amount
        # and reports that amount (0 when amount==0
        # because the early return fires first).
        back_reported = (len(elems) - amount
                         if amount else 0)
        out.append(f"rotate_back {back_reported} true")
        show("reversed", elems[::-1])
        show("prefix", elems[:hi - lo])
        show("suffix", elems[len(elems) - (hi - lo):]
             if hi > lo else [])
        sub = elems[lo:hi]
        rev = elems[::-1]
        cmpv = (elems > rev) - (elems < rev)
        out.append(
            f"affix {bstr(elems[:len(sub)] == sub)} "
            f"{bstr(elems[len(elems)-len(sub):] == sub if sub else True)} "
            f"{cmpv} true")
        show("mapped", [x + 1 for x in elems])
        show("filtered", [x for x in elems if x % 2 == 0])
        out.append(
            f"fold_any_all_find {sum(elems)} "
            f"{bstr(value in elems)} "
            f"{bstr(all(x >= -100 for x in elems))} "
            f"{elems.index(value) if value in elems else -1}")
        out += ["bad_chunks true", "bad_windows true",
                "bad_split true", "bad_rotate true",
                "bad_set true", "bad_swap true",
                "bad_repeat true"]
        out.append(f"take_vector {len(elems)} 0 {sum(elems)}")
    return out


# ---------------------------------------------------------------- sort
def sort_program(cases):
    flat = []
    for elems, needle, k in cases:
        flat += [len(elems)] + elems + [needle, k]
    return r'''
import "std/sort.nx";
closure CmpLL(a:long long,b:long long):long long;
closure KeyMod(x:long long):long long;
closure Even(x:long long):bool;
function show_vec(name:string,v:Vector<long long>):void {
    print(name,v.length());
    for i in range(0,v.length()) {print(v.at(i));}
}
let data:Vector<long long>=''' + flat_literal(flat) + r''';
let pos:long long=0;
let case_index:long long=0;
while pos<data.length() {
    let n=data.at(pos); pos=pos+1;
    let v=Vector<long long>();
    for i in range(0,n) {v.push(data.at(pos)); pos=pos+1;}
    let needle=data.at(pos); let k=data.at(pos+1);
    pos=pos+2;
    print("case",case_index,n);
    case_index=case_index+1;
    print("is_sorted_before",is_sorted<long long>(v.clone()),
        is_sorted_desc<long long>(v.clone()));
    let sorted=sort_stable<long long>(v.clone());
    show_vec("stable",sorted.clone());
    show_vec("unstable",sort_unstable<long long>(v.clone()));
    show_vec("stable_desc",sort_stable_desc<long long>(v.clone()));
    show_vec("unstable_desc",
        sort_unstable_desc<long long>(v.clone()));
    let by_desc=sort_by<long long,CmpLL>(v.clone(),
        closure (a:long long,b:long long):long long {
            if a>b {return -1;}
            if a<b {return 1;}
            return 0;});
    show_vec("by_desc",move by_desc);
    let by_unstable=sort_unstable_by<long long,CmpLL>(
        v.clone(),
        closure (a:long long,b:long long):long long {
            if a<b {return -1;}
            if a>b {return 1;}
            return 0;});
    show_vec("by_unstable",move by_unstable);
    let keyed=sort_by_key<long long,long long,KeyMod>(
        v.clone(),
        closure (x:long long):long long {
            return ((x%3)+3)%3;});
    show_vec("by_key",move keyed);
    print("is_sorted_after",is_sorted<long long>(sorted.clone()),
        is_sorted_by<long long,CmpLL>(sorted.clone(),
            closure (a:long long,b:long long):long long {
                if a<b {return -1;}
                if a>b {return 1;}
                return 0;}));
    show_vec("dedup",dedup<long long>(sorted.clone()));
    show_vec("reversed",vector_reverse<long long>(v.clone()));
    let left=Vector<long long>();
    let right=Vector<long long>();
    for i in range(0,n/2) {left.push(v.at(i));}
    for i in range(n/2,n) {right.push(v.at(i));}
    let merged=merge_sorted<long long>(
        sort_stable<long long>(move left),
        sort_stable<long long>(move right));
    show_vec("merged",move merged);
    let part=partition<long long,Even>(v.clone(),
        closure (x:long long):bool {return x%2==0;});
    show_vec("part_matched",part.matched.clone());
    show_vec("part_rest",part.rest.clone());
    print("bounds",lower_bound<long long>(sorted.clone(),needle),
        upper_bound<long long>(sorted.clone(),needle));
    let range=equal_range<long long>(sorted.clone(),needle);
    print("equal_range",range.lo,range.hi,range.length(),
        range.is_empty());
    let found=binary_search<long long>(sorted.clone(),needle);
    if found.is_ok() {
        print("binary_search",true,found.unwrap());
    }else {
        print("binary_search",false,found.unwrap_err());
    }
    let found_by=binary_search_by<long long,CmpLL>(
        sorted.clone(),needle,
        closure (a:long long,b:long long):long long {
            if a<b {return -1;}
            if a>b {return 1;}
            return 0;});
    if found_by.is_ok() {
        print("binary_search_by",true,found_by.unwrap());
    }else {
        print("binary_search_by",false,found_by.unwrap_err());
    }
    if n>0 {
        let nth_r=nth_element<long long>(v.clone(),k);
        let nth=nth_r.take();
        let property=true;
        for i in range(0,k) {
            if nth.at(i)>nth.at(k) {property=false;}
        }
        for i in range(k+1,n) {
            if nth.at(i)<nth.at(k) {property=false;}
        }
        print("nth",nth.at(k),property);
        let kth_r=kth_smallest<long long>(v.clone(),k);
        print("kth",kth_r.unwrap());
        let nth_by_r=nth_element_by<long long,CmpLL>(
            v.clone(),k,
            closure (a:long long,b:long long):long long {
                if a>b {return -1;}
                if a<b {return 1;}
                return 0;});
        let nth_by=nth_by_r.take();
        print("nth_by_desc",nth_by.at(k));
    }
    let bad_nth=nth_element<long long>(v.clone(),n);
    print("bad_nth",bad_nth.is_err(),bad_nth.unwrap_err());
    let bad_kth=kth_smallest<long long>(v.clone(),-1);
    print("bad_kth",bad_kth.is_err());
    let slice_sorted=slice_sort_stable<long long>(
        Slice<long long>.from_vector(v.clone()));
    print("slice_sorted_len",slice_sorted.length(),
        slice_is_sorted<long long>(slice_sorted.clone()));
    print("slice_bounds",
        slice_lower_bound<long long>(slice_sorted.clone(),needle),
        slice_upper_bound<long long>(slice_sorted.clone(),needle));
    let slice_found=slice_binary_search<long long>(
        slice_sorted.clone(),needle);
    if slice_found.is_ok() {
        print("slice_binary_search",true,slice_found.unwrap());
    }else {
        print("slice_binary_search",false,
            slice_found.unwrap_err());
    }
}
'''


def sort_expected(cases):
    out = []
    for idx, (elems, needle, k) in enumerate(cases):
        out.append(f"case {idx} {len(elems)}")
        out.append(
            f"is_sorted_before {bstr(elems == sorted(elems))} "
            f"{bstr(elems == sorted(elems, reverse=True))}")
        srt = sorted(elems)
        out += vec_lines("stable", srt)
        out += vec_lines("unstable", srt)
        out += vec_lines("stable_desc", srt[::-1])
        out += vec_lines("unstable_desc", srt[::-1])
        out += vec_lines("by_desc", srt[::-1])
        out += vec_lines("by_unstable", srt)
        out += vec_lines(
            "by_key",
            sorted(elems, key=lambda x: ((x % 3) + 3) % 3))
        out.append("is_sorted_after true true")
        deduped = [x for i, x in enumerate(srt)
                   if i == 0 or x != srt[i - 1]]
        out += vec_lines("dedup", deduped)
        out += vec_lines("reversed", elems[::-1])
        out += vec_lines("merged", srt)
        out += vec_lines("part_matched",
                         [x for x in elems if x % 2 == 0])
        out += vec_lines("part_rest",
                         [x for x in elems if x % 2 != 0])
        lo = bisect.bisect_left(srt, needle)
        hi = bisect.bisect_right(srt, needle)
        out.append(f"bounds {lo} {hi}")
        out.append(f"equal_range {lo} {hi} {hi - lo} "
                   f"{bstr(hi == lo)}")
        found = lo < len(srt) and srt[lo] == needle
        out.append(f"binary_search {bstr(found)} {lo}")
        out.append(f"binary_search_by {bstr(found)} {lo}")
        if elems:
            out.append(f"nth {srt[k]} true")
            out.append(f"kth {srt[k]}")
            out.append(f"nth_by_desc {srt[::-1][k]}")
        out.append("bad_nth true 1")
        out.append("bad_kth true")
        out.append(f"slice_sorted_len {len(elems)} true")
        out.append(f"slice_bounds {lo} {hi}")
        out.append(f"slice_binary_search {bstr(found)} {lo}")
    return out


# ------------------------------------------------------- stability pairs
def pairs_program(cases):
    flat = []
    for keys in cases:
        flat += [len(keys)] + keys
    return r'''
import "std/sort.nx";
struct KeyIdx {
    key:long long;
    idx:long long;
    const operator <(rhs:KeyIdx):bool {
        return self.key<rhs.key;
    }
    const operator >(rhs:KeyIdx):bool {
        return self.key>rhs.key;
    }
    const operator ==(rhs:KeyIdx):bool {
        return self.key==rhs.key && self.idx==rhs.idx;
    }
    const operator !=(rhs:KeyIdx):bool {
        return self.key!=rhs.key || self.idx!=rhs.idx;
    }
}
closure PairCmp(a:KeyIdx,b:KeyIdx):long long;
closure PairKey(p:KeyIdx):long long;
let data:Vector<long long>=''' + flat_literal(flat) + r''';
let pos:long long=0;
while pos<data.length() {
    let n=data.at(pos); pos=pos+1;
    let pairs=Vector<KeyIdx>();
    for i in range(0,n) {
        pairs.push(KeyIdx(data.at(pos),i));
        pos=pos+1;
    }
    print("pairs_case",n);
    let stable=sort_stable<KeyIdx>(pairs.clone());
    for i in range(0,n) {
        let p=stable.at(i);
        print("stable_pair",p.key,p.idx);
    }
    let by=sort_by<KeyIdx,PairCmp>(pairs.clone(),
        closure (a:KeyIdx,b:KeyIdx):long long {
            if a.key<b.key {return -1;}
            if a.key>b.key {return 1;}
            return 0;});
    for i in range(0,n) {
        let p=by.at(i);
        print("by_pair",p.key,p.idx);
    }
    let keyed=sort_by_key<KeyIdx,long long,PairKey>(
        pairs.clone(),
        closure (p:KeyIdx):long long {return p.key;});
    for i in range(0,n) {
        let p=keyed.at(i);
        print("key_pair",p.key,p.idx);
    }
    let unstable=sort_unstable<KeyIdx>(pairs.clone());
    let idx_sum:long long=0;
    let idx_sq:long long=0;
    let keys_sorted=true;
    for i in range(0,n) {
        let p=unstable.at(i);
        idx_sum=idx_sum+p.idx;
        idx_sq=idx_sq+p.idx*p.idx;
        if i>0 && unstable.at(i-1).key>p.key {
            keys_sorted=false;
        }
        print("unstable_key",p.key);
    }
    print("unstable_perm",keys_sorted,idx_sum,idx_sq);
    let merged=merge_sorted_by<KeyIdx,PairCmp>(
        sort_stable<KeyIdx>(pairs.clone()),
        sort_stable<KeyIdx>(pairs.clone()),
        closure (a:KeyIdx,b:KeyIdx):long long {
            if a.key<b.key {return -1;}
            if a.key>b.key {return 1;}
            return 0;});
    for i in range(0,merged.length()) {
        let p=merged.at(i);
        print("merged_pair",p.key,p.idx);
    }
}
'''


def pairs_expected(cases):
    out = []
    for keys in cases:
        pairs = list(enumerate(keys))  # (idx, key)
        out.append(f"pairs_case {len(keys)}")
        stable = sorted(pairs, key=lambda p: p[1])
        for name in ("stable_pair", "by_pair", "key_pair"):
            out += [f"{name} {key} {idx}"
                    for idx, key in stable]
        out += [f"unstable_key {key}"
                for key in sorted(keys)]
        out.append(
            f"unstable_perm true {sum(range(len(keys)))} "
            f"{sum(i * i for i in range(len(keys)))}")
        # Stable merge of the stable list with
        # itself (left wins ties), simulated exactly.
        i = j = 0
        while i < len(stable) and j < len(stable):
            if stable[j][1] < stable[i][1]:
                idx, key = stable[j]
                j += 1
            else:
                idx, key = stable[i]
                i += 1
            out.append(f"merged_pair {key} {idx}")
        for idx, key in stable[i:] + stable[j:]:
            out.append(f"merged_pair {key} {idx}")
    return out


# ---------------------------------------------------------------- bytes
def bytes_program(cases):
    flat = []
    for data, sep, width, fill in cases:
        flat += [len(data)] + list(data) + [len(sep)] + \
            list(sep) + [width, fill]
    return r'''
import "std/bytes_text.nx";
function show_hex(name:string,b:Bytes):void {
    let encoded=b.hex_encode();
    if b.is_empty() {
        print(name,0,"-");
    }else {
        print(name,b.length(),encoded.to_string());
    }
}
let data:Vector<long long>=''' + flat_literal(flat) + r''';
let pos:long long=0;
let case_index:long long=0;
while pos<data.length() {
    let n=data.at(pos); pos=pos+1;
    let b=Bytes();
    for i in range(0,n) {
        b.push_byte((unsigned char)data.at(pos));
        pos=pos+1;
    }
    let sep_len=data.at(pos); pos=pos+1;
    let sep=Bytes();
    for i in range(0,sep_len) {
        sep.push_byte((unsigned char)data.at(pos));
        pos=pos+1;
    }
    let width=data.at(pos); let fill=data.at(pos+1);
    pos=pos+2;
    print("case",case_index,n);
    case_index=case_index+1;
    show_hex("bytes",b.clone());
    let hex=b.hex_encode();
    let hex_upper=b.hex_encode_upper();
    print("hex",hex.to_string());
    print("hex_upper",hex_upper.to_string());
    let hex_back_r=Bytes.from_hex(hex.to_string());
    show_hex("hex_back",hex_back_r.take());
    let b64=b.base64_encode();
    print("base64",b64.to_string());
    let b64_back_r=Bytes.from_base64(b64.to_string());
    show_hex("base64_back",b64_back_r.take());
    let b64u=b.base64_encode_urlsafe();
    print("base64_urlsafe",b64u.to_string());
    let b64u_back_r=Bytes.from_base64_urlsafe(
        b64u.to_string());
    show_hex("base64_urlsafe_back",b64u_back_r.take());
    show_hex("upper",b.ascii_upper());
    show_hex("lower",b.ascii_lower());
    show_hex("reversed",b.reversed());
    show_hex("trim",b.trim_ascii());
    show_hex("ltrim",b.ltrim_ascii());
    show_hex("rtrim",b.rtrim_ascii());
    let repeat_r=b.repeat(2);
    show_hex("repeat2",repeat_r.take());
    let pad_left_r=b.pad_left(width,(unsigned char)fill);
    show_hex("pad_left",pad_left_r.take());
    let pad_right_r=b.pad_right(width,(unsigned char)fill);
    show_hex("pad_right",pad_right_r.take());
    let center_r=b.center(width,(unsigned char)fill);
    show_hex("center",center_r.take());
    let half_r=b.slice_bytes(0,n/2);
    show_hex("first_half",half_r.take());
    print("search",b.find(sep.clone()),b.count(sep.clone()),
        b.contains(sep.clone()),b.starts_with(sep.clone()),
        b.ends_with(sep.clone()),
        b.compare(b.reversed()),b.equals(b.clone()));
    print("byte_search",b.index_of_byte((unsigned char)fill),
        b.rindex_of_byte((unsigned char)fill),
        b.count_byte((unsigned char)fill),
        b.contains_byte((unsigned char)fill));
    let split_r=b.split(sep.clone());
    let fields=split_r.take();
    print("fields",fields.length());
    let join_parts=Vector<Bytes>();
    while fields.length()>0 {
        let field=fields.remove(0);
        show_hex("field",field.clone());
        join_parts.push(move field);
    }
    let joined_r=sep.join(move join_parts);
    show_hex("joined",joined_r.take());
    print("ascii",b.is_ascii(),b.is_ascii_alpha(),
        b.is_ascii_digit(),b.is_ascii_alnum(),
        b.is_ascii_space(),b.is_ascii_lower(),
        b.is_ascii_upper());
    print("utf8",b.utf8_validate(),b.utf8_first_invalid());
    let count_r=b.utf8_codepoint_count();
    if count_r.is_ok() {
        print("codepoint_count",true,count_r.unwrap());
    }else {
        print("codepoint_count",false,count_r.unwrap_err());
    }
    let slice_form=b.to_slice();
    let from_slice=Bytes.from_slice(move slice_form);
    print("slice_roundtrip",from_slice.equals(b.clone()));
    let string_form=b.to_string_owned();
    let from_string=Bytes.from_string(move string_form);
    print("string_roundtrip",from_string.equals(b.clone()));
}
'''


def hex_lines(name, data):
    return [f"{name} {len(data)} "
            f"{data.hex() if data else '-'}"]


def bytes_expected(cases):
    out = []
    for idx, (data, sep, width, fill) in enumerate(cases):
        out.append(f"case {idx} {len(data)}")
        out += hex_lines("bytes", data)
        out.append(f"hex {data.hex()}" if data else "hex ")
        out.append(f"hex_upper {data.hex().upper()}"
                   if data else "hex_upper ")
        out += hex_lines("hex_back", data)
        b64 = base64.b64encode(data).decode()
        out.append(f"base64 {b64}" if b64 else "base64 ")
        out += hex_lines("base64_back", data)
        b64u = base64.urlsafe_b64encode(data).decode()
        out.append(f"base64_urlsafe {b64u}"
                   if b64u else "base64_urlsafe ")
        out += hex_lines("base64_urlsafe_back", data)
        out += hex_lines("upper", data.upper())
        out += hex_lines("lower", data.lower())
        out += hex_lines("reversed", data[::-1])
        out += hex_lines("trim", data.strip())
        out += hex_lines("ltrim", data.lstrip())
        out += hex_lines("rtrim", data.rstrip())
        out += hex_lines("repeat2", data * 2)
        out += hex_lines("pad_left",
                         data.rjust(width, bytes([fill])))
        out += hex_lines("pad_right",
                         data.ljust(width, bytes([fill])))
        out += hex_lines("center",
                         data.center(width, bytes([fill])))
        out += hex_lines("first_half", data[:len(data) // 2])
        cmpv = (data > data[::-1]) - (data < data[::-1])
        out.append(
            f"search {data.find(sep)} {data.count(sep)} "
            f"{bstr(sep in data)} {bstr(data.startswith(sep))} "
            f"{bstr(data.endswith(sep))} {cmpv} true")
        out.append(
            f"byte_search {data.find(bytes([fill]))} "
            f"{data.rfind(bytes([fill]))} "
            f"{data.count(bytes([fill]))} "
            f"{bstr(fill in data)}")
        fields = data.split(sep)
        out.append(f"fields {len(fields)}")
        for field in fields:
            out += hex_lines("field", field)
        out += hex_lines("joined", sep.join(fields))
        out.append(
            f"ascii {bstr(data.isascii())} "
            f"{bstr(data.isalpha())} {bstr(data.isdigit())} "
            f"{bstr(data.isalnum())} {bstr(data.isspace())} "
            f"{bstr(data.islower())} {bstr(data.isupper())}")
        try:
            text = data.decode("utf-8")
            out.append("utf8 true -1")
            out.append(f"codepoint_count true {len(text)}")
        except UnicodeDecodeError as err:
            out.append(f"utf8 false {err.start}")
            out.append(f"codepoint_count false {err.start}")
        out.append("slice_roundtrip true")
        out.append("string_roundtrip true")
    return out


# ------------------------------------------------------------- utf8/codec
def utf8_program(cases, codepoint_cases):
    flat = []
    for data in cases:
        flat += [len(data)] + list(data)
    cp_flat = []
    for cps in codepoint_cases:
        cp_flat += [len(cps)] + cps
    return r'''
import "std/bytes_text.nx";
function show_hex(name:string,b:Bytes):void {
    let encoded=b.hex_encode();
    if b.is_empty() {
        print(name,0,"-");
    }else {
        print(name,b.length(),encoded.to_string());
    }
}
let data:Vector<long long>=''' + flat_literal(flat) + r''';
let pos:long long=0;
while pos<data.length() {
    let n=data.at(pos); pos=pos+1;
    let b=Bytes();
    for i in range(0,n) {
        b.push_byte((unsigned char)data.at(pos));
        pos=pos+1;
    }
    print("utf8_case",n,b.utf8_validate(),
        b.utf8_first_invalid());
    let cps_r=b.utf8_codepoints();
    if cps_r.is_ok() {
        let cps=cps_r.take();
        print("codepoints",cps.length());
        for i in range(0,cps.length()) {
            print(cps.at(i));
        }
        let back_r=bytes_from_codepoints(cps.clone());
        let back=back_r.take();
        print("roundtrip",back.equals(b.clone()));
    }else {
        print("codepoints_err",cps_r.unwrap_err());
    }
    let decoded_r=b.decode_utf8();
    if decoded_r.is_ok() {
        let decoded=decoded_r.take();
        print("decoded_len",decoded.length());
    }else {
        print("decoded_err",decoded_r.unwrap_err());
    }
    let cursor=Utf8Cursor(b.clone());
    let steps:long long=0;
    while true {
        let step=cursor.next_codepoint();
        if step.is_ok() {steps=steps+1; continue;}
        print("cursor_end",steps,step.unwrap_err(),
            cursor.position());
        break;
    }
}
let cp_data:Vector<long long>=''' + flat_literal(cp_flat) + r''';
pos=0;
while pos<cp_data.length() {
    let n=cp_data.at(pos); pos=pos+1;
    let cps=Vector<long long>();
    for i in range(0,n) {
        cps.push(cp_data.at(pos)); pos=pos+1;
    }
    let made_r=bytes_from_codepoints(move cps);
    if made_r.is_ok() {
        show_hex("encoded",made_r.take());
    }else {
        print("encoded_err",made_r.unwrap_err());
    }
}
'''


def utf8_expected(cases, codepoint_cases):
    out = []
    for data in cases:
        try:
            text = data.decode("utf-8")
            out.append(f"utf8_case {len(data)} true -1")
            out.append(f"codepoints {len(text)}")
            out += [str(ord(ch)) for ch in text]
            out.append("roundtrip true")
            out.append(f"decoded_len {len(data)}")
            out.append(f"cursor_end {len(text)} 0 {len(data)}")
        except UnicodeDecodeError as err:
            out.append(f"utf8_case {len(data)} false {err.start}")
            out.append(f"codepoints_err {err.start}")
            out.append(f"decoded_err {err.start}")
            prefix = data[:err.start].decode("utf-8")
            out.append(f"cursor_end {len(prefix)} 1 {err.start}")
    for cps in codepoint_cases:
        bad = next((i for i, cp in enumerate(cps)
                    if cp < 0 or cp > 0x10FFFF
                    or 0xD800 <= cp <= 0xDFFF), None)
        if bad is not None:
            out.append(f"encoded_err {bad}")
        else:
            encoded = "".join(chr(cp) for cp in cps) \
                .encode("utf-8")
            out += hex_lines("encoded", encoded)
    return out


HEX_CASES = ["", "00", "ff", "FF", "48656c6c6f", "48 65\t6c\n6c 6f",
             "0", "abc", "zz", "4g", "0x41", "41 ", " 41",
             "4 1", "-41", "414"]
B64_CASES = ["", "QQ==", "QUE=", "QUFB", "QR==", "QQ", "QQ=",
             "QQ===", "Q===", "====", "QQ==QQ==", "QUFBQQ==",
             "QUFB QUE=", "QUFB\n", "QU$B", "AB=C", "A===",
             "QUFBQUFB", "/w==", "+w==", "-w==", "_w=="]
B64URL_CASES = ["", "-w==", "_w==", "QQ==", "/w==", "+w==",
                "QQ", "====", "AB=C"]


def codec_program():
    lines = ['import "std/bytes_text.nx";',
             'function show_hex(name:string,b:Bytes):void {',
             '    let encoded=b.hex_encode();',
             '    if b.is_empty() {print(name,0,"-");}',
             '    else {print(name,b.length(),'
             'encoded.to_string());}',
             '}']
    for i, text in enumerate(HEX_CASES):
        esc = text.replace("\\", "\\\\").replace('"', '\\"') \
            .replace("\t", "\\t").replace("\n", "\\n")
        lines.append(f'let hex_r{i}=Bytes.from_hex("{esc}");')
        lines.append(
            f'if hex_r{i}.is_ok() '
            f'{{show_hex("hex{i}",hex_r{i}.take());}} '
            f'else {{print("hex{i}_err",hex_r{i}.unwrap_err());}}')
    for i, text in enumerate(B64_CASES):
        esc = text.replace("\\", "\\\\").replace('"', '\\"') \
            .replace("\n", "\\n")
        lines.append(
            f'let b64_r{i}=Bytes.from_base64("{esc}");')
        lines.append(
            f'if b64_r{i}.is_ok() '
            f'{{show_hex("b64_{i}",b64_r{i}.take());}} '
            f'else {{print("b64_{i}_err",'
            f'b64_r{i}.unwrap_err());}}')
    for i, text in enumerate(B64URL_CASES):
        lines.append(
            f'let b64u_r{i}=Bytes.from_base64_urlsafe("{text}");')
        lines.append(
            f'if b64u_r{i}.is_ok() '
            f'{{show_hex("b64u_{i}",b64u_r{i}.take());}} '
            f'else {{print("b64u_{i}_err",'
            f'b64u_r{i}.unwrap_err());}}')
    return "\n".join(lines) + "\n"


def codec_expected():
    out = []
    for i, text in enumerate(HEX_CASES):
        try:
            out += hex_lines(f"hex{i}", bytes.fromhex(text))
        except ValueError:
            out.append(f"hex{i}_err 2")
    for i, text in enumerate(B64_CASES):
        try:
            out += hex_lines(
                f"b64_{i}",
                base64.b64decode(text, validate=True))
        except Exception:
            out.append(f"b64_{i}_err 2")
    for i, text in enumerate(B64URL_CASES):
        # Strict urlsafe: translate then validate, but
        # '+'/'/' in the input are rejected outright.
        try:
            if "+" in text or "/" in text:
                raise ValueError
            decoded = base64.b64decode(
                text.translate(str.maketrans("-_", "+/")),
                validate=True)
            out += hex_lines(f"b64u_{i}", decoded)
        except Exception:
            out.append(f"b64u_{i}_err 2")
    return out
