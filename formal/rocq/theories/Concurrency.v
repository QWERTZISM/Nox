(* R5: backend/runtime trusted boundary -- abstract
   scheduler/concurrency model.
   Models task spawn/join/cancel/block/signal at the level
   of task states only.  This is NOT a model of the real
   scheduler in std/async.nx (work stealing, timers, IO
   reactor, OS threads): those remain in the trusted base
   (TRUSTED_BASE.md).  What is proved here is the state
   discipline any correct scheduler must preserve:
   no lost wakeup, join only after terminal, cancel
   idempotent and terminal-absorbing, and progress
   (a Ready task can always be scheduled).  Fairness
   (every Ready task eventually runs) is NOT proved:
   it needs a fairness assumption on the real scheduler
   and is labelled partial in THEOREMS.md.
   Send/Sync connection: spawn payloads must satisfy
   sendb, shared state must satisfy syncb (Soundness.v).
   A false `unsafe impl Sync` for a Cell-like type is
   shown to admit a lost-update interleaving that the
   sequential semantics forbids: the model guarantee
   breaks exactly where the unsafe obligation is lied
   about.  No Admitted/Axiom; assumptions closed. *)
Require Import List Arith Bool Lia.
Import ListNotations.
Require Import Nox.Core.
Require Import Nox.Soundness.

(* ---------- task states ---------- *)

Inductive tstate : Type :=
  | Ready
  | Running
  | Blocked (wake_pending : bool)
  | Done
  | Cancelled.

Definition terminal (s : tstate) : bool :=
  match s with Done | Cancelled => true | _ => false end.

(* signal: deliver a wakeup.  A blocked task becomes
   Ready; a not-yet-blocked task records the wakeup as
   pending so a later block attempt does not lose it.
   Terminal tasks ignore signals. *)
Definition signal (s : tstate) : tstate :=
  match s with
  | Blocked _ => Ready
  | Ready => Blocked true (* pending recorded pre-block *)
  | Running => Blocked true
  | Done => Done
  | Cancelled => Cancelled
  end.

(* block: attempt to wait.  If a wakeup is already
   pending, the wait returns immediately (task stays
   runnable); otherwise the task blocks with no pending
   wakeup.  This check-and-block atomicity is the
   obligation the real scheduler/condvar must provide. *)
Definition block (s : tstate) : tstate :=
  match s with
  | Blocked true => Ready
  | Running => Blocked false
  | Ready => Blocked false
  | Blocked false => Blocked false
  | Done => Done
  | Cancelled => Cancelled
  end.

Definition cancel (s : tstate) : tstate :=
  match s with
  | Done => Done
  | Cancelled => Cancelled
  | _ => Cancelled
  end.

Definition schedule (s : tstate) : tstate :=
  match s with Ready => Running | _ => s end.

Definition yield (s : tstate) : tstate :=
  match s with Running => Ready | _ => s end.

Definition finish (s : tstate) : tstate :=
  match s with Running => Done | _ => s end.

(* ---------- no lost wakeup ---------- *)

(* Signal after blocking wakes the task. *)
Theorem signal_wakes_blocked : forall b,
  signal (Blocked b) = Ready.
Proof. reflexivity. Qed.

(* Signal before blocking is not lost: the subsequent
   block attempt returns runnable instead of sleeping. *)
Theorem signal_before_block_not_lost :
  block (signal Running) = Ready /\
  block (signal Ready) = Ready.
Proof. split; reflexivity. Qed.

(* A task blocks (stays Blocked false) only when no
   wakeup was pending: blocking never swallows a
   delivered signal. *)
Theorem block_only_without_pending : forall s,
  block s = Blocked false ->
  s = Running \/ s = Ready \/ s = Blocked false.
Proof.
  intros [| |[]| |] H; simpl in H; try discriminate;
  auto.
Qed.

Theorem pending_wakeup_never_blocks :
  block (Blocked true) = Ready.
Proof. reflexivity. Qed.

(* ---------- cancel / terminal discipline ---------- *)

Theorem cancel_idempotent : forall s,
  cancel (cancel s) = cancel s.
Proof. intros []; reflexivity. Qed.

Theorem cancel_done_noop : cancel Done = Done.
Proof. reflexivity. Qed.

Theorem cancel_makes_terminal : forall s,
  terminal (cancel s) = true.
Proof. intros []; reflexivity. Qed.

(* Terminal states are absorbing under every modelled
   transition: a finished/cancelled task cannot be
   resurrected by signal, block, schedule, yield,
   finish or cancel. *)
Theorem terminal_absorbing : forall s,
  terminal s = true ->
  signal s = s /\ block s = s /\ schedule s = s /\
  yield s = s /\ finish s = s /\ cancel s = s.
Proof.
  intros [] H; simpl in H; try discriminate;
  repeat split; reflexivity.
Qed.

(* ---------- task pool, spawn/join, progress ---------- *)

Definition pool := list (nat * tstate).

Definition lookup (p : pool) (id : nat) : option tstate :=
  match find (fun e => Nat.eqb (fst e) id) p with
  | Some e => Some (snd e)
  | None => None
  end.

(* spawn adds a fresh Ready task. *)
Definition spawn (p : pool) (id : nat) : pool :=
  (id, Ready) :: p.

Theorem spawn_ready : forall p id,
  lookup (spawn p id) id = Some Ready.
Proof.
  intros. unfold spawn, lookup. simpl.
  rewrite Nat.eqb_refl. reflexivity.
Qed.

(* join observes a result only for terminal tasks. *)
Definition join_result (p : pool) (id : nat) : option tstate :=
  match lookup p id with
  | Some s => if terminal s then Some s else None
  | None => None
  end.

Theorem join_only_terminal : forall p id s,
  join_result p id = Some s -> terminal s = true.
Proof.
  intros p id s H. unfold join_result in H.
  destruct (lookup p id) as [s'|] eqn:E; [|discriminate].
  destruct (terminal s') eqn:T; [|discriminate].
  injection H as <-. exact T.
Qed.

Theorem join_none_if_not_terminal : forall p id s,
  lookup p id = Some s -> terminal s = false ->
  join_result p id = None.
Proof.
  intros p id s H1 H2. unfold join_result.
  rewrite H1, H2. reflexivity.
Qed.

(* One pool step: apply a state transition to one task. *)
Inductive pool_step (f : tstate -> tstate) : pool -> pool -> Prop :=
  | PSHere : forall id s p,
      pool_step f ((id, s) :: p) ((id, f s) :: p)
  | PSThere : forall e p p',
      pool_step f p p' -> pool_step f (e :: p) (e :: p').

(* Progress: if any task is Ready, the scheduler can
   take a scheduling step.  (Existence only; fairness
   over repeated steps is the real scheduler's trusted
   obligation, labelled partial.) *)
Theorem progress_ready_schedulable : forall p id,
  In (id, Ready) p ->
  exists p', pool_step schedule p p' /\
             In (id, Running) p'.
Proof.
  induction p as [|[i s] p IH]; intros id H; simpl in H.
  - contradiction.
  - destruct H as [H|H].
    + inversion H; subst.
      exists ((id, Running) :: p). split.
      * apply PSHere.
      * simpl. auto.
    + destruct (IH id H) as [p' [Hstep Hin]].
      exists ((i, s) :: p'). split.
      * apply PSThere. exact Hstep.
      * simpl. auto.
Qed.

(* Pool steps preserve pool length and task ids: no task
   is created or destroyed by scheduling transitions
   (spawn is the only creator, above). *)
Theorem pool_step_length : forall f p p',
  pool_step f p p' -> length p' = length p.
Proof.
  intros f p p' H. induction H; simpl; congruence.
Qed.

Theorem pool_step_ids : forall f p p',
  pool_step f p p' -> map fst p' = map fst p.
Proof.
  intros f p p' H. induction H; simpl; congruence.
Qed.

(* ---------- Send/Sync connection ---------- *)

(* A payload moved into a spawned task must be Send;
   state shared between tasks must be Sync.  These are
   the Soundness.v checkers; derivation soundness there
   (derives_send_sound / derives_sync_sound) connects
   them to the S6.12 derivation rules. *)
Definition spawn_payload_ok (t : mty) : bool := sendb t.
Definition share_ok (t : mty) : bool := syncb t.

Theorem spawn_payload_derivation : forall t,
  derives_send t -> spawn_payload_ok t = true.
Proof. intros t H. apply derives_send_sound. exact H. Qed.

Theorem share_derivation : forall t,
  derives_sync t -> share_ok t = true.
Proof. intros t H. apply derives_sync_sound. exact H. Qed.

(* A Cell-like type may be moved to another task (Send)
   but must never be shared (not Sync). *)
Example cell_send_not_sync :
  spawn_payload_ok (MCell MScalar) = true /\
  share_ok (MCell MScalar) = false.
Proof. split; reflexivity. Qed.

Example mutex_shareable :
  share_ok (MMutex MScalar) = true.
Proof. reflexivity. Qed.

Example rc_neither :
  spawn_payload_ok (MRc MScalar) = false /\
  share_ok (MRc MScalar) = false.
Proof. split; reflexivity. Qed.

(* ---------- false unsafe impl breaks the guarantee ---------- *)

(* Two tasks each increment a shared non-atomic counter
   (read; write reg+1).  Sequentially the result is 2.
   The interleaving read/read/write/write yields 1: a
   lost update.  The model forbids sharing this state
   (share_ok (MCell _) = false above); a false
   `unsafe impl Sync` would admit exactly this trace.
   This is the concrete obligation behind every one of
   the 35 unsafe impls inventoried in TRUSTED_BASE.md:
   the claim must exclude such interleavings, and the
   compiler cannot check that it does. *)
Record counter_state := {
  c_val : nat; c_reg_a : nat; c_reg_b : nat }.

Definition read_a (s : counter_state) : counter_state :=
  {| c_val := c_val s; c_reg_a := c_val s;
     c_reg_b := c_reg_b s |}.
Definition read_b (s : counter_state) : counter_state :=
  {| c_val := c_val s; c_reg_a := c_reg_a s;
     c_reg_b := c_val s |}.
Definition write_a (s : counter_state) : counter_state :=
  {| c_val := S (c_reg_a s); c_reg_a := c_reg_a s;
     c_reg_b := c_reg_b s |}.
Definition write_b (s : counter_state) : counter_state :=
  {| c_val := S (c_reg_b s); c_reg_a := c_reg_a s;
     c_reg_b := c_reg_b s |}.

Definition counter0 : counter_state :=
  {| c_val := 0; c_reg_a := 0; c_reg_b := 0 |}.

Theorem sequential_increments_two :
  c_val (write_b (read_b (write_a (read_a counter0)))) = 2.
Proof. reflexivity. Qed.

Theorem interleaved_increments_lose_update :
  c_val (write_b (write_a (read_b (read_a counter0)))) = 1.
Proof. reflexivity. Qed.

Theorem false_sync_admits_lost_update :
  share_ok (MCell MScalar) = false /\
  c_val (write_b (write_a (read_b (read_a counter0)))) <>
  c_val (write_b (read_b (write_a (read_a counter0)))).
Proof. split; [reflexivity | discriminate]. Qed.

Print Assumptions signal_before_block_not_lost.
Print Assumptions terminal_absorbing.
Print Assumptions join_only_terminal.
Print Assumptions progress_ready_schedulable.
Print Assumptions pool_step_ids.
Print Assumptions spawn_payload_derivation.
Print Assumptions false_sync_admits_lost_update.
