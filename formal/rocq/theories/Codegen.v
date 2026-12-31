(* Item 25 tranche D: codegen formal models for Nox.
   Bounds-check elision (item 9 / formal/bounds_elision.smt2
   B11/B12 shape), SIMD lane semantics (std/simd.nx I32x4
   scalar reference), inline-asm operand constraints
   (item 15 asm_* surface), HashMap probe invariant
   (std/hashmap.nx: load <= 1/2, triangular probing,
   probe>64 xor-fold fallback), borrowed element fields
   (v.at(i).field, item 9).
   Checked with Coq 8.18.0.  No Admitted, no axioms:
   headline theorems end with Print Assumptions showing
   "Closed under the global context".
   This is a verified MODEL of the codegen obligations,
   not a verified compiler: the mapping from compiler
   source to these models is trusted/partial, see
   evidence/formal-item25D-20261228.md.
   SPDX-License-Identifier: MIT *)

Require Import ZArith.
Require Import List.
Require Import Bool.
Require Import Arith.
Require Import Lia.
Import ListNotations.
Open Scope Z_scope.

(* ================= 1. Bounds elision ================= *)
(* The compiler omits the guard on v[i+j] only when the
   loop shape proves, on every iteration,
     lo <= i,  i < len - k,  -lo <= j <= k
   and the whole-body prescan proves the container does
   not shrink before the access (len <= len2; growth is
   harmless, shrink is not).  elide_pre is exactly that
   conjunction.  We prove it sufficient, and sharp: each
   conjunct dropped admits an out-of-bounds witness, so
   no conjunct can be removed in general. *)

Definition in_bounds (idx len : Z) : Prop :=
  0 <= idx /\ idx < len.

Definition elide_pre (lo i len k j len2 : Z) : Prop :=
  lo <= i /\ i < len - k /\ -lo <= j /\ j <= k /\ len <= len2.

Theorem elide_sound : forall lo i len k j len2,
  elide_pre lo i len k j len2 -> in_bounds (i + j) len2.
Proof.
  intros lo i len k j len2 [H1 [H2 [H3 [H4 H5]]]].
  unfold in_bounds. lia.
Qed.

(* The boundary is exact on both sides: j = k with the
   largest i lands on len-1; j = k+1 lands on len (OOB).
   j = -lo with the smallest i lands on 0; j = -lo-1
   lands on -1 (OOB).  This is B10/B12 of the SMT file. *)
Theorem elide_boundary_exact : forall lo len k,
  1 <= len -> lo < len - k ->
  in_bounds (len - k - 1 + k) len /\
  ~ in_bounds (len - k - 1 + (k + 1)) len /\
  in_bounds (lo + -lo) len /\
  ~ in_bounds (lo + (-lo - 1)) len.
Proof.
  intros lo len k Hlen Hlo. unfold in_bounds.
  repeat split; lia.
Qed.

(* Sharpness: dropping any single conjunct is unsound.
   Each theorem exhibits values satisfying the remaining
   four conjuncts with i+j out of bounds. *)

Theorem elide_sharp_lo_le_i :
  exists lo i len k j len2,
    i < len - k /\ -lo <= j /\ j <= k /\ len <= len2 /\
    ~ in_bounds (i + j) len2.
Proof.
  exists 1, 0, 10, 0, (-1), 10.
  unfold in_bounds. repeat split; lia.
Qed.

Theorem elide_sharp_i_lt :
  exists lo i len k j len2,
    lo <= i /\ -lo <= j /\ j <= k /\ len <= len2 /\
    ~ in_bounds (i + j) len2.
Proof.
  exists 0, 10, 10, 0, 0, 10.
  unfold in_bounds. repeat split; lia.
Qed.

Theorem elide_sharp_neg_lo_le_j :
  exists lo i len k j len2,
    lo <= i /\ i < len - k /\ j <= k /\ len <= len2 /\
    ~ in_bounds (i + j) len2.
Proof.
  exists 1, 1, 10, 0, (-2), 10.
  unfold in_bounds. repeat split; lia.
Qed.

Theorem elide_sharp_j_le_k :
  exists lo i len k j len2,
    lo <= i /\ i < len - k /\ -lo <= j /\ len <= len2 /\
    ~ in_bounds (i + j) len2.
Proof.
  exists 0, 9, 10, 0, 1, 10.
  unfold in_bounds. repeat split; lia.
Qed.

(* Shrink defeats elision (the no-shrink prescan is load
   bearing); growth does not (elide_sound allows len2>len). *)
Theorem elide_sharp_no_shrink :
  exists lo i len k j len2,
    lo <= i /\ i < len - k /\ -lo <= j /\ j <= k /\
    ~ in_bounds (i + j) len2.
Proof.
  exists 0, 9, 10, 0, 0, 5.
  unfold in_bounds. repeat split; lia.
Qed.

(* The item-9 hole, as a counterexample: range(0-1, len)
   has lo = -1, so j = 0 does NOT satisfy -lo <= j, the
   precondition fails, and i = -1 is genuinely OOB.  A
   proof that trusted the leading "0" token elided here. *)
Theorem elide_range_neg_lo_counterexample :
  ~ elide_pre (-1) (-1) 10 0 0 10 /\ ~ in_bounds (-1 + 0) 10.
Proof.
  unfold elide_pre, in_bounds. split; lia.
Qed.

(* Induction invariant: a positive step preserves the
   lower bound, so lo <= i is an invariant of the loop
   (B4 of the SMT file); the upper bound is re-established
   by the loop guard each iteration, not by the step. *)
Theorem elide_invariant_step : forall lo i c,
  lo <= i -> 0 < c -> lo <= i + c.
Proof. intros. lia. Qed.

Theorem elide_invariant_iter : forall (n : nat) lo c,
  0 < c -> lo <= lo + Z.of_nat n * c.
Proof.
  intros n lo c Hc.
  assert (0 <= Z.of_nat n) by apply Nat2Z.is_nonneg.
  nia.
Qed.

(* Guarded vs elided access on a concrete list: under
   elide_pre (with len = length at loop entry and the
   list possibly grown to len2) the elided load equals
   the guarded load and both succeed; outside the
   precondition the guarded load panics (None) while an
   elided load would read the wrong slot / nothing. *)

Lemma nth_error_some_of_lt : forall (A : Type) (l : list A) n,
  (n < length l)%nat -> exists a, nth_error l n = Some a.
Proof.
  intros A l. induction l as [|x t IH]; intros n Hn; simpl in *.
  - lia.
  - destruct n as [|n'].
    + exists x. reflexivity.
    + destruct (IH n') as [a Ha]; [lia|]. exists a. exact Ha.
Qed.

Lemma nth_error_none_of_ge : forall (A : Type) (l : list A) n,
  (length l <= n)%nat -> nth_error l n = None.
Proof.
  intros A l. induction l as [|x t IH]; intros n Hn; simpl in *.
  - destruct n; reflexivity.
  - destruct n as [|n']; [lia|]. apply IH. lia.
Qed.

Definition checked_at (l : list Z) (idx : Z) : option Z :=
  if (0 <=? idx) && (idx <? Z.of_nat (length l))
  then nth_error l (Z.to_nat idx) else None.

Definition elided_at (l : list Z) (idx : Z) : option Z :=
  nth_error l (Z.to_nat idx).

Theorem elided_equals_checked : forall l lo i k j,
  elide_pre lo i (Z.of_nat (length l)) k j (Z.of_nat (length l)) ->
  elided_at l (i + j) = checked_at l (i + j) /\
  exists v, checked_at l (i + j) = Some v.
Proof.
  intros l lo i k j Hpre.
  assert (Hb := elide_sound lo i _ k j _ Hpre).
  destruct Hb as [Hlo Hhi].
  unfold checked_at, elided_at.
  assert (Hg : (0 <=? i + j) && (i + j <? Z.of_nat (length l)) = true).
  { apply andb_true_iff. split; apply Z.leb_le || apply Z.ltb_lt; assumption. }
  rewrite Hg. split; [reflexivity|].
  apply nth_error_some_of_lt.
  rewrite <- (Nat2Z.id (length l)).
  apply Z2Nat.inj_lt; [lia|apply Nat2Z.is_nonneg|exact Hhi].
Qed.

(* Outside: the guard panics exactly when OOB, and the
   elided form is not a substitute (it silently yields
   None here, and with a stale length could read a slot
   the guard would have rejected). *)
Theorem checked_at_oob_panics : forall l idx,
  ~ in_bounds idx (Z.of_nat (length l)) -> checked_at l idx = None.
Proof.
  intros l idx H. unfold checked_at, in_bounds in *.
  destruct ((0 <=? idx) && (idx <? Z.of_nat (length l))) eqn:E;
    [|reflexivity].
  apply andb_true_iff in E. destruct E as [E1 E2].
  apply Z.leb_le in E1. apply Z.ltb_lt in E2.
  exfalso. apply H. split; assumption.
Qed.

Theorem checked_at_in_bounds_some : forall l idx,
  in_bounds idx (Z.of_nat (length l)) ->
  exists v, checked_at l idx = Some v /\ elided_at l idx = Some v.
Proof.
  intros l idx [Hlo Hhi]. unfold checked_at, elided_at.
  assert (Hg : (0 <=? idx) && (idx <? Z.of_nat (length l)) = true).
  { apply andb_true_iff. split; [apply Z.leb_le|apply Z.ltb_lt]; assumption. }
  rewrite Hg.
  destruct (nth_error_some_of_lt Z l (Z.to_nat idx)) as [v Hv].
  - rewrite <- (Nat2Z.id (length l)).
    apply Z2Nat.inj_lt; [lia|apply Nat2Z.is_nonneg|exact Hhi].
  - exists v. split; exact Hv.
Qed.

(* ================= 2. SIMD lane semantics ================= *)
(* Model of std/simd.nx I32x4: four integer lanes, every
   operation defined lane by lane.  Checked ops panic
   (None here, exit 101 in Nox) iff some lane leaves i32
   range; wrapping ops wrap modulo 2^32 per lane;
   compare lanes are the pcmpeqd/pcmpgtd form (-1/0),
   and mask_eq/mask_lt pack the same per-lane booleans
   into bits 1/2/4/8 exactly as std/simd.nx does.
   Float lanes (NaN, -0.0) and other widths (I64x2,
   U8x16, F32x4/F64x2) are NOT modelled: partial. *)

Record vec4 := mkVec4 { v0 : Z; v1 : Z; v2 : Z; v3 : Z }.

Definition lane (v : vec4) (i : nat) : Z :=
  match i with
  | O => v0 v
  | S O => v1 v
  | S (S O) => v2 v
  | S (S (S O)) => v3 v
  | _ => 0
  end.

Definition lane_opt (v : vec4) (i : nat) : option Z :=
  match i with
  | O => Some (v0 v)
  | S O => Some (v1 v)
  | S (S O) => Some (v2 v)
  | S (S (S O)) => Some (v3 v)
  | _ => None
  end.

Lemma lane_opt_some : forall v i,
  (i < 4)%nat -> lane_opt v i = Some (lane v i).
Proof.
  intros v i Hi. destruct i as [|[|[|[|i]]]]; simpl; try reflexivity; lia.
Qed.

Lemma lane_opt_none : forall v i,
  (4 <= i)%nat -> lane_opt v i = None.
Proof.
  intros v i Hi. destruct i as [|[|[|[|i]]]]; simpl; try lia; reflexivity.
Qed.

(* Lane index out of range panics, it does not wrap or
   clamp (i32x4_lane in std/simd.nx). *)
Theorem lane_oob_panics : forall v i,
  (4 <= i)%nat -> lane_opt v i = None.
Proof. exact lane_opt_none. Qed.

Definition vec_binop (f : Z -> Z -> Z) (x y : vec4) : vec4 :=
  mkVec4 (f (v0 x) (v0 y)) (f (v1 x) (v1 y))
         (f (v2 x) (v2 y)) (f (v3 x) (v3 y)).

Theorem lane_binop : forall f x y i,
  (i < 4)%nat -> lane (vec_binop f x y) i = f (lane x i) (lane y i).
Proof.
  intros f x y i Hi.
  destruct i as [|[|[|[|i]]]]; simpl; try reflexivity; lia.
Qed.

Definition i32_min : Z := -2147483648.
Definition i32_max : Z := 2147483647.
Definition in_i32 (n : Z) : Prop := i32_min <= n <= i32_max.
Definition in_i32b (n : Z) : bool :=
  (i32_min <=? n) && (n <=? i32_max).

Lemma in_i32b_true : forall n, in_i32b n = true <-> in_i32 n.
Proof.
  intro n. unfold in_i32b, in_i32.
  rewrite andb_true_iff, !Z.leb_le. tauto.
Qed.

Definition wrap32 (n : Z) : Z :=
  (n + 2147483648) mod 4294967296 - 2147483648.

Theorem wrap32_in_i32 : forall n, in_i32 (wrap32 n).
Proof.
  intro n. unfold wrap32, in_i32, i32_min, i32_max.
  assert (H := Z.mod_pos_bound (n + 2147483648) 4294967296).
  lia.
Qed.

Theorem wrap32_congruent : forall n,
  exists q, wrap32 n = n + 4294967296 * q.
Proof.
  intro n. unfold wrap32.
  rewrite Z.mod_eq by lia.
  exists (- ((n + 2147483648) / 4294967296)). ring.
Qed.

Theorem wrap32_id_in_range : forall n,
  in_i32 n -> wrap32 n = n.
Proof.
  intros n Hn. unfold wrap32.
  rewrite Z.mod_small; [ring|].
  unfold in_i32, i32_min, i32_max in Hn. lia.
Qed.

Definition vec_add_wrapping := vec_binop (fun a b => wrap32 (a + b)).
Definition vec_mul_wrapping := vec_binop (fun a b => wrap32 (a * b)).
Definition vec_sub_wrapping := vec_binop (fun a b => wrap32 (a - b)).

Theorem lane_add_wrapping : forall x y i,
  (i < 4)%nat ->
  lane (vec_add_wrapping x y) i = wrap32 (lane x i + lane y i) /\
  in_i32 (lane (vec_add_wrapping x y) i).
Proof.
  intros x y i Hi. split.
  - apply lane_binop. exact Hi.
  - unfold vec_add_wrapping. rewrite (lane_binop _ x y i Hi). apply wrap32_in_i32.
Qed.

Theorem lane_mul_wrapping : forall x y i,
  (i < 4)%nat ->
  lane (vec_mul_wrapping x y) i = wrap32 (lane x i * lane y i) /\
  in_i32 (lane (vec_mul_wrapping x y) i).
Proof.
  intros x y i Hi. split.
  - apply lane_binop. exact Hi.
  - unfold vec_mul_wrapping. rewrite (lane_binop _ x y i Hi). apply wrap32_in_i32.
Qed.

(* Checked vector op: Some iff EVERY lane result is in
   i32 range; one bad lane panics the whole op even if
   the other lanes are fine (scalar checked semantics
   per lane, no partial result). *)
Definition vec_checked (f : Z -> Z -> Z) (x y : vec4) : option vec4 :=
  if in_i32b (f (v0 x) (v0 y)) && in_i32b (f (v1 x) (v1 y)) &&
     in_i32b (f (v2 x) (v2 y)) && in_i32b (f (v3 x) (v3 y))
  then Some (vec_binop f x y) else None.

Definition vec_add_checked := vec_checked Z.add.
Definition vec_mul_checked := vec_checked Z.mul.

Theorem vec_checked_some_iff : forall f x y,
  (exists r, vec_checked f x y = Some r /\
             forall i, (i < 4)%nat -> lane r i = f (lane x i) (lane y i))
  <-> (forall i, (i < 4)%nat -> in_i32 (f (lane x i) (lane y i))).
Proof.
  intros f x y. unfold vec_checked. split.
  - intros [r [Hr _]] i Hi.
    destruct (in_i32b _ && _ && _ && _) eqn:E; [|discriminate].
    apply andb_true_iff in E. destruct E as [E E3].
    apply andb_true_iff in E. destruct E as [E E2].
    apply andb_true_iff in E. destruct E as [E0 E1].
    apply in_i32b_true in E0. apply in_i32b_true in E1.
    apply in_i32b_true in E2. apply in_i32b_true in E3.
    destruct i as [|[|[|[|i]]]]; simpl; try assumption; lia.
  - intro Hall.
    assert (E0 : in_i32b (f (v0 x) (v0 y)) = true).
    { apply in_i32b_true. exact (Hall 0%nat ltac:(lia)). }
    assert (E1 : in_i32b (f (v1 x) (v1 y)) = true).
    { apply in_i32b_true. exact (Hall 1%nat ltac:(lia)). }
    assert (E2 : in_i32b (f (v2 x) (v2 y)) = true).
    { apply in_i32b_true. exact (Hall 2%nat ltac:(lia)). }
    assert (E3 : in_i32b (f (v3 x) (v3 y)) = true).
    { apply in_i32b_true. exact (Hall 3%nat ltac:(lia)). }
    rewrite E0, E1, E2, E3. simpl.
    exists (vec_binop f x y). split; [reflexivity|].
    intros i Hi. apply lane_binop. exact Hi.
Qed.

Theorem vec_checked_none_iff : forall f x y,
  vec_checked f x y = None <->
  exists i, (i < 4)%nat /\ ~ in_i32 (f (lane x i) (lane y i)).
Proof.
  intros f x y. split.
  - intro H. unfold vec_checked in H.
    destruct (in_i32b (f (v0 x) (v0 y))) eqn:E0;
    destruct (in_i32b (f (v1 x) (v1 y))) eqn:E1;
    destruct (in_i32b (f (v2 x) (v2 y))) eqn:E2;
    destruct (in_i32b (f (v3 x) (v3 y))) eqn:E3;
    simpl in H; try discriminate.
    + exists 3%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 2%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 2%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 1%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 1%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 1%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 1%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 0%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 0%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 0%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 0%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 0%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 0%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 0%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
    + exists 0%nat. split; [lia|]. simpl.
      intro Hin. apply in_i32b_true in Hin. congruence.
  - intros [i [Hi Hbad]]. unfold vec_checked.
    destruct (in_i32b _ && _ && _ && _) eqn:E; [|reflexivity].
    exfalso. apply Hbad.
    apply andb_true_iff in E. destruct E as [E E3].
    apply andb_true_iff in E. destruct E as [E E2].
    apply andb_true_iff in E. destruct E as [E0 E1].
    apply in_i32b_true in E0. apply in_i32b_true in E1.
    apply in_i32b_true in E2. apply in_i32b_true in E3.
    destruct i as [|[|[|[|i]]]]; simpl; try assumption; lia.
Qed.

(* One overflowing lane panics add_checked; the same
   lanes under wrapping produce the wrapped lane. *)
Theorem vec_add_checked_overflow_lane :
  vec_add_checked (mkVec4 2147483647 0 0 0) (mkVec4 1 0 0 0) = None /\
  lane (vec_add_wrapping (mkVec4 2147483647 0 0 0)
                         (mkVec4 1 0 0 0)) 0%nat = -2147483648.
Proof. split; reflexivity. Qed.

(* Compare lanes: -1 where the scalar comparison holds,
   0 where it does not (pcmpeqd / pcmpgtd lane form). *)
Definition vec_cmp_eq :=
  vec_binop (fun a b => if Z.eq_dec a b then -1 else 0).
Definition vec_cmp_lt :=
  vec_binop (fun a b => if Z_lt_dec a b then -1 else 0).

Theorem lane_cmp_eq : forall x y i,
  (i < 4)%nat ->
  (lane (vec_cmp_eq x y) i = -1 <-> lane x i = lane y i) /\
  (lane (vec_cmp_eq x y) i = 0 <-> lane x i <> lane y i).
Proof.
  intros x y i Hi. unfold vec_cmp_eq.
  rewrite (lane_binop _ x y i Hi).
  destruct (Z.eq_dec (lane x i) (lane y i)); split; split; intros; congruence.
Qed.

Theorem lane_cmp_lt : forall x y i,
  (i < 4)%nat ->
  (lane (vec_cmp_lt x y) i = -1 <-> lane x i < lane y i) /\
  (lane (vec_cmp_lt x y) i = 0 <-> ~ lane x i < lane y i).
Proof.
  intros x y i Hi. unfold vec_cmp_lt.
  rewrite (lane_binop _ x y i Hi).
  destruct (Z_lt_dec (lane x i) (lane y i)); split; split; intros; try congruence; lia.
Qed.

(* Mask packing exactly as i32x4_mask_eq / i32x4_mask_lt
   in std/simd.nx: bit i (1,2,4,8) per lane. *)
Definition mask_eq (x y : vec4) : Z :=
  (if Z.eq_dec (v0 x) (v0 y) then 1 else 0) +
  (if Z.eq_dec (v1 x) (v1 y) then 2 else 0) +
  (if Z.eq_dec (v2 x) (v2 y) then 4 else 0) +
  (if Z.eq_dec (v3 x) (v3 y) then 8 else 0).

Definition mask_lt (x y : vec4) : Z :=
  (if Z_lt_dec (v0 x) (v0 y) then 1 else 0) +
  (if Z_lt_dec (v1 x) (v1 y) then 2 else 0) +
  (if Z_lt_dec (v2 x) (v2 y) then 4 else 0) +
  (if Z_lt_dec (v3 x) (v3 y) then 8 else 0).

Theorem mask_eq_range : forall x y, 0 <= mask_eq x y <= 15.
Proof.
  intros x y. unfold mask_eq.
  repeat destruct (Z.eq_dec _ _); lia.
Qed.

Theorem mask_eq_all_iff : forall x y,
  mask_eq x y = 15 <->
  v0 x = v0 y /\ v1 x = v1 y /\ v2 x = v2 y /\ v3 x = v3 y.
Proof.
  intros x y. unfold mask_eq.
  repeat destruct (Z.eq_dec _ _); lia.
Qed.

Theorem mask_eq_none_iff : forall x y,
  mask_eq x y = 0 <->
  v0 x <> v0 y /\ v1 x <> v1 y /\ v2 x <> v2 y /\ v3 x <> v3 y.
Proof.
  intros x y. unfold mask_eq.
  repeat destruct (Z.eq_dec _ _); lia.
Qed.

Theorem mask_lt_range : forall x y, 0 <= mask_lt x y <= 15.
Proof.
  intros x y. unfold mask_lt.
  repeat destruct (Z_lt_dec _ _); lia.
Qed.

Theorem mask_lt_all_iff : forall x y,
  mask_lt x y = 15 <->
  v0 x < v0 y /\ v1 x < v1 y /\ v2 x < v2 y /\ v3 x < v3 y.
Proof.
  intros x y. unfold mask_lt.
  repeat destruct (Z_lt_dec _ _); lia.
Qed.

(* Shuffle: result lane k is source lane i_k; any index
   outside [0,4) panics (None), matching i32x4_shuffle
   via i32x4_lane.  Shuffle2 indices [0,8): 0..3 from x,
   4..7 from y, else panic. *)
Definition shuffle_opt (v : vec4) (i0 i1 i2 i3 : nat) : option vec4 :=
  match lane_opt v i0, lane_opt v i1, lane_opt v i2, lane_opt v i3 with
  | Some a, Some b, Some c, Some d => Some (mkVec4 a b c d)
  | _, _, _, _ => None
  end.

Theorem shuffle_some : forall v i0 i1 i2 i3,
  (i0 < 4)%nat -> (i1 < 4)%nat -> (i2 < 4)%nat -> (i3 < 4)%nat ->
  shuffle_opt v i0 i1 i2 i3 =
    Some (mkVec4 (lane v i0) (lane v i1) (lane v i2) (lane v i3)).
Proof.
  intros v i0 i1 i2 i3 H0 H1 H2 H3. unfold shuffle_opt.
  rewrite (lane_opt_some v i0 H0), (lane_opt_some v i1 H1),
          (lane_opt_some v i2 H2), (lane_opt_some v i3 H3).
  reflexivity.
Qed.

Theorem shuffle_lane : forall v i0 i1 i2 i3 r,
  shuffle_opt v i0 i1 i2 i3 = Some r ->
  v0 r = lane v i0 /\ v1 r = lane v i1 /\
  v2 r = lane v i2 /\ v3 r = lane v i3 /\
  (i0 < 4)%nat /\ (i1 < 4)%nat /\ (i2 < 4)%nat /\ (i3 < 4)%nat.
Proof.
  intros v i0 i1 i2 i3 r H. unfold shuffle_opt in H.
  destruct (lane_opt v i0) eqn:E0; [|discriminate].
  destruct (lane_opt v i1) eqn:E1; [|discriminate].
  destruct (lane_opt v i2) eqn:E2; [|discriminate].
  destruct (lane_opt v i3) eqn:E3; [|discriminate].
  injection H as H. subst r. simpl.
  assert (Hi0 : (i0 < 4)%nat).
  { destruct (le_lt_dec 4 i0) as [Hle|Hlt]; [|exact Hlt].
    rewrite lane_opt_none in E0 by exact Hle. discriminate. }
  assert (Hi1 : (i1 < 4)%nat).
  { destruct (le_lt_dec 4 i1) as [Hle|Hlt]; [|exact Hlt].
    rewrite lane_opt_none in E1 by exact Hle. discriminate. }
  assert (Hi2 : (i2 < 4)%nat).
  { destruct (le_lt_dec 4 i2) as [Hle|Hlt]; [|exact Hlt].
    rewrite lane_opt_none in E2 by exact Hle. discriminate. }
  assert (Hi3 : (i3 < 4)%nat).
  { destruct (le_lt_dec 4 i3) as [Hle|Hlt]; [|exact Hlt].
    rewrite lane_opt_none in E3 by exact Hle. discriminate. }
  rewrite lane_opt_some in E0 by exact Hi0.
  rewrite lane_opt_some in E1 by exact Hi1.
  rewrite lane_opt_some in E2 by exact Hi2.
  rewrite lane_opt_some in E3 by exact Hi3.
  injection E0 as E0. injection E1 as E1.
  injection E2 as E2. injection E3 as E3.
  repeat split; solve [assumption | symmetry; assumption].
Qed.

Theorem shuffle_oob_panics : forall v i0 i1 i2 i3,
  (4 <= i0)%nat \/ (4 <= i1)%nat \/ (4 <= i2)%nat \/ (4 <= i3)%nat ->
  shuffle_opt v i0 i1 i2 i3 = None.
Proof.
  intros v i0 i1 i2 i3 H. unfold shuffle_opt.
  destruct H as [H|[H|[H|H]]];
    rewrite ?(lane_opt_none v i0 H), ?(lane_opt_none v i1 H),
            ?(lane_opt_none v i2 H), ?(lane_opt_none v i3 H);
    destruct (lane_opt v i0), (lane_opt v i1),
             (lane_opt v i2), (lane_opt v i3); reflexivity.
Qed.

Definition lane2 (x y : vec4) (i : nat) : Z :=
  if (i <? 4)%nat then lane x i else lane y (i - 4)%nat.

Definition lane2_opt (x y : vec4) (i : nat) : option Z :=
  if (i <? 4)%nat then lane_opt x i else lane_opt y (i - 4)%nat.

Lemma lane2_opt_some : forall x y i,
  (i < 8)%nat -> lane2_opt x y i = Some (lane2 x y i).
Proof.
  intros x y i Hi. unfold lane2_opt, lane2.
  destruct (i <? 4)%nat eqn:E.
  - apply Nat.ltb_lt in E. apply lane_opt_some. exact E.
  - apply Nat.ltb_ge in E. apply lane_opt_some. lia.
Qed.

Definition shuffle2_opt (x y : vec4) (i0 i1 i2 i3 : nat) : option vec4 :=
  match lane2_opt x y i0, lane2_opt x y i1,
        lane2_opt x y i2, lane2_opt x y i3 with
  | Some a, Some b, Some c, Some d => Some (mkVec4 a b c d)
  | _, _, _, _ => None
  end.

Theorem shuffle2_some : forall x y i0 i1 i2 i3,
  (i0 < 8)%nat -> (i1 < 8)%nat -> (i2 < 8)%nat -> (i3 < 8)%nat ->
  shuffle2_opt x y i0 i1 i2 i3 =
    Some (mkVec4 (lane2 x y i0) (lane2 x y i1)
                 (lane2 x y i2) (lane2 x y i3)).
Proof.
  intros x y i0 i1 i2 i3 H0 H1 H2 H3. unfold shuffle2_opt.
  rewrite (lane2_opt_some x y i0 H0), (lane2_opt_some x y i1 H1),
          (lane2_opt_some x y i2 H2), (lane2_opt_some x y i3 H3).
  reflexivity.
Qed.

Theorem shuffle2_oob_panics : forall x y i,
  (8 <= i)%nat -> lane2_opt x y i = None.
Proof.
  intros x y i Hi. unfold lane2_opt.
  destruct (i <? 4)%nat eqn:E.
  - apply Nat.ltb_lt in E. lia.
  - apply lane_opt_none. lia.
Qed.

(* Reverse is the 3,2,1,0 shuffle. *)
Theorem shuffle_reverse : forall v,
  shuffle_opt v 3%nat 2%nat 1%nat 0%nat =
    Some (mkVec4 (v3 v) (v2 v) (v1 v) (v0 v)).
Proof. intro v. reflexivity. Qed.

(* ================= 3. Inline-asm operands ================= *)
(* Model of the asm_i64/asm_i32/asm_f64/asm_f32/asm_void/
   asm_v4i32 constraint surface (item 15): operands are
   inputs ("r","x","i","m"), early-clobber outputs
   ("=&r","=&x"), read-write operands ("+r","+x", one
   operand that is both read and written, hence tied to
   one register by construction), memory operands, and
   a clobber list ("eax",...,"cc","memory").
   The allocator obligation modelled here: every register
   operand gets a register distinct from every other
   register operand and from every clobber register; a
   memory operand requires the "memory" clobber.
   This is stronger than a real allocator in one labelled
   way: it forbids sharing a register between two inputs
   holding the same value, and forbids a plain "=" output
   sharing a dying input's register (only "=&" distinct
   and "+" tied are modelled).  Constraint *syntax* and
   type checking (r vs x vs m, operand counts, $n range)
   are the compiler's, differential-tested, not proved
   here: partial. *)

Inductive operand_kind := OpIn | OpOutEarly | OpReadWrite | OpMem.

(* An operand is (kind, Some reg) or (OpMem, None). *)
Definition operand := (operand_kind * option nat)%type.

Definition reg_ops (ops : list operand) : list nat :=
  flat_map (fun op => match snd op with
                      | Some r => [r] | None => [] end) ops.

Definition out_regs (ops : list operand) : list nat :=
  flat_map (fun op => match op with
                      | (OpOutEarly, Some r) => [r]
                      | (OpReadWrite, Some r) => [r]
                      | _ => [] end) ops.

Definition in_only_regs (ops : list operand) : list nat :=
  flat_map (fun op => match op with
                      | (OpIn, Some r) => [r]
                      | _ => [] end) ops.

Definition has_mem_op (ops : list operand) : bool :=
  existsb (fun op => match fst op with OpMem => true | _ => false end) ops.

Definition asm_constraints (ops : list operand) (clobbers : list nat)
                           (memory_clobber : bool) : Prop :=
  NoDup (reg_ops ops) /\
  NoDup clobbers /\
  (forall r, In r (reg_ops ops) -> ~ In r clobbers) /\
  (has_mem_op ops = true -> memory_clobber = true).

Fixpoint nodupb (l : list nat) : bool :=
  match l with
  | [] => true
  | x :: t => negb (existsb (Nat.eqb x) t) && nodupb t
  end.

Lemma nodupb_true : forall l, nodupb l = true -> NoDup l.
Proof.
  induction l as [|x t IH]; intro H; simpl in H.
  - constructor.
  - apply andb_true_iff in H. destruct H as [H1 H2].
    constructor.
    + intro Hin. apply negb_true_iff in H1.
      assert (existsb (Nat.eqb x) t = true).
      { apply existsb_exists. exists x. split; [exact Hin|].
        apply Nat.eqb_refl. }
      congruence.
    + apply IH. exact H2.
Qed.

Definition check_asm (ops : list operand) (clobbers : list nat)
                     (memory_clobber : bool) : bool :=
  nodupb (reg_ops ops) && nodupb clobbers &&
  forallb (fun r => negb (existsb (Nat.eqb r) clobbers)) (reg_ops ops) &&
  (negb (has_mem_op ops) || memory_clobber).

Theorem check_asm_sound : forall ops clobbers memory_clobber,
  check_asm ops clobbers memory_clobber = true ->
  asm_constraints ops clobbers memory_clobber.
Proof.
  intros ops clobbers mc H. unfold check_asm in H.
  apply andb_true_iff in H. destruct H as [H Hmem].
  apply andb_true_iff in H. destruct H as [H Hdisj].
  apply andb_true_iff in H. destruct H as [Hnd Hcl].
  unfold asm_constraints.
  split; [apply nodupb_true; exact Hnd|].
  split; [apply nodupb_true; exact Hcl|].
  split.
  - intros r Hr Hin.
    rewrite forallb_forall in Hdisj.
    specialize (Hdisj r Hr).
    apply negb_true_iff in Hdisj.
    assert (existsb (Nat.eqb r) clobbers = true).
    { apply existsb_exists. exists r. split; [exact Hin|].
      apply Nat.eqb_refl. }
    congruence.
  - intro Hm. rewrite Hm in Hmem. simpl in Hmem. exact Hmem.
Qed.

(* Checker accepts a well-formed shape and rejects each
   violation class (shared early-clobber/input register,
   clobber aliasing an operand, memory operand without
   the memory clobber). *)
Theorem check_asm_examples :
  check_asm [(OpOutEarly, Some 0%nat); (OpIn, Some 1%nat);
             (OpIn, Some 2%nat)] [3%nat] false = true /\
  check_asm [(OpReadWrite, Some 0%nat); (OpIn, Some 1%nat)]
            [] false = true /\
  check_asm [(OpOutEarly, Some 0%nat); (OpIn, Some 0%nat)]
            [] false = false /\
  check_asm [(OpOutEarly, Some 0%nat); (OpIn, Some 1%nat)]
            [1%nat] false = false /\
  check_asm [(OpOutEarly, Some 0%nat); (OpMem, None)]
            [] false = false /\
  check_asm [(OpOutEarly, Some 0%nat); (OpMem, None)]
            [] true = true.
Proof. repeat split; reflexivity. Qed.

(* Execution: the asm body writes output and clobber
   registers (in some order, with values the model does
   not predict) and nothing else.  Inputs are read from
   the register file as it was before the writes, except
   a read-write operand whose register is both. *)
Definition regfile := nat -> Z.

Definition write_reg (rf : regfile) (r : nat) (v : Z) : regfile :=
  fun s => if Nat.eq_dec s r then v else rf s.

Lemma write_reg_same : forall rf r v, write_reg rf r v r = v.
Proof.
  intros. unfold write_reg.
  destruct (Nat.eq_dec r r); congruence.
Qed.

Lemma write_reg_other : forall rf r s v,
  s <> r -> write_reg rf r v s = rf s.
Proof.
  intros. unfold write_reg.
  destruct (Nat.eq_dec s r); congruence.
Qed.

Fixpoint exec_writes (rf : regfile) (ws : list (nat * Z)) : regfile :=
  match ws with
  | [] => rf
  | (r, v) :: t => exec_writes (write_reg rf r v) t
  end.

Lemma exec_writes_preserves : forall ws rf r,
  ~ In r (map fst ws) -> exec_writes rf ws r = rf r.
Proof.
  induction ws as [|[r0 v0] t IH]; intros rf r H; simpl in *.
  - reflexivity.
  - rewrite IH by (intro Hin; apply H; right; exact Hin).
    apply write_reg_other. intro Heq. apply H. left. symmetry. exact Heq.
Qed.

Lemma exec_writes_in_nodup : forall ws rf r v,
  NoDup (map fst ws) -> In (r, v) ws -> exec_writes rf ws r = v.
Proof.
  induction ws as [|[r0 v0] t IH]; intros rf r v Hnd Hin; simpl in *.
  - contradiction.
  - inversion Hnd as [|? ? Hnotin Hnd']; subst.
    destruct Hin as [Heq|Hin].
    + injection Heq as Heq1 Heq2. subst.
      rewrite exec_writes_preserves by exact Hnotin.
      apply write_reg_same.
    + apply IH; assumption.
Qed.

Lemma NoDup_app_disjoint : forall (l1 l2 : list nat),
  NoDup l1 -> NoDup l2 ->
  (forall r, In r l1 -> ~ In r l2) -> NoDup (l1 ++ l2).
Proof.
  induction l1 as [|x t IH]; intros l2 H1 H2 Hdisj; simpl.
  - exact H2.
  - inversion H1 as [|? ? Hnotin Hnd]; subst. constructor.
    + intro Hin. apply in_app_or in Hin. destruct Hin as [Hin|Hin].
      * contradiction.
      * apply (Hdisj x); [left; reflexivity|exact Hin].
    + apply IH; [exact Hnd|exact H2|].
      intros r Hr. apply Hdisj. right. exact Hr.
Qed.

Lemma in_reg_ops_of_out : forall ops r,
  In r (out_regs ops) -> In r (reg_ops ops).
Proof.
  induction ops as [|[k ro] t IH]; intros r H; simpl in *.
  - contradiction.
  - destruct k, ro; simpl in *;
      try (destruct H as [H|H]; [left; exact H|right; apply IH; exact H]);
      try (right; apply IH; exact H);
      try (apply IH; exact H);
      contradiction.
Qed.

Lemma in_reg_ops_of_in_only : forall ops r,
  In r (in_only_regs ops) -> In r (reg_ops ops).
Proof.
  induction ops as [|[k ro] t IH]; intros r H; simpl in *.
  - contradiction.
  - destruct k, ro; simpl in *;
      try (destruct H as [H|H]; [left; exact H|right; apply IH; exact H]);
      try (right; apply IH; exact H);
      try (apply IH; exact H);
      contradiction.
Qed.

Lemma NoDup_out_regs : forall ops,
  NoDup (reg_ops ops) -> NoDup (out_regs ops).
Proof.
  induction ops as [|[k ro] t IH]; intro H; simpl in *.
  - constructor.
  - destruct k, ro; simpl in *;
      try (inversion H as [|? ? Hnotin Hnd]; subst;
           constructor;
           [ intro Hin; apply Hnotin;
             apply in_reg_ops_of_out; exact Hin
           | apply IH; exact Hnd ]);
      try (apply IH;
           inversion H as [|? ? Hnotin Hnd]; subst; exact Hnd);
      try (apply IH; exact H).
Qed.

(* An input-only register is never an output register:
   that is exactly the early-clobber guarantee, and it
   follows from pairwise distinctness of all register
   operands.  A read-write register is exempt by design
   (it is not in in_only_regs). *)
Lemma in_only_not_out : forall ops r,
  NoDup (reg_ops ops) -> In r (in_only_regs ops) ->
  ~ In r (out_regs ops).
Proof.
  induction ops as [|[k ro] t IH]; intros r Hnd Hin Hout; simpl in *.
  - contradiction.
  - destruct k, ro; simpl in *.
    + (* OpIn, Some n *)
      inversion Hnd as [|? ? Hnotin Hnd']; subst.
      destruct Hin as [Heq|Hin].
      * subst r. apply Hnotin. apply in_reg_ops_of_out. exact Hout.
      * exact (IH r Hnd' Hin Hout).
    + (* OpIn, None *) exact (IH r Hnd Hin Hout).
    + (* OpOutEarly, Some n *)
      inversion Hnd as [|? ? Hnotin Hnd']; subst.
      destruct Hout as [Heq|Hout].
      * subst r. apply Hnotin. apply in_reg_ops_of_in_only. exact Hin.
      * exact (IH r Hnd' Hin Hout).
    + exact (IH r Hnd Hin Hout).
    + (* OpReadWrite, Some n *)
      inversion Hnd as [|? ? Hnotin Hnd']; subst.
      destruct Hout as [Heq|Hout].
      * subst r. apply Hnotin. apply in_reg_ops_of_in_only. exact Hin.
      * exact (IH r Hnd' Hin Hout).
    + exact (IH r Hnd Hin Hout).
    + (* OpMem, Some n: a memory operand carrying a
         register is still a register operand for
         distinctness purposes. *)
      inversion Hnd as [|? ? Hnotin Hnd']; subst.
      exact (IH r Hnd' Hin Hout).
    + exact (IH r Hnd Hin Hout).
Qed.

(* Main allocation theorem.  ws is the list of register
   writes the asm body performs: one per output/read-write
   operand (with the value the body computes) plus one
   per clobber register (arbitrary value).  Under the
   constraints: every written register ends with its
   written value (no two writes alias), every input-only
   register still holds its input value afterwards (so
   reading inputs after writing early-clobber outputs is
   safe), and every register that is neither output nor
   clobber is preserved. *)
Theorem asm_allocation_respects : forall ops clobbers mc ws rf,
  asm_constraints ops clobbers mc ->
  map fst ws = out_regs ops ++ clobbers ->
  (forall r v, In (r, v) ws -> exec_writes rf ws r = v) /\
  (forall r, In r (in_only_regs ops) -> exec_writes rf ws r = rf r) /\
  (forall r, ~ In r (out_regs ops) -> ~ In r clobbers ->
             exec_writes rf ws r = rf r).
Proof.
  intros ops clobbers mc ws rf [Hnd [Hcl [Hdisj _]]] Hws.
  assert (Hndws : NoDup (map fst ws)).
  { rewrite Hws. apply NoDup_app_disjoint.
    - apply NoDup_out_regs. exact Hnd.
    - exact Hcl.
    - intros r Hr. apply Hdisj. apply in_reg_ops_of_out. exact Hr. }
  split; [|split].
  - intros r v Hin. apply exec_writes_in_nodup; assumption.
  - intros r Hr. apply exec_writes_preserves.
    rewrite Hws. intro Hin. apply in_app_or in Hin.
    destruct Hin as [Hin|Hin].
    + exact (in_only_not_out ops r Hnd Hr Hin).
    + exact (Hdisj r (in_reg_ops_of_in_only ops r Hr) Hin).
  - intros r Hout Hclob. apply exec_writes_preserves.
    rewrite Hws. intro Hin. apply in_app_or in Hin.
    destruct Hin as [Hin|Hin]; contradiction.
Qed.

(* Read-write ("+r") is tied: the same register holds the
   input before and the output after; that aliasing is
   the operand's meaning, not a violation. *)
Theorem asm_readwrite_tied : forall rf r vin vout,
  rf r = vin -> write_reg rf r vout r = vout /\ rf r = vin.
Proof.
  intros rf r vin vout H. split; [apply write_reg_same|exact H].
Qed.

(* Violation counterexamples.  Each drops one constraint
   and exhibits the concrete corruption the constraint
   exists to prevent. *)

(* Two outputs sharing a register: the second write
   destroys the first output. *)
Theorem asm_shared_output_counterexample :
  forall rf, exec_writes rf [(0%nat, 1); (0%nat, 2)] 0%nat = 2 /\
             exec_writes rf [(0%nat, 1); (0%nat, 2)] 0%nat <> 1.
Proof.
  intro rf. split.
  - unfold exec_writes. simpl. apply write_reg_same.
  - unfold exec_writes. simpl. rewrite write_reg_same. lia.
Qed.

(* Early-clobber output aliasing an input: writing the
   output before reading the input (which "=&" permits
   the allocator/body to do) destroys the input.  With
   distinct registers the same order is safe. *)
Theorem asm_early_clobber_counterexample :
  forall rf, rf 0%nat = 10 ->
  write_reg rf 0%nat 99 0%nat = 99 /\
  write_reg rf 0%nat 99 0%nat <> rf 0%nat /\
  write_reg rf 1%nat 99 0%nat = 10.
Proof.
  intros rf H. split; [apply write_reg_same|]. split.
  - rewrite write_reg_same, H. lia.
  - rewrite write_reg_other by lia. exact H.
Qed.

(* A clobber register aliasing an output (or input)
   destroys it when the body uses the clobber after
   producing the output. *)
Theorem asm_clobber_alias_counterexample :
  forall rf, exec_writes rf [(0%nat, 42); (0%nat, 7)] 0%nat = 7 /\
             exec_writes rf [(0%nat, 42); (0%nat, 7)] 0%nat <> 42.
Proof.
  intro rf. split.
  - unfold exec_writes. simpl. apply write_reg_same.
  - unfold exec_writes. simpl. rewrite write_reg_same. lia.
Qed.

(* Memory clobber: without it the compiler may keep a
   cached load across the asm; if the body stores to
   memory, the cached value is stale.  With the memory
   clobber the cache is invalidated and the next read
   sees the store.  This is why a memory operand (or any
   memory access in the body) requires "memory". *)
Record mem_state := mkMem { mem_cell : Z; mem_cache : option Z }.

Definition asm_store (memory_clobber : bool) (v : Z)
                     (s : mem_state) : mem_state :=
  mkMem v (if memory_clobber then None else mem_cache s).

Definition mem_read (s : mem_state) : Z :=
  match mem_cache s with Some v => v | None => mem_cell s end.

Theorem asm_memory_clobber_sound : forall v s,
  mem_read (asm_store true v s) = v.
Proof. intros v s. reflexivity. Qed.

Theorem asm_memory_clobber_omitted_counterexample :
  mem_read (asm_store false 99 (mkMem 10 (Some 10))) = 10 /\
  mem_cell (asm_store false 99 (mkMem 10 (Some 10))) = 99 /\
  mem_read (asm_store false 99 (mkMem 10 (Some 10))) <>
    mem_cell (asm_store false 99 (mkMem 10 (Some 10))).
Proof. split; [reflexivity|]. split; [reflexivity|discriminate]. Qed.

(* ================= 4. HashMap probe invariant ================= *)
(* Model of std/hashmap.nx: power-of-two slot table,
   triangular probing (slot += 1,2,3,... under mask,
   which visits every slot), rehash when live+tombstone
   occupancy would pass 1/2, and if a put probe runs
   past 64 slots (stride-clustered keys colliding in the
   low key_hash bits) mix flips once and the table
   rebuilds with an xor-fold finalizer h^(h>>33).
   Modelled here: a probe order (the sequence of slots a
   key visits; triangular probing makes it a permutation
   of the table -- that permutation fact is a hypothesis
   of the model, NOT proved here: partial), an occupied
   predicate (live or tombstone), and the load invariant
   2 * occupied <= capacity.
   Proved: under the load invariant a probe reaches an
   empty slot within occupied+1 steps, for ANY occupied
   set and ANY probe order -- in particular for
   adversarial keys all sharing one home slot.  The
   64-step fallback is a performance trigger, not a
   termination mechanism: after the flip the same bound
   holds under the new order, but no bound of 64 after
   the flip is proved (crafted keys could in principle
   cluster under the finalizer too; the finalizer's
   dispersion is measured, not proved: open). *)

Fixpoint count_true (f : nat -> bool) (l : list nat) : nat :=
  match l with
  | [] => 0%nat
  | x :: t => (if f x then S (count_true f t) else count_true f t)
  end.

Fixpoint first_empty_idx (f : nat -> bool) (l : list nat) : option nat :=
  match l with
  | [] => None
  | x :: t => if f x then option_map S (first_empty_idx f t)
              else Some 0%nat
  end.

(* Core pigeonhole step: if fewer slots are occupied
   than the order has entries, the first empty slot is
   at index <= occupied count.  No assumption on which
   slots are occupied: adversarial clustering is the
   worst case and it is included. *)
Lemma first_empty_bounded : forall f l,
  (count_true f l < length l)%nat ->
  exists i x, first_empty_idx f l = Some i /\
              (i <= count_true f l)%nat /\
              nth_error l i = Some x /\ f x = false.
Proof.
  intros f l. induction l as [|a t IH]; intro H; simpl in *.
  - lia.
  - destruct (f a) eqn:Ea.
    + destruct (IH ltac:(lia)) as [i [x [H1 [H2 [H3 H4]]]]].
      exists (S i), x. simpl.
      rewrite H1. simpl.
      split; [reflexivity|]. split; [lia|].
      split; [exact H3|exact H4].
    + exists 0%nat, a. simpl. rewrite Ea.
      split; [reflexivity|]. split; [lia|].
      split; reflexivity.
Qed.

Theorem hash_probe_bounded : forall (occupiedb : nat -> bool)
                                     (order : list nat) cap,
  length order = cap ->
  (0 < cap)%nat ->
  (2 * count_true occupiedb order <= cap)%nat ->
  exists i x, first_empty_idx occupiedb order = Some i /\
              (i <= count_true occupiedb order)%nat /\
              (2 * i <= cap)%nat /\
              nth_error order i = Some x /\ occupiedb x = false.
Proof.
  intros occupiedb order cap Hlen Hcap Hload.
  assert (Hlt : (count_true occupiedb order < length order)%nat) by lia.
  destruct (first_empty_bounded occupiedb order Hlt)
    as [i [x [H1 [H2 [H3 H4]]]]].
  exists i, x. split; [exact H1|]. split; [exact H2|].
  split; [lia|]. split; assumption.
Qed.

(* Adversarial keys: the bound quantifies over every
   occupied predicate and every probe order, so keys
   engineered to share a home slot (multiples of the
   capacity, stride-1024, aligned pointers) cannot make
   a probe run past occupied+1 steps while the load
   invariant holds.  Home-slot collision itself: *)
Theorem hash_stride_keys_collide : forall (k cap : nat),
  (0 < cap)%nat -> ((k * cap) mod cap = 0)%nat.
Proof.
  intros k cap Hcap. apply Nat.Div0.mod_mul.
Qed.

Theorem hash_probe_adversarial : forall (home : nat)
                                        (occupiedb : nat -> bool)
                                        (order : list nat) cap,
  length order = cap -> (0 < cap)%nat ->
  (2 * count_true occupiedb order <= cap)%nat ->
  exists i, first_empty_idx occupiedb order = Some i /\
            (i <= count_true occupiedb order)%nat.
Proof.
  intros home occupiedb order cap Hlen Hcap Hload.
  destruct (hash_probe_bounded occupiedb order cap Hlen Hcap Hload)
    as [i [x [H1 [H2 _]]]].
  exists i. split; assumption.
Qed.

(* Without the load invariant the bound fails, and a
   full table never terminates a probe: the invariant
   is load bearing, not decorative. *)
Theorem hash_full_table_no_empty : forall f l,
  (forall x, In x l -> f x = true) -> first_empty_idx f l = None.
Proof.
  intros f l. induction l as [|a t IH]; intro H; simpl.
  - reflexivity.
  - rewrite (H a (or_introl eq_refl)).
    rewrite IH by (intros x Hin; apply H; right; exact Hin).
    reflexivity.
Qed.

Theorem hash_load_bound_sharp :
  first_empty_idx (fun x => x <? 3)%nat [0;1;2;3]%nat = Some 3%nat /\
  ~ (2 * 3 <= 4)%nat.
Proof. split; [reflexivity|lia]. Qed.

(* Stride fallback dichotomy, mirroring probe_insert:
   a probe that would visit more than 64 slots signals
   (step > 64 at the terminating slot, i.e. first-empty
   index >= 64) and put flips mix and rebuilds; the
   rebuilt probe obeys the same occupied+1 bound under
   the new order.  Either way the put terminates with
   a bounded probe.  Note what is NOT claimed: that
   the post-flip probe is <= 64. *)
Definition probe_with_fallback (occupiedb occupiedb2 : nat -> bool)
                               (order order2 : list nat)
                               : bool * option nat :=
  match first_empty_idx occupiedb order with
  | Some i => if (i <? 64)%nat then (false, Some i)
              else (true, first_empty_idx occupiedb2 order2)
  | None => (true, first_empty_idx occupiedb2 order2)
  end.

Theorem hash_fallback_terminates_bounded :
  forall occupiedb occupiedb2 order order2 cap,
  length order = cap -> length order2 = cap -> (0 < cap)%nat ->
  (2 * count_true occupiedb order <= cap)%nat ->
  (2 * count_true occupiedb2 order2 <= cap)%nat ->
  exists flipped i,
    probe_with_fallback occupiedb occupiedb2 order order2 =
      (flipped, Some i) /\
    (flipped = false -> (i < 64)%nat) /\
    (flipped = true -> (i <= count_true occupiedb2 order2)%nat).
Proof.
  intros ob ob2 order order2 cap Hl1 Hl2 Hcap Hload1 Hload2.
  unfold probe_with_fallback.
  destruct (hash_probe_bounded ob order cap Hl1 Hcap Hload1)
    as [i [x [H1 [H2 _]]]].
  rewrite H1.
  destruct (i <? 64)%nat eqn:Ei.
  - apply Nat.ltb_lt in Ei.
    exists false, i. split; [reflexivity|].
    split; intro; [lia|congruence].
  - destruct (hash_probe_bounded ob2 order2 cap Hl2 Hcap Hload2)
      as [j [y [H3 [H4 _]]]].
    rewrite H3.
    exists true, j. split; [reflexivity|].
    split; intro; [congruence|exact H4].
Qed.

(* A concrete stride cluster triggers the fallback:
   100 keys sharing a home slot in a 256-slot table
   (load 100/256 <= 1/2, so termination was never in
   doubt) put the first empty slot at index 100 >= 64. *)
Theorem hash_stride_cluster_triggers_fallback :
  first_empty_idx (fun x => x <? 100)%nat (seq 0 256) = Some 100%nat.
Proof. reflexivity. Qed.

(* The xor-fold finalizer itself, as a definition; its
   dispersion on stride keys is differential-tested
   against the real HashMap, not proved here (open). *)
Definition xor_fold (h : Z) : Z := Z.lxor h (Z.shiftr h 33).

(* ================= 5. Borrowed element fields ================= *)
(* Model of v.at(i).field (item 9): the field is loaded
   from the bounds-checked element address without
   copying the whole element.  Generic over the element
   type and the projection, so nested v.at(i).inner.x
   is the same theorem with a composed projection.
   Borrowed load = copy-out field load under bounds;
   both panic (None) out of bounds.  The equality needs
   no mutation between address computation and load:
   if the element is replaced in between, the borrowed
   load sees the new value while an earlier copy does
   not (counterexample), and a view whose owner shrank
   below the captured index panics instead of reading
   stale memory. *)

Section BorrowedField.
Variable A : Type.
Variable default_a : A.
Variable proj : A -> Z.

Definition copy_field (v : list A) (i : Z) : option Z :=
  if (0 <=? i) && (i <? Z.of_nat (length v))
  then option_map proj (nth_error v (Z.to_nat i))
  else None.

Definition borrowed_field (v : list A) (i : Z) : option Z :=
  if (0 <=? i) && (i <? Z.of_nat (length v))
  then Some (proj (nth (Z.to_nat i) v default_a))
  else None.

Lemma nth_error_nth_eq : forall (l : list A) n a,
  nth_error l n = Some a -> nth n l default_a = a.
Proof.
  induction l as [|x t IH]; intros n a H; simpl in *.
  - destruct n; discriminate.
  - destruct n as [|n'].
    + injection H as H. exact H.
    + apply IH. exact H.
Qed.

Theorem borrowed_equals_copy : forall v i,
  borrowed_field v i = copy_field v i.
Proof.
  intros v i. unfold borrowed_field, copy_field.
  destruct ((0 <=? i) && (i <? Z.of_nat (length v))) eqn:E;
    [|reflexivity].
  apply andb_true_iff in E. destruct E as [E1 E2].
  apply Z.leb_le in E1. apply Z.ltb_lt in E2.
  destruct (nth_error_some_of_lt A v (Z.to_nat i)) as [a Ha].
  { rewrite <- (Nat2Z.id (length v)).
    apply Z2Nat.inj_lt; [lia|apply Nat2Z.is_nonneg|exact E2]. }
  rewrite Ha. simpl.
  rewrite (nth_error_nth_eq v (Z.to_nat i) a Ha).
  reflexivity.
Qed.

Theorem borrowed_in_bounds_some : forall v i,
  in_bounds i (Z.of_nat (length v)) ->
  exists z, borrowed_field v i = Some z /\ copy_field v i = Some z.
Proof.
  intros v i H. rewrite borrowed_equals_copy.
  unfold copy_field. destruct H as [H1 H2].
  assert (Hg : (0 <=? i) && (i <? Z.of_nat (length v)) = true).
  { apply andb_true_iff. split; [apply Z.leb_le|apply Z.ltb_lt]; assumption. }
  rewrite Hg.
  destruct (nth_error_some_of_lt A v (Z.to_nat i)) as [a Ha].
  { rewrite <- (Nat2Z.id (length v)).
    apply Z2Nat.inj_lt; [lia|apply Nat2Z.is_nonneg|exact H2]. }
  rewrite Ha. simpl. exists (proj a). split; reflexivity.
Qed.

Theorem borrowed_oob_panics : forall v i,
  ~ in_bounds i (Z.of_nat (length v)) ->
  borrowed_field v i = None /\ copy_field v i = None.
Proof.
  intros v i H. unfold borrowed_field, copy_field, in_bounds in *.
  destruct ((0 <=? i) && (i <? Z.of_nat (length v))) eqn:E.
  - apply andb_true_iff in E. destruct E as [E1 E2].
    apply Z.leb_le in E1. apply Z.ltb_lt in E2.
    exfalso. apply H. split; assumption.
  - split; reflexivity.
Qed.

(* No-mutation precondition: if the element at i (and
   the length) is unchanged, the borrowed field is
   unchanged.  Mutation at a different index is fine. *)
Fixpoint update_at (v : list A) (n : nat) (a : A) : list A :=
  match v, n with
  | [], _ => []
  | _ :: t, O => a :: t
  | x :: t, S n' => x :: update_at t n' a
  end.

Lemma length_update_at : forall v n a,
  length (update_at v n a) = length v.
Proof.
  induction v as [|x t IH]; intros n a; simpl.
  - reflexivity.
  - destruct n; simpl; [reflexivity|rewrite IH; reflexivity].
Qed.

Lemma nth_error_update_at_neq : forall v n m a,
  n <> m -> nth_error (update_at v n a) m = nth_error v m.
Proof.
  induction v as [|x t IH]; intros n m a Hneq; simpl.
  - destruct m; reflexivity.
  - destruct n as [|n'], m as [|m']; simpl.
    + exfalso. apply Hneq. reflexivity.
    + reflexivity.
    + reflexivity.
    + apply IH. lia.
Qed.

Lemma nth_error_update_at_eq : forall v n a,
  (n < length v)%nat -> nth_error (update_at v n a) n = Some a.
Proof.
  induction v as [|x t IH]; intros n a Hn; simpl in *.
  - lia.
  - destruct n as [|n']; simpl.
    + reflexivity.
    + apply IH. lia.
Qed.

Theorem borrowed_no_mutation : forall v v' i,
  length v' = length v ->
  nth_error v' (Z.to_nat i) = nth_error v (Z.to_nat i) ->
  borrowed_field v' i = borrowed_field v i.
Proof.
  intros v v' i Hlen Hnth.
  rewrite !borrowed_equals_copy. unfold copy_field.
  rewrite Hlen, Hnth. reflexivity.
Qed.

Theorem borrowed_mutation_elsewhere : forall v i j a,
  (0 <= i) -> Z.to_nat j <> Z.to_nat i ->
  borrowed_field (update_at v (Z.to_nat j) a) i = borrowed_field v i.
Proof.
  intros v i j a Hi Hneq. apply borrowed_no_mutation.
  - apply length_update_at.
  - apply nth_error_update_at_neq. exact Hneq.
Qed.

End BorrowedField.

(* Concrete element record, as in the item-9 tests:
   struct P { x: long long; y: long long; } *)
Record elem := mkElem { elem_x : Z; elem_y : Z }.

Theorem borrowed_field_xy : forall (v : list elem) i,
  borrowed_field elem (mkElem 0 0) elem_x v i =
    copy_field elem elem_x v i /\
  borrowed_field elem (mkElem 0 0) elem_y v i =
    copy_field elem elem_y v i.
Proof.
  intros v i. split; apply borrowed_equals_copy.
Qed.

(* Nested field v.at(i).inner.x: same theorem, composed
   projection. *)
Record elem_nested := mkElemNested { elem_inner : elem; elem_tag : Z }.

Theorem borrowed_field_nested : forall (v : list elem_nested) i,
  borrowed_field elem_nested (mkElemNested (mkElem 0 0) 0)
                 (fun e => elem_x (elem_inner e)) v i =
    copy_field elem_nested (fun e => elem_x (elem_inner e)) v i.
Proof.
  intros v i. apply borrowed_equals_copy.
Qed.

(* Mutation between copy and borrowed load: the copy
   keeps the old field, the borrowed load sees the new
   one.  Hence the no-mutation / immediate-load
   discipline (assignment through v.at(i).field is
   rejected, the borrow does not live across a mutation)
   is load bearing. *)
Theorem borrowed_mutation_counterexample :
  copy_field elem elem_x [mkElem 1 2] 0 = Some 1 /\
  borrowed_field elem (mkElem 0 0) elem_x
                 (update_at elem [mkElem 1 2] 0%nat (mkElem 9 9)) 0 =
    Some 9 /\
  borrowed_field elem (mkElem 0 0) elem_x
                 (update_at elem [mkElem 1 2] 0%nat (mkElem 9 9)) 0 <>
    copy_field elem elem_x [mkElem 1 2] 0.
Proof. split; [reflexivity|]. split; [reflexivity|discriminate]. Qed.

(* Stale view: index captured when length was 2, owner
   shrank to length 1; the view access panics (None)
   instead of reading the stale slot.  Likewise an
   index that was never in bounds panics. *)
Theorem borrowed_stale_shrink_panics :
  borrowed_field elem (mkElem 0 0) elem_x
                 [mkElem 10 0; mkElem 20 0] 1 = Some 20 /\
  borrowed_field elem (mkElem 0 0) elem_x [mkElem 10 0] 1 = None /\
  borrowed_field elem (mkElem 0 0) elem_x [mkElem 10 0] 5 = None /\
  borrowed_field elem (mkElem 0 0) elem_x [mkElem 10 0] (-1) = None.
Proof. split; [reflexivity|]. split; [reflexivity|].
       split; reflexivity. Qed.

(* ================= Assumptions audit ================= *)
Print Assumptions elide_sound.
Print Assumptions elide_sharp_no_shrink.
Print Assumptions elided_equals_checked.
Print Assumptions lane_add_wrapping.
Print Assumptions lane_mul_wrapping.
Print Assumptions vec_checked_some_iff.
Print Assumptions vec_checked_none_iff.
Print Assumptions lane_cmp_eq.
Print Assumptions mask_eq_all_iff.
Print Assumptions shuffle_lane.
Print Assumptions shuffle2_some.
Print Assumptions check_asm_sound.
Print Assumptions asm_allocation_respects.
Print Assumptions asm_memory_clobber_sound.
Print Assumptions hash_probe_bounded.
Print Assumptions hash_fallback_terminates_bounded.
Print Assumptions borrowed_equals_copy.
Print Assumptions borrowed_stale_shrink_panics.
