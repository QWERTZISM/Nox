"""Core compiler checks, part 2 (0.85 split of tests/test.py).

Same harness and assertions as the second half of the former
2,115-line tests/test.py; part 1 stays in tests/test.py. The
Makefile runs both; combined check count is unchanged.
"""
from pathlib import Path
import tempfile, subprocess, resource, signal, time
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
total=0
def run(*args,code=0):
    p=subprocess.run(args,capture_output=True,text=True,timeout=60)
    assert p.returncode==code,(args,p.returncode,p.stderr)
    return p
with tempfile.TemporaryDirectory() as d:
    src=Path(d)/"test.nx"
    out=Path(d)/"program"
    obj=Path(d)/"math.o"
    built=Path(d)/'compiled output'
    driver='./nxc'
    hybrid='./nxc-hybrid'
    def compile_text(text):
        src.write_text(text)
        run("./nixc","build",src,"-o",out)
    reference=Path(d)/'reference'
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
    for target,machine in [('x86_64',62),('aarch64',183),('riscv64',243)]:
        obj.unlink(missing_ok=True)
        run('./nxc-self','obj','examples/mini_records.nx','--target',target,'-o',obj)
        assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
        total+=1
    for opt in ('-O0','-O2'):
        for text in [
            'print(20-5-3);print(20/(5-3));print(32>>2>>1);print(-(-2+1)*4);',
            'global const K:int=5;static let n:int=2;function f():int{n=n+K;return n;}print(f());print(f());',
            'global const S:string="value";static let f:float=-1.25;print(S);print(f);',
            'extern function abs(v:int):int;unsafe{print(abs(-42));}',
            'struct A{x:int;}struct B{a:A;}function make(x:int):B{return B(A(x));}let b=make(42);let a=b.a;print(a.x);']:
            compare(text,opt)
            total+=1
    for compiler in (driver,hybrid,'./nxc-self'):
        for sample,expected in [
            ('examples/mini_loans.nx','42\n42\n'),
            ('examples/mini_package.nx','42\n'),
            ('endian_demo.nx','305419896\n2018915346\ntrue\n')]:
            built.unlink(missing_ok=True)
            run(compiler,'build',sample,'-o',built)
            assert run(built).stdout==expected
            total+=1
        for text,expected in [
            ('function first():int{let p=later();return p.x;} struct P{x:int;}function later():P{return P(42);}print(first());','42'),
            ('let a:int[]=alloc(3);if true {let s=slice(a,0,2);s[0]=42;}let b=move a;print(b[0]);','42'),
            ('let a:int[3]=[2,40,4];borrow a as b{print(a[0]+b[1]);}','42'),
            ('function f():int{let x:int[]=alloc(2);borrow_mut x as v{v[0]=42;return v[0];}}print(f());','42'),
            ('let x:int[]=alloc(1);for i in range(0,3){borrow_mut x as y{y[0]=y[0]+1;continue;}}print(x[0]);','3'),
            ('let x:double[2]=[0.5,1.25];let y=slice(x,1,2);print(y[0]);','1.25'),
            ('let s="a";for i in range(0,17){s=concat(s,s);}print(len(s));print(substr(s,131070,131072));','131072\naa')]:
            src.write_text(text)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            assert run(built).stdout==expected+'\n'
            total+=1
        for text in [
            'let a:int[2]=[];borrow a as b{b[0]=1;}',
            'let a:int[2]=[];borrow a as b{a[0]=1;}',
            'let a:int[2]=[];borrow_mut a as b{print(a[0]);}',
            'let a:int[2]=[];borrow_mut a as b{print(len(a));}',
            'let a:int[2]=[];borrow a as b{let s=slice(b,0,2);s[0]=1;}',
            'let a:int[2]=[];let s=slice(a,0,1);borrow_mut a as b{print(s[0]);}',
            'let a:int[]=alloc(1);unsafe{let p=&a[0];}borrow a as b{}',
            'let a:int[]=alloc(1);borrow a as b{unsafe{}}',
            'let a:int[]=alloc(1);borrow a as b{}print(b[0]);',
            'let a:int[]=alloc(1);if true{let b=slice(a,0,1);let c=slice(b,0,1);unsafe{let p=&c[0];}}let d=move a;',
            'let a:int[]=alloc(1);let b=slice(a,0,1);let c=move a;print(b[0]);',
            'const a:int[2]=[];borrow_mut a as b{}',
            'let a:int[2]=[];borrow a as b{borrow_mut b as c{}}',
            'let a:int[2]=[];let b=slice(a,0,1);print(bytes_text(b));',
            'let a:int[]=vector(1);borrow a as b{}']:
            src.write_text(text)
            assert 'error:' in run(compiler,'check',src,code=1).stdout,text
            total+=1
    pkg=Path(d)/'packages'/'nested'/'codec'
    pkg.mkdir(parents=True)
    (pkg/'header.nx').write_text('function answer():int{return 42;}')
    for compiler in ('./nixc',driver,hybrid,'./nxc-self'):
        src.write_text('import "pkg:nested/codec/header";import "packages/nested/codec/header.nx";print(answer());')
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-o',built)
        assert run(built).stdout=='42\n'
        total+=1
        for path in ('nested/','/nested','nested//codec','nested/../codec','nested/codec/header.nx'):
            src.write_text('import "pkg:'+path+'";')
            run(compiler,'check',src,code=1)
            total+=1
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        assert run(compiler,'--targets').stdout.split()==['x86_64','aarch64','armv7','riscv64','windows','macos','macos-arm64','wasm32','avr','msp430','cortex-m']
        total+=1
        for sample,expected in [('mini_callback','42\n42'),('mini_ownership','42\n10\n42\n0')]:
            built.unlink(missing_ok=True)
            run(compiler,'build','examples/'+sample+'.nx','-o',built)
            assert run(built).stdout.strip()==expected
            total+=1
        for text,expected in [
            ('callback F():int;function f():int{return 42;}print(invoke(F(f)));','42'),
            ('callback H(x:int):void;function p(x:int):void{print(x);}invoke(H(p),42);','42'),
            ('callback F(x:int):int;function one(x:int):int{return x+1;}function give():F{return F(one);}print(invoke(give(),41));','42'),
            ('struct S{x:int;}let a=S(42);borrow a as v{print(v.x);}let b=move a;print(b.x);','42\n42'),
            ('let a:double[]=alloc(4);a[0]=3.5;let b=resized(a,1);print(b[0]);print(len(b));','3.5\n1'),
            ('let a:int[3]=[1,42,3];let s=slice(a,1,3);let x=resized(s,4);print(x[0]);print(x[3]);','42\n0')]:
            src.write_text(text)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            assert run(built).stdout.strip()==expected
            total+=1
        for text in [
            'callback F(x:int):int;function foo(x:double):int{return 1;}let f=F(foo);',
            'callback F(x:int):void;function foo(x:int):int{return x;}let f=F(foo);',
            'callback F(x:int):int;function foo(x:int):int{return x;}invoke(F(foo),true);',
            'callback F(x:int):int;function foo(x:int):int{return x;}invoke(F(foo));',
            'callback F():int;function foo():int{return 1;}const f=F(foo);f=F(foo);',
            'callback F():int;let f:F=0;',
            'callback F():int;callback G():int;function f():int{return 1;}let x:G=F(f);',
            'callback F():int;function foo():int{return 1;}print(F(foo));',
            'invoke(1,2);','let x=1;let y=resized(x,3);',
            'struct S{x:int;}let a=S(2);let b=move a;print(a.x);',
            'struct S{x:int;}let a=S(2);borrow_mut a as b{print(a.x);}',
            'struct S{x:int;}let a=S(2);borrow a as b{b.x=1;}',
            'struct S{x:int;}const a=S(2);borrow_mut a as b{}',
            'struct S{x:int;}let a=S(2);unsafe{let p=&a.x;}let b=move a;',
            'struct S{x:int;}let a=S(2);borrow a as b{borrow_mut b as c{}}']:
            src.write_text(text)
            assert 'error:' in run(compiler,'check',src,code=1).stdout,text
            total+=1
        src.write_text('let a:int[1]=[];let b=resized(a,0);')
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-o',built)
        run(built,code=101)
        total+=1
        for sample in ('mini_callback','mini_ownership','mini_copy','mini_text'):
            obj.unlink(missing_ok=True)
            run(compiler,'obj','examples/'+sample+'.nx','--target','armv7','-o',obj)
            data=obj.read_bytes()
            assert data[:5]==b'\x7fELF\x01' and int.from_bytes(data[18:20],'little')==40
            total+=1
        src.write_text('function size(n:size_t):unsigned long{return n;}function delta(n:ptrdiff_t):long{return n;}function wide(n:long long):long long{return n;}')
        arm=run(compiler,'ir',src,'--target','armv7').stdout
        assert 'define i32 @mini_size' in arm and 'define i32 @mini_delta' in arm and 'define i64 @mini_wide' in arm
        assert 'declare i32 @strlen(ptr)' in arm and '@calloc(' not in arm and '@realloc(' not in arm
        assert 'define i64 @mini_size' in run(compiler,'ir',src).stdout
        src.write_text('let x:size_t=4294967296;')
        run(compiler,'check',src,'--target','armv7',code=1)
        run(compiler,'check',src)
        total+=5
        obj.unlink(missing_ok=True)
        run(compiler,'lib','examples/mini_ffi.nx','-o',obj)
        run('cc','examples/mini_ffi.c',obj,'-o',built)
        run(built)
        total+=1
    for arch in ['x86_64','aarch64','armv7','riscv64']:
        sample='examples/mini_ownership.nx'
        assert run('./nxir',sample,'--target',arch).stdout==run('./nxc-self','ir',sample,'--target',arch).stdout
        total+=1
    assert 'libLLVM' not in run('readelf','-d','./nxir').stdout
    total+=1
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for text,expected in [
            (Path('examples/mini_layout.nx').read_text(),'8\n4\n4\n5\n1\n1\n42'),
            ('struct A{x:int;y:char;}packed struct B{c:char;a:A;}let b=B(1,A(40,2));b.a.x=b.a.x+2;print(b.a.x);print(sizeof(B));print(offsetof(B,a));','42\n9\n1'),
            ('packed struct S{a:char;b:int;}let s=S(1,40);unsafe{let p=&s.b;volatile_store(p,42);print(volatile_load(p));}print(s.b);','42\n42'),
            ('let x:size_t=sizeof(int*);print(x);print(alignof(double));print(sizeof(bool));','8\n8\n1'),
            ('function size<T>():size_t{return sizeof(T);}print(size<int>());','4')]:
            src.write_text(text)
            for opt in ('-O0','-O2'):
                built.unlink(missing_ok=True)
                run(compiler,'build',src,opt,'-o',built)
                assert run(built).stdout.strip()==expected
                total+=1
        for text in ['packed struct A{}','packed struct A{x:int;x:int;}','packed enum E{A}',
                     'print(sizeof(void));','print(alignof(Unknown));','print(offsetof(int,x));',
                     'struct P{x:int;}print(offsetof(P,y));','let x=1;print(volatile_load(x));',
                     'let x=1;volatile_store(x,2);','print(mmio_read32(4));','mmio_write32(4,3);',
                     'unsafe{let a:int=1;print(mmio_read32(a));}',
                     'let x:float=1.0;unsafe{let p=&x;print(volatile_load(p));}']:
            src.write_text(text)
            assert 'error:' in run(compiler,'check',src,code=1).stdout,text
            total+=1
        for text in ['print(1);','defer print(1);','let a:int[]=alloc(4);','let x=hashmap(4);',
                     'let x=argc();','let x=len("abc");','let x="a"=="b";','let x=concat("a","b");',
                     'let a:unsigned char[1]=[];read_file("abc",a);']:
            src.write_text('function test():void{'+text+'}')
            run(compiler,'check',src,'--freestanding',code=1)
            total+=1
        for arch,machine in [('x86_64',62),('aarch64',183),('armv7',40),('riscv64',243)]:
            opts=['--freestanding','--target',arch]
            for sample in ('baremetal/kernel.nx','freestanding.nx','examples/mini_register.nx','examples/mini_mmio.nx'):
                obj.unlink(missing_ok=True)
                run(compiler,'obj',sample,*opts,'-o',obj)
                assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
                assert not run('nm','-u',obj).stdout.strip()
                total+=1
            if arch=='x86_64':
                run('cc','examples/mini_mmio.c',obj,'-o',built)
                run(built)
                total+=1
            obj.unlink(missing_ok=True)
            run(compiler,'obj','examples/allocator.nx',*opts,'--custom-allocator','-o',obj)
            assert {l.split()[-1] for l in run('nm','-u',obj).stdout.splitlines()}=={'nix_rt_calloc','nix_rt_free','nix_rt_realloc'}
            total+=1
            if arch=='x86_64':
                run('cc','examples/allocator.c',obj,'-o',built)
                assert run(built).stdout=='42 1 1 1\n'
                total+=1
            result=run(compiler,'ir','examples/mini_mmio.nx',*opts).stdout
            assert 'noredzone' in result and 'load volatile i32' in result and 'store volatile i32' in result
            assert 'inttoptr '+('i32' if arch=='armv7' else 'i64') in result
            assert result==run('./nxir','examples/mini_mmio.nx',*opts).stdout
            total+=1
        run(compiler,'build','baremetal/kernel.nx','--freestanding','-o',built,code=2)
        run(compiler,'build','examples/allocator.nx','--custom-allocator','-o',built,code=2)
        total+=2
        for addr in (0,3):
            src.write_text('unsafe{print(mmio_read32('+str(addr)+'));}')
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            run(built,code=101)
            total+=1
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for name,expected in [
            ('mini_atomic','40\n42\ntrue\n7'),('mini_union','1065353216\n127\n2\n4\n0'),
            ('mini_offset','42\n19\n-1'),('mini_asm','2018915346')]:
            for opt in ('-O0','-O2'):
                built.unlink(missing_ok=True)
                run(compiler,'build','examples/'+name+'.nx',opt,'-o',built)
                assert run(built).stdout.strip()==expected
                total+=1
        for text,expected in [
            ('let v:uint64_t=0;v=with_bits(v,0,64,18446744073709551615);print(bits(v,0,64));print(bits(v,63,1));','18446744073709551615\n1'),
            ('let v:unsigned char=255;print(with_bits(v,2,3,0));print(v);','227\n255'),
            ('union U{b:uint8_t;w:uint64_t;}let x=U(42);unsafe{print(x.w);}print(alignof(U));','42\n8'),
            ('let x:int[]=alloc(4);unsafe{let p=&x[2];let q=ptr_offset(p,-2);*q=42;print(ptr_diff(p,q));}print(x[0]);','2\n42'),
            ('let a:int[3]=[1,2,3];let b=slice(a,1,3);unsafe{let p=&b[1];let q=ptr_offset(p,-1);print(*q);}','2'),
            ('let x:uint64_t=7;unsafe{let p=&x;print(atomic_compare_exchange(p,0,5,release));print(atomic_fetch_sub(p,2,relaxed));print(atomic_load(p,seq_cst));}','false\n7\n5'),
            ('let n:uint8_t=0;unsafe{let p=&n;print(atomic_load(p,relaxed));}','0')]:
            src.write_text(text)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            assert run(built).stdout.strip()==expected
            total+=1
        for text in [
            'union A{}','union U{x:string;}','union U{x:int;}let a=U(1);print(a.x);',
            'union U{x:int;y:float;}let a=U(1,2.0);','print(bits(1,0,1));',
            'let a:uint32_t=1;print(with_bits(a,1,2));','asm("nop");','unsafe{asm("unknown");}',
            'unsafe{asm("yield");}','unsafe{print(asm_u32("rev",1));}',
            'let x:int=0;unsafe{let p=&x;let q=ptr_offset(p,0);}',
            'let a:int[2]=[];let b:int[2]=[];unsafe{let p=&a[0];let q=&b[1];print(ptr_diff(p,q));}',
            'let n:int=0;unsafe{let p=&n;print(atomic_load(p,release));}',
            'let n:int=0;unsafe{let p=&n;atomic_store(p,1,acquire);}',
            'let n:int=0;unsafe{let p=&n;print(atomic_fetch_add(p,1,invalid));}',
            'atomic_fence(relaxed);',
            'packed struct S{x:int;}let a=S(0);unsafe{let p=&a.x;atomic_store(p,1,relaxed);}',
            'interrupt function f():void{}']:
            src.write_text(text)
            assert 'error:' in run(compiler,'check',src,code=1).stdout,text
            total+=1
        for text in ['interrupt function f(a:int):void{}','interrupt function f():int{return 1;}',
                     'interrupt function f():void{}function g():void{f();}',
                     'function g():void{}interrupt function f():void{g();}',
                     'interrupt function f():void{let a=1.0;}']:
            src.write_text(text)
            run(compiler,'check',src,'--freestanding',code=1)
            total+=1
        for expr in ['bits(x,0,0)','bits(x,8,1)','bits(x,7,2)','with_bits(x,1,2,4)','bits(x,-1,1)','bits(x,256,1)']:
            src.write_text('let x:uint8_t=1;print('+expr+');')
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            run(built,code=101)
            total+=1
        for distance in ('-1','3'):
            src.write_text('let a:int[3]=[];unsafe{let p=&a[0];let q=ptr_offset(p,'+distance+');print(*q);}')
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            run(built,code=101)
            total+=1
        for arch,op,barrier in [('x86_64','bswap','mfence'),('armv7','rev','dmb ish'),('aarch64','rev','yield'),('riscv64','not','fence rw,rw')]:
            src.write_text('function f(x:uint32_t):uint32_t{unsafe{asm("'+barrier+'");return asm_u32("'+op+'",x);}}')
            obj.unlink(missing_ok=True)
            run(compiler,'obj',src,'--target',arch,'--freestanding','-o',obj)
            assert not run('nm','-u',obj).stdout.strip()
            total+=1
        for opt in ('-O0','-O2'):
            obj.unlink(missing_ok=True)
            run(compiler,'obj','examples/mini_interrupt.nx','--freestanding',opt,'-o',obj)
            assert 'iretq' in run('objdump','-d',obj).stdout
            total+=1
        run(compiler,'check','examples/mini_interrupt.nx','--freestanding','--target','armv7',code=1)
        obj.unlink(missing_ok=True)
        run(compiler,'lib','examples/mini_counter.nx','-o',obj)
        run('cc','-pthread','examples/mini_counter.c',obj,'-o',built)
        assert run(built).stdout=='200000\n'
        total+=2
    (Path(d)/'workers.nx').write_text(Path('std/threads.nx').read_text())
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for sample,expected in [('threads_demo.nx','40000\n4\n0\n'),
                                ('examples/mini_simd.nx','6\n8\n10\n12\n70\n2.25\n')]:
            built.unlink(missing_ok=True)
            run(compiler,'build',sample,'-o',built)
            assert run(built).stdout==expected
            ir=run(compiler,'ir',sample).stdout
            assert ('thread_local' in ir and 'cmpxchg' in ir) if sample.startswith('threads') else '<4 x i32>' in ir
            assert run('./nxir',sample).stdout==ir
            total+=3
            for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
                obj.unlink(missing_ok=True)
                run(compiler,'obj',sample,'--target',arch,'-o',obj)
                assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
                total+=1
        src.write_text('''import "workers.nx";
static let sum:int=0;
function task(index:int):void {
    thread_local let count:int=0;
    count=count+1;
    let s="a";
    for i in range(0,17){s=concat(s,s);}
    thread_yield();
    if len(s)==131072 && substr(s,131070,131072)=="aa" && count==1 {
        mutex_lock(3);sum=sum+1;mutex_unlock(3);
    }
}
print(parallel_run(0,Worker(task))!=0);
print(parallel_run(257,Worker(task))!=0);
print(mutex_try_lock(3));print(mutex_try_lock(3));mutex_unlock(3);
for j in range(0,3){print(parallel_run(8,Worker(task)));}
print(sum);''')
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-o',built)
        assert run(built).stdout=='true\ntrue\ntrue\nfalse\n0\n0\n0\n24\n'
        total+=1
        for text in ['thread_local let x:float=1.0;', 'thread_local const x:int=1;x=2;',
                     'let a:float[4]=[];simd_xor4(a,a,a);',
                     'let a:int[4]=[];let b:float[4]=[];simd_mul4(a,a,b);',
                     'let a:double[4]=[];print(simd_dot4(a,a));']:
            src.write_text(text)
            run(compiler,'check',src,code=1)
            total+=1
        src.write_text('thread_local let x:int=0;')
        for sample in (src,'threads_demo.nx'):
            run(compiler,'check',sample,'--freestanding',code=1)
            total+=1
        for text in ['let a:int[3]=[];simd_add4(a,a,a);',
                     'let a:int[4]=[1,2,3,2147483647];simd_add4(a,a,a);print(a[3]);',
                     'let a:int[4]=[30000,30000,30000,0];print(simd_dot4(a,a));']:
            src.write_text(text)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            run(built,code=101)
            total+=1
        src.write_text('let a:int[5]=[0,1,2,3,4];let b=slice(a,1,5);simd_sub4(a,b,a);print(a[3]);simd_xor4(a,a,a);print(a[0]);')
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-o',built)
        assert run(built).stdout=='1\n0\n'
        total+=1
        for start in range(4092,4099):
            for suffix in ['if x==42 {print(x);}', '// comment\nprint(x);', 'print(len("'+'a'*9000+'"));']:
                src.write_text('let x=42;'.ljust(start)+suffix)
                run(compiler,'check',src)
                total+=1
            src.write_text('let x=42;'.ljust(start)+'print("unterminated);')
            run(compiler,'check',src,code=1)
            total+=1
    import os
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for sample,extra,expected in [
                ('examples/mini_drop.nx',[],'42\n0\n'),
                ('atomic_workers.nx',['--strict-threads'],'8\n'),
                ('threads_demo.nx',[],'40000\n4\n0\n')]:
            built.unlink(missing_ok=True)
            run(compiler,'build',sample,'--audit-heap',*extra,'-o',built)
            result=run(built)
            assert result.stdout==expected and '0 live blocks, 0 live bytes' in result.stderr
            if not extra and sample.startswith('examples'):
                assert '16 peak bytes' in result.stderr
                result=subprocess.run([built],env=dict(os.environ,NIX_HEAP_LIMIT='15'),
                                      text=True,capture_output=True,timeout=10)
                assert result.returncode==-signal.SIGABRT and 'heap limit exceeded' in result.stderr
                total+=1
            total+=1
        prefix='let a:int[]=alloc(4);'
        for suffix in ['drop(a);drop(a);','drop(a);print(a[0]);','drop(a);print(len(a));',
                       'drop(a);let b=move a;','drop(a);let v=slice(a,0,2);',
                       'let v=slice(a,0,2);drop(a);print(v[0]);','let v=slice(a,0,2);end_view(v);print(v[0]);',
                       'let v=slice(a,0,2);let w=slice(v,0,1);end_view(v);drop(a);print(w[0]);',
                       'let v=slice(a,0,2);let w=slice(a,1,3);end_view(w);let b=move a;print(v[0]);',
                       'if true {drop(a);}','unsafe{let p=&a[0];}drop(a);',
                       'borrow a as b {drop(a);}', 'end_view(a);','let x:int[2]=[];drop(x);',
                       'let z:int[]=vector(1);drop(z);push(z,2);',
                       'let m=hashmap(2);drop(m);map_put(m,1,2);']:
            src.write_text(prefix+suffix)
            run(compiler,'check',src,code=1)
            total+=1
        for body in ['print(n);','n=1;','unsafe{let p=&n;print(*p);}',
                     'unsafe{let p=&n;volatile_store(p,2);}',
                     'function f():void {static let x:int=1;print(x);} f();']:
            src.write_text('static let n:int=0;'+body)
            run(compiler,'check',src)
            assert 'shared mutable storage' in run(compiler,'check',src,'--strict-threads',code=1).stdout
            total+=1
        src.write_text('''function f(i:int):void {
            let v:int[]=vector(1);push(v,1);push(v,2);drop(v);
            let m=hashmap(2);map_put(m,1,7);drop(m);
            let x:int[]=alloc(2);let a=slice(x,0,2);let b=slice(a,0,1);
            end_view(a);b[0]=42;end_view(b);let y=move x;
            if i==0 {return;}
            print(y[0]);drop(y);
        }
        f(0);f(1);
        for i in range(0,3) {let a:int[]=alloc(1);drop(a);continue;}''')
        for opt in ('-O0','-O2'):
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'--audit-heap',opt,'-o',built)
            result=run(built)
            assert result.stdout=='42\n' and '0 live blocks, 0 live bytes' in result.stderr
            total+=1
        for arch in ('x86_64','aarch64','armv7','riscv64'):
            opts=['--target',arch,'--custom-allocator']
            obj.unlink(missing_ok=True)
            run(compiler,'obj',src,*opts,'-o',obj)
            assert run(compiler,'ir',src,*opts).stdout==run('./nxir',src,*opts).stdout
            if arch=='x86_64':
                run('cc',obj,'std/audit.o','-pthread','-o',built)
                assert '0 live blocks' in run(built).stderr
            total+=1
        for flag in ('--freestanding','--lib','--custom-allocator'):
            run(compiler,'check',src,'--audit-heap',flag,code=2)
            total+=1
    probe=Path(d)/'leak.c'
    probe.write_text('#include "allocator.h"\nint main(void){nix_rt_calloc(3,4);return 0;}')
    run('cc','-Istd',probe,'std/audit.o','-pthread','-o',built)
    result=run(built,code=-signal.SIGABRT)
    assert '1 live blocks, 12 live bytes' in result.stderr and 'leak detected' in result.stderr
    total+=1
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for sample,expected in [('features_demo.nx','42\n2\n7\n42\n7\n-3\n'),
                                ('examples/mini_comptime.nx','1536\n22\n')]:
            for opt in ('-O0','-O2'):
                built.unlink(missing_ok=True)
                run(compiler,'build',sample,opt,'--audit-heap','-o',built)
                result=run(built)
                assert result.stdout==expected
                if sample=='features_demo.nx':
                    assert '0 live blocks, 0 live bytes' in result.stderr
                total+=1
            ir=run(compiler,'ir',sample).stdout
            assert ir==run('./nxir',sample).stdout
            if sample=='features_demo.nx':
                assert 'call %rec_Point @mini_combine_Point(' in ir
                assert 'extractvalue %rec_ResultInt' in ir
            else:
                body=ir.split('define i32 @mini_pixels()')[1].split('}')[0]
                assert 'add i32 0, 1536' in body and '@mini_area' not in body and '@mini_square' not in body
            total+=2
            for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
                obj.unlink(missing_ok=True)
                run(compiler,'obj',sample,'--target',arch,'-o',obj)
                assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
                total+=1
        iface='interface Twice {function twice(Self):Self;}'
        user='function apply<T:Twice>(x:T):T{return dispatch(T,x);}'
        result_decl='struct Res {ok:bool;value:int;error:int;}'
        for code,expected in [
            (iface+user+'function twice_i32(x:int):int{return x+x;}print(apply<int>(21));print(apply<int>(1));','42\n2'),
            ('function left<A:Signed,B:Unsigned>(a:A,b:B):A{return a;}print(left<int,unsigned int>(-3,1));','-3'),
            ('function twice<T:Float>(x:T):T{return x+x;}print(twice<double>(1.25));','2.5'),
            ('function plus<T:Integer>(x:T):T{return x+1;}function up<U:Unsigned>(x:U):U{return plus<U>(x);}print(up<uint32_t>(41));','42'),
            ('function one():int {print(7);return 1;}print(match(one(),0:0,1:42,default:1/0));','7\n42'),
            ('print(match(true,true:match(1,0:0,default:6),false:1/0));','6'),
            ('enum E {A,B} print(match(E.A,E.A:"yes",E.B:"no"));','yes'),
            (result_decl+'function f(r:Res):Res{let x=match(r.ok,true:try_value(r),false:try_value(r));return Res(true,x+1,0);}let a=f(Res(true,41,0));let b=f(Res(false,0,5));print(a.value);print(b.error);','42\n5'),
            ('print(comptime(-7/3));print(comptime(-7%3));print(comptime(3*(5-1)+9/3));','-2\n-1\n15'),
            ('function f(x:int):int{return g(x,-1);}function g(x:int,y:int):int{return x*y;}print(comptime(f(-42)));','42'),
            ('print(comptime(-2147483648));print(comptime(2147483647));','-2147483648\n2147483647')]:
            src.write_text(code)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            assert run(built).stdout.strip()==expected,code
            total+=1
        for code,diagnostic in [
            ('function f<T:Missing>(x:T):T{return x;}','unknown type constraint'),
            ('function f<T:Numeric>(x:T):T{return x;}print(f<bool>(true));','does not satisfy'),
            ('function f<T:Integer>(x:T):T{return x;}print(f<float>(1.0));','does not satisfy'),
            ('function f<T:Unsigned>(x:T):T{return x;}print(f<int>(1));','does not satisfy'),
            (iface+iface,'duplicate interface'),
            (iface+user+'print(apply<int>(1));','requires matching function'),
            (iface+user+'function twice_i32(x:int):bool{return true;}print(apply<int>(1));','requires matching function'),
            ('function f<T:Numeric>(x:T):T{return dispatch(T,x);}print(f<int>(1));','interface bound'),
            ('enum E {A,B} print(match(E.A,E.A:1));','non-exhaustive match'),
            ('print(match(false,true:1));','non-exhaustive match'),
            ('print(match(3,3:42));','non-exhaustive match'),
            ('print(match(1,1:0,01:2,default:3));','duplicate match pattern'),
            ('print(match(1,default:1,2:3));','unreachable arm after exhaustive catch-all'),
            ('print(match(true,true:42,false:false));','type mismatch'),
            ('print(try_value(1));','result-returning'),
            (result_decl+'function f():Res{return Res(true,try_value(1),0);}','type mismatch'),
            ('struct P {ok:bool;value:int;}function f(p:P):P{let x=try_value(p);return p;}','expected result fields'),
            ('print(comptime(2147483647+1));','overflow'),
            ('print(comptime(-2147483648/-1));','overflow'),
            ('print(comptime(3%0));','division by zero'),
            ('let n:int=1;print(comptime(n));','runtime state'),
            ('function f(x:int):int{return f(x);}print(comptime(f(1)));','evaluation limit'),
            ('function f(x:double):double{return x;}print(comptime(f(1)));','int function'),
            ('function f(x:int):int{print(x);return x;}print(comptime(f(1)));','expected return')]:
            src.write_text(code)
            msg=run(compiler,'check',src,code=1).stdout
            assert diagnostic in msg,(code,msg)
            total+=1
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        sample='examples/mini_classes.nx'
        for opt in ('-O0','-O2'):
            built.unlink(missing_ok=True)
            run(compiler,'build',sample,opt,'-o',built)
            assert run(built).stdout=='42\n41\n0\n25\n43\n'
            total+=1
        for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
            obj.unlink(missing_ok=True)
            run(compiler,'obj',sample,'--target',arch,'-o',obj)
            assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
            ir=run(compiler,'ir',sample,'--target',arch).stdout
            assert ir==run('./nxir',sample,'--target',arch).stdout
            assert 'call void @mini_Counter$$add(ptr %this, i32 1)' in ir
            assert '@calloc(' not in ir and 'define i32 @mini_Counter$$get(ptr %this)' in ir
            total+=4
        cls='''class Box {
            let n:int;
            public constructor(n:int){self.n=n;}
            public const function read():int{return self.n;}
            public function inc():void{self.n=self.n+1;}
            function secret():void{self.inc();}
            public static function empty():Box{return Box(0);}
        }'''
        interface='interface Read {const function read():int;}'
        gen='function value<T:Read>(x:T):int{return x.read();}'
        for code,expected in [
            (cls+'let x=Box(2);borrow_mut x as y {y.inc();}borrow x as z {print(z.read());}','3'),
            (cls+'let x=Box(4);let y=move x;y.inc();print(y.read()+1);','6'),
            (cls+'let x=Box.empty();let y=x;y.inc();print(x.read());print(y.read());','0\n1'),
            (cls+'function f(x:Box):int{x.inc();return x.read();}let b=Box(4);print(f(b));print(b.read());','5\n4'),
            ('class User {public let name:string;let id:int;public constructor(s:string,i:int){self.name=s;self.id=i+1;}public const function key():int{return self.id;}}let u=User("Nox",41);print(u.name);print(u.key());','Nox\n42'),
            ('class Secret {let n:int;constructor(){self.n=9;}public static function make():Secret{return Secret();}public const function get():int{return self.n;}}let s=Secret.make();print(s.get());','9'),
            (interface+cls+gen+'const b=Box(9);print(value<Box>(b));','9'),
            (interface+'interface Set {function set(x:int):void;} struct A implements Read,Set {n:int;const function read():int{return self.n;}function set(x:int):void{self.n=x;}}let x=A(2);x.set(42);print(x.read());','42'),
            ('struct A {x:int;function get():int{return self.x;}}struct B {x:int;function get():int{return self.x+1;}}let a=A(3);let b=B(3);print(a.get()+b.get());','7'),
            (cls+'let b=Box(1);for i in range(0,5){b.inc();}print(b.read());','6')]:
            src.write_text(code)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            assert run(built).stdout.strip()==expected,code
            total+=1
        for suffix,msg in [
            ('let b=Box(1);print(b.n);','private member'),
            ('let b=Box(1);b.n=3;','private member'),
            ('print(offsetof(Box,n));','private member'),
            ('let b=Box(1);b.secret();','private member'),
            ('let b=Box(1);b.missing();','unknown method'),
            ('let b=Box(1);b.empty();','static calls'),
            ('Box.inc();','static calls'),
            ('const b=Box(1);b.inc();','mutable method'),
            ('let b=Box(1);borrow b as a {a.inc();}','mutable method'),
            ('let b=Box(1);borrow_mut b as a {b.read();}','owner is exclusively borrowed: b'),
            ('let b=Box(1);let c=move b;b.inc();','after move to c'),
            ('let b=Box(1);print(b.inc());','void function'),
            ('let b=Box(1);b.inc(1);','too many arguments'),
            ('let b=Box();','wrong argument count'),
            ('let b=Box(true);','type mismatch')]:
            src.write_text(cls+suffix)
            result=run(compiler,'check',src,code=1)
            assert msg in result.stdout,(suffix,result.stdout)
            total+=1
        for code,msg in [
            ('class A {let x:int;}','requires a constructor'),
            ('class A {let x:int;constructor(){self.x=1;}}let a=A();','private member'),
            ('class A {let x:int;public constructor(){}}','initialize all fields'),
            ('class A {let x:int;public constructor(){self.x=1;self.x=2;}}','already initialized'),
            ('class A {let x:int;public constructor(){self.x=self.x;}}','undefined variable'),
            ('struct A {x:int;const function f():void{self.x=1;}}','assignment to const'),
            ('struct A {x:int;function f():void{}const function g():void{self.f();}}','mutable method'),
            ('struct A {x:int;function f():void{}function f():void{}}','duplicate function'),
            ('struct A {x:int;function x():int{return 1;}}','conflicts with field'),
            ('struct A {x:int;function f(self:int):void{}}','self is reserved'),
            ('struct A {x:int;static function f():int{return self.x;}}','undefined variable'),
            ('struct A implements Missing {x:int;}','unknown method interface'),
            (interface+'struct A implements Read {x:int;}','expected public method'),
            (interface+'struct A implements Read {x:int;function read():int{return 0;}}','expected public method'),
            (interface+'struct A implements Read {x:int;private const function read():int{return 0;}}','expected public method'),
            (interface+'struct A implements Read {x:int;const function read():bool{return true;}}','expected public method'),
            (interface+gen+'print(value<int>(1));','does not satisfy'),
            ('interface A {function f():void;function f():void;}','duplicate interface method')]:
            src.write_text(code)
            result=run(compiler,'check',src,code=1)
            assert msg in result.stdout,(code,result.stdout)
            total+=1
        (Path(d)/'box.nx').write_text(cls)
        src.write_text('import "box.nx";let b=Box(41);b.inc();print(b.read());')
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-o',built)
        assert run(built).stdout=='42\n'
        src.write_text('import "box.nx";let b=Box(1);print(b.n);')
        assert 'private member' in run(compiler,'check',src,code=1).stdout
        total+=2
    resource='''class R {
        public property id:int;
        public constructor(n:int){self.id=n;}
        public function bump():void{self.id=self.id+1;}
        public static function make():R{return R(42);}
        destructor(){print(self.id);}
    }'''
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for sample,expected in [('examples/mini_raii.nx','11\n20\n40\n30\n11\n'),
                                ('examples/mini_operators.nx','true\n')]:
            for opt in ('-O0','-O2'):
                built.unlink(missing_ok=True)
                run(compiler,'build',sample,opt,'-o',built)
                assert run(built).stdout==expected
                total+=1
            for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
                obj.unlink(missing_ok=True)
                run(compiler,'obj',sample,'--target',arch,'-o',obj)
                assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
                ir=run(compiler,'ir',sample,'--target',arch).stdout
                assert ir==run('./nxir',sample,'--target',arch).stdout
                total+=2
        for code,expected in [
            ('let x=R(1);const y=R(2);','2\n1'),
            ('let x=R(1);let y=move x;let z=move y;drop(z);print(3);','1\n3'),
            ('let x=R.make();borrow x as a {print(a.id);}borrow_mut x as b {b.bump();}','42\n43'),
            ('function run():void{let r=R(5);borrow r as a {print(a.id);return;}}run();','5\n5'),
            ('function run():int{let a=R(1);if true {let b=R(2);defer print(4);return 3;}return 0;}print(run());','4\n2\n1\n3'),
            ('function f(ok:bool):R{let x=R(1);if ok {return move x;}return R(2);}let y=f(false);let z=f(true);print(8);','1\n8\n1\n2'),
            ('for i in range(0,5){let v=R((int)i);if i==1 {continue;}if i==2 {break;}}','0\n1\n2'),
            ('struct Res{ok:bool;value:int;error:int;}function f(r:Res):Res{let a=R(7);let x=try_value(r);return Res(true,x,0);}let e=f(Res(false,0,9));print(e.error);','7\n9'),
            ('function make():R{return R(8);}const v:R=make();print(v.id);','8\n8'),
            ('function take(a:R):void{print(a.id);}let x=R(9);take(move x);','9\n9')]:
            src.write_text(resource+code)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            assert run(built).stdout.strip()==expected,code
            total+=1
        for code,msg in [
            ('let a=R(1);let b=a;','move-only'),
            ('let a=R(1);a=R(2);','move-only'),
            ('let a=R(1);a.id=2;','read-only'),
            ('let a=R(1);unsafe{let p=&a.id;}','read-only'),
            ('let a=R(1);a.destructor();','unknown method'),
            ('let a=R(1);drop(a);drop(a);','already consumed'),
            ('let a=R(1);let b=move a;print(a.id);','use after move'),
            ('function f():R{let a=R(1);return a;}','move-only'),
            ('function f():R{return R(5);}f();','direct binding'),
            ('let x=match(true,true:R(1),false:R(2));','direct binding'),
            ('struct Holder{item:R;}','resource fields'),
            ('let x=R(1);borrow x as a {drop(a);}','lifetime must end'),
            ('function f():R{let x=R(1);borrow x as a {return move x;}}','move-only'),
            ('const c=R(1);c.bump();','mutable method')]:
            src.write_text(resource+code)
            result=run(compiler,'check',src,code=1)
            assert msg in result.stdout,(code,result.stdout)
            total+=1
        methods='''struct X{
            n:int;
            const function read():int{return self.n;}
            const function read(x:int):int{return self.n+x;}
            const function read(x:int,y:int):int{return self.n+x+y;}
            static function make():X{return X(1);}
            static function make(x:int):X{return X(x);}
        }'''
        src.write_text(methods+'function get<A,B>(a:A,b:B):A{return a;}let x=X.make(2);print(x.read());print(x.read(x.read()));print(x.read(get<int,int>(3,4),match(true,true:5,false:0)));')
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-o',built)
        assert run(built).stdout=='2\n4\n10\n'
        total+=1
        for code,msg in [
            (methods+'let a=X(1);a.read(1,2,3);','no overload'),
            ('struct X {n:int;function f(a:int):void{}function f(a:bool):void{}}','duplicate function'),
            ('struct X {n:int;destructor(){}}','requires a class'),
            ('class X {let n:int;constructor(){self.n=0;}destructor(a:int){}}','takes no arguments'),
            ('struct X {n:int;const operator +(x:int):X{return X(x);}}','wrong operator signature'),
            ('struct X {n:int;const operator ==(x:X):X{return x;}}','wrong operator signature'),
            ('struct X {n:int;const operator +(x:X):X{return x;}}let y=X(1)+2;','no matching'),
            ('struct X {n:int;private const operator +(x:X):X{return x;}}let y=X(1)+X(2);','private member'),
            ('struct X {n:int;function f():void{}private function f(x:int):void{}}let a=X(1);a.f(2);','private member')]:
            src.write_text(code)
            result=run(compiler,'check',src,code=1)
            assert msg in result.stdout,(code,result.stdout)
            total+=1
        for op,expected in [('+','10'),('-','6'),('*','16'),('/','4'),('==','false'),('!=','true')]:
            comparison=op in ('==','!=')
            body=('bool{return self.n'+op+'b.n;}' if comparison else 'V{return V(self.n'+op+'b.n);}')
            src.write_text('struct V {n:int;const operator '+op+'(b:V):'+body+'}let x=V(8)'+op+'V(2);print('+('x' if comparison else 'x.n')+');')
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            assert run(built).stdout.strip()==expected
            total+=1
        definitions=''.join('struct T%d {n:int;}'%i for i in range(18))
        src.write_text(definitions+''.join('let v%d=T%d(%d);print(v%d.n);'%(i,i,i,i) for i in range(18)))
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-o',built)
        assert run(built).stdout.split()==list(map(str,range(18)))
        total+=1
    pair='struct Pair<A,B>{a:A;b:B;}'
    box='''class Box<T>{
        public property value:T;
        public constructor(x:T){self.value=x;}
        public const function get():T{return self.value;}
        public function set(x:T):void{self.value=x;}
    }'''
    leaf='class Leaf{public let id:int;public constructor(n:int){self.id=n;}destructor(){print(self.id);}}'
    outer='class Outer{public let a:Leaf;public let b:Leaf;public constructor(){self.a=Leaf(1);self.b=Leaf(2);}}'
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for sample,expected in [('examples/mini_generic_records.nx','42\n1.25\nNox\n42\n7\n'),
                                ('examples/mini_nested_resources.nx','42\nbundle closing\n42\n41\n')]:
            for opt in ('-O0','-O2'):
                built.unlink(missing_ok=True)
                run(compiler,'build',sample,opt,'-o',built)
                assert run(built).stdout==expected
                total+=1
            for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
                obj.unlink(missing_ok=True)
                run(compiler,'obj',sample,'--target',arch,'-o',obj)
                assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
                ir=run(compiler,'ir',sample,'--target',arch).stdout
                assert ir==run('./nxir',sample,'--target',arch).stdout
                if 'generic' in sample:
                    assert ir.count('%rec_Box$g$c = type {i32}')==1 and '%rec_Box$g$d = type {double}' in ir
                else:
                    assert 'define internal void @cleanup$Bundle' in ir
                total+=3
        for code,expected in [
            (pair+'let p:Pair<int,bool>=Pair<int,bool>(42,true);print(p.a);print(p.b);','42\ntrue'),
            (box+'let x=Box<Box<int>>(Box<int>(3));x.value.get();print(x.value.get());','3'),
            (box+'struct S{b:Box<int>;}let s=S(Box<int>(1));s.b.set(42);print(s.b.get());','42'),
            (box+'function id<T>(v:T):T{return v;}let b=id<Box<int>>(Box<int>(42));print(b.get());','42'),
            (pair+box+'function f<T>(x:T):Box<Pair<T,T>>{return Box<Pair<T,T>>(Pair<T,T>(x,x));}let b=f<int>(42);print(b.value.b);','42'),
            ('struct Point<T:Numeric>{x:T;const operator +(b:Point<T>):Point<T>{return Point<T>(self.x+b.x);}}let p=Point<int>(3)+Point<int>(4);print(p.x);','7'),
            ('class N<T>{let n:T;public constructor(x:T){self.n=x;}public static function count():int{static let c:int=0;c=c+1;return c;}}print(N<int>.count());print(N<double>.count());print(N<int>.count());','1\n1\n2'),
            ('struct Item<T>{v:T;}function f(x:Item<int>):int{return x.v;}print(f(Item<int32_t>(4)));','4'),
            ('struct S<T>{n:T;}let s=S<unsigned long long>(8);print(s.n);','8'),
            ('struct Num<T:Integer>{v:T;}print(sizeof(Num<int>));print(offsetof(Num<int>,v));','4\n0'),
            (leaf+outer+'let a=Outer();let b=move a;print(b.a.id);','1\n2\n1'),
            (leaf+outer+'function f():void{let a=Outer();if true {return;}}f();','2\n1'),
            (leaf+outer+'class Top{let x:Outer;let y:Leaf;public constructor(){self.x=Outer();self.y=Leaf(3);}destructor(){print(4);}}let t=Top();drop(t);','4\n3\n2\n1'),
            (leaf+outer+'function f():Outer{let v=Outer();return move v;}let x=f();print(4);','4\n2\n1'),
            (leaf+outer+'for i in range(0,3){let o=Outer();if i==0{continue;}break;}','2\n1\n2\n1'),
            ('struct Result<T>{ok:bool;value:T;error:int;}function f<T>(x:Result<T>):Result<T>{let n=try_value(x);return Result<T>(true,n,0);}let a=f<int>(Result<int>(false,0,9));print(a.error);','9')]:
            src.write_text(code)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            assert run(built).stdout.strip()==expected,code
            total+=1
        for code,msg in [
            (pair+'let x=Pair<int>(1,2);','wrong record argument count'),
            (pair+'let x=Pair<int,int,int>(1,2);','wrong record argument count'),
            (box+'let x=Box(1);','explicit record'),
            (box+'let x=Box<int>(true);','type mismatch'),
            (box+'let x:Box<int>=Box<bool>(true);','type mismatch'),
            (box+'let x=Box<int>(1);x.value=2;','read-only'),
            (box+'struct S{b:Box<int>;}const s=S(Box<int>(1));s.b.set(42);','mutable method'),
            (box+'let x=Box<Box<int>>(Box<int>(3));x.value.set(42);','mutable method'),
            (box+'class S{let b:Box<int>;public constructor(){self.b=Box<int>(1);}}let s=S();print(s.b.get());','private member'),
            (box+'packed struct S{b:Box<int>;}let s=S(Box<int>(1));s.b.set(42);','aligned receiver'),
            (leaf+outer+'let a=Outer();let b=a;','move-only'),
            (leaf+outer+'let a=Outer();let b=a.a;','move-only'),
            (leaf+outer+'let a=Outer();a.b=Leaf(0);','move-only'),
            ('struct A<T>{v:A<T>;}let a=A<int>(0);','recursive record'),
            ('struct A<T,T>{v:T;}','invalid record parameters'),
            ('struct A<T:NoSuch>{v:T;}','unknown type constraint'),
            ('struct A<T:Integer>{v:T;}let a=A<string>("");','does not satisfy'),
            ('struct A<T>{v:T;}struct A<B>{value:B;}','duplicate record'),
            ('struct A<T>{v:T;}let a=A<Missing>(0);','expected type'),
            ('union A<T>{v:T;}','unpacked'),
            ('struct Broken<T>{v:T;','unclosed record')]:
            src.write_text(code)
            result=run(compiler,'check',src,code=1)
            assert msg in result.stdout,(code,result.stdout)
            total+=1
        (Path(d)/'generic.nx').write_text(box)
        src.write_text('import "generic.nx";let b=Box<int>(41);b.set(b.get()+1);print(b.get());')
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-o',built)
        assert run(built).stdout=='42\n'
        total+=1
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for sample,expected in [('examples/mini_inheritance.nx','18\n36\n27\n'),
                                ('examples/mini_properties.nx','42\n0\n')]:
            for opt in ('-O0','-O2'):
                built.unlink(missing_ok=True)
                run(compiler,'build',sample,opt,'-o',built)
                assert run(built).stdout==expected
                total+=1
            for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
                obj.unlink(missing_ok=True)
                run(compiler,'obj',sample,'--target',arch,'-o',obj)
                assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
                ir=run(compiler,'ir',sample,'--target',arch).stdout
                assert ir==run('./nxir',sample,'--target',arch).stdout
                assert ('@vtable$' in ir)==('inheritance' in sample)
                total+=3
        base='class A{protected let n:int;public constructor(){self.n=7;}public virtual const function f():int{return self.n;}}'
        sub='class B extends A{public constructor(){super();}public override const function f():int{return super.f()+1;}}'
        prop='class P{let n:int;public constructor(){self.n=1;}public get value():int{return self.n;}'
        for code,expected in [
            (base+sub+'let b=B();borrow b as a:A{print(a.f());}','8'),
            (base+sub.replace('}}','}public virtual const function g():int{return self.f();}}')+
             'class C extends B{public constructor(){super();}public override const function f():int{return 42;}}let c=C();borrow c as b:B{print(b.g());print(b.f());}','42\n42'),
            (base[:-1]+'destructor(){print(self.f());}}'+sub[:-1]+'destructor(){print(self.f());}}let b=B();drop(b);','8\n7'),
            ('interface I{const function f():int;}'+base+'class D extends A implements I{public constructor(){super();}}let d=D();print(d.f());','7'),
            (prop+'public set value(x:int):void{self.n=x;}}class Q extends P{public constructor(){super();}}let q=Q();q.value=42;print(q.value);','42'),
        ]:
            src.write_text(code)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-o',built)
            assert run(built).stdout.strip()==expected,code
            total+=1
        for code,msg in [
            (base+sub+'let b=B();print(b.n);','protected member'),
            (base.replace('protected','private')+sub.replace('super.f()','self.n'),'private member'),
            (base.replace('public constructor','private constructor')+sub,'private'),
            (base+sub.replace('super();',''),'super'),
            (base+sub.replace('override ',' '),'explicit virtual override'),
            (base.replace('virtual ','')+sub,'virtual parent'),
            (base+sub.replace('override const','override'),'signature mismatch'),
            (base+sub.replace('public override','protected override'),'reduces visibility'),
            (base+sub.replace('public constructor','let n:int;public constructor'),'hides inherited'),
            ('abstract '+base+'let a=A();','abstract class'),
            ('abstract '+base.replace('virtual','abstract').replace('{return self.n;}',';')+'class B extends A{public constructor(){super();}}','missing abstract'),
            (base+sub+'let a=A();borrow a as b:B{print(b.f());}','compatible parent'),
            (base+sub+'let b=B();borrow b as a:A{let x=a;}','cannot copy'),
            (prop+'}let p=P();p.value=3;','read-only'),
            (prop+'public set value(x:bool):void{}}','matching getter'),
            (prop.replace('value()','value(x:int)')+'}','getter requires'),
        ]:
            src.write_text(code)
            p=run(compiler,'check',src,code=1)
            assert msg in p.stdout+p.stderr,(code,p.stdout,p.stderr)
            total+=1
    # Cross the legacy, two-digit and three-digit ID boundaries.
    many=''.join('struct T%d {n:int;}\n'%i for i in range(160))
    identity='function id<T>(v:T):T{return v;}'
    pair='struct Pair<A,B>{a:A;b:B;}'
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for code,expected in [
            (''.join('let a%d=T%d(%d);print(a%d.n);'%(i,i,i,i) for i in range(160)),
             '\n'.join(map(str,range(160)))),
            (identity+''.join('let v%d=id<T%d>(T%d(%d));print(v%d.n);'%(i,i,i,i,i) for i in range(140)),
             '\n'.join(map(str,range(140)))),
            (pair+'function wrap<A,B>(x:A,y:B):Pair<A,B>{return Pair<A,B>(x,y);}'
             'let p=wrap<T18,T100>(T18(40),T100(2));print(p.a.n+p.b.n);print(offsetof(Pair<T18,T100>,b));','42\n4'),
            ('function pick<T>(a:T18,b:T,c:T100):T100{return T100(a.n+c.n);}let r=pick<T99>(T18(40),T99(8),T100(2));print(r.n);','42'),
            ('struct Vec{x:int;const operator +(v:Vec):Vec{return Vec(self.x+v.x);}}let v=Vec(19)+Vec(23);print(v.x);','42'),
            ('interface I{const function f(a:T99):T100;}class X implements I{let a:T99;public constructor(v:T99){self.a=v;}'
             'public const function f():int{return 0;}public const function f(b:T99):T100{return T100(self.a.n+b.n);}}'
             'let x=X(T99(40));let r=x.f(T99(2));print(r.n);','42'),
            ('class Cell{let raw:T99;public constructor(v:T99){self.raw=v;}public get value():T99{return self.raw;}'
             'public set value(v:T99):void{self.raw=v;}}let x=Cell(T99(0));x.value=T99(42);let z=x.value;print(z.n);','42'),
            ('struct Result{ok:bool;value:T99;error:int;}function pass(r:Result):Result{let v=try_value(r);return Result(true,v,0);}'
             'let r=pass(Result(true,T99(42),0));print(r.value.n);','42'),
            (Path('examples/mini_inheritance.nx').read_text(),'18\n36\n27'),
            (Path('examples/mini_nested_resources.nx').read_text(),'42\nbundle closing\n42\n41'),
        ]:
            src.write_text(many+code)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-O2','-o',built)
            assert run(built).stdout.strip()==expected,code[:100]
            total+=1
        for code in ['let a:T18=T19(5);','struct T99{v:int;}',identity+'let a=id<T100>(T10(42));',
                     pair+'let p=Pair<T99,T100>(T100(1),T99(2));',
                     'function f(a:T100):int{return a.n;}print(f(T101(1)));']:
            src.write_text(many+code)
            p=run(compiler,'check',src,code=1)
            assert 'error' in (p.stdout+p.stderr).lower(),p.stdout+p.stderr
            total+=1
        src.write_text(''.join('struct R%d {n:int;}\n'%i for i in range(1024))+
                       'let a=R0(40);let b=R1023(2);print(a.n+b.n);')
        run(compiler,'check',src)
        total+=1
        src.write_text(many+pair+'let p=Pair<T18,T100>(T18(40),T100(2));print(p.a.n+p.b.n);')
        for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
            obj.unlink(missing_ok=True)
            run(compiler,'obj',src,'--target',arch,'-o',obj)
            assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
            ir=run(compiler,'ir',src,'--target',arch).stdout
            assert ir==run('./nxir',src,'--target',arch).stdout
            assert ir.count(' = type {%rec_T18, %rec_T100}')==1
            total+=3
    sample='examples/mini_generic_inheritance.nx'
    enum_cb=''.join('enum E%d{A,B}callback F%d(x:int):int;'%(i,i) for i in range(64))
    callback='function inc(n:int):int{return n+1;}'
    both='interface Read{const function read():int;}interface Show{const function show():int;}'
    impl='struct V{x:int;const function read():int{return self.x;}const function show():int{return self.x+1;}}'
    bound='function sum<T:Read & Show>(v:T):int{return v.read()+v.show();}'
    base='class Base<T>{protected let n:T;public constructor(x:T){self.n=x;}public const function read():T{return self.n;}}'
    child='class C<T> extends Base<T>{public constructor(x:T){super(x);}}'
    generic='class G{let n:int;public constructor(){self.n=0;}public const function id<U>(v:U):U{return v;}}'
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for code,expected in [
            (Path(sample).read_text(),'42\n42\nNox\n7\nNox'),
            (both+impl+bound+'let v=V(20);print(sum(v));','41'),
            (both+impl+'struct Hold<T:Read & Show>{v:T;}let h=Hold<V>(V(42));print(h.v.read());','42'),
            (base+child+'let a=C<int>(42);let b=C<string>("hi");print(a.read());print(b.read());','42\nhi'),
            (base+'class D extends Base<int>{public constructor(){super(42);}}let d=D();print(d.read());','42'),
            (generic+'let g=G();let x:int=42;print(g.id(x));print(g.id<bool>(true));','42\ntrue'),
            ('struct Box<T>{v:T;}class G<T>{let a:T;public constructor(v:T){self.a=v;}'
             'public const function wrap<U>(x:U):Box<U>{return Box<U>(x);}}let g=G<int>(4);let b=g.wrap<int>(42);print(b.v);','42'),
            ('struct S{x:int;static function twice<T:Signed & Integer>(a:T):T{return a+a;}}print(S.twice<int>(21));','42'),
            ('function first<A,B>(x:A,y:B):A{return x;}let v:int=42;print(first(v,true));','42'),
            ('function id<T>(v:T):T{return v;}print(id(true));print(id("test"));','true\ntest'),
            (enum_cb+callback+'function id<T>(x:T):T{return x;}let f=F63(inc);let g=id(f);print(invoke(g,41));'
             'let e=E63.A;e=E63.B;let x=id(e);print(match(x,E63.A:0,E63.B:42));','42\n42'),
            (enum_cb+'struct S{e:E63;f:F63;}'+callback+'let s=S(E63.B,F63(inc));print(s.e==E63.B);print(invoke(s.f,41));','true\n42'),
            ('struct V{n:int;}let v=V(3);print(v.n<5);','true'),
        ]:
            src.write_text(code)
            built.unlink(missing_ok=True)
            run(compiler,'build',src,'-O2','-o',built)
            assert run(built).stdout.strip()==expected,code[:120]
            total+=1
        for code,msg in [
            (both+impl.replace('show()', 'missing()')+bound+'let v=V(20);print(sum(v));','does not satisfy Show'),
            ('function f<T:Signed & Signed>(v:T):T{return v;}','duplicate type constraint'),
            ('function f<T:Numeric & Unsigned>(v:T):T{return v;}print(f<int>(2));','does not satisfy Unsigned'),
            ('function f<T>(a:T,b:T):T{return a;}let a:int=1;let b:bool=true;print(f(a,b));','conflicting inferred types'),
            (enum_cb+'let x:E63=E62.A;','expected E63, got E62'),
            (enum_cb+callback+'let x:F63=F62(inc);','expected F63, got F62'),
            (enum_cb+'const x=E63.A;x=E63.B;','assignment to const'),
            (generic.replace('public const function','private const function')+'let g=G();print(g.id<int>(1));','private member'),
            ('interface I{const function f():int;}class A implements I{let n:int;public constructor(){self.n=0;}public const function f<T>():int{return self.n;}}','does not satisfy I'),
            (generic.replace('public const function','public virtual const function'),'nonvirtual'),
            (base+child+'let x=C<int>(3);borrow x as b:Base<bool>{print(b.read());}','compatible parent'),
            (base+child+'let x=C<int>(false);','expected i32, got bool'),
            ('function id<T>(x:T):T{return x;}print(id(1));','explicit type arguments'),
        ]:
            src.write_text(code)
            p=run(compiler,'check',src,code=1)
            assert msg in p.stdout+p.stderr,(code[:80],p.stdout,p.stderr)
            total+=1
        for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
            obj.unlink(missing_ok=True)
            run(compiler,'obj',sample,'--target',arch,'-o',obj)
            assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
            ir=run(compiler,'ir',sample,'--target',arch).stdout
            assert ir==run('./nxir',sample,'--target',arch).stdout
            assert '@vtable$Item$g$c' in ir
            total+=3
    sample='examples/mini_reborrow.nx'
    buf='let a:int[]=alloc(3);'
    res='class R{public let n:int;public constructor(x:int){self.n=x;}destructor(){print(self.n);}}'
    enums=''.join('enum E%d{A,B}'%i for i in range(10))
    callbacks=''.join('callback F%d(x:int):int;'%i for i in range(10))
    records=''.join('struct T%d{x:int;}'%i for i in range(24))
    for compiler in ('./nxc','./nxc-hybrid','./nxc-self'):
        for code,expected in [
            (Path(sample).read_text(),'42\n42'),
            (buf+'unsafe scoped{let p=&a[0];unsafe{let q=ptr_offset(p,2);*q=42;}}borrow a as b{print(b[2]);}drop(a);','42'),
            (buf+'borrow a as b{borrow b as c{print(c[0]);print(a[0]);}}drop(a);','0\n0'),
            (buf+'borrow_mut a as b{let s=slice(b,0,1);s[0]=42;end_view(s);borrow b as c{print(c[0]);}b[0]=7;}print(a[0]);','42\n7'),
            (res+'let a=R(1);borrow_mut a as b{borrow_mut b as c{c.n=42;}print(b.n);}drop(a);','42\n42'),
            (res+'function f():R{let a=R(1);let b=R(2);borrow a as x{return move b;}}let v=f();drop(v);','1\n2'),
            (res+'for i in range(0,3){let a=R(1);borrow a as b{borrow b as c{let d=R(2);if i==1{break;}continue;}}}','2\n1\n2\n1'),
            (enums+'let e=E9.A;unsafe scoped{let p=&e;*p=E9.B;print(*p==E9.B);}','true'),
            (callbacks+'function inc(x:int):int{return x+1;}let f=F9(inc);unsafe scoped{let p=&f;let g=*p;print(invoke(g,41));}','42'),
            (records+'let a=T23(0);unsafe scoped{let p=&a;*p=T23(42);}let b=move a;print(b.x);','42'),
            (buf+'let s=slice(a,0,2);unsafe scoped{let p=&s[1];*p=42;}end_view(s);let b=move a;print(b[1]);drop(b);','42'),
        ]:
            src.write_text(code)
            for opt in ('-O0','-O2'):
                built.unlink(missing_ok=True)
                run(compiler,'build',src,opt,'--audit-heap','-o',built)
                result=run(built)
                assert result.stdout.strip()==expected,(code,result.stdout)
                if 'alloc(' in code:
                    assert '0 live blocks, 0 live bytes' in result.stderr
                total+=1
        for code,msg in [
            (buf+'borrow_mut a as b{borrow_mut b as c{print(b[0]);}}','exclusively borrowed'),
            (buf+'borrow_mut a as b{borrow b as c{b[0]=3;}}','assignment to const'),
            (buf+'borrow a as b{borrow_mut b as c{}}','mutable owner'),
            (buf+'borrow_mut a as b{let s=slice(b,0,2);borrow b as c{print(s[0]);}}','live slices'),
            (buf+'borrow_mut a as b{borrow b as c{drop(b);}}','declaring block'),
            (buf+'borrow a as b{let z=move b;}','local owner'),
            (buf+'unsafe{let p=&a[0];}unsafe scoped{let q=&a[1];}drop(a);','taking address for a'),
            (buf+'unsafe scoped{let p=&a[0];}unsafe{print(*p);}','expected pointer'),
            (buf+'unsafe scoped{unsafe{mmio_write32(4,1);}}','forbidden in unsafe scoped'),
            (buf+'unsafe scoped{drop(a);}','declaring block'),
            (buf+'borrow a as b{unsafe scoped{}}','unsafe inside borrow'),
            (buf+'let b=move a;print(len(a));','move to b'),
            (buf+'drop(a);let s=slice(a,0,1);','after drop'),
            (buf+'drop(a);drop(a);','already consumed by drop'),
            (buf+'let s=slice(a,0,1);end_view(s);print(s[0]);','after end_view'),
            ('let m=hashmap(1);drop(m);map_put(m,1,2);','after drop'),
            ('let v:int[]=vector(1);let z=move v;push(v,2);','move to z'),
            (res+'function f():R{let a=R(1);borrow_mut a as b{borrow b as c{return move a;}}}','exclusively borrowed'),
        ]:
            src.write_text(code)
            p=run(compiler,'check',src,code=1)
            assert msg in p.stdout+p.stderr,(code,p.stdout,p.stderr)
            total+=1
        for arch,machine in [('x86_64',62),('armv7',40),('aarch64',183),('riscv64',243)]:
            obj.unlink(missing_ok=True)
            run(compiler,'obj',sample,'--target',arch,'-o',obj)
            assert int.from_bytes(obj.read_bytes()[18:20],'little')==machine
            ir=run(compiler,'ir',sample,'--target',arch).stdout
            assert ir==run('./nxir',sample,'--target',arch).stdout
            total+=2
    probe=Path(d)/'audit.c'
    for body,diagnostic in [
        ('p[8]=0;nix_rt_free(p);','buffer overrun'),
        ('p[-1]=1;nix_rt_realloc(p,16);','buffer underrun'),
        ('nix_rt_free(p);p[3]=1;','write after free'),
        ('void *q=nix_rt_realloc(p,16);p[2]=1;nix_rt_free(q);','write after free'),
        ('nix_rt_free(p);nix_rt_free(p);','already freed pointer'),
        ('nix_rt_realloc(p,16);','leaked allocation #1 (16 bytes)'),
    ]:
        probe.write_text('#include "allocator.h"\nint main(void){unsigned char *p=nix_rt_calloc(8,1);'+body+'return 0;}')
        built.unlink(missing_ok=True)
        run('cc','-Istd',probe,'std/audit.o','-pthread','-o',built)
        assert diagnostic in run(built,code=-signal.SIGABRT).stderr
        total+=1
    # 0.43 tail-call-friendly emission: accumulator self-recursion
    # becomes a loop (checked accumulation preserved), true tail
    # calls are marked, cleanup/foreign calls are not.
    tail_cases=[
        ('function fib(n:long long):long long{if n<2{return n;}return fib(n-1)+fib(n-2);}print(fib(25));',"75025"),
        ('function fact(n:long long):long long{if n<2{return 1;}return n*fact(n-1);}print(fact(20));',"2432902008176640000"),
        ('function down(n:long long):long long{if n==0{return 0;}return down(n-1);}print(down(1000000));',"0"),
        ('function even(n:long long):long long{if n==0{return 1;}return odd(n-1);}function odd(n:long long):long long{if n==0{return 0;}return even(n-1);}print(even(1000000));',"1"),
        ('function g(n:long long,m:long long):long long{if n==0{return m;}return n+g(n-1,m+1);}print(g(100,0));',"5150"),
        ('function f(n:u64):u64{if n==0{return 0;}return n+f(n-1);}print(f(100));',"5050"),
        ('function f(n:int):int{if n==0{return 0;}return n+f(n-1);}print(f(100));',"5050"),
        ('function f(n:long long):long long{defer print(n);if n<2{return n;}return f(n-1)+f(n-2);}print(f(5));',"1\n0\n2\n1\n3\n1\n0\n2\n4\n1\n0\n2\n1\n3\n5\n5"),
        ('function g(n:long long):long long{return n+1;}function f(n:long long):long long{let a:long long[]=alloc(2);a[0]=n;return g(a[0]);}print(f(41));',"42"),
    ]
    for compiler in ('./nxc-self','./nixc'):
        for text,expected in tail_cases:
            src.write_text(text);built.unlink(missing_ok=True)
            run(compiler,'build',src,'-O2','-o',built)
            assert run(built).stdout==expected+"\n",(compiler,text)
            total+=1
        # Accumulator loop is frontend-guaranteed, also at -O0.
        src.write_text('function f(n:long long):long long{if n==0{return 0;}return 1+f(n-1);}print(f(1000000));')
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-O0','-o',built)
        assert run(built).stdout=="1000000\n",compiler
        total+=1
        # Checked accumulation still traps on overflow.
        src.write_text('function f(n:long long):long long{if n==0{return 9223372036854775807;}return 1+f(n-1);}print(f(2));')
        built.unlink(missing_ok=True)
        run(compiler,'build',src,'-O2','-o',built)
        run(built,code=101)
        total+=1
        def ir_of(text):
            src.write_text(text)
            if compiler=='./nixc':
                run(compiler,'ir',src,'-o',obj);return obj.read_text()
            return run(compiler,'ir',src).stdout
        # fib: one recursive call site remains (define + call + main).
        ir=ir_of('function fib(n:long long):long long{if n<2{return n;}return fib(n-1)+fib(n-2);}print(fib(25));')
        symbol='@nx_fib(' if compiler=='./nixc' else '@mini_fib('
        assert ir.count(symbol)==3,(compiler,ir.count(symbol))
        assert 'sadd.with.overflow' in ir,compiler
        total+=1
        ir=ir_of('function down(n:long long):long long{if n==0{return 0;}return down(n-1);}print(down(3));')
        assert 'tail call' in ir,compiler
        total+=1
        # Cleanup pending at the call site: not tail-marked.
        ir=ir_of('function g(n:long long):long long{return n+1;}function f(n:long long):long long{let a:long long[]=alloc(2);a[0]=n;return g(a[0]);}print(f(41));')
        assert 'tail call' not in ir,compiler
        total+=1
        # Foreign calls are never tail-marked.
        ir=ir_of('extern function dup(fd:int):int;function f(fd:int):int{unsafe{return dup(fd);}}print(f(1));')
        assert 'tail call' not in ir,compiler
        total+=1
    # 0.44 vector growth and reserve: minimum growth to eight
    # elements, tripling thereafter (clamped to the limit); reserve
    # least the requested total, never shrinks, preserves elements
    # and length, and traps on negative or over-limit totals.
    vector_cases=[
        ('let v:long long[]=vector(1);push(v,10);reserve(v,1000);print(len(v));for i in range(0,1000){push(v,i);}print(len(v));print(v[0]);print(v[1000]);reserve(v,5);print(pop(v));',"1\n1001\n10\n999\n999"),
        ('let v:int[]=vector(0);reserve(v,0);for i in range(0,10000){push(v,(int)i);}let t:long long=0;for i in range(0,10000){t=t+(long long)v[i];}print(t);print(len(v));',"49995000\n10000"),
        ('let v:double[]=vector(2);push(v,1.5);reserve(v,3);push(v,2.5);push(v,3.5);push(v,4.5);print(v[0]+v[3]);print(len(v));',"6\n4"),
        ('function f():long long{let v:long long[]=vector(1);reserve(v,100000);for i in range(0,100000){push(v,i);}return v[99999]+(long long)len(v);}print(f());',"199999"),
    ]
    for compiler in ('./nxc-self','./nixc'):
        for text,expected in vector_cases:
            src.write_text(text);built.unlink(missing_ok=True)
            run(compiler,'build',src,'-O2','-o',built)
            assert run(built).stdout==expected+"\n",(compiler,text)
            total+=1
        # Capacity is not length: reserved slots are not readable.
        for text in ['let v:int[]=vector(1);reserve(v,100);print(v[0]);',
                     'let v:int[]=vector(1);reserve(v,-1);',
                     'let v:int[]=vector(1);reserve(v,67108865);',
                     'let v:int[]=vector(1);push(v,1);print(v[1]);']:
            src.write_text(text);built.unlink(missing_ok=True)
            run(compiler,'build',src,'-O2','-o',built)
            run(built,code=101)
            total+=1
        # Reserve on a moved vector is rejected.
        src.write_text('let v:int[]=vector(1);let w=move v;reserve(v,10);')
        assert run(compiler,'check',src,code=1).returncode==1,compiler
        total+=1
print(total,"checks passed")
