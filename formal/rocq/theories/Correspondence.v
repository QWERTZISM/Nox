(* R3 reference correspondence: observable-outcome encoders.
   The differential harness (differential/r3_differential.py)
   executes the R1/R2 model functions (eval, exec, eval_f,
   sendb, syncb) inside Coq via vm_compute on generated
   program terms and compares these encodings against
   compiled Nox execution.  Extraction to OCaml is NOT used:
   the pinned local Coq 8.18 toolchain has no OCaml compiler,
   so model execution is Coq vm_compute (trusted: Coq VM).
   The injectivity theorems below are what make the harness
   comparison faithful: equal encodings imply equal model
   outcomes, so a harness PASS cannot hide a model outcome
   difference.  No Admitted, no axioms.
   SPDX-License-Identifier: MIT *)

Require Import ZArith.
Require Import List.
Require Import Bool.
Require Import Lia.
Import ListNotations.
Open Scope Z_scope.
Require Import Nox.Core.
Require Import Nox.Soundness.

(* ---------- Panic reason codes ---------- *)

Definition reason_code (r : panic_reason) : Z :=
  match r with
  | POverflow => 1
  | PDivByZero => 2
  | PDivOverflow => 3
  | PIndexOutOfBounds => 4
  | PUseAfterMove => 5
  | PMustUseUnchecked => 6
  | PExplicit => 7
  | PTypeError => 8
  end.

Theorem reason_code_injective : forall r1 r2,
  reason_code r1 = reason_code r2 -> r1 = r2.
Proof. intros [] [] H; simpl in H; congruence. Qed.

(* ---------- Expression outcome encoding ----------
   [0;0;n] int, [0;1;b] bool, [0;2;n] Ok, [0;3;n] Err,
   [1;code] panic. *)

Definition enc_val (v : val) : list Z :=
  match v with
  | VInt n => [0; 0; n]
  | VBool b => [0; 1; if b then 1 else 0]
  | VOk n => [0; 2; n]
  | VErr n => [0; 3; n]
  end.

Definition enc_outcome (o : outcome) : list Z :=
  match o with
  | Done v => enc_val v
  | Panic r => [1; reason_code r]
  end.

Theorem enc_val_injective : forall v1 v2,
  enc_val v1 = enc_val v2 -> v1 = v2.
Proof.
  intros [] [] H; simpl in H; try congruence.
  destruct b, b0; simpl in H; congruence.
Qed.

Theorem enc_outcome_injective : forall o1 o2,
  enc_outcome o1 = enc_outcome o2 -> o1 = o2.
Proof.
  intros [v1|r1] [v2|r2] H; simpl in H.
  - f_equal. apply enc_val_injective. exact H.
  - destruct v1; simpl in H; congruence.
  - destruct v2; simpl in H; congruence.
  - f_equal. apply reason_code_injective. congruence.
Qed.

(* ---------- Statement outcome encoding ----------
   [status; reason; trace_len; trace...; cleanup_len;
    cleanup...] with status 0 done, 1 panic, 2 out of fuel;
   reason 0 when not panic.  Trace and cleanup are separate
   subsequences: the harness compares each subsequence
   against compiled stdout split by defer-marker offset, so
   interleaving is not claimed (labelled in THEOREMS.md). *)

Definition enc_s_outcome (o : s_outcome) : list Z :=
  let enc_state (s : state) :=
    Z.of_nat (length (st_trace s)) :: st_trace s ++
    Z.of_nat (length (st_cleanup s)) ::
    map Z.of_nat (st_cleanup s) in
  match o with
  | SDone s => 0 :: 0 :: enc_state s
  | SPanicOut r s => 1 :: reason_code r :: enc_state s
  | SOutOfFuel s => 2 :: 0 :: enc_state s
  end.

(* The encoding determines status, panic reason, trace and
   cleanup exactly. *)
Theorem enc_s_outcome_status : forall o1 o2,
  enc_s_outcome o1 = enc_s_outcome o2 ->
  (match o1 with SDone _ => 0 | SPanicOut _ _ => 1
                 | SOutOfFuel _ => 2 end) =
  (match o2 with SDone _ => 0 | SPanicOut _ _ => 1
                 | SOutOfFuel _ => 2 end).
Proof.
  intros [] [] H; simpl in H; congruence.
Qed.

Theorem enc_s_outcome_panic_reason : forall r1 s1 r2 s2,
  enc_s_outcome (SPanicOut r1 s1) =
  enc_s_outcome (SPanicOut r2 s2) -> r1 = r2.
Proof.
  intros r1 s1 r2 s2 H. simpl in H.
  apply reason_code_injective. congruence.
Qed.

Lemma app_eq_len : forall (l1 l2 : list Z) t1 t2,
  length l1 = length l2 -> l1 ++ t1 = l2 ++ t2 ->
  l1 = l2 /\ t1 = t2.
Proof.
  induction l1 as [|a l1 IH]; intros [|b l2] t1 t2 Hlen Hrest;
    simpl in *.
  - split; congruence.
  - congruence.
  - congruence.
  - injection Hrest as Hab Htail. subst b.
  destruct (IH l2 t1 t2 ltac:(lia) Htail) as [Ht Hc].
  split; [f_equal; exact Ht | exact Hc].
Qed.

Lemma map_Zofnat_injective : forall (l1 l2 : list nat),
  map Z.of_nat l1 = map Z.of_nat l2 -> l1 = l2.
Proof.
  induction l1 as [|a l1 IH]; intros [|b l2] H; simpl in H;
    try congruence.
  injection H as Hab Hrest.
  apply Nat2Z.inj in Hab. subst b.
  f_equal. apply IH. exact Hrest.
Qed.

Lemma enc_state_trace : forall s1 s2,
  (Z.of_nat (length (st_trace s1)) :: st_trace s1 ++
   Z.of_nat (length (st_cleanup s1)) ::
   map Z.of_nat (st_cleanup s1)) =
  (Z.of_nat (length (st_trace s2)) :: st_trace s2 ++
   Z.of_nat (length (st_cleanup s2)) ::
   map Z.of_nat (st_cleanup s2)) ->
  st_trace s1 = st_trace s2 /\
  st_cleanup s1 = st_cleanup s2.
Proof.
  intros s1 s2 H.
  assert (Hlen : length (st_trace s1) = length (st_trace s2)).
  { injection H as H1 _. apply Nat2Z.inj in H1. exact H1. }
  injection H as _ Hrest.
  (* Equal-length trace heads of equal appends are equal,
     and the tails then agree. *)
  assert (Htrace : st_trace s1 = st_trace s2 /\
    Z.of_nat (length (st_cleanup s1)) ::
      map Z.of_nat (st_cleanup s1) =
    Z.of_nat (length (st_cleanup s2)) ::
      map Z.of_nat (st_cleanup s2)).
  { apply (app_eq_len _ _ _ _ Hlen Hrest). }
  destruct Htrace as [Htrace Hctail].
  split; [exact Htrace|].
  injection Hctail as _ Hcmap.
  apply map_Zofnat_injective. exact Hcmap.
Qed.

Theorem enc_s_outcome_observable : forall o1 o2,
  enc_s_outcome o1 = enc_s_outcome o2 ->
  st_trace (match o1 with SDone s | SPanicOut _ s
                          | SOutOfFuel s => s end) =
  st_trace (match o2 with SDone s | SPanicOut _ s
                          | SOutOfFuel s => s end) /\
  st_cleanup (match o1 with SDone s | SPanicOut _ s
                            | SOutOfFuel s => s end) =
  st_cleanup (match o2 with SDone s | SPanicOut _ s
                            | SOutOfFuel s => s end).
Proof.
  intros [] [] H; simpl in H; try congruence;
    repeat split; try reflexivity;
    try (apply (enc_state_trace _ _); congruence).
Qed.

(* ---------- fexpr outcome encoding ----------
   [0;0;n] int, [0;1;b] bool, [0;2;bytes...] string,
   [0;3;elems...] vector, [0;4] closure (tag only: closure
   identity is not observable in the harness, labelled),
   [1;code] panic, [2] out of fuel. *)

Definition enc_fval (v : fval) : list Z :=
  match v with
  | FVInt n => [0; 0; n]
  | FVBool b => [0; 1; if b then 1 else 0]
  | FVStr bs => 0 :: 2 :: map Z.of_nat bs
  | FVVec xs => 0 :: 3 :: xs
  | FVClos _ _ _ => [0; 4]
  end.

Definition enc_foutcome (o : foutcome) : list Z :=
  match o with
  | FDone v => enc_fval v
  | FPanic r => [1; reason_code r]
  | FOutOfFuel => [2]
  end.

(* Injective on non-closure values; closure tag is the one
   labelled non-injective case. *)
Theorem enc_fval_injective_nonclos : forall v1 v2,
  (match v1 with FVClos _ _ _ => False | _ => True end) ->
  (match v2 with FVClos _ _ _ => False | _ => True end) ->
  enc_fval v1 = enc_fval v2 -> v1 = v2.
Proof.
  intros [] [] H1 H2 H; simpl in *; try contradiction;
    try congruence.
  - destruct b, b0; simpl in H; congruence.
  - f_equal. injection H as Hmap.
    apply map_Zofnat_injective. exact Hmap.
Qed.

Theorem enc_foutcome_panic_reason : forall r1 r2,
  enc_foutcome (FPanic r1) = enc_foutcome (FPanic r2) ->
  r1 = r2.
Proof.
  intros r1 r2 H. simpl in H.
  apply reason_code_injective. congruence.
Qed.

(* Send/Sync harness verdicts are sendb/syncb themselves;
   R2 proved they agree with the derivation judgments
   (send_sync_complete), so no new encoder is needed. *)

Print Assumptions reason_code_injective.
Print Assumptions enc_outcome_injective.
Print Assumptions enc_s_outcome_observable.
Print Assumptions enc_fval_injective_nonclos.
