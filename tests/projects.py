"""Compiler namespace checks and local project lifecycle tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
import subprocess

nx = Path('nx').resolve()
count = 0

def run(*cmd, cwd=None, code=0, message=''):
    global count
    p = subprocess.run(cmd,cwd=cwd,text=True,capture_output=True,timeout=30)
    assert p.returncode==code and message in p.stdout+p.stderr,(cmd,p.returncode,p.stdout,p.stderr)
    count += 1
    return p.stdout

with TemporaryDirectory() as folder:
    root = Path(folder)
    a = root/'first.nx'
    b = root/'other.nx'
    entry = root/'main.nx'
    a.write_text('''namespace nums;
        public function step(x:int):int{return helper(x);}
        private function helper(x:int):int{return x+1;}
        function hidden():int{return 7;}
        public function id<T>(x:T):T{return x;}
    ''')
    b.write_text('''namespace nums;
        import "first.nx" {step as first_step};
        public function step(x:int):int{return first_step(x)+1;}
    ''')
    (root/'plain.nx').write_text('function plain():int{return 4;}')
    for driver in ('./nxc','./nxc-hybrid','./nxc-self'):
        for body,expected in [
            ('import "first.nx";print(nums::step(41));','42'),
            ('import "first.nx" as a;import "other.nx" as b;print(a::step(1));print(b::step(1));','2\n3'),
            ('import "first.nx" {step as plus,id};print(id<int>(plus(41)));','42'),
            ('import "first.nx" as a;import "./first.nx" {step};print(a::id<int>(step(41)));','42'),
            ('import "first.nx";callback F(x:int):int;let f=F(nums::step);print(invoke(f,40));print(comptime(nums::step(41)));','41\n42'),
            ('import "first.nx";import "plain.nx";print("nums::helper(0)");print(nums::step(plain()));','nums::helper(0)\n5'),
            ('import "first.nx" {step};function helper(x:int):int{return x+3;}print(step(helper(38)));','42'),
        ]:
            entry.write_text(body)
            binary=root/'program'
            binary.unlink(missing_ok=True)
            run(driver,'build',entry,'-o',binary)
            assert run(binary).strip()==expected
        for body,why in [
            ('import "first.nx";print(nums::helper(41));','private export'),
            ('import "first.nx" {hidden};','private export'),
            ('import "first.nx" {missing};','private export'),
            ('import "first.nx";import "other.nx";','duplicate module binding'),
            ('import "first.nx" {step};function step():int{return 0;}','duplicate module binding'),
            ('import "first.nx" {step};print(id<int>(1));','error:'),
            ('import "first.nx" as a;print(nums::step(1));','unknown namespace alias'),
            ('import "other.nx";print(first_step(1));','unknown function'),
            ('import "other.nx";print(nums::first_step(1));','private export'),
            ('import "plain.nx" as x;','requires a namespace'),
            ('public function x():void{}','requires a namespace'),
            ('namespace x;let a=2;','namespace requires function'),
        ]:
            entry.write_text(body)
            run(driver,'check',entry,code=1,message=why)
        entry.write_text('import "first.nx";print(nums::step(41));')
        for arch in ('armv7','aarch64','riscv64','x86_64'):
            ir=run(driver,'ir',entry,'--target',arch)
            assert ir==run('./nxir',entry,'--target',arch)
            assert 'define internal i32 @mini_nxp$' in ir
            obj=root/'test.o'
            obj.unlink(missing_ok=True)
            run(driver,'obj',entry,'--target',arch,'-o',obj)
        objects=[]
        for space in ('left','right'):
            unit=root/(space+'.nx')
            unit.write_text('namespace '+space+';public function add(x:int):int{return x+1;}')
            output=root/(space+'.o')
            output.unlink(missing_ok=True)
            run(driver,'lib',unit,'-o',output)
            objects.append(output)
        merged=root/'merged.o'
        run('ld','-r',*objects,'-o',merged)
        names=run('nm',merged)
        assert 'nxu$left$' in names and 'nxu$right$' in names
    app=root/'hello-world' 
    run(nx,'init',app)
    run(nx,'init',app,code=1,message='empty')
    run(nx,'check','--locked',cwd=app,code=1,message='missing or stale')
    run(nx,'check',cwd=app)
    run(nx,'run','--locked',cwd=app,message='42')
    run(nx,'test','--debug',cwd=app,message='PASS smoke.nx')
    (app/'tests/fail.nx').write_text('set_exit_code(3);')
    run(nx,'test',cwd=app,code=1,message='FAIL fail.nx')
    (app/'main.nx').write_text('print(arg(1));')
    run(nx,'run','--','--demo',cwd=app,message='--demo')
    original=(app/'build/hello-world').read_bytes()
    (app/'main.nx').write_text('bad();')
    run(nx,'build',cwd=app,code=1,message='unknown function')
    assert (app/'build/hello-world').read_bytes()==original
    lib=root/'library'
    run(nx,'init','--lib',lib)
    run(nx,'build',cwd=lib)
    assert (lib/'build/library.o').exists()
    run(nx,'test',cwd=lib)
    run(nx,'run',cwd=lib,code=1,message='requires an app')
    sample=root/'three packages'
    shutil.copytree('examples/packages30',sample)
    project=sample/'app'
    run(nx,'run','--locked',cwd=project,message='42')
    run(nx,'test','--locked',cwd=project,message='PASS')
    run(nx,'build','--target','armv7',cwd=project)
    assert (project/'build/calculator-armv7.o').read_bytes()[18:20]==b'\x28\x00'
    lock=project/'nix.lock'
    saved=lock.read_bytes()
    assert len(json.loads(saved)['packages'])==2
    math=sample/'math/main.nx'
    math.write_text(math.read_text().replace('x+1','x+2'))
    run(nx,'check','--locked',cwd=project,code=1,message='stale lock')
    run(nx,'build',cwd=project,code=1,message='stale lock')
    assert lock.read_bytes()==saved
    run(nx,'lock',cwd=project)
    run(nx,'run',cwd=project,message='44')
    scale=sample/'scale/nix.toml'
    spec=scale.read_text()
    scale.write_text(spec.replace('version = "1.0.0" }','version = "1.0.1" }'))
    run(nx,'lock',cwd=project,code=1,message='requires 1.0.1')
    scale.write_text(spec+'app = {path="../app",version="0.1.0"}\n')
    run(nx,'lock',cwd=project,code=1,message='dependency cycle')
    scale.write_text(spec)
    (project/'main.nx').write_text('import "pkg:unknown";')
    run(nx,'lock',cwd=project,code=1,message='undeclared dependency')
    (project/'main.nx').write_text('import "../math/main.nx";')
    run(nx,'lock',cwd=project,code=1,message='unavailable source')

with TemporaryDirectory() as folder:
    root=Path(folder)
    app=root/'sample'
    shutil.copytree('examples/modules31',app,ignore=shutil.ignore_patterns('build'))
    geo=app/'src/geo.nx'
    source=geo.read_text()
    entry=app/'main.nx'
    run(nx,'check','--locked',cwd=app)
    run(nx,'test','--locked',cwd=app,message="PASS")
    expected='42\n20\nfalse\n2\n4\n'
    assert run(nx,'run','--locked',cwd=app)==expected
    exe=app/'build/geometry'
    saved=exe.stat().st_ino
    run(nx,'build',cwd=app,message="cached")
    assert exe.stat().st_ino==saved
    for opts in [('--debug',),(),('--rebuild',)]:
        saved=exe.stat().st_ino
        run(nx,'build',*opts,cwd=app)
        assert exe.stat().st_ino!=saved
    exe.write_bytes(b'broken')
    assert run(nx,'run',cwd=app)==expected
    geo.write_text(source.replace('SCALE:int=2','SCALE:int=3'))
    assert run(nx,'run',cwd=app)=='63\n20\nfalse\n3\n4\n'
    geo.write_text(source+'bad syntax')
    run(nx,'build',cwd=app,code=1,message='error:')
    assert run(exe).startswith('63\n')
    geo.write_text(source)
    run(nx,'build','--target','armv7',cwd=app)
    run(nx,'build','--target','armv7',cwd=app,message="cached")
    entry.write_text('import "std:missing";')
    run(nx,'check',cwd=app,code=1,message='unknown standard module')
    entry.write_text('// import "pkg:bad";\nimport "std:bit"; print("import");')
    assert run('./nx-imports',entry)=='flat\nstd:bit\n'
    assert run('./nx-imports',geo)=='namespace\n'
    entry.write_text('import "std:bit"')
    run('./nx-imports',entry,code=1)
    shutil.copy(geo,root/'geo.nx')
    (root/'other.nx').write_text('''namespace geometry;
        public const SCALE:int=99;
        public struct Point {x:int;}
        private class Secret {public let x:int;public constructor(x:int){self.x=x;}}
        public struct Pair<T> {a:T;b:T;}
    ''')
    entry=root/'entry.nx'
    for driver in ('./nxc','./nxc-hybrid','./nxc-self'):
        entry.write_text('''import "geo.nx" {Point as P,Color as C, SCALE as K};
            import "other.nx" as h;
            let a:P=P(1,2);
            let b:h::Point=h::Point(3);
            let pair=h::Pair<P>(a,a);
            print(pair.a.y);print(b.x);print(K);print(h::SCALE);
            let c:C=C.Red;print(c==C.Red);
        ''')
        binary=root/'demo'
        binary.unlink(missing_ok=True)
        run(driver,'build',entry,'-o',binary)
        assert run(binary)=='2\n3\n2\n99\ntrue\n'
        for arch in ('armv7','aarch64','riscv64','x86_64'):
            assert run(driver,'ir',entry,'--target',arch)==run('./nxir',entry,'--target',arch)
        for body,why in [
            ('import "geo.nx";print(geometry::OFFSET);','private export'),
            ('import "other.nx" {Secret};','private export'),
            ('import "geo.nx" {SCALE};SCALE=3;','error:'),
            ('import "geo.nx";let p=Point(1,2);','error:'),
            ('import "std:../geo";','invalid standard module'),
            ('import "geo.nx" {SCALE,Point as SCALE};','duplicate module binding'),
        ]:
            entry.write_text(body)
            run(driver,'check',entry,code=1,message=why)

print(count,'project checks passed')
