; Nox Bootstrap 0.102 -- Send/Sync derivation model (SMT-LIB, z3).
; SPDX-License-Identifier: MIT
;
; MODEL, NOT A COMPILER PROOF (see formal/README.md).  The boolean
; equations below are the auto-derivation rules of SEMANTICS S6.12
; for type constructors and closure capture modes.  Each theorem
; check must answer "unsat" (negation unsatisfiable under the
; derivation equations); the marked consistency checks must answer
; "sat" so the equations are known satisfiable and the theorems
; are not vacuous.  tests/formal_ownership.py runs this file and
; checks the same verdicts against the real compiler.
;
; Send(T): ownership of T may move to another thread/fiber.
; Sync(T): a shared borrow of T may be used from several threads.

; --- leaf types ---------------------------------------------------
(declare-const send_scalar Bool) (declare-const sync_scalar Bool)
(declare-const send_string_legacy Bool) (declare-const sync_string_legacy Bool)
(declare-const send_rc Bool) (declare-const sync_rc Bool)
(declare-const send_cell Bool) (declare-const sync_cell Bool)
(declare-const send_rawptr Bool) (declare-const sync_rawptr Bool)
(assert send_scalar) (assert sync_scalar)
; legacy string: untracked raw view, neither
(assert (not send_string_legacy)) (assert (not sync_string_legacy))
; Rc / Local / RawPtr: !Send + !Sync
(assert (not send_rc)) (assert (not sync_rc))
(assert (not send_rawptr)) (assert (not sync_rawptr))
; Cell / RefCell: !Sync (Send follows the payload; modelled free)
(assert (not sync_cell))

; --- generic payload and constructors -----------------------------
(declare-const send_t Bool) (declare-const sync_t Bool)
(declare-const send_u Bool) (declare-const sync_u Bool)
; record/struct/class/enum: derives from every field
(declare-const send_rec Bool) (declare-const sync_rec Bool)
(assert (= send_rec (and send_t send_u)))
(assert (= sync_rec (and sync_t sync_u)))
; Vector<T> / Option<T> / HashMap<K,V> storage: from element(s)
(declare-const send_vec Bool) (declare-const sync_vec Bool)
(assert (= send_vec send_t)) (assert (= sync_vec sync_t))
; Mutex<T>/RwLock<T>: Sync interior mutability when T is Send;
; the handle itself is Send when T is Send
(declare-const send_mutex Bool) (declare-const sync_mutex Bool)
(assert (= send_mutex send_t)) (assert (= sync_mutex send_t))
; Arc<T>: Send+Sync when T is Send+Sync
(declare-const send_arc Bool) (declare-const sync_arc Bool)
(assert (= send_arc (and send_t sync_t)))
(assert (= sync_arc (and send_t sync_t)))
; AtomicLong/AtomicBool: Send + Sync unconditionally
(declare-const send_atomic Bool) (declare-const sync_atomic Bool)
(assert send_atomic) (assert sync_atomic)

; --- closure environments, by capture mode (S6.10/S6.12) ----------
; copy/move/rec capture: by capture type
(declare-const send_cap_move Bool) (declare-const sync_cap_move Bool)
(assert (= send_cap_move send_t)) (assert (= sync_cap_move sync_t))
; borrow capture: never Send; Sync iff the borrowed type is Sync
(declare-const send_cap_borrow Bool) (declare-const sync_cap_borrow Bool)
(assert (not send_cap_borrow)) (assert (= sync_cap_borrow sync_t))
; borrow_mut capture: neither
(declare-const send_cap_borrow_mut Bool)
(declare-const sync_cap_borrow_mut Bool)
(assert (not send_cap_borrow_mut)) (assert (not sync_cap_borrow_mut))
; FnMut / FnOnce environments: never Sync
(declare-const sync_fnmut Bool) (declare-const sync_fnonce Bool)
(assert (not sync_fnmut)) (assert (not sync_fnonce))
; a closure environment derives from every capture (two captures)
(declare-const send_env Bool) (declare-const sync_env Bool)
(declare-const send_cap2 Bool) (declare-const sync_cap2 Bool)
(assert (= send_env (and send_cap_move send_cap2)))
(assert (= sync_env (and sync_cap_move sync_cap2)))

; --- boundaries ----------------------------------------------------
; spawn(job) requires Send(job); share(&x) requires Sync(T).
; Modelled as implications checked per theorem below.

; consistency (sat): derivation equations are satisfiable, with a
; Send+Sync payload and with a non-Send payload alike
(push) (assert send_t) (assert sync_t) (check-sat) (pop)
(push) (assert (not send_t)) (assert (not sync_t)) (check-sat) (pop)

; S1 a record with one non-Send field is not Send; likewise Sync
(push) (assert (not send_u)) (assert send_rec) (check-sat) (pop)
(push) (assert (not sync_t)) (assert sync_rec) (check-sat) (pop)
; S2 a record of Send+Sync fields is Send+Sync (derivation is
;    complete for records, not merely sound)
(push) (assert send_t) (assert send_u) (assert (not send_rec))
(check-sat) (pop)
(push) (assert sync_t) (assert sync_u) (assert (not sync_rec))
(check-sat) (pop)
; S3 Vector<T> crosses iff T crosses
(push) (assert (not (= send_vec send_t))) (check-sat) (pop)
(push) (assert (not (= sync_vec sync_t))) (check-sat) (pop)
; S4 Mutex<T> is Sync exactly when T is Send (interior mutability
;    does not launder a non-Send payload into a Sync one)
(push) (assert (not (= sync_mutex send_t))) (check-sat) (pop)
(push) (assert (not send_t)) (assert sync_mutex) (check-sat) (pop)
; S5 Arc<T> needs both markers of T
(push) (assert send_t) (assert (not sync_t)) (assert send_arc)
(check-sat) (pop)
(push) (assert (not send_t)) (assert sync_t) (assert sync_arc)
(check-sat) (pop)
; S6 single-thread types cannot cross a Send or Sync boundary:
;    Rc, legacy string, RawPtr are neither; Cell is not Sync
(push) (assert (or send_rc sync_rc send_string_legacy
                   sync_string_legacy send_rawptr sync_rawptr
                   sync_cell))
(check-sat) (pop)
; S7 a borrow capture can never be spawned (never Send), whatever
;    the borrowed type; a borrow_mut capture neither spawned nor
;    shared
(push) (assert send_cap_borrow) (check-sat) (pop)
(push) (assert (or send_cap_borrow_mut sync_cap_borrow_mut))
(check-sat) (pop)
; S8 borrow capture Sync is exactly the borrowed type's Sync
(push) (assert (not (= sync_cap_borrow sync_t))) (check-sat) (pop)
; S9 FnMut/FnOnce environments are never Sync
(push) (assert (or sync_fnmut sync_fnonce)) (check-sat) (pop)
; S10 one non-Send capture poisons the whole environment; an
;     environment of Send captures is Send (spawnable)
(push) (assert (not send_cap2)) (assert send_env) (check-sat) (pop)
(push) (assert send_t) (assert send_cap2) (assert (not send_env))
(check-sat) (pop)
; S11 spawn boundary: if a job is spawnable (Send env) then every
;     capture is Send and no capture is a borrow/borrow_mut --
;     checked by assuming a spawnable env built from a borrow
;     capture and deriving a contradiction
(push) (assert (= send_env (and send_cap_borrow send_cap2)))
(assert send_env) (check-sat) (pop)
(push) (assert (= send_env (and send_cap_borrow_mut send_cap2)))
(assert send_env) (check-sat) (pop)
; S12 nested derivation: Vector<Mutex<Rc>>-shaped nesting cannot
;     launder Rc: with T=Rc (send_t false via the leaf facts
;     substituted), neither the vector nor the mutex is Send/Sync
(push) (assert (= send_t send_rc)) (assert (= sync_t sync_rc))
(assert (or send_vec sync_mutex send_mutex)) (check-sat) (pop)
