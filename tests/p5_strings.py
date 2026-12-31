#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Xu-queue tranche B: prepared Two-Way search, Aho-Corasick,
linear-time regexp (Pike VM), BigInt/BigRat, decimal
completion, safe-string/HTML context escaping.

Differential against Python (str/re/int/Fraction/Decimal/
html/shlex) wherever the semantics are Python's; manual
expectations where they are RE2/POSIX/context-specific.
Adversarial cases assert linear behaviour by wall clock with
a generous bound (a backtracking/quadratic engine would not
finish at all). Standalone-runnable; not wired into make
test (Makefile is outside this tranche).
"""
import html as pyhtml
import os, random, re, shlex, shutil, subprocess, tempfile, time
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def env():
    e = dict(os.environ)
    local = Path.home() / "workspace/llvm-local/root/usr/lib/x86_64-linux-gnu"
    if local.exists() and "LD_LIBRARY_PATH" not in e:
        e["LD_LIBRARY_PATH"] = str(local)
    return e

def run_program(tmp, name, src, timeout=60):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2",
                        "--audit-heap", "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=180, cwd=ROOT, env=env())
    if r.returncode != 0:
        check(name, False, f"build: {(r.stdout+r.stderr)[:500]}")
        return None, 0.0
    start = time.monotonic()
    try:
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=timeout, env=env())
    except subprocess.TimeoutExpired:
        check(name, False, f"run timed out after {timeout}s")
        return None, timeout
    elapsed = time.monotonic() - start
    check(f"{name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:300]!r}")
    return q.stdout.splitlines(), elapsed

def expect_lines(tmp, name, src, expected, timeout=60):
    got, elapsed = run_program(tmp, name, src, timeout)
    if got is None:
        return elapsed
    check(f"{name} line-count", len(got) == len(expected),
          f"got {len(got)} want {len(expected)}")
    for i, (g, w) in enumerate(zip(got, expected)):
        check(f"{name}[{i}]", g == w, f"got {g!r} want {w!r}")
    return elapsed

def q(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') \
                  .replace("\n", "\\n").replace("\t", "\\t") \
                  .replace("\r", "\\r") + '"'

# ---------------------------------------------------------------- search
def search_program():
    rng = random.Random(20261225)
    cases = [("", ""), ("abc", ""), ("", "a"), ("aaaa", "aa"),
             ("ababab", "abab"), ("mississippi", "issi"),
             ("abcababcab", "abcab"), ("aaaaab", "aaab"),
             ("xyz", "xyz"), ("xyz", "xyzz")]
    for _ in range(90):
        text = "".join(rng.choice("aab") for _ in range(rng.randint(0, 40)))
        needle = "".join(rng.choice("aab") for _ in range(rng.randint(0, 8)))
        cases.append((text, needle))
    src = ['import "std/search.nx";',
           'function ps(s:String):void{print(s.to_string());}',
           'function show_pos(v:Vector<long long>):void{'
           'let out=String();'
           'for i in range(0,v.length()){'
           'if i>0 {out.append(",");} out.append_i64(v.at(i));}'
           'ps(move out);}',
           'function case_search(text:string,needle:string):void{'
           'let p=PreparedSearch.prepare_text(needle);'
           'print(p.find_in(String.from(text),0));'
           'show_pos(p.find_all_overlapping_in(String.from(text)));'
           'print(p.count_in(String.from(text)));'
           'let r=p.replace_in(String.from(text),String.from("X"));'
           'ps(move r);'
           'print(search_find_byte(String.from(text),97,0));}',
           'function show_matches(v:Vector<long long>):void{'
           'let out=String();'
           'for i in range(0,v.length()){'
           'if i>0 {out.append(",");} out.append_i64(v.at(i));}'
           'ps(move out);}']
    expected = []
    for text, needle in cases:
        src.append(f"case_search({q(text)},{q(needle)});")
        expected.append(str(text.find(needle)))
        if needle == "":
            positions = list(range(len(text) + 1))
        else:
            positions = [i for i in range(len(text) - len(needle) + 1)
                         if text[i:i+len(needle)] == needle]
        expected.append(",".join(map(str, positions)))
        expected.append(str(text.count(needle)))
        expected.append(text.replace(needle, "X"))
        expected.append(str(text.find("a")))
    # Aho-Corasick cases
    ac_cases = [
        (["he", "she", "his", "hers"], "ushers"),
        (["a", "aa", "aaa"], "aaaa"),
        (["abc", "bc", "c"], "abcbc"),
        (["ab", "ba"], "ababa"),
        (["xyz"], "abc"),
        (["aab", "aa", "b"], "aabaab"),
    ]
    for _ in range(25):
        pats = list({ "".join(rng.choice("ab")
                               for _ in range(rng.randint(1, 4)))
                      for _ in range(rng.randint(1, 5)) })
        text = "".join(rng.choice("ab") for _ in range(30))
        ac_cases.append((pats, text))
    for idx, (pats, text) in enumerate(ac_cases):
        src.append(f"let ac{idx}=AhoCorasick();")
        for j, pat in enumerate(pats):
            src.append(f"let add{idx}_{j}=ac{idx}.add_text({q(pat)});"
                       f"print(add{idx}_{j}.unwrap());")
        src.append(f"ac{idx}.build();")
        src.append(f"let found{idx}=ac{idx}.find_all(String.from({q(text)}));"
                   f"show_matches(found{idx}.take());")
        src.append(f"let reps{idx}=Vector<String>();")
        for j in range(len(pats)):
            src.append(f"reps{idx}.push(String.from({q('<'+str(j)+'>')}));")
        src.append(f"let replaced{idx}=ac{idx}.replace_all("
                   f"String.from({q(text)}),move reps{idx});"
                   f"ps(replaced{idx}.take());")
        matches = []
        for pid, pat in enumerate(pats):
            start = 0
            while True:
                at = text.find(pat, start)
                if at < 0: break
                matches.append((at, at + len(pat), pid))
                start = at + 1
        matches.sort(key=lambda m: (m[1], m[0]))
        for pid in range(len(pats)):
            expected.append(str(pid))
        expected.append(",".join(str(x) for m in matches for x in m))
        # leftmost-longest non-overlapping replacement
        ordered = sorted(matches, key=lambda m: (m[0], -m[1]))
        out, at = [], 0
        for s0, e0, pid in ordered:
            if s0 < at: continue
            out.append(text[at:s0]); out.append(f"<{pid}>"); at = e0
        out.append(text[at:])
        expected.append("".join(out))
    # Adversarial: Two-Way and Aho-Corasick stay linear.
    src.append(
        'let big=String(); big.append_repeat("a",200000);'
        'let needle=String(); needle.append_repeat("a",200);'
        'needle.append("b");'
        'let prepared=PreparedSearch.prepare(needle.clone());'
        'print(prepared.find_in(big.clone(),0));'
        'let ac_adv=AhoCorasick();'
        'let adv1=ac_adv.add(needle.clone()); print(adv1.unwrap());'
        'let adv2=ac_adv.add_text("aaab"); print(adv2.unwrap());'
        'ac_adv.build();'
        'let adv_count=ac_adv.count_matches(big.clone());'
        'print(adv_count.unwrap());')
    expected += ["-1", "0", "1", "0"]
    return "\n".join(src) + "\n", expected

# ---------------------------------------------------------------- regexp
def regex_program():
    cases = [
        ("a(b+)c", "xxabbbcyy", 0), ("(a|ab)(c|bcd)", "abcd", 0),
        ("a+?", "aaa", 0), ("a*?", "aaa", 0), ("a??", "a", 0),
        ("[a-c]+", "xyzabcab", 0), ("[^a-c]+", "abcXYZabc", 0),
        (r"\d+-\d+", "date 2026-12-25", 0),
        (r"(\w+)@(\w+)", "mail bob@host end", 0),
        ("^abc", "abc", 0), ("^abc", "xabc", 0),
        ("abc$", "xabc", 0), ("abc$", "abc\n", 0),
        (r"\Aabc", "abc", 0), (r"abc\z", "abc\n", 0),
        (r"\bword\b", "a word here", 0),
        (r"\Bord", "word", 0),
        ("a{2,3}", "aaaaa", 0), ("a{2,3}?", "aaaaa", 0),
        ("a{3}", "aaaaa", 0), ("a{2,}", "aaaaa", 0),
        ("(ab)+", "xababab", 0), ("(a*)*b", "aaab", 0),
        ("(a|)*b", "aab", 0), ("x|y|z", "ayb", 0),
        ("colou?r", "color", 0), ("colou?r", "colour", 0),
        (".", "\n", 0), (".", "\n", 16), ("a.c", "a\nc", 16),
        ("ABC", "xabcx", 2), ("[a-z]+", "123ABC", 2),
        ("^b", "a\nb", 8), ("a$", "a\nb", 8),
        (r"\s+", "a  \t b", 0), (r"\S+", "  abc ", 0),
        (r"[\d.]+", "x1.5y", 0), (r"[^\d]+", "123abc", 0),
        ("[]a]+", "]a]b", 0), ("[a-]+", "a-a-b", 0),
        (r"\x41+", "xAAy", 0), (r"a\.b", "a.b", 0),
        ("(a)(b)?", "a", 0), ("((a)(b))", "ab", 0),
        ("(?:ab)(c)", "abc", 0), ("", "abc", 0),
        ("a{0}", "aaa", 0), ("(a+)+$", "aaaaaaaaaab", 0),
        ("(a|aa)+$", "aaaaaaaaaab", 0),
        ("[[:alpha:]]+", "123abc", None),   # POSIX, manual
        ("[[:digit:]]+", "abc123", None),
        ("[[:space:]]+", "a  b", None),
    ]
    src = ['import "std/regex_linear.nx";',
           'function show(pattern:string,text:string,flags:long long):void{'
           'let compiled=linear_compile_flags(pattern,flags);'
           'if compiled.is_err() {print(compiled.unwrap_err()); return;}'
           'let regex=compiled.take();'
           'let found=regex.search(String.from(text));'
           'if found.is_none() {print("none"); return;}'
           'let m=found.take();'
           'let out=String(); out.append_i64(m.start);'
           'out.append(","); out.append_i64(m.end);'
           'out.append(","); let g0=m.group0(); out.append_owned(move g0);'
           'for i in range(1,regex.groups()+1){'
           'out.append("|"); let g=m.group(i);'
           'if g.is_some() {out.append_owned(g.take());}'
           'else {out.append("~");}}'
           'let esc=String();'
           'for i in range(0,out.length()){let b=out.byte_at(i);'
           'if b==10 {esc.append("\\\\n");}'
           'else {if b==9 {esc.append("\\\\t");}'
           'else {esc.append_byte(b);}}}'
           'print(esc.to_string());}',
           'function show_all(pattern:string,text:string):void{'
           'let compiled=linear_compile(pattern);'
           'let regex=compiled.take();'
           'let all=regex.findall(String.from(text));'
           'all.reverse();'
           'let out=String(); let first=true;'
           'while all.length()>0 {'
           'if !first {out.append("|");} first=false;'
           'out.append_owned(all.pop());}'
           'print(out.to_string());}']
    expected = []
    posix = {"[[:alpha:]]+": (3, 6, "abc"),
             "[[:digit:]]+": (3, 6, "123"),
             "[[:space:]]+": (1, 3, "  ")}
    for pattern, text, flags in cases:
        src.append(f"show({q(pattern)},{q(text)},{flags or 0});")
        if flags is None:
            s0, e0, g0 = posix[pattern]
            expected.append(f"{s0},{e0},{g0}")
            continue
        if pattern in ("(a*)*b", "(a|)*b"):
            # Pike VM empty-loop capture (RE2 semantics, see
            # std/regex_linear.nx header), not Python's.
            expected.append("0,4,aaab|aaa" if pattern == "(a*)*b"
                            else "0,3,aab|a")
            continue
        m = re.search(pattern.replace(r"\z", r"\Z"), text, flags)
        if m is None:
            expected.append("none")
        else:
            groups = "|".join(g if g is not None else "~"
                              for g in m.groups())
            line = f"{m.start()},{m.end()},{m.group(0)}"
            if m.groups():
                line += "|" + groups
            expected.append(line.replace("\n", "\\n")
                            .replace("\t", "\\t"))
    # findall / sub / split
    for pattern, text in [(r"\d+", "a1 b22 c333"),
                          (r"(\d+)-(\d+)", "1-2 3-4"),
                          ("a*", "baab")]:
        src.append(f"show_all({q(pattern)},{q(text)});")
        found = re.findall(pattern, text)
        flat = [f[0] if isinstance(f, tuple) else f for f in found]
        # our findall: group1 when exactly one group, else whole
        if pattern == r"(\d+)-(\d+)":
            flat = [m.group(0) for m in re.finditer(pattern, text)]
        expected.append("|".join(flat))
    src.append(
        'let sub_c=linear_compile("(\\\\d+)-(\\\\d+)");'
        'let sub_r=sub_c.take();'
        'let sub_out=sub_r.sub("$2/$1",String.from("2026-12"));'
        'print(sub_out.to_string());'
        'let split_parts=sub_r.split(String.from("a1-2b3-4c"));'
        'split_parts.reverse();'
        'let split_out=String(); let split_first=true;'
        'while split_parts.length()>0 {'
        'if !split_first {split_out.append("|");} split_first=false;'
        'split_out.append_owned(split_parts.pop());}'
        'print(split_out.to_string());')
    expected.append("12/2026")
    expected.append("|".join(re.split(r"(\d+)-(\d+)", "a1-2b3-4c")))
    # Compile errors: unsupported (2) vs syntax (1)
    errors = [(r"(a)\1", 2), ("a(?=b)", 2), ("a(?!b)", 2),
              ("(?<=a)b", 2), ("(?P<n>a)", 2), ("(?>a)", 2),
              ("a++", 2), ("(?i)a", 2), ("(a", 1), ("a**", 1),
              ("[a-", 1), ("*a", 1), (r"\y", 1), ("a{3,2}", 1)]
    for pattern, code in errors:
        src.append(f"show({q(pattern)},\"aa\",0);")
        expected.append(str(code))
    # Adversarial linear-time: catastrophic for backtracking.
    src.append(
        'let adv_c=linear_compile("^(a+)+$");'
        'let adv_r=adv_c.take();'
        'let adv_text=String(); adv_text.append_repeat("a",50000);'
        'adv_text.append("b");'
        'print(adv_r.is_match(adv_text.clone()));'
        'let adv2_c=linear_compile("^(a|aa)*$");'
        'let adv2_r=adv2_c.take();'
        'print(adv2_r.is_match(adv_text.clone()));'
        'let adv3_c=linear_compile("(x+x+)+y");'
        'let adv3_r=adv3_c.take();'
        'let adv3_text=String(); adv3_text.append_repeat("x",50000);'
        'print(adv3_r.is_match(adv3_text.clone()));')
    expected += ["false", "false", "false"]
    return "\n".join(src) + "\n", expected

# ---------------------------------------------------------------- bigmath
def bigmath_program():
    rng = random.Random(777)
    src = ['import "std/bigmath.nx";',
           'function big(text:string):BigInt{'
           'let r=BigInt.from_string(text); return r.take();}',
           'function pb(x:BigInt):void{let s=x.to_string();'
           'print(s.to_string());}',
           'function pr(x:BigRat):void{let s=x.to_string();'
           'print(s.to_string());}']
    expected = []
    pairs = [(0, 5), (-7, 3), (7, -3), (-7, -3),
             (10**40, 999999937), (-(10**35), 123456789)]
    for _ in range(30):
        a = rng.randint(-10**rng.randint(1, 45), 10**rng.randint(1, 45))
        b = rng.randint(-10**rng.randint(1, 20), 10**rng.randint(1, 20)) or 7
        pairs.append((a, b))
    for idx, (a, b) in enumerate(pairs):
        src.append(
            f'let a{idx}=big({q(str(a))});let b{idx}=big({q(str(b))});'
            f'pb(a{idx}.add(b{idx}.clone()));'
            f'pb(a{idx}.sub(b{idx}.clone()));'
            f'pb(a{idx}.mul(b{idx}.clone()));'
            f'let dm{idx}=bigint_divmod_floor(a{idx}.clone(),b{idx}.clone());'
            f'let pair{idx}=dm{idx}.take();'
            f'pb(pair{idx}.quotient());pb(pair{idx}.remainder());'
            f'let dt{idx}=bigint_divmod_trunc(a{idx}.clone(),b{idx}.clone());'
            f'let tpair{idx}=dt{idx}.take();'
            f'pb(tpair{idx}.quotient());pb(tpair{idx}.remainder());'
            f'pb(a{idx}.gcd(b{idx}.clone()));'
            f'print(a{idx}.compare(b{idx}.clone()));'
            f'print(a{idx}.bit_length());')
        import math
        qf, rf = divmod(a, b)
        qt = abs(a) // abs(b)
        if (a < 0) != (b < 0): qt = -qt
        rt = a - qt * b
        expected += [str(a + b), str(a - b), str(a * b),
                     str(qf), str(rf), str(qt), str(rt),
                     str(math.gcd(a, b)),
                     str((a > b) - (a < b)), str(abs(a).bit_length())]
    # pow / powmod / modinv / shifts / bases / factorial / prime
    src.append(
        'let p1=big("123456789");let p1r=p1.pow(17);pb(p1r.take());'
        'let p2=big("-3");let p2r=p2.pow(33);pb(p2r.take());'
        'let pm=big("12345");let pmr=pm.powmod(big("6789"),big("1000000007"));'
        'pb(pmr.take());'
        'let pm2=big("7");let pm2r=pm2.powmod(big("560"),big("561"));'
        'pb(pm2r.take());'
        'let inv=big("17");let invr=inv.modinv(big("3120"));pb(invr.take());'
        'let inv2=big("6");let inv2r=inv2.modinv(big("9"));'
        'print(inv2r.unwrap_err());'
        'let sh=big("-7");let shr_r=sh.shr(1);pb(shr_r.take());'
        'let sh2=big("1");let shl_r=sh2.shl(100);pb(shl_r.take());'
        'let hx=big("3735928559");let hxr=hx.to_string_base(16);'
        'let hxs=hxr.take();print(hxs.to_string());'
        'let parsed=BigInt.from_string_base("0xdead_BEEF",16);'
        'pb(parsed.take());'
        'let fact=bigint_factorial(50);pb(fact.take());'
        'let prime1=big("2305843009213693951");'
        'print(prime1.is_probable_prime(13));'
        'let prime2=big("561");print(prime2.is_probable_prime(13));'
        'let prime3=big("3825123056546413051");'
        'print(prime3.is_probable_prime(13));'
        'let bad=BigInt.from_string("12x3");print(bad.unwrap_err());'
        'let under=BigInt.from_string("1_000_000");pb(under.take());')
    import math
    expected += [str(123456789**17), str((-3)**33),
                 str(pow(12345, 6789, 1000000007)),
                 str(pow(7, 560, 561)),
                 str(pow(17, -1, 3120)), "1", "-4", str(1 << 100),
                 "deadbeef", "3735928559", str(math.factorial(50)),
                 "true", "false", "false", "1", "1000000"]
    # BigRat
    rat_cases = [("355/113", "22/7"), ("-1/3", "5/6"),
                 ("123456789/987654321", "355/113"), ("0", "5/7")]
    for idx, (x, y) in enumerate(rat_cases):
        src.append(
            f'let rx{idx}=BigRat.from_string({q(x)});let vx{idx}=rx{idx}.take();'
            f'let ry{idx}=BigRat.from_string({q(y)});let vy{idx}=ry{idx}.take();'
            f'pr(vx{idx}.add(vy{idx}.clone()));'
            f'pr(vx{idx}.sub(vy{idx}.clone()));'
            f'pr(vx{idx}.mul(vy{idx}.clone()));'
            f'let dv{idx}=vx{idx}.div(vy{idx}.clone());pr(dv{idx}.take());'
            f'print(vx{idx}.compare(vy{idx}.clone()));'
            f'pb(vx{idx}.floor());pb(vx{idx}.ceil());'
            f'pb(vx{idx}.round_half_even());')
        fx, fy = Fraction(x), Fraction(y)
        expected += [str(fx + fy), str(fx - fy), str(fx * fy),
                     str(fx / fy), str((fx > fy) - (fx < fy)),
                     str(math.floor(fx)), str(math.ceil(fx)),
                     str(round(fx))]
    src.append(
        'let pi_r=BigRat.from_string("355/113");let pi_v=pi_r.take();'
        'let lim=pi_v.limit_denominator(big("100"));pr(lim.take());'
        'let lim2=pi_v.limit_denominator(big("10"));pr(lim2.take());'
        'let dec_r=BigRat.from_string("1.25e-3");pr(dec_r.take());'
        'let pow_r=BigRat.from_string("2/3");let pow_v=pow_r.take();'
        'let powed=pow_v.pow(-3);pr(powed.take());'
        'let half_r=BigRat.from_string("5/2");let half_v=half_r.take();'
        'pb(half_v.round_half_even());'
        'let half2_r=BigRat.from_string("7/2");let half2_v=half2_r.take();'
        'pb(half2_v.round_half_even());')
    expected += [str(Fraction(355, 113).limit_denominator(100)),
                 str(Fraction(355, 113).limit_denominator(10)),
                 str(Fraction("1.25e-3")), str(Fraction(2, 3) ** -3),
                 str(round(Fraction(5, 2))), str(round(Fraction(7, 2)))]
    return "\n".join(src) + "\n", expected

# ---------------------------------------------------------------- decimal/html
def decimal_html_program():
    src = ['import "std/nx/decimal.nx";',
           'import "std/nx/html.nx";',
           'function dec(text:string):PyDecimal{'
           'let r=decimal_from_string(text); return r.take();}',
           'function show(r:Result<PyDecimal,int>):void{'
           'if r.is_err() {print(r.unwrap_err()); return;}'
           'let v=r.take(); let s=decimal_to_string(move v);'
           'print(s.to_string());}',
           'function ps(s:String):void{print(s.to_string());}',
           'let ctx10=PyDecimalContext(10,"ROUND_HALF_EVEN");',
           'let ctx28=PyDecimalContext(28,"ROUND_HALF_EVEN");']
    expected = []
    bin_cases = [
        ("decimal_remainder_ctx", "-10", "3", lambda a, b: a % b),
        ("decimal_remainder_ctx", "5", "2.0", lambda a, b: a % b),
        ("decimal_remainder_near_ctx", "6", "4",
         lambda a, b: a.remainder_near(b)),
        ("decimal_remainder_near_ctx", "10", "4",
         lambda a, b: a.remainder_near(b)),
        ("decimal_remainder_near_ctx", "-10", "3",
         lambda a, b: a.remainder_near(b)),
    ]
    for fn, x, y, py in bin_cases:
        src.append(f'show({fn}(dec({q(x)}),dec({q(y)}),ctx10));')
        with localcontext() as c:
            c.prec = 10
            expected.append(str(py(Decimal(x), Decimal(y))))
    src.append('show(decimal_fma_ctx(dec("0.1"),dec("0.1"),dec("0.01"),ctx10));')
    src.append('show(decimal_fma_ctx(dec("1.5"),dec("2.5"),dec("-3.75"),ctx10));')
    with localcontext() as c:
        c.prec = 10
        expected.append(str(Decimal("0.1").fma(Decimal("0.1"), Decimal("0.01"))))
        expected.append(str(Decimal("1.5").fma(Decimal("2.5"), Decimal("-3.75"))))
    for x in ["2", "2.25", "4.00", "0.25", "100", "123456789",
              "0.00", "1E+4", "3"]:
        src.append(f'show(decimal_sqrt_ctx(dec({q(x)}),ctx10));')
        with localcontext() as c:
            c.prec = 10
            expected.append(str(Decimal(x).sqrt()))
    src.append('show(decimal_sqrt_ctx(dec("2"),ctx28));')
    with localcontext() as c:
        c.prec = 28
        expected.append(str(Decimal(2).sqrt()))
    for x, e in [("1.5", 3), ("2", -2), ("-2", 3), ("10", 2),
                 ("3", -1), ("0", 0), ("0", -1)]:
        src.append(f'show(decimal_pow_int_ctx(dec({q(x)}),{e},ctx10));')
        with localcontext() as c:
            c.prec = 10
            if Decimal(x) == 0 and e < 0:
                expected.append("3")  # Infinity unrepresentable
            else:
                try:
                    expected.append(str(Decimal(x) ** e))
                except Exception:
                    expected.append("1" if e == 0 else "3")
    for rot_idx, (fn, x, places, py) in enumerate([
            ("decimal_rotate_ctx", "12345", 2, lambda a: a.rotate(2)),
            ("decimal_rotate_ctx", "12345", -2, lambda a: a.rotate(-2)),
            ("decimal_shift_ctx", "12345", 2, lambda a: a.shift(2)),
            ("decimal_shift_ctx", "12345", -2, lambda a: a.shift(-2)),
            ("decimal_shift_ctx", "1.23", 1, lambda a: a.shift(1))]):
        src.append(f'let rotated{rot_idx}={fn}(dec({q(x)}),{places},ctx10);'
                   f'let rv{rot_idx}=decimal_to_string(move rotated{rot_idx});ps(move rv{rot_idx});')
        with localcontext() as c:
            c.prec = 10
            expected.append(str(py(Decimal(x))))
    for fn, x, y, py in [
            ("decimal_logical_and_ctx", "101", "110",
             lambda a, b: a.logical_and(b)),
            ("decimal_logical_or_ctx", "101", "110",
             lambda a, b: a.logical_or(b)),
            ("decimal_logical_xor_ctx", "101", "110",
             lambda a, b: a.logical_xor(b))]:
        src.append(f'show({fn}(dec({q(x)}),dec({q(y)}),ctx10));')
        with localcontext() as c:
            c.prec = 10
            expected.append(str(py(Decimal(x), Decimal(y))))
    src.append('show(decimal_logical_invert_ctx(dec("101"),ctx10));')
    with localcontext() as c:
        c.prec = 10
        expected.append(str(Decimal("101").logical_invert()))
    for fn, x, py in [
            ("decimal_next_plus_ctx", "1.0", lambda a: a.next_plus()),
            ("decimal_next_plus_ctx", "-1.0", lambda a: a.next_plus()),
            ("decimal_next_plus_ctx", "0", lambda a: a.next_plus()),
            ("decimal_next_plus_ctx", "9.99", lambda a: a.next_plus()),
            ("decimal_next_minus_ctx", "1.0", lambda a: a.next_minus()),
            ("decimal_next_minus_ctx", "0", lambda a: a.next_minus())]:
        src.append(f'show({fn}(dec({q(x)}),ctx10));')
        with localcontext() as c:
            c.prec = 10
            expected.append(str(py(Decimal(x))))
    src.append('show(decimal_next_toward_ctx(dec("5"),dec("6"),ctx10));')
    src.append('show(decimal_next_toward_ctx(dec("5"),dec("5"),ctx10));')
    with localcontext() as c:
        c.prec = 10
        expected.append(str(Decimal(5).next_toward(Decimal(6))))
        expected.append(str(Decimal(5).next_toward(Decimal(5))))
    for x, y in [("1.0", "1.00"), ("-0", "0"), ("-1.0", "-1.00"),
                 ("2", "10")]:
        src.append(f'print(decimal_compare_total(dec({q(x)}),dec({q(y)})));')
        expected.append(str(Decimal(x).compare_total(Decimal(y))))
    src.append('show(decimal_to_integral_exact(dec("2.5"),"ROUND_HALF_EVEN"));')
    src.append('show(decimal_to_integral_exact(dec("-2.5"),"ROUND_FLOOR"));')
    expected.append(str(Decimal("2.5").to_integral_exact()))
    from decimal import ROUND_FLOOR
    expected.append(str(Decimal("-2.5").to_integral_exact(
        rounding=ROUND_FLOOR)))
    # HTML / safe-string contexts
    src.append('ps(html_escape_attr_owned(String.from("a\\"b\'c&d<e>")));')
    expected.append(pyhtml.escape("a\"b'c&d<e>", quote=True))
    src.append('ps(html_escape_attr_owned(String.from("a`b")));')
    expected.append("a&#x60;b")
    src.append('ps(html_escape_attr_unquoted(String.from("a b=c\\"d")));')
    expected.append("a&#32;b&#61;c&#34;d")
    src.append('ps(js_escape_string(String.from("</script>\\"x\\"\\n")));')
    expected.append('\\u003C/script\\u003E\\"x\\"\\n')
    src.append('ps(css_escape_ident(String.from("1a b")));')
    expected.append("\\31 a\\ b")
    src.append('ps(css_escape_ident(String.from("-")));')
    expected.append("\\-")
    src.append('ps(shell_quote(String.from("a\'b c")));')
    # POSIX-valid '\'' idiom; shlex.quote uses '"'"' instead.
    expected.append("'a'\\''b c'")
    src.append(
        'let page=SafeHtml.escape_text(String.from("<b>&"));'
        'page.append_safe(SafeHtml.from_trusted(String.from("<br>")));'
        'page.append_text(String.from("<i>"));'
        'ps(page.as_string());')
    expected.append("&lt;b&gt;&amp;<br>&lt;i&gt;")
    return "\n".join(src) + "\n", expected

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        src, expected = search_program()
        elapsed = expect_lines(tmp, "search+aho", src, expected,
                               timeout=30)
        check("search adversarial linear", elapsed < 10,
              f"{elapsed:.2f}s")
        src, expected = regex_program()
        elapsed = expect_lines(tmp, "regex-linear", src, expected,
                               timeout=30)
        check("regex adversarial linear", elapsed < 10,
              f"{elapsed:.2f}s")
        src, expected = bigmath_program()
        expect_lines(tmp, "bigmath", src, expected, timeout=60)
        src, expected = decimal_html_program()
        expect_lines(tmp, "decimal+html", src, expected, timeout=60)
    print(f"{checks - len(failures)}/{checks} p5-strings checks passed")
    for f in failures[:40]:
        print("FAIL", f)
    if failures:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
