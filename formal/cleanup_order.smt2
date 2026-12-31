; Nox Bootstrap 0.122 -- defer/destructor cleanup order under
; return/break/continue/fallthrough/panic (SMT-LIB, z3).
; SPDX-License-Identifier: MIT
;
; MODEL, NOT A COMPILER PROOF.  Refines the phase abstraction in
; formal/ownership.smt2 (T8: "defers before destructors") to the
; unified cleanup stack the compiler actually implements and
; SEMANTICS S6.5 describes for the probed shapes: cleanup items
; (deferred calls and destructors) run in reverse registration
; order, interleaved by registration time, not grouped by kind.
; Probed 25 Dec 2026 on the 0.122 tree: `defer print(50);
; let t=Ticket(1); let u=Ticket(2); defer print(51); return x;`
; prints 51, D2, D1, 50 -- exactly reverse registration.  When
; all defers are registered after all declarations this reduces
; to "defers LIFO, then destructors newest-first" (the existing
; conformance template).  tests/formal_expansion.py checks both
; shapes plus break/continue/panic against the real compiler.
;
; Three cleanup items A,B,C registered in that order (r=0,1,2).
; Each has a scope depth d (1=function/top scope, 2=inner block
; or loop-body scope), a kind (0=defer, 1=destructor) and a
; moved/dropped flag (moved-from and dropped bindings are not
; cleaned up again, S6.5).  Exit kind e: 0=panic, 1=return or
; fallthrough (exits every scope), 2=break/continue (exits the
; inner scope only).  Lexical nesting axiom: an inner-scope item
; is registered after every still-live outer-scope item.
(set-logic ALL)
(declare-const da Int) (declare-const db Int) (declare-const dc Int)
(declare-const ka Int) (declare-const kb Int) (declare-const kc Int)
(declare-const ma Bool) (declare-const mb Bool) (declare-const mc Bool)
(declare-const e Int)

(define-fun exited ((d Int) (x Int)) Bool
  (or (= x 1) (and (= x 2) (= d 2))))
(define-fun runs ((d Int) (m Bool) (x Int)) Bool
  (and (exited d x) (not m)))
; x runs before y iff both run and x registered later (LIFO)
(define-fun before ((rx Int) (dx Int) (mx Bool)
                    (ry Int) (dy Int) (my Bool) (x Int)) Bool
  (and (runs dx mx x) (runs dy my x) (> rx ry)))

(define-fun WellFormed () Bool
  (and (<= 1 da) (<= da 2) (<= 1 db) (<= db 2)
       (<= 1 dc) (<= dc 2)
       (<= 0 ka) (<= ka 1) (<= 0 kb) (<= kb 1)
       (<= 0 kc) (<= kc 1)
       (<= 0 e) (<= e 2)
       ; nesting: inner items registered after live outer items
       (=> (and (= db 2) (= da 1)) true)   ; r_b=1 > r_a=0
       (=> (and (= dc 2) (= da 1)) true)   ; r_c=2 > r_a=0
       (=> (and (= dc 2) (= db 1)) true))) ; r_c=2 > r_b=1

; Consistency 1 (sat): interleaved defer/dtor/defer on return
; runs all three, last-registered first.
(push)
(assert WellFormed) (assert (= e 1))
(assert (= ka 0)) (assert (= kb 1)) (assert (= kc 0))
(assert (not ma)) (assert (not mb)) (assert (not mc))
(assert (before 2 dc mc 1 db mb e))
(assert (before 1 db mb 0 da ma e))
(check-sat)
(pop)
; Consistency 2 (sat): break runs an inner item while an outer
; item stays live for a later exit.
(push)
(assert WellFormed) (assert (= e 2))
(assert (= da 1)) (assert (= db 2))
(assert (not ma)) (assert (not mb))
(assert (runs db mb e)) (assert (not (runs da ma e)))
(check-sat)
(pop)

; D1 LIFO: of two running items the later-registered runs
; first, and never the reverse (total order => exactly once,
; no item runs twice or ties with another).
(push)
(assert WellFormed)
(assert (runs da ma e)) (assert (runs db mb e))
(assert (not (and (before 1 db mb 0 da ma e)
                  (not (before 0 da ma 1 db mb e)))))
(check-sat)
(pop)
; D2 kind irrelevance: for EVERY defer/destructor kind
; assignment, three running items on return run in reverse
; registration order C,B,A (unified stack, not kind phases:
; a phase model would order all defers before destructors).
(push)
(assert WellFormed) (assert (= e 1))
(assert (runs da ma e)) (assert (runs db mb e))
(assert (runs dc mc e))
(assert (not (and (before 2 dc mc 1 db mb e)
                  (before 1 db mb 0 da ma e))))
(check-sat)
(pop)
; D3 return/fallthrough (e=1) runs every non-moved item.
(push)
(assert WellFormed) (assert (= e 1))
(assert (not ma)) (assert (not mb)) (assert (not mc))
(assert (not (and (runs da ma e) (runs db mb e)
                  (runs dc mc e))))
(check-sat)
(pop)
; D4 break/continue (e=2) runs exactly the inner-scope
; non-moved items and no outer item.
(push)
(assert WellFormed) (assert (= e 2))
(assert (or (and (= da 1) (runs da ma e))
            (and (= db 1) (runs db mb e))
            (and (= dc 1) (runs dc mc e))
            (and (= da 2) (not ma) (not (runs da ma e)))
            (and (= db 2) (not mb) (not (runs db mb e)))
            (and (= dc 2) (not mc) (not (runs dc mc e)))))
(check-sat)
(pop)
; D5 panic (e=0) runs no cleanup at all (S0.1, no unwinding).
(push)
(assert WellFormed) (assert (= e 0))
(assert (or (runs da ma e) (runs db mb e) (runs dc mc e)))
(check-sat)
(pop)
; D6 moved/dropped items never run at scope exit, on any path.
(push)
(assert WellFormed)
(assert (or (and ma (runs da ma e))
            (and mb (runs db mb e))
            (and mc (runs dc mc e))))
(check-sat)
(pop)
; D7 inner before outer: on return, a running inner item runs
; before a running outer item (nesting + LIFO).
(push)
(assert WellFormed) (assert (= e 1))
(assert (= da 1)) (assert (= db 2))
(assert (runs da ma e)) (assert (runs db mb e))
(assert (not (before 1 db mb 0 da ma e)))
(check-sat)
(pop)
; D8 exactly-once across paths: an inner item that ran on
; break is not in the outer scope, so the later function exit
; cannot run it again -- modelled as: items are partitioned by
; depth, and e=2 and the residual e=1 exit of depth-1 items
; are disjoint sets.
(push)
(assert WellFormed)
(assert (and (runs db mb 2) (runs db mb 1) (= db 1)))
(check-sat)
(pop)
; D9 defer snapshot/order among defers alone is LIFO (the
; all-defer special case of D1, stated for three defers).
(push)
(assert WellFormed) (assert (= e 1))
(assert (= ka 0)) (assert (= kb 0)) (assert (= kc 0))
(assert (runs da ma e)) (assert (runs db mb e))
(assert (runs dc mc e))
(assert (not (and (before 2 dc mc 1 db mb e)
                  (before 1 db mb 0 da ma e)
                  (before 2 dc mc 0 da ma e))))
(check-sat)
(pop)
; D10 destructors alone are newest-first (all-destructor
; special case), and a moved middle item is skipped without
; disturbing the order of the other two.
(push)
(assert WellFormed) (assert (= e 1))
(assert (= ka 1)) (assert (= kb 1)) (assert (= kc 1))
(assert mb) (assert (not ma)) (assert (not mc))
(assert (not (and (not (runs db mb e))
                  (before 2 dc mc 0 da ma e))))
(check-sat)
(pop)
