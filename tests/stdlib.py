"""Compile isolated Nox standard library programs from the project root."""
from pathlib import Path
from tempfile import TemporaryDirectory
import resource
import shutil
import signal
import subprocess

resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
count = 0

def run(*args, status=0):
    p = subprocess.run(args, capture_output=True, text=True, timeout=300)  # compile harness; 25s flaked under load 8-10
    assert p.returncode == status, (args, p.returncode, p.stdout, p.stderr)
    return p

def program(code, expected, args=(), audit=True):
    global count
    src.write_text(code)
    exe.unlink(missing_ok=True)
    run(driver, 'build', src, opt, '--audit-heap', '-o', exe)
    result = run(exe, *args)
    assert result.stdout == expected, (code, result.stdout, expected)
    if audit:
        assert '0 live blocks, 0 live bytes' in result.stderr, result.stderr
    count += 1

vec = 'import "std/vector.nx";'
maps = 'import "std/hashmap.nx";'
outcome = 'import "std/outcome.nx";'
with TemporaryDirectory() as d:
    root = Path(d)
    shutil.copytree('std', root / 'std', ignore=shutil.ignore_patterns('*.o'))
    src, exe, obj = root/'main.nx', root/'app', root/'test.o'
    for driver in ('./nxc', './nxc-hybrid', './nxc-self'):
        for opt in ('-O0', '-O2'):
            program(Path('collections_demo.nx').read_text(), '42\n-1\n42\n42\n')
            program(Path('utilities_demo.nx').read_text(), 'NOX\nhello\nhello Nox\n42\n6\n1024\n')
            program(vec+'''
                struct Pair{a:int;b:long long;}
                let v=Vector<Pair>();
                for i in range(0,257){v.push(Pair((int)i,i+1));}
                print(v.capacity());v.reverse();let p=v.swap_remove(0);print(p.b);
                let q=v.at(0);print(q.a);let z=move v;z.clear();
                let empty=z.try_pop();print(empty.is_none());print(z.length());
                z.push(Pair(41,42));let last=z.try_pop();let r=last.unwrap();print(r.b);
            ''','648\n257\n0\ntrue\n0\n42\n')
            program(vec+'''
                let v=Vector<int>();print(v.capacity());v.push(1);print(v.capacity());
                v.reserve(100);print(v.capacity());print(v.length());
                for i in range(0,200){v.push((int)i);}
                print(v.capacity());print(v.at(200));v.reserve(10);print(v.capacity());
                let w=Vector<string>();w.reserve(64);w.push("kept");print(w.at(0));print(w.capacity());
            ''','0\n8\n100\n1\n300\n199\n300\nkept\n64\n')
            program(vec+'''
                let v=Vector<string>();v.push("old");let saved=v.get(0);
                borrow_mut v as w{w.set(0,"new");}
                borrow v as r{print(r.at(0));}
                drop(v);print(saved.unwrap());saved.clear();print(saved.unwrap_or("empty"));
                let x=none<bool>();x.replace(false);print(x.unwrap());
            ''','new\nold\nempty\nfalse\n')
            program(maps+'''
                let m=HashMap<long long,long long>();
                for i in range(0,100){m.put(i*256,i);}
                print(m.put(0,42));print(m.get_or(0,-1));print(m.length());
                for i in range(0,50){m.remove(i*512);}
                let total=0;let indices=m.indices();
                while indices.has_next(){
                    let i=indices.next();let k=m.key_at(i);
                    if m.get_or(k,-1)!=m.value_at(i){print("bad slot");}
                    total=total+m.value_at(i);
                }
                print(total);print(m.remove(0));print(m.contains(256));
                m.clear();print(m.is_empty());m.put(-2,8);print(m.get_or(-2,0));
            ''','false\n42\n100\n2500\nfalse\ntrue\ntrue\n8\n')
            program(maps+'''
                let m=HashMap<string,string>();
                let key=concat("No","x");m.put(key,"A");m.put("Nox","B");
                print(m.length());let r=m.get(key);print(r.unwrap());
                let missing=m.get("missing");print(missing.is_none());
            ''','1\nB\ntrue\n')
            program(outcome+'''
                function convert(n:int):Result<int,string>{
                    if n<0 {return Result<int,string>.err("negative");}
                    return Result<int,string>.ok(n);
                }
                let a=convert(-1);print(a.is_err());print(a.unwrap_err());
                let b=convert(42);print(b.unwrap_or(1));
            ''','true\nnegative\n42\n')
            program('''import "std/string_ops.nx";
                let v=split_byte(",a,,",44);print(v.length());print(v.at(1));
                print(ascii_upper("aبz"));print(ascii_lower(""));
                print(replace_first("abcabc","ab","X"));
            ''','4\na\nAبZ\n\nXcabc\n')
            program('''import "std/numeric.nx";
                print(gcd(0,0));print(int_power(-2,5));print(int_power(0,0));
                print(integer_sqrt(18446744073709551615));print(integer_sqrt(0));
                let rng=Xoshiro256(42);
                print(rng.next_u64());print(rng.next_u64());
                print(monte_carlo_pi_count(100000,42));
                print(monte_carlo_pi_count(0,42));
            ''','0\n-32\n1\n4294967295\n0\n1546998764402558742\n'
                '6990951692964543102\n78419\n0\n',audit=False)
            (root/'binary').write_bytes(b'a\0b')
            program('''import "std/fs.nx";
                let folder=arg(1);let a=arg(2);let b=arg(3);
                print(make_dir(folder));let w=write_text(a,"Nox");print(w.unwrap());
                print(rename_path(a,b));print(path_exists(b));
                let r=read_text(b,3);print(r.unwrap());
                let short_read=read_text(b,2);print(short_read.unwrap_err());
                let empty=write_text(b,"");print(empty.unwrap());
                let zero=read_text(b,0);print(zero.is_ok());
                print(remove_file(b));print(remove_dir(folder));
                let missing=read_text(a,10);print(missing.unwrap_err());
                let binary=read_text(arg(4),3);print(binary.unwrap_err());
            ''','true\n3\ntrue\ntrue\nNox\n-4\n0\ntrue\ntrue\ntrue\n-1\n-5\n',
                    (root/'dir',root/'dir/a',root/'dir/b',root/'binary'))
        for code, diagnostic in [
            (vec+'let a=Vector<int>();let b=a;', 'move-only'),
            (vec+'let a=Vector<int>();a.push(true);','type mismatch'),
            (vec+'let a=Vector<Vector<int>>();let b=Vector<int>();a.push(move b);print(a.at(0).length());','copies a move-only'),
            (vec+'let a=Vector<int>();borrow a as b{b.push(1);}','mutable method'),
            (maps+'let m=HashMap<double,int>();','hash key'),
            (outcome+'let x=Result<int,string>();','private member'),
            ('class A{public storage:int;public constructor(){self.storage=empty_storage();}}','first private'),
            ('print(storage_count());','live owning receiver'),
            ('class A{private storage:int;public constructor(){self.storage=empty_storage();}public const function write():void{storage_push(1);}}','mutable receiver'),
        ]:
            src.write_text(code)
            assert diagnostic in run(driver,'check',src,status=1).stdout,code
            count += 1
        for code in [
            vec+'let a=Vector<int>();print(a.pop());',
            vec+'let a=Vector<int>();a.push(3);print(a.at(-1));',
            vec+'let a=Vector<int>();a.push(3);a.set(1,4);',
            outcome+'let a=Result<int,string>.err("no");print(a.unwrap());',
        ]:
            src.write_text(code)
            exe.unlink(missing_ok=True)
            run(driver,'build',src,'-O2','-o',exe)
            run(exe,status=101)
            count += 1
        for sample in ('collections_demo.nx','utilities_demo.nx'):
            for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
                obj.unlink(missing_ok=True)
                run(driver,'obj',sample,'--target',arch,'-o',obj)
                assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
                ir=run(driver,'ir',sample,'--target',arch).stdout
                assert ir==run('./nxir',sample,'--target',arch).stdout
                count+=2
print(count,'standard library checks passed')
