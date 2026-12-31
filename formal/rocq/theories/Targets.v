(* Item 25 tranche E: target/runtime model correspondence.
   Models, at the level of arithmetic outcomes and abstract
   state only:
   - WASM (item 16): the native i32.add/sub/mul instructions
     wrap; Nox checked arithmetic is preserved only because
     the frontend lowers to an overflow-flag intrinsic
     (llvm.sadd/ssub/smul.with.overflow, frontend_types.nx
     lower_binary) plus a guard branch to the panic block,
     or elides the guard under a range proof
     (arith_proven).  Division/remainder are guarded before
     the trapping instruction (zero, INT_MIN/-1).
   - SPIR-V kernel subset (item 21, tools/gpu_spirv.py):
     wrapping arithmetic and undefined division by zero are
     labelled divergences from CPU checked arithmetic, not
     correspondence; barrier()/shared memory discipline is
     compute-only, uniform (not inside if/else), workgroup
     scope (OpControlBarrier Workgroup/Workgroup,
     AcquireRelease|WorkgroupMemory).
   - Embedded narrow ints (item 19): checked arithmetic at
     the operand width with no C promotion (unsigned char
     250+10 traps, SEMANTICS S3), widening only by explicit
     checked cast; 64-bit div/rem rejected on tiny targets.
   - Windows/macOS seam (items 23/24): unavailable groups
     return -ENOSYS (-38) with no partial effect.
   This file does NOT prove the frontend emits these
   lowerings, that LLVM/wasm-ld/SPIR-V tools/drivers or
   hardware preserve them, or that every seam stub is in
   the unavailable set: those are trusted/test rows in
   evidence/formal-item25E-20261228.md.  No Admitted, no
   axioms; headline Print Assumptions at the end.
   SPDX-License-Identifier: MIT *)

Require Import ZArith.
Require Import List.
Require Import Bool.
Require Import Arith.
Require Import Lia.
Import ListNotations.
Open Scope Z_scope.
Require Import Nox.Core.

(* ---------- Width-generic ranges, wrapping, checked ops ----------
   Signed width is represented by its half bound h: the range
   is [-h, h), so h = 128 (i8), 32768 (i16), 2147483648 (i32).
   Unsigned width by its modulus m: [0, m), m = 256 (u8),
   65536 (u16), 4294967296 (u32). *)

Definition in_srange (h n : Z) : Prop := -h <= n < h.
Definition in_srangeb (h n : Z) : bool :=
  (-h <=? n) && (n <? h).
Definition in_urange (m n : Z) : Prop := 0 <= n < m.
Definition in_urangeb (m n : Z) : bool :=
  (0 <=? n) && (n <? m).

Lemma in_srangeb_true : forall h n,
  in_srangeb h n = true <-> in_srange h n.
Proof.
  intros h n. unfold in_srangeb, in_srange.
  rewrite andb_true_iff, Z.leb_le, Z.ltb_lt. tauto.
Qed.

Lemma in_urangeb_true : forall m n,
  in_urangeb m n = true <-> in_urange m n.
Proof.
  intros m n. unfold in_urangeb, in_urange.
  rewrite andb_true_iff, Z.leb_le, Z.ltb_lt. tauto.
Qed.

(* Target wrapping: what a bare wasm i32.add, a SPIR-V OpIAdd,
   or an explicit wrapping_add computes. *)
Definition wrap_s (h n : Z) : Z := ((n + h) mod (2 * h)) - h.
Definition wrap_u (m n : Z) : Z := n mod m.

Lemma wrap_s_in_range : forall h n, 0 < h ->
  in_srange h (wrap_s h n).
Proof.
  intros h n Hh. unfold wrap_s, in_srange.
  pose proof (Z.mod_pos_bound (n + h) (2 * h) ltac:(lia)). lia.
Qed.

Lemma wrap_s_id : forall h n, in_srange h n -> wrap_s h n = n.
Proof.
  intros h n [Hlo Hhi]. unfold wrap_s.
  rewrite Z.mod_small by lia. lia.
Qed.

Lemma wrap_u_in_range : forall m n, 0 < m ->
  in_urange m (wrap_u m n).
Proof.
  intros m n Hm. unfold wrap_u, in_urange.
  apply Z.mod_pos_bound. exact Hm.
Qed.

Lemma wrap_u_id : forall m n, in_urange m n -> wrap_u m n = n.
Proof.
  intros m n [Hlo Hhi]. unfold wrap_u.
  apply Z.mod_small. lia.
Qed.

(* Source semantics: checked at the operand width. *)
Definition source_checked_sbin (h : Z) (f : Z -> Z -> Z)
    (a b : Z) : outcome :=
  if in_srangeb h (f a b) then Done (VInt (f a b))
  else Panic POverflow.
Definition source_checked_ubin (m : Z) (f : Z -> Z -> Z)
    (a b : Z) : outcome :=
  if in_urangeb m (f a b) then Done (VInt (f a b))
  else Panic POverflow.

(* Target lowering: wrapping op + overflow flag + guard to
   the panic block.  The flag is the negation of the range
   test, exactly what *.with.overflow computes. *)
Definition target_checked_sbin (h : Z) (f : Z -> Z -> Z)
    (a b : Z) : outcome :=
  if negb (in_srangeb h (f a b)) then Panic POverflow
  else Done (VInt (wrap_s h (f a b))).
Definition target_checked_ubin (m : Z) (f : Z -> Z -> Z)
    (a b : Z) : outcome :=
  if negb (in_urangeb m (f a b)) then Panic POverflow
  else Done (VInt (wrap_u m (f a b))).

Theorem target_checked_sbin_eq_source : forall h f a b,
  target_checked_sbin h f a b = source_checked_sbin h f a b.
Proof.
  intros h f a b. unfold target_checked_sbin,
    source_checked_sbin.
  destruct (in_srangeb h (f a b)) eqn:E; simpl.
  - apply in_srangeb_true in E. rewrite wrap_s_id by exact E.
    reflexivity.
  - reflexivity.
Qed.

Theorem target_checked_ubin_eq_source : forall m f a b,
  target_checked_ubin m f a b = source_checked_ubin m f a b.
Proof.
  intros m f a b. unfold target_checked_ubin,
    source_checked_ubin.
  destruct (in_urangeb m (f a b)) eqn:E; simpl.
  - apply in_urangeb_true in E. rewrite wrap_u_id by exact E.
    reflexivity.
  - reflexivity.
Qed.

(* Guard elision (arith_proven) is sound only under its
   range proof: in range, the bare wrapping op already
   equals the checked result. *)
Theorem plain_wrap_eq_checked_of_in_range : forall h f a b,
  in_srange h (f a b) ->
  Done (VInt (wrap_s h (f a b))) = source_checked_sbin h f a b.
Proof.
  intros h f a b H. unfold source_checked_sbin.
  apply in_srangeb_true in H. rewrite H.
  rewrite wrap_s_id by (apply in_srangeb_true; exact H).
  reflexivity.
Qed.

(* ---------- Division quotient bound (all widths) ---------- *)

Lemma quot_abs_le : forall a b, b <> 0 ->
  Z.abs (Z.quot a b) <= Z.abs a.
Proof.
  intros a b Hb.
  rewrite <- (Z.quot_abs a b Hb).
  apply Z.quot_le_upper_bound.
  - apply Z.abs_pos. exact Hb.
  - assert (1 <= Z.abs b) by (apply Z.abs_pos in Hb; lia).
    assert (0 <= Z.abs a) by apply Z.abs_nonneg.
    nia.
Qed.

(* The only in-range signed division whose quotient leaves
   the range is (-h)/(-1); every other quotient is in range.
   This is what makes the frontend's two guards (zero,
   min/-1) sufficient, with no post-division range check. *)
Theorem quot_in_srange : forall h a b,
  0 < h -> in_srange h a -> in_srange h b -> b <> 0 ->
  ~ (a = -h /\ b = -1) -> in_srange h (Z.quot a b).
Proof.
  intros h a b Hh Ha Hb Hb0 Hex.
  unfold in_srange in *.
  pose proof (quot_abs_le a b Hb0) as Hle.
  assert (Habsa : Z.abs a <= h).
  { destruct (Z.abs_spec a) as [[_ H1]|[_ H1]]; lia. }
  assert (Hq : -h <= Z.quot a b <= h).
  { destruct (Z.abs_spec (Z.quot a b)) as [[_ H1]|[_ H1]];
      lia. }
  split; [lia|].
  destruct (Z.eq_dec (Z.quot a b) h) as [Heq|Hne]; [|lia].
  exfalso. apply Hex.
  assert (Habsq : Z.abs (Z.quot a b) = h)
    by (rewrite Heq; apply Z.abs_eq; lia).
  assert (Haabs : Z.abs a = h) by lia.
  assert (Ha' : a = -h).
  { destruct (Z.abs_spec a) as [[_ H1]|[_ H1]]; lia. }
  subst a. split; [reflexivity|].
  pose proof (Z.quot_rem (-h) b Hb0) as Hid.
  rewrite Heq in Hid.
  assert (Hrem : Z.abs (Z.rem (-h) b) < Z.abs b).
  { apply Z.rem_bound_abs. exact Hb0. }
  assert (Hbabs : Z.abs b <= h).
  { destruct (Z.abs_spec b) as [[_ H1]|[_ H1]]; lia. }
  assert (Hrlo : - Z.abs b < Z.rem (-h) b).
  { destruct (Z.abs_spec (Z.rem (-h) b)) as [[_ H1]|[_ H1]];
      lia. }
  destruct (Z_le_gt_dec 1 b) as [Hbge|Hblt].
  - exfalso.
    assert (Hhint : 0 <= (b - 1) * h)
      by (apply Z.mul_nonneg_nonneg; lia). nia.
  - destruct (Z.eq_dec b (-1)) as [->|Hbne]; [reflexivity|].
    exfalso.
    assert (Hhint : 0 <= (-2 - b) * h)
      by (apply Z.mul_nonneg_nonneg; lia). nia.
Qed.

(* ---------- WASM i32/u32 correspondence (item 16) ---------- *)

Definition h32 : Z := 2147483648.
Definition m32 : Z := 4294967296.

Lemma in_srangeb_h32 : forall n,
  in_srangeb h32 n = in_i32b n.
Proof.
  intro n. unfold in_srangeb, in_i32b, h32,
    i32_min, i32_max.
  destruct (Z.leb_spec (-2147483648) n);
  destruct (Z.ltb_spec n 2147483648);
  destruct (Z.leb_spec n 2147483647); simpl; try reflexivity;
  lia.
Qed.

(* The overflow-flag lowering at i32 is exactly the Core
   checked operation, for every operand pair. *)
Theorem wasm_checked_bin_eq_core : forall f a b,
  target_checked_sbin h32 f a b = checked_bin f a b.
Proof.
  intros f a b. unfold target_checked_sbin, checked_bin.
  rewrite in_srangeb_h32.
  destruct (in_i32b (f a b)) eqn:E; simpl.
  - apply in_i32b_true in E. unfold in_i32, i32_min, i32_max in E.
    rewrite wrap_s_id by (unfold in_srange, h32; lia).
    reflexivity.
  - reflexivity.
Qed.

Theorem wasm_checked_add_eq_core : forall a b,
  target_checked_sbin h32 Z.add a b = checked_add a b.
Proof. intros. apply wasm_checked_bin_eq_core. Qed.

Theorem wasm_checked_sub_eq_core : forall a b,
  target_checked_sbin h32 Z.sub a b = checked_sub a b.
Proof. intros. apply wasm_checked_bin_eq_core. Qed.

Theorem wasm_checked_mul_eq_core : forall a b,
  target_checked_sbin h32 Z.mul a b = checked_mul a b.
Proof. intros. apply wasm_checked_bin_eq_core. Qed.

(* Bare wasm i32.add wraps: without the flag+guard it is a
   different semantics.  This is the counterexample the
   lowering exists to prevent. *)
Definition wasm_wrap_add (a b : Z) : Z := wrap_s h32 (a + b).

Theorem wasm_wrap_add_wraps : wasm_wrap_add i32_max 1 = i32_min.
Proof. reflexivity. Qed.

Theorem wasm_checked_add_traps_max :
  target_checked_sbin h32 Z.add i32_max 1 = Panic POverflow.
Proof. reflexivity. Qed.

Theorem wasm_wrap_ne_checked :
  exists a b, Done (VInt (wasm_wrap_add a b)) <>
              target_checked_sbin h32 Z.add a b.
Proof.
  exists i32_max, 1. rewrite wasm_wrap_add_wraps,
    wasm_checked_add_traps_max. discriminate.
Qed.

(* Unsigned i32 (wasm has one i32 type; signedness is in the
   instruction/flag choice, uadd.with.overflow here). *)
Theorem wasm_u32_wrap_wraps :
  wrap_u m32 (4294967295 + 1) = 0.
Proof. reflexivity. Qed.

Theorem wasm_u32_checked_traps :
  target_checked_ubin m32 Z.add 4294967295 1 = Panic POverflow.
Proof. reflexivity. Qed.

(* Division: raw wasm i32.div_s/rem_s trap on b = 0 and on
   INT_MIN/-1, but a wasm trap is not the Nox panic shape
   (message + proc_exit 101).  The frontend therefore guards
   both cases before the instruction; the model is that
   guard sequence. *)
Definition wasm_div_traps (a b : Z) : bool :=
  (b =? 0) || ((a =? i32_min) && (b =? -1)).

Definition wasm_checked_div (a b : Z) : outcome :=
  if b =? 0 then Panic PDivByZero
  else if (a =? i32_min) && (b =? -1) then Panic PDivOverflow
  else Done (VInt (Z.quot a b)).

Definition wasm_checked_rem (a b : Z) : outcome :=
  if b =? 0 then Panic PDivByZero
  else if (a =? i32_min) && (b =? -1) then Panic PDivOverflow
  else Done (VInt (Z.rem a b)).

Theorem wasm_guards_cover_raw_trap : forall a b,
  wasm_div_traps a b = true <->
  (b = 0 \/ (a = i32_min /\ b = -1)).
Proof.
  intros a b. unfold wasm_div_traps.
  rewrite orb_true_iff, andb_true_iff,
    !Z.eqb_eq. tauto.
Qed.

Theorem wasm_checked_div_eq_core : forall a b,
  in_i32 a -> in_i32 b -> wasm_checked_div a b = checked_div a b.
Proof.
  intros a b Ha Hb. unfold wasm_checked_div, checked_div.
  destruct (Z.eq_dec b 0) as [->|Hb0].
  - reflexivity.
  - assert (Hbeq : (b =? 0) = false)
      by (apply Z.eqb_neq; exact Hb0). rewrite Hbeq.
    destruct ((a =? i32_min) && (b =? -1)) eqn:Eg.
    + apply andb_true_iff in Eg. destruct Eg as [E1 E2].
      apply Z.eqb_eq in E1. apply Z.eqb_eq in E2.
      subst a b. reflexivity.
    + assert (Hq : in_i32 (Z.quot a b)).
      { unfold in_i32, i32_min, i32_max in *.
        assert (H := quot_in_srange h32 a b ltac:(unfold h32; lia)
          ltac:(unfold in_srange, h32; lia)
          ltac:(unfold in_srange, h32; lia) Hb0).
        assert (Hex : ~ (a = -h32 /\ b = -1)).
        { intros [E1 E2]. unfold h32, i32_min in *.
          rewrite E1, E2 in Eg. simpl in Eg. discriminate. }
        specialize (H Hex). unfold in_srange, h32 in H. lia. }
      apply in_i32b_true in Hq. rewrite Hq. reflexivity.
Qed.

Theorem wasm_checked_rem_eq_core : forall a b,
  in_i32 a -> in_i32 b -> wasm_checked_rem a b = checked_rem a b.
Proof.
  intros a b Ha Hb. unfold wasm_checked_rem, checked_rem.
  destruct (Z.eq_dec b 0) as [->|Hb0].
  - reflexivity.
  - assert (Hbeq : (b =? 0) = false)
      by (apply Z.eqb_neq; exact Hb0). rewrite Hbeq.
    destruct ((a =? i32_min) && (b =? -1)) eqn:Eg.
    + apply andb_true_iff in Eg. destruct Eg as [E1 E2].
      apply Z.eqb_eq in E1. apply Z.eqb_eq in E2.
      subst a b. reflexivity.
    + assert (Hq : in_i32 (Z.quot a b)).
      { unfold in_i32, i32_min, i32_max in *.
        assert (H := quot_in_srange h32 a b ltac:(unfold h32; lia)
          ltac:(unfold in_srange, h32; lia)
          ltac:(unfold in_srange, h32; lia) Hb0).
        assert (Hex : ~ (a = -h32 /\ b = -1)).
        { intros [E1 E2]. unfold h32, i32_min in *.
          rewrite E1, E2 in Eg. simpl in Eg. discriminate. }
        specialize (H Hex). unfold in_srange, h32 in H. lia. }
      apply in_i32b_true in Hq. rewrite Hq. reflexivity.
Qed.

(* Panic shape: same exit code on wasm (proc_exit) and
   native; only the backtrace line differs (labelled). *)
Definition outcome_exit (o : outcome) : Z :=
  match o with Done _ => 0 | Panic _ => 101 end.

Theorem wasm_panic_exit_101 : forall r,
  outcome_exit (Panic r) = 101.
Proof. intro r. reflexivity. Qed.

(* ---------- SPIR-V kernel subset (item 21) ----------
   Arithmetic here wraps by design and division by zero is
   undefined: these are divergences from CPU Nox, proved as
   divergences so they cannot be read as correspondence. *)

Definition spirv_add (a b : Z) : Z := wrap_s h32 (a + b).
Definition spirv_sub (a b : Z) : Z := wrap_s h32 (a - b).
Definition spirv_mul (a b : Z) : Z := wrap_s h32 (a * b).
Definition spirv_uadd (a b : Z) : Z := wrap_u m32 (a + b).

Theorem spirv_add_wraps : spirv_add i32_max 1 = i32_min.
Proof. reflexivity. Qed.

Theorem spirv_add_ne_checked_on_overflow :
  exists a b, Done (VInt (spirv_add a b)) <> checked_add a b.
Proof.
  exists i32_max, 1. rewrite spirv_add_wraps.
  unfold checked_add, checked_bin, i32_max, i32_min.
  simpl. discriminate.
Qed.

(* Agreement holds exactly in range, which is the condition
   kernel authors must establish themselves (no guard is
   emitted for them). *)
Theorem spirv_add_agrees_in_range : forall a b,
  in_srange h32 (a + b) ->
  Done (VInt (spirv_add a b)) = checked_add a b.
Proof.
  intros a b H. unfold spirv_add, checked_add.
  rewrite <- wasm_checked_add_eq_core.
  rewrite target_checked_sbin_eq_source.
  apply plain_wrap_eq_checked_of_in_range. exact H.
Qed.

(* Undefined division: modelled as no result (None), never
   as a panic.  CPU checked_div panics on exactly these
   inputs, so the two semantics differ there by design. *)
Definition spirv_div (a b : Z) : option Z :=
  if wasm_div_traps a b then None else Some (Z.quot a b).

Theorem spirv_div_undefined_zero : forall a,
  spirv_div a 0 = None.
Proof. intro a. reflexivity. Qed.

Theorem spirv_div_undefined_intmin :
  spirv_div i32_min (-1) = None.
Proof. reflexivity. Qed.

Theorem spirv_div_defined : forall a b,
  b <> 0 -> ~ (a = i32_min /\ b = -1) ->
  spirv_div a b = Some (Z.quot a b).
Proof.
  intros a b Hb Hex. unfold spirv_div.
  destruct (wasm_div_traps a b) eqn:E; [|reflexivity].
  apply wasm_guards_cover_raw_trap in E.
  destruct E as [E|[E1 E2]].
  - exfalso. apply Hb. exact E.
  - exfalso. apply Hex. split; assumption.
Qed.

Theorem spirv_div_diverges_from_checked :
  spirv_div 1 0 = None /\ checked_div 1 0 = Panic PDivByZero.
Proof. split; reflexivity. Qed.

(* Barrier/shared discipline, mirroring gen_barrier and the
   shared-declaration rules in tools/gpu_spirv.py. *)
Inductive shader_kind : Type := KCompute | KVertex | KFragment.

Definition barrier_allowed (k : shader_kind) (if_depth : nat)
    : bool :=
  match k with
  | KCompute => Nat.eqb if_depth 0%nat
  | _ => false
  end.

Theorem barrier_allowed_iff : forall k d,
  barrier_allowed k d = true <-> k = KCompute /\ d = 0%nat.
Proof.
  intros k d. destruct k; simpl.
  - rewrite Nat.eqb_eq. split.
    + intro H. split; [reflexivity|exact H].
    + intros [_ H]. exact H.
  - split; [discriminate|intros [H _]; discriminate].
  - split; [discriminate|intros [H _]; discriminate].
Qed.

Definition shared_decl_allowed (k : shader_kind)
    (direct_child : bool) : bool :=
  match k with KCompute => direct_child | _ => false end.

Theorem shared_decl_allowed_iff : forall k dc,
  shared_decl_allowed k dc = true <->
  k = KCompute /\ dc = true.
Proof.
  intros k dc. destruct k; simpl.
  - split.
    + intro H. split; [reflexivity|exact H].
    + intros [_ H]. exact H.
  - split; [discriminate|intros [H _]; discriminate].
  - split; [discriminate|intros [H _]; discriminate].
Qed.

(* OpControlBarrier operands emitted by gen_barrier:
   execution scope Workgroup (2), memory scope Workgroup
   (2), semantics AcquireRelease (0x8) | WorkgroupMemory
   (0x100) = 264. *)
Definition spirv_scope_workgroup : Z := 2.
Definition spirv_barrier_semantics : Z := 264.

Theorem spirv_barrier_semantics_bits :
  spirv_barrier_semantics = 8 + 256 /\
  Z.land spirv_barrier_semantics 8 = 8 /\
  Z.land spirv_barrier_semantics 256 = 256.
Proof. repeat split; reflexivity. Qed.

(* Abstract workgroup state: this workgroup's shared memory,
   another workgroup's shared memory, and the storage-buffer
   (global) memory.  A workgroup barrier orders the first
   and touches neither of the others, which is the labelled
   scope limit in GPU.md. *)
Inductive wg_phase : Type := BeforeBarrier | AfterBarrier.

Record wg_state : Type := {
  wg_phase_of : wg_phase;
  wg_shared : nat -> Z;
  wg_other_shared : nat -> Z;
  wg_global : nat -> Z
}.

Definition upd (s : nat -> Z) (i : nat) (v : Z) : nat -> Z :=
  fun j => if Nat.eq_dec j i then v else s j.

Theorem upd_same : forall s i v, upd s i v i = v.
Proof.
  intros s i v. unfold upd.
  destruct (Nat.eq_dec i i); congruence.
Qed.

Theorem upd_other : forall s i j v, j <> i ->
  upd s i v j = s j.
Proof.
  intros s i j v H. unfold upd.
  destruct (Nat.eq_dec j i); congruence.
Qed.

(* Disjoint-slot writes commute (pointwise): the race-free
   write phase of a reduction/stencil kernel.  Same-slot
   writes do not commute: last writer wins, so same-slot
   concurrent writes are the author's race to avoid; the
   generator emits no atomics to save them. *)
Theorem upd_disjoint_commute : forall s i j v w k,
  i <> j -> upd (upd s i v) j w k = upd (upd s j w) i v k.
Proof.
  intros s i j v w k Hij. unfold upd.
  destruct (Nat.eq_dec k j), (Nat.eq_dec k i);
    try congruence; reflexivity.
Qed.

Theorem upd_same_slot_last_wins : forall s i v w,
  upd (upd s i v) i w i = w.
Proof. intros. apply upd_same. Qed.

Definition wg_write (s : wg_state) (i : nat) (v : Z)
    : wg_state :=
  {| wg_phase_of := wg_phase_of s;
     wg_shared := upd (wg_shared s) i v;
     wg_other_shared := wg_other_shared s;
     wg_global := wg_global s |}.

Definition wg_barrier (s : wg_state) : wg_state :=
  {| wg_phase_of := AfterBarrier;
     wg_shared := wg_shared s;
     wg_other_shared := wg_other_shared s;
     wg_global := wg_global s |}.

(* Reads are disciplined: no shared read is modelled before
   the barrier (on hardware it would be a race/stale read,
   which is exactly what the barrier requirement excludes). *)
Definition wg_read (s : wg_state) (i : nat) : option Z :=
  match wg_phase_of s with
  | BeforeBarrier => None
  | AfterBarrier => Some (wg_shared s i)
  end.

Theorem wg_read_before_barrier_none : forall s i,
  wg_phase_of s = BeforeBarrier -> wg_read s i = None.
Proof. intros s i H. unfold wg_read. rewrite H. reflexivity. Qed.

Theorem wg_barrier_preserves_memory : forall s,
  wg_shared (wg_barrier s) = wg_shared s /\
  wg_other_shared (wg_barrier s) = wg_other_shared s /\
  wg_global (wg_barrier s) = wg_global s.
Proof. intro s. repeat split; reflexivity. Qed.

(* Visibility: a value written before the barrier is the
   value read after it, at the same slot and at a neighbour
   slot written by another invocation (stencil halo). *)
Theorem wg_barrier_visibility : forall s i v,
  wg_read (wg_barrier (wg_write s i v)) i = Some v.
Proof.
  intros s i v. unfold wg_read, wg_barrier, wg_write.
  simpl. rewrite upd_same. reflexivity.
Qed.

Theorem wg_barrier_neighbour_visibility : forall s f i,
  wg_read (wg_barrier
    {| wg_phase_of := BeforeBarrier;
       wg_shared := f;
       wg_other_shared := wg_other_shared s;
       wg_global := wg_global s |}) (S i) = Some (f (S i)).
Proof. intros s f i. reflexivity. Qed.

(* Scope limit: the barrier makes nothing visible across
   workgroups and does not order storage-buffer writes. *)
Theorem wg_barrier_no_cross_workgroup : forall s i,
  wg_other_shared (wg_barrier s) i = wg_other_shared s i /\
  wg_global (wg_barrier s) i = wg_global s i.
Proof. intros s i. split; reflexivity. Qed.

(* ---------- Embedded narrow ints (item 19) ----------
   Checked at the operand width, no promotion.  The target
   lowering is the same overflow-flag shape as wasm, at
   i8/i16/u8/u16 (llvm.*.with.overflow.i8/.i16), so
   target_checked_*_eq_source above is the correspondence;
   the theorems below pin the narrow-width consequences. *)

Theorem embedded_i8_add_traps :
  source_checked_sbin 128 Z.add 127 1 = Panic POverflow.
Proof. reflexivity. Qed.

Theorem embedded_i16_add_traps :
  source_checked_sbin 32768 Z.add 32767 1 = Panic POverflow.
Proof. reflexivity. Qed.

Theorem embedded_u8_add_traps_no_promotion :
  source_checked_ubin 256 Z.add 250 10 = Panic POverflow.
Proof. reflexivity. Qed.

Theorem embedded_u16_add_traps :
  source_checked_ubin 65536 Z.add 65535 1 = Panic POverflow.
Proof. reflexivity. Qed.

Theorem embedded_u8_mul_traps :
  source_checked_ubin 256 Z.mul 16 16 = Panic POverflow.
Proof. reflexivity. Qed.

Theorem embedded_in_range_exact :
  source_checked_sbin 128 Z.add 100 27 = Done (VInt 127) /\
  source_checked_ubin 256 Z.sub 10 10 = Done (VInt 0).
Proof. split; reflexivity. Qed.

(* The C-promotion counterexample stated as such: the sum
   fits u32 (where C would compute 260) and still traps. *)
Theorem embedded_no_promotion_counterexample :
  in_urange 256 250 /\ in_urange 256 10 /\
  in_urange m32 (250 + 10) /\
  source_checked_ubin 256 Z.add 250 10 = Panic POverflow.
Proof.
  unfold in_urange, m32. repeat split; try lia; reflexivity.
Qed.

(* Widening preserves the value and the range; narrowing is
   a checked cast that traps out of range. *)
Theorem in_srange_mono : forall h h' n,
  h <= h' -> in_srange h n -> in_srange h' n.
Proof. intros h h' n H [Hlo Hhi]. unfold in_srange. lia. Qed.

Theorem in_urange_mono : forall m m' n,
  m <= m' -> in_urange m n -> in_urange m' n.
Proof. intros m m' n H [Hlo Hhi]. unfold in_urange. lia. Qed.

Definition checked_cast_s (h n : Z) : outcome :=
  if in_srangeb h n then Done (VInt n) else Panic POverflow.
Definition checked_cast_u (m n : Z) : outcome :=
  if in_urangeb m n then Done (VInt n) else Panic POverflow.

Theorem checked_cast_s_correct : forall h n,
  (in_srange h n -> checked_cast_s h n = Done (VInt n)) /\
  (~ in_srange h n -> checked_cast_s h n = Panic POverflow).
Proof.
  intros h n. unfold checked_cast_s. split; intro H.
  - apply in_srangeb_true in H. rewrite H. reflexivity.
  - destruct (in_srangeb h n) eqn:E; [|reflexivity].
    apply in_srangeb_true in E. contradiction.
Qed.

Theorem checked_cast_u_correct : forall m n,
  (in_urange m n -> checked_cast_u m n = Done (VInt n)) /\
  (~ in_urange m n -> checked_cast_u m n = Panic POverflow).
Proof.
  intros m n. unfold checked_cast_u. split; intro H.
  - apply in_urangeb_true in H. rewrite H. reflexivity.
  - destruct (in_urangeb m n) eqn:E; [|reflexivity].
    apply in_urangeb_true in E. contradiction.
Qed.

Theorem embedded_cast_u8_300_traps :
  checked_cast_u 256 300 = Panic POverflow.
Proof. reflexivity. Qed.

Theorem embedded_cast_i8_neg129_traps :
  checked_cast_s 128 (-129) = Panic POverflow.
Proof. reflexivity. Qed.

(* Narrow multiplication widened to i32/u32 cannot overflow
   the wide type: the checked narrow result, when it
   exists, is the exact wide product; the trap is purely
   the narrow range test. *)
Theorem embedded_i16_mul_fits_i32 : forall a b,
  in_srange 32768 a -> in_srange 32768 b ->
  in_srange h32 (a * b).
Proof.
  intros a b [Ha1 Ha2] [Hb1 Hb2].
  unfold in_srange, h32 in *.
  assert (H1 : 0 <= (32768 - a) * (32768 - b))
    by (apply Z.mul_nonneg_nonneg; lia).
  assert (H2 : 0 <= (a + 32768) * (b + 32768))
    by (apply Z.mul_nonneg_nonneg; lia).
  assert (H3 : 0 <= (32768 - a) * (b + 32768))
    by (apply Z.mul_nonneg_nonneg; lia).
  assert (H4 : 0 <= (a + 32768) * (32768 - b))
    by (apply Z.mul_nonneg_nonneg; lia).
  nia.
Qed.

Theorem embedded_u16_mul_fits_u32 : forall a b,
  in_urange 65536 a -> in_urange 65536 b ->
  in_urange m32 (a * b).
Proof.
  intros a b [Ha1 Ha2] [Hb1 Hb2].
  unfold in_urange, m32 in *.
  assert (H1 : 0 <= (65535 - a) * (65535 - b))
    by (apply Z.mul_nonneg_nonneg; lia).
  assert (H2 : 0 <= a * b)
    by (apply Z.mul_nonneg_nonneg; lia).
  nia.
Qed.

(* Narrow signed division: same two guards at narrow width. *)
Definition checked_sdiv (h a b : Z) : outcome :=
  if b =? 0 then Panic PDivByZero
  else if (a =? -h) && (b =? -1) then Panic PDivOverflow
  else Done (VInt (Z.quot a b)).

Theorem checked_sdiv_correct : forall h a b,
  0 < h -> in_srange h a -> in_srange h b -> b <> 0 ->
  ~ (a = -h /\ b = -1) ->
  checked_sdiv h a b = Done (VInt (Z.quot a b)) /\
  in_srange h (Z.quot a b).
Proof.
  intros h a b Hh Ha Hb Hb0 Hex. split.
  - unfold checked_sdiv.
    assert (Hbeq : (b =? 0) = false)
      by (apply Z.eqb_neq; exact Hb0). rewrite Hbeq.
    destruct ((a =? -h) && (b =? -1)) eqn:Eg; [|reflexivity].
    apply andb_true_iff in Eg. destruct Eg as [E1 E2].
    apply Z.eqb_eq in E1. apply Z.eqb_eq in E2.
    exfalso. apply Hex. split; assumption.
  - apply quot_in_srange; assumption.
Qed.

Theorem embedded_i8_div_intmin_traps :
  checked_sdiv 128 (-128) (-1) = Panic PDivOverflow.
Proof. reflexivity. Qed.

Theorem embedded_i8_div_zero_traps : forall a,
  checked_sdiv 128 a 0 = Panic PDivByZero.
Proof. intro a. reflexivity. Qed.

(* Explicit wrapping is the only wrapping: it agrees with
   checked in range and differs exactly on overflow, so a
   tick counter using wrapping_add is a labelled choice,
   never the default. *)
Theorem wrapping_sbin_agrees_in_range : forall h f a b,
  in_srange h (f a b) ->
  Done (VInt (wrap_s h (f a b))) = source_checked_sbin h f a b.
Proof. intros. apply plain_wrap_eq_checked_of_in_range. assumption. Qed.

Theorem wrapping_sbin_differs_on_overflow :
  exists h f a b, 0 < h /\
    Done (VInt (wrap_s h (f a b))) <> source_checked_sbin h f a b.
Proof.
  exists 128, Z.add, 127, 1. split; [lia|].
  rewrite embedded_i8_add_traps. simpl. discriminate.
Qed.

(* Tiny targets reject 64-bit div/rem at compile time
   (frontend_types.nx: no __divdi3-class libcall linked);
   checked add/sub/mul stay.  Model of the rejection
   predicate only; that the frontend applies it is test
   evidence (tests/item19_targets.py). *)
Definition tiny_div_allowed (width : nat) : bool :=
  negb (Nat.eqb width 64%nat).

Theorem tiny_div_allowed_iff : forall w,
  tiny_div_allowed w = true <-> w <> 64%nat.
Proof.
  intro w. unfold tiny_div_allowed.
  destruct (Nat.eq_dec w 64%nat) as [->|Hne].
  - simpl. split; [discriminate|intro H; congruence].
  - assert (Nat.eqb w 64%nat = false)
      by (apply Nat.eqb_neq; exact Hne).
    rewrite H. simpl. split; [intros _; exact Hne|reflexivity].
Qed.

Theorem tiny_div_widths :
  tiny_div_allowed 8%nat = true /\
  tiny_div_allowed 16%nat = true /\
  tiny_div_allowed 32%nat = true /\
  tiny_div_allowed 64%nat = false.
Proof. repeat split; reflexivity. Qed.

(* Embedded panic is halt, never a value: an overflowing
   checked op produces no Done result to continue with. *)
Theorem embedded_overflow_no_value : forall h f a b,
  ~ in_srange h (f a b) ->
  forall v, source_checked_sbin h f a b <> Done v.
Proof.
  intros h f a b H v. unfold source_checked_sbin.
  destruct (in_srangeb h (f a b)) eqn:E.
  - apply in_srangeb_true in E. contradiction.
  - discriminate.
Qed.

(* ---------- Windows/macOS ENOSYS seam (items 23/24) ----------
   Unavailable seam groups (Windows TLS/sqlite/compression/
   async/subprocess stubs, macOS TLS/X.509/EC and async
   stubs) return -ENOSYS.  The contract modelled: exact
   code -38, and no partial effect -- staged input not
   consumed, output buffer untouched, no handle allocated
   or freed.  Which functions are in the unavailable set is
   a source-scan/test fact, not proved here; the labelled
   exceptions returning -1/0.0/NULL (alloc counters,
   ssl_last_verify, sqlite_column_double, panic_task_name)
   are outside this contract. *)

Definition enosys_code : Z := 38.
Definition enosys_ret : Z := -38.

Record seam_state : Type := {
  seam_staged : list Z;
  seam_out : list Z;
  seam_handles : list Z
}.

Definition enosys_call (s : seam_state) : Z * seam_state :=
  (enosys_ret, s).

Theorem enosys_call_contract : forall s,
  fst (enosys_call s) = -38 /\ snd (enosys_call s) = s.
Proof. intro s. split; reflexivity. Qed.

Theorem enosys_no_partial_effect : forall s,
  seam_staged (snd (enosys_call s)) = seam_staged s /\
  seam_out (snd (enosys_call s)) = seam_out s /\
  seam_handles (snd (enosys_call s)) = seam_handles s.
Proof. intro s. repeat split; reflexivity. Qed.

Theorem enosys_ret_is_neg_enosys : enosys_ret = - enosys_code.
Proof. reflexivity. Qed.

(* -38 is distinguishable from success (0) and from the
   -1 sentinel used by the labelled exception functions, so
   a caller checking the code cannot confuse unavailable
   with either. *)
Theorem enosys_ret_distinct : enosys_ret <> 0 /\ enosys_ret <> -1.
Proof. split; discriminate. Qed.

(* Repeated unavailable calls: every return is -38 and the
   state after any number of them is the initial state.
   No accumulation of partial effects is possible. *)
Fixpoint enosys_calls (n : nat) (s : seam_state)
    : list Z * seam_state :=
  match n with
  | O => ([], s)
  | S n' => let (rets, s') := enosys_calls n' s in
            (enosys_ret :: rets, s')
  end.

Theorem enosys_calls_contract : forall n s,
  enosys_calls n s = (repeat enosys_ret n, s).
Proof.
  induction n as [|n IH]; intro s; simpl.
  - reflexivity.
  - rewrite IH. reflexivity.
Qed.

Inductive platform : Type := PWindows | PMacOS | PLinux.

(* Availability is per (platform, group) and is an input to
   the model, supplied by the source scan in the evidence:
   e.g. TLS is unavailable on both Windows and macOS,
   async fibers on both, sqlite/compression on Windows
   only.  The theorem is conditional on that input. *)
Definition seam_call_unavailable (p : platform)
    (s : seam_state) : Z * seam_state :=
  match p with
  | PWindows | PMacOS => enosys_call s
  | PLinux => enosys_call s
  end.

Theorem seam_unavailable_contract : forall p s,
  p = PWindows \/ p = PMacOS ->
  fst (seam_call_unavailable p s) = -38 /\
  snd (seam_call_unavailable p s) = s.
Proof.
  intros p s [-> | ->]; split; reflexivity.
Qed.

(* available() probes: the stub returns -38 and the caller
   reads exactly that as unavailable (brotli/zstd/argon2
   probes on Windows). *)
Definition available_probe (avail : bool) : Z :=
  if avail then 1 else enosys_ret.
Definition probe_reads_unavailable (r : Z) : bool := r =? -38.

Theorem probe_unavailable_iff : forall avail,
  probe_reads_unavailable (available_probe avail) = true <->
  avail = false.
Proof.
  intro avail. destruct avail; simpl; split; intro H;
    try reflexivity; discriminate.
Qed.

(* ---------- Assumptions ---------- *)

Print Assumptions target_checked_sbin_eq_source.
Print Assumptions wasm_checked_bin_eq_core.
Print Assumptions wasm_checked_div_eq_core.
Print Assumptions wasm_checked_rem_eq_core.
Print Assumptions wasm_wrap_ne_checked.
Print Assumptions spirv_add_ne_checked_on_overflow.
Print Assumptions spirv_div_diverges_from_checked.
Print Assumptions barrier_allowed_iff.
Print Assumptions wg_barrier_visibility.
Print Assumptions wg_barrier_no_cross_workgroup.
Print Assumptions embedded_no_promotion_counterexample.
Print Assumptions checked_sdiv_correct.
Print Assumptions embedded_i16_mul_fits_i32.
Print Assumptions enosys_calls_contract.
Print Assumptions seam_unavailable_contract.
Print Assumptions probe_unavailable_iff.
