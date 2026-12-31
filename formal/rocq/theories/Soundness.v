(* R2 soundness for the Nox core subset (CORE_SUBSET.md):
   statement progress/preservation through exec, static
   no-use-after-move/drop (ownership state in the typing
   context), cleanup exactly once incl. nested blocks and
   none on panic, must-use Result as typing state with
   multiple obligations, Send/Sync derivation soundness
   (S6.12), and a coherent subset expansion: functions/calls
   (named recursion via fuel), closures, strings and
   collections abstractly, each with typing + evaluation +
   progress/preservation.
   Checked with Coq 8.18.0.  No Admitted, no axioms:
   headline theorems end with Print Assumptions showing
   "Closed under the global context".
   No verified-compiler claim: LLVM, the C seed/bridge and
   the frontend correspondence remain trusted
   (TRUSTED_BASE.md); unsafe impl Send/Sync is excluded
   from the derivation and labelled trusted.
   SPDX-License-Identifier: MIT *)

Require Import ZArith.
Require Import List.
Require Import Bool.
Require Import Arith.
Require Import Lia.
Require Import Nox.Core.
Import ListNotations.
Open Scope Z_scope.

(* ---------- Ownership typing context ---------- *)
(* A typing context entry carries the binding state, so
   use-after-move/drop is a typing rejection, not only a
   dynamic trap (S6.5/S6.7). *)

Definition octx := list (nat * ty * binding_state).

Fixpoint olookup (c : octx) (x : nat)
  : option (ty * binding_state) :=
  match c with
  | [] => None
  | ((y, t), st) :: rest =>
      if Nat.eq_dec x y then Some (t, st) else olookup rest x
  end.

Fixpoint oupdate (c : octx) (x : nat) (t : ty)
  (st : binding_state) : octx :=
  match c with
  | [] => [(x, t, st)]
  | ((y, t0), st0) :: rest =>
      if Nat.eq_dec x y then (x, t, st) :: rest
      else (y, t0, st0) :: oupdate rest x t st
  end.

Lemma olookup_oupdate_same : forall c x t st,
  olookup (oupdate c x t st) x = Some (t, st).
Proof.
  induction c as [|[[y t0] st0] rest IH]; intros x t st; simpl.
  - destruct (Nat.eq_dec x x); congruence.
  - destruct (Nat.eq_dec x y) as [->|Hne]; simpl.
    + destruct (Nat.eq_dec y y); congruence.
    + destruct (Nat.eq_dec x y); congruence.
Qed.

Lemma olookup_oupdate_other : forall c x y t st,
  x <> y -> olookup (oupdate c x t st) y = olookup c y.
Proof.
  induction c as [|[[z t0] st0] rest IH]; intros x y t st Hne; simpl.
  - destruct (Nat.eq_dec y x); congruence.
  - destruct (Nat.eq_dec x z) as [->|Hxz]; simpl.
    + destruct (Nat.eq_dec y z); congruence.
    + destruct (Nat.eq_dec y z) as [->|Hyz].
      * destruct (Nat.eq_dec z z); congruence.
      * rewrite IH by exact Hne. reflexivity.
Qed.

Lemma lookup_update_other : forall s x y v st,
  x <> y -> lookup (update s x v st) y = lookup s y.
Proof.
  induction s as [|[[z v0] st0] rest IH]; intros x y v st Hne; simpl.
  - destruct (Nat.eq_dec y x); congruence.
  - destruct (Nat.eq_dec x z) as [->|Hxz]; simpl.
    + destruct (Nat.eq_dec y z); congruence.
    + destruct (Nat.eq_dec y z) as [->|Hyz].
      * destruct (Nat.eq_dec z z); congruence.
      * rewrite IH by exact Hne. reflexivity.
Qed.

(* Store agrees with the ownership context exactly: same
   type and same binding state for every binding. *)
Definition store_wt_o (c : octx) (s : store) : Prop :=
  forall x t st, olookup c x = Some (t, st) ->
    exists v, lookup s x = Some (v, st) /\ val_ty v = t.

Lemma store_wt_o_update : forall c s x t st v,
  store_wt_o c s -> val_ty v = t ->
  store_wt_o (oupdate c x t st) (update s x v st).
Proof.
  intros c s x t st v Hwt Hv y t' st' Hy.
  destruct (Nat.eq_dec y x) as [->|Hne].
  - rewrite olookup_oupdate_same in Hy.
    injection Hy as Ht Hst. subst t' st'.
    exists v. split; [apply lookup_update_same | exact Hv].
  - rewrite olookup_oupdate_other in Hy by congruence.
    destruct (Hwt y t' st' Hy) as [v0 [Hlook Hty]].
    exists v0. split; [|exact Hty].
    rewrite lookup_update_other by congruence. exact Hlook.
Qed.

(* ---------- Expression typing with ownership ---------- *)

Inductive o_has_type (c : octx) : expr -> ty -> Prop :=
  | OHTLit : forall n, in_i32 n -> o_has_type c (ELit n) TInt
  | OHTBool : forall b, o_has_type c (EBool b) TBool
  | OHTVar : forall x t st, olookup c x = Some (t, st) ->
               readable st = true -> o_has_type c (EVar x) t
  | OHTAdd : forall a b, o_has_type c a TInt ->
               o_has_type c b TInt -> o_has_type c (EAdd a b) TInt
  | OHTSub : forall a b, o_has_type c a TInt ->
               o_has_type c b TInt -> o_has_type c (ESub a b) TInt
  | OHTMul : forall a b, o_has_type c a TInt ->
               o_has_type c b TInt -> o_has_type c (EMul a b) TInt
  | OHTDiv : forall a b, o_has_type c a TInt ->
               o_has_type c b TInt -> o_has_type c (EDiv a b) TInt
  | OHTRem : forall a b, o_has_type c a TInt ->
               o_has_type c b TInt -> o_has_type c (ERem a b) TInt
  | OHTNeg : forall a, o_has_type c a TInt ->
               o_has_type c (ENeg a) TInt
  | OHTLt : forall a b, o_has_type c a TInt ->
              o_has_type c b TInt -> o_has_type c (ELt a b) TBool
  | OHTEq : forall a b, o_has_type c a TInt ->
              o_has_type c b TInt -> o_has_type c (EEq a b) TBool
  | OHTIndex : forall xs i, o_has_type c i TInt ->
                 o_has_type c (EIndex xs i) TInt
  | OHTOk : forall a, o_has_type c a TInt ->
              o_has_type c (EOk a) TResultInt
  | OHTErr : forall a, o_has_type c a TInt ->
               o_has_type c (EErr a) TResultInt.

(* Expression progress+preservation with ownership: a
   well-typed expression yields a value of its type or
   panics with a reason that is neither PTypeError nor
   PUseAfterMove.  Static ownership excludes the dynamic
   use-after-move trap for well-typed programs. *)
Theorem eval_o_typed : forall c s e t,
  store_wt_o c s -> o_has_type c e t ->
  (exists v, eval s e = Done v /\ val_ty v = t) \/
  (exists r, eval s e = Panic r /\ r <> PTypeError /\
             r <> PUseAfterMove /\ r <> PMustUseUnchecked).
Proof.
  intros c s e t Hwt Hty. induction Hty; simpl.
  - left. exists (VInt n). split; [|reflexivity].
    apply in_i32b_true in H. rewrite H. reflexivity.
  - left. exists (VBool b). auto.
  - destruct (Hwt x t st H) as [v [Hlook Hv]].
    rewrite Hlook, H0. left. exists v. auto.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 [Hr1 [Hr2 Hr3]]]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 [Hr4 [Hr5 Hr6]]]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_add, checked_bin.
      destruct (in_i32b (n + n0)).
      * left. exists (VInt (n + n0)). auto.
      * right. exists POverflow. repeat split; congruence.
    + destruct v1; simpl in T1; try discriminate.
      right. exists r2. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 [Hr1 [Hr2 Hr3]]]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 [Hr4 [Hr5 Hr6]]]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_sub, checked_bin.
      destruct (in_i32b (n - n0)).
      * left. exists (VInt (n - n0)). auto.
      * right. exists POverflow. repeat split; congruence.
    + destruct v1; simpl in T1; try discriminate.
      right. exists r2. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 [Hr1 [Hr2 Hr3]]]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 [Hr4 [Hr5 Hr6]]]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_mul, checked_bin.
      destruct (in_i32b (n * n0)).
      * left. exists (VInt (n * n0)). auto.
      * right. exists POverflow. repeat split; congruence.
    + destruct v1; simpl in T1; try discriminate.
      right. exists r2. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 [Hr1 [Hr2 Hr3]]]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 [Hr4 [Hr5 Hr6]]]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_div. destruct (Z.eq_dec n0 0).
      * right. exists PDivByZero. repeat split; congruence.
      * destruct (in_i32b (Z.quot n n0)).
        -- left. exists (VInt (Z.quot n n0)). auto.
        -- right. exists PDivOverflow. repeat split; congruence.
    + destruct v1; simpl in T1; try discriminate.
      right. exists r2. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 [Hr1 [Hr2 Hr3]]]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 [Hr4 [Hr5 Hr6]]]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_rem. destruct (Z.eq_dec n0 0).
      * right. exists PDivByZero. repeat split; congruence.
      * destruct (in_i32b (Z.quot n n0)).
        -- left. exists (VInt (Z.rem n n0)). auto.
        -- right. exists PDivOverflow. repeat split; congruence.
    + destruct v1; simpl in T1; try discriminate.
      right. exists r2. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty as [[v [E T]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
    + destruct v; simpl in T; try discriminate.
      unfold checked_neg. destruct (in_i32b (-n)).
      * left. exists (VInt (-n)). auto.
      * right. exists POverflow. repeat split; congruence.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 [Hr1 [Hr2 Hr3]]]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 [Hr4 [Hr5 Hr6]]]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      left. exists (VBool (n <? n0)). auto.
    + destruct v1; simpl in T1; try discriminate.
      right. exists r2. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 [Hr1 [Hr2 Hr3]]]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 [Hr4 [Hr5 Hr6]]]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      left. exists (VBool (n =? n0)). auto.
    + destruct v1; simpl in T1; try discriminate.
      right. exists r2. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty as [[v [E T]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
    + destruct v; simpl in T; try discriminate.
      unfold checked_index.
      destruct ((0 <=? n) && (n <? Z.of_nat (length xs))).
      * left. exists (VInt (nth (Z.to_nat n) xs 0)). auto.
      * right. exists PIndexOutOfBounds.
        repeat split; congruence.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty as [[v [E T]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
    + destruct v; simpl in T; try discriminate.
      left. exists (VOk n). auto.
    + right. exists r. repeat split; simpl; assumption.
  - destruct IHHty as [[v [E T]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
    + destruct v; simpl in T; try discriminate.
      left. exists (VErr n). auto.
    + right. exists r. repeat split; simpl; assumption.
Qed.

(* ---------- Statement typing: ownership + must-use state ---------- *)
(* obs is the list of pending must-use obligation ids
   (S6.24).  A block is typed only if its inner obligations
   start and end empty: one unchecked obligation of many is
   a static rejection.  Branch/loop joins require equal
   output contexts (a labelled restriction of the model;
   the frontend joins more generally). *)

Inductive stmt_typed : octx -> list nat -> list stmt ->
                       octx -> list nat -> Prop :=
  | STNil : forall c obs, stmt_typed c obs [] c obs
  | STCons : forall c obs s c1 obs1 rest c2 obs2,
      step_typed c obs s c1 obs1 ->
      stmt_typed c1 obs1 rest c2 obs2 ->
      stmt_typed c obs (s :: rest) c2 obs2
with step_typed : octx -> list nat -> stmt ->
                  octx -> list nat -> Prop :=
  | STLet : forall c obs x e t, o_has_type c e t ->
      step_typed c obs (SLet x e) (oupdate c x t Owned) obs
  | STAssign : forall c obs x e t st,
      olookup c x = Some (t, st) -> readable st = true ->
      o_has_type c e t ->
      step_typed c obs (SAssign x e) (oupdate c x t Owned) obs
  | STPrint : forall c obs e, o_has_type c e TInt ->
      step_typed c obs (SPrint e) c obs
  | STIf : forall c obs e t f c' obs',
      o_has_type c e TBool ->
      stmt_typed c obs t c' obs' ->
      stmt_typed c obs f c' obs' ->
      step_typed c obs (SIf e t f) c' obs'
  | STWhile : forall c obs e body,
      o_has_type c e TBool ->
      stmt_typed c obs body c obs ->
      step_typed c obs (SWhile e body) c obs
  | STDefer : forall c obs id,
      step_typed c obs (SDefer id) c obs
  | STBlock : forall c obs body c',
      stmt_typed c [] body c' [] ->
      step_typed c obs (SBlock body) c' obs
  | STLetResult : forall c obs x e,
      o_has_type c e TResultInt ->
      step_typed c obs (SLetResult x e)
        (oupdate c x TResultInt Owned) (x :: obs)
  | STCheck : forall c obs x st,
      In x obs -> olookup c x = Some (TResultInt, st) ->
      readable st = true ->
      step_typed c obs (SCheck x) c (remove Nat.eq_dec x obs)
  | STMove : forall c obs x t,
      olookup c x = Some (t, Owned) ->
      step_typed c obs (SMove x) (oupdate c x t Moved) obs
  | STBorrow : forall c obs x t,
      olookup c x = Some (t, Owned) ->
      step_typed c obs (SBorrow x) (oupdate c x t Borrowed) obs
  | STBorrowMut : forall c obs x t,
      olookup c x = Some (t, Owned) ->
      step_typed c obs (SBorrowMut x)
        (oupdate c x t BorrowMut) obs
  | STDrop : forall c obs x t st,
      olookup c x = Some (t, st) -> readable st = true ->
      step_typed c obs (SDrop x) (oupdate c x t Dropped) obs
  | STPanic : forall c obs, step_typed c obs SPanic c obs.

(* Machine state well-typed: store matches ownership
   context and pending obligations match typing state. *)
Definition state_wt (c : octx) (obs : list nat) (s : state)
  : Prop :=
  store_wt_o c (st_store s) /\ st_pending s = obs.

(* Progress + preservation through exec: a well-typed
   program either finishes in a well-typed state (store
   typing and obligation state preserved), panics only
   with a non-type-error, non-use-after-move,
   non-must-use reason (explicit panic and checked traps
   remain possible), or runs out of fuel.  It never gets
   stuck: exec is total and every panic it can produce
   for a well-typed program is accounted for. *)
Theorem exec_sound : forall fuel prog c obs s c' obs',
  stmt_typed c obs prog c' obs' -> state_wt c obs s ->
  match exec fuel s prog with
  | SDone s' => state_wt c' obs' s'
  | SPanicOut r _ => r <> PTypeError /\ r <> PUseAfterMove /\
                     r <> PMustUseUnchecked
  | SOutOfFuel _ => True
  end.
Proof.
  induction fuel as [|fuel IH]; intros prog c obs s c' obs' Hty Hwt.
  - simpl. exact I.
  - destruct prog as [|st rest].
    + simpl. inversion Hty; subst. exact Hwt.
    + inversion Hty as [|? ? ? c1 obs1 ? ? ? Hstep Hrest];
      subst. destruct Hwt as [Hstore Hpend].
      destruct Hstep; simpl.
      * (* SLet *) 
        destruct (eval_o_typed _ _ _ _ Hstore H)
          as [[v [E Tv]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
        -- apply (IH rest _ _ _ _ _ Hrest). split; simpl.
           ++ apply store_wt_o_update; assumption.
           ++ exact Hpend.
        -- repeat split; simpl; assumption.
      * (* SAssign *)
        destruct (eval_o_typed _ _ _ _ Hstore H1)
          as [[v [E Tv]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
        -- apply (IH rest _ _ _ _ _ Hrest). split; simpl.
           ++ apply store_wt_o_update; assumption.
           ++ exact Hpend.
        -- repeat split; simpl; assumption.
      * (* SPrint *)
        destruct (eval_o_typed _ _ _ _ Hstore H)
          as [[v [E Tv]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
        -- destruct v; simpl in Tv; try discriminate.
           apply (IH rest _ _ _ _ _ Hrest). split; simpl; assumption.
        -- repeat split; simpl; assumption.
      * (* SIf *)
        destruct (eval_o_typed _ _ _ _ Hstore H)
          as [[v [E Tv]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
        -- destruct v; simpl in Tv; try discriminate.
           destruct b.
           ++ destruct (exec fuel s t) eqn:Eexec.
              ** apply (IH rest _ _ _ _ _ Hrest).
                 pose proof (IH t _ _ _ _ _ H0
                   (conj Hstore Hpend)) as Hsound.
                 rewrite Eexec in Hsound. exact Hsound.
              ** pose proof (IH t _ _ _ _ _ H0
                   (conj Hstore Hpend)) as Hsound.
                 rewrite Eexec in Hsound. exact Hsound.
              ** exact I.
           ++ destruct (exec fuel s f) eqn:Eexec.
              ** apply (IH rest _ _ _ _ _ Hrest).
                 pose proof (IH f _ _ _ _ _ H1
                   (conj Hstore Hpend)) as Hsound.
                 rewrite Eexec in Hsound. exact Hsound.
              ** pose proof (IH f _ _ _ _ _ H1
                   (conj Hstore Hpend)) as Hsound.
                 rewrite Eexec in Hsound. exact Hsound.
              ** exact I.
        -- repeat split; simpl; assumption.
      * (* SWhile *)
        destruct (eval_o_typed _ _ _ _ Hstore H)
          as [[v [E Tv]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
        -- destruct v; simpl in Tv; try discriminate.
           destruct b.
           ++ destruct (exec fuel s body) eqn:Eexec.
              ** (* re-enter loop at same fuel': IH applies
                    to the whole remaining program *)
                 assert (Htywhile :
                   stmt_typed c obs (SWhile e body :: rest)
                              c' obs').
                 { eapply STCons; [|exact Hrest].
                   apply STWhile; assumption. }
                 assert (Hwt' : state_wt c obs s0).
                 { pose proof (IH body _ _ _ _ _ H0
                     (conj Hstore Hpend)) as Hb.
                   rewrite Eexec in Hb. exact Hb. }
                 pose proof (IH (SWhile e body :: rest)
                   c obs s0 c' obs' Htywhile Hwt') as Hsound.
                 (* exec fuel s0 (while::rest) is the goal
                    after one unfolding step *)
                 destruct fuel as [|fuel']; simpl in *.
                 --- exact I.
                 --- exact Hsound.
              ** pose proof (IH body _ _ _ _ _ H0
                   (conj Hstore Hpend)) as Hsound.
                 rewrite Eexec in Hsound. exact Hsound.
              ** exact I.
           ++ apply (IH rest _ _ _ _ _ Hrest).
              split; simpl; assumption.
        -- repeat split; simpl; assumption.
      * (* SDefer *)
        apply (IH rest _ _ _ _ _ Hrest). split; simpl; assumption.
      * (* SBlock *)
        destruct (exec fuel
          (mkState (st_store s) [] (st_trace s)
                   (st_cleanup s) []) body) eqn:Eexec.
        -- assert (Hwt' : state_wt c'0 [] s0).
           { pose proof (IH body c [] 
               (mkState (st_store s) [] (st_trace s)
                        (st_cleanup s) []) c'0 [] H
               (conj Hstore eq_refl)) as Hb.
             rewrite Eexec in Hb. exact Hb. }
           destruct Hwt' as [Hstore' Hpend'].
           rewrite Hpend'. simpl.
           apply (IH rest _ _ _ _ _ Hrest). split; simpl.
           ++ exact Hstore'.
           ++ exact Hpend.
        -- pose proof (IH body c []
             (mkState (st_store s) [] (st_trace s)
                      (st_cleanup s) []) c'0 [] H
             (conj Hstore eq_refl)) as Hb.
           rewrite Eexec in Hb. exact Hb.
        -- exact I.
      * (* SLetResult *)
        destruct (eval_o_typed _ _ _ _ Hstore H)
          as [[v [E Tv]]|[r [E [Hr1 [Hr2 Hr3]]]]]; rewrite E.
        -- apply (IH rest _ _ _ _ _ Hrest). split; simpl.
           ++ apply store_wt_o_update; assumption.
           ++ rewrite Hpend. reflexivity.
        -- repeat split; simpl; assumption.
      * (* SCheck *)
        apply (IH rest _ _ _ _ _ Hrest). split; simpl.
        -- exact Hstore.
        -- rewrite Hpend. reflexivity.
      * (* SMove *)
        destruct (Hstore x t Owned H) as [v [Hlook Hv]].
        rewrite Hlook.
        apply (IH rest _ _ _ _ _ Hrest). split; simpl.
        -- apply store_wt_o_update; assumption.
        -- exact Hpend.
      * (* SBorrow *)
        destruct (Hstore x t Owned H) as [v [Hlook Hv]].
        rewrite Hlook.
        apply (IH rest _ _ _ _ _ Hrest). split; simpl.
        -- apply store_wt_o_update; assumption.
        -- exact Hpend.
      * (* SBorrowMut *)
        destruct (Hstore x t Owned H) as [v [Hlook Hv]].
        rewrite Hlook.
        apply (IH rest _ _ _ _ _ Hrest). split; simpl.
        -- apply store_wt_o_update; assumption.
        -- exact Hpend.
      * (* SDrop *)
        destruct (Hstore x t st H) as [v [Hlook Hv]].
        rewrite Hlook, H0.
        apply (IH rest _ _ _ _ _ Hrest). split; simpl.
        -- apply store_wt_o_update; assumption.
        -- exact Hpend.
      * (* SPanic *)
        repeat split; congruence.
Qed.

(* Corollary: no stuck/type-error outcome, stated directly. *)
Theorem exec_no_type_error : forall fuel prog c obs s c' obs' r s',
  stmt_typed c obs prog c' obs' -> state_wt c obs s ->
  exec fuel s prog = SPanicOut r s' ->
  r <> PTypeError /\ r <> PUseAfterMove /\
  r <> PMustUseUnchecked.
Proof.
  intros fuel prog c obs s c' obs' r s' Hty Hwt Hexec.
  pose proof (exec_sound fuel prog c obs s c' obs' Hty Hwt)
    as Hsound. rewrite Hexec in Hsound. exact Hsound.
Qed.

(* ---------- Static rejection: negative controls ---------- *)
(* A program that dynamically panics with a reason soundness
   excludes cannot be well-typed.  This is the model-level
   compile-time rejection for use-after-move/drop and
   unchecked must-use obligations. *)

Lemma init_state_wt : state_wt [] [] init_state.
Proof.
  split; [intros x t st H; discriminate | reflexivity].
Qed.

Theorem not_typed_of_excluded_panic : forall prog r s',
  exec 100 init_state prog = SPanicOut r s' ->
  (r = PTypeError \/ r = PUseAfterMove \/
   r = PMustUseUnchecked) ->
  ~ exists c' obs', stmt_typed [] [] prog c' obs'.
Proof.
  intros prog r s' Hexec Hr [c' [obs' Hty]].
  destruct (exec_no_type_error 100 prog [] [] init_state
              c' obs' r s' Hty init_state_wt Hexec)
    as [H1 [H2 H3]].
  destruct Hr as [-> | [-> | ->]]; congruence.
Qed.

Example use_after_move_not_typed :
  ~ exists c' obs', stmt_typed [] []
      [SLet 0 (ELit 7); SMove 0; SPrint (EVar 0)] c' obs'.
Proof.
  eapply not_typed_of_excluded_panic.
  - vm_compute. reflexivity.
  - auto.
Qed.

Example double_move_not_typed :
  ~ exists c' obs', stmt_typed [] []
      [SLet 0 (ELit 7); SMove 0; SMove 0] c' obs'.
Proof.
  eapply not_typed_of_excluded_panic.
  - vm_compute. reflexivity.
  - auto.
Qed.

Example use_after_drop_not_typed :
  ~ exists c' obs', stmt_typed [] []
      [SLet 0 (ELit 7); SDrop 0; SPrint (EVar 0)] c' obs'.
Proof.
  eapply not_typed_of_excluded_panic.
  - vm_compute. reflexivity.
  - auto.
Qed.

Example double_drop_not_typed :
  ~ exists c' obs', stmt_typed [] []
      [SLet 0 (ELit 7); SDrop 0; SDrop 0] c' obs'.
Proof.
  eapply not_typed_of_excluded_panic.
  - vm_compute. reflexivity.
  - auto.
Qed.


(* Assignment to a moved binding is rejected statically:
   STAssign requires a readable binding state. *)
Example assign_after_move_rejected :
  ~ exists c' obs', stmt_typed [] []
      [SLet 0 (ELit 7); SMove 0; SAssign 0 (ELit 8)] c' obs'.
Proof.
  intros [c' [obs' Hty]].
  inversion Hty as [|c0 obs0 s0 c1 obs1 rest0 c2 obs2 Hstep1 Hrest1]; subst.
  inversion Hstep1; subst.
  inversion Hrest1 as [|c3 obs3 s3 c4 obs4 rest3 c5 obs5 Hstep2 Hrest2]; subst.
  inversion Hstep2; subst.
  inversion Hrest2 as [|c6 obs6 s6 c7 obs7 rest6 c8 obs8 Hstep3 Hrest3]; subst.
  inversion Hstep3; subst.
  repeat match goal with H : olookup _ _ = _ |- _ => vm_compute in H end.
  match goal with H : Some (_, Moved) = Some _ |- _ =>
    injection H as _ Hst end.
  match goal with H : readable ?st = true, Hst : Moved = ?st |- _ =>
    rewrite <- Hst in H; discriminate H end.
Qed.

Example borrow_after_move_rejected :
  ~ exists c' obs', stmt_typed [] []
      [SLet 0 (ELit 7); SMove 0; SBorrow 0] c' obs'.
Proof.
  intros [c' [obs' Hty]].
  inversion Hty as [|c0 obs0 s0 c1 obs1 rest0 c2 obs2 Hstep1 Hrest1]; subst.
  inversion Hstep1; subst.
  inversion Hrest1 as [|c3 obs3 s3 c4 obs4 rest3 c5 obs5 Hstep2 Hrest2]; subst.
  inversion Hstep2; subst.
  inversion Hrest2 as [|c6 obs6 s6 c7 obs7 rest6 c8 obs8 Hstep3 Hrest3]; subst.
  inversion Hstep3; subst.
  repeat match goal with H : olookup _ _ = _ |- _ => vm_compute in H end.
  match goal with H : Some (_, Moved) = Some _ |- _ =>
    injection H as _ Hst; subst end.
  congruence.
Qed.

(* ---------- Must-use: multiple obligations ---------- *)

(* Two obligations, only one checked: dynamic panic and
   therefore static rejection (S6.24). *)
Example must_use_one_of_two_unchecked_panics :
  exists s, exec 20 init_state
    [SBlock [SLetResult 0 (EOk (ELit 1));
             SLetResult 1 (EOk (ELit 2));
             SCheck 0]] = SPanicOut PMustUseUnchecked s.
Proof. vm_compute. eexists. reflexivity. Qed.

Example must_use_one_of_two_unchecked_not_typed :
  ~ exists c' obs', stmt_typed [] []
      [SBlock [SLetResult 0 (EOk (ELit 1));
               SLetResult 1 (EOk (ELit 2));
               SCheck 0]] c' obs'.
Proof.
  destruct must_use_one_of_two_unchecked_panics as [s Hs].
  eapply not_typed_of_excluded_panic; [|auto].
  (* same outcome at fuel 100 *)
  vm_compute. reflexivity.
Qed.

(* Both checked (in either order): typed and runs clean. *)
Example must_use_two_checked_runs :
  match exec 20 init_state
    [SBlock [SLetResult 0 (EOk (ELit 1));
             SLetResult 1 (EErr (ELit 2));
             SCheck 1; SCheck 0]] with
  | SDone s => st_pending s = []
  | _ => False
  end.
Proof. vm_compute. reflexivity. Qed.

Example must_use_two_checked_typed :
  exists c' obs', stmt_typed [] []
    [SBlock [SLetResult 0 (EOk (ELit 1));
             SLetResult 1 (EErr (ELit 2));
             SCheck 1; SCheck 0]] c' obs' /\ obs' = [].
Proof.
  eexists. eexists. split; [|reflexivity].
  eapply STCons; [|apply STNil].
  apply STBlock.
  eapply STCons; [apply STLetResult; apply OHTOk; apply OHTLit;
                 unfold in_i32, i32_min, i32_max; lia|].
  eapply STCons; [apply STLetResult; apply OHTErr; apply OHTLit;
                 unfold in_i32, i32_min, i32_max; lia|].
  eapply STCons; [eapply STCheck; simpl; auto|].
  eapply STCons; [eapply STCheck; simpl; auto|].
  apply STNil.
Qed.

(* Checking an obligation that does not exist is rejected:
   STCheck requires membership in the obligation state. *)
Example check_unknown_obligation_rejected :
  ~ exists c' obs', stmt_typed [] [] [SCheck 0] c' obs'.
Proof.
  intros [c' [obs' Hty]].
  inversion Hty as [|c0 obs0 s0 c1 obs1 rest0 c2 obs2 Hstep Hrest]; subst.
  inversion Hstep; subst. simpl in *. contradiction.
Qed.

(* ---------- Cleanup exactly once, nested, panic ---------- *)

(* Running defers twice adds nothing the second time. *)
Theorem run_defers_idempotent : forall s,
  st_cleanup (run_defers (run_defers s)) =
  st_cleanup (run_defers s).
Proof. intro s. simpl. rewrite app_nil_r. reflexivity. Qed.

(* Each registered defer id contributes exactly its
   occurrence count to the cleanup trace: no defer is
   dropped or duplicated by run_defers. *)
Theorem cleanup_count_occ : forall s id,
  count_occ Nat.eq_dec (st_cleanup (run_defers s)) id =
  (count_occ Nat.eq_dec (st_cleanup s) id +
   count_occ Nat.eq_dec (st_defers s) id)%nat.
Proof.
  intros s id. simpl. apply count_occ_app.
Qed.

(* Normal block exit appends exactly the block's defer
   stack (LIFO) to the cleanup trace, once. *)
Theorem block_exit_cleanup : forall fuel s body rest s',
  exec fuel (mkState (st_store s) [] (st_trace s)
                     (st_cleanup s) []) body = SDone s' ->
  st_pending s' = [] ->
  exec (S fuel) s (SBlock body :: rest) =
  exec fuel (mkState (st_store s') (st_defers s)
                     (st_trace s')
                     (st_cleanup s' ++ st_defers s')
                     (st_pending s)) rest.
Proof.
  intros fuel s body rest s' Hexec Hpend. simpl.
  rewrite Hexec, Hpend. reflexivity.
Qed.

(* Panic exit from a block runs none of its defers and
   does not touch the cleanup trace (S0.1, S6.5): the
   panic state is propagated exactly as produced. *)
Theorem block_panic_no_cleanup : forall fuel s body rest r s',
  exec fuel (mkState (st_store s) [] (st_trace s)
                     (st_cleanup s) []) body =
    SPanicOut r s' ->
  exec (S fuel) s (SBlock body :: rest) = SPanicOut r s'.
Proof.
  intros fuel s body rest r s' Hexec. simpl.
  rewrite Hexec. reflexivity.
Qed.

(* Nested blocks: inner defers run at inner exit, outer
   defers at outer exit, each exactly once, LIFO per scope. *)
Example nested_cleanup_order :
  match exec 30 init_state
    [SBlock [SDefer 1;
             SBlock [SDefer 2; SDefer 3];
             SDefer 4]] with
  | SDone s => st_cleanup s = [3; 2; 4; 1]%nat /\
               NoDup (st_cleanup s)
  | _ => False
  end.
Proof.
  vm_compute. split; [reflexivity|].
  repeat constructor; simpl; intuition congruence.
Qed.

(* Nested panic: neither inner nor outer defers run. *)
Example nested_panic_no_cleanup :
  match exec 30 init_state
    [SBlock [SDefer 1; SBlock [SDefer 2; SPanic]]] with
  | SPanicOut PExplicit s => st_cleanup s = []
  | _ => False
  end.
Proof. vm_compute. reflexivity. Qed.

(* Drop records cleanup once; a second drop traps. *)
Example drop_cleanup_once :
  match exec 20 init_state [SLet 0 (ELit 7); SDrop 0] with
  | SDone s => st_cleanup s = [0]%nat
  | _ => False
  end.
Proof. vm_compute. reflexivity. Qed.

(* ---------- Send/Sync derivation (S6.12) ---------- *)
(* Modelled types.  Records/closure environments are
   binary trees (MRecord a b, MUnit) encoding field lists.
   unsafe impl Send/Sync has NO constructor here: it is
   excluded from the derivation and remains trusted
   (TRUSTED_BASE.md), as does correspondence between this
   derivation and the frontend's. *)

Inductive closure_kind : Type := KFn | KFnMut | KFnOnce.

Inductive mty : Type :=
  | MScalar | MBool | MFloat          (* Send + Sync *)
  | MUnit
  | MRecord (a b : mty)               (* derives from fields *)
  | MVector (a : mty) | MOption (a : mty)
  | MResult (a b : mty)
  | MString                           (* owned String derives *)
  | MLegacyString                     (* neither *)
  | MArc (a : mty)                    (* Send+Sync iff a Send+Sync *)
  | MMutex (a : mty)   (* Send/Sync iff a Send *)
  | MRwLock (a : mty)  (* Send iff a Send; Sync iff a
                          Send+Sync: R3 differential found
                          the frontend rejects
                          RwLock<RefCell<T>> as Sync, the
                          earlier lumped Mutex rule was a
                          model bug, fixed here *)
  | MAtomic                           (* Send + Sync *)
  | MRc (a : mty) | MLocal (a : mty) | MRawPtr (a : mty)
      (* neither, regardless of payload *)
  | MCell (a : mty) | MRefCell (a : mty)
      (* Send iff a Send; never Sync *)
  | MBorrow (a : mty)                 (* never Send; Sync iff a Sync *)
  | MBorrowMut (a : mty)              (* neither *)
  | MClosure (k : closure_kind) (env : mty)
      (* Send iff env Send; Sync iff KFn and env Sync *)
  | MParam (send_bound sync_bound : bool).
      (* marker only under the corresponding bound *)

Fixpoint sendb (t : mty) : bool :=
  match t with
  | MScalar | MBool | MFloat | MUnit | MString | MAtomic => true
  | MLegacyString => false
  | MRecord a b => sendb a && sendb b
  | MVector a | MOption a => sendb a
  | MResult a b => sendb a && sendb b
  | MArc a => sendb a && syncb a
  | MMutex a | MRwLock a => sendb a
  | MRc _ | MLocal _ | MRawPtr _ => false
  | MCell a | MRefCell a => sendb a
  | MBorrow _ | MBorrowMut _ => false
  | MClosure _ env => sendb env
  | MParam b _ => b
  end
with syncb (t : mty) : bool :=
  match t with
  | MScalar | MBool | MFloat | MUnit | MString | MAtomic => true
  | MLegacyString => false
  | MRecord a b => syncb a && syncb b
  | MVector a | MOption a => syncb a
  | MResult a b => syncb a && syncb b
  | MArc a => sendb a && syncb a
  | MMutex a => sendb a
  | MRwLock a => sendb a && syncb a
  | MRc _ | MLocal _ | MRawPtr _ => false
  | MCell _ | MRefCell _ => false
  | MBorrow a => syncb a
  | MBorrowMut _ => false
  | MClosure KFn env => syncb env
  | MClosure _ _ => false
  | MParam _ b => b
  end.

(* Derivation judgments mirroring S6.12 auto-derivation. *)
Inductive derives_send : mty -> Prop :=
  | DSScalar : derives_send MScalar
  | DSBool : derives_send MBool
  | DSFloat : derives_send MFloat
  | DSUnit : derives_send MUnit
  | DSString : derives_send MString
  | DSAtomic : derives_send MAtomic
  | DSRecord : forall a b, derives_send a -> derives_send b ->
      derives_send (MRecord a b)
  | DSVector : forall a, derives_send a -> derives_send (MVector a)
  | DSOption : forall a, derives_send a -> derives_send (MOption a)
  | DSResult : forall a b, derives_send a -> derives_send b ->
      derives_send (MResult a b)
  | DSArc : forall a, derives_send a -> derives_sync a ->
      derives_send (MArc a)
  | DSMutex : forall a, derives_send a -> derives_send (MMutex a)
  | DSRwLock : forall a, derives_send a -> derives_send (MRwLock a)
  | DSCell : forall a, derives_send a -> derives_send (MCell a)
  | DSRefCell : forall a, derives_send a ->
      derives_send (MRefCell a)
  | DSClosure : forall k env, derives_send env ->
      derives_send (MClosure k env)
  | DSParam : forall b, derives_send (MParam true b)
with derives_sync : mty -> Prop :=
  | DYSScalar : derives_sync MScalar
  | DYSBool : derives_sync MBool
  | DYSFloat : derives_sync MFloat
  | DYSUnit : derives_sync MUnit
  | DYSString : derives_sync MString
  | DYSAtomic : derives_sync MAtomic
  | DYSRecord : forall a b, derives_sync a -> derives_sync b ->
      derives_sync (MRecord a b)
  | DYSVector : forall a, derives_sync a -> derives_sync (MVector a)
  | DYSOption : forall a, derives_sync a -> derives_sync (MOption a)
  | DYSResult : forall a b, derives_sync a -> derives_sync b ->
      derives_sync (MResult a b)
  | DYSArc : forall a, derives_send a -> derives_sync a ->
      derives_sync (MArc a)
  | DYSMutex : forall a, derives_send a -> derives_sync (MMutex a)
  | DYSRwLock : forall a, derives_send a -> derives_sync a ->
      derives_sync (MRwLock a)
  | DYSBorrow : forall a, derives_sync a ->
      derives_sync (MBorrow a)
  | DYSClosure : forall env, derives_sync env ->
      derives_sync (MClosure KFn env)
  | DYSParam : forall b, derives_sync (MParam b true).

Scheme derives_send_mut := Induction for derives_send Sort Prop
  with derives_sync_mut := Induction for derives_sync Sort Prop.

(* Soundness: every derivation is accepted by the checker. *)
Theorem derives_send_sound : forall t,
  derives_send t -> sendb t = true.
Proof.
  intros t H.
  induction H using derives_send_mut
    with (P0 := fun t (_ : derives_sync t) => syncb t = true);
    simpl; try reflexivity;
    rewrite ?IHderives_send, ?IHderives_send0,
            ?IHderives_send1, ?IHderives_send2,
            ?IHderives_sync, ?IHderives_sync0,
            ?IHderives_sync1, ?IHderives_sync2; reflexivity.
Qed.

Theorem derives_sync_sound : forall t,
  derives_sync t -> syncb t = true.
Proof.
  intros t H.
  induction H using derives_sync_mut
    with (P := fun t (_ : derives_send t) => sendb t = true);
    simpl; try reflexivity;
    rewrite ?IHderives_send, ?IHderives_send0,
            ?IHderives_send1, ?IHderives_send2,
            ?IHderives_sync, ?IHderives_sync0,
            ?IHderives_sync1, ?IHderives_sync2; reflexivity.
Qed.

(* Completeness: checker acceptance yields a derivation.
   Together: derivation and checker agree exactly on the
   modelled types; no modelled type is Send/Sync by
   accident or by an unlisted rule. *)
Theorem send_sync_complete : forall t,
  (sendb t = true -> derives_send t) /\
  (syncb t = true -> derives_sync t).
Proof.
  induction t; simpl; split; intros H;
    try solve [constructor | discriminate].
  - apply DSRecord; [apply IHt1 | apply IHt2];
      apply andb_true_iff in H; tauto.
  - apply DYSRecord; [apply IHt1 | apply IHt2];
      apply andb_true_iff in H; tauto.
  - apply DSVector. apply IHt. exact H.
  - apply DYSVector. apply IHt. exact H.
  - apply DSOption. apply IHt. exact H.
  - apply DYSOption. apply IHt. exact H.
  - apply DSResult; [apply IHt1 | apply IHt2];
      apply andb_true_iff in H; tauto.
  - apply DYSResult; [apply IHt1 | apply IHt2];
      apply andb_true_iff in H; tauto.
  - apply DSArc; apply IHt;
      apply andb_true_iff in H; tauto.
  - apply DYSArc; apply IHt;
      apply andb_true_iff in H; tauto.
  - apply DSMutex. apply IHt. exact H.
  - apply DYSMutex. apply IHt. exact H.
  - apply DSRwLock. apply IHt. exact H.
  - apply DYSRwLock; apply IHt;
      apply andb_true_iff in H; tauto.
  - apply DSCell. apply IHt. exact H.
  - apply DSRefCell. apply IHt. exact H.
  - apply DYSBorrow. apply IHt. exact H.
  - destruct k; simpl in H.
    + apply DSClosure. apply IHt. exact H.
    + apply DSClosure. apply IHt. exact H.
    + apply DSClosure. apply IHt. exact H.
  - destruct k; simpl in H; try discriminate.
    apply DYSClosure. apply IHt. exact H.
  - destruct send_bound; [apply DSParam | discriminate].
  - destruct sync_bound; [apply DYSParam | discriminate].
Qed.

Theorem sendb_complete : forall t,
  sendb t = true -> derives_send t.
Proof. intros t. apply (send_sync_complete t). Qed.

Theorem syncb_complete : forall t,
  syncb t = true -> derives_sync t.
Proof. intros t. apply (send_sync_complete t). Qed.

(* Negative controls: the classic non-Send/non-Sync shapes
   have no derivation (checker rejects, completeness
   contrapositive), even nested inside records/vectors. *)
Example rc_not_send : ~ derives_send (MRc MScalar).
Proof.
  intro H. apply derives_send_sound in H. discriminate.
Qed.

Example rc_record_not_send :
  ~ derives_send (MRecord MScalar (MVector (MRc MBool))).
Proof.
  intro H. apply derives_send_sound in H. discriminate.
Qed.

Example cell_not_sync : ~ derives_sync (MCell MScalar).
Proof.
  intro H. apply derives_sync_sound in H. discriminate.
Qed.

Example borrow_not_send : ~ derives_send (MBorrow MScalar).
Proof.
  intro H. apply derives_send_sound in H. discriminate.
Qed.

Example borrow_sync_of_sync : derives_sync (MBorrow MScalar).
Proof. constructor. constructor. Qed.

Example borrow_mut_neither :
  ~ derives_send (MBorrowMut MScalar) /\
  ~ derives_sync (MBorrowMut MScalar).
Proof.
  split; intro H.
  - apply derives_send_sound in H. discriminate.
  - apply derives_sync_sound in H. discriminate.
Qed.

Example fnmut_closure_not_sync :
  ~ derives_sync (MClosure KFnMut MScalar).
Proof.
  intro H. apply derives_sync_sound in H. discriminate.
Qed.

Example fn_closure_sync_of_sync :
  derives_sync (MClosure KFn (MRecord MScalar MString)).
Proof.
  apply DYSClosure. apply DYSRecord; constructor.
Qed.

Example legacy_string_neither :
  ~ derives_send MLegacyString /\ ~ derives_sync MLegacyString.
Proof.
  split; intro H.
  - apply derives_send_sound in H. discriminate.
  - apply derives_sync_sound in H. discriminate.
Qed.

Example rawptr_neither :
  ~ derives_send (MRawPtr MScalar) /\
  ~ derives_sync (MRawPtr MScalar).
Proof.
  split; intro H.
  - apply derives_send_sound in H. discriminate.
  - apply derives_sync_sound in H. discriminate.
Qed.

Example param_needs_bound :
  ~ derives_send (MParam false true) /\
  derives_send (MParam true false) /\
  ~ derives_sync (MParam true false).
Proof.
  repeat split.
  - intro H. apply derives_send_sound in H. discriminate.
  - apply DSParam.
  - intro H. apply derives_sync_sound in H. discriminate.
Qed.

Example arc_mutex_sync :
  derives_sync (MArc (MRecord MScalar MString)) /\
  derives_sync (MMutex (MVector MScalar)) /\
  ~ derives_sync (MArc (MCell MScalar)).
Proof.
  repeat split.
  - apply DYSArc; [apply DSRecord | apply DYSRecord];
      constructor.
  - apply DYSMutex. apply DSVector. constructor.
  - intro H. apply derives_sync_sound in H. discriminate.
Qed.

(* ---------- Subset expansion: functions, closures,
   strings, collections (abstract) ---------- *)
(* A second, expression-only core: named recursive
   functions via fuel (S6.6), closures capturing their
   environment (S6.10 abstractly: copy captures only;
   borrow/move captures and FnMut/FnOnce state are
   deferred, labelled in THEOREMS.md), strings as byte
   lists with concat/len/eq (S6.4 abstractly; ordering
   and interpolation deferred), vectors of int with
   bounds-checked index/push/len (S6.3/S6.7 abstractly;
   move-only elements deferred). *)

Inductive fty : Type :=
  | FTInt | FTBool | FTStr | FTVec | FTFun (a b : fty).

Inductive fexpr : Type :=
  | FLit (n : Z) | FBool (b : bool) | FVar (x : nat)
  | FAdd (a b : fexpr) | FSub (a b : fexpr)
  | FMul (a b : fexpr) | FLt (a b : fexpr)
  | FIf (c t f : fexpr)
  | FLet (x : nat) (e body : fexpr)
  | FLam (x : nat) (body : fexpr)
  | FApp (f arg : fexpr)
  | FCall (name : nat) (arg : fexpr)
  | FStrLit (bs : list nat)
  | FConcat (a b : fexpr) | FLen (a : fexpr)
  | FStrEq (a b : fexpr)
  | FVecLit (xs : list Z)
  | FVecIndex (v i : fexpr) | FVecPush (v e : fexpr)
  | FVecLen (v : fexpr).

Inductive fval : Type :=
  | FVInt (n : Z) | FVBool (b : bool)
  | FVStr (bs : list nat) | FVVec (xs : list Z)
  | FVClos (x : nat) (body : fexpr) (env : list (nat * fval)).

Inductive foutcome : Type :=
  | FDone (v : fval) | FPanic (r : panic_reason) | FOutOfFuel.

Fixpoint flookup {A : Type} (l : list (nat * A)) (x : nat)
  : option A :=
  match l with
  | [] => None
  | (y, a) :: rest =>
      if Nat.eq_dec x y then Some a else flookup rest x
  end.

Definition fsig := list (nat * (fty * fty)).
Definition fctx := list (nat * fty).
Definition fenv := list (nat * fval).
Definition fdefs := list (nat * (nat * fexpr)).

Inductive f_has_type (sig : fsig) (c : fctx)
  : fexpr -> fty -> Prop :=
  | FHTLit : forall n, in_i32 n -> f_has_type sig c (FLit n) FTInt
  | FHTBool : forall b, f_has_type sig c (FBool b) FTBool
  | FHTVar : forall x t, flookup c x = Some t ->
      f_has_type sig c (FVar x) t
  | FHTAdd : forall a b, f_has_type sig c a FTInt ->
      f_has_type sig c b FTInt -> f_has_type sig c (FAdd a b) FTInt
  | FHTSub : forall a b, f_has_type sig c a FTInt ->
      f_has_type sig c b FTInt -> f_has_type sig c (FSub a b) FTInt
  | FHTMul : forall a b, f_has_type sig c a FTInt ->
      f_has_type sig c b FTInt -> f_has_type sig c (FMul a b) FTInt
  | FHTLt : forall a b, f_has_type sig c a FTInt ->
      f_has_type sig c b FTInt -> f_has_type sig c (FLt a b) FTBool
  | FHTIf : forall e t f ty, f_has_type sig c e FTBool ->
      f_has_type sig c t ty -> f_has_type sig c f ty ->
      f_has_type sig c (FIf e t f) ty
  | FHTLet : forall x e body t ty, f_has_type sig c e t ->
      f_has_type sig ((x, t) :: c) body ty ->
      f_has_type sig c (FLet x e body) ty
  | FHTLam : forall x body a b,
      f_has_type sig ((x, a) :: c) body b ->
      f_has_type sig c (FLam x body) (FTFun a b)
  | FHTApp : forall f arg a b,
      f_has_type sig c f (FTFun a b) ->
      f_has_type sig c arg a ->
      f_has_type sig c (FApp f arg) b
  | FHTCall : forall name arg a b,
      flookup sig name = Some (a, b) ->
      f_has_type sig c arg a ->
      f_has_type sig c (FCall name arg) b
  | FHTStrLit : forall bs, f_has_type sig c (FStrLit bs) FTStr
  | FHTConcat : forall a b, f_has_type sig c a FTStr ->
      f_has_type sig c b FTStr ->
      f_has_type sig c (FConcat a b) FTStr
  | FHTLen : forall a, f_has_type sig c a FTStr ->
      f_has_type sig c (FLen a) FTInt
  | FHTStrEq : forall a b, f_has_type sig c a FTStr ->
      f_has_type sig c b FTStr ->
      f_has_type sig c (FStrEq a b) FTBool
  | FHTVecLit : forall xs, f_has_type sig c (FVecLit xs) FTVec
  | FHTVecIndex : forall v i, f_has_type sig c v FTVec ->
      f_has_type sig c i FTInt ->
      f_has_type sig c (FVecIndex v i) FTInt
  | FHTVecPush : forall v e, f_has_type sig c v FTVec ->
      f_has_type sig c e FTInt ->
      f_has_type sig c (FVecPush v e) FTVec
  | FHTVecLen : forall v, f_has_type sig c v FTVec ->
      f_has_type sig c (FVecLen v) FTInt.

Inductive val_wt (sig : fsig) : fval -> fty -> Prop :=
  | VWInt : forall n, val_wt sig (FVInt n) FTInt
  | VWBool : forall b, val_wt sig (FVBool b) FTBool
  | VWStr : forall bs, val_wt sig (FVStr bs) FTStr
  | VWVec : forall xs, val_wt sig (FVVec xs) FTVec
  | VWClos : forall x body env c a b,
      (forall y t, flookup c y = Some t ->
         exists v, flookup env y = Some v /\ val_wt sig v t) ->
      f_has_type sig ((x, a) :: c) body b ->
      val_wt sig (FVClos x body env) (FTFun a b).

Definition env_wt (sig : fsig) (c : fctx) (env : fenv) : Prop :=
  forall y t, flookup c y = Some t ->
    exists v, flookup env y = Some v /\ val_wt sig v t.

Lemma env_wt_cons : forall sig c env x t v,
  val_wt sig v t -> env_wt sig c env ->
  env_wt sig ((x, t) :: c) ((x, v) :: env).
Proof.
  intros sig c env x t v Hv Henv y t' Hy.
  simpl in Hy. destruct (Nat.eq_dec y x) as [->|Hne].
  - injection Hy as Ht. subst t'. exists v. simpl.
    destruct (Nat.eq_dec x x); [split; [reflexivity | exact Hv] | congruence].
  - destruct (Henv y t' Hy) as [v0 [Hlook Hwt]].
    exists v0. simpl. destruct (Nat.eq_dec y x);
      [congruence | split; assumption].
Qed.

Definition defs_wt (sig : fsig) (defs : fdefs) : Prop :=
  forall name a b, flookup sig name = Some (a, b) ->
    exists x body, flookup defs name = Some (x, body) /\
                   f_has_type sig [(x, a)] body b.

Definition lift_int (o : outcome) : foutcome :=
  match o with
  | Done (VInt n) => FDone (FVInt n)
  | Panic r => FPanic r
  | Done _ => FPanic PTypeError
  end.

Fixpoint eval_f (fuel : nat) (defs : fdefs) (env : fenv)
  (e : fexpr) : foutcome :=
  match fuel with
  | O => FOutOfFuel
  | S fuel' =>
    match e with
    | FLit n => if in_i32b n then FDone (FVInt n)
                else FPanic POverflow
    | FBool b => FDone (FVBool b)
    | FVar x => match flookup env x with
                | Some v => FDone v
                | None => FPanic PTypeError end
    | FAdd a b => match eval_f fuel' defs env a,
                        eval_f fuel' defs env b with
                  | FDone (FVInt x), FDone (FVInt y) =>
                      lift_int (checked_add x y)
                  | FPanic r, _ => FPanic r
                  | _, FPanic r => FPanic r
                  | FOutOfFuel, _ => FOutOfFuel
                  | _, FOutOfFuel => FOutOfFuel
                  | _, _ => FPanic PTypeError end
    | FSub a b => match eval_f fuel' defs env a,
                        eval_f fuel' defs env b with
                  | FDone (FVInt x), FDone (FVInt y) =>
                      lift_int (checked_sub x y)
                  | FPanic r, _ => FPanic r
                  | _, FPanic r => FPanic r
                  | FOutOfFuel, _ => FOutOfFuel
                  | _, FOutOfFuel => FOutOfFuel
                  | _, _ => FPanic PTypeError end
    | FMul a b => match eval_f fuel' defs env a,
                        eval_f fuel' defs env b with
                  | FDone (FVInt x), FDone (FVInt y) =>
                      lift_int (checked_mul x y)
                  | FPanic r, _ => FPanic r
                  | _, FPanic r => FPanic r
                  | FOutOfFuel, _ => FOutOfFuel
                  | _, FOutOfFuel => FOutOfFuel
                  | _, _ => FPanic PTypeError end
    | FLt a b => match eval_f fuel' defs env a,
                       eval_f fuel' defs env b with
                 | FDone (FVInt x), FDone (FVInt y) =>
                     FDone (FVBool (x <? y))
                 | FPanic r, _ => FPanic r
                 | _, FPanic r => FPanic r
                 | FOutOfFuel, _ => FOutOfFuel
                 | _, FOutOfFuel => FOutOfFuel
                 | _, _ => FPanic PTypeError end
    | FIf c t f => match eval_f fuel' defs env c with
                   | FDone (FVBool true) =>
                       eval_f fuel' defs env t
                   | FDone (FVBool false) =>
                       eval_f fuel' defs env f
                   | FPanic r => FPanic r
                   | FOutOfFuel => FOutOfFuel
                   | _ => FPanic PTypeError end
    | FLet x e body => match eval_f fuel' defs env e with
                       | FDone v => eval_f fuel' defs
                                      ((x, v) :: env) body
                       | FPanic r => FPanic r
                       | FOutOfFuel => FOutOfFuel end
    | FLam x body => FDone (FVClos x body env)
    | FApp f arg => match eval_f fuel' defs env f,
                          eval_f fuel' defs env arg with
                    | FDone (FVClos x body cenv), FDone v =>
                        eval_f fuel' defs ((x, v) :: cenv) body
                    | FPanic r, _ => FPanic r
                    | _, FPanic r => FPanic r
                    | FOutOfFuel, _ => FOutOfFuel
                    | _, FOutOfFuel => FOutOfFuel
                    | _, _ => FPanic PTypeError end
    | FCall name arg =>
        match eval_f fuel' defs env arg with
        | FDone v => match flookup defs name with
                     | Some (x, body) =>
                         eval_f fuel' defs [(x, v)] body
                     | None => FPanic PTypeError end
        | FPanic r => FPanic r
        | FOutOfFuel => FOutOfFuel end
    | FStrLit bs => FDone (FVStr bs)
    | FConcat a b => match eval_f fuel' defs env a,
                           eval_f fuel' defs env b with
                     | FDone (FVStr x), FDone (FVStr y) =>
                         FDone (FVStr (x ++ y))
                     | FPanic r, _ => FPanic r
                     | _, FPanic r => FPanic r
                     | FOutOfFuel, _ => FOutOfFuel
                     | _, FOutOfFuel => FOutOfFuel
                     | _, _ => FPanic PTypeError end
    | FLen a => match eval_f fuel' defs env a with
                | FDone (FVStr bs) =>
                    FDone (FVInt (Z.of_nat (length bs)))
                | FPanic r => FPanic r
                | FOutOfFuel => FOutOfFuel
                | _ => FPanic PTypeError end
    | FStrEq a b => match eval_f fuel' defs env a,
                          eval_f fuel' defs env b with
                    | FDone (FVStr x), FDone (FVStr y) =>
                        FDone (FVBool (if list_eq_dec
                          Nat.eq_dec x y then true
                          else false))
                    | FPanic r, _ => FPanic r
                    | _, FPanic r => FPanic r
                    | FOutOfFuel, _ => FOutOfFuel
                    | _, FOutOfFuel => FOutOfFuel
                    | _, _ => FPanic PTypeError end
    | FVecLit xs => FDone (FVVec xs)
    | FVecIndex v i => match eval_f fuel' defs env v,
                             eval_f fuel' defs env i with
                       | FDone (FVVec xs), FDone (FVInt n) =>
                           lift_int (checked_index xs n)
                       | FPanic r, _ => FPanic r
                       | _, FPanic r => FPanic r
                       | FOutOfFuel, _ => FOutOfFuel
                       | _, FOutOfFuel => FOutOfFuel
                       | _, _ => FPanic PTypeError end
    | FVecPush v e => match eval_f fuel' defs env v,
                            eval_f fuel' defs env e with
                      | FDone (FVVec xs), FDone (FVInt n) =>
                          FDone (FVVec (xs ++ [n]))
                      | FPanic r, _ => FPanic r
                      | _, FPanic r => FPanic r
                      | FOutOfFuel, _ => FOutOfFuel
                      | _, FOutOfFuel => FOutOfFuel
                      | _, _ => FPanic PTypeError end
    | FVecLen v => match eval_f fuel' defs env v with
                   | FDone (FVVec xs) =>
                       FDone (FVInt (Z.of_nat (length xs)))
                   | FPanic r => FPanic r
                   | FOutOfFuel => FOutOfFuel
                   | _ => FPanic PTypeError end
    end
  end.

Lemma lift_checked_bin : forall f a b,
  (exists n, lift_int (checked_bin f a b) = FDone (FVInt n)) \/
  lift_int (checked_bin f a b) = FPanic POverflow.
Proof.
  intros f a b. unfold checked_bin, lift_int.
  destruct (in_i32b (f a b)).
  - left. eexists. reflexivity.
  - right. reflexivity.
Qed.

Lemma lift_checked_index : forall xs n,
  (exists m, lift_int (checked_index xs n) = FDone (FVInt m)) \/
  lift_int (checked_index xs n) = FPanic PIndexOutOfBounds.
Proof.
  intros xs n. unfold checked_index, lift_int.
  destruct ((0 <=? n) && (n <? Z.of_nat (length xs))).
  - left. eexists. reflexivity.
  - right. reflexivity.
Qed.

Ltac fbin_cases IH1 IH2 :=
  destruct IH1 as [[v1 [E1 Hv1]] | [[r1 [E1 Hr1]] | E1]];
  destruct IH2 as [[v2 [E2 Hv2]] | [[r2 [E2 Hr2]] | E2]];
  rewrite E1; rewrite ?E2;
  try destruct v1; try destruct v2; simpl;
  try solve [right; left; eexists; split;
               [reflexivity | assumption]
             | right; right; reflexivity
             | inversion Hv1 | inversion Hv2].

(* Progress + preservation for the expanded subset:
   well-typed function/closure/string/vector expressions
   evaluate to a well-typed value, panic only with a
   non-type-error reason (checked traps), or run out of
   fuel (recursion).  Never stuck, never wrong-typed. *)
Theorem eval_f_typed : forall fuel defs sig env c e t,
  defs_wt sig defs -> env_wt sig c env ->
  f_has_type sig c e t ->
  (exists v, eval_f fuel defs env e = FDone v /\
             val_wt sig v t) \/
  (exists r, eval_f fuel defs env e = FPanic r /\
             r <> PTypeError) \/
  eval_f fuel defs env e = FOutOfFuel.
Proof.
  induction fuel as [|fuel IH];
    intros defs sig env c e t Hdefs Henv Hty.
  - right. right. reflexivity.
  - inversion Hty; subst; simpl.
    + left. exists (FVInt n). split; [|constructor].
      apply in_i32b_true in H. rewrite H. reflexivity.
    + left. exists (FVBool b). split; [reflexivity | constructor].
    + destruct (Henv x t H) as [v [Hlook Hv]].
      rewrite Hlook. left. exists v. split; [reflexivity | exact Hv].
    + fbin_cases (IH defs sig env c a FTInt Hdefs Henv H)
                 (IH defs sig env c b FTInt Hdefs Henv H0).
      unfold checked_add. destruct (lift_checked_bin Z.add n n0)
        as [[m Em] | Em]; rewrite Em.
      * left. exists (FVInt m). split; [reflexivity|constructor].
      * right. left. exists POverflow.
        split; [reflexivity | congruence].
    + fbin_cases (IH defs sig env c a FTInt Hdefs Henv H)
                 (IH defs sig env c b FTInt Hdefs Henv H0).
      unfold checked_sub. destruct (lift_checked_bin Z.sub n n0)
        as [[m Em] | Em]; rewrite Em.
      * left. exists (FVInt m). split; [reflexivity|constructor].
      * right. left. exists POverflow.
        split; [reflexivity | congruence].
    + fbin_cases (IH defs sig env c a FTInt Hdefs Henv H)
                 (IH defs sig env c b FTInt Hdefs Henv H0).
      unfold checked_mul. destruct (lift_checked_bin Z.mul n n0)
        as [[m Em] | Em]; rewrite Em.
      * left. exists (FVInt m). split; [reflexivity|constructor].
      * right. left. exists POverflow.
        split; [reflexivity | congruence].
    + fbin_cases (IH defs sig env c a FTInt Hdefs Henv H)
                 (IH defs sig env c b FTInt Hdefs Henv H0).
      left. exists (FVBool (n <? n0)).
      split; [reflexivity|constructor].
    + destruct (IH defs sig env c _ FTBool Hdefs Henv H)
        as [[v [E Hv]] | [[r [E Hr]] | E]]; rewrite E.
      * destruct v; inversion Hv; subst. destruct b.
        -- apply (IH defs sig env c _ _ Hdefs Henv H0).
        -- apply (IH defs sig env c _ _ Hdefs Henv H1).
      * right. left. exists r. split; [reflexivity | exact Hr].
      * right. right. reflexivity.
    + destruct (IH defs sig env c _ _ Hdefs Henv H)
        as [[v [E Hv]] | [[r [E Hr]] | E]]; rewrite E.
      * eapply (IH defs sig ((x, v) :: env) _ _ _ Hdefs);
          [|exact H0].
        apply env_wt_cons; assumption.
      * right. left. exists r. split; [reflexivity | exact Hr].
      * right. right. reflexivity.
    + left. exists (FVClos x body env).
      split; [reflexivity|]. econstructor; eassumption.
    + destruct (IH defs sig env c _ (FTFun _ _) Hdefs Henv H)
        as [[v1 [E1 Hv1]] | [[r [E1 Hr]] | E1]]; rewrite E1.
      * destruct (IH defs sig env c _ _ Hdefs Henv H0)
          as [[v2 [E2 Hv2]] | [[r2 [E2 Hr2]] | E2]];
          rewrite E2; destruct v1; simpl;
          try solve [right; left; eexists; split;
                       [reflexivity | assumption]
                     | right; right; reflexivity
                     | inversion Hv1].
        inversion Hv1; subst; simpl.
        eapply (IH defs sig ((x, v2) :: env0) ((x, a) :: c0) _ _ Hdefs).
        -- apply env_wt_cons;
             [exact Hv2 | unfold env_wt; assumption].
        -- assumption.
      * destruct (IH defs sig env c _ _ Hdefs Henv H0)
          as [[v [E2 Hv2]] | [[r2 [E2 Hr2]] | E2]];
          rewrite ?E2; simpl; try destruct v; simpl;
          right; left; exists r; split; auto.
      * destruct (IH defs sig env c _ _ Hdefs Henv H0)
          as [[v [E2 Hv2]] | [[r2 [E2 Hr2]] | E2]];
          rewrite ?E2; simpl; try destruct v; simpl;
          try solve [right; right; reflexivity
                     | right; left; eexists; split; auto].
    + destruct (IH defs sig env c _ _ Hdefs Henv H0)
        as [[v [E Hv]] | [[r [E Hr]] | E]]; rewrite E.
      * destruct (Hdefs _ _ _ H)
          as [x [body [Hlook Hbody]]].
        rewrite Hlook.
        apply (IH defs sig [(x, v)] [(x, a)] body t Hdefs);
          [|exact Hbody].
        apply env_wt_cons; [exact Hv|].
        intros y t' Hy. discriminate.
      * right. left. exists r. split; [reflexivity | exact Hr].
      * right. right. reflexivity.
    + left. exists (FVStr bs). split; [reflexivity|constructor].
    + fbin_cases (IH defs sig env c a FTStr Hdefs Henv H)
                 (IH defs sig env c b FTStr Hdefs Henv H0).
      left. exists (FVStr (bs ++ bs0)).
      split; [reflexivity|constructor].
    + destruct (IH defs sig env c a FTStr Hdefs Henv H)
        as [[v [E Hv]] | [[r [E Hr]] | E]]; rewrite E.
      * destruct v; inversion Hv; subst; simpl.
        left. eexists. split; [reflexivity|constructor].
      * right. left. exists r. split; [reflexivity | exact Hr].
      * right. right. reflexivity.
    + fbin_cases (IH defs sig env c a FTStr Hdefs Henv H)
                 (IH defs sig env c b FTStr Hdefs Henv H0).
      left. eexists. split; [reflexivity|constructor].
    + left. exists (FVVec xs). split; [reflexivity|constructor].
    + fbin_cases (IH defs sig env c v FTVec Hdefs Henv H)
                 (IH defs sig env c i FTInt Hdefs Henv H0).
      destruct (lift_checked_index xs n)
        as [[m Em] | Em]; rewrite Em.
      * left. exists (FVInt m). split; [reflexivity|constructor].
      * right. left. exists PIndexOutOfBounds.
        split; [reflexivity | congruence].
    + fbin_cases (IH defs sig env c v FTVec Hdefs Henv H)
                 (IH defs sig env c _ FTInt Hdefs Henv H0).
      left. exists (FVVec (xs ++ [n])).
      split; [reflexivity|constructor].
    + destruct (IH defs sig env c v FTVec Hdefs Henv H)
        as [[v0 [E Hv]] | [[r [E Hr]] | E]]; rewrite E.
      * destruct v0; inversion Hv; subst; simpl.
        left. eexists. split; [reflexivity|constructor].
      * right. left. exists r. split; [reflexivity | exact Hr].
      * right. right. reflexivity.
Qed.

(* Executed examples + negative controls for the expansion. *)
Definition fact_defs : fdefs :=
  [(0%nat, (0%nat,
    FIf (FLt (FVar 0) (FLit 2)) (FLit 1)
        (FMul (FVar 0)
              (FCall 0 (FSub (FVar 0) (FLit 1))))))].

Example factorial_120 :
  eval_f 100 fact_defs [] (FCall 0 (FLit 5)) =
  FDone (FVInt 120).
Proof. vm_compute. reflexivity. Qed.

Example closure_capture_42 :
  eval_f 20 [] []
    (FLet 0 (FLit 40)
      (FApp (FLam 1 (FAdd (FVar 1) (FVar 0))) (FLit 2))) =
  FDone (FVInt 42).
Proof. vm_compute. reflexivity. Qed.

Example string_concat_len :
  eval_f 20 [] []
    (FLen (FConcat (FStrLit [97; 98]%nat)
                   (FStrLit [99; 100; 101]%nat))) =
  FDone (FVInt 5) /\
  eval_f 20 [] []
    (FStrEq (FConcat (FStrLit [97]%nat) (FStrLit [98]%nat))
            (FStrLit [97; 98]%nat)) = FDone (FVBool true).
Proof. split; vm_compute; reflexivity. Qed.

Example vec_push_index_len :
  eval_f 20 [] []
    (FVecIndex (FVecPush (FVecLit [10; 20]) (FLit 30))
               (FLit 2)) = FDone (FVInt 30) /\
  eval_f 20 [] []
    (FVecLen (FVecPush (FVecLit [10; 20]) (FLit 30))) =
  FDone (FVInt 3).
Proof. split; vm_compute; reflexivity. Qed.

Example vec_index_oob_panics :
  eval_f 20 [] []
    (FVecIndex (FVecLit [10; 20]) (FLit 2)) =
  FPanic PIndexOutOfBounds.
Proof. vm_compute. reflexivity. Qed.

Example app_int_not_typed :
  ~ f_has_type [] [] (FApp (FLit 1) (FLit 2)) FTInt.
Proof. intro H. inversion H; subst.
  match goal with H : f_has_type _ _ (FLit _) _ |- _ =>
    inversion H; congruence end. Qed.

Example concat_int_not_typed :
  ~ f_has_type [] [] (FConcat (FLit 1) (FStrLit [])) FTStr.
Proof. intro H. inversion H; subst.
  match goal with H : f_has_type _ _ (FLit _) _ |- _ =>
    inversion H; congruence end. Qed.

Example vec_index_bool_not_typed :
  ~ f_has_type [] []
      (FVecIndex (FVecLit [1]) (FBool true)) FTInt.
Proof. intro H. inversion H; subst.
  match goal with H : f_has_type _ _ (FBool _) _ |- _ =>
    inversion H; congruence end. Qed.

Example call_unknown_not_typed :
  ~ f_has_type [] [] (FCall 9 (FLit 1)) FTInt.
Proof. intro H. inversion H; subst. discriminate. Qed.

Example closure_typed :
  f_has_type [] []
    (FLet 0 (FLit 40)
      (FApp (FLam 1 (FAdd (FVar 1) (FVar 0))) (FLit 2)))
    FTInt.
Proof.
  eapply FHTLet.
  - apply FHTLit. unfold in_i32, i32_min, i32_max. lia.
  - eapply FHTApp.
    + apply FHTLam. apply FHTAdd; apply FHTVar; reflexivity.
    + apply FHTLit. unfold in_i32, i32_min, i32_max. lia.
Qed.

(* ---------- Assumption audit (headline theorems) ---------- *)
Print Assumptions eval_o_typed.
Print Assumptions exec_sound.
Print Assumptions exec_no_type_error.
Print Assumptions not_typed_of_excluded_panic.
Print Assumptions block_exit_cleanup.
Print Assumptions block_panic_no_cleanup.
Print Assumptions cleanup_count_occ.
Print Assumptions derives_send_sound.
Print Assumptions derives_sync_sound.
Print Assumptions send_sync_complete.
Print Assumptions eval_f_typed.
