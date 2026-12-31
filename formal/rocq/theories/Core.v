(* R1 mechanized core semantics for Nox (CORE_SUBSET.md);
   R2 soundness in theories/Soundness.v.  Must-use pending
   state is a list of obligation ids (R2: multiple
   obligations, each discharged by SCheck).
   Checked with Coq 8.18.0 (Ubuntu noble, extracted locally).
   No Admitted, no axioms: headline theorems end with
   Print Assumptions showing "Closed under the global context".
   SPDX-License-Identifier: MIT *)

Require Import ZArith.
Require Import List.
Require Import Bool.
Require Import Arith.
Require Import Lia.
Import ListNotations.
Open Scope Z_scope.

(* ---------- Types, values, panic reasons (S0, S1, S6.24) ---------- *)

Inductive ty : Type :=
  | TInt
  | TBool
  | TResultInt.   (* Result<int,int> must-use obligation carrier *)

Inductive panic_reason : Type :=
  | POverflow
  | PDivByZero
  | PDivOverflow
  | PIndexOutOfBounds
  | PUseAfterMove
  | PMustUseUnchecked
  | PExplicit
  | PTypeError.   (* unreachable for well-typed core programs *)

Inductive val : Type :=
  | VInt (n : Z)
  | VBool (b : bool)
  | VOk (n : Z)
  | VErr (n : Z).

Definition val_ty (v : val) : ty :=
  match v with
  | VInt _ => TInt
  | VBool _ => TBool
  | VOk _ | VErr _ => TResultInt
  end.

(* Binding states mirror formal/ownership.smt2 (S6.5/S6.7). *)
Inductive binding_state : Type :=
  | Owned | Moved | Dropped | Borrowed | BorrowMut.

Definition readable (s : binding_state) : bool :=
  match s with Owned | Borrowed | BorrowMut => true
               | Moved | Dropped => false end.

(* ---------- i32 checked arithmetic (S3.1-S3.3) ---------- *)

Definition i32_min : Z := -2147483648.
Definition i32_max : Z := 2147483647.
Definition in_i32b (n : Z) : bool :=
  (i32_min <=? n) && (n <=? i32_max).
Definition in_i32 (n : Z) : Prop := i32_min <= n <= i32_max.

Lemma in_i32b_true : forall n, in_i32b n = true <-> in_i32 n.
Proof.
  intro n. unfold in_i32b, in_i32.
  rewrite andb_true_iff, !Z.leb_le. tauto.
Qed.

Inductive outcome : Type :=
  | Done (v : val)
  | Panic (r : panic_reason).

Definition checked_bin (f : Z -> Z -> Z) (a b : Z) : outcome :=
  let s := f a b in
  if in_i32b s then Done (VInt s) else Panic POverflow.

Definition checked_add := checked_bin Z.add.
Definition checked_sub := checked_bin Z.sub.
Definition checked_mul := checked_bin Z.mul.
Definition checked_neg (a : Z) : outcome :=
  if in_i32b (-a) then Done (VInt (-a)) else Panic POverflow.

(* Truncating division/remainder: Z.quot / Z.rem (S3.3). *)
Definition checked_div (a b : Z) : outcome :=
  if Z.eq_dec b 0 then Panic PDivByZero
  else if in_i32b (Z.quot a b) then Done (VInt (Z.quot a b))
  else Panic PDivOverflow.

(* S3.3: INT_MIN % -1 also traps (division overflow), exactly
   like INT_MIN / -1: the quotient is out of i32 range even
   though the mathematical remainder would be 0. *)
Definition checked_rem (a b : Z) : outcome :=
  if Z.eq_dec b 0 then Panic PDivByZero
  else if in_i32b (Z.quot a b) then Done (VInt (Z.rem a b))
  else Panic PDivOverflow.

(* Generic correctness: in-range gives the mathematical result,
   out-of-range traps.  This is the anti-wrapping statement. *)
Theorem checked_bin_correct : forall f a b,
  (in_i32 (f a b) -> checked_bin f a b = Done (VInt (f a b))) /\
  (~ in_i32 (f a b) -> checked_bin f a b = Panic POverflow).
Proof.
  intros f a b. unfold checked_bin. split; intro H.
  - apply in_i32b_true in H. rewrite H. reflexivity.
  - destruct (in_i32b (f a b)) eqn:E; [|reflexivity].
    apply in_i32b_true in E. contradiction.
Qed.

Theorem checked_add_correct : forall a b,
  (in_i32 (a + b) -> checked_add a b = Done (VInt (a + b))) /\
  (~ in_i32 (a + b) -> checked_add a b = Panic POverflow).
Proof. intros. apply checked_bin_correct. Qed.

Theorem checked_sub_correct : forall a b,
  (in_i32 (a - b) -> checked_sub a b = Done (VInt (a - b))) /\
  (~ in_i32 (a - b) -> checked_sub a b = Panic POverflow).
Proof. intros. apply checked_bin_correct. Qed.

Theorem checked_mul_correct : forall a b,
  (in_i32 (a * b) -> checked_mul a b = Done (VInt (a * b))) /\
  (~ in_i32 (a * b) -> checked_mul a b = Panic POverflow).
Proof. intros. apply checked_bin_correct. Qed.

Theorem checked_neg_correct : forall a,
  (in_i32 (-a) -> checked_neg a = Done (VInt (-a))) /\
  (~ in_i32 (-a) -> checked_neg a = Panic POverflow).
Proof.
  intro a. unfold checked_neg. split; intro H.
  - apply in_i32b_true in H. rewrite H. reflexivity.
  - destruct (in_i32b (-a)) eqn:E; [|reflexivity].
    apply in_i32b_true in E. contradiction.
Qed.

Theorem checked_div_zero : forall a, checked_div a 0 = Panic PDivByZero.
Proof. intro a. unfold checked_div. destruct (Z.eq_dec 0 0); congruence. Qed.

Theorem checked_rem_zero : forall a, checked_rem a 0 = Panic PDivByZero.
Proof. intro a. unfold checked_rem. destruct (Z.eq_dec 0 0); congruence. Qed.

Theorem checked_div_correct : forall a b, b <> 0 ->
  (in_i32 (Z.quot a b) -> checked_div a b = Done (VInt (Z.quot a b))) /\
  (~ in_i32 (Z.quot a b) -> checked_div a b = Panic PDivOverflow).
Proof.
  intros a b Hb. unfold checked_div.
  destruct (Z.eq_dec b 0); [congruence|]. split; intro H.
  - apply in_i32b_true in H. rewrite H. reflexivity.
  - destruct (in_i32b (Z.quot a b)) eqn:E; [|reflexivity].
    apply in_i32b_true in E. contradiction.
Qed.

(* INT_MIN / -1 is the division-overflow trap (S3.3). *)
Theorem div_intmin_neg1 : checked_div i32_min (-1) = Panic PDivOverflow.
Proof. reflexivity. Qed.

Theorem rem_correct : forall a b, b <> 0 ->
  (in_i32 (Z.quot a b) -> checked_rem a b = Done (VInt (Z.rem a b))) /\
  (~ in_i32 (Z.quot a b) -> checked_rem a b = Panic PDivOverflow).
Proof.
  intros a b Hb. unfold checked_rem.
  destruct (Z.eq_dec b 0); [congruence|]. split; intro H.
  - apply in_i32b_true in H. rewrite H. reflexivity.
  - destruct (in_i32b (Z.quot a b)) eqn:E; [|reflexivity].
    apply in_i32b_true in E. contradiction.
Qed.

(* INT_MIN % -1 is the division-overflow trap (S3.3), not 0. *)
Theorem rem_intmin_neg1 : checked_rem i32_min (-1) = Panic PDivOverflow.
Proof. reflexivity. Qed.

(* Truncation identity connecting quot/rem to mathematical Z. *)
Theorem quot_rem_identity : forall a b, b <> 0 ->
  a = b * Z.quot a b + Z.rem a b.
Proof. intros a b Hb. apply Z.quot_rem. exact Hb. Qed.

(* ---------- Expressions, store, evaluation ---------- *)

Inductive expr : Type :=
  | ELit (n : Z)
  | EBool (b : bool)
  | EVar (x : nat)
  | EAdd (a b : expr) | ESub (a b : expr) | EMul (a b : expr)
  | EDiv (a b : expr) | ERem (a b : expr)
  | ENeg (a : expr)
  | ELt (a b : expr) | EEq (a b : expr)
  | EIndex (xs : list Z) (i : expr)   (* bounds-checked, S6.3 *)
  | EOk (a : expr) | EErr (a : expr).

(* Store: association list var -> (value, binding state). *)
Definition store := list (nat * val * binding_state).

Fixpoint lookup (s : store) (x : nat) : option (val * binding_state) :=
  match s with
  | [] => None
  | ((y, v), st) :: rest =>
      if Nat.eq_dec x y then Some (v, st) else lookup rest x
  end.

Fixpoint update (s : store) (x : nat) (v : val) (st : binding_state)
  : store :=
  match s with
  | [] => [(x, v, st)]
  | ((y, v0), st0) :: rest =>
      if Nat.eq_dec x y then (x, v, st) :: rest
      else (y, v0, st0) :: update rest x v st
  end.

Lemma lookup_update_same : forall s x v st,
  lookup (update s x v st) x = Some (v, st).
Proof.
  induction s as [|[[y v0] st0] rest IH]; intros x v st; simpl.
  - destruct (Nat.eq_dec x x); congruence.
  - destruct (Nat.eq_dec x y) as [->|Hne]; simpl.
    + destruct (Nat.eq_dec y y); congruence.
    + destruct (Nat.eq_dec x y); congruence.
Qed.

(* Bounds-checked indexing (S6.3): value iff 0 <= i < length. *)
Definition checked_index (xs : list Z) (i : Z) : outcome :=
  if (0 <=? i) && (i <? Z.of_nat (length xs))
  then Done (VInt (nth (Z.to_nat i) xs 0))
  else Panic PIndexOutOfBounds.

Theorem checked_index_in_range : forall xs i,
  0 <= i < Z.of_nat (length xs) ->
  checked_index xs i = Done (VInt (nth (Z.to_nat i) xs 0)).
Proof.
  intros xs i [H1 H2]. unfold checked_index.
  apply Z.leb_le in H1. apply Z.ltb_lt in H2.
  rewrite H1, H2. reflexivity.
Qed.

Theorem checked_index_out_of_range : forall xs i,
  ~ (0 <= i < Z.of_nat (length xs)) ->
  checked_index xs i = Panic PIndexOutOfBounds.
Proof.
  intros xs i H. unfold checked_index.
  destruct ((0 <=? i) && (i <? Z.of_nat (length xs))) eqn:E;
    [|reflexivity].
  apply andb_true_iff in E. destruct E as [E1 E2].
  apply Z.leb_le in E1. apply Z.ltb_lt in E2.
  exfalso. apply H. split; assumption.
Qed.

(* Elision precondition (bounds_elision.smt2 B1-B10): a proven
   0 <= i < len makes the check succeed, so eliding it is safe. *)
Theorem bounds_elision_safe : forall xs i,
  0 <= i -> i < Z.of_nat (length xs) ->
  exists n, checked_index xs i = Done (VInt n).
Proof.
  intros xs i H1 H2.
  rewrite checked_index_in_range by (split; assumption).
  eexists. reflexivity.
Qed.

Fixpoint eval (s : store) (e : expr) : outcome :=
  match e with
  | ELit n => if in_i32b n then Done (VInt n) else Panic POverflow
  | EBool b => Done (VBool b)
  | EVar x =>
      match lookup s x with
      | Some (v, st) => if readable st then Done v
                        else Panic PUseAfterMove
      | None => Panic PTypeError
      end
  | EAdd a b => match eval s a, eval s b with
                | Done (VInt x), Done (VInt y) => checked_add x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | ESub a b => match eval s a, eval s b with
                | Done (VInt x), Done (VInt y) => checked_sub x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | EMul a b => match eval s a, eval s b with
                | Done (VInt x), Done (VInt y) => checked_mul x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | EDiv a b => match eval s a, eval s b with
                | Done (VInt x), Done (VInt y) => checked_div x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | ERem a b => match eval s a, eval s b with
                | Done (VInt x), Done (VInt y) => checked_rem x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | ENeg a => match eval s a with
              | Done (VInt x) => checked_neg x
              | Panic r => Panic r
              | _ => Panic PTypeError end
  | ELt a b => match eval s a, eval s b with
               | Done (VInt x), Done (VInt y) => Done (VBool (x <? y))
               | Panic r, _ => Panic r
               | _, Panic r => Panic r
               | _, _ => Panic PTypeError end
  | EEq a b => match eval s a, eval s b with
               | Done (VInt x), Done (VInt y) => Done (VBool (x =? y))
               | Panic r, _ => Panic r
               | _, Panic r => Panic r
               | _, _ => Panic PTypeError end
  | EIndex xs i => match eval s i with
                   | Done (VInt n) => checked_index xs n
                   | Panic r => Panic r
                   | _ => Panic PTypeError end
  | EOk a => match eval s a with
             | Done (VInt x) => Done (VOk x)
             | Panic r => Panic r
             | _ => Panic PTypeError end
  | EErr a => match eval s a with
              | Done (VInt x) => Done (VErr x)
              | Panic r => Panic r
              | _ => Panic PTypeError end
  end.

(* Evaluation is a function, hence deterministic (S6.6). *)
Theorem eval_deterministic : forall s e o1 o2,
  eval s e = o1 -> eval s e = o2 -> o1 = o2.
Proof. intros s e o1 o2 H1 H2. rewrite <- H1, H2. reflexivity. Qed.

(* ---------- Typing judgment and store typing ---------- *)

Definition ctx := list (nat * ty).
Fixpoint ctx_lookup (c : ctx) (x : nat) : option ty :=
  match c with
  | [] => None
  | (y, t) :: rest => if Nat.eq_dec x y then Some t
                      else ctx_lookup rest x
  end.

Inductive has_type (c : ctx) : expr -> ty -> Prop :=
  | HTLit : forall n, in_i32 n -> has_type c (ELit n) TInt
  | HTBool : forall b, has_type c (EBool b) TBool
  | HTVar : forall x t, ctx_lookup c x = Some t ->
              has_type c (EVar x) t
  | HTAdd : forall a b, has_type c a TInt -> has_type c b TInt ->
              has_type c (EAdd a b) TInt
  | HTSub : forall a b, has_type c a TInt -> has_type c b TInt ->
              has_type c (ESub a b) TInt
  | HTMul : forall a b, has_type c a TInt -> has_type c b TInt ->
              has_type c (EMul a b) TInt
  | HTDiv : forall a b, has_type c a TInt -> has_type c b TInt ->
              has_type c (EDiv a b) TInt
  | HTRem : forall a b, has_type c a TInt -> has_type c b TInt ->
              has_type c (ERem a b) TInt
  | HTNeg : forall a, has_type c a TInt -> has_type c (ENeg a) TInt
  | HTLt : forall a b, has_type c a TInt -> has_type c b TInt ->
             has_type c (ELt a b) TBool
  | HTEq : forall a b, has_type c a TInt -> has_type c b TInt ->
             has_type c (EEq a b) TBool
  | HTIndex : forall xs i, has_type c i TInt ->
                has_type c (EIndex xs i) TInt
  | HTOk : forall a, has_type c a TInt -> has_type c (EOk a) TResultInt
  | HTErr : forall a, has_type c a TInt -> has_type c (EErr a) TResultInt.

(* Store agrees with ctx on types; binding state may be anything
   (readability is a dynamic ownership check in R1; the static
   no-use-after-move proof is R2). *)
Definition store_wt (c : ctx) (s : store) : Prop :=
  forall x t, ctx_lookup c x = Some t ->
    exists v st, lookup s x = Some (v, st) /\ val_ty v = t.

(* Progress + preservation for expressions: a well-typed core
   expression evaluates to a value of its type, or panics with a
   reason other than PTypeError.  In particular it never gets
   stuck and never produces a wrong-typed value. *)
Theorem eval_typed : forall c s e t,
  store_wt c s -> has_type c e t ->
  (exists v, eval s e = Done v /\ val_ty v = t) \/
  (exists r, eval s e = Panic r /\ r <> PTypeError).
Proof.
  intros c s e t Hwt Hty. induction Hty; simpl.
  - left. exists (VInt n). split; [|reflexivity].
    apply in_i32b_true in H. rewrite H. reflexivity.
  - left. exists (VBool b). auto.
  - destruct (Hwt x t H) as [v [st [Hlook Hv]]].
    rewrite Hlook. destruct (readable st).
    + left. exists v. auto.
    + right. exists PUseAfterMove. split; congruence.
  - (* binops: same shape; use a tactic block per case *)
    destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 Hr]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 Hr2]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_add, checked_bin.
      destruct (in_i32b (n + n0)).
      * left. exists (VInt (n + n0)). auto.
      * right. exists POverflow. split; congruence.
    + destruct v1; simpl in T1; try discriminate. right. eauto.
    + right. eauto.
    + right. eauto.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 Hr]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 Hr2]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_sub, checked_bin.
      destruct (in_i32b (n - n0)).
      * left. exists (VInt (n - n0)). auto.
      * right. exists POverflow. split; congruence.
    + destruct v1; simpl in T1; try discriminate. right. eauto.
    + right. eauto.
    + right. eauto.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 Hr]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 Hr2]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_mul, checked_bin.
      destruct (in_i32b (n * n0)).
      * left. exists (VInt (n * n0)). auto.
      * right. exists POverflow. split; congruence.
    + destruct v1; simpl in T1; try discriminate. right. eauto.
    + right. eauto.
    + right. eauto.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 Hr]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 Hr2]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_div.
      destruct (Z.eq_dec n0 0).
      * right. exists PDivByZero. split; congruence.
      * destruct (in_i32b (Z.quot n n0)).
        -- left. exists (VInt (Z.quot n n0)). auto.
        -- right. exists PDivOverflow. split; congruence.
    + destruct v1; simpl in T1; try discriminate. right. eauto.
    + right. eauto.
    + right. eauto.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 Hr]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 Hr2]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      unfold checked_rem.
      destruct (Z.eq_dec n0 0).
      * right. exists PDivByZero. split; congruence.
      * destruct (in_i32b (Z.quot n n0)).
        -- left. exists (VInt (Z.rem n n0)). auto.
        -- right. exists PDivOverflow. split; congruence.
    + destruct v1; simpl in T1; try discriminate. right. eauto.
    + right. eauto.
    + right. eauto.
  - destruct IHHty as [[v [E T]]|[r [E Hr]]]; rewrite E.
    + destruct v; simpl in T; try discriminate.
      unfold checked_neg. destruct (in_i32b (-n)).
      * left. exists (VInt (-n)). auto.
      * right. exists POverflow. split; congruence.
    + right. eauto.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 Hr]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 Hr2]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      left. exists (VBool (n <? n0)). auto.
    + destruct v1; simpl in T1; try discriminate. right. eauto.
    + right. eauto.
    + right. eauto.
  - destruct IHHty1 as [[v1 [E1 T1]]|[r [E1 Hr]]];
    destruct IHHty2 as [[v2 [E2 T2]]|[r2 [E2 Hr2]]];
    rewrite E1; rewrite ?E2.
    + destruct v1; simpl in T1; try discriminate.
      destruct v2; simpl in T2; try discriminate.
      left. exists (VBool (n =? n0)). auto.
    + destruct v1; simpl in T1; try discriminate. right. eauto.
    + right. eauto.
    + right. eauto.
  - destruct IHHty as [[v [E T]]|[r [E Hr]]]; rewrite E.
    + destruct v; simpl in T; try discriminate.
      unfold checked_index.
      destruct ((0 <=? n) && (n <? Z.of_nat (length xs))).
      * left. exists (VInt (nth (Z.to_nat n) xs 0)). auto.
      * right. exists PIndexOutOfBounds. split; congruence.
    + right. eauto.
  - destruct IHHty as [[v [E T]]|[r [E Hr]]]; rewrite E.
    + destruct v; simpl in T; try discriminate.
      left. exists (VOk n). auto.
    + right. eauto.
  - destruct IHHty as [[v [E T]]|[r [E Hr]]]; rewrite E.
    + destruct v; simpl in T; try discriminate.
      left. exists (VErr n). auto.
    + right. eauto.
Qed.

(* ---------- Statements: defer/cleanup, must-use, ownership ---------- *)

(* Machine state: store, defer stack (head = most recent),
   print trace, cleanup trace, pending must-use obligations. *)
Record state := mkState {
  st_store : store;
  st_defers : list nat;
  st_trace : list Z;
  st_cleanup : list nat;
  st_pending : list nat
}.

Inductive stmt : Type :=
  | SLet (x : nat) (e : expr)
  | SAssign (x : nat) (e : expr)
  | SPrint (e : expr)
  | SIf (c : expr) (t f : list stmt)
  | SWhile (c : expr) (body : list stmt)
  | SDefer (id : nat)
  | SBlock (body : list stmt)      (* scope: cleanup + must-use exit *)
  | SLetResult (x : nat) (e : expr) (* creates must-use obligation *)
  | SCheck (x : nat)                (* discharges obligation *)
  | SMove (x : nat)                 (* Owned -> Moved *)
  | SBorrow (x : nat)               (* Owned -> Borrowed *)
  | SBorrowMut (x : nat)            (* Owned -> BorrowMut *)
  | SDrop (x : nat)                 (* -> Dropped, cleanup recorded *)
  | SPanic.

Inductive s_outcome : Type :=
  | SDone (s : state)
  | SPanicOut (r : panic_reason) (s : state)
  | SOutOfFuel (s : state).

(* Running defers: LIFO, each exactly once (S6.5). *)
Definition run_defers (s : state) : state :=
  mkState (st_store s) [] (st_trace s)
          (st_cleanup s ++ st_defers s) (st_pending s).

Theorem defers_lifo : forall s,
  st_cleanup (run_defers s) = st_cleanup s ++ st_defers s.
Proof. reflexivity. Qed.

Theorem defers_cleared : forall s, st_defers (run_defers s) = [].
Proof. reflexivity. Qed.

Theorem defers_exactly_once : forall s,
  length (st_cleanup (run_defers s)) =
  (length (st_cleanup s) + length (st_defers s))%nat.
Proof.
  intro s. simpl. rewrite app_length. reflexivity.
Qed.

Theorem defers_all_run : forall s id,
  In id (st_defers s) -> In id (st_cleanup (run_defers s)).
Proof.
  intros s id H. simpl. apply in_or_app. right. exact H.
Qed.

(* Fuelled big-step execution.  Panic does NOT run defers
   (S0.1: no unwinding); normal block exit does. *)
Fixpoint exec (fuel : nat) (s : state) (prog : list stmt)
  : s_outcome :=
  match fuel with
  | O => SOutOfFuel s
  | S fuel' =>
    match prog with
    | [] => SDone s
    | st :: rest =>
      match st with
      | SLet x e | SAssign x e =>
          match eval (st_store s) e with
          | Done v => exec fuel'
              (mkState (update (st_store s) x v Owned)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (st_pending s)) rest
          | Panic r => SPanicOut r s
          end
      | SPrint e =>
          match eval (st_store s) e with
          | Done (VInt n) => exec fuel'
              (mkState (st_store s) (st_defers s)
                       (st_trace s ++ [n]) (st_cleanup s)
                       (st_pending s)) rest
          | Done _ => SPanicOut PTypeError s
          | Panic r => SPanicOut r s
          end
      | SIf c t f =>
          match eval (st_store s) c with
          | Done (VBool true) =>
              match exec fuel' s t with
              | SDone s' => exec fuel' s' rest
              | other => other end
          | Done (VBool false) =>
              match exec fuel' s f with
              | SDone s' => exec fuel' s' rest
              | other => other end
          | Done _ => SPanicOut PTypeError s
          | Panic r => SPanicOut r s
          end
      | SWhile c body =>
          match eval (st_store s) c with
          | Done (VBool true) =>
              match exec fuel' s body with
              | SDone s' => exec fuel' s' (SWhile c body :: rest)
              | other => other end
          | Done (VBool false) => exec fuel' s rest
          | Done _ => SPanicOut PTypeError s
          | Panic r => SPanicOut r s
          end
      | SDefer id => exec fuel'
          (mkState (st_store s) (id :: st_defers s) (st_trace s)
                   (st_cleanup s) (st_pending s)) rest
      | SBlock body =>
          (* fresh defer/obligation scope, restored on exit *)
          let inner := mkState (st_store s) [] (st_trace s)
                               (st_cleanup s) [] in
          match exec fuel' inner body with
          | SDone s' =>
              match st_pending s' with
              | _ :: _ => SPanicOut PMustUseUnchecked s'
              | [] => exec fuel'
                (mkState (st_store s') (st_defers s)
                         (st_trace s')
                         (st_cleanup (run_defers s'))
                         (st_pending s)) rest
              end
          | other => other   (* panic: no cleanup (S0.1) *)
          end
      | SLetResult x e =>
          match eval (st_store s) e with
          | Done v => exec fuel'
              (mkState (update (st_store s) x v Owned)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (x :: st_pending s)) rest
          | Panic r => SPanicOut r s
          end
      | SCheck x => exec fuel'
          (mkState (st_store s) (st_defers s) (st_trace s)
                   (st_cleanup s)
                   (remove Nat.eq_dec x (st_pending s))) rest
      | SMove x =>
          match lookup (st_store s) x with
          | Some (v, Owned) => exec fuel'
              (mkState (update (st_store s) x v Moved)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (st_pending s)) rest
          | _ => SPanicOut PUseAfterMove s
          end
      | SBorrow x =>
          match lookup (st_store s) x with
          | Some (v, Owned) => exec fuel'
              (mkState (update (st_store s) x v Borrowed)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (st_pending s)) rest
          | _ => SPanicOut PUseAfterMove s
          end
      | SBorrowMut x =>
          match lookup (st_store s) x with
          | Some (v, Owned) => exec fuel'
              (mkState (update (st_store s) x v BorrowMut)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (st_pending s)) rest
          | _ => SPanicOut PUseAfterMove s
          end
      | SDrop x =>
          match lookup (st_store s) x with
          | Some (v, stt) =>
              if readable stt then exec fuel'
                (mkState (update (st_store s) x v Dropped)
                         (st_defers s) (st_trace s)
                         (st_cleanup s ++ [x]) (st_pending s)) rest
              else SPanicOut PUseAfterMove s
          | None => SPanicOut PUseAfterMove s
          end
      | SPanic => SPanicOut PExplicit s
      end
    end
  end.

Definition init_state : state := mkState [] [] [] [] [].

(* Must-use obligation cannot reach scope exit unchecked (S6.24). *)
Theorem must_use_unchecked_panics : forall fuel x e,
  (10 <= fuel)%nat ->
  eval [] e = Done (VOk 0) ->
  exists s, exec fuel init_state [SBlock [SLetResult x e]] =
            SPanicOut PMustUseUnchecked s.
Proof.
  intros fuel x e Hfuel Hev.
  destruct fuel as [|[|[|[|fuel']]]]; simpl in *; try lia.
  rewrite Hev. simpl. eexists. reflexivity.
Qed.

Theorem must_use_checked_ok : forall fuel x e,
  (10 <= fuel)%nat ->
  eval [] e = Done (VOk 0) ->
  exists s, exec fuel init_state
              [SBlock [SLetResult x e; SCheck x]] = SDone s.
Proof.
  intros fuel x e Hfuel Hev.
  destruct fuel as [|[|[|[|[|[|fuel']]]]]]; simpl in *; try lia.
  rewrite Hev. simpl. destruct (Nat.eq_dec x x); [|congruence].
  eexists. reflexivity.
Qed.

(* Panic runs no defers (S0.1 no unwinding). *)
Example panic_no_cleanup :
  match exec 20 init_state [SBlock [SDefer 1; SPanic]] with
  | SPanicOut PExplicit s => st_cleanup s = []
  | _ => False
  end.
Proof. reflexivity. Qed.

(* Defer LIFO order, executed. *)
Example defer_lifo_example :
  match exec 20 init_state
          [SBlock [SDefer 1; SDefer 2; SDefer 3]] with
  | SDone s => st_cleanup s = [3; 2; 1]%nat
  | _ => False
  end.
Proof. reflexivity. Qed.

(* Use-after-move traps dynamically in R1 (static proof is R2). *)
Example use_after_move_traps :
  match exec 20 init_state
          [SLet 0 (ELit 7); SMove 0; SPrint (EVar 0)] with
  | SPanicOut PUseAfterMove _ => True
  | _ => False
  end.
Proof. exact I. Qed.

Example borrow_readable :
  match exec 20 init_state
          [SLet 0 (ELit 7); SBorrow 0; SPrint (EVar 0)] with
  | SDone s => st_trace s = [7]
  | _ => False
  end.
Proof. reflexivity. Qed.

(* ---------- Negative controls: traps are not vacuous ---------- *)
(* A wrapping semantics would give -2147483648 here; Nox traps. *)
Example overflow_traps_not_wraps :
  checked_add i32_max 1 = Panic POverflow /\
  checked_add i32_max 1 <> Done (VInt i32_min).
Proof. split; [reflexivity | discriminate]. Qed.

Example mul_overflow_traps :
  checked_mul 100000 100000 = Panic POverflow.
Proof. reflexivity. Qed.

Example neg_intmin_traps : checked_neg i32_min = Panic POverflow.
Proof. reflexivity. Qed.

Example index_oob_traps :
  checked_index [10; 20; 30] 3 = Panic PIndexOutOfBounds /\
  checked_index [10; 20; 30] (-1) = Panic PIndexOutOfBounds /\
  checked_index [10; 20; 30] 1 = Done (VInt 20).
Proof. repeat split; reflexivity. Qed.

Example div_truncates :
  checked_div (-7) 2 = Done (VInt (-3)) /\
  checked_rem (-7) 2 = Done (VInt (-1)).
Proof. split; reflexivity. Qed.

(* While loop: sum 1..=10 = 55, executed in the model.
   Differential counterpart in differential/ (compiled Nox). *)
Example while_sum_55 :
  match exec 500 init_state
    [SLet 0 (ELit 0); SLet 1 (ELit 1);
     SWhile (ELt (EVar 1) (ELit 11))
       [SAssign 0 (EAdd (EVar 0) (EVar 1));
        SAssign 1 (EAdd (EVar 1) (ELit 1))];
     SPrint (EVar 0)] with
  | SDone s => st_trace s = [55]
  | _ => False
  end.
Proof. vm_compute. reflexivity. Qed.

Example checked_arith_example :
  eval [] (EAdd (ELit 40) (ELit 2)) = Done (VInt 42) /\
  eval [] (EAdd (ELit i32_max) (ELit 1)) = Panic POverflow /\
  eval [] (EDiv (ELit 1) (ELit 0)) = Panic PDivByZero.
Proof. repeat split; reflexivity. Qed.

(* ---------- Assumption audit (headline theorems) ---------- *)
Print Assumptions checked_add_correct.
Print Assumptions checked_div_correct.
Print Assumptions checked_index_out_of_range.
Print Assumptions eval_typed.
Print Assumptions eval_deterministic.
Print Assumptions defers_exactly_once.
Print Assumptions must_use_unchecked_panics.
