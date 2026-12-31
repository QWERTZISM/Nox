; Nox Bootstrap 0.117 -- group borrowing / churn model (SMT-LIB, z3).
; SPDX-License-Identifier: MIT
;
; MODEL, NOT A COMPILER PROOF.  Valen-inspired group borrowing:
; inside an exclusive borrow, further borrow/borrow_mut of the owner
; joins one alias group, so several mutable aliases coexist.  What
; invalidates is churn -- drop/move/resize of the owner, or a live
; child-group view (slice) at a reborrow -- not mutation through an
; alias.  This file formalizes that state machine for ONE owner and
; machine-checks the safety theorems below; tests/valen_group.py
; connects the model to the real compiler with accept/reject cases.
; Honest scope: one owner, no closures/FFI/unsafe, no cross-function
; borrows; the compiler is not proven to implement this for all
; programs (formal/README.md).
;
; State: alive (owner not churned), muta (mutable group aliases),
; shara (shared aliases inside the group), shared0 (shared borrow
; with no exclusive group), slice (live child-group view),
; cleanup (owner destructor runs).  Primed = successor; op selects.
; 0 BorrowMutBegin  1 GroupJoinMut   2 GroupJoinShared
; 3 AliasWrite      4 SliceBegin     5 SliceEnd
; 6 AliasEndMut     7 AliasEndShared 8 Churn (drop/move/resize)
; 9 SharedBegin    10 SharedEnd     11 UpgradeMut (no transition:
;    joining borrow_mut from a shared borrow is rejected)

(declare-const alive Bool)  (declare-const alive2 Bool)
(declare-const muta Int)    (declare-const muta2 Int)
(declare-const shara Int)   (declare-const shara2 Int)
(declare-const shared0 Int) (declare-const shared02 Int)
(declare-const slice Bool)  (declare-const slice2 Bool)
(declare-const cleanup Int) (declare-const cleanup2 Int)
(declare-const op Int)

(define-fun Inv ((al Bool) (m Int) (sh Int) (s0 Int)
                  (sl Bool) (cl Int)) Bool
  (and (<= 0 m) (<= 0 sh) (<= 0 s0)
       ; aliases and child views exist only on a live owner
       (=> (or (> m 0) (> sh 0) (> s0 0) sl) al)
       ; group aliases exist only inside an exclusive group
       (=> (> sh 0) (> m 0))
       ; a shared borrow and an exclusive group never coexist
       (not (and (> s0 0) (> m 0)))
       ; cleanup at most once, and only after churn
       (or (= cl 0) (= cl 1))
       (=> (= cl 1) (not al))))

(define-fun Frame () Bool
  (and (= alive2 alive) (= muta2 muta) (= shara2 shara)
       (= shared02 shared0) (= slice2 slice)
       (= cleanup2 cleanup)))

(define-fun Trans () Bool
  (and (<= 0 op) (<= op 11)
    (or
     ; 0 first exclusive borrow: live, unborrowed, no live slice
     (and (= op 0) alive (= muta 0) (= shared0 0) (not slice)
          (= alive2 alive) (= muta2 1) (= shara2 shara)
          (= shared02 shared0) (= slice2 slice)
          (= cleanup2 cleanup))
     ; 1 group join (mutable): exclusive group exists, no live
     ;   child-group slice (churn rule at reborrow)
     (and (= op 1) alive (> muta 0) (not slice)
          (= alive2 alive) (= muta2 (+ muta 1)) (= shara2 shara)
          (= shared02 shared0) (= slice2 slice)
          (= cleanup2 cleanup))
     ; 2 group join (shared): same churn rule
     (and (= op 2) alive (> muta 0) (not slice)
          (= alive2 alive) (= muta2 muta) (= shara2 (+ shara 1))
          (= shared02 shared0) (= slice2 slice)
          (= cleanup2 cleanup))
     ; 3 write through a mutable alias: mutation is not churn;
     ;   every other alias and the owner stay valid
     (and (= op 3) alive (> muta 0) Frame)
     ; 4 child-group slice begins under a live owner/group
     (and (= op 4) alive (not slice)
          (= alive2 alive) (= muta2 muta) (= shara2 shara)
          (= shared02 shared0) (= slice2 true)
          (= cleanup2 cleanup))
     ; 5 slice ends (explicit end_view or precise shortening)
     (and (= op 5) slice
          (= alive2 alive) (= muta2 muta) (= shara2 shara)
          (= shared02 shared0) (= slice2 false)
          (= cleanup2 cleanup))
     ; 6/7 alias lexical end
     (and (= op 6) (> muta 0)
          (= alive2 alive) (= muta2 (- muta 1))
          ; last mutable alias leaving ends the group: shared
          ; group aliases are lexically inside it, so none remain
          (= shara2 (ite (= muta 1) 0 shara))
          (= shared02 shared0) (= slice2 slice)
          (= cleanup2 cleanup))
     (and (= op 7) (> shara 0)
          (= alive2 alive) (= muta2 muta) (= shara2 (- shara 1))
          (= shared02 shared0) (= slice2 slice)
          (= cleanup2 cleanup))
     ; 8 churn: drop/move/resize requires no aliases, no slice
     (and (= op 8) alive (= muta 0) (= shara 0) (= shared0 0)
          (not slice)
          (= alive2 false) (= muta2 0) (= shara2 0)
          (= shared02 0) (= slice2 false)
          (= cleanup2 (+ cleanup 1)))
     ; 9/10 shared borrow outside any exclusive group
     (and (= op 9) alive (= muta 0) (not slice)
          (= alive2 alive) (= muta2 muta) (= shara2 shara)
          (= shared02 (+ shared0 1)) (= slice2 slice)
          (= cleanup2 cleanup))
     (and (= op 10) (> shared0 0)
          (= alive2 alive) (= muta2 muta) (= shara2 shara)
          (= shared02 (- shared0 1)) (= slice2 slice)
          (= cleanup2 cleanup))
     ; 11 UpgradeMut: deliberately no transition.  The disjunct is
     ;    unsatisfiable so G6 checks rejection, not assumes it.
     (and (= op 11) false))))

; Consistency 1: a two-alias mutable group is reachable (sat).
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert alive) (assert (= muta 2)) (assert (= cleanup 0))
(check-sat)
(pop)
; Consistency 2: churn after all aliases end is reachable (sat).
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert Trans) (assert (= op 8)) (assert (= cleanup2 1))
(check-sat)
(pop)

; G1 invariant preservation.
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert Trans)
(assert (not (Inv alive2 muta2 shara2 shared02 slice2 cleanup2)))
(check-sat)
(pop)
; G2 churn impossible while any group alias is live.
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert Trans) (assert (= op 8))
(assert (or (> muta 0) (> shara 0) (> shared0 0)))
(check-sat)
(pop)
; G3 churn impossible while a child-group slice is live.
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert Trans) (assert (= op 8)) (assert slice)
(check-sat)
(pop)
; G4 alias write invalidates nothing: owner and aliases survive.
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert Trans) (assert (= op 3))
(assert (or (not alive2) (not (= muta2 muta))
            (not (= shara2 shara)) (not (= slice2 slice))))
(check-sat)
(pop)
; G5 group join requires an existing exclusive group.
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert Trans) (assert (or (= op 1) (= op 2)))
(assert (= muta 0))
(check-sat)
(pop)
; G6 no upgrade from shared borrow to mutable alias.
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert Trans) (assert (= op 11))
(check-sat)
(pop)
; G7 reborrow/join impossible with a live child-group slice.
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert Trans) (assert (or (= op 0) (= op 1) (= op 2) (= op 9)))
(assert slice)
(check-sat)
(pop)
; G8 cleanup exactly once: never exceeds one, churn increments by 1.
(push)
(assert (Inv alive muta shara shared0 slice cleanup))
(assert Trans)
(assert (or (> cleanup2 1)
            (and (= op 8) (not (= cleanup2 (+ cleanup 1))))
            (and (not (= op 8)) (not (= cleanup2 cleanup)))))
(check-sat)
(pop)
