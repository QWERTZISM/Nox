"""c2nix_pkg: runtime helpers, second half.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""


# --------------------------------------------------------------------------
# Runtime helpers emitted into the output (Nox source templates)
# --------------------------------------------------------------------------
# HELPERS[name] = (dependencies, externs, body) with {P} = prefix.

HELPERS_B = {
    "cstr_shown_len": (["strlen"], {}, """
function {P}cstr_shown_len(s: unsigned long long, width: long long, prec: long long): long long {
    if s == 0 {
        unsafe {
            s = string_addr("(null)");
        }
    }
    let n: long long = (long long){P}strlen(s);
    if prec >= 0 && n > prec {
        n = prec;
    }
    if width > n {
        n = width;
    }
    return n;
}
"""),
    "print_cstr": (["strlen"], {}, """
function {P}print_cstr(s: unsigned long long, width: long long, prec: long long, left: bool): long long {
    if s == 0 {
        unsafe {
            s = string_addr("(null)");
        }
    }
    let n: long long = (long long){P}strlen(s);
    if prec >= 0 && n > prec {
        n = prec;
    }
    let pad: long long = width - n;
    if pad < 0 {
        pad = 0;
    }
    let printed: long long = 0;
    if !left {
        let k: long long = 0;
        while k < pad {
            print(" ", end="");
            k = k + 1;
            printed = printed + 1;
        }
    }
    let i: long long = 0;
    while i < n {
        let code: int = 0;
        unsafe {
            let p: unsigned char* = int_to_ptr(s + (unsigned long long)i);
            code = (int)*p;
        }
        print(f"{code:c}", end="");
        i = i + 1;
        printed = printed + 1;
    }
    if left {
        let k: long long = 0;
        while k < pad {
            print(" ", end="");
            k = k + 1;
            printed = printed + 1;
        }
    }
    return printed;
}
"""),
    "print_cstr_err": (["strlen"], {}, """
function {P}print_cstr_err(s: unsigned long long, width: long long, prec: long long, left: bool): long long {
    if s == 0 {
        unsafe {
            s = string_addr("(null)");
        }
    }
    let n: long long = (long long){P}strlen(s);
    if prec >= 0 && n > prec {
        n = prec;
    }
    let pad: long long = width - n;
    if pad < 0 {
        pad = 0;
    }
    let printed: long long = 0;
    if !left {
        let k: long long = 0;
        while k < pad {
            print(" ", end="", file=stderr);
            k = k + 1;
            printed = printed + 1;
        }
    }
    let i: long long = 0;
    while i < n {
        let code: int = 0;
        unsafe {
            let p: unsigned char* = int_to_ptr(s + (unsigned long long)i);
            code = (int)*p;
        }
        print(f"{code:c}", end="", file=stderr);
        i = i + 1;
        printed = printed + 1;
    }
    if left {
        let k: long long = 0;
        while k < pad {
            print(" ", end="", file=stderr);
            k = k + 1;
            printed = printed + 1;
        }
    }
    return printed;
}
"""),
    "write_cstr": ([], {}, """
function {P}write_cstr(dst: unsigned long long, src: unsigned long long): long long {
    let i: unsigned long long = 0;
    let done: bool = false;
    while !done {
        unsafe {
            let sp: unsigned char* = int_to_ptr(src + i);
            let b: unsigned char = *sp;
            if b == 0 {
                done = true;
            } else {
                let dp: unsigned char* = int_to_ptr(dst + i);
                *dp = b;
                i = i + 1;
            }
        }
    }
    return (long long)i;
}
"""),
    "write_cstr_limit": ([], {}, """
function {P}write_cstr_limit(dst: unsigned long long, src: unsigned long long, limit: long long): long long {
    let i: long long = 0;
    let done: bool = false;
    while i < limit && !done {
        unsafe {
            let sp: unsigned char* = int_to_ptr(src + (unsigned long long)i);
            let b: unsigned char = *sp;
            if b == 0 {
                done = true;
            } else {
                let dp: unsigned char* = int_to_ptr(dst + (unsigned long long)i);
                *dp = b;
                i = i + 1;
            }
        }
    }
    return i;
}
"""),
    "write_cstr_prec": (["strlen"], {}, """
function {P}write_cstr_prec(dst: unsigned long long, src: unsigned long long, width: long long, prec: long long, left: bool): long long {
    if src == 0 {
        unsafe {
            src = string_addr("(null)");
        }
    }
    let n: long long = (long long){P}strlen(src);
    if prec >= 0 && n > prec {
        n = prec;
    }
    let pad: long long = width - n;
    if pad < 0 {
        pad = 0;
    }
    let pos: long long = 0;
    if !left {
        let k: long long = 0;
        while k < pad {
            unsafe {
                let dp: unsigned char* = int_to_ptr(dst + (unsigned long long)pos);
                *dp = 32;
            }
            pos = pos + 1;
            k = k + 1;
        }
    }
    let i: long long = 0;
    while i < n {
        unsafe {
            let sp: unsigned char* = int_to_ptr(src + (unsigned long long)i);
            let b: unsigned char = *sp;
            let dp: unsigned char* = int_to_ptr(dst + (unsigned long long)pos);
            *dp = b;
        }
        pos = pos + 1;
        i = i + 1;
    }
    if left {
        let k: long long = 0;
        while k < pad {
            unsafe {
                let dp: unsigned char* = int_to_ptr(dst + (unsigned long long)pos);
                *dp = 32;
            }
            pos = pos + 1;
            k = k + 1;
        }
    }
    return pos;
}
"""),
    "write_cstr_prec_limit": (["write_cstr_prec"], {}, """
function {P}write_cstr_prec_limit(dst: unsigned long long, src: unsigned long long, width: long long, prec: long long, left: bool, limit: long long): long long {
    // Write through a scratch computation: emit at most limit bytes
    // by writing the full field only when it fits, else byte-wise.
    let scratch: unsigned long long = {P}calloc(1, 4096);
    let full: long long = {P}write_cstr_prec(scratch, src, width, prec, left);
    let count: long long = full;
    if count > limit {
        count = limit;
    }
    let i: long long = 0;
    while i < count {
        unsafe {
            let sp: unsigned char* = int_to_ptr(scratch + (unsigned long long)i);
            let b: unsigned char = *sp;
            let dp: unsigned char* = int_to_ptr(dst + (unsigned long long)i);
            *dp = b;
        }
        i = i + 1;
    }
    return count;
}
"""),
    "emit_char": ([], {}, """
function {P}emit_char(dst: unsigned long long, pos: long long, limit: long long, code: int): long long {
    if dst == 0 {
        print(f"{code:c}", end="");
    } else {
        if limit < 0 || pos < limit {
            unsafe {
                let dp: unsigned char* = int_to_ptr(dst + (unsigned long long)pos);
                *dp = (unsigned char)(code & 255);
            }
        }
    }
    return pos + 1;
}
"""),
    "format_int": (["emit_char", "i64_to_u64"], {}, """
function {P}format_int(dst: unsigned long long, value: long long, is_unsigned: bool, base: long long, upper: bool, prec: long long, width: long long, left: bool, zero: bool, plus: bool, space: bool, alt: bool, limit: long long): long long {
    // Exact C integer conversion for precision / %#o / %p cases.
    let magnitude: unsigned long long = 0;
    let negative: bool = false;
    if is_unsigned {
        magnitude = {P}i64_to_u64(value);
    } else {
        if value < 0 {
            negative = true;
            magnitude = {P}i64_to_u64(wrapping_neg(value));
        } else {
            magnitude = (unsigned long long)value;
        }
    }
    let digits: char[32] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    let ndigits: long long = 0;
    if magnitude == 0 {
        if prec != 0 {
            digits[0] = 48;
            ndigits = 1;
        }
    } else {
        let m: unsigned long long = magnitude;
        while m > 0 {
            let d: long long = (long long)(m % (unsigned long long)base);
            if d < 10 {
                digits[ndigits] = (char)(48 + d);
            } else {
                if upper {
                    digits[ndigits] = (char)(55 + d);
                } else {
                    digits[ndigits] = (char)(87 + d);
                }
            }
            ndigits = ndigits + 1;
            m = m / (unsigned long long)base;
        }
    }
    let sign: int = 0;
    if negative {
        sign = 45;
    } else {
        if plus {
            sign = 43;
        } else {
            if space {
                sign = 32;
            }
        }
    }
    let prefix_len: long long = 0;
    if alt && base == 16 && magnitude != 0 {
        prefix_len = 2;
    }
    if alt && base == 8 {
        if prec <= ndigits && (ndigits == 0 || digits[ndigits - 1] != 48) {
            prefix_len = 1;
        }
    }
    let zeros: long long = 0;
    if prec > ndigits {
        zeros = prec - ndigits;
    }
    let sign_len: long long = 0;
    if sign != 0 {
        sign_len = 1;
    }
    let body: long long = sign_len + prefix_len + zeros + ndigits;
    let pad: long long = width - body;
    if pad < 0 {
        pad = 0;
    }
    let pos: long long = 0;
    if !left && !zero {
        let k: long long = 0;
        while k < pad {
            pos = {P}emit_char(dst, pos, limit, 32);
            k = k + 1;
        }
    }
    if sign != 0 {
        pos = {P}emit_char(dst, pos, limit, sign);
    }
    if prefix_len == 2 {
        pos = {P}emit_char(dst, pos, limit, 48);
        if upper {
            pos = {P}emit_char(dst, pos, limit, 88);
        } else {
            pos = {P}emit_char(dst, pos, limit, 120);
        }
    }
    if prefix_len == 1 {
        pos = {P}emit_char(dst, pos, limit, 48);
    }
    if !left && zero && prec < 0 {
        let k: long long = 0;
        while k < pad {
            pos = {P}emit_char(dst, pos, limit, 48);
            k = k + 1;
        }
    }
    let z: long long = 0;
    while z < zeros {
        pos = {P}emit_char(dst, pos, limit, 48);
        z = z + 1;
    }
    let i: long long = ndigits;
    while i > 0 {
        i = i - 1;
        pos = {P}emit_char(dst, pos, limit, (int)digits[i]);
    }
    if left {
        let k: long long = 0;
        while k < pad {
            pos = {P}emit_char(dst, pos, limit, 32);
            k = k + 1;
        }
    }
    return pos;
}
"""),

    "strtol": (["u64_to_i64"], {}, """
function {P}strtol(s: unsigned long long, endptr: unsigned long long, base: int): long long {
    let i: unsigned long long = 0;
    let c: int = 0;
    unsafe {
        let p: unsigned char* = int_to_ptr(s);
        c = (int)*p;
    }
    while c == 32 || c == 9 || c == 10 || c == 11 || c == 12 || c == 13 {
        i = i + 1;
        unsafe {
            let p: unsigned char* = int_to_ptr(s + i);
            c = (int)*p;
        }
    }
    let negative: bool = false;
    if c == 45 {
        negative = true;
        i = i + 1;
    } else {
        if c == 43 {
            i = i + 1;
        }
    }
    let radix: long long = (long long)base;
    unsafe {
        let p: unsigned char* = int_to_ptr(s + i);
        c = (int)*p;
    }
    if radix == 0 || radix == 16 {
        let c2: int = 0;
        unsafe {
            let p: unsigned char* = int_to_ptr(s + i + 1);
            c2 = (int)*p;
        }
        if c == 48 && (c2 == 120 || c2 == 88) {
            radix = 16;
            i = i + 2;
        } else {
            if radix == 0 {
                if c == 48 {
                    radix = 8;
                } else {
                    radix = 10;
                }
            }
        }
    }
    let limit: unsigned long long = 9223372036854775807;
    if negative {
        limit = 9223372036854775808;
    }
    let value: unsigned long long = 0;
    let any: bool = false;
    let overflow: bool = false;
    let scanning: bool = true;
    while scanning {
        unsafe {
            let p: unsigned char* = int_to_ptr(s + i);
            c = (int)*p;
        }
        let digit: long long = -1;
        if c >= 48 && c <= 57 {
            digit = (long long)(c - 48);
        } else {
            if c >= 97 && c <= 122 {
                digit = (long long)(c - 87);
            } else {
                if c >= 65 && c <= 90 {
                    digit = (long long)(c - 55);
                }
            }
        }
        if digit < 0 || digit >= radix {
            scanning = false;
        } else {
            any = true;
            if !overflow {
                if value > (limit - (unsigned long long)digit) / (unsigned long long)radix {
                    overflow = true;
                    value = limit;
                } else {
                    value = value * (unsigned long long)radix + (unsigned long long)digit;
                }
            }
            i = i + 1;
        }
    }
    if endptr != 0 {
        unsafe {
            let slot: unsigned long long* = int_to_ptr(endptr);
            if any {
                *slot = s + i;
            } else {
                *slot = s;
            }
        }
    }
    if !any {
        return 0;
    }
    if negative {
        return {P}u64_to_i64(wrapping_neg(value));
    }
    return (long long)value;
}
"""),
    "strtoul": (["strtol", "i64_to_u64"], {}, """
function {P}strtoul(s: unsigned long long, endptr: unsigned long long, base: int): unsigned long long {
    // Approximation via strtol for values that fit in long; the
    // full unsigned range above LONG_MAX clamps (documented).
    let v: long long = {P}strtol(s, endptr, base);
    return {P}i64_to_u64(v);
}
"""),
    "strtod": ([], {"atof": "extern function atof(s: unsigned long long): double;"}, """
function {P}strtod(s: unsigned long long, endptr: unsigned long long): double {
    let i: unsigned long long = 0;
    let c: int = 0;
    unsafe {
        let p: unsigned char* = int_to_ptr(s);
        c = (int)*p;
    }
    while c == 32 || c == 9 || c == 10 || c == 11 || c == 12 || c == 13 {
        i = i + 1;
        unsafe {
            let p: unsigned char* = int_to_ptr(s + i);
            c = (int)*p;
        }
    }
    if c == 45 || c == 43 {
        i = i + 1;
        unsafe {
            let p: unsigned char* = int_to_ptr(s + i);
            c = (int)*p;
        }
    }
    let any: bool = false;
    while c >= 48 && c <= 57 {
        any = true;
        i = i + 1;
        unsafe {
            let p: unsigned char* = int_to_ptr(s + i);
            c = (int)*p;
        }
    }
    if c == 46 {
        i = i + 1;
        unsafe {
            let p: unsigned char* = int_to_ptr(s + i);
            c = (int)*p;
        }
        while c >= 48 && c <= 57 {
            any = true;
            i = i + 1;
            unsafe {
                let p: unsigned char* = int_to_ptr(s + i);
                c = (int)*p;
            }
        }
    }
    if any && (c == 101 || c == 69) {
        let j: unsigned long long = i + 1;
        let c2: int = 0;
        unsafe {
            let p: unsigned char* = int_to_ptr(s + j);
            c2 = (int)*p;
        }
        if c2 == 45 || c2 == 43 {
            j = j + 1;
            unsafe {
                let p: unsigned char* = int_to_ptr(s + j);
                c2 = (int)*p;
            }
        }
        if c2 >= 48 && c2 <= 57 {
            i = j;
            c = c2;
            while c >= 48 && c <= 57 {
                i = i + 1;
                unsafe {
                    let p: unsigned char* = int_to_ptr(s + i);
                    c = (int)*p;
                }
            }
        }
    }
    if endptr != 0 {
        unsafe {
            let slot: unsigned long long* = int_to_ptr(endptr);
            if any {
                *slot = s + i;
            } else {
                *slot = s;
            }
        }
    }
    if !any {
        return 0.0;
    }
    let result: double = 0.0;
    unsafe {
        result = atof(s);
    }
    return result;
}
"""),
    "build_argv": (["calloc"], {}, """
function {P}build_argv(): unsigned long long {
    let count: int = argc();
    let argv: unsigned long long = {P}calloc(1, (unsigned long long)(count + 1) * 8);
    let i: int = 0;
    while i < count {
        unsafe {
            let slot: unsigned long long* = int_to_ptr(argv + (unsigned long long)i * 8);
            *slot = string_addr(arg(i));
        }
        i = i + 1;
    }
    return argv;
}
"""),
}
