#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 13 tranche A group 3: Option/Result combinators
(std/option.nx, std/outcome.nx, legacy std/result.nx) and
lazy iterators (std/iter.nx), against the Blood matrix
option/result/iter/core rows (ledger only, no Blood exec).

One Nox program exercises every combinator/adapter/
terminal, proves laziness with side-effect counters
(construction pulls nothing, take(0) pulls nothing, skip
pulls on first next, zip/any/all/find/collect_result
short-circuit pull counts, infinite counter/repeat/fn
sources under take), move-only payloads/elements
(Vector and a destructor-counted Ticket), and prints
seeded differential cases whose expected lines are
computed here with a Python option/result model and
itertools. Separate small programs check expect panics
(exit 101 + message), must-use Result on combinator
results, and honest compile rejects (generic closure
declaration, flatten on a non-nested Option, filter over
move-only elements, take with a mismatched element
type). Heap audit must report 0 live blocks.
"""
import itertools
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


# ---- seeded differential data + Python model ----
rng = random.Random(20261228)
DATA = [rng.randint(-20, 30) for _ in range(24)]
DATA2 = [rng.randint(0, 9) for _ in range(10)]


def vec_literal(name, values):
    lines = [f"let {name}=Vector<long long>();"]
    lines += [f"{name}.push({v});" for v in values]
    return "\n".join(lines)


def fmt(values):
    return ",".join(str(v) for v in values)


expected = {}
expected["diff_filter_map_take"] = fmt(
    [x * x for x in DATA if x % 2 == 0][:5])
expected["diff_skip_step"] = fmt(DATA[3::3])
expected["diff_enumerate"] = fmt(
    [i * 1000 + x for i, x in enumerate(DATA2, start=7)])
expected["diff_zip"] = fmt(
    [a * 100 + b for a, b in zip(DATA, DATA2)])
expected["diff_chain"] = fmt(DATA2 + DATA[:4])
expected["diff_cycle"] = fmt(
    list(itertools.islice(itertools.cycle(DATA2[:3]), 8)))
expected["diff_takewhile"] = fmt(
    list(itertools.takewhile(lambda x: x < 25, DATA)))
expected["diff_skipwhile"] = fmt(
    list(itertools.dropwhile(lambda x: x < 0, DATA)))
expected["diff_fold"] = str(sum(DATA) * 2 + 7)
expected["diff_find"] = str(next(x for x in DATA if x > 20))
expected["diff_position"] = str(
    next(i for i, x in enumerate(DATA) if x > 20))
expected["diff_any_all"] = (
    f"{1 if any(x > 29 for x in DATA) else 0},"
    f"{1 if all(x > -21 for x in DATA) else 0}")
expected["diff_nth_last_count"] = f"{DATA[5]},{DATA[-1]},{len(DATA)}"
expected["diff_min_max_sum"] = f"{min(DATA)},{max(DATA)},{sum(DATA)}"
expected["diff_filtermap"] = fmt(
    [x // 2 for x in DATA if x % 2 == 0])
expected["diff_flatmap"] = fmt(
    [y for x in DATA2[:4] for y in (x, -x)])

# Option model over encoded cases: (present, value).
OPT_CASES = [(1, 5), (0, 0), (1, -3), (1, 12), (0, 0), (1, 0)]


def opt_model(present, value):
    mapped = value * 3 + 1 if present else -999
    chained = value // 2 if present and value >= 0 else -999
    filtered = value if present and value > 4 else -999
    or_else = value if present else 77
    return f"{mapped},{chained},{filtered},{or_else}"


expected["diff_option"] = ";".join(
    opt_model(p, v) for p, v in OPT_CASES)

# Result model over encoded cases: (ok, value, error).
RES_CASES = [(1, 6, 0), (0, 0, 3), (1, -2, 0), (0, 0, 9)]


def res_model(ok, value, error):
    mapped = f"ok{value * 2}" if ok else f"err{error}"
    map_err = f"ok{value}" if ok else f"err{error + 100}"
    chained = (f"ok{value + 1}" if ok and value >= 0
               else f"err{error if not ok else 55}")
    unwrap_or_else = value if ok else error * 10
    return f"{mapped},{map_err},{chained},{unwrap_or_else}"


expected["diff_result"] = ";".join(
    res_model(o, v, e) for o, v, e in RES_CASES)

APP = r'''
import "std/iter.nx";
import "std/result_int_combinators.nx";
import "std/sync.nx";

class CallCount {
    private let state:Mutex<long long>;
    public constructor(state:Mutex<long long>) {
        self.state=move state;
    }
    public static function make():CallCount {
        return CallCount(Mutex<long long>.new(0));
    }
    public const function clone():CallCount {
        return CallCount(self.state.clone());
    }
    public const function bump():void {
        let locked=self.state.lock();
        let v=self.state.replace(0);
        self.state.set(v+1);
        let unlocked=self.state.unlock();
    }
    public const function get():long long {
        let locked=self.state.lock();
        let v=self.state.replace(0);
        self.state.set(v);
        let unlocked=self.state.unlock();
        return v;
    }
}
class Ticket {
    public let id:long long;
    private let drops:CallCount;
    public constructor(id:long long,drops:CallCount) {
        self.id=id; self.drops=move drops;
    }
    destructor() { self.drops.bump(); }
}
closure Inc(x:long long):long long;
closure Pred(x:long long):bool;
closure Supply():long long;
closure SupplyOpt():Option<long long>;
closure ToOpt(x:long long):Option<long long>;
closure ToRes(x:long long):Result<long long,int>;
closure ErrFn(e:int):int;
closure ErrSupply(e:int):long long;
closure InspectFn(x:long long):void;
closure FoldFn(acc:long long,x:long long):long long;
closure mut GenNext():Option<long long>;
closure mut GenNext2():Option<Result<long long,int>>;
closure VecLen(x:Vector<long long>):long long;
closure TicketId(x:Ticket):long long;
closure ToVec(x:long long):VecIter<long long>;
closure ErrPred(e:int):bool;
closure ErrSupplyFn():int;
closure ErrToRes(e:int):Result<long long,int>;
function show_vec(name:string,v:Vector<long long>):void {
    let out=String.from(name);
    out.append(":");
    for i in range(0,v.length()) {
        if i>0 {out.append(",");}
        out.append_i64(v.at(i));
    }
    print(out.to_string());
}
function show_pairs(name:string,
        v:Vector<Tuple2<long long,long long>>):void {
    let out=String.from(name);
    out.append(":");
    for i in range(0,v.length()) {
        if i>0 {out.append(",");}
        let pair=v.at(i);
        out.append_i64(pair.first*1000+pair.second);
    }
    print(out.to_string());
}
function counting_source(counter:CallCount,start:long long)
        :Iter<long long,FnIter<long long,GenNext>> {
    let cc=counter.clone();
    let gen:GenNext=closure mut
        [copy start:long long,move cc:CallCount]
        ():Option<long long> {
            cc.bump();
            let value=start;
            start=start+1;
            return some<long long>(value);
        };
    return iter_fn<long long,GenNext>(gen);
}
function show_res(name:string,r:Result<long long,int>):void {
    if r.is_ok() {
        let out=String.from(name);
        out.append(":ok"); out.append_i64(r.take());
        print(out.to_string());
    } else {
        let out=String.from(name);
        out.append(":err"); out.append_i64((long long)r.take_err());
        print(out.to_string());
    }
}

// ---- Option combinators ----
let o1=some<long long>(41);
let o1m=o1.map<long long,Inc>(
    closure (x:long long):long long {return x+1;});
print("opt_map:",o1m.unwrap(),o1.is_none());
let calls=CallCount.make();
let cc1=calls.clone();
let o2=none<long long>();
let o2m=o2.map<long long,Inc>(closure
    [move cc1:CallCount] (x:long long):long long {
        cc1.bump(); return x+1; });
print("opt_map_none_calls:",o2m.is_none(),calls.get());
let o3=some<long long>(10);
let o3a=o3.and_then<long long,ToOpt>(
    closure (x:long long):Option<long long> {
        if x>5 {return some<long long>(x/2);}
        return none<long long>(); });
print("opt_and_then:",o3a.unwrap());
let o4=some<long long>(3);
let o4a=o4.and_then<long long,ToOpt>(
    closure (x:long long):Option<long long> {
        if x>5 {return some<long long>(x/2);}
        return none<long long>(); });
print("opt_and_then_none:",o4a.is_none());
let cc2=calls.clone();
let o5=some<long long>(8);
let o5o=o5.or_else<SupplyOpt>(closure
    [move cc2:CallCount] ():Option<long long> {
        cc2.bump(); return some<long long>(99); });
print("opt_or_else_some:",o5o.unwrap(),calls.get());
let o6=none<long long>();
let o6o=o6.or_else<SupplyOpt>(
    closure ():Option<long long> {
        return some<long long>(99); });
print("opt_or_else_none:",o6o.unwrap());
let o7=none<long long>();
let o7o=o7.or(some<long long>(4));
let o8=some<long long>(5);
let o8o=o8.or(some<long long>(6));
let o9=some<long long>(1);
let o9a=o9.and<long long>(some<long long>(2));
let o10=none<long long>();
let o10a=o10.and<long long>(some<long long>(2));
print("opt_or_and:",o7o.unwrap(),o8o.unwrap(),
      o9a.unwrap(),o10a.is_none());
let o11=some<long long>(12);
let o11f=o11.filter<Pred>(
    closure (x:long long):bool {return x>10;});
let o12=some<long long>(2);
let o12f=o12.filter<Pred>(
    closure (x:long long):bool {return x>10;});
print("opt_filter:",o11f.unwrap(),o12f.is_none(),o12.is_none());
let o13=some<long long>(3);
let o13z=o13.zip<long long>(some<long long>(4));
let pair13=o13z.take();
let o14=some<long long>(3);
let o14z=o14.zip<long long>(none<long long>());
print("opt_zip:",pair13.first,pair13.second,o14z.is_none());
let o15=some<Option<long long>>(some<long long>(9));
let o15f=o15.flatten<long long>();
let o16=some<Option<long long>>(none<long long>());
let o16f=o16.flatten<long long>();
let o17=none<Option<long long>>();
let o17f=o17.flatten<long long>();
print("opt_flatten:",o15f.unwrap(),o16f.is_none(),o17f.is_none());
let o18=none<long long>();
print("opt_unwrap_or_else:",
      o18.unwrap_or_else<Supply>(
          closure ():long long {return 33;}));
let o19=some<long long>(6);
print("opt_map_or:",o19.map_or<long long,Inc>(100,
    closure (x:long long):long long {return x*10;}));
let o20=none<long long>();
print("opt_map_or_else:",
      o20.map_or_else<long long,Supply,Inc>(
          closure ():long long {return 7;},
          closure (x:long long):long long {return x*10;}));
let o21=some<long long>(15);
let o22=none<long long>();
print("opt_is_some_and:",
      o21.is_some_and<Pred>(
          closure (x:long long):bool {return x>10;}),
      o21.is_some(),o22.is_some_and<Pred>(
          closure (x:long long):bool {return x>10;}),
      o22.is_none_or<Pred>(
          closure (x:long long):bool {return x>10;}));
let oexp=some<long long>(21);
print("opt_expect:",oexp.expect("present"));
let o23=none<long long>();
print("opt_get_or_insert:",o23.get_or_insert(5),o23.unwrap(),
      o23.get_or_insert(6));
let o24=none<long long>();
print("opt_get_or_insert_with:",
      o24.get_or_insert_with<Supply>(
          closure ():long long {return 44;}));
let o25=some<long long>(8);
let o25t=o25.take_if<Pred>(
    closure (x:long long):bool {return x>10;});
print("opt_take_if:",o25t.is_none(),o25.unwrap());
let o26=some<long long>(8);
let o26old=o26.swap(9);
print("opt_swap:",o26old.unwrap(),o26.unwrap());
let seen=CallCount.make();
let seen_clone=seen.clone();
let o27=some<long long>(1);
let o27i=o27.inspect<InspectFn>(closure
    [move seen_clone:CallCount] (x:long long):void {
        seen_clone.bump(); });
print("opt_inspect:",o27i.unwrap(),seen.get());

// ---- Result combinators ----
let r1=Result<long long,int>.ok(20);
let r1m=r1.map<long long,Inc>(
    closure (x:long long):long long {return x*2;});
show_res("res_map_ok",move r1m);
let r2=Result<long long,int>.err(7);
let cc3=calls.clone();
let r2m=r2.map<long long,Inc>(closure
    [move cc3:CallCount] (x:long long):long long {
        cc3.bump(); return x*2; });
print("res_map_err_calls:",calls.get());
show_res("res_map_err",move r2m);
let r3=Result<long long,int>.err(7);
let r3m=r3.map_err<int,ErrFn>(
    closure (e:int):int {return e+100;});
show_res("res_map_err2",move r3m);
let r4=Result<long long,int>.ok(5);
let r4a=r4.and_then<long long,ToRes>(
    closure (x:long long):Result<long long,int> {
        if x>=0 {return Result<long long,int>.ok(x+1);}
        return Result<long long,int>.err(55); });
show_res("res_and_then",move r4a);
let r5=Result<long long,int>.err(3);
let r5o=r5.or_else<int,ErrToRes>(
    closure (e:int):Result<long long,int> {
        return Result<long long,int>.ok((long long)e*10); });
show_res("res_or_else",move r5o);
let r6=Result<long long,int>.ok(1);
let r6a=r6.and<long long>(Result<long long,int>.ok(2));
let r7=Result<long long,int>.err(9);
let r7o=r7.or<int>(Result<long long,int>.ok(4));
show_res("res_and",move r6a);
show_res("res_or",move r7o);
let r8=Result<long long,int>.err(6);
print("res_unwrap_or_else:",
      r8.unwrap_or_else<ErrSupply>(
          closure (e:int):long long {return (long long)e*10;}));
let r9=Result<long long,int>.ok(3);
print("res_map_or:",r9.map_or<long long,Inc>(100,
    closure (x:long long):long long {return x*10;}));
let r10=Result<long long,int>.err(2);
print("res_map_or_else:",
      r10.map_or_else<long long,ErrSupply,Inc>(
          closure (e:int):long long {return (long long)e;},
          closure (x:long long):long long {return x*10;}));
let r11=Result<long long,int>.ok(30);
let r12=Result<long long,int>.err(1);
print("res_is_ok_and:",
      r11.is_ok_and<Pred>(
          closure (x:long long):bool {return x>10;}),
      r12.is_err_and<ErrPred>(
          closure (e:int):bool {return e>0;}));
let rexp=Result<long long,int>.ok(17);
let rexp_err=Result<long long,int>.err(23);
print("res_expect:",rexp.expect("ok"),
      rexp_err.expect_err("err"));
let r13=Result<long long,int>.ok(40);
let r13ok=r13.ok();
let r14=Result<long long,int>.err(41);
let r14err=r14.err();
let r15=Result<long long,int>.err(42);
let r15ok=r15.ok();
print("res_ok_err:",r13ok.unwrap(),r14err.unwrap(),
      r15ok.is_none());
let r16=Result<Option<long long>,int>.ok(some<long long>(11));
let r16t=r16.transpose<long long>();
let r16inner=r16t.take();
let r17=Result<Option<long long>,int>.ok(none<long long>());
let r17t=r17.transpose<long long>();
let r18=Result<Option<long long>,int>.err(13);
let r18t=r18.transpose<long long>();
let r18inner=r18t.take();
print("res_transpose:",r16inner.unwrap(),r17t.is_none(),
      r18inner.unwrap_err());
let o28=some<Result<long long,int>>(
    Result<long long,int>.ok(51));
let o28t=option_transpose<long long,int>(move o28);
let o28inner=o28t.take();
let o29=none<Result<long long,int>>();
let o29t=option_transpose<long long,int>(move o29);
let o29inner=o29t.take();
let o30=some<Result<long long,int>>(
    Result<long long,int>.err(52));
let o30t=option_transpose<long long,int>(move o30);
print("opt_transpose:",o28inner.unwrap(),o29inner.is_none(),
      o30t.unwrap_err());
let r19=Result<Result<long long,int>,int>.ok(
    Result<long long,int>.ok(61));
let r19f=r19.flatten<long long>();
let r20=Result<Result<long long,int>,int>.err(62);
let r20f=r20.flatten<long long>();
show_res("res_flatten_ok",move r19f);
show_res("res_flatten_err",move r20f);
let o31=some<long long>(71);
let o31r=option_ok_or<long long,int>(move o31,72);
let o32=none<long long>();
let o32r=option_ok_or_else<long long,int,ErrSupplyFn>(move o32,
    closure ():int {return 73;});
show_res("opt_ok_or",move o31r);
show_res("opt_ok_or_else",move o32r);

// ---- legacy int forms ----
let l1=optional_int_map(some_int(1),
    closure (x:long long):long long {return x+1;});
let l2=result_int_map_err(io_result(-5),
    closure (e:int):int {return e-100;});
let l3=result_int_unwrap_or_else(io_result(-3),
    closure (e:int):long long {return (long long)e*10;});
let l4=result_int_ok(io_result(4));
print("legacy:",l1.present,l1.value,l2.ok,l2.error,l3,
      optional_int_expect(some_int(9),"present"),l4.value);

// ---- move-only payloads ----
let drops=CallCount.make();
let ot=some<Ticket>(Ticket(101,drops.clone()));
let otm=ot.map<long long,TicketId>(
    closure (x:Ticket):long long {return x.id;});
print("moveonly_opt_map:",otm.unwrap(),drops.get());
let rt=Result<Ticket,int>.ok(Ticket(102,drops.clone()));
let rtok=rt.ok();
let ticket102=rtok.take();
print("moveonly_res_ok:",ticket102.id,drops.get());
let vz=Vector<long long>();
vz.push(1); vz.push(2); vz.push(3);
let ov=some<Vector<long long>>(move vz);
let ovm=ov.map<long long,VecLen>(
    closure (x:Vector<long long>):long long {
        return x.length(); });
print("moveonly_opt_vec:",ovm.unwrap());

// ---- iter sources/adapters/terminals ----
let src1=iter_counter(10,5);
let take1=src1.take<long long>(4);
show_vec("iter_counter_take",take1.collect());
let src2=iter_repeat<long long>(7,-1);
let take2=src2.take<long long>(3);
show_vec("iter_repeat_inf",take2.collect());
let src3=iter_range(10,0,-3);
show_vec("iter_range_neg",src3.collect());
let src4=iter_once<long long>(42);
let src5=iter_empty<long long>();
print("iter_once_empty:",src4.count(),src5.count());
let bytes_src=iter_bytes(String.from("AB"));
show_vec("iter_bytes",bytes_src.collect());
let vitems=Vector<long long>();
vitems.push(5); vitems.push(6); vitems.push(7);
let vsrc=iter_vector<long long>(move vitems);
show_vec("iter_vector",vsrc.collect());
let raw=VecIter<long long>(vitems2());
print("iter_raw_remaining:",raw.remaining());
let raw_collect=iter_collect<long long,VecIter<long long>>(move raw);
show_vec("iter_raw_collect",move raw_collect);

// laziness: construction pulls nothing
let pulls=CallCount.make();
let lazy_src=counting_source(pulls.clone(),0);
let lazy_map=lazy_src.map<long long,Inc>(
    closure (x:long long):long long {return x*2;});
let lazy_filter=lazy_map.filter<Pred>(
    closure (x:long long):bool {return x%4==0;});
let lazy_take=lazy_filter.take<long long>(3);
print("lazy_construction_pulls:",pulls.get());
show_vec("lazy_collect",lazy_take.collect());
print("lazy_collect_pulls:",pulls.get());
let pulls2=CallCount.make();
let skip_src=counting_source(pulls2.clone(),100);
let skipped=skip_src.skip<long long>(2);
print("lazy_skip_construction_pulls:",pulls2.get());
let first_skipped=skipped.next();
print("lazy_skip_first:",first_skipped.unwrap(),pulls2.get());
let pulls3=CallCount.make();
let zero_src=counting_source(pulls3.clone(),0);
let zero_take=zero_src.take<long long>(0);
show_vec("lazy_take0",zero_take.collect());
print("lazy_take0_pulls:",pulls3.get());
let pulls4=CallCount.make();
let zip_left=iter_empty<long long>();
let zip_right=counting_source(pulls4.clone(),0);
let zipped=zip_left.zip<long long,
    FnIter<long long,GenNext>>(move zip_right);
let zip_out=zipped.collect();
print("lazy_zip_left_empty:",zip_out.length(),pulls4.get());
let pulls5=CallCount.make();
let any_src=counting_source(pulls5.clone(),0);
print("lazy_any:",any_src.any<Pred>(
    closure (x:long long):bool {return x>=5;}),pulls5.get());
let pulls6=CallCount.make();
let all_src=counting_source(pulls6.clone(),0);
print("lazy_all:",all_src.all<Pred>(
    closure (x:long long):bool {return x<3;}),pulls6.get());
let pulls7=CallCount.make();
let find_src=counting_source(pulls7.clone(),50);
let found=find_src.find<Pred>(
    closure (x:long long):bool {return x>1000;});
print("lazy_find_inf:",found.unwrap(),pulls7.get());

// collect_result short-circuits at first Err
let pulls8=CallCount.make();
let cc8=pulls8.clone();
let res_gen:GenNext2=closure mut
    [copy step:long long,move cc8:CallCount]
    ():Option<Result<long long,int>> {
        cc8.bump();
        step=step+1;
        if step==3 {
            return some<Result<long long,int>>(
                Result<long long,int>.err(99));
        }
        return some<Result<long long,int>>(
            Result<long long,int>.ok(step));
    };
let res_src=iter_fn<Result<long long,int>,GenNext2>(res_gen);
let collected=res_src.collect_result<long long,int>();
print("iter_collect_result_err:",collected.unwrap_err(),
      pulls8.get());
let ok_src=iter_range(1,4,1);
let ok_map=ok_src.map<Result<long long,int>,ToRes>(
    closure (x:long long):Result<long long,int> {
        return Result<long long,int>.ok(x*10); });
let ok_collected=ok_map.collect_result<long long,int>();
show_vec("iter_collect_result_ok",ok_collected.take());

// move-only elements through iter
let outer=Vector<Vector<long long>>();
let inner_a=Vector<long long>(); inner_a.push(1);
let inner_b=Vector<long long>();
inner_b.push(2); inner_b.push(3);
outer.push(move inner_a); outer.push(move inner_b);
let outer_src=iter_vector<Vector<long long>>(move outer);
let outer_map=outer_src.map<long long,VecLen>(
    closure (x:Vector<long long>):long long {
        return x.length(); });
show_vec("iter_moveonly_map",outer_map.collect());
let ticket_vec=Vector<Ticket>();
ticket_vec.push(Ticket(201,drops.clone()));
ticket_vec.push(Ticket(202,drops.clone()));
ticket_vec.push(Ticket(203,drops.clone()));
let ticket_src=iter_vector<Ticket>(move ticket_vec);
let ticket_take=ticket_src.take<Ticket>(1);
let ticket_out=ticket_take.collect();
drop(ticket_take);
print("iter_moveonly_drop_remainder:",ticket_out.length(),
      drops.get());

// ---- seeded differential (expected from Python) ----
__DATA__
__DATA2__
let d1=iter_vector<long long>(data.clone());
let d1f=d1.filter<Pred>(
    closure (x:long long):bool {return x%2==0;});
let d1m=d1f.map<long long,Inc>(
    closure (x:long long):long long {return x*x;});
let d1t=d1m.take<long long>(5);
show_vec("diff_filter_map_take",d1t.collect());
let d2=iter_vector<long long>(data.clone());
let d2s=d2.skip<long long>(3);
let d2step=d2s.step_by<long long>(3);
show_vec("diff_skip_step",d2step.collect());
let d3=iter_vector<long long>(data2.clone());
let d3e=d3.enumerate<long long>(7);
show_pairs("diff_enumerate",d3e.collect());
let d4=iter_vector<long long>(data.clone());
let d4z=d4.zip<long long,VecIter<long long>>(
    iter_vector<long long>(data2.clone()));
let d4pairs=d4z.collect();
let d4flat=Vector<long long>();
for i in range(0,d4pairs.length()) {
    let pair=d4pairs.at(i);
    d4flat.push(pair.first*100+pair.second);
}
show_vec("diff_zip",move d4flat);
let d5=iter_vector<long long>(data2.clone());
let d5head=iter_vector<long long>(data.clone());
let d5take=d5head.take<long long>(4);
let d5chain=d5.chain<TakeIter<long long,VecIter<long long>>>(
    move d5take);
show_vec("diff_chain",d5chain.collect());
let d6src=iter_vector<long long>(data2.clone());
let d6take=d6src.take<long long>(3);
let d6cycle=d6take.cycle<long long>();
let d6out=d6cycle.take<long long>(8);
show_vec("diff_cycle",d6out.collect());
let d7=iter_vector<long long>(data.clone());
let d7tw=d7.take_while<Pred>(
    closure (x:long long):bool {return x<25;});
show_vec("diff_takewhile",d7tw.collect());
let d8=iter_vector<long long>(data.clone());
let d8sw=d8.skip_while<Pred>(
    closure (x:long long):bool {return x<0;});
show_vec("diff_skipwhile",d8sw.collect());
let d9=iter_vector<long long>(data.clone());
print("diff_fold:",d9.fold<long long,FoldFn>(7,
    closure (acc:long long,x:long long):long long {
        return acc+x*2; }));
let d10=iter_vector<long long>(data.clone());
let d10found=d10.find<Pred>(
    closure (x:long long):bool {return x>20;});
print("diff_find:",d10found.unwrap());
let d11=iter_vector<long long>(data.clone());
let d11pos=d11.position<Pred>(
    closure (x:long long):bool {return x>20;});
print("diff_position:",d11pos.unwrap());
let d12=iter_vector<long long>(data.clone());
let d12any=d12.any<Pred>(
    closure (x:long long):bool {return x>29;});
let d13=iter_vector<long long>(data.clone());
let d13all=d13.all<Pred>(
    closure (x:long long):bool {return x>-21;});
let any_flag:long long=0;
if d12any {any_flag=1;}
let all_flag:long long=0;
if d13all {all_flag=1;}
let any_all_out=String.from("diff_any_all:");
any_all_out.append_i64(any_flag);
any_all_out.append(",");
any_all_out.append_i64(all_flag);
print(any_all_out.to_string());
let d14=iter_vector<long long>(data.clone());
let d14nth=d14.nth(5);
let d15=iter_vector<long long>(data.clone());
let d15last=d15.last();
let d16=iter_vector<long long>(data.clone());
let nth_out=String.from("diff_nth_last_count:");
nth_out.append_i64(d14nth.unwrap());
nth_out.append(",");
nth_out.append_i64(d15last.unwrap());
nth_out.append(",");
nth_out.append_i64(d16.count());
print(nth_out.to_string());
let raw_min=VecIter<long long>(data.clone());
let min_out=iter_min_i64<VecIter<long long>>(move raw_min);
let raw_max=VecIter<long long>(data.clone());
let max_out=iter_max_i64<VecIter<long long>>(move raw_max);
let raw_sum=VecIter<long long>(data.clone());
let mms_out=String.from("diff_min_max_sum:");
mms_out.append_i64(min_out.unwrap());
mms_out.append(",");
mms_out.append_i64(max_out.unwrap());
mms_out.append(",");
mms_out.append_i64(
    iter_sum_i64<VecIter<long long>>(move raw_sum));
print(mms_out.to_string());
let d17=iter_vector<long long>(data.clone());
let d17fm=d17.filter_map<long long,ToOpt>(
    closure (x:long long):Option<long long> {
        if x%2==0 {return some<long long>(x/2);}
        return none<long long>(); });
show_vec("diff_filtermap",d17fm.collect());
let d18=iter_vector<long long>(data2.clone());
let d18take=d18.take<long long>(4);
let d18flat=d18take.flat_map<long long,ToVec,
    VecIter<long long>>(
    closure (x:long long):VecIter<long long> {
        let v=Vector<long long>();
        v.push(x); v.push(-x);
        return VecIter<long long>(move v); });
show_vec("diff_flatmap",d18flat.collect());

// option/result differential over encoded cases
__OPT_CASES__
__RES_CASES__
'''

APP = APP.replace(
    "function show_vec",
    "function vitems2():Vector<long long> {\n"
    "    let v=Vector<long long>();\n"
    "    v.push(8); v.push(9);\n"
    "    return move v;\n"
    "}\n"
    "function show_vec", 1)
# counting_source closure captures step-like start by copy
APP = APP.replace("[copy step:long long,move cc8:CallCount]",
                  "[copy step:long long,move cc8:CallCount]")
APP = APP.replace(
    "let res_gen:GenNext2=closure mut",
    "let step:long long=0;\nlet res_gen:GenNext2=closure mut")

# differential case drivers appended to APP
opt_driver = []
opt_driver.append('let opt_out=String.from("diff_option:");')
for i, (p, v) in enumerate(OPT_CASES):
    if i:
        opt_driver.append('opt_out.append(";");')
    opt_driver.append(f"let oc{i}=none<long long>();")
    if p:
        opt_driver.append(f"oc{i}.replace({v});")
    opt_driver.append(
        f"let oc{i}m=oc{i}.map<long long,Inc>("
        "closure (x:long long):long long {return x*3+1;});")
    opt_driver.append(
        f"opt_out.append_i64(oc{i}m.unwrap_or(-999));")
    opt_driver.append('opt_out.append(",");')
    opt_driver.append(f"let od{i}=none<long long>();")
    if p:
        opt_driver.append(f"od{i}.replace({v});")
    opt_driver.append(
        f"let od{i}a=od{i}.and_then<long long,ToOpt>("
        "closure (x:long long):Option<long long> {"
        "if x>=0 {return some<long long>(x/2);}"
        "return none<long long>(); });")
    opt_driver.append(
        f"opt_out.append_i64(od{i}a.unwrap_or(-999));")
    opt_driver.append('opt_out.append(",");')
    opt_driver.append(f"let oe{i}=none<long long>();")
    if p:
        opt_driver.append(f"oe{i}.replace({v});")
    opt_driver.append(
        f"let oe{i}f=oe{i}.filter<Pred>("
        "closure (x:long long):bool {return x>4;});")
    opt_driver.append(
        f"opt_out.append_i64(oe{i}f.unwrap_or(-999));")
    opt_driver.append('opt_out.append(",");')
    opt_driver.append(f"let of{i}=none<long long>();")
    if p:
        opt_driver.append(f"of{i}.replace({v});")
    opt_driver.append(
        f"let of{i}o=of{i}.or_else<SupplyOpt>("
        "closure ():Option<long long> {"
        "return some<long long>(77); });")
    opt_driver.append(
        f"opt_out.append_i64(of{i}o.unwrap_or(-999));")
opt_driver.append("print(opt_out.to_string());")

res_driver = []
res_driver.append('let res_out=String.from("diff_result:");')
for i, (ok, v, e) in enumerate(RES_CASES):
    if i:
        res_driver.append('res_out.append(";");')
    ctor = (f"Result<long long,int>.ok({v})" if ok
            else f"Result<long long,int>.err({e})")
    for suffix, call in [
        ("m", ".map<long long,Inc>("
              "closure (x:long long):long long "
              "{return x*2;})"),
        ("e", ".map_err<int,ErrFn>("
              "closure (e:int):int {return e+100;})"),
        ("a", ".and_then<long long,ToRes>("
              "closure (x:long long)"
              ":Result<long long,int> {"
              "if x>=0 {return "
              "Result<long long,int>.ok(x+1);}"
              "return Result<long long,int>.err(55); })"),
    ]:
        res_driver.append(f"let rc{i}{suffix}={ctor};")
        res_driver.append(
            f"let rc{i}{suffix}r=rc{i}{suffix}{call};")
        res_driver.append(
            f"if rc{i}{suffix}r.is_ok() {{"
            f"res_out.append(\"ok\");"
            f"res_out.append_i64(rc{i}{suffix}r.take());"
            f"}} else {{"
            f"res_out.append(\"err\");"
            f"res_out.append_i64("
            f"(long long)rc{i}{suffix}r.take_err());}}")
        res_driver.append('res_out.append(",");')
    res_driver.append(f"let rc{i}u={ctor};")
    res_driver.append(
        f"res_out.append_i64(rc{i}u.unwrap_or_else<ErrSupply>("
        "closure (e:int):long long "
        "{return (long long)e*10;}));")
res_driver.append("print(res_out.to_string());")

APP = APP.replace("__DATA__", vec_literal("data", DATA))
APP = APP.replace("__DATA2__", vec_literal("data2", DATA2))
APP = APP.replace("__OPT_CASES__", "\n".join(opt_driver))
APP = APP.replace("__RES_CASES__", "\n".join(res_driver))

FIXED = {
    "opt_map:": "42 true",
    "opt_map_none_calls:": "true 0",
    "opt_and_then:": "5",
    "opt_and_then_none:": "true",
    "opt_or_else_some:": "8 0",
    "opt_or_else_none:": "99",
    "opt_or_and:": "4 5 2 true",
    "opt_filter:": "12 true true",
    "opt_zip:": "3 4 true",
    "opt_flatten:": "9 true true",
    "opt_unwrap_or_else:": "33",
    "opt_map_or:": "60",
    "opt_map_or_else:": "7",
    "opt_is_some_and:": "true true false true",
    "opt_expect:": "21",
    "opt_get_or_insert:": "5 5 5",
    "opt_get_or_insert_with:": "44",
    "opt_take_if:": "true 8",
    "opt_swap:": "8 9",
    "opt_inspect:": "1 1",
    "res_map_ok:": "ok40",
    "res_map_err_calls:": "0",
    "res_map_err:": "err7",
    "res_map_err2:": "err107",
    "res_and_then:": "ok6",
    "res_or_else:": "ok30",
    "res_and:": "ok2",
    "res_or:": "ok4",
    "res_unwrap_or_else:": "60",
    "res_map_or:": "30",
    "res_map_or_else:": "2",
    "res_is_ok_and:": "true true",
    "res_expect:": "17 23",
    "res_ok_err:": "40 41 true",
    "res_transpose:": "11 true 13",
    "opt_transpose:": "51 true 52",
    "res_flatten_ok:": "ok61",
    "res_flatten_err:": "err62",
    "opt_ok_or:": "ok71",
    "opt_ok_or_else:": "err73",
    "legacy:": "true 2 false -105 -30 9 4",
    "moveonly_opt_map:": "101 1",
    "moveonly_res_ok:": "102 1",
    "moveonly_opt_vec:": "3",
    "iter_counter_take:": "10,15,20,25",
    "iter_repeat_inf:": "7,7,7",
    "iter_range_neg:": "10,7,4,1",
    "iter_once_empty:": "1 0",
    "iter_bytes:": "65,66",
    "iter_vector:": "5,6,7",
    "iter_raw_remaining:": "2",
    "iter_raw_collect:": "8,9",
    "lazy_construction_pulls:": "0",
    "lazy_collect:": "0,4,8",
    "lazy_collect_pulls:": "5",
    "lazy_skip_construction_pulls:": "0",
    "lazy_skip_first:": "102 3",
    "lazy_take0:": "",
    "lazy_take0_pulls:": "0",
    "lazy_zip_left_empty:": "0 0",
    "lazy_any:": "true 6",
    "lazy_all:": "false 4",
    "lazy_find_inf:": "1001 952",
    "iter_collect_result_err:": "99 3",
    "iter_collect_result_ok:": "10,20,30",
    "iter_moveonly_map:": "1,2",
    "iter_moveonly_drop_remainder:": "1 3",
}
for name, value in expected.items():
    FIXED[name + ":"] = value


def build(tmp, src, name="t"):
    p = tmp / f"{name}.nx"
    p.write_text(src)
    exe = tmp / f"{name}bin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [FRONTEND, "build", str(p), "--audit-heap", "-O2",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=120, cwd=ROOT)
    return r, exe


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        # Main program: imports resolve relative to ROOT
        # only when the source sits in ROOT; write it there
        # via a temp file in ROOT and clean up.
        src_path = ROOT / ".item13a_tmp.nx"
        exe_path = tmp / "appbin"
        try:
            src_path.write_text(APP)
            r = subprocess.run(
                [FRONTEND, "build", str(src_path),
                 "--audit-heap", "-O2", "-o", str(exe_path)],
                capture_output=True, text=True, timeout=180,
                cwd=ROOT)
        finally:
            if src_path.exists():
                src_path.unlink()
        check("app builds", r.returncode == 0,
              (r.stdout + r.stderr)[:600])
        if r.returncode == 0:
            q = subprocess.run([str(exe_path)],
                               capture_output=True, text=True,
                               timeout=60)
            check("app runs", q.returncode == 0,
                  f"rc={q.returncode} err={q.stderr[:300]}")
            check("heap audit 0 live",
                  "0 live blocks, 0 live bytes" in q.stderr,
                  q.stderr[:200])
            lines = {}
            for line in q.stdout.splitlines():
                if ":" in line:
                    key, _, rest = line.partition(":")
                    lines[key + ":"] = rest.strip()
            for key, want in FIXED.items():
                check(f"line {key}", lines.get(key) == want,
                      f"got {lines.get(key)!r} want {want!r}")
            check("no extra lines",
                  set(lines) == set(FIXED),
                  f"extra={set(lines) - set(FIXED)} "
                  f"missing={set(FIXED) - set(lines)}")

        # Panic programs: expect messages, range step 0.
        panics = [
            ("opt expect panic",
             'import "std/option.nx";\n'
             "let o=none<long long>();\n"
             'print(o.expect("need a value here"));\n',
             "need a value here"),
            ("res expect panic",
             'import "std/outcome.nx";\n'
             "let r=Result<long long,int>.err(3);\n"
             'print(r.expect("need ok here"));\n',
             "need ok here"),
            ("range step zero panic",
             'import "std/iter.nx";\n'
             "let it=iter_range(0,10,0);\n"
             "let first=it.next();\n"
             "print(first.unwrap());\n",
             "RangeIter step must not be zero"),
        ]
        for i, (name, src, needle) in enumerate(panics):
            p = ROOT / f".item13a_panic{i}.nx"
            exe = tmp / f"panic{i}bin"
            try:
                p.write_text(src)
                r = subprocess.run(
                    [FRONTEND, "build", str(p), "-O2",
                     "-o", str(exe)],
                    capture_output=True, text=True,
                    timeout=120, cwd=ROOT)
            finally:
                if p.exists():
                    p.unlink()
            if r.returncode != 0:
                check(name, False,
                      f"build rejected: "
                      f"{(r.stdout + r.stderr)[:300]}")
                continue
            q = subprocess.run([str(exe)],
                               capture_output=True, text=True,
                               timeout=30)
            check(name,
                  q.returncode == 101 and needle in q.stderr,
                  f"rc={q.returncode} err={q.stderr[:200]!r}")

        # Compile rejects: honest language limits and
        # must-use preservation.
        rejects = [
            ("generic closure decl rejected",
             "closure MapFn<T,U>(x:T):U;\nprint(1);\n",
             "expected ("),
            ("must-use on Result.map result",
             'import "std/outcome.nx";\n'
             "closure Inc(x:long long):long long;\n"
             "let r=Result<long long,int>.ok(1);\n"
             "r.map<long long,Inc>("
             "closure (x:long long):long long "
             "{return x+1;});\n",
             "Result must be used"),
            ("must-use on collect_result",
             'import "std/iter.nx";\n'
             "closure ToRes(x:long long)"
             ":Result<long long,int>;\n"
             "let src=iter_range(0,3,1);\n"
             "let mapped=src.map<Result<long long,int>,"
             "ToRes>(closure (x:long long)"
             ":Result<long long,int> {return "
             "Result<long long,int>.ok(x); });\n"
             "mapped.collect_result<long long,int>();\n",
             "Result must be used"),
            ("flatten on non-nested Option rejected",
             'import "std/option.nx";\n'
             "let o=some<long long>(1);\n"
             "let f=o.flatten<long long>();\n"
             "print(f.unwrap());\n",
             ""),
            ("filter over move-only rejected",
             'import "std/iter.nx";\n'
             "closure VecPred(x:Vector<long long>):bool;\n"
             "let outer=Vector<Vector<long long>>();\n"
             "let src=iter_vector<Vector<long long>>"
             "(move outer);\n"
             "let filtered=src.filter<VecPred>("
             "closure (x:Vector<long long>):bool "
             "{return x.length()>0; });\n"
             "let out=filtered.collect();\n"
             "print(out.length());\n",
             ""),
            ("take element-type mismatch rejected",
             'import "std/iter.nx";\n'
             "let src=iter_range(0,3,1);\n"
             "let taken=src.take<string>(2);\n"
             "let out=taken.collect();\n"
             "print(out.length());\n",
             ""),
        ]
        for i, (name, src, needle) in enumerate(rejects):
            p = ROOT / f".item13a_reject{i}.nx"
            exe = tmp / f"reject{i}bin"
            try:
                p.write_text(src)
                r = subprocess.run(
                    [FRONTEND, "build", str(p), "-O2",
                     "-o", str(exe)],
                    capture_output=True, text=True,
                    timeout=120, cwd=ROOT)
            finally:
                if p.exists():
                    p.unlink()
            out = r.stdout + r.stderr
            check(name,
                  r.returncode != 0 and needle in out,
                  f"rc={r.returncode} out={out[:300]!r}")

    print(f"{checks - len(failures)}/{checks} checks passed")
    if failures:
        print("FAILURES:", *failures, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
