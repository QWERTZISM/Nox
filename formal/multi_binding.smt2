; Nox Bootstrap 0.122 -- multi-binding ownership model
; (SMT-LIB, z3).  SPDX-License-Identifier: MIT
;
; MODEL, NOT A COMPILER PROOF.  Extends formal/ownership.smt2
; (one binding) and formal/group_borrow.smt2 (one owner, alias
; group) to THREE independent move-only bindings plus a
; collection that can own them (SEMANTICS S6.5/S6.7): operations
; on one binding frame the others, borrow_mut exclusivity is
; per-binding, transfer into/out of a collection moves the
; cleanup obligation without running or losing it, and clear
; destroys exactly the collected bindings.  Aliasing between
; bindings (two names for one value) has no transition: move
; consumes the source.  tests/formal_expansion.py connects the
; model to the compiler (move/drop/borrow one binding while
; using another; Vector<Ticket> clear order).
;
; Per binding i in {0,1,2}: st 0=owned 1=moved 2=cleaned
; (dropped or scope-exited) 3=in-collection; br = live
; borrow_mut count (0 or 1, exclusive); cl = destructor runs.
; ext = cleanup obligations transferred outside the model by
; move (the destination binding owns them now).
; Ops (target t): 0 Use 1 Move 2 Drop 3 BorrowMutBegin
; 4 BorrowMutEnd 5 PushToCollection 6 PopFromCollection
; 7 ClearCollection (all targets) 8 ScopeExitOne
(set-logic ALL)
(declare-const st (Array Int Int))  (declare-const st2 (Array Int Int))
(declare-const br (Array Int Int))  (declare-const br2 (Array Int Int))
(declare-const cl (Array Int Int))  (declare-const cl2 (Array Int Int))
(declare-const ext Int) (declare-const ext2 Int)
(declare-const op Int) (declare-const t Int)

(define-fun Inv ((s (Array Int Int)) (b (Array Int Int))
                 (c (Array Int Int)) (x Int)) Bool
  (and (>= x 0)
       (forall ((i Int))
         (=> (and (<= 0 i) (<= i 2))
             (and (<= 0 (select s i)) (<= (select s i) 3)
                  (or (= (select b i) 0) (= (select b i) 1))
                  ; a live borrow_mut needs a live owned binding
                  (=> (= (select b i) 1) (= (select s i) 0))
                  (or (= (select c i) 0) (= (select c i) 1))
                  ; destructor ran iff cleaned
                  (= (= (select c i) 1) (= (select s i) 2)))))))

(define-fun FrameExcept ((s (Array Int Int)) (s2 (Array Int Int))
                         (b (Array Int Int)) (b2 (Array Int Int))
                         (c (Array Int Int)) (c2 (Array Int Int))
                         (tt Int)) Bool
  (forall ((i Int))
    (=> (and (<= 0 i) (<= i 2) (not (= i tt)))
        (and (= (select s2 i) (select s i))
             (= (select b2 i) (select b i))
             (= (select c2 i) (select c i))))))

(define-fun Obl ((s (Array Int Int)) (x Int)) Int
  (+ (ite (or (= (select s 0) 0) (= (select s 0) 3)) 1 0)
     (ite (or (= (select s 1) 0) (= (select s 1) 3)) 1 0)
     (ite (or (= (select s 2) 0) (= (select s 2) 3)) 1 0)
     x))

(define-fun Trans () Bool
  (and (<= 0 op) (<= op 8) (<= 0 t) (<= t 2)
    (or
     ; 0 Use: owned and not mutably borrowed; no state change
     (and (= op 0) (= (select st t) 0) (= (select br t) 0)
          (= st2 st) (= br2 br) (= cl2 cl) (= ext2 ext))
     ; 1 Move: owned, unborrowed -> moved; obligation goes ext
     (and (= op 1) (= (select st t) 0) (= (select br t) 0)
          (= st2 (store st t 1)) (= br2 br) (= cl2 cl)
          (= ext2 (+ ext 1)))
     ; 2 Drop: owned, unborrowed -> cleaned, destructor runs
     (and (= op 2) (= (select st t) 0) (= (select br t) 0)
          (= st2 (store st t 2)) (= br2 br)
          (= cl2 (store cl t (+ (select cl t) 1)))
          (= ext2 ext))
     ; 3 BorrowMutBegin: exclusive per binding
     (and (= op 3) (= (select st t) 0) (= (select br t) 0)
          (= st2 st) (= br2 (store br t 1)) (= cl2 cl)
          (= ext2 ext))
     ; 4 BorrowMutEnd
     (and (= op 4) (= (select br t) 1)
          (= st2 st) (= br2 (store br t 0)) (= cl2 cl)
          (= ext2 ext))
     ; 5 PushToCollection: owned -> in-collection, obligation
     ;   moves to the collection, destructor does not run
     (and (= op 5) (= (select st t) 0) (= (select br t) 0)
          (= st2 (store st t 3)) (= br2 br) (= cl2 cl)
          (= ext2 ext))
     ; 6 PopFromCollection: in-collection -> owned again
     (and (= op 6) (= (select st t) 3)
          (= st2 (store st t 0)) (= br2 br) (= cl2 cl)
          (= ext2 ext))
     ; 7 ClearCollection: every in-collection binding is
     ;   cleaned exactly once; owned/moved/cleaned untouched
     (and (= op 7)
          (forall ((i Int))
            (=> (and (<= 0 i) (<= i 2))
                (and (= (select st2 i)
                        (ite (= (select st i) 3) 2 (select st i)))
                     (= (select cl2 i)
                        (ite (= (select st i) 3)
                             (+ (select cl i) 1) (select cl i)))
                     (= (select br2 i) (select br i)))))
          (= ext2 ext))
     ; 8 ScopeExitOne: owned, unborrowed -> cleaned (like drop
     ;   at lexical exit); moved/in-collection bindings are not
     ;   cleaned by this scope
     (and (= op 8) (= (select st t) 0) (= (select br t) 0)
          (= st2 (store st t 2)) (= br2 br)
          (= cl2 (store cl t (+ (select cl t) 1)))
          (= ext2 ext)))))

; Consistency 1 (sat): move binding 0 while binding 1 stays
; owned and usable.
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (= op 1)) (assert (= t 0))
(assert (= (select st 0) 0)) (assert (= (select st 1) 0))
(assert (= (select br 0) 0))
(assert (= (select st2 1) 0))
(check-sat)
(pop)
; Consistency 2 (sat): two bindings in the collection, clear
; destroys both, third owned binding untouched.
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (= op 7))
(assert (= (select st 0) 3)) (assert (= (select st 1) 3))
(assert (= (select st 2) 0))
(assert (= (select cl2 0) 1)) (assert (= (select cl2 1) 1))
(assert (= (select st2 2) 0))
(check-sat)
(pop)

; N1 invariant preservation for all bindings.
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (not (Inv st2 br2 cl2 ext2)))
(check-sat)
(pop)
; N2 no use/move/drop/push of a moved, cleaned or collected
; binding (use-after-move is per-binding, others unaffected).
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (or (= op 0) (= op 1) (= op 2) (= op 5) (= op 8)))
(assert (not (= (select st t) 0)))
(check-sat)
(pop)
; N3 frame: a single-target op changes no other binding's
; state, borrow or cleanup count.
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (not (= op 7)))
(assert (not (FrameExcept st st2 br br2 cl cl2 t)))
(check-sat)
(pop)
; N4 borrow_mut exclusivity is per-binding: beginning a second
; borrow_mut on the same binding is impossible, and the borrow
; count never exceeds one.
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (= op 3)) (assert (= (select br t) 1))
(check-sat)
(pop)
; N5 cleanup exactly once per binding: cl never exceeds 1 and
; only drop/scope-exit/clear of that binding increments it.
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (or (> (select cl2 0) 1) (> (select cl2 1) 1)
            (> (select cl2 2) 1)
            (and (> (select cl2 t) (select cl t))
                 (not (or (= op 2) (= op 8)
                          (and (= op 7)
                               (= (select st t) 3)))))))
(check-sat)
(pop)
; N6 obligation conservation: use/borrow/move/push/pop never
; create or lose a cleanup obligation (move exports it to ext,
; push/pop keep it inside); only drop/scope-exit/clear
; discharge, by exactly the number destroyed.
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (or (= op 0) (= op 1) (= op 3) (= op 4)
            (= op 5) (= op 6)))
(assert (not (= (Obl st2 ext2) (Obl st ext))))
(check-sat)
(pop)
; N7 clear destroys exactly the in-collection bindings:
; owned bindings keep their obligation, collected ones are
; cleaned with destructor run.
(push)
(assert (Inv st br cl ext)) (assert Trans) (assert (= op 7))
(assert (or (and (= (select st 0) 0) (not (= (select st2 0) 0)))
            (and (= (select st 0) 3)
                 (not (and (= (select st2 0) 2)
                           (= (select cl2 0) 1))))
            (and (= (select st 1) 3)
                 (not (and (= (select st2 1) 2)
                           (= (select cl2 1) 1))))
            (and (= (select st 2) 3)
                 (not (and (= (select st2 2) 2)
                           (= (select cl2 2) 1))))))
(check-sat)
(pop)
; N8 a cleaned binding admits no further targeted operation.
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (not (= op 7))) (assert (= (select st t) 2))
(check-sat)
(pop)
; N9 a live borrow_mut blocks move/drop/push/scope-exit/use of
; the same binding (churn rule, per binding).
(push)
(assert (Inv st br cl ext)) (assert Trans)
(assert (= (select br t) 1))
(assert (or (= op 0) (= op 1) (= op 2) (= op 5) (= op 8)))
(check-sat)
(pop)
; N10 pop requires in-collection and restores owned with the
; destructor not run; push/pop round-trip preserves obligation
; (N6) and cleanup count.
(push)
(assert (Inv st br cl ext)) (assert Trans) (assert (= op 6))
(assert (or (not (= (select st t) 3))
            (not (and (= (select st2 t) 0)
                      (= (select cl2 t) (select cl t))))))
(check-sat)
(pop)
