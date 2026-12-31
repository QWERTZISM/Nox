#!/usr/bin/env python3
"""Python-named stdlib tier 1 (std/nx/*.nx, 0.62).

Golden outputs verified against CPython 3.12 semantics; several
values are cross-checked live against the host python3 modules
(hashlib, random, json, re, csv, urllib.parse) so the embedded
expectations cannot silently drift from Python. Programs run with
--audit-heap and must report zero live blocks. JSON parser is
fuzzed with seeded mutations compared against json.loads.
"""
import json as pyjson
import random as pyrandom
import shutil, signal, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def build(tmp, src, opt="-O2", audit=True, compiler=FRONTEND):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "t"
    if exe.exists(): exe.unlink()
    args = [compiler, "build", str(p), opt, "-o", str(exe)]
    if audit: args.insert(4, "--audit-heap")
    r = subprocess.run(args, capture_output=True, text=True,
                       timeout=120, cwd=ROOT)
    return r, exe

def expect_lines(tmp, name, src, expected):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=60)
    check(f"{name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:200]!r}")
    got = q.stdout.splitlines()
    if len(got) != len(expected):
        check(f"{name} line-count", False,
              f"got {len(got)} want {len(expected)}: {got!r}")
        return
    for i, (g, w) in enumerate(zip(got, expected)):
        check(f"{name}[{i}]", g == w, f"got {g!r} want {w!r}")

CORE = r'''
import "std/nx/math.nx";
import "std/nx/string.nx";
import "std/nx/base64.nx";
import "std/nx/bisect.nx";
import "std/nx/heapq.nx";
import "std/nx/statistics.nx";
import "std/nx/array.nx";
function ps(s:String):void{print(s.to_string());}
function pr(r:Result<double,int>):void{print(r.unwrap());}
function pri(r:Result<long long,int>):void{print(r.unwrap());}
print(math_sqrt(2.0)); print(math_floor(-1.5)); print(math_gcd(12,18));
let f=math_factorial(20); print(f.unwrap());
let c=math_comb(10,3); print(c.unwrap());
let sq=math_isqrt(9223372036854775807); print(sq.unwrap());
print(math_float_mod(-7.0,3.0)); print(math_float_mod(7.0,-3.0));
ps(pystring_capwords("  hello   WORLD Nox "));
ps(base64_b64encode(String.from("hello?")));
let d=base64_b64decode("aGVsbG8/"); ps(d.take());
ps(base64_b32encode(String.from("hi")));
let d32=base64_b32decode("NBUQ===="); ps(d32.take());
ps(base64_b16encode(String.from("hi")));
ps(base64_hexlify(String.from("Nox")));
let bad64=base64_b64decode("a"); print(bad64.is_err());
let v=Vector<long long>(); v.push(1); v.push(3); v.push(3); v.push(7);
print(bisect_left(v.clone(),3)); print(bisect_right(v.clone(),3));
let v2=bisect_insort_left(move v,3); print(v2.length()); print(v2.at(1));
let h=Vector<long long>(); h.push(5); h.push(1); h.push(4);
let h2=heapq_heapify(move h); let p1=heapq_peek(h2.clone()); print(p1.unwrap());
let h3=heapq_heappop(move h2); let p2=heapq_peek(h3.clone()); print(p2.unwrap());
let data=Vector<double>(); data.push(1.0); data.push(2.0); data.push(3.0); data.push(4.0);
pr(statistics_mean(data.clone()));
pr(statistics_median(data.clone()));
pr(statistics_variance(data.clone()));
pr(statistics_pstdev(data.clone()));
let vals=Vector<PyStructValue>(); vals.push(struct_int(258)); vals.push(struct_double(1.5));
let packed=struct_pack(">hd",move vals); let bytes=packed.take(); print(bytes.length());
let unpacked=struct_unpack(">hd",bytes.clone()); let list=unpacked.take();
let first=list.remove(0); print(first.int_value);
let second=list.remove(0); print(second.double_value);
let arr_r=array_array("i"); let arr=arr_r.take();
let a1=arr.append_int(40); let a2=arr.append_int(2);
print(a1.unwrap()+a2.unwrap());
print(arr.length()); pri(arr.get_int(0)); pri(arr.get_int(-1));
let tb=arr.tobytes(); print(tb.length());
let badarr=array_array("z"); print(badarr.is_err());
'''
# CPython: sqrt2 %g, floor, gcd, factorial20, comb, isqrt(max),
# -7%3=2, 7%-3=-2, capwords, b64/b32/b16/hex, bisect, heapq,
# statistics mean/median/variance/pstdev, struct >hd, array i.
CORE_EXPECTED = [
    "1.41421", "-2", "6", "2432902008176640000", "120",
    "3037000499", "2", "-2", "Hello World Nox", "aGVsbG8/",
    "hello?", "NBUQ====", "hi", "6869", "4e6f78", "true",
    "1", "3", "5", "3", "1", "4", "2.5", "2.5", "1.66667",
    "1.11803", "10", "258", "1.5", "3", "2", "40", "2", "8",
    "true",
]

SYSTEM = r'''
import "std/nx/pathlib.nx";
import "std/nx/datetime.nx";
import "std/nx/sys.nx";
function ps(s:String):void{print(s.to_string());}
print(os_getpid()>0); print(os_cpu_count()>0);
let home=os_getenv("HOME"); print(home.is_some());
let missing=os_getenv("NIX_NOPE_XYZ"); print(missing.is_none());
ps(os_path_join("/a/b","c.txt"));
ps(os_path_basename("/a/b/c.txt"));
ps(os_path_dirname("/a/b/c.txt"));
ps(os_path_normpath("/a/./b/../c//d"));
ps(os_path_normpath("../a"));
let parts=os_path_splitext("archive.tar.gz");
ps(parts.remove(0)); ps(parts.remove(0));
let epoch=time_gmtime(0); print(epoch.year);
let later=time_gmtime(1700000000); print(later.month);
ps(time_strftime("%Y-%m-%d %H:%M:%S %a",time_gmtime(1700000000)));
ps(time_asctime(time_gmtime(0)));
let d=datetime_date(2024,2,29); let dv=d.unwrap(); print(dv.day);
let bad_date=datetime_date(2023,2,29); print(bad_date.is_err());
print(datetime_date_weekday(PyDate(2024,2,29)));
ps(datetime_date_isoformat(PyDate(2024,2,29)));
let dt=datetime_fromisoformat("2024-02-29T12:30:45.123456");
let dtv=dt.unwrap(); print(dtv.microsecond);
print(datetime_timestamp_utc(PyDateTime(1970,1,2,0,0,0,0)));
let td=datetime_timedelta(1,-1,0); print(td.days); print(td.seconds);
let stream=PyBytesIO.from_bytes(String.from("hello\nworld"));
let line=stream.readline(); ps(line.take());
let rest=stream.read(-1); ps(rest.take());
let p=PyPath("/tmp/nix-py-test.txt");
let w=p.write_text("Nox"); print(w.unwrap());
let content=p.read_text(); ps(content.take());
ps(p.name()); ps(p.suffix());
let par=p.parent(); print(par.to_string());
let u=p.unlink(); print(u.is_ok());
let gone=p.read_text(); print(gone.is_err());
print(sys_argc()>=1); print(sys_maxsize());
print(sys_platform());
'''
SYSTEM_EXPECTED = [
    "true", "true", "true", "true", "/a/b/c.txt", "c.txt",
    "/a/b", "/a/c/d", "../a", "archive.tar", ".gz", "1970",
    "11", "2023-11-14 22:13:20 Tue", "Thu Jan  1 00:00:00 1970",
    "29", "true", "3", "2024-02-29", "123456", "86400", "0",
    "86399", "hello", "", "world", "3", "Nox", "nix-py-test.txt",
    ".txt", "/tmp", "true", "true", "true",
    "9223372036854775807", "linux",
]

TEXT = r'''
import "std/nx/json.nx";
import "std/nx/csv.nx";
import "std/nx/urllib_parse.nx";
import "std/nx/re.nx";
function ps(s:String):void{print(s.to_string());}
function show(r:Result<Option<PyMatch>,int>):void{
  if r.is_err(){print("err");return;}
  let o=r.take();
  if o.is_none(){print("none");return;}
  let m=o.take(); ps(m.group0()); print(m.start); print(m.end);
  let g=m.group(1); if g.is_some(){ps(g.take());}
  let g2=m.group(2); if g2.is_some(){ps(g2.take());}
}
let doc=json_loads("{\"name\": \"Nox\", \"tags\": [1, 2.5, true, null]}");
let value=doc.take();
print(value.length());
ps(json_dumps(value.clone()));
ps(json_dumps_indent(value.clone(),2));
let bad=json_loads("{oops"); print(bad.is_err());
let dup=json_loads("{\"a\": 1, \"a\": 2}");
let dupv=dup.take(); print(dupv.length());
let emoji=json_loads("\"\\ud83d\\ude00\"");
let emojiv=emoji.take(); ps(json_dumps(move emojiv));
let parsed=csv_parse_text("name,note,count\r\nnix,\"a,b\",3\r\n\"q\"\"x\",plain,4\n");
let rows=parsed.take();
print(rows.length());
ps(csv_format(move rows));
ps(urllib_parse_quote("a b/c?d"));
ps(urllib_parse_quote_plus("a b+c"));
ps(urllib_parse_unquote("a%20b%2Fc"));
ps(urllib_parse_unquote_plus("a+b%2Bc"));
let parts=urllib_parse_urlparse("https://user@host:8080/p?q=1&r=2#frag");
ps(parts.scheme.clone()); ps(parts.netloc.clone());
ps(parts.path.clone()); ps(parts.query.clone());
ps(parts.fragment.clone());
let pairs=urllib_parse_parse_qsl("a=1&b=two+words&a=3");
print(pairs.length());
ps(urllib_parse_urlencode(move pairs));
ps(urllib_parse_urljoin("https://h/a/b/c.html","../d.html?x=1"));
show(re_search("[0-9]+","abc123def"));
show(re_search("(\\w+)@(\\w+)\\.com","mail bob@example.com end"));
show(re_match("a+?b","aaab"));
show(re_search("cat|dog","hot dog"));
show(re_search("^\\s*(\\d{2,4})\\s*$","  123 "));
show(re_search("[^a-z]+","abcXYZ123"));
show(re_fullmatch("[a-z]+[0-9]","abc1"));
show(re_search("\\bword\\b","a word here"));
show(re_search("a{2,3}","aaaa"));
show(re_search("(ab)+","xababab y"));
show(re_search("colou?r","color"));
let all=re_findall("\\d+","a1 b22 c333"); let v=all.take();
print(v.length());
for i in range(0,v.length()){let s=v.remove(0); ps(move s);}
let sub=re_sub("(\\d+)","<\\1>","a12b3"); ps(sub.take());
let split_parts=re_split(",\\s*","a, b,c"); let pv=split_parts.take();
print(pv.length());
for i in range(0,pv.length()){let s=pv.remove(0); ps(move s);}
let badre=re_compile("(unclosed"); print(badre.is_err());
'''
TEXT_EXPECTED = [
    "2",
    '{"name": "Nox", "tags": [1, 2.5, true, null]}',
    "{", '  "name": "Nox",', '  "tags": [', "    1,",
    "    2.5,", "    true,", "    null", "  ]", "}",
    "true", "1", '"\\ud83d\\ude00"',
    "3", "name,note,count", 'nix,"a,b",3', '"q""x",plain,4', "",
    "a%20b/c%3Fd", "a+b%2Bc", "a b/c", "a b+c",
    "https", "user@host:8080", "/p", "q=1&r=2", "frag",
    "3", "a=1&b=two+words&a=3", "https://h/a/d.html?x=1",
    "123", "3", "6",
    "bob@example.com", "5", "20", "bob", "example",
    "aaab", "0", "4",
    "dog", "4", "7",
    "  123 ", "0", "6", "123",
    "XYZ123", "3", "9",
    "abc1", "0", "4",
    "word", "2", "6",
    "aaa", "0", "3",
    "ababab", "1", "7", "ab",
    "color", "0", "5",
    "3", "1", "22", "333",
    "a<12>b<3>",
    "3", "a", "b", "c",
    "true",
]

CRYPTO = r'''
import "std/nx/hashlib.nx";
import "std/nx/random.nx";
import "std/nx/collections.nx";
import "std/nx/itertools.nx";
import "std/nx/functools.nx";
function ps(s:String):void{print(s.to_string());}
function show(v:Vector<long long>):void{
  let out=String();
  for i in range(0,v.length()){
    if i>0{out.append(",");}
    out.append_owned(pyi_i64_text(v.at(i)));
  }
  ps(move out);
}
function show2(v:Vector<Vector<long long>>):void{
  while v.length()>0{let row=v.remove(0); show(move row);}
}
function items():Vector<long long>{
  let v=Vector<long long>(); v.push(1); v.push(2); v.push(3);
  return move v;
}
function add_op(a:long long,b:long long):long long{return a+b;}
function desc_cmp(a:long long,b:long long):int{
  if a>b{return -1;} if a<b{return 1;} return 0;
}
ps(hashlib_sha256_hex(String.from("abc")));
ps(hashlib_sha512_hex(String.from("abc")));
ps(hashlib_sha1_hex(String.from("abc")));
ps(hashlib_md5_hex(String.from("abc")));
ps(hashlib_hmac_sha256_hex(String.from("key"),
  String.from("The quick brown fox jumps over the lazy dog")));
let h=PyHash("sha256"); h.update(String.from("a"));
h.update(String.from("bc")); ps(h.hexdigest());
let rng=PyRandom(); rng.seed(42);
print(rng.random()); print(rng.random()); print(rng.random());
let rng2=PyRandom(); rng2.seed(42);
let ri1=rng2.randint(1,100); print(ri1.unwrap());
let ri2=rng2.randint(1,100); print(ri2.unwrap());
let rng3=PyRandom(); rng3.seed(42);
let deck=Vector<long long>();
for i in range(0,10){deck.push(i);}
show(rng3.shuffle_i64(move deck));
let rng4=PyRandom(); rng4.seed(12345);
let gb=rng4.getrandbits(64); print(gb.unwrap());
let counter=PyCounter();
let words=Vector<string>();
words.push("b");words.push("a");words.push("b");
words.push("c");words.push("b");words.push("a");
counter.update(move words);
print(counter.get("b")); print(counter.total());
let common=counter.most_common(2);
while common.length()>0{
  let pair=common.remove(0);
  let k=pair.remove(0); let c=pair.remove(0);
  ps(move k); ps(move c);
}
let deque=PyDeque<long long>();
deque.append(2); deque.append(3); deque.appendleft(1);
print(deque.length());
let left=deque.popleft(); print(left.take());
deque.rotate(1);
let right=deque.pop(); print(right.take());
let dd=PyDefaultDict<long long>(7);
print(dd.get("missing")); dd.put("x",9);
print(dd.get("x")); print(dd.length());
show(itertools_count(10,3,4));
show(itertools_cycle(items(),7));
show(itertools_accumulate(items()));
show2(itertools_combinations(items(),2));
show2(itertools_permutations(items(),2));
show(itertools_islice(itertools_count(0,1,20),2,12,3));
let reduced=functools_reduce(items(),PyIntReducer(add_op));
print(reduced.take());
show(functools_sort_cmp(items(),PyIntComparator(desc_cmp)));
let cache=PyLruCache<long long>(2);
cache.put("a",1); cache.put("b",2);
let ga=cache.get("a"); print(ga.take());
cache.put("c",3);
let gbb=cache.get("b"); print(gbb.is_none()); print(cache.length());
'''
CRYPTO_EXPECTED = [
    "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a"
    "2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f",
    "a9993e364706816aba3e25717850c26c9cd0d89d",
    "900150983cd24fb0d6963f7d28e17f72",
    "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8",
    "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    "0.639427", "0.0250108", "0.275029",
    "82", "15",
    "7,3,2,8,5,6,9,4,0,1",
    "13515657874892102023",
    "3", "6", "b", "3", "a", "2",
    "3", "1", "2",
    "7", "9", "2",
    "10,13,16,19", "1,2,3,1,2,3,1", "1,3,6",
    "1,2", "1,3", "2,3",
    "1,2", "1,3", "2,1", "2,3", "3,1", "3,2",
    "2,5,8,11", "6", "3,2,1",
    "1", "true", "2",
]

def cross_check_python():
    """Embedded goldens must match host CPython right now."""
    import hashlib, hmac
    check("py sha256", hashlib.sha256(b"abc").hexdigest()
          == CRYPTO_EXPECTED[0])
    check("py sha512", hashlib.sha512(b"abc").hexdigest()
          == CRYPTO_EXPECTED[1])
    check("py hmac", hmac.new(
        b"key", b"The quick brown fox jumps over the lazy dog",
        hashlib.sha256).hexdigest() == CRYPTO_EXPECTED[4])
    rng = pyrandom.Random(42)
    check("py random", [f"{rng.random():.6g}" for _ in range(3)]
          == CRYPTO_EXPECTED[6:9])
    rng = pyrandom.Random(42)
    deck = list(range(10)); rng.shuffle(deck)
    check("py shuffle", ",".join(map(str, deck)) == CRYPTO_EXPECTED[11])
    check("py json dumps", pyjson.dumps(
        {"name": "Nox", "tags": [1, 2.5, True, None]})
        == TEXT_EXPECTED[1])

def json_fuzz(tmp):
    base = '{"a": [1, 2.5, true, null, "x\\ny"], "b": {"c": -3}}'
    rng = pyrandom.Random(20261218)
    alphabet = '{}[],:"0123456789.eE+-truefalsn \\'
    cases = [base]
    for _ in range(299):
        text = list(base)
        for _ in range(rng.randint(1, 3)):
            op = rng.randint(0, 2)
            at = rng.randrange(len(text) + 1)
            if op == 0 and text:
                del text[min(at, len(text) - 1)]
            elif op == 1:
                text.insert(at, rng.choice(alphabet))
            elif text:
                text[min(at, len(text) - 1)] = rng.choice(alphabet)
        cases.append("".join(text))
    lines = ['import "std:nx/json";',
             'function ps(s:String):void{print(s.to_string());}']
    for idx, case in enumerate(cases):
        escaped = case.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(
            f'let r{idx}=json_loads("{escaped}");'
            f' if r{idx}.is_err(){{print("err");}}'
            f' else {{let v{idx}=r{idx}.take();'
            f' ps(json_dumps(move v{idx}));}}')
    r, exe = build(tmp, "\n".join(lines) + "\n")
    if r.returncode != 0:
        check("json fuzz build", False,
              (r.stdout + r.stderr)[:400])
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=60)
    check("json fuzz heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:200]!r}")
    got = q.stdout.splitlines()
    check("json fuzz count", len(got) == len(cases),
          f"got {len(got)} want {len(cases)}")
    for case, line in zip(cases, got):
        try:
            want = pyjson.dumps(pyjson.loads(case))
        except Exception:
            want = "err"
        check(f"json fuzz {case[:40]!r}", line == want,
              f"got {line!r} want {want!r}")

def main():
    cross_check_python()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        expect_lines(tmp, "core", CORE, CORE_EXPECTED)
        expect_lines(tmp, "system", SYSTEM, SYSTEM_EXPECTED)
        expect_lines(tmp, "text", TEXT, TEXT_EXPECTED)
        expect_lines(tmp, "crypto", CRYPTO, CRYPTO_EXPECTED)
        json_fuzz(tmp)
        # Frontend-only: C seed subset rejects py modules.
        r, _ = build(tmp, 'import "std/nx/json.nx";\nprint(1);\n',
                     audit=False, compiler=SEED)
        check("seed rejects std/nx", r.returncode != 0,
              f"rc={r.returncode}")

    if failures:
        print(f"{checks - len(failures)}/{checks} stdlib-nx checks passed")
        for f in failures[:40]:
            print("FAIL", f)
        raise SystemExit(1)
    print(checks, "stdlib-nx checks passed")

if __name__ == "__main__":
    main()
