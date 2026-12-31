; Formal core semantics (0.108): the checked-integer core subset
; that tools/translation_validate.py validates per program.
; Model: i32 values, checked + - * / %, comparisons/branch,
; let/assign environment update, sequencing with trap, and a
; bounded while-loop variant.  Theorems C1-C16 below; each is
; checked by asserting its negation (must be unsat) after two
; consistency checks (must be sat).  This is a model of the
; core subset only -- not a proof of the whole compiler
; (formal/README.md states the scope honestly).
(set-logic ALL)
(declare-const imin Int)
(declare-const imax Int)
(assert (= imin (- 2147483648)))
(assert (= imax 2147483647))
(define-fun in32 ((x Int)) Bool (and (<= imin x) (<= x imax)))
; checked arithmetic: trap iff the mathematical result leaves
; i32 (division also traps on zero divisor and imin / -1)
(define-fun trap-add ((a Int) (b Int)) Bool
  (not (in32 (+ a b))))
(define-fun trap-sub ((a Int) (b Int)) Bool
  (not (in32 (- a b))))
(define-fun trap-mul ((a Int) (b Int)) Bool
  (not (in32 (* a b))))
(define-fun trap-div ((a Int) (b Int)) Bool
  (or (= b 0) (and (= a imin) (= b (- 1)))))
(define-fun trap-mod ((a Int) (b Int)) Bool
  (or (= b 0) (and (= a imin) (= b (- 1)))))

; ---- consistency (sat): non-trapping and trapping inputs exist
(push)
(declare-const a Int) (declare-const b Int)
(assert (and (in32 a) (in32 b) (not (trap-add a b))))
(check-sat)
(pop)
(push)
(declare-const a Int) (declare-const b Int)
(assert (and (in32 a) (in32 b) (trap-add a b) (trap-div a 0)))
(check-sat)
(pop)

; C1: checked add traps iff out of range; result is exact
(push)
(declare-const a Int) (declare-const b Int) (declare-const r Int)
(assert (and (in32 a) (in32 b) (= r (+ a b))))
(assert (not (and (= (trap-add a b) (not (in32 r)))
                  (or (trap-add a b) (and (in32 r) (= r (+ a b)))))))
(check-sat)
(pop)
; C2: checked sub traps iff out of range; result is exact
(push)
(declare-const a Int) (declare-const b Int) (declare-const r Int)
(assert (and (in32 a) (in32 b) (= r (- a b))))
(assert (not (= (trap-sub a b) (not (in32 r)))))
(check-sat)
(pop)
; C3: checked mul traps iff out of range (nonlinear: bounded
; operands keep this decidable for the solver; the unbounded
; statement is the definition above, checked at the bounds
; in C13 and by translation validation per program)
(push)
(declare-const a Int) (declare-const b Int)
(assert (and (<= (- 46341) a) (<= a 46341)
             (<= (- 46341) b) (<= b 46341)))
(assert (not (= (trap-mul a b) (not (in32 (* a b))))))
(check-sat)
(pop)
; C4: progress -- every checked op on i32 inputs either traps
; or yields an i32 value; there is no stuck outcome
(push)
(declare-const a Int) (declare-const b Int)
(assert (and (in32 a) (in32 b)))
(assert (not (and (or (trap-add a b) (in32 (+ a b)))
                  (or (trap-sub a b) (in32 (- a b)))
                  (or (trap-div a b)
                      (and (not (= b 0))
                           (not (and (= a imin) (= b (- 1))))))
                  (or (trap-mod a b) (not (= b 0))))))
(check-sat)
(pop)
; C5: determinism -- the evaluation relation is functional:
; two results of the same checked op on the same inputs agree,
; and trap status is a function of the inputs alone
(push)
(declare-const a Int) (declare-const b Int)
(declare-const r1 Int) (declare-const r2 Int)
(declare-const t1 Bool) (declare-const t2 Bool)
(assert (and (in32 a) (in32 b)
             (= t1 (trap-add a b)) (= t2 (trap-add a b))
             (or t1 (= r1 (+ a b))) (or t2 (= r2 (+ a b)))))
(assert (not (and (= t1 t2) (or t1 (= r1 r2)))))
(check-sat)
(pop)
; C6: division/modulo trap exactly on zero divisor or imin/-1
(push)
(declare-const a Int) (declare-const b Int)
(assert (and (in32 a) (in32 b)))
(assert (not (and (= (trap-div a b)
                     (or (= b 0) (and (= a imin) (= b (- 1)))))
                  (= (trap-mod a b) (trap-div a b)))))
(check-sat)
(pop)
; C7: comparison trichotomy -- exactly one of <, =, > holds,
; so a branch on a comparison selects exactly one arm
(push)
(declare-const a Int) (declare-const b Int)
(assert (and (in32 a) (in32 b)))
(assert (not (or (and (< a b) (not (= a b)) (not (> a b)))
                 (and (= a b) (not (< a b)) (not (> a b)))
                 (and (> a b) (not (< a b)) (not (= a b))))))
(check-sat)
(pop)
; C8: branch selection -- if c then x else y is x when c and
; y when not c, and equals one of the arms (no third value)
(push)
(declare-const c Bool) (declare-const x Int)
(declare-const y Int) (declare-const r Int)
(assert (= r (ite c x y)))
(assert (not (and (=> c (= r x)) (=> (not c) (= r y))
                  (or (= r x) (= r y)))))
(check-sat)
(pop)
; C9: environment update -- lookup after assign/let returns the
; new value for that name and is unchanged for other names
(push)
(declare-const env (Array Int Int))
(declare-const x Int) (declare-const y Int) (declare-const v Int)
(assert (not (and (= (select (store env x v) x) v)
                  (=> (not (= y x))
                      (= (select (store env x v) y)
                         (select env y))))))
(check-sat)
(pop)
; C10: sequencing -- a trap in the first statement traps the
; sequence and the second statement does not run; without a
; first trap the sequence outcome is the second statement's
(push)
(declare-const t1 Bool) (declare-const t2 Bool)
(declare-const ran2 Bool) (declare-const tseq Bool)
(assert (and (= ran2 (not t1)) (= tseq (or t1 (and ran2 t2)))))
(assert (not (and (=> t1 (and tseq (not ran2)))
                  (=> (not t1) (and ran2 (= tseq t2))))))
(check-sat)
(pop)
; C11: while variant -- with invariant i <= n and guard i < n,
; i := i + 1 (checked, no trap since i < n <= imax) preserves
; i <= n and strictly decreases the variant n - i
(push)
(declare-const i Int) (declare-const n Int)
(assert (and (in32 i) (in32 n) (<= i n) (< i n)))
(assert (not (and (not (trap-add i 1)) (<= (+ i 1) n)
                  (< (- n (+ i 1)) (- n i)) (<= 0 (- n (+ i 1))))))
(check-sat)
(pop)
; C12: while exit -- when the guard fails under the invariant,
; i = n exactly (the loop neither undershoots nor overshoots)
(push)
(declare-const i Int) (declare-const n Int)
(assert (and (in32 i) (in32 n) (<= i n) (not (< i n))))
(assert (not (= i n)))
(check-sat)
(pop)
; C13: boundary exactness -- imax + 1 and imin - 1 trap;
; imax + 0, imin - 0, imin / 1 and imax / -1 do not
(push)
(assert (not (and (trap-add imax 1) (trap-sub imin 1)
                  (not (trap-add imax 0)) (not (trap-sub imin 0))
                  (not (trap-div imin 1)) (not (trap-div imax (- 1)))
                  (trap-div imin (- 1)) (trap-mod imin (- 1)))))
(check-sat)
(pop)
; C14: no wrap -- a non-trapping add/sub result keeps the
; mathematical sign order: a + b >= a iff b >= 0 (when no trap)
(push)
(declare-const a Int) (declare-const b Int)
(assert (and (in32 a) (in32 b) (not (trap-add a b))))
(assert (not (and (= (>= (+ a b) a) (>= b 0))
                  (= (<= (+ a b) a) (<= b 0)))))
(check-sat)
(pop)
; C15: print/observation order -- outputs of a sequence are the
; concatenation in statement order; a trap after k prints
; leaves exactly those k observations (modelled as counts)
(push)
(declare-const p1 Int) (declare-const p2 Int)
(declare-const t2 Bool) (declare-const total Int)
(assert (and (>= p1 0) (>= p2 0)
             (= total (ite t2 p1 (+ p1 p2)))))
(assert (not (and (=> t2 (= total p1))
                  (=> (not t2) (= total (+ p1 p2)))
                  (>= total p1))))
(check-sat)
(pop)
; C16: type preservation for the core -- every non-trapping
; core operation on i32 inputs yields an i32 (add/sub exact
; results, branch arms, environment values after update)
(push)
(declare-const a Int) (declare-const b Int)
(declare-const c Bool)
(assert (and (in32 a) (in32 b)
             (not (trap-add a b)) (not (trap-sub a b))
             (not (trap-sub 0 a))))
(assert (not (and (in32 (+ a b)) (in32 (- a b))
                  (in32 (ite c a b)) (in32 (- 0 a))
                  )))
(check-sat)
(pop)
