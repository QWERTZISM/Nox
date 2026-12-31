(* Item 29 closure tranche (29 Dec 2026, local only).
   Checked with Coq 8.18.0.  No Admitted, no axioms:
   headline theorems end with Print Assumptions showing
   "Closed under the global context".

   Scope, stated plainly.  Three small models for the
   item-29 closure work:

   1. Checkpoint contract (SEMANTICS S7.5): a stack of
      checkpoint frames, each with an owner (async task /
      OS thread identity) and a cleanup-pending flag for
      the frames the jump would skip.  A jump is accepted
      exactly when the code is non-zero, a checkpoint is
      active, the innermost frame's owner is the current
      owner, and either no cleanup is pending or the call
      site carries the explicit unsafe acknowledgement.
      This models the seam containment (item 28-F) plus
      the item-29 checker gate; the may-jump call graph
      relation models the module-scan registry propagation
      for direct calls.  Indirect calls (callbacks,
      methods, generic instantiations, closures, extern C)
      are not in this relation and remain the labelled
      trusted remainder.

   2. Module-private visibility (SEMANTICS S6.25): a
      private declaration resolves only from its own
      module; a public one resolves anywhere; mangling
      (module, name) is injective; a plain reference can
      never denote a mangled symbol (the reserved
      nxpriv<digit> prefix in the implementation).

   3. S0.7 emitted shape: panic sites are exactly the
      checked operations; a program with no checked
      operation emits no panic runtime; each checked
      operation contributes exactly one conditional
      branch.  Sampled IR text inspection is
      tests/item29_ir_inspection.py.

   This is NOT a verified compiler.  The mapping from the
   real frontend / seam to these models is
   differential-tested (tests/item29_checkpoint.py,
   tests/item29_module_private.py,
   tests/item29_ir_inspection.py) and otherwise trusted.
   LLVM and the C seed/bridge remain trusted.
   SPDX-License-Identifier: MIT *)

Require Import Arith.
Require Import List.
Require Import Bool.
Require Import Lia.
Import ListNotations.

(* ============================================================ *)
(* 1. Checkpoint contract                                       *)
(* ============================================================ *)

Record cpframe : Type := {
  cp_owner : nat;    (* async task / OS thread identity *)
  cp_cleanup : bool  (* cleanup pending in skipped frames *)
}.

Definition cp_accept (stack : list cpframe) (cur : nat)
                     (code : nat) (ack : bool) : bool :=
  match stack with
  | [] => false
  | f :: _ =>
      negb (code =? 0)
      && (cp_owner f =? cur)
      && (negb (cp_cleanup f) || ack)
  end.

Definition cp_jump (stack : list cpframe) (cur : nat)
                   (code : nat) (ack : bool)
  : option (list cpframe * nat) :=
  if cp_accept stack cur code ack
  then Some (tl stack, code)
  else None.

Theorem cp29_accept_iff : forall f rest cur code ack,
  cp_accept (f :: rest) cur code ack = true <->
  code <> 0 /\ cp_owner f = cur
  /\ (cp_cleanup f = false \/ ack = true).
Proof.
  intros f rest cur code ack. unfold cp_accept.
  destruct (code =? 0) eqn:Hcode;
  destruct (cp_owner f =? cur) eqn:Howner;
  destruct (cp_cleanup f) eqn:Hclean;
  destruct ack; simpl;
  rewrite ?Nat.eqb_eq, ?Nat.eqb_neq in *;
  try discriminate; try tauto;
  split; intros H; try discriminate;
  destruct H as [H1 [H2 [H3|H3]]]; congruence.
Qed.

Theorem cp29_jump_pops_innermost : forall f rest cur code ack,
  cp_accept (f :: rest) cur code ack = true ->
  cp_jump (f :: rest) cur code ack = Some (rest, code).
Proof.
  intros. unfold cp_jump. rewrite H. reflexivity.
Qed.

Theorem cp29_nested_targets_innermost :
  forall f g rest cur code ack,
  cp_accept (f :: g :: rest) cur code ack = true ->
  cp_jump (f :: g :: rest) cur code ack
    = Some (g :: rest, code).
Proof.
  intros. apply cp29_jump_pops_innermost. exact H.
Qed.

Theorem cp29_empty_rejected : forall cur code ack,
  cp_jump [] cur code ack = None.
Proof. intros. reflexivity. Qed.

Theorem cp29_zero_rejected : forall f rest cur ack,
  cp_jump (f :: rest) cur 0 ack = None.
Proof.
  intros. unfold cp_jump, cp_accept. simpl. reflexivity.
Qed.

Theorem cp29_cross_owner_rejected :
  forall f rest cur code ack,
  cp_owner f <> cur ->
  cp_jump (f :: rest) cur code ack = None.
Proof.
  intros f rest cur code ack H. unfold cp_jump, cp_accept.
  apply Nat.eqb_neq in H. rewrite H.
  rewrite andb_false_r. reflexivity.
Qed.

(* Post-migration is the same shape: the checkpoint was
   established under owner [old], the task resumed under
   [cur <> old]; the jump is rejected, state unchanged. *)
Theorem cp29_migrated_rejected :
  forall old cur cleanup rest code ack,
  old <> cur ->
  cp_jump ({| cp_owner := old; cp_cleanup := cleanup |}
           :: rest) cur code ack = None.
Proof.
  intros. apply cp29_cross_owner_rejected. simpl. exact H.
Qed.

(* The checker gate: without the unsafe acknowledgement,
   an accepted jump skips no cleanup. *)
Theorem cp29_safe_jump_skips_no_cleanup :
  forall f rest cur code,
  cp_accept (f :: rest) cur code false = true ->
  cp_cleanup f = false.
Proof.
  intros f rest cur code H.
  apply cp29_accept_iff in H. destruct H as [_ [_ [H|H]]].
  - exact H.
  - discriminate H.
Qed.

Theorem cp29_cleanup_needs_ack :
  forall f rest cur code,
  cp_cleanup f = true ->
  cp_accept (f :: rest) cur code false = false.
Proof.
  intros f rest cur code H. unfold cp_accept.
  rewrite H. simpl. rewrite andb_false_r. reflexivity.
Qed.

Example cp29_ack_may_skip_cleanup :
  cp_jump [{| cp_owner := 1; cp_cleanup := true |}] 1 7 true
  = Some ([], 7).
Proof. reflexivity. Qed.

Example cp29_safe_jump_runs :
  cp_jump [{| cp_owner := 1; cp_cleanup := false |}] 1 7 false
  = Some ([], 7).
Proof. reflexivity. Qed.

(* May-jump call graph: [direct f] = f calls
   checkpoint_jump itself; [calls f] = direct callees.
   The registry is the least closure, as computed by the
   module scan fixpoint. *)
Inductive may_jump (direct : nat -> bool)
                   (calls : nat -> list nat) : nat -> Prop :=
  | mj_direct : forall f, direct f = true ->
                may_jump direct calls f
  | mj_call : forall f g, In g (calls f) ->
              may_jump direct calls g ->
              may_jump direct calls f.

Theorem may_jump_direct : forall direct calls f,
  direct f = true -> may_jump direct calls f.
Proof. intros. apply mj_direct. exact H. Qed.

Theorem may_jump_propagates : forall direct calls f g,
  In g (calls f) -> may_jump direct calls g ->
  may_jump direct calls f.
Proof. intros. eapply mj_call; eassumption. Qed.

Theorem may_jump_chain : forall direct calls f g h,
  In g (calls f) -> In h (calls g) -> direct h = true ->
  may_jump direct calls f.
Proof.
  intros direct calls f g h H1 H2 H3.
  eapply mj_call. exact H1.
  eapply mj_call. exact H2.
  apply mj_direct. exact H3.
Qed.

(* ============================================================ *)
(* 2. Module-private visibility                                 *)
(* ============================================================ *)

Inductive visibility : Type := Public | Private.

Definition resolves (decl_mod ref_mod : nat)
                    (v : visibility) : bool :=
  match v with
  | Public => true
  | Private => decl_mod =? ref_mod
  end.

Theorem private_same_module : forall m,
  resolves m m Private = true.
Proof. intros. unfold resolves. apply Nat.eqb_refl. Qed.

Theorem private_cross_module : forall decl ref,
  decl <> ref -> resolves decl ref Private = false.
Proof.
  intros. unfold resolves. apply Nat.eqb_neq. exact H.
Qed.

Theorem public_anywhere : forall decl ref,
  resolves decl ref Public = true.
Proof. intros. reflexivity. Qed.

Theorem resolves_iff : forall decl ref v,
  resolves decl ref v = true <->
  v = Public \/ decl = ref.
Proof.
  intros decl ref v. destruct v; unfold resolves.
  - split; intros _. left. reflexivity. reflexivity.
  - rewrite Nat.eqb_eq. split; intros H.
    + right. exact H.
    + destruct H as [H|H]. discriminate H. exact H.
Qed.

(* Mangled symbols: (module serial, name id). *)
Definition mangle (m name : nat) : nat * nat := (m, name).

Theorem mangle_injective : forall m1 n1 m2 n2,
  mangle m1 n1 = mangle m2 n2 -> m1 = m2 /\ n1 = n2.
Proof.
  intros m1 n1 m2 n2 H. unfold mangle in H.
  injection H. auto.
Qed.

Theorem mangle_distinct_modules : forall m1 m2 n,
  m1 <> m2 -> mangle m1 n <> mangle m2 n.
Proof.
  intros m1 m2 n H Heq.
  apply mangle_injective in Heq. destruct Heq.
  apply H. exact H0.
Qed.

(* Plain references and mangled symbols are disjoint
   namespaces: spelling the mangled form in source is
   rejected (reserved nxpriv<digit> prefix), modelled by
   distinct constructors. *)
Inductive symbol : Type :=
  | Plain (name : nat)
  | Mangled (m name : nat).

Theorem plain_ne_mangled : forall n m n',
  Plain n <> Mangled m n'.
Proof. intros n m n' H. discriminate H. Qed.

Example private_two_modules_coexist :
  mangle 2 7 <> mangle 3 7.
Proof. apply mangle_distinct_modules. lia. Qed.

(* ============================================================ *)
(* 3. S0.7 emitted shape                                        *)
(* ============================================================ *)

Inductive irop : Type :=
  | CheckedOp    (* overflow/div/shift/cast/index guard *)
  | WrappingOp   (* wrapping_* : no guard *)
  | FloatOp.     (* float arithmetic: no guard *)

Definition op_sites (op : irop) : nat :=
  match op with CheckedOp => 1 | _ => 0 end.

Definition op_branches (op : irop) : nat := op_sites op.

Fixpoint panic_sites (ops : list irop) : nat :=
  match ops with
  | [] => 0
  | op :: rest => op_sites op + panic_sites rest
  end.

Fixpoint panic_branches (ops : list irop) : nat :=
  match ops with
  | [] => 0
  | op :: rest => op_branches op + panic_branches rest
  end.

Definition emits_panic_runtime (ops : list irop) : bool :=
  0 <? panic_sites ops.

Theorem no_sites_no_runtime : forall ops,
  panic_sites ops = 0 -> emits_panic_runtime ops = false.
Proof.
  intros ops H. unfold emits_panic_runtime.
  rewrite H. reflexivity.
Qed.

Theorem wrapping_float_no_sites : forall ops,
  (forall op, In op ops -> op <> CheckedOp) ->
  panic_sites ops = 0.
Proof.
  induction ops as [|op rest IH]; intros H. reflexivity.
  simpl. assert (op <> CheckedOp) as Hop.
  { apply H. left. reflexivity. }
  destruct op.
  - congruence.
  - simpl. apply IH. intros x Hx. apply H. right. exact Hx.
  - simpl. apply IH. intros x Hx. apply H. right. exact Hx.
Qed.

Theorem one_checked_one_site : forall ops,
  panic_sites (CheckedOp :: ops) = S (panic_sites ops).
Proof. intros. reflexivity. Qed.

Theorem branches_eq_sites : forall ops,
  panic_branches ops = panic_sites ops.
Proof.
  induction ops as [|op rest IH]. reflexivity.
  simpl. unfold op_branches. rewrite IH. reflexivity.
Qed.

Theorem sites_app : forall a b,
  panic_sites (a ++ b) = panic_sites a + panic_sites b.
Proof.
  induction a as [|op rest IH]; intros b. reflexivity.
  simpl. rewrite IH. lia.
Qed.

Example hello_no_runtime :
  emits_panic_runtime [WrappingOp; FloatOp] = false.
Proof. reflexivity. Qed.

Example checked_add_runtime :
  emits_panic_runtime [CheckedOp] = true.
Proof. reflexivity. Qed.

(* Headline: the three contracts together. *)
Theorem closure29_headline :
  (forall f rest cur code,
     cp_accept (f :: rest) cur code false = true ->
     cp_cleanup f = false /\ cp_owner f = cur /\ code <> 0)
  /\ (forall decl ref, decl <> ref ->
        resolves decl ref Private = false)
  /\ (forall ops, panic_sites ops = 0 ->
        emits_panic_runtime ops = false).
Proof.
  split; [| split].
  - intros f rest cur code H.
    apply cp29_accept_iff in H.
    destruct H as [Hcode [Howner [Hclean|Hack]]].
    + auto.
    + discriminate Hack.
  - intros. apply private_cross_module. exact H.
  - intros. apply no_sites_no_runtime. exact H.
Qed.

Print Assumptions closure29_headline.
Print Assumptions cp29_accept_iff.
Print Assumptions resolves_iff.
