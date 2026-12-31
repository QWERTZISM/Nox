; Formal branch-join / loop checker (0.108), extending the
; 0.102 ownership model (formal/ownership.smt2) to control-flow
; joins, which 0.102 explicitly left unmodelled.  One move-only
; binding; arm-end state st: 0 Owned, 1 Moved, 2 Dropped,
; 3 Cleaned (scope exit), with shared/mutable borrow counts.
; The checker accepts a join iff both arms end in the identical
; state (strict join equality -- probed against the compiler:
; move/drop in one arm only is rejected even with no later use,
; move in both arms is accepted).  Theorems J1-J12; each is
; checked by asserting its negation (must be unsat) after two
; consistency checks (must be sat).  Model, not compiler proof.
(set-logic QF_LIA)
; arm invariant from ownership.smt2, restated for one arm end
(define-fun arm-inv ((st Int) (sh Int) (m Int)) Bool
  (and (<= 0 st) (<= st 3) (>= sh 0) (or (= m 0) (= m 1))
       (not (and (= m 1) (> sh 0)))
       (=> (not (= st 0)) (and (= sh 0) (= m 0)))))
; cleanup obligation still held by this binding at arm end:
; owned bindings owe exactly one cleanup; moved bindings have
; transferred it; dropped/cleaned have discharged it
(define-fun oblig ((st Int)) Bool (= st 0))
(define-fun discharged ((st Int)) Bool (or (= st 2) (= st 3)))
; the join checker: accept iff arm-end states are identical
(define-fun join-ok ((s1 Int) (sh1 Int) (m1 Int)
                     (s2 Int) (sh2 Int) (m2 Int)) Bool
  (and (= s1 s2) (= sh1 sh2) (= m1 m2)))

; ---- consistency (sat): an accepted join and a rejected
; mixed join both exist under the arm invariant
(push)
(declare-const s1 Int) (declare-const s2 Int)
(assert (and (arm-inv s1 0 0) (arm-inv s2 0 0)
             (join-ok s1 0 0 s2 0 0) (= s1 0)))
(check-sat)
(pop)
(push)
(declare-const s1 Int) (declare-const s2 Int)
(assert (and (arm-inv s1 0 0) (arm-inv s2 0 0)
             (not (join-ok s1 0 0 s2 0 0)) (= s1 0) (= s2 1)))
(check-sat)
(pop)

; J1: join soundness -- an accepted join's state is each arm's
; state, so any later use/move/drop justified by the joined
; state was justified at the end of both arms
(push)
(declare-const s1 Int) (declare-const s2 Int)
(declare-const sh1 Int) (declare-const sh2 Int)
(declare-const m1 Int) (declare-const m2 Int)
(declare-const js Int)
(assert (and (arm-inv s1 sh1 m1) (arm-inv s2 sh2 m2)
             (join-ok s1 sh1 m1 s2 sh2 m2) (= js s1)))
(assert (not (and (= js s1) (= js s2) (= sh1 sh2) (= m1 m2))))
(check-sat)
(pop)
; J2: join completeness for identical arms -- if both arms end
; in the same state the checker accepts (no false rejection)
(push)
(declare-const s Int) (declare-const sh Int) (declare-const m Int)
(assert (arm-inv s sh m))
(assert (not (join-ok s sh m s sh m)))
(check-sat)
(pop)
; J3: mixed ownership is rejected -- owned/moved, owned/dropped
; and moved/dropped joins never accept, in either arm order
(push)
(declare-const s1 Int) (declare-const s2 Int)
(assert (and (arm-inv s1 0 0) (arm-inv s2 0 0) (not (= s1 s2))))
(assert (join-ok s1 0 0 s2 0 0))
(check-sat)
(pop)
; J4: use-after-join safety -- if the joined state permits use
; (owned, no mutable borrow) then both arms ended owned with
; no mutable borrow: no path reaches the use after move/drop
(push)
(declare-const s1 Int) (declare-const s2 Int)
(declare-const m1 Int) (declare-const m2 Int)
(assert (and (arm-inv s1 0 m1) (arm-inv s2 0 m2)
             (join-ok s1 0 m1 s2 0 m2) (= s1 0) (= m1 0)))
(assert (not (and (= s2 0) (= m2 0))))
(check-sat)
(pop)
; J5: cleanup exactly once across a join -- the joined
; obligation equals each arm's obligation; an accepted join
; neither creates a second obligation nor loses the one owed,
; and a discharged cleanup is never owed again after the join
(push)
(declare-const s1 Int) (declare-const s2 Int)
(assert (and (arm-inv s1 0 0) (arm-inv s2 0 0)
             (join-ok s1 0 0 s2 0 0)))
(assert (not (and (= (oblig s1) (oblig s2))
                  (= (discharged s1) (discharged s2))
                  (not (and (oblig s1) (discharged s1)))
                  (=> (discharged s1) (not (oblig s2))))))
(check-sat)
(pop)
; J6: borrow counts at a join -- differing shared counts or a
; mutable borrow live on one side only is rejected; an
; accepted join never has aliasing mutable+shared borrows
(push)
(declare-const s1 Int) (declare-const s2 Int)
(declare-const sh1 Int) (declare-const sh2 Int)
(declare-const m1 Int) (declare-const m2 Int)
(assert (and (arm-inv s1 sh1 m1) (arm-inv s2 sh2 m2)
             (join-ok s1 sh1 m1 s2 sh2 m2)))
(assert (not (and (= sh1 sh2) (= m1 m2)
                  (not (and (= m1 1) (> sh1 0)))
                  (<= m1 1))))
(check-sat)
(pop)
; J7: loop back-edge -- a loop body is accepted only if its
; end state joins with the loop-entry state; a body that moves
; or drops an entry-owned binding is rejected, so iteration
; two can never observe a moved/dropped binding
(push)
(declare-const entry Int) (declare-const back Int)
(assert (and (arm-inv entry 0 0) (arm-inv back 0 0) (= entry 0)
             (or (= back 1) (= back 2))))
(assert (join-ok entry 0 0 back 0 0))
(check-sat)
(pop)
; J8: loop invariant preservation -- if entry/back join is
; accepted, every iteration starts in the entry state, so the
; ownership invariant and obligation at iteration k+1 equal
; those at iteration k (induction step, any k)
(push)
(declare-const entry Int) (declare-const back Int)
(declare-const k Int)
(assert (and (arm-inv entry 0 0) (arm-inv back 0 0) (>= k 0)
             (join-ok entry 0 0 back 0 0)))
(assert (not (and (= back entry)
                  (= (oblig back) (oblig entry))
                  (arm-inv back 0 0))))
(check-sat)
(pop)
; J9: nested joins -- acceptance is symmetric and transitive:
; join(join(a,b),c) accepts iff all three arm states agree,
; regardless of nesting order
(push)
(declare-const a Int) (declare-const b Int) (declare-const c Int)
(assert (and (arm-inv a 0 0) (arm-inv b 0 0) (arm-inv c 0 0)))
(assert (not (and (= (join-ok a 0 0 b 0 0) (join-ok b 0 0 a 0 0))
                  (=> (and (join-ok a 0 0 b 0 0)
                           (join-ok b 0 0 c 0 0))
                      (join-ok a 0 0 c 0 0))
                  (= (and (join-ok a 0 0 b 0 0)
                          (join-ok a 0 0 c 0 0))
                     (and (= a b) (= a c))))))
(check-sat)
(pop)
; J10: no-else join -- an if without else joins the arm state
; with the entry state, so a move/drop inside a lone if is
; rejected unless the binding was already in that state
(push)
(declare-const entry Int) (declare-const arm Int)
(assert (and (arm-inv entry 0 0) (arm-inv arm 0 0)
             (join-ok arm 0 0 entry 0 0)))
(assert (not (= arm entry)))
(check-sat)
(pop)
; J11: defer/destructor order across arms -- scope-exit phase
; (0 body, 1 defers, 2 destructors) joins only when equal, so
; no path runs destructors before another path's defers at a
; merge point; joined phase preserves defers-before-destructors
(push)
(declare-const p1 Int) (declare-const p2 Int)
(declare-const d1 Int) (declare-const d2 Int)
(assert (and (<= 0 p1) (<= p1 2) (<= 0 p2) (<= p2 2)
             (>= d1 0) (>= d2 0)
             (join-ok p1 d1 0 p2 d2 0)))
(assert (not (and (= p1 p2) (= d1 d2)
                  (=> (= p1 2) (= p2 2))
                  (=> (< p1 2) (< p2 2)))))
(check-sat)
(pop)
; J12: checker/model agreement -- join-ok is exactly state
; equality under the arm invariant (the checker accepts no
; join the ownership model distinguishes, and rejects none
; it identifies): sound and complete w.r.t. the model
(push)
(declare-const s1 Int) (declare-const s2 Int)
(declare-const sh1 Int) (declare-const sh2 Int)
(declare-const m1 Int) (declare-const m2 Int)
(assert (and (arm-inv s1 sh1 m1) (arm-inv s2 sh2 m2)))
(assert (not (= (join-ok s1 sh1 m1 s2 sh2 m2)
                (and (= s1 s2) (= sh1 sh2) (= m1 m2)))))
(check-sat)
(pop)
