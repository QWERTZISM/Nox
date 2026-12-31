; Nox Bootstrap 0.102 -- ownership core model (SMT-LIB, check with z3).
; SPDX-License-Identifier: MIT
;
; MODEL, NOT A COMPILER PROOF.  This file formalizes the binding
; state machine that SEMANTICS.md S6.5/S6.7/S6.10/S6.11/S6.12
; describe for ONE move-only resource binding (plus its closure
; captures and fiber spawn), and machine-checks safety theorems
; about that model by invariant induction: every (check-sat) below
; must answer "unsat" (the negation of the theorem is
; unsatisfiable), except the two explicitly marked consistency
; checks, which must answer "sat" so the unsat results cannot be
; vacuous consequences of contradictory axioms.
; tests/formal_ownership.py runs this file and additionally
; connects the model to the implementation with generated-program
; conformance tests against the real compiler.  Nothing here
; proves the compiler implements the model for all programs; see
; formal/README.md for the honest scope.
;
; State of one resource binding:
;   st        0=Owned 1=Moved 2=Dropped 3=Cleaned(scope-exit dtor ran)
;   shared    live shared borrows (lexical borrow blocks + closure
;             borrow captures)
;   mutb      live mutable borrows, 0 or 1 (borrow_mut blocks +
;             closure borrow_mut captures)
;   cb / cm   a closure borrow / borrow_mut capture is live
;   cleanup   destructor runs for the resource, across all owners
;   oblig     some live owner still owes the cleanup
;   escaped   a borrow escaped its scope (must stay false)
;   dreg/dran defers registered / defers run in this scope
;   phase     0=body 1=defers done 2=destructors done (scope exit)
;   send/sync marker traits of the resource type (S6.12, fixed)
; Primed names are the successor state; op selects the transition.

(declare-const st Int)   (declare-const st2 Int)
(declare-const shared Int) (declare-const shared2 Int)
(declare-const mutb Int) (declare-const mutb2 Int)
(declare-const cb Bool)  (declare-const cb2 Bool)
(declare-const cm Bool)  (declare-const cm2 Bool)
(declare-const cleanup Int) (declare-const cleanup2 Int)
(declare-const oblig Bool) (declare-const oblig2 Bool)
(declare-const escaped Bool) (declare-const escaped2 Bool)
(declare-const dreg Int) (declare-const dreg2 Int)
(declare-const dran Int) (declare-const dran2 Int)
(declare-const phase Int) (declare-const phase2 Int)
(declare-const send Bool) (declare-const sync Bool)
(declare-const op Int)

; op codes
; 0 Use            owner read/use of the binding
; 1 Move           let u = move t   (obligation transfers)
; 2 Drop           drop(t)          (destructor runs now)
; 3 BorrowBegin    borrow t as v {
; 4 BorrowEnd      }  (lexical borrow ends)
; 5 BorrowMutBegin borrow_mut t as v {
; 6 BorrowMutEnd   }
; 7 ExitDefers     scope exit, phase 1: run defers (LIFO, snapshot)
; 8 ExitDestructors scope exit, phase 2: destructors, newest first
; 9 CaptureMove    closure [move t]   (consumes the binding)
; 10 CaptureBorrow closure [borrow t] (live until closure dropped)
; 11 CaptureBorrowMut closure [borrow_mut t]
; 12 ClosureDrop   drop(closure): ends borrow capture, or destroys
;                  a move capture exactly once
; 13 EscapeNamed   convert borrow-capturing closure to a named type
;                  / return it / store it (escape attempts)
; 14 SpawnBorrow   fiber spawn of a borrow-capturing closure
; 15 SpawnMove     fiber spawn of a move-capturing closure (Send)
; 16 DeferRegister defer <call>
; 17 ShareThread   share &t with another thread/fiber (Sync)
; 18 TaskEnd       spawned task finishes: its cleanup runs
; 19 Copy          let u = t  (copy of a move-only value: no such
;                  transition exists; included so the theorem
;                  "copy is impossible" is checked, not assumed)

(define-fun Inv ((s Int) (sh Int) (m Int) (b Bool) (mm Bool)
                  (cl Int) (ob Bool) (esc Bool)
                  (dr Int) (dn Int) (ph Int)) Bool
  (and (<= 0 s) (<= s 3)
       (<= 0 sh) (or (= m 0) (= m 1))
       ; no aliasing mutable borrow
       (not (and (= m 1) (> sh 0)))
       ; borrows exist only on a live owned binding
       (=> (not (= s 0)) (and (= sh 0) (= m 0) (not b) (not mm)))
       (=> b (>= sh 1))
       (=> mm (= m 1))
       (not (and b mm))
       ; cleanup at most once; obligation iff not yet cleaned
       (or (= cl 0) (= cl 1))
       (= ob (= cl 0))
       (=> (= cl 1) (or (= s 1) (= s 2) (= s 3)))
       (=> (or (= s 2) (= s 3)) (= cl 1))
       ; a borrow never escapes
       (not esc)
       ; defers run at most as many times as registered
       (<= 0 dn) (<= dn dr)
       (<= 0 ph) (<= ph 2)
       (=> (= ph 0) (= dn 0))
       (=> (>= ph 1) (= dn dr))
       ; scope exit begins only once every borrow has ended
       (=> (>= ph 1) (and (= sh 0) (= m 0) (not b) (not mm)))))

(define-fun Trans () Bool
  (and (<= 0 op) (<= op 19)
    (or
     ; 0 Use: owned, and no mutable borrow aliases the owner
     (and (= op 0) (= st 0) (= mutb 0) (= phase 0)
          (= st2 st) (= shared2 shared) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 1 Move: owned, unborrowed; obligation transfers, cleanup
     ;    neither runs nor is lost
     (and (= op 1) (= st 0) (= shared 0) (= mutb 0) (= phase 0)
          (= st2 1) (= shared2 0) (= mutb2 0)
          (= cb2 false) (= cm2 false) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 2 Drop: owned, unborrowed; destructor runs exactly here
     (and (= op 2) (= st 0) (= shared 0) (= mutb 0) (= phase 0)
          (= st2 2) (= shared2 0) (= mutb2 0)
          (= cb2 false) (= cm2 false) (= cleanup2 (+ cleanup 1))
          (= oblig2 false) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 3 BorrowBegin: owned, no mutable borrow live
     (and (= op 3) (= st 0) (= mutb 0) (= phase 0)
          (= st2 st) (= shared2 (+ shared 1)) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 4 BorrowEnd: a lexical (non-closure) shared borrow ends
     (and (= op 4) (= st 0) (> shared 0) (= phase 0)
          (=> cb (>= shared 2))
          (= st2 st) (= shared2 (- shared 1)) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 5 BorrowMutBegin: owned, completely unborrowed (exclusive)
     (and (= op 5) (= st 0) (= shared 0) (= mutb 0) (= phase 0)
          (= st2 st) (= shared2 shared) (= mutb2 1)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 6 BorrowMutEnd: lexical mutable borrow ends (not closure's)
     (and (= op 6) (= st 0) (= mutb 1) (not cm) (= phase 0)
          (= st2 st) (= shared2 shared) (= mutb2 0)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 7 ExitDefers: scope exit phase 1; all registered defers run
     ;    (each exactly once: dran jumps to dreg, phase bars re-run)
     (and (= op 7) (= phase 0) (= shared 0) (= mutb 0)
          (= st2 st) (= shared2 shared) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dreg) (= phase2 1))
     ; 8 ExitDestructors: only after defers; an owned binding is
     ;    destroyed here, moved/dropped bindings are not re-cleaned
     (and (= op 8) (= phase 1)
          (= st2 (ite (= st 0) 3 st))
          (= shared2 shared) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm)
          (= cleanup2 (ite (= st 0) (+ cleanup 1) cleanup))
          (= oblig2 (ite (= st 0) false oblig))
          (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 2))
     ; 9 CaptureMove: like Move, into a closure environment
     (and (= op 9) (= st 0) (= shared 0) (= mutb 0) (= phase 0)
          (= st2 1) (= shared2 0) (= mutb2 0)
          (= cb2 false) (= cm2 false) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 10 CaptureBorrow: owned, no mutable borrow, no second
     ;    closure capture of the same binding
     (and (= op 10) (= st 0) (= mutb 0) (not cb) (not cm)
          (= phase 0)
          (= st2 st) (= shared2 (+ shared 1)) (= mutb2 mutb)
          (= cb2 true) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 11 CaptureBorrowMut: exclusive, like BorrowMutBegin
     (and (= op 11) (= st 0) (= shared 0) (= mutb 0)
          (not cb) (not cm) (= phase 0)
          (= st2 st) (= shared2 shared) (= mutb2 1)
          (= cb2 cb) (= cm2 true) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 12 ClosureDrop: ends a borrow capture, or destroys a move
     ;    capture (st=1, cleanup still owed) exactly once
     (and (= op 12) (= phase 0)
          (or cb cm (and (= st 1) oblig))
          (= st2 st)
          (= shared2 (ite cb (- shared 1) shared))
          (= mutb2 (ite cm 0 mutb))
          (= cb2 false) (= cm2 false)
          (= cleanup2 (ite (and (= st 1) oblig)
                           (+ cleanup 1) cleanup))
          (= oblig2 (ite (and (= st 1) oblig) false oblig))
          (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 13 EscapeNamed: named conversion / return / store of a
     ;    closure is allowed only with no borrow capture live;
     ;    with one live there is simply no transition
     (and (= op 13) (not cb) (not cm) (= phase 0)
          (= st2 st) (= shared2 shared) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 14 SpawnBorrow: fiber spawn likewise requires no borrow
     ;    capture; a borrowed resource cannot enter a task
     (and (= op 14) (not cb) (not cm) (= phase 0)
          (= st2 st) (= shared2 shared) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 15 SpawnMove: move capture into a task requires Send;
     ;    obligation transfers to the task
     (and (= op 15) (= st 0) (= shared 0) (= mutb 0) send
          (= phase 0)
          (= st2 1) (= shared2 0) (= mutb2 0)
          (= cb2 false) (= cm2 false) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 16 DeferRegister: body only; snapshot semantics are about
     ;    argument values, the count is what cleanup needs
     (and (= op 16) (= phase 0)
          (= st2 st) (= shared2 shared) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 (+ dreg 1)) (= dran2 dran) (= phase2 phase))
     ; 17 ShareThread: sharing &t across threads requires Sync
     ;    and no mutable borrow
     (and (= op 17) (= st 0) (= mutb 0) sync (= phase 0)
          (= st2 st) (= shared2 shared) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm) (= cleanup2 cleanup)
          (= oblig2 oblig) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 18 TaskEnd: the task that owns the moved resource ends;
     ;    its cleanup runs exactly once there
     (and (= op 18) (= st 1) oblig
          (= st2 st) (= shared2 shared) (= mutb2 mutb)
          (= cb2 cb) (= cm2 cm) (= cleanup2 (+ cleanup 1))
          (= oblig2 false) (= escaped2 escaped)
          (= dreg2 dreg) (= dran2 dran) (= phase2 phase))
     ; 19 Copy: no transition -- a move-only value cannot be copied
     (and (= op 19) false)
    )))

(define-fun InvNow () Bool
  (Inv st shared mutb cb cm cleanup oblig escaped dreg dran phase))
(define-fun InvNext () Bool
  (Inv st2 shared2 mutb2 cb2 cm2 cleanup2 oblig2 escaped2
       dreg2 dran2 phase2))

; --- consistency (must be sat): the model has reachable states ---
(push) (assert InvNow) (assert Trans) (check-sat) (pop)
(push) (assert (= st 0)) (assert (= shared 0)) (assert (= mutb 0))
       (assert (not cb)) (assert (not cm)) (assert (= cleanup 0))
       (assert oblig) (assert (not escaped))
       (assert (= dreg 0)) (assert (= dran 0)) (assert (= phase 0))
       (assert Trans) (check-sat) (pop)

; --- T0 base: the initial state satisfies the invariant (unsat) --
(push)
(assert (= st 0)) (assert (= shared 0)) (assert (= mutb 0))
(assert (not cb)) (assert (not cm)) (assert (= cleanup 0))
(assert oblig) (assert (not escaped))
(assert (= dreg 0)) (assert (= dran 0)) (assert (= phase 0))
(assert (not InvNow)) (check-sat) (pop)

; --- T1 step: every transition preserves the invariant (unsat) --
(push) (assert InvNow) (assert Trans) (assert (not InvNext))
(check-sat) (pop)

; --- T2 no use-after-move/drop/clean, no owner use under a
;        mutable borrow (unsat) ----------------------------------
(push) (assert InvNow) (assert Trans) (assert (= op 0))
(assert (not (and (= st 0) (= mutb 0)))) (check-sat) (pop)

; --- T3 no aliasing mutable borrow, before and after (unsat) -----
(push) (assert InvNow) (assert Trans)
(assert (or (and (= mutb 1) (> shared 0))
            (and (= mutb2 1) (> shared2 0))
            (> mutb 1) (> mutb2 1)))
(check-sat) (pop)

; --- T4 cleanup at most once; once cleaned, never again (unsat) --
(push) (assert InvNow) (assert Trans)
(assert (or (> cleanup2 1)
            (and (= cleanup 1) (not (= cleanup2 1)))))
(check-sat) (pop)

; --- T5 cleanup exactly once on every terminal path: drop runs
;        it, scope exit of an owned binding runs it, move and
;        capture-move and spawn-move transfer the obligation
;        without running or losing it (unsat) ---------------------
(push) (assert InvNow) (assert Trans)
(assert (not (and
  (=> (= op 2) (and (= cleanup2 1) (not oblig2)))
  (=> (and (= op 8) (= st 0)) (and (= cleanup2 1) (not oblig2)))
  (=> (or (= op 1) (= op 9) (= op 15))
      (and (= cleanup2 cleanup) (= oblig2 oblig) oblig))
  (=> (and (= op 12) (= st 1) oblig)
      (and (= cleanup2 1) (not oblig2)))
  (=> (= op 18) (and (= cleanup2 1) (not oblig2))))))
(check-sat) (pop)

; --- T6 borrow escape is impossible: no escape/spawn transition
;        exists while a borrow capture is live, and the escaped
;        flag can never become true (unsat) -----------------------
(push) (assert InvNow) (assert Trans)
(assert (or (and (or (= op 13) (= op 14)) (or cb cm))
            escaped2))
(check-sat) (pop)

; --- T7 a borrowed binding cannot move, drop, be captured by
;        move, or be spawned (unsat) ------------------------------
(push) (assert InvNow) (assert Trans)
(assert (and (or (= op 1) (= op 2) (= op 9) (= op 15))
             (or (> shared 0) (= mutb 1))))
(check-sat) (pop)

; --- T8 defers: run exactly once, all of them, and strictly
;        before destructors; no defer registers during exit
;        (unsat) ---------------------------------------------------
(push) (assert InvNow) (assert Trans)
(assert (not (and
  (=> (= op 7) (and (= dran2 dreg) (= phase2 1)))
  (=> (= op 8) (and (= phase 1) (= dran dreg)))
  (=> (and (= op 8) (= st 0)) (= dran dreg))
  (<= dran2 dreg2)
  (=> (= op 16) (= phase 0)))))
(check-sat) (pop)

; --- T9 fiber/thread boundaries: spawn-move requires Send,
;        sharing requires Sync (unsat) -----------------------------
(push) (assert InvNow) (assert Trans)
(assert (or (and (= op 15) (not send))
            (and (= op 17) (not sync))))
(check-sat) (pop)

; --- T10 capture-move consumes; copy does not exist (unsat) -------
(push) (assert InvNow) (assert Trans)
(assert (or (and (= op 9) (not (= st2 1)))
            (= op 19)))
(check-sat) (pop)

; --- T11 closure borrow_mut is exclusive: while live, the owner
;        cannot be used, moved, dropped, or re-borrowed (unsat) ---
(push) (assert InvNow) (assert Trans) (assert cm)
(assert (or (= op 0) (= op 1) (= op 2) (= op 3) (= op 5)
            (= op 9) (= op 10) (= op 11) (= op 15) (= op 17)))
(check-sat) (pop)

; --- T12 no double drop / double cleanup via any op pair is
;        already T4; here: a dropped or cleaned binding admits
;        no use/move/drop/borrow/capture transition at all (unsat)
(push) (assert InvNow) (assert Trans)
(assert (or (= st 2) (= st 3)))
(assert (or (= op 0) (= op 1) (= op 2) (= op 3) (= op 5)
            (= op 9) (= op 10) (= op 11) (= op 15) (= op 17)))
(check-sat) (pop)
