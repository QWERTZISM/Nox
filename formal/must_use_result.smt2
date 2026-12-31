; Nox Bootstrap 0.122 -- must-use Result state model (SMT-LIB, z3).
; SPDX-License-Identifier: MIT
;
; MODEL, NOT A COMPILER PROOF.  Formalizes SEMANTICS S6.24 for ONE
; Result binding (or one bare Result expression): a fallible
; Result must not be silently discarded.  tests/formal_expansion.py
; connects the model to the real frontend with accept/reject
; templates.  Honest scope: one binding at a time (multi-binding
; ownership is formal/multi_binding.smt2), no generics/closures
; beyond "any reference counts as use", frontend-only rule.
;
; State: st 0=none 1=unchecked 2=used(checked/referenced)
;        3=explicitly discarded 4=transferred (callee owns it)
;        5=scope exited cleanly
;        under = name is _-prefixed (explicit discard form)
;        obl = checking obligation still owed by THIS binding
; Primed = successor; op selects the transition:
;  0 Bind            1 BareDiscard (no transition: reject)
;  2 ExplicitDiscard 3 Reference (is_ok/is_err/unwrap/return/
;                    transfer-arg/drop/capture, incl. in an arm)
;  4 Overwrite       5 ScopeExit
;  6 DeferDiscard (no transition: reject)
;  7 LiteralDestroy (no transition unless checked: reject)
;  8 CheckedChain    9 TransferOutBare (pop()/take() discarded:
;                    no transition: reject)
(set-logic ALL)
(declare-const st Int)   (declare-const st2 Int)
(declare-const under Bool) (declare-const under2 Bool)
(declare-const obl Bool) (declare-const obl2 Bool)
(declare-const op Int)

(define-fun Inv ((s Int) (u Bool) (o Bool)) Bool
  (and (<= 0 s) (<= s 5)
       ; obligation owed exactly while unchecked and not exempt
       (= o (and (= s 1) (not u)))))

(define-fun Frame () Bool
  (and (= under2 under)))

(define-fun Trans () Bool
  (and (<= 0 op) (<= op 9)
    (or
     ; 0 Bind: a fresh Result value arrives unchecked
     (and (= op 0) (= st 0)
          (= st2 1) Frame (= obl2 (not under)))
     ; 1 BareDiscard: deliberately no transition (S6.24 reject).
     ;   The disjunct is unsatisfiable so M2 checks rejection.
     (and (= op 1) false)
     ; 2 ExplicitDiscard: let _ = ...; / let _name = ...;
     (and (= op 2) (= st 1) under
          (= st2 3) Frame (= obl2 false))
     ; 3 Reference: any use discharges this binding's obligation;
     ;   a transfer argument moves it to the callee (st=4 is the
     ;   transfer sub-case, modelled by op 3 with st2=4 below in
     ;   the second disjunct -- here reference-in-place)
     (and (= op 3) (= st 1)
          (= st2 2) Frame (= obl2 false))
     (and (= op 3) (= st 1)
          (= st2 4) Frame (= obl2 false))
     ; 4 Overwrite: legal only when the old value was used, or
     ;   the name is _-prefixed; the new value is unchecked again
     ;   (retry pattern).  Overwriting an unchecked named value
     ;   has no transition.
     (and (= op 4) (or (= st 2) (= st 4) (and (= st 1) under))
          (= st2 1) Frame (= obl2 (not under)))
     ; 5 ScopeExit: legal only with no obligation outstanding:
     ;   used, transferred, explicitly discarded, or _-prefixed
     (and (= op 5) (not obl)
          (or (= st 2) (= st 3) (= st 4) (and (= st 1) under))
          (= st2 5) Frame (= obl2 false))
     ; 6 DeferDiscard: defer fallible(); has no transition
     (and (= op 6) false)
     ; 7 LiteralDestroy: [fallible()]; destroys unchecked: none
     (and (= op 7) false)
     ; 8 CheckedChain: [fallible()].pop().is_err(); is a reference
     (and (= op 8) (= st 1)
          (= st2 2) Frame (= obl2 false))
     ; 9 TransferOutBare: v.pop(); of Result element: no transition
     (and (= op 9) false))))

; Consistency 1: bind then reference then exit is reachable (sat).
(push)
(assert (Inv st under obl)) (assert Trans)
(assert (= op 3)) (assert (= st 1)) (assert (not under))
(assert (= st2 2)) (assert (not obl2))
(check-sat)
(pop)
; Consistency 2: _-prefixed unchecked binding may exit (sat).
(push)
(assert (Inv st under obl)) (assert Trans)
(assert (= op 5)) (assert (= st 1)) (assert under)
(assert (= st2 5))
(check-sat)
(pop)

; M1 invariant preservation.
(push)
(assert (Inv st under obl)) (assert Trans)
(assert (not (Inv st2 under2 obl2)))
(check-sat)
(pop)
; M2 bare discard is rejected: no transition for op 1.
(push)
(assert (Inv st under obl)) (assert Trans) (assert (= op 1))
(check-sat)
(pop)
; M3 an unchecked named binding cannot exit its scope.
(push)
(assert (Inv st under obl)) (assert Trans) (assert (= op 5))
(assert (= st 1)) (assert (not under))
(check-sat)
(pop)
; M4 overwriting an unchecked named value is rejected.
(push)
(assert (Inv st under obl)) (assert Trans) (assert (= op 4))
(assert (= st 1)) (assert (not under))
(check-sat)
(pop)
; M5 defer-discard, literal-destroy and bare transfer-out are
; all rejected (no transitions).
(push)
(assert (Inv st under obl)) (assert Trans)
(assert (or (= op 6) (= op 7) (= op 9)))
(check-sat)
(pop)
; M6 obligation is discharged only by reference/transfer,
; explicit discard, or scope exit of an exempt binding -- never
; silently: if obl and not obl2 then op in {3,8} (reference or
; checked chain; explicit discard requires under, so obl false).
(push)
(assert (Inv st under obl)) (assert Trans)
(assert obl) (assert (not obl2))
(assert (not (or (= op 3) (= op 8))))
(check-sat)
(pop)
; M7 retry pattern: overwrite after use re-arms the obligation
; (new value unchecked again) for a named binding.
(push)
(assert (Inv st under obl)) (assert Trans) (assert (= op 4))
(assert (or (= st 2) (= st 4))) (assert (not under))
(assert (not (and (= st2 1) obl2)))
(check-sat)
(pop)
; M8 _-prefixed bindings never owe the obligation, in any state
; reachable in one step.
(push)
(assert (Inv st under obl)) (assert Trans) (assert under)
(assert obl2)
(check-sat)
(pop)
; M9 used/transferred/discarded states cannot become unchecked
; except by an explicit overwrite (op 4).
(push)
(assert (Inv st under obl)) (assert Trans)
(assert (or (= st 2) (= st 3) (= st 4)))
(assert (= st2 1)) (assert (not (= op 4)))
(check-sat)
(pop)
; M10 scope exit is terminal for the obligation and lands in
; the exited state; no transition leaves state 5 except none.
(push)
(assert (Inv st under obl)) (assert Trans) (assert (= st 5))
(check-sat)
(pop)
