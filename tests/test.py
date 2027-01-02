from pathlib import Path
import tempfile, subprocess, resource, signal, time
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
total=0
def run(*args,code=0):
    # 300s: seed-compiling bootstrap/mini.nx alone takes ~15s CPU;
    # 15s then 60s harness timeouts both flaked under shared-box
    # contention (load 6-7). Assertions unchanged.
    p=subprocess.run(args,capture_output=True,text=True,timeout=300)
    assert p.returncode==code,(args,p.returncode,p.stderr)
    return p
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/"test.nx"
    out=Path(d)/"program"
    def compile_text(text):
        src.write_text(text)
        run("./nixc","build",src,"-o",out)
    for text,expected in [
        (Path("examples/demo.nx").read_text(),"Nox • Fibonacci\n0\n1\n1\n2\n3\n5\n8\n13\n21\n34"),
        ('print(3+4*5);print(-7/2); print(-7%2);',"23\n-3\n-1"),
        ('print(false && (1/0==0)); print(true || (1/0==0));',"false\ntrue"),
        ('let a = 1; if true { let a = 3; print(a); } print(a);',"3\n1"),
        ('print(0xff & 15); print(~0); print(5 ^ 3 | 8);',"15\n-1\n14"),
        ('print(f(4)); function f(x){if x>2{return 8;}else{return 9;}}',"8"),
        ('const x: string="سلام";print(x);print("100%");',"سلام\n100%"),
        ('let a: bool = !false; print(a && (true || false));',"true"),
        ('let a=2;while a>0 {let b=2; while b>0 {print(a*b);b=b-1;}a=a-1;}',"4\n2\n2\n1")]:
        compile_text(text)
        assert run(out).stdout==expected+"\n",text
        total+=1
    for text in ['let x=2','let x=none;','print(missing);','const x=1;x=2;',
                 'let x=0;x=true;','if 1 {}','function f(){}','function f(a,a){return a;}',
                 'function f(x){return x;} print(f());','print("oops);','print(9223372036854775808);',
                 'let a=1;let a=0;','print(1+true);','return 2;','print('+'('*300+'1'+')'*301+';']:
        src.write_text(text)
        p=run("./nixc","check",src,code=1)
        assert ": error:" in p.stderr,text
        total+=1
    for expression in ['1/0','4%0','9223372036854775807+1','3037000500*3037000500','(-9223372036854775807-1)/-1']:
        compile_text("print("+expression+");")
        run(out,code=101)
        total+=1
    obj=Path(d)/"math.o"
    for arch,machine in [('x86_64',62),('aarch64',183),('armv7',40),('riscv64',243)]:
        run("./nixc","obj","examples/math.nx","--lib","--target",arch,"-o",obj)
        data=obj.read_bytes()
        assert data[:4]==b'\x7fELF' and int.from_bytes(data[18:20],'little')==machine
        total+=1
        if arch=="x86_64":
            run("cc","examples/caller.c",obj,"-o",out)
            assert run(out).stdout=="6\n"
            total+=1
    for mode,pattern in [('ir','define i32 @main'),('asm','nx_fib')]:
        run("./nixc",mode,"examples/demo.nx","-o",obj)
        assert pattern in obj.read_text()
        total+=1
    for text,expected in [
        (Path("examples/bits.nx").read_text(),"11\n6\ntrue\n182"),
        ("let n:i8=-128;print(n >> 2);print(n < 0);","-32\ntrue"),
        ("let n:u64=18446744073709551615; print(n);print(n/3);print(n>0);","18446744073709551615\n6148914691236517205\ntrue"),
        ("let n:u8=255; print(n<<1);print(~n);print(n%128);","254\n0\n127"),
        ("print(1 << 2 + 1); print(1 + 16 >> 2);","8\n4"),
        ("function invert(x:bool):bool{return !x;} print(invert(true));","false"),
        ("function next(x:u32):u32{return x+1;} print(next(41));","42")]:
        compile_text(text)
        assert run(out).stdout==expected+"\n",text
        total+=1
    for text in ["fn old(){return 0;}","let x:u8=256;","let x:i8=-129;","let x:u64=-1;",
                 "let x:u32=1;let y:i32=x;","let x:i8=0;x=128;","print(0b102);",
                 "function x():u16{return false;}","function x(v:u8){return 1;} print(x(256));",
                 "print(0b);","let x:u8=1;print(-x);"]:
        src.write_text(text)
        p=run("./nixc","check",src,code=1)
        assert ": error:" in p.stderr,text
        if text.startswith("fn "):assert "replace fn with function" in p.stderr
        total+=1
    for bits in (8,16,32,64):
        for signed in (True,False):
            typ=("i" if signed else "u")+str(bits)
            maximum=2**(bits-int(signed))-1
            minimum=-(2**(bits-1)) if signed else 0
            prefix=f"let x:{typ}={maximum}; let y:{typ}={minimum};"
            compile_text(prefix+"print(x);print(y);print(x>y);")
            assert run(out).stdout==f"{maximum}\n{minimum}\ntrue\n"
            total+=1
            for expression in ["x+1","y-1","x*2",f"x<<{bits}",f"x>>{bits}"]+ (["x>>-1","y/-1"] if signed else []):
                compile_text(prefix+f"print({expression});")
                run(out,code=101)
                total+=1
    for arch in ["x86_64","armv7","aarch64","riscv64"]:
        run("./nixc","obj","examples/bits.nx","--target",arch,"-o",obj)
        assert obj.read_bytes()[:4]==b"\x7fELF"
        total+=1
    for text,expected in [
        (Path("examples/types.nx").read_text(),"3\n12\n65"),
        (Path("examples/buffer.nx").read_text(),"135"),
        ('let a:float[3]=[1.25f,2.5f];a[2]=a[1]+a[0];print(a[2]);',"3.75"),
        ('let a:long unsigned int=4294967296;print(a);',"4294967296"),
        ('let x:short int=-100;print((int)x);print((unsigned char)255);',"-100\n255"),
        ('let a:_Bool=true;print((int)a);print((bool)0.5);',"1\ntrue"),
        ('print(2.5e-2);print(1.0/2.0);print((int)-2.9);',"0.025\n0.5\n-2"),
        ('function f():void{return;} f();print(4);',"4"),
        ('let i=0;while i<3 {i=i+1;while true {break;}if i==2{continue;}print(i);}',"1\n3"),
        ('let a:int8_t=-128;let b:uint64_t=23;print(a);print(b);',"-128\n23"),
        ('let a:int[2]=[4];let x=0;while x<2 {let b:int[1]=[];print(b[0]);b[0]=4;x=x+1;}',"0\n0"),
        ('let n:double=0.0/0.0;print(n!=n);print(n==n);',"true\nfalse")]:
        compile_text(text)
        assert run(out).stdout==expected+"\n",text
        total+=1
    for text in ['break;','continue;','function f():void{return 1;}','function f():int{return;}',
                 'function f():void{} let x=f();','let x:void=0;','let x:unsigned signed int=1;',
                 'let x:long double=1.0;','let x:short long=1;', 'let x:int[0]=[];',
                 'let x:int[1]=[1,2];','const x:int[1]=[1];x[0]=2;','let x:int[2]=[];print(x);',
                 'let x:int[1]=[];x=1;','let x:int[2]=[];print(x[false]);','print(1.0&2.0);',
                 'let x=float;','print((void)1);','print(1.0e);','let x:int=1.5;']:
        src.write_text(text)
        assert ": error:" in run("./nixc","check",src,code=1).stderr,text
        total+=1
    for text in ['print((unsigned char)256);','print((unsigned int)-1);','print((int)1e50);',
                 'print((int)(0.0/0.0));','print((signed char)-129);',
                 'let x:int[3]=[];print(x[-1]);','let x:int[1]=[];x[1]=1;']:
        compile_text(text)
        run(out,code=101)
        total+=1
    for arch in ['x86_64','aarch64','armv7','riscv64']:
        src.write_text("function f(x:long,y:size_t):long{return x;}")
        run("./nixc","ir",src,"--target",arch,"-o",obj)
        assert ("define i32" if arch=="armv7" else "define i64") in obj.read_text().split("@nx_f")[0]
        total+=1
        for example in ['types','buffer']:
            run("./nixc","obj","examples/"+example+".nx","--target",arch,"-o",obj)
            assert obj.read_bytes()[:4]==b"\x7fELF"
            total+=1
    src.write_text("function scale(a:int,b:double):double{return (double)a*b;} function plus(a:long):long{return a+1;}")
    run("./nixc","obj",src,"--lib","-o",obj)
    caller=Path(d)/"caller.c"
    caller.write_text("extern double nx_scale(int,double);extern long nx_plus(long);int main(void){return nx_scale(-3,1.5)!=-4.5||nx_plus(4294967296L)!=4294967297L;}")
    run("cc",caller,obj,"-o",out)
    run(out)
    total+=1
    for text,expected in [
        (Path("examples/records.nx").read_text(),"8\n3\ntrue\n8\n4"),
        (Path("examples/memory.nx").read_text(),"11"),
        ("struct X{v:int;} struct Y{x:X;} let y=Y(X(42)); let a=y.x;print(a.v);","42"),
        ("enum E{A,B,C} struct S{e:E;} let s=S(E.C);print(s.e);s.e=E.B;print(s.e==E.B);","2\ntrue"),
        ("let a:int[3]=[1,2,3];let b=slice(a,1,3);let c=slice(b,0,1);c[0]=42;print(a[1]);print(len(b));","42\n2"),
        ("let a:int[1]=[];let b=slice(a,1,1);print(len(b));","0"),
        ("let a:int=5;unsafe{let p:int* = &a;*p=*p+2;}print(a);","7"),
        ("let b:double[]=alloc(2);print(b[1]);b[0]=3.5;print(b[0]);","0\n3.5"),
        ("print(sizeof(unsigned char));print(sizeof(int*));print(alignof(double));","1\n8\n8"),
        ("function test():int{unsafe{return 5;}}print(test());","5")]:
        src.write_text(text)
        for opt in ("-O0","-O2"):
            run("./nixc","build",src,opt,"-o",out)
            assert run(out).stdout==expected+"\n",text
            total+=1
    for text in [
        "struct X{a:int;a:int;}","struct X{x:X;}","enum E{A,A}","struct X{}","enum X{}",
        "struct X{a:int;} let x=X();","struct X{a:int;} let x=X(1,2);",
        "struct X{a:int;} let x=X(true);","struct X{a:int;} const x=X(1);x.a=2;",
        "enum E{A} print(E.B);","enum E{A} enum F{A} print(E.A==F.A);",
        "enum E{A} print(E.A+1);","let x:int=1;let p=&x;","let x=2;unsafe{let p=&x;p=&x;}",
        "function bad(p:int*):int{return *p;}","function bad():int*{return 0;}",
        "const x=1;unsafe{let p=&x;}","unsafe{let a=1; print(*a);}",
        "let a:int[3]=[];const s=slice(a,0,3);s[0]=1;",
        "const a:int[3]=[];let s=slice(a,0,3);s[0]=1;",
        "let x=1;print(len(x));","let a:int[]=alloc(true);","let a:int[]=alloc(1);a=1;",
        "let a:int[]=alloc(1);let s=slice(a,0,1);print(s);",
        "struct X{a:int;}print((int)X(2));","enum E{A} let e:E=1;","print(sizeof(void));",
        "unsafe{break;}","let x=1;unsafe{let p=&x;}print(*p);"]:
        src.write_text(text)
        assert ": error:" in run("./nixc","check",src,code=1).stderr,text
        total+=1
    for text in ["let a:int[]=alloc(0);","let a:int[]=alloc(-1);","let a:int[]=alloc(2);a[2]=0;",
                 "let a:int[2]=[];let b=slice(a,2,1);","let a:int[2]=[];let b=slice(a,0,3);",
                 "let a:int[2]=[];let b=slice(a,1,1);print(b[0]);",
                 "let a:int[2]=[];unsafe{let p=&a[2];}"]:
        compile_text(text)
        run(out,code=101)
        total+=1
    for arch in ['x86_64','aarch64','armv7','riscv64']:
        for example in ['memory','records','interop']:
            run("./nixc","obj","examples/"+example+".nx","--target",arch,"-o",obj)
            assert obj.read_bytes()[:4]==b"\x7fELF"
            total+=1
    for opt in ["-O0","-O2"]:
        run("./nixc","obj","examples/interop.nx","--lib",opt,"-o",obj)
        run("cc","examples/interop.c",obj,"-o",out)
        assert run(out).stdout=="10 5.0 10\n"
        total+=1
        run("./nixc","obj","tests/lifetime.nx","--lib",opt,"-o",obj)
        run("cc","tests/lifetime.c",obj,"-Wl,--wrap=calloc,--wrap=free","-o",out)
        allocated,freed=map(int,run(out).stdout.split())
        assert allocated==freed and (opt!="-O0" or allocated==11)
        total+=1
    for name,expected in [("modules","100\n100\n"),("files","4\n255\n"),("text","8\ntrue\ntrue\n")]:
        for opt in ["-O0","-O2"]:
            run("./nixc","build",f"examples/{name}.nx",opt,"-o",out)
            result=subprocess.run([out],cwd=d,capture_output=True,text=True,check=True,timeout=10)
            assert result.stdout==expected
            if name=="files":assert (Path(d)/"nix-demo.bin").read_bytes()==bytes([65,0,255,66])
            total+=1
        for arch in ['x86_64','aarch64','armv7','riscv64']:
            run("./nixc","obj",f"examples/{name}.nx","--target",arch,"-o",obj)
            assert obj.read_bytes()[:4]==b"\x7fELF"
            total+=1
    for text,expected in [
        ('let a=1;borrow a as v{borrow a as w{print(v+w);}}a=3;print(a);',"2\n3"),
        ('struct P{x:int;}let p=P(1);borrow_mut p as q{q.x=5;}print(p.x);',"5"),
        ('let x=2;borrow_mut x as y{borrow_mut y as z{z=4;}}print(x);',"4"),
        ('function f(n:int):int{borrow n as a{return a;}}print(f(42));',"42"),
        ('let m=hashmap(2);print(map_put(m,1,3));print(map_put(m,3,7));print(map_put(m,5,9));print(map_get(m,3,0));print(map_get(m,5,-1));',"true\ntrue\nfalse\n7\n-1"),
        ('let m=hashmap(1);map_put(m,-5,2);map_put(m,-5,0);print(map_has(m,-5));print(map_get(m,-5,-1));print(map_has(m,0));',"true\n0\nfalse"),
        ('let m=hashmap(128);let i=0;while i<100{map_put(m,i,i*i);i=i+1;}print(map_get(m,99,0));',"9801"),
        ('function same(a:string,b:string):bool{return a==b;} print(same("hi","hi"));print("hi"!="ab");',"true\ntrue"),
        ('print(len(""));let s="XYZ";print(s[1]);',"0\n89"),
        (f'let x:unsigned char[4]=[];print(read_file("{d}/none",x));print(write_file("{d}/missing/test",x));',"-1\n-1"),
        (f'let x:unsigned char[8]=[];print(read_file("{d}/nix-demo.bin",x));print(x[2]);',"4\n255"),
        (f'let x:unsigned char[2]=[];print(read_file("{d}/nix-demo.bin",x));print(x[0]);',"2\n65")]:
        compile_text(text)
        assert run(out).stdout==expected+"\n",text
        total+=1
    for text in ['let x=2;borrow x as v{v=1;}','let x=1;borrow x as a{x=5;}',
        'let x=1;borrow_mut x as a{print(x);}','let x=1;borrow_mut x as a{borrow x as b{}}',
        'const x=1;borrow_mut x as a{}','let x=1;borrow x as a{unsafe{}}',
        'let x=1;unsafe{borrow x as a{}}','let x=1;borrow x as a{}print(a);',
        'let x=1;borrow x as a{borrow_mut x as b{}}',
        'let m=hashmap(2);print(m);','let m=hashmap(2);print(m[0]);','let m=hashmap(1);map_put(m,1,"a");',
        'let m=hashmap(1);map_get(m,1);','map_has(1,2);','function map_put():void{}',
        'let s="abc";s[1]=0;','let a:int[2]=[];read_file("abc",a);',
        'const a:unsigned char[2]=[];read_file("abc",a);','print(len(1));',
        'function duplicate(n:int,n:int):int{return n;}','import "not_found.nx";']:
        src.write_text(text)
        assert ": error:" in run("./nixc","check",src,code=1).stderr,text
        total+=1
    for text in ['let s="x";print(s[1]);','let m=hashmap(0);','let m=hashmap(-1);']:
        compile_text(text)
        run(out,code=101)
        total+=1
    a,b,c=[Path(d)/(x+".nx") for x in "abc"]
    a.write_text('import "c.nx";function first():int{return third();}')
    b.write_text('import "./c.nx";function second():int{return third();}')
    c.write_text('function third():int{return 21;}')
    compile_text('import "a.nx";import "b.nx";print(first()+second());')
    assert run(out).stdout=="42\n"
    total+=1
    assert "aliases" in run("./nixc","obj",src,"-o",a,code=1).stderr
    total+=1
    for bad,reason in [('import "a.nx";',"cycle"),('print(1);',"definitions only"),
                        ('function third():int{return missing;}',"c.nx:1:"),
                        ('function first():int{return 0;}',"duplicate function")]:
        c.write_text(bad)
        assert reason in run("./nixc","check",src,code=1).stderr
        total+=1
    for name,expected in [("generic","9\n3.5\n100\n42\n"),("grow","55\n142\n")]:
        for opt in ["-O0","-O2"]:
            run("./nixc","build","examples/"+name+".nx",opt,"-o",out)
            assert run(out).stdout==expected
            total+=1
    for target in ['x86_64','aarch64','armv7','riscv64']:
        for sample in ['bootstrap/tokenizer.nx','examples/generic.nx','examples/grow.nx']:
            run("./nixc","obj",sample,"--target",target,"-o",obj)
            assert obj.read_bytes()[:4]==b"\x7fELF"
            total+=1
    for text,expected in [
        ('print(substr("hello",1,4));print(len(substr("a",0,0)));',"ell\n0"),
        # 0.48: trusted-length text primitives. The supplied length
        # bounds the access instead of strlen on the whole string;
        # it must not exceed the actual length.
        ('print(text_part("hello",1,4,5));print(text_byte("A",0,1));print(text_join("ab",2,"cd",2));print(len(text_part("hello",0,3,3)));',"ell\n65\nabcd\n3"),
        ('function greet(name:string):string{return concat("hi ",name);}print(greet("سلام"));',"hi سلام"),
        ('let a:unsigned char[3]=[65,66,67];let t=bytes_text(a);a[0]=70;print(t);',"ABC"),
        ('let a:int[2]=[4,5];let v=slice(a,0,1);let x=resized(a,4);x[0]=7;print(v[0]);print(x[3]);',"4\n0"),
        ('let a:double[]=alloc(4);a[0]=3.5;let b=resized(a,1);print(b[0]);print(len(b));',"3.5\n1"),
        ('let a=hashmap(2);map_put(a,1,77);map_put(a,3,-2);let b=rehash(a,3);map_put(b,1,5);print(map_get(a,1,0));print(map_get(b,3,0));',"77\n-2"),
        ('function id<T>(v:T):T{return v;}print(id<string>("ok"));print(id<bool>(true));',"ok\ntrue"),
        ('function f<T>(n:T):T{if n==0{return 1;}return n*f<T>(n-1);}print(f<int>(5));',"120"),
        ('function id<T>(v:T):T{return v;}struct X{v:int;}let a=id<X>(X(4));print(a.v);',"4"),
        ('let s="";let i=0;while i<100{s=concat(s,"x");i=i+1;}print(len(s));',"100")]:
        compile_text(text)
        assert run(out).stdout==expected+"\n",text
        total+=1
    for text in ['print(substr("x",0,2));','print(substr("x",1,0));','print(arg(1));','print(arg(-1));',
                 'print(text_part("x",0,2,1));','print(text_part("x",1,0,1));',
                 'print(text_byte("x",1,1));','print(text_byte("x",-1,1));',
                 'let x:unsigned char[1]=[];print(bytes_text(x));','let m=hashmap(2);map_put(m,1,1);map_put(m,2,2);let b=rehash(m,1);',
                 'let a:int[1]=[]; let b=resized(a,0);']:
        compile_text(text)
        run(out,code=101)
        total+=1
    for text in ['print(concat("x",1));','print(substr("s",0));','print(bytes_text("s"));','print(argc(1));',
                 'print(text_part("s",0,1));','print(text_byte("s",0));','print(text_join("a",1,"b"));',
                 'print(text_part(1,0,1,1));','function text_byte(s:string,i:int,n:int):int{return i;}',
                 'function text_part(s:string,a:int,b:int,n:int):string{return s;}',
                 'function text_join(a:string,na:int,b:string,nb:int):string{return a;}',
                 'let a=1;let b=resized(a,1);','let a=2;let b=rehash(a,2);',
                 'function id<T>(v:T):T{return v;} print(id<int>(false));',
                 'function f<T>(a:T):T{return a;}print(f<Unknown>(1));',
                 'function bad<T,U>(){}','set_exit_code(true);','print(arg());']:
        src.write_text(text)
        assert ": error:" in run("./nixc","check",src,code=1).stderr,text
        total+=1
    compile_text("print(argc());print(arg(1));set_exit_code(7);")
    assert run(out,"a b",code=7).stdout=="2\na b\n"
    total+=1
    for opt in ["-O0","-O2"]:
        run("./nixc","build","bootstrap/tokenizer.nx",opt,"-o",out)
        assert run(out,code=2).stdout.startswith("usage")
        assert run(out,Path(d)/"not_here",code=1).stdout=="open failed\n"
        total+=2
        src.write_text('let x = 1.5e-2; // skip\nprint(x >= 0);')
        assert run(out,src).stdout=="keyword let\nidentifier x\nsymbol =\nnumber 1.5e-2\nsymbol ;\nkeyword print\nsymbol (\nidentifier x\nsymbol >=\nnumber 0\nsymbol )\nsymbol ;\n"
        total+=1
        for data,err in [(b'"oops',"unterminated"),(b'@',"invalid byte"),(b'a\0b',"unexpected NUL"),(b' '*65537,"exceeds")]:
            src.write_bytes(data)
            assert err in run(out,src,code=1).stdout
            total+=1
        src.write_bytes(b'')
        assert run(out,src).stdout==""
        total+=1
        tokens=run(out,"bootstrap/tokenizer.nx").stdout.splitlines()
        assert tokens[:3]==['keyword import','quoted "../std/result.nx"','symbol ;']
        assert tokens[-4:]==['identifier run','symbol (','symbol )','symbol ;']
        total+=1
    src.write_text("let x = 1;\nprint(unknown);")
    err=run("./nixc","check",src,code=1).stderr
    assert ":2:7:" in err and "print(unknown);" in err and "^" in err
    total+=1
    for text,expected in [
        (Path("examples/flow.nx").read_text(),"10\nactive\n1\n3\n3.5"),
        ('let a:int[]=vector(0);for i in range(0,1000){push(a,(int)i);}print(a[888]);print(pop(a));print(len(a));',"888\n999\n999"),
        ('let a:double[]=vector(1);push(a,2.0);push(a,3.0);a[1]=7.5;print(a[0]+pop(a));',"9.5"),
        ('let v:bool[]=vector(0);push(v,true);push(v,false);print(v[1]);print(pop(v));print(pop(v));',"false\nfalse\ntrue"),
        ('let v:unsigned char[]=vector(1);for i in range(1,100){push(v,(unsigned char)i);}print(v[98]);',"99"),
        ('let n=4;for i in range(0,n){n=0;print(i);}for j in range(2,1){print(9);}',"0\n1\n2\n3"),
        ('for i in range(-2,1){for j in range(1,3){if j==1{continue;}print(i*j);}}',"-4\n-2\n0"),
        ('function truth(x:bool):int{switch x{case true:{return 1;}case false:{return 0;}}}print(truth(false));',"0"),
        ('let x:int=-1;switch x{case -1:{print(1);}default:{print(0);}}',"1"),
        ('let x:unsigned char=255;switch x{case 0xff:{print(55);}}',"55"),
        ('struct A{x:int;}struct B{x:int;}function A.get(s:A):int{return s.x;}function B.get(s:B):int{return s.x+1;}let a=A(1);let b=B(1);print(a.get());print(b.get());',"1\n2"),
        ('function f(a:int):int{return a;}function f():int{return f(9);}print(f());',"9"),
        ('function pick<A,B>(x:A,y:B):B{return y;}print(pick<int,string>(2,"yes"));',"yes"),
        ('function foo<T,U>(x:T):U{return (U)x;}function bar<A,B>(x:A):B{return foo<A,B>(x);}print(bar<int,double>(4));',"4"),
        ('function f():int{for i in range(0,10){let a:int[]=vector(1);push(a,3);if i==0{continue;}return pop(a);}return 0;}print(f());',"3")]:
        src.write_text(text)
        for option in ["-O0","-O2"]:
            run("./nixc","build",src,option,"-o",out)
            assert run(out).stdout==expected+"\n",text
            total+=1
    for text in ['for i in range(0,2){i=1;}','print(missing());','for i in range(0.5,2.0){}',
        'for i in range(0,2){}print(i);','switch 1{case 1:{} case 0x1:{}}',
        'switch true{case false:{}}','enum X{A,B}switch X.A{case X.B:{}}',
        'switch 1{default:{} case 1:{}}','switch 1{case 1:{break;}}','switch "x"{default:{}}',
        'let x=2;switch x{case x:{}}','struct A{x:int;}function A.m(x:int):int{return x;}',
        'struct A{x:int;}let a=A(1);print(a.m());','let x=1;print(x.m());',
        'function f(a:int):int{return a;}function f(a:double):double{return a;}',
        'let a:int[]=vector(1);push(a,true);','let a:int[]=vector(1);let b=slice(a,0,0);',
        'let a:int[]=vector(1);unsafe{let p=&a[0];}','let a:int[2]=[];pop(a);',
        'function a<T,T>(v:T):T{return v;}','function f<T,U>(v:T):U{return (U)v;}print(f<int>(2));']:
        src.write_text(text)
        assert ': error:' in run("./nixc","check",src,code=1).stderr,text
        total+=1
    for text in ["let v:int[]=vector(0);print(pop(v));","let v:int[]=vector(100);print(v[0]);",
                 "let v:int[]=vector(1);push(v,1);pop(v);v[0]=1;","let v:int[]=vector(-1);"]:
        compile_text(text)
        run(out,code=101)
        total+=1
    for target in ['x86_64','aarch64','armv7','riscv64']:
        for sample in ['bootstrap/expression.nx','examples/flow.nx']:
            run("./nixc","obj",sample,"--target",target,"-o",obj)
            assert obj.read_bytes()[:4]==b"\x7fELF"
            total+=1
    import random
    for opt in ["-O0","-O2"]:
        run("./nixc","build","bootstrap/expression.nx",opt,"-o",out)
        for expr,expected in [('2+3*4',14),('20-3-4',13),('100/3%5',3),('(100-20)*(5+3)',640),
                              ('(0-7)/2',-3),(' 1 + 4 ',5),('+'.join(['1']*512),512)]:
            assert run(out,expr).stdout==str(expected)+"\n"
            total+=1
        for bad in ['','(','1+','1 2','3(2)','1/0','3%0','(1+2','1+2)','1@2','9223372036854775808']:
            assert run(out,bad,code=1).stdout
            total+=1
        assert run(out,'2+3*4','--ast').stdout=='node\n0\ninteger\n2\nnode\n1\ninteger\n3\nnode\n2\ninteger\n4\nnode\n3\nmultiply\n1\n2\nnode\n4\nadd\n0\n3\nresult\n14\n'
        total+=1
        rng=random.Random(17)
        for _ in range(48):
            a,b,c,e=[rng.randrange(100) for _ in range(4)]
            expr=f'({a} - {b}) * {c} + {e}'
            assert int(run(out,expr).stdout)==(a-b)*c+e
            total+=1
    for text,expected in [
        (Path('examples/systems.nx').read_text(),'5\n5\n1\n42\n2\n52\ndone'),
        ('function f():int {let x=2;defer print(x);x=3;defer print(x);return 4;}print(f());','3\n2\n4'),
        ('function f(x:int):void {print(x);}defer f(2);defer f(4);','4\n2'),
        ('function f():void{defer print(1);if true{defer print(2);return;}}f();','2\n1'),
        ('for i in range(0,5){defer print(i);if i==0{continue;}if i==2{break;}print(8);}','0\n8\n1\n2'),
        ('let a=1;defer print(a);if true{let a=2;defer print(a);}','2\n1'),
        ('unsafe{externa();} function externa():void{defer print("done");}','done'),
        ('extern function abs(v:int):int;unsafe{print(abs(-45));}','45'),
        ('extern function strlen(s:string):size_t;unsafe{print(strlen("hello"));}','5'),
        ('extern function puts(s:string):int;unsafe{defer puts("bye");print("hello");}','hello\nbye'),
        ('global const K:int=5;static let n:int=2;function f():int{n=n+K;return n;}print(f());print(f());','7\n12'),
        ('global const LABEL:string="text";global const FACTOR:double=2.5;print(LABEL);print(FACTOR);','text\n2.5'),
        ('global const K:int=1;function f(K:int):int{return K;}print(f(42));print(K);','42\n1'),
        ('callback Unary(x:int):int;function a(x:int):int{return x+1;}function b(x:int):int{return x-1;}let f=Unary(a);print(invoke(f,2));f=Unary(b);print(invoke(f,2));','3\n1'),
        ('callback Handler(x:int):void;function report(x:int):void{print(x);}invoke(Handler(report),12);','12'),
        ('packed struct H{b:unsigned char;i:int;}let a=H(1,2);a.i=40;print(a.i);print(alignof(H));print(sizeof(H));','40\n1\n5'),
        ('let v:uint64_t=0;v=with_bits(v,0,64,18446744073709551615);print(bits(v,0,64));print(bits(v,63,1));','18446744073709551615\n1'),
        ('let v:unsigned char=255;print(with_bits(v,2,3,0));print(v);','227\n255')]:
        src.write_text(text)
        for option in ['-O0','-O2']:
            run('./nixc','build',src,option,'-o',out)
            assert run(out).stdout==expected+'\n',text
            total+=1
    for text in ['extern function puts(s:string):int;puts("hi");',
        'extern function abs(x:int):int;defer abs(3);',
        'extern function strlen(s:string):int;',
        'extern function f(x:unsigned char):int;',
        'extern function f(x:int):int;extern function f():int;',
        'callback F(x:int):int;function foo(x:double):int{return 1;}let f=F(foo);',
        'callback F(x:int):void;function foo(x:int):int{return x;}let f=F(foo);',
        'callback F(x:int):int;function foo(x:int):int{return x;}invoke(F(foo),true);',
        'callback F(x:int):int;function foo(x:int):int{return x;}invoke(F(foo));',
        'invoke(1,2);','global const X:int=2;X=3;','global const X:int=3000000000;',
        'global const X:int=1+2;','static let x:int=true;','defer 42;','defer print(unknown);',
        'packed enum X{A}','print(bits(1,0,1));','let x:unsigned int=0;print(with_bits(x,0,1));']:
        src.write_text(text)
        assert ': error:' in run('./nixc','check',src,code=1).stderr,text
        total+=1
    for call in ['bits(x,0,0)','bits(x,8,1)','bits(x,7,2)','with_bits(x,1,2,4)','bits(x,-1,1)']:
        compile_text('let x:unsigned char=1;print('+call+');')
        run(out,code=101)
        total+=1
    for target in ['x86_64','aarch64','armv7','riscv64']:
        for sample in ['bootstrap/mini.nx','examples/systems.nx','examples/callback.nx']:
            run('./nixc','obj',sample,'--target',target,'-o',obj)
            assert obj.read_bytes()[:4]==b'\x7fELF'
            total+=1
    mini=Path(d)/'mini'
    ir=Path(d)/'mini.ll'
    reference=Path(d)/'reference'
    for opt in ['-O0','-O2']:
        run('./nixc','obj','examples/callback.nx','--lib',opt,'-o',obj)
        run('cc','examples/callback.c',obj,'-o',out)
        assert run(out).stdout=='42\n'
        total+=1
        run('./nixc','build','bootstrap/mini.nx',opt,'-o',mini)
        for text in [Path('examples/mini.nx').read_text(),'print(1+2*3);','let a=5;let b=a*2;a=1;print(b);print(a);',
                     'print((9-45)*(6-2));','let tmp1=200;// skip\n print(tmp1+10);','print(9223372036854775807);','']:
            src.write_text(text)
            ir.write_text(run(mini,src).stdout)
            run('./ir-object',ir,obj)
            run('cc',obj,'-o',out)
            run('./nixc','build',src,'-o',reference)
            assert run(out).stdout==run(reference).stdout,text
            total+=1
        for text in ['let x=x;','let x=1;let x=2;','const x=1;x=2;','x=3;','print(missing);',
                     'print((1+2);','let x=1','print(2/);','print(9223372036854775808);','print(2+);']:
            src.write_text(text)
            assert 'define i32' not in run(mini,src,code=1).stdout
            total+=1
        src.write_text('print(9223372036854775807 + 1);')
        ir.write_text(run(mini,src).stdout)
        run('./ir-object',ir,obj)
        run('cc',obj,'-o',out)
        run(out,code=101)
        total+=1
    for text,expected in [(Path('examples/ownership.nx').read_text(),'50'),
        ('let a:int[]=alloc(2);a[1]=7;let b=move a;let c=move b;print(c[1]);','7'),
        ('let a=hashmap(4);map_put(a,1,7);let b=move a;print(map_get(b,1,0));','7'),
        ('for i in range(0,3){let x:int[]=vector(1);push(x,(int)i);let y=move x;defer print(pop(y));continue;}','0\n1\n2')]:
        compile_text(text)
        assert run(out).stdout==expected+'\n'
        total+=1
    for text,reason in [
        ('let x:int[]=alloc(4);let y=move x;print(x[0]);','use after move'),
        ('let x:int[]=vector(1);let y=move x;push(x,1);','use after move'),
        ('let x=hashmap(2);let y=move x;map_has(x,1);','use after move'),
        ('let x:int[]=alloc(4);let view=slice(x,0,2);let y=move x;print(view[0]);','slice'),
        ('let x:int[]=alloc(4);unsafe{let p=&x[0];}let y=move x;','address'),
        ('let x:int[]=alloc(4);if true{let y=move x;}','lexical block'),
        ('let x=2;let y=move x;','owned storage')]:
        src.write_text(text)
        assert reason in run('./nixc','check',src,code=1).stderr
        total+=1
    for opt in ['-O0','-O2']:
        run('./nixc','build','bootstrap/mini.nx',opt,'-o',mini)
        for text in [
            Path('examples/mini_control.nx').read_text(),
            'print(2/3);print(-7%2);print(-7/2);',
            'print(~0);print(5 ^ 3 | 8);print(14 & 7);print(1 << 2+1);print(-8 >> 2);',
            'print(false && (1/0==0));print(true || (1/0==0));',
            'print(2>=2 && (1<0 || 2*2==4));print(!false);',
            'let i=0;while i<3 {let j=0;while j<2 {print(i*10+j);j=j+1;}i=i+1;}',
            'let x=7;if true {let x=5;print(x);}print(x);',
            'let ok:bool=true;while ok {ok=false;}print(ok);',
            'function v():long long{return 42;}function f(x:long long):long long{if x>0{return v();}else{return 0;}}print(f(2));',
            'print(-9223372036854775808);',
            'let b=false; if !b {b=true;} else {b=false;} print(b);',
            'let a=2;print(a+3*4>>1 & 7 ^ 1 | 2);']:
            src.write_text(text)
            ir.write_text(run(mini,src).stdout)
            run('./ir-object',ir,obj)
            run('cc',obj,'-o',out)
            run('./nixc','build',src,opt,'-o',reference)
            assert run(out).stdout==run(reference).stdout,text
            total+=1
        for text in ['if true {let x=1;}print(x);','let b:bool=1;','if 1 {}','print(1+false);',
                     'let a=true;a=1;','while false {','print(1 || true);','print(true<false);',
                     'function f():long long{if true{return 1;}}','return 2;',
                     'function f():long long{return 3;}print(f(1));','print(unknown(1));',
                     'function f(x:long long,x:long long):long long{return x;}',
                     'print('+'('*120+'1'+')'*120+');','let x=1;while true {const y=1;y=3;}']:
            src.write_text(text)
            assert 'define ' not in run(mini,src,code=1).stdout,text
            total+=1
        for expr in ['1/0','-9223372036854775808%-1','1<<64','1>>-1','-9223372036854775808/-1']:
            src.write_text('print('+expr+');')
            ir.write_text(run(mini,src).stdout)
            run('./ir-object',ir,obj)
            run('cc',obj,'-o',out)
            run(out,code=101)
            total+=1
        for target,machine in [('x86_64',62),('aarch64',183),('armv7',40),('riscv64',243)]:
            run('./nixc','obj','examples/freestanding.nx','--freestanding','--target',target,opt,'-o',obj)
            assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
            assert not run('nm','-u',obj).stdout.strip()
            total+=1
        run('./nixc','obj','examples/allocator.nx','--freestanding','--custom-allocator',opt,'-o',obj)
        run('cc','examples/allocator.c',obj,'-o',out)
        assert run(out).stdout=='42 1 1 1\n'
        total+=1
    run('./nixc','ir','examples/allocator.nx','--lib','--custom-allocator','-o',ir)
    assert '@nix_rt_calloc' in ir.read_text() and '@calloc(' not in ir.read_text()
    total+=1
    for body in ['print(1);','let a:int[]=alloc(3);','print("hello");']:
        src.write_text('function test():void{'+body+'}')
        assert 'hosted symbol' in run('./nixc','check',src,'--freestanding',code=1).stderr
        total+=1
    compile_text('let a:int[]=alloc(3);if true {let s=slice(a,0,2);s[0]=42;}let b=move a;print(b[0]);')
    assert run(out).stdout=='42\n'
    total+=1
    src.write_text('let a:int[]=alloc(3);if true {let s=slice(a,0,2);unsafe{let p=&s[0];}}let b=move a;')
    assert 'address' in run('./nixc','check',src,code=1).stderr
    total+=1
    for opt in ['-O0','-O2']:
        run('./nixc','build','bootstrap/mini.nx',opt,'-o',mini)
        for text,expected in [
            ('let s="XYZ";print(s[1]);','89'),
            (Path('examples/mini_types.nx').read_text(),'total\n25\ntrue\n15'),
            ('function greet(s:string):string{return s;} let s=greet("hello");print(s);print(len(s));print(s=="hello");','hello\n5\ntrue'),
            ('let a:int[3]=[1];a[2]=a[0]+4;print(a[1]);print(a[2]);print(len(a));','0\n5\n3'),
            ('let b:bool[2]=[false,true];print(!b[0] && b[1]);','true'),
            ('let a:unsigned int=4000000000;print(a/2);print(a>3);print(~a);','2000000000\ntrue\n294967295'),
            ('let a:int=-2147483648;print(a);print(a>>31);','-2147483648\n-1'),
            ('function f(a:int,b:int):int{return a+b;}print(f(f(1,2),f(3,4)));','10'),
            ('function f():int{return 2+3*4;}print(f());','14'),
            ('let s="{} // ";s="a";print(s!="b");','true'),
            ('struct P {x:int;y:bool;}let p=P(1,false);p.x=3;p.y=true;print(p.x);print(p.y);','3\ntrue'),
            ('let i=0;while i<3 {let a:int[2]=[1];print(a[1]);a[1]=5;i=i+1;}','0\n0\n0'),
            ('function ok(x:bool):bool{return !x;}print(ok(false));','true')]:
            src.write_text(text)
            ir.write_text(run(mini,src).stdout)
            run('./ir-object',ir,obj)
            run('cc',obj,'-o',out)
            run('./nixc','build',src,opt,'-o',reference)
            assert run(out).stdout==run(reference).stdout==expected+'\n',text
            total+=1
        for text in ['let x=2;print(x[1]);','let x=1;print(x.y);','let s="text";s[0]=1;',
                     'let x:int=2147483648;' ,'let x:unsigned int=-1;','let x:int="str";',
                     'function f(x:bool):int{return x;}','print(x(2));function x(a:int):int{return a;}',
                     'function x(a:int):int{return a;}print(x(false));','let a:int[0]=[];',
                     'const a:int[1]=[1];a[0]=3;','let a:int[2]=[1,2,3];',
                     'let x:int[1]=[];print(x[true]);','print("unclosed);','print("x"+1);',
                     'struct A{x:int;x:int;}','struct A{x:int;}let a=A(1);print(a.y);',
                     'struct A{x:int;}const p=A(1);p.x=2;','let a:int=1;let b:unsigned int=2;print(a+b);',
                     'function f():int{return 1;}function f():int{return 2;}',
                     'import "../bad.nx";','import "not_found.nx";']:
            src.write_text(text)
            assert 'define ' not in run(mini,src,code=1).stdout,text
            total+=1
        for text in ['let s="abc";print(s[3]);','let a:int[1]=[1];print(a[-1]);' ,'let a:int[1]=[];a[1]=1;',
                     'let a:int=2147483647;print(a+1);','let x:int=1;print(x<<32);',
                     'let x:unsigned int=0;print(x-1);','let x:int=-2147483648;print(x/-1);']:
            src.write_text(text)
            ir.write_text(run(mini,src).stdout)
            run('./ir-object',ir,obj)
            run('cc',obj,'-o',out)
            run(out,code=101)
            total+=1
    for text in ['let a:int[2]=[1,2];borrow_mut a as b{b[0]=42;}print(a[0]);',
                 'let a:int[]=alloc(2);a[1]=42;borrow a as b{print(b[1]);}',
                 'let a:int[]=alloc(2);borrow_mut a as b{let s=slice(b,0,2);s[0]=42;}let c=move a;print(c[0]);',
                 'struct Text{value:string;}let text=Text(concat("4","2"));print(text.value);']:
        compile_text(text)
        assert run(out).stdout=='42\n'
        total+=1
    for text in ['let a:int[2]=[];borrow a as b{b[0]=1;}',
                 'let a:int[2]=[];borrow_mut a as b{print(a[0]);}',
                 'let a:int[2]=[];let s=slice(a,0,2);borrow_mut a as b{print(s[0]);}',
                 'let a:int[]=alloc(2);unsafe{let p=&a[0];}borrow a as b{}',
                 'let a:int[2]=[];borrow a as b{a[0]=1;}',
                 'let a:int[2]=[];borrow a as b{let s=slice(b,0,1);s[0]=3;}']:
        src.write_text(text)
        run('./nixc','check',src,code=1)
        total+=1
    dep=Path(d)/'dep.nx'
    util=Path(d)/'util.nx'
    dep.write_text('function twice(x:int):int{return x*2;}')
    util.write_text('import "dep.nx";function four(x:int):int{return twice(twice(x));}')
    src.write_text('import "dep.nx";import "util.nx";print(four(3));')
    for sample,expected in [(src,'12'),('examples/mini_import.nx','true')]:
        ir.write_text(run(mini,sample).stdout)
        run('./ir-object',ir,obj)
        run('cc',obj,'-o',out)
        run('./nixc','build',sample,'-o',reference)
        assert run(out).stdout==run(reference).stdout==expected+'\n'
        total+=1
    for invalid in ['import "util.nx";','print(9);']:
        dep.write_text(invalid)
        run(mini,src,code=1)
        total+=1
    run('./nixc','obj','baremetal/kernel.nx','--freestanding','-O0','-o',obj)
    start=Path(d)/'start.o'
    run('cc','-m64','-c','baremetal/start.S','-o',start)
    run('ld','-T','baremetal/image.ld',start,obj,'-o',out)
    elf=out.read_bytes()
    assert int.from_bytes(elf[24:32],'little')==0x100000 and not run('nm','-u',out).stdout.strip()
    total+=1
    harness=Path(d)/'check.c'
    harness.write_text('extern int nx_kernel(void);int main(void){return nx_kernel()!=36;}')
    run('cc',harness,obj,'-o',out)
    run(out)
    total+=1
    driver='./nxc'
    built=Path(d)/'compiled output'
    def native(text,opt='-O2'):
        src.write_text(text)
        built.unlink(missing_ok=True)
        run(driver,'build',src,opt,'-o',built)
    def compare(text,opt):
        native(text,opt)
        run('./nixc','build',src,opt,'-o',reference)
        actual=run(built).stdout
        expected=run(reference).stdout
        assert actual==expected,(text,actual,expected)
    cases=[
        Path('examples/'+name+'.nx').read_text() for name in
        ('mini_numbers','mini_memory','mini_control','mini_types','mini')]
    cases += [
        'let x:float=1.1;let y=2.3e-4;print(x);print(y);print((short)-1.4);',
        'let x:double=2.0;print(x+1.5);print(x/2.0);print(-x);print(x>=1.0);',
        'let x:int=5;print((float)x/2.0f);print((bool)0.0);print((int)true);',
        'let u:uint64_t=18446744073709551615;print(u>>63);print(~u);',
        'let a:short[3]=[1,-2,3];print(a[0]+a[2]);print(a[1]);',
        'let x:unsigned char=7;print(x*2);print(x<<3);print(~x);',
        'let f:float[2]=[0.5,2.0];print(f[0]*f[1]);',
        'let s:int=9;unsafe{let p=&s;*p=*p*2;}print(s);',
        'let a:short[2]=[9,7];unsafe{let p:short* = &a[1];*p=*p+3;}print(a[1]);',
        'let a:unsigned char[]=alloc(6);a[2]=255;print(a[2]);print(a[1]);print(len(a));',
        'let y:double[]=vector(0);push(y,1.5);push(y,2.5);print(pop(y));print(y[0]);',
        'let v:int[]=vector(1);push(v,8);push(v,pop(v));print(pop(v));',
        'let v:bool[]=vector(1);push(v,true);push(v,false);print(v[0]);print(pop(v));',
        'let a:long[]=vector(0);let i=0;while i<1000{push(a,i);i=i+1;}print(len(a));print(a[999]);',
        'function f(x:int):int{let a:int[]=alloc(2);if x>0{let b:int[]=vector(1);push(b,x);return pop(b);}return a[1];}print(f(42));print(f(0));',
        'let i=0;while i<50{let b:int[]=alloc(2);b[0]=1;i=i+1;}print(i);',
        'let k:int=7;unsafe{let p:int* = &k;unsafe{*p=10;}}print(k);',
        'function add(x:unsigned short,y:unsigned short):unsigned short{return x+y;}print(add(32000,32000));',
        'print((signed char)-128.5);print((unsigned char)-0.25);print((int)2147483647.9);']
    for typ,bits,signed in [('char',8,True),('unsigned char',8,False),('short',16,True),
        ('unsigned short int',16,False),('int',32,True),('unsigned int',32,False),
        ('long',64,True),('unsigned long long',64,False),('size_t',64,False),
        ('int8_t',8,True),('uint16_t',16,False),('int32_t',32,True),('uint64_t',64,False)]:
        lo=-(2**(bits-1)) if signed else 0
        hi=2**(bits-int(signed))-1
        cases.append(f'let low:{typ}={lo};const high:{typ}={hi};print(low);print(high);print(high>low);')
    for opt in ['-O0','-O2']:
        for text in cases:
            compare(text,opt)
            total+=1
        for text in ['let a:short=32767;print(a+1);','let a:uint8_t=255;print(a+1);',
            'let a:int8_t=-128;print(a/-1);','let a:uint64_t=18446744073709551615;print(a+1);',
            'print((unsigned char)-1);','print((int8_t)128);','print((short)32768.0);',
            'print((unsigned int)-1.0);','print((int)(0.0/0.0));','print((int)(1.0/0.0));',
            'let a:int[]=alloc(0);','let a:int[]=alloc(-1);','let a:int[]=alloc(2);print(a[2]);',
            'let v:int[]=vector(2);print(pop(v));','let v:short[]=vector(8);print(v[0]);',
            'let v:short[]=vector(67108865);','let a:int[2]=[];unsafe{let p=&a[2];}']:
            native(text,opt)
            run(built,code=101)
            total+=1
    for text in ['print(1e500);','let n:float=1e40;','print(3.5e38f);','print(1.8e308);','let x:int8_t=128;','let x:unsigned short=65536;','let x:unsigned long=18446744073709551616;',
        'let x:float=2.0;print(x%2.0);','print((string)1);','print((int)"x");','print(1e+);',
        'let x=2;let p=&x;','let x=2;unsafe{let p=&x;}print(*p);','let x=2;unsafe{let p:int* = &x;}',
        'let a:int[]=vector(1);unsafe{let p=&a[0];}','const a:int[]=alloc(2);a[0]=1;',
        'let x=2;unsafe{let p=&x;print(p);}','const x=1;unsafe{let p=&x;}',
        'let v:int[]=vector(1);push(v,true);','let a:int[]=alloc(2);push(a,4);','let a:int[1]=[1];print(pop(a));',
        'let x:short=3;let y:int=5;print(x+y);','let a:float=1.0;print(a<<1);','if true {let x=1;']:
        src.write_text(text)
        p=run(driver,'check',src,code=1)
        assert ': error:' in p.stdout,(text,p)
        total+=1
    dep.write_text('// comment\n\nfunction f():int {\n    return absent;\n}\n')
    src.write_text('import "dep.nx";\nprint(f());')
    for compiler,flag in [(driver,'check'),(mini,'--check')]:
        p=run(compiler,flag,src,code=1)
        assert 'dep.nx:4:12: error: undefined variable' in p.stdout and 'return absent;' in p.stdout
        total+=1
    for target,machine in [('x86_64',62),('aarch64',183),('riscv64',243)]:
        for name in ('mini_numbers','mini_memory','mini_import'):
            obj.unlink(missing_ok=True)
            run(driver,'obj','examples/'+name+'.nx','--target',target,'-o',obj)
            assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
            total+=1
    src.write_text('let x:char=255;print(x);')
    run(driver,'check',src,code=1)
    for arch in ['aarch64','riscv64']:
        obj.unlink(missing_ok=True)
        run(driver,'obj',src,'--target',arch,'-o',obj)
        total+=1
    obj.write_text('unchanged')
    run(driver,'build','examples/mini.nx','-o',obj,code=1)
    assert obj.read_text()=='unchanged'
    total+=1
    obj.unlink()
    run(driver,'asm','examples/mini_memory.nx','-o',obj)
    assert 'main' in obj.read_text()
    total+=1
    assert run(driver,'ir','examples/mini_memory.nx').stdout==run(mini,'--emit-ir','examples/mini_memory.nx').stdout
    assert 'while@' in run(driver,'ast','examples/mini_memory.nx').stdout
    assert run(driver,'check','examples/mini_import.nx').stdout==''
    total+=3
    # The hybrid links three functions compiled by nxc itself.
    hybrid='./nxc-hybrid'
    rules=Path('bootstrap/rules.o')
    exports=run('nm',rules).stdout
    imports=run('nm','-u','bootstrap/hybrid.o').stdout
    for name in ['mini_precedence','mini_scalar_width','mini_binary_class']:
        assert ' T '+name in exports and ' U '+name in imports
        total+=1
    assert ' T main' not in exports
    obj.unlink(missing_ok=True)
    run(hybrid,'lib','bootstrap/rules.nx','-o',obj)
    assert obj.read_bytes()==rules.read_bytes()
    total+=1
    for example in ['mini_packages','mini_cleanup','mini_maps','mini_memory','mini_numbers','mini_types','mini_control']:
        sample='examples/'+example+'.nx'
        assert run(hybrid,'ir',sample).stdout==run(driver,'ir',sample).stdout
        run('./nixc','build',sample,'-o',reference)
        expected=run(reference).stdout
        for compiler in (driver,hybrid):
            built.unlink(missing_ok=True)
            run(compiler,'build',sample,'-o',built)
            assert run(built).stdout==expected
            total+=1
    for target,machine in [('x86_64',62),('aarch64',183),('riscv64',243)]:
        for example in ['mini_packages','mini_cleanup','mini_maps']:
            obj.unlink(missing_ok=True)
            run(driver,'obj','examples/'+example+'.nx','--target',target,'-o',obj)
            assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
            total+=1
    for opt in ['-O0','-O2']:
        for text in [
            'let i=0;defer print(9);while i<4{let a:int[]=alloc(2);defer print(i);i=i+1;if i==1{defer print(5);continue;}if i==3{break;}print(8);}',
            'let i=0;while i<2{defer print(i);let j=0;while j<3{j=j+1;defer print(j);if j<2{continue;}break;}i=i+1;}',
            'let i=0;while i<4{i=i+1;defer print(i);switch i{case 1:{continue;}case 3:{break;}default:{print(99);}}}',
            'let m=hashmap(1);print(map_put(m,-5,2));map_put(m,-5,0);print(map_has(m,-5));print(map_get(m,-5,-1));print(map_has(m,0));',
            'let m=hashmap(2);print(map_put(m,1,3));print(map_put(m,3,7));print(map_put(m,5,9));print(map_get(m,3,0));',
            'let a=hashmap(4);map_put(a,1,7);let b=move a;print(map_get(b,1,0));',
            'let a:int[]=alloc(2);a[1]=7;let b=move a;let c=move b;print(c[1]);',
            'let x:int[]=vector(1);push(x,7);let y=move x;defer print(pop(y));',
            'let i=0;while i<4{let m=hashmap(3);map_put(m,i,i+1);defer print(map_get(m,i,0));i=i+1;}',
            'function f(x:int):void {print(x);}defer f(2);defer f(4);',
            'function f():void{defer print(1);if true{defer print(2);return;}}f();',
            'function show(s:string):void {print(s);}let s="first";defer show(s);s="second";defer print(s);',
            'function f(n:int):int{defer print(n);n=n+1;return n;}print(f(41));',
            'let x:double=1.5;defer print(x);x=3.0;defer print(x);',
            'let x:bool=true;switch x {case false:{print(1);}case true:{print(2);}}',
            'let x:int=-5;switch x {case -1,-5:{defer print(10);}default:{print(1);}}',
            'let i=0;while i<3 {switch i{case 0:{print(0);}case 2:{print(2);}}i=i+1;}',
            'function f(x:bool):int{switch x{case true:{return 1;}case false:{return 2;}}}print(f(false));',
            'function id<T>(v:T):T{return v;}print(id<int>(8));print(id<double>(0.5));print(id<bool>(false));',
            'function change<A,B>(x:A):B{return (B)x;}print(change<double,int>(9.75));',
            'function fact<T>(n:T):T{if n<=1{return 1;}return n*fact<T>(n-1);}print(fact<int>(6));',
            'function caller(x:int):int{return id<int>(x);}function id<T>(a:T):T{return a;}print(caller(7));',
            'function show<T>(x:T):void{print(x);}defer show<int>(3);show<int>(8);',
            'function f<T>(x:T):T{let temp:T=x;return temp;}print(f<int>(8));print(f<int>(9));'
        ]:
            compare(text,opt)
            total+=1
        for cap in ['0','-1','33554433']:
            native('let m=hashmap('+cap+');',opt)
            run(built,code=101)
            total+=1
    for text in [
        'continue;','break;','function map_put():void{}',
        'let m=hashmap(2);print(m);','let m=hashmap(1);print(m[0]);','let m=hashmap(1);map_put(m,1,"bad");',
        'let m=hashmap(1);print(map_get(m,1));','let m=hashmap(1);let a=move m;map_put(m,0,1);',
        'let a:int[]=alloc(1);let b=move a;print(a[0]);',
        'let a:int[]=alloc(1);unsafe{let p=&a[0];}let b=move a;',
        'let a:int[]=alloc(1);if true{let b=move a;}',
        'let a=3;let b=move a;','let v:int[]=vector(1);let b=move v;push(v,1);',
        'switch 1{case 1:{}case 01:{}}','switch true{case false:{}}','switch 0{default:{}case 1:{}}',
        'switch "x"{default:{}}','switch 3{}','switch 1{case 2.5:{}}','switch true{case 1:{}}',
        'defer 3;','defer print(missing);','function f():int{return 2;}defer f();',
        'function f():void{return 2;}','function f():void{}print(f());',
        'function id<T>(x:T):T{return x;}print(id<int,double>(1));',
        'function id<T>(x:T):T{return x;}print(id(1));',
        'function f<T,T>(x:T):T{return x;}','function f<T>(x:T):T{return x+1;}print(f<bool>(true));',
        'import "pkg:..";','import "pkg:missing";','import "/abs.nx";']:
        src.write_text(text)
        assert ': error:' in run(driver,'check',src,code=1).stdout,text
        total+=1
    module=Path(d)/'packages'/'demo'
    module.mkdir(parents=True)
    (module/'main.nx').write_text('import "../../sub/helper.nx";function result():int{return helper();}')
    sub=Path(d)/'sub'
    sub.mkdir()
    helper=sub/'helper.nx'
    helper.write_text('function helper():int{return 42;}')
    compare('import "pkg:demo";import "sub/./helper.nx";print(result());','-O2')
    total+=1
    helper.write_text('import "../packages/demo/main.nx";')
    assert 'import cycle' in run(driver,'check',src,code=1).stdout
    total+=1
    helper.write_text('// line 1\nfunction helper():int{return missing;}')
    assert 'sub/helper.nx:2:' in run(driver,'check',src,code=1).stdout
    total+=1
    src.write_text('let a:int=7;print(a*2);')
    text=run(driver,'tir',src).stdout
    assert 'i32' in text and ' * 2' in text and 'llvm.' not in text
    total+=1
    # Build the scanner with both drivers and compare the resulting ELF objects.
    lexer_obj=Path("bootstrap/lexer.o")
    exports=run('nm',lexer_obj).stdout
    imports=run('nm','-u','bootstrap/hybrid.o').stdout
    for name in ['mini_scan_end','mini_scan_space','mini_scan_escape']:
        assert ' T '+name in exports and ' U '+name in imports
        total+=1
    obj.unlink(missing_ok=True)
    run(hybrid,'lib','bootstrap/lexer.nx','-o',obj)
    assert obj.read_bytes()==lexer_obj.read_bytes()
    total+=1
    for name in ['mini_states','mini_text','mini_copy']:
        sample='examples/'+name+'.nx'
        assert run(hybrid,'ir',sample).stdout==run(driver,'ir',sample).stdout
        for arch,machine in [('x86_64',62),('aarch64',183),('riscv64',243)]:
            obj.unlink(missing_ok=True)
            run(driver,'obj',sample,'--target',arch,'-o',obj)
            assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
            total+=1
    cases=[
        Path('examples/mini_states.nx').read_text(),Path('examples/mini_text.nx').read_text(),
        r"""print('A');print('\n');print('\r');print('\t');print('\0');print('\'');print('\\');""",
        r'''print("quote: \" slash: \\");print(len("a\tb"));print("سلام");''',
        '''let c:unsigned char='x';switch c{case 'x':{print(1);}default:{print(2);}}''',
        'print(.25);print(1.0e2);print(0.5f);',
        'for i in range(-2,3) {print(i);}for j in range(5,0){print(9);}',
        'let stop=3;for i in range(0,stop){stop=0;print(i);}',
        'for i in range(0,3){defer print(i);for j in range(0,3){defer print(j);if j==0 {continue;}break;}}',
        'function f():int{for i in range(0,2){defer print(i);return 5;}return 0;}print(f());',
        'let v:int[]=vector(1);for i in range(0,10){push(v,(int)i);}print(v[9]);',
        'enum E{A,B,C} struct S{e:E;}let s=S(E.C);print(s.e);s.e=E.B;print(s.e==E.B);',
        'enum Action{Keep,Drop} function act(a:Action):Action{return a;}const a=act(Action.Drop);print(a!=Action.Keep);',
        'enum E{A,B,C}switch E.A{case E.A,E.B:{print(1);}default:{print(2);}}',
        'let a=concat("abc","def");print(substr(a,1,5));print(len(concat(a,"!")));',
        'let a:unsigned char[4]=[65,66,67,68];let s=slice(a,1,3);print(bytes_text(s));print(len(s));',
        'let a:unsigned char[]=alloc(3);let s=slice(a,0,2);s[0]=65;s[1]=66;print(bytes_text(s));',
        'let a:unsigned char[1]=[65];let s=slice(a,0,0);print(bytes_text(s));',
        'let s="";for i in range(0,100){s=concat(s,"x");}print(len(s));',
        'let x=concat("","");print(x=="");print(substr("abc",3,3));',
        'function copy(s:string):string{return concat(s,s);}print(copy("XY"));',
        'let s="hello";print(text_part(s,1,4,len(s)));print(text_byte(s,4,len(s)));print(text_join(s,2,s,3));',
        'enum E{A,B}print((int)E.B);print(0x10);print(0b101);']
    for opt in ['-O0','-O2']:
        for text in cases:
            compare(text,opt)
            total+=1
        for text in ['print(substr("abc",1,4));','print(substr("abc",-1,1));','print(substr("abc",2,1));',
                     'print(text_part("abc",0,3,2));','print(text_part("abc",2,1,3));',
                     'print(text_byte("abc",3,3));','print(text_byte("abc",-1,3));',
                     'let a:unsigned char[2]=[1,0];print(bytes_text(a));','print(arg(-1));','print(arg(1));',
                     'let a:unsigned char[]=alloc(2);let s=slice(a,1,3);',
                     'let a:unsigned char[1]=[1];let s=slice(a,1,1);print(s[0]);']:
            native(text,opt)
            run(built,code=101)
            total+=1
    for text in [r'''print('\q');''',r'''print('ab');''',r'''print('');''',r'''print("bad\0");''',
                 r'''print("oops\x");''','print("unterminated);',"print('x);","print('é');",
                 'for i in range(0,2){i=1;}','for i in range(1.0,2.0){}','for i in range(0,1){}print(i);',
                 'enum E{}','enum E{A,A}','enum E{A}enum F{A}print(E.A==F.A);','enum E{A}print(E.B);',
                 'enum E{A}let x:E=0;','enum E{A,B}switch E.A{case E.A:{}}','enum E{A}print(E.A+1);',
                 'enum E{A}enum F{B}switch E.A{case F.B:{}}','print(concat("abc",2));','print(len(42));','print(substr(1,2,3));','print(arg("x"));',
                 'print(text_part("abc",0,1));','print(text_byte("abc",0));','print(text_join("a",1,"b"));',
                 'print(text_byte(1,0,1));','function text_byte(s:string,i:int,n:int):int{return i;}',
                 'function text_part(s:string,a:int,b:int,n:int):string{return s;}',
                 'function text_join(a:string,na:int,b:string,nb:int):string{return a;}',
                 'let x:int[2]=[];read_file("abc",x);','const x:unsigned char[2]=[];read_file("abc",x);',
                 'let x:unsigned char[2]=[];const s=slice(x,0,1);s[0]=1;',
                 'let x:unsigned char[]=alloc(2);let s=slice(x,0,1);let b=move x;print(s[0]);']:
        src.write_text(text)
        for compiler in [driver,hybrid]:
            p=run(compiler,'check',src,code=1)
            assert ': error:' in p.stdout,text
            total+=1
    for text in ['function x():int{return argc();}', 'function x():string{return concat("a","b");}',
                 'function x():string{return text_part("abc",0,2,3);}',
                 'function x():string{return text_join("a",1,"b",1);}',
                 'function x():void{set_exit_code(1);}']:
        src.write_text(text)
        obj.unlink(missing_ok=True)
        run(driver,'lib',src,'-o',obj,code=1)
        assert not obj.exists()
        total+=1
    src.write_text('function x():unsigned char{return text_byte("abc",1,3);}')
    obj.unlink(missing_ok=True)
    run(driver,'lib',src,'-o',obj)
    assert obj.exists()
    total+=1
    library=Path(d)/'strings'
    library.mkdir()
    # The historical C seed predates inline CPU assembly. Compile the
    # scalar 0.122.0 oracle separately and exercise the real SIMD module
    # with all three current drivers against both independent answers.
    for module_name in ['text.nx','strings.nx','cpu.nx']:
        (library/module_name).write_bytes((Path('std')/module_name).read_bytes())
    scalar=Path(d)/'scalar'
    scalar.mkdir()
    (scalar/'text.nx').write_bytes(Path('std/text.nx').read_bytes())
    (scalar/'strings.nx').write_bytes(Path('tests/fixtures/legacy/strings.nx').read_bytes())
    sample=r'''import "strings/strings.nx";let s=trim_ascii("\t  hello  \n");print(starts_with(s,"he"));print(ends_with(s,"lo"));print(find_text(s,"ll"));print(find_text(s,"x"));print(find_text(s,""));print(trim_ascii("  ")=="");'''
    src.write_text(sample.replace('strings/strings.nx','scalar/strings.nx'))
    run('./nixc','build',src,'-O2','-o',reference)
    expected=run(reference).stdout
    assert expected.splitlines()==['true','true','2','-1','0','true']
    src.write_text(sample)
    for compiler in [driver,hybrid,'./nxc-self']:
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-O2','-o',built)
        assert run(built).stdout==expected
    total+=1
    inp=Path(d)/'in file'
    dest=Path(d)/'out file'
    reference_tokens=None
    for compiler in ['./nixc',driver,hybrid]:
        built.unlink(missing_ok=True)
        run(compiler,'build','bootstrap/scan.nx','-o',built)
        tokens=run(built,'bootstrap/lexer.nx').stdout
        if reference_tokens is None: reference_tokens=tokens
        assert tokens==reference_tokens and len(tokens.splitlines())>500
        inp.write_text('let x=3; // ignored\nprint(x);')
        assert run(built,inp).stdout.splitlines()==['let','x','=','3',';','print','(','x',')',';']
        inp.write_bytes(b'a\x00b')
        assert 'NUL' in run(built,inp,code=1).stdout
        total+=3
        built.unlink(missing_ok=True)
        run(compiler,'build','examples/mini_copy.nx','-o',built)
        run(built,code=2)
        for data in [b'',b'abc\x00\xff',bytes(range(256))*256]:
            inp.write_bytes(data)
            assert run(built,inp,dest).stdout==str(len(data))+'\n'
            assert dest.read_bytes()==data
            total+=1
        inp.write_bytes(b'x'*65537)
        run(built,inp,dest,code=1)
        assert dest.read_bytes()==data
        run(built,Path(d)/'no-file',dest,code=1)
        inp.write_bytes(b'x')
        run(built,inp,Path(d)/'none'/'file',code=1)
        total+=4
    trace=run(driver,'tir','examples/mini_states.nx').stdout
    assert 'range i' in trace and 'branch bool' in trace and 'Phase' in trace
    total+=1
    assert 'mini_expr_root' in run('nm','-u','bootstrap/hybrid.o').stdout
    total+=1
    for compiler in (driver,hybrid,'./nxc-self'):
        obj.unlink(missing_ok=True)
        run(compiler,'lib','bootstrap/parser.nx','-o',obj)
        assert obj.read_bytes()==Path('bootstrap/parser.o').read_bytes()
        total+=1
        for sample,expected in [
            ('examples/mini_records.nx','sample\n42\n2\n'),
            ('examples/mini_static.nx','40\n42\n2\n'),
            ('parse_demo.nx','42\n-9223372036854775808\n9223372036854775807\n2\n2\n1\n1\n1\n')]:
            built.unlink(missing_ok=True)
            run(compiler,'build',sample,'-o',built)
            assert run(built).stdout==expected
            total+=1
        for text in [
            'struct P{x:int;}struct Q{x:int;}let a:P=Q(2);',
            'struct P{x:int;}struct Q{p:P;}const a=Q(P(2));a.p.x=0;',
            'struct P{x:int;}let a=P(2);print(a.x.y);',
            'struct P{x:int;}print(P(1));',
            'struct P{x:int;}let a:P[]=alloc(1);',
            'struct P{x:int;}let a=P(2);print(a+a);',
            'static let x:int=1+2;', 'global const k:int=1;k=3;',
            'static let n:unsigned int=-1;', 'static let a:bool=1;',
            'static let i:int=2147483648;', 'static let a:int=0;static let a:int=0;',
            'extern function abs(v:int):int;print(abs(-1));',
            'extern function strlen(s:string):int;',
            'extern function f(x:unsigned char):int;',
            'print(1+);','print((3+4);','print(());','print(1 2);']:
            src.write_text(text)
            assert 'error:' in run(compiler,'check',src,code=1).stdout,text
            total+=1
        src.write_text('let x=0;\n'+'x=x+1;\n'*2500+'print(x);')
        run(compiler,'check',src)
        # 0.46 cap 1 MiB, raised to 4 MiB in 0.107. Exactly
        # at the cap is accepted, one byte over is rejected, and the
        # count is combined across imported modules.
        src.write_bytes(b'print(1);'+b' '*(4194304-9))
        run(compiler,'check',src)
        src.write_bytes(b'print(1);'+b' '*(4194305-9))
        assert '4 MiB' in run(compiler,'check',src,code=1).stdout
        lib=src.parent/'caplib.nx'
        lib.write_text('function capg():void{print(2);}\n'+' '*1600000)
        src.write_text('import "caplib.nx";\ncapg();\n'+' '*1600000)
        run(compiler,'check',src)
        lib.write_text('function capg():void{print(2);}\n'+' '*2400000)
        src.write_text('import "caplib.nx";\ncapg();\n'+' '*2400000)
        assert '4 MiB' in run(compiler,'check',src,code=1).stdout
        total+=5
        # 0.47: dense-input regression. Many declarations used to make
        # retained arena copies quadratic (300 KB of tiny functions
        # took 1.7 GB RSS in 0.46); these generated shapes must check
        # quickly, and the resource guard must reject over-budget
        # input with a located diagnostic instead of OOM.
        src.write_text(''.join(
            f'function df{i}(x:int):int{{let a=x+{i%97};if a>{i%89} {{return a;}} return x;}}\n'
            for i in range(2000))+'print(df0(1));\n')
        run(compiler,'check',src)
        src.write_text(''.join(f'static let dg{i}:int={i};\n' for i in range(3000))+'print(dg0);\n')
        run(compiler,'check',src)
        src.write_text(''.join(f'enum DE{i}{{A,B}}\n' for i in range(2000))+'print(1);\n')
        run(compiler,'check',src)
        # 0.48: dense compile time. String indexing/substr/len used
        # to emit strlen on the whole source/table per access, making
        # check quadratic (~13 s for this shape in 0.47, ~0.5 s now).
        # Loose bound: catches a quadratic regression without flaking
        # on a contended machine.
        src.write_text(''.join(
            f'function dt{i}(x:int):int{{let a=x+{i%97};let b=a*2;if b>{i%89} {{return b;}} return a;}}\n'
            for i in range(6000))+'print(dt0(1));\n')
        started=time.monotonic()
        run(compiler,'check',src)
        assert time.monotonic()-started<8,'dense check regressed toward quadratic'
        total+=1
        src.write_text('function big():int{let a=0;'+'a=a+1;'*400000+'return a;}print(big());\n')
        assert 'indexing token budget' in run(compiler,'check',src,code=1).stdout
        src.write_text('defer print(1);\n'*9000+'print(2);\n')
        assert 'per-function binding budget' in run(compiler,'check',src,code=1).stdout
        total+=5
print(total,"checks passed")
