"""c2nix_pkg: runtime helpers, first half.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""


# --------------------------------------------------------------------------
# Runtime helpers emitted into the output (Nox source templates)
# --------------------------------------------------------------------------
# HELPERS[name] = (dependencies, externs, body) with {P} = prefix.

HELPERS_A = {
    "i64_to_u64": ([], {}, """
function {P}i64_to_u64(x: long long): unsigned long long {
    if x >= 0 {
        return (unsigned long long)x;
    }
    return wrapping_add((unsigned long long)(x - (-9223372036854775807 - 1)), 9223372036854775808);
}
"""),
    "u64_to_i64": ([], {}, """
function {P}u64_to_i64(x: unsigned long long): long long {
    if x <= 9223372036854775807 {
        return (long long)x;
    }
    return wrapping_add((long long)(x - 9223372036854775808), -9223372036854775807 - 1);
}
"""),
    "u64_to_i32": (["u64_to_i64"], {}, """
function {P}u64_to_i32(x: unsigned long long): int {
    let v: unsigned long long = x & 4294967295;
    if v <= 2147483647 {
        return (int)v;
    }
    return (int)((long long)v - 4294967296);
}
"""),
    "u64_to_i16": ([], {}, """
function {P}u64_to_i16(x: unsigned long long): short {
    let v: unsigned long long = x & 65535;
    if v <= 32767 {
        return (short)v;
    }
    return (short)((long long)v - 65536);
}
"""),
    "u64_to_i8": ([], {}, """
function {P}u64_to_i8(x: unsigned long long): char {
    let v: unsigned long long = x & 255;
    if v <= 127 {
        return (char)v;
    }
    return (char)((long long)v - 256);
}
"""),
    "malloc": ([], {"malloc": "extern function malloc(n: size_t): "
                               "unsigned long long;"}, """
function {P}malloc(n: unsigned long long): unsigned long long {
    // Size header so realloc knows the old size; free is a no-op.
    let raw: unsigned long long = 0;
    unsafe {
        raw = malloc((size_t)(n + 16));
    }
    if raw == 0 {
        return 0;
    }
    unsafe {
        let hp: unsigned long long* = int_to_ptr(raw);
        *hp = n;
    }
    return raw + 16;
}
"""),
    "calloc": (["malloc"], {}, """
function {P}calloc(count: unsigned long long, size: unsigned long long): unsigned long long {
    if size != 0 && count > 18446744073709551615 / size {
        return 0;
    }
    let total: unsigned long long = wrapping_mul(count, size);
    let p: unsigned long long = {P}malloc(total);
    if p == 0 {
        return 0;
    }
    let i: unsigned long long = 0;
    while i < total {
        unsafe {
            let bp: unsigned char* = int_to_ptr(p + i);
            *bp = 0;
        }
        i = i + 1;
    }
    return p;
}
"""),
    "realloc": (["malloc", "memcpy"], {}, """
function {P}realloc(p: unsigned long long, n: unsigned long long): unsigned long long {
    if p == 0 {
        return {P}malloc(n);
    }
    if n == 0 {
        return 0;
    }
    let old_size: unsigned long long = 0;
    unsafe {
        let hp: unsigned long long* = int_to_ptr(p - 16);
        old_size = *hp;
    }
    let fresh: unsigned long long = {P}malloc(n);
    if fresh == 0 {
        return 0;
    }
    let copy: unsigned long long = old_size;
    if n < copy {
        copy = n;
    }
    let copied: unsigned long long = {P}memcpy(fresh, p, copy);
    return fresh;
}
"""),
    "free": ([], {}, """
function {P}free(p: unsigned long long): void {
    // Documented leak: the Nox frontend reserves the free extern
    // name, so c2nix cannot bind libc free.  Memory is never reused.
    let ignored: unsigned long long = p;
}
"""),
    "memcpy": ([], {}, """
function {P}memcpy(dst: unsigned long long, src: unsigned long long, n: unsigned long long): unsigned long long {
    let i: unsigned long long = 0;
    while i < n {
        unsafe {
            let sp: unsigned char* = int_to_ptr(src + i);
            let b: unsigned char = *sp;
            let dp: unsigned char* = int_to_ptr(dst + i);
            *dp = b;
        }
        i = i + 1;
    }
    return dst;
}
"""),
    "memmove": ([], {}, """
function {P}memmove(dst: unsigned long long, src: unsigned long long, n: unsigned long long): unsigned long long {
    if dst < src {
        let i: unsigned long long = 0;
        while i < n {
            unsafe {
                let sp: unsigned char* = int_to_ptr(src + i);
                let b: unsigned char = *sp;
                let dp: unsigned char* = int_to_ptr(dst + i);
                *dp = b;
            }
            i = i + 1;
        }
    } else {
        let i: unsigned long long = n;
        while i > 0 {
            i = i - 1;
            unsafe {
                let sp: unsigned char* = int_to_ptr(src + i);
                let b: unsigned char = *sp;
                let dp: unsigned char* = int_to_ptr(dst + i);
                *dp = b;
            }
        }
    }
    return dst;
}
"""),
    "memset": ([], {}, """
function {P}memset(dst: unsigned long long, value: int, n: unsigned long long): unsigned long long {
    let b: unsigned char = (unsigned char)(value & 255);
    let i: unsigned long long = 0;
    while i < n {
        unsafe {
            let dp: unsigned char* = int_to_ptr(dst + i);
            *dp = b;
        }
        i = i + 1;
    }
    return dst;
}
"""),
    "memcmp": ([], {}, """
function {P}memcmp(a: unsigned long long, b: unsigned long long, n: unsigned long long): int {
    let i: unsigned long long = 0;
    while i < n {
        let av: int = 0;
        let bv: int = 0;
        unsafe {
            let ap: unsigned char* = int_to_ptr(a + i);
            av = (int)*ap;
            let bp: unsigned char* = int_to_ptr(b + i);
            bv = (int)*bp;
        }
        if av != bv {
            return av - bv;
        }
        i = i + 1;
    }
    return 0;
}
"""),
    "memchr": ([], {}, """
function {P}memchr(s: unsigned long long, value: int, n: unsigned long long): unsigned long long {
    let want: int = value & 255;
    let i: unsigned long long = 0;
    while i < n {
        let av: int = 0;
        unsafe {
            let ap: unsigned char* = int_to_ptr(s + i);
            av = (int)*ap;
        }
        if av == want {
            return s + i;
        }
        i = i + 1;
    }
    return 0;
}
"""),
    "strlen": ([], {}, """
function {P}strlen(s: unsigned long long): unsigned long long {
    let i: unsigned long long = 0;
    let done: bool = false;
    while !done {
        unsafe {
            let p: unsigned char* = int_to_ptr(s + i);
            if *p == 0 {
                done = true;
            } else {
                i = i + 1;
            }
        }
    }
    return i;
}
"""),
    "strcmp": ([], {}, """
function {P}strcmp(a: unsigned long long, b: unsigned long long): int {
    let i: unsigned long long = 0;
    let result: int = 0;
    let done: bool = false;
    while !done {
        let av: int = 0;
        let bv: int = 0;
        unsafe {
            let ap: unsigned char* = int_to_ptr(a + i);
            av = (int)*ap;
            let bp: unsigned char* = int_to_ptr(b + i);
            bv = (int)*bp;
        }
        if av != bv {
            result = av - bv;
            done = true;
        } else {
            if av == 0 {
                done = true;
            } else {
                i = i + 1;
            }
        }
    }
    return result;
}
"""),
    "strncmp": ([], {}, """
function {P}strncmp(a: unsigned long long, b: unsigned long long, n: unsigned long long): int {
    let i: unsigned long long = 0;
    while i < n {
        let av: int = 0;
        let bv: int = 0;
        unsafe {
            let ap: unsigned char* = int_to_ptr(a + i);
            av = (int)*ap;
            let bp: unsigned char* = int_to_ptr(b + i);
            bv = (int)*bp;
        }
        if av != bv {
            return av - bv;
        }
        if av == 0 {
            return 0;
        }
        i = i + 1;
    }
    return 0;
}
"""),
    "strcpy": ([], {}, """
function {P}strcpy(dst: unsigned long long, src: unsigned long long): unsigned long long {
    let i: unsigned long long = 0;
    let done: bool = false;
    while !done {
        unsafe {
            let sp: unsigned char* = int_to_ptr(src + i);
            let b: unsigned char = *sp;
            let dp: unsigned char* = int_to_ptr(dst + i);
            *dp = b;
            if b == 0 {
                done = true;
            } else {
                i = i + 1;
            }
        }
    }
    return dst;
}
"""),
    "strncpy": ([], {}, """
function {P}strncpy(dst: unsigned long long, src: unsigned long long, n: unsigned long long): unsigned long long {
    let i: unsigned long long = 0;
    let ended: bool = false;
    while i < n {
        let b: unsigned char = 0;
        if !ended {
            unsafe {
                let sp: unsigned char* = int_to_ptr(src + i);
                b = *sp;
            }
            if b == 0 {
                ended = true;
            }
        }
        unsafe {
            let dp: unsigned char* = int_to_ptr(dst + i);
            *dp = b;
        }
        i = i + 1;
    }
    return dst;
}
"""),
    "strcat": (["strlen", "strcpy"], {}, """
function {P}strcat(dst: unsigned long long, src: unsigned long long): unsigned long long {
    let end: unsigned long long = {P}strlen(dst);
    let copied: unsigned long long = {P}strcpy(dst + end, src);
    return dst;
}
"""),
    "strncat": (["strlen"], {}, """
function {P}strncat(dst: unsigned long long, src: unsigned long long, n: unsigned long long): unsigned long long {
    let end: unsigned long long = {P}strlen(dst);
    let i: unsigned long long = 0;
    let done: bool = false;
    while i < n && !done {
        unsafe {
            let sp: unsigned char* = int_to_ptr(src + i);
            let b: unsigned char = *sp;
            if b == 0 {
                done = true;
            } else {
                let dp: unsigned char* = int_to_ptr(dst + end + i);
                *dp = b;
                i = i + 1;
            }
        }
    }
    unsafe {
        let dp: unsigned char* = int_to_ptr(dst + end + i);
        *dp = 0;
    }
    return dst;
}
"""),
    "strdup": (["strlen", "malloc", "memcpy"], {}, """
function {P}strdup(s: unsigned long long): unsigned long long {
    let n: unsigned long long = {P}strlen(s) + 1;
    let p: unsigned long long = {P}malloc(n);
    if p == 0 {
        return 0;
    }
    let copied: unsigned long long = {P}memcpy(p, s, n);
    return p;
}
"""),
    "strchr": ([], {}, """
function {P}strchr(s: unsigned long long, value: int): unsigned long long {
    let want: int = value & 255;
    let i: unsigned long long = 0;
    let result: unsigned long long = 0;
    let done: bool = false;
    while !done {
        let av: int = 0;
        unsafe {
            let ap: unsigned char* = int_to_ptr(s + i);
            av = (int)*ap;
        }
        if av == want {
            result = s + i;
            done = true;
        } else {
            if av == 0 {
                done = true;
            } else {
                i = i + 1;
            }
        }
    }
    return result;
}
"""),
    "strrchr": ([], {}, """
function {P}strrchr(s: unsigned long long, value: int): unsigned long long {
    let want: int = value & 255;
    let i: unsigned long long = 0;
    let result: unsigned long long = 0;
    let done: bool = false;
    while !done {
        let av: int = 0;
        unsafe {
            let ap: unsigned char* = int_to_ptr(s + i);
            av = (int)*ap;
        }
        if av == want {
            result = s + i;
        }
        if av == 0 {
            done = true;
        } else {
            i = i + 1;
        }
    }
    return result;
}
"""),
    "strstr": (["strlen", "strncmp"], {}, """
function {P}strstr(haystack: unsigned long long, needle: unsigned long long): unsigned long long {
    let nlen: unsigned long long = {P}strlen(needle);
    if nlen == 0 {
        return haystack;
    }
    let hlen: unsigned long long = {P}strlen(haystack);
    let i: unsigned long long = 0;
    while i + nlen <= hlen {
        if {P}strncmp(haystack + i, needle, nlen) == 0 {
            return haystack + i;
        }
        i = i + 1;
    }
    return 0;
}
"""),
    "strtok_core": ([], {}, """
function {P}strtok_byte(addr: unsigned long long): int {
    unsafe {
        let p: unsigned char* = int_to_ptr(addr);
        return (int)*p;
    }
}
function {P}strtok_is_delim(c: int, delim: unsigned long long): bool {
    let i: unsigned long long = 0;
    let done: bool = false;
    let found: bool = false;
    while !done {
        let d: int = {P}strtok_byte(delim + i);
        if d == 0 {
            done = true;
        } else {
            if d == c {
                found = true;
                done = true;
            } else {
                i = i + 1;
            }
        }
    }
    return found;
}
function {P}strtok_core(s: unsigned long long, delim: unsigned long long, cell: unsigned long long): unsigned long long {
    // cell holds the saved scan position between calls; a NULL s
    // continues from it, a non-NULL s starts a new scan.  The
    // buffer is modified in place: the delimiter ending a token
    // is overwritten with a NUL byte.
    let p: unsigned long long = s;
    if p == 0 {
        unsafe {
            let sp: unsigned long long* = int_to_ptr(cell);
            p = *sp;
        }
    }
    if p == 0 {
        return 0;
    }
    let skipping: bool = true;
    while skipping {
        let c: int = {P}strtok_byte(p);
        if c == 0 {
            skipping = false;
        } else {
            if {P}strtok_is_delim(c, delim) {
                p = p + 1;
            } else {
                skipping = false;
            }
        }
    }
    if {P}strtok_byte(p) == 0 {
        unsafe {
            let sp: unsigned long long* = int_to_ptr(cell);
            *sp = 0;
        }
        return 0;
    }
    let start: unsigned long long = p;
    let scanning: bool = true;
    while scanning {
        let c: int = {P}strtok_byte(p);
        if c == 0 {
            scanning = false;
        } else {
            if {P}strtok_is_delim(c, delim) {
                scanning = false;
            } else {
                p = p + 1;
            }
        }
    }
    if {P}strtok_byte(p) == 0 {
        unsafe {
            let sp: unsigned long long* = int_to_ptr(cell);
            *sp = 0;
        }
    } else {
        unsafe {
            let bp: unsigned char* = int_to_ptr(p);
            *bp = 0;
            let sp: unsigned long long* = int_to_ptr(cell);
            *sp = p + 1;
        }
    }
    return start;
}
"""),
    "strtok": (["strtok_core"], {}, """
static let {P}strtok_state: unsigned long long = 0;
function {P}strtok(s: unsigned long long, delim: unsigned long long): unsigned long long {
    let cell: unsigned long long = 0;
    unsafe {
        let sp: unsigned long long* = &{P}strtok_state;
        cell = ptr_to_int(sp);
    }
    return {P}strtok_core(s, delim, cell);
}
"""),
    "strtok_r": (["strtok_core"], {}, """
function {P}strtok_r(s: unsigned long long, delim: unsigned long long, saveptr: unsigned long long): unsigned long long {
    return {P}strtok_core(s, delim, saveptr);
}
"""),
}
