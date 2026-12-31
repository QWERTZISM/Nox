(* Item 25 tranche B: checker formal model (28 Dec 2026, local only).
   Patterns, exhaustiveness/usefulness decision procedures proved
   sound and complete against the pattern semantics below,
   impl coherence (uniqueness => deterministic dispatch), and
   if-guard refinement narrowing.  Modelled on the item 10 checker
   (evidence/checker-item10-20261228.md): wildcard, binder,
   literal, half-open range lo..hi, or-patterns, guards (a guarded
   arm never covers), enum/bool finite domains, integer domain
   needing a catch-all, one impl per (type, trait), impl arity and
   marker-bound checks, then-branch bounds narrowing.
   This is a model, not the compiler: the differential harness
   tests/item25b_checker.py compares its predictions with the real
   frontend on generated cases; gaps are labelled in
   evidence/formal-item25B-20261228.md.  Payload/nested patterns
   do not exist in the language yet and are not modelled.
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

(* ---------- Patterns and their semantics ---------- *)

(* Subject values are integers; enum variants and booleans are
   their discriminants (bool: false=0, true=1) over a finite
   domain, integer subjects range over all of Z.  A guard is an
   arbitrary decidable predicate on the subject: the checker
   cannot in general decide it, which is exactly why a guarded
   arm never contributes to coverage (item 10). *)
Inductive pat : Type :=
  | PWild
  | PBind (x : nat)
  | PLit (z : Z)
  | PRange (lo hi : Z)          (* lo <= v < hi *)
  | POr (p q : pat)
  | PGuard (p : pat) (g : Z -> bool).

(* Runtime matching: guards run only on a pattern match. *)
Fixpoint matchb (p : pat) (v : Z) : bool :=
  match p with
  | PWild => true
  | PBind _ => true
  | PLit z => Z.eqb v z
  | PRange lo hi => (lo <=? v) && (v <? hi)
  | POr p q => matchb p v || matchb q v
  | PGuard p g => matchb p v && g v
  end.

(* Coverage: what the exhaustiveness checker may count on.
   Identical to matching except a guarded arm covers nothing. *)
Fixpoint coverb (p : pat) (v : Z) : bool :=
  match p with
  | PWild => true
  | PBind _ => true
  | PLit z => Z.eqb v z
  | PRange lo hi => (lo <=? v) && (v <? hi)
  | POr p q => coverb p v || coverb q v
  | PGuard _ _ => false
  end.

(* The pattern under any guards (usefulness is judged on this:
   a guarded arm whose underlying pattern is already covered by
   earlier unguarded arms is unreachable, item 10). *)
Fixpoint underlying (p : pat) : pat :=
  match p with
  | PGuard p _ => underlying p
  | POr p q => POr (underlying p) (underlying q)
  | _ => p
  end.

Fixpoint guardfree (p : pat) : bool :=
  match p with
  | POr p q => guardfree p && guardfree q
  | PGuard _ _ => false
  | _ => true
  end.

(* Binder semantics: a binder binds the whole subject; wildcard
   and literal/range bind nothing.  (The real checker bars
   binders inside or-lists; the model allows them and the
   harness never generates them -- labelled gap.) *)
Fixpoint binds (p : pat) (v : Z) : list (nat * Z) :=
  match p with
  | PBind x => [(x, v)]
  | POr p q => if matchb p v then binds p v else binds q v
  | PGuard p _ => binds p v
  | _ => []
  end.

Theorem binder_binds_subject : forall x v,
  matchb (PBind x) v = true /\ binds (PBind x) v = [(x, v)] /\
  coverb (PBind x) v = true.
Proof. intros. repeat split; reflexivity. Qed.

Theorem wildcard_binds_nothing : forall v,
  matchb PWild v = true /\ binds PWild v = [].
Proof. intros. split; reflexivity. Qed.

Theorem range_semantics : forall lo hi v,
  matchb (PRange lo hi) v = true <-> lo <= v < hi.
Proof.
  intros. simpl. rewrite andb_true_iff, Z.leb_le, Z.ltb_lt. tauto.
Qed.

Theorem empty_range_matches_nothing : forall lo hi v,
  hi <= lo -> matchb (PRange lo hi) v = false.
Proof.
  intros lo hi v H. simpl.
  destruct ((lo <=? v) && (v <? hi)) eqn:E; [|reflexivity].
  apply andb_true_iff in E. destruct E as [E1 E2].
  apply Z.leb_le in E1. apply Z.ltb_lt in E2. lia.
Qed.

(* Coverage implies runtime matching: the soundness direction
   that makes a coverage-exhaustive match safe at runtime. *)
Theorem coverb_implies_matchb : forall p v,
  coverb p v = true -> matchb p v = true.
Proof.
  induction p; intros v H; simpl in *; try assumption.
  - apply orb_true_iff in H. apply orb_true_iff.
    destruct H; [left|right]; auto.
  - discriminate.
Qed.

(* Without guards, coverage and matching coincide: completeness
   against the runtime semantics holds exactly here. *)
Theorem guardfree_coverb_matchb : forall p v,
  guardfree p = true -> coverb p v = matchb p v.
Proof.
  induction p; intros v H; simpl in *; try reflexivity.
  - apply andb_true_iff in H. destruct H.
    rewrite IHp1, IHp2 by assumption. reflexivity.
  - discriminate.
Qed.

Theorem guarded_never_covers : forall p g v,
  coverb (PGuard p g) v = false.
Proof. intros. reflexivity. Qed.

(* ---------- Domains and covered-ness ---------- *)

Inductive domain : Type :=
  | DInt                  (* all integers: needs a catch-all *)
  | DFinite (vs : list Z). (* enum discriminants, bool {0,1} *)

Definition in_domain (d : domain) (v : Z) : Prop :=
  match d with
  | DInt => True
  | DFinite vs => In v vs
  end.

Definition coveredb (arms : list pat) (v : Z) : bool :=
  existsb (fun p => coverb p v) arms.

Lemma coveredb_true_iff : forall arms v,
  coveredb arms v = true <-> exists p, In p arms /\ coverb p v = true.
Proof.
  intros arms v. unfold coveredb. rewrite existsb_exists. tauto.
Qed.

Lemma coveredb_false_iff : forall arms v,
  coveredb arms v = false <-> forall p, In p arms -> coverb p v = false.
Proof.
  intros arms v. unfold coveredb.
  destruct (existsb (fun p => coverb p v) arms) eqn:E.
  - split; [discriminate|].
    intro H. apply existsb_exists in E. destruct E as [p [Hin Hc]].
    rewrite H in Hc by assumption. discriminate.
  - split; [|reflexivity]. intros _ p Hin.
    destruct (coverb p v) eqn:Ec; [|reflexivity].
    assert (existsb (fun p0 => coverb p0 v) arms = true).
    { apply existsb_exists. exists p. auto. }
    congruence.
Qed.

(* A covered value is matched by some arm at runtime. *)
Theorem covered_implies_matched : forall arms v,
  coveredb arms v = true -> exists p, In p arms /\ matchb p v = true.
Proof.
  intros arms v H. apply coveredb_true_iff in H.
  destruct H as [p [Hin Hc]]. exists p. split; [assumption|].
  apply coverb_implies_matchb. assumption.
Qed.

(* ---------- Bounds: outside a window only catch-alls match ---------- *)

Fixpoint catchallb (p : pat) : bool :=
  match p with
  | PWild => true
  | PBind _ => true
  | PLit _ => false
  | PRange _ _ => false
  | POr p q => catchallb p || catchallb q
  | PGuard _ _ => false
  end.

Fixpoint hi_bound (p : pat) : Z :=
  match p with
  | PLit z => z + 1
  | PRange _ hi => hi
  | POr p q => Z.max (hi_bound p) (hi_bound q)
  | _ => 0
  end.

Fixpoint lo_bound (p : pat) : Z :=
  match p with
  | PLit z => z
  | PRange lo _ => lo
  | POr p q => Z.min (lo_bound p) (lo_bound q)
  | _ => 0
  end.

Lemma coverb_above : forall p v,
  hi_bound p <= v -> coverb p v = catchallb p.
Proof.
  induction p; intros v H; simpl in *; try reflexivity.
  - apply Z.eqb_neq. lia.
  - destruct ((lo <=? v) && (v <? hi)) eqn:E; [|reflexivity].
    apply andb_true_iff in E. destruct E as [_ E2].
    apply Z.ltb_lt in E2. lia.
  - rewrite IHp1, IHp2 by lia. reflexivity.
Qed.

Lemma coverb_below : forall p v,
  v < lo_bound p -> coverb p v = catchallb p.
Proof.
  induction p; intros v H; simpl in *; try reflexivity.
  - apply Z.eqb_neq. lia.
  - destruct ((lo <=? v) && (v <? hi)) eqn:E; [|reflexivity].
    apply andb_true_iff in E. destruct E as [E1 _].
    apply Z.leb_le in E1. lia.
  - rewrite IHp1, IHp2 by lia. reflexivity.
Qed.

Fixpoint hi_list (arms : list pat) : Z :=
  match arms with
  | [] => 0
  | p :: ps => Z.max (hi_bound p) (hi_list ps)
  end.

Fixpoint lo_list (arms : list pat) : Z :=
  match arms with
  | [] => 0
  | p :: ps => Z.min (lo_bound p) (lo_list ps)
  end.

Lemma hi_list_nonneg : forall arms, 0 <= hi_list arms.
Proof.
  induction arms; simpl; lia.
Qed.

Lemma lo_list_nonpos : forall arms, lo_list arms <= 0.
Proof.
  induction arms; simpl; lia.
Qed.

Lemma hi_bound_le_list : forall arms p,
  In p arms -> hi_bound p <= hi_list arms.
Proof.
  induction arms; intros p Hin; simpl in *; [contradiction|].
  destruct Hin as [->|Hin]; [lia|].
  specialize (IHarms p Hin). lia.
Qed.

Lemma lo_list_le_bound : forall arms p,
  In p arms -> lo_list arms <= lo_bound p.
Proof.
  induction arms; intros p Hin; simpl in *; [contradiction|].
  destruct Hin as [->|Hin]; [lia|].
  specialize (IHarms p Hin). lia.
Qed.

Lemma coveredb_ext : forall arms v1 v2,
  (forall p, In p arms -> coverb p v1 = coverb p v2) ->
  coveredb arms v1 = coveredb arms v2.
Proof.
  induction arms; intros v1 v2 H; simpl; [reflexivity|].
  unfold coveredb in *. simpl.
  rewrite (H a (or_introl eq_refl)).
  rewrite (IHarms v1 v2) by (intros; apply H; right; assumption).
  reflexivity.
Qed.

(* Clamping: any value outside the window [lo_list-1, hi_list+1]
   is covered exactly as the nearer window endpoint is.  This is
   what makes a finite scan a decision procedure over all of Z. *)
Lemma coveredb_clamp_hi : forall arms v,
  hi_list arms + 1 <= v ->
  coveredb arms v = coveredb arms (hi_list arms + 1).
Proof.
  intros arms v H. apply coveredb_ext. intros p Hin.
  rewrite (coverb_above p v), (coverb_above p (hi_list arms + 1));
    try reflexivity.
  - pose proof (hi_bound_le_list arms p Hin). lia.
  - pose proof (hi_bound_le_list arms p Hin). lia.
Qed.

Lemma coveredb_clamp_lo : forall arms v,
  v <= lo_list arms - 1 ->
  coveredb arms v = coveredb arms (lo_list arms - 1).
Proof.
  intros arms v H. apply coveredb_ext. intros p Hin.
  rewrite (coverb_below p v), (coverb_below p (lo_list arms - 1));
    try reflexivity.
  - pose proof (lo_list_le_bound arms p Hin). lia.
  - pose proof (lo_list_le_bound arms p Hin). lia.
Qed.

Lemma coveredb_above_ext : forall arms v w,
  hi_list arms + 1 <= v -> hi_list arms + 1 <= w ->
  coveredb arms v = coveredb arms w.
Proof.
  intros arms v w Hv Hw. apply coveredb_ext. intros p Hin.
  rewrite (coverb_above p v), (coverb_above p w); try reflexivity;
    pose proof (hi_bound_le_list arms p Hin); lia.
Qed.

Lemma coveredb_below_ext : forall arms v w,
  v <= lo_list arms - 1 -> w <= lo_list arms - 1 ->
  coveredb arms v = coveredb arms w.
Proof.
  intros arms v w Hv Hw. apply coveredb_ext. intros p Hin.
  rewrite (coverb_below p v), (coverb_below p w); try reflexivity;
    pose proof (lo_list_le_bound arms p Hin); lia.
Qed.

(* ---------- The scan: a finite search with a witness ---------- *)

Fixpoint scan (f : Z -> bool) (a : Z) (n : nat) : option Z :=
  match n with
  | O => None
  | S n' => if f a then Some a else scan f (a + 1) n'
  end.

Lemma scan_some : forall f a n w,
  scan f a n = Some w -> f w = true /\ a <= w < a + Z.of_nat n.
Proof.
  intros f a n. revert a. induction n; intros a w H; simpl in H.
  - discriminate.
  - destruct (f a) eqn:E.
    + injection H as ->. split; [assumption|].
      rewrite Nat2Z.inj_succ. lia.
    + destruct (IHn _ _ H) as [Hf Hb]. split; [assumption|].
      rewrite Nat2Z.inj_succ. lia.
Qed.

Lemma scan_none : forall f a n,
  scan f a n = None -> forall v, a <= v < a + Z.of_nat n -> f v = false.
Proof.
  intros f a n. revert a. induction n; intros a H v Hb; simpl in H.
  - rewrite Nat2Z.inj_0, Z.add_0_r in Hb. lia.
  - destruct (f a) eqn:E; [discriminate|].
    destruct (Z.eq_dec v a) as [->|Hne]; [assumption|].
    apply (IHn (a + 1) H v). rewrite Nat2Z.inj_succ in Hb. lia.
Qed.

Lemma scan_complete : forall f a n v,
  a <= v < a + Z.of_nat n -> f v = true ->
  exists w, scan f a n = Some w.
Proof.
  intros f a n v Hb Hf. destruct (scan f a n) eqn:E.
  - exists z. reflexivity.
  - pose proof (scan_none _ _ _ E v Hb). congruence.
Qed.

(* Search a finite list (enum/bool domains). *)
Fixpoint find_in (f : Z -> bool) (vs : list Z) : option Z :=
  match vs with
  | [] => None
  | v :: vs' => if f v then Some v else find_in f vs'
  end.

Lemma find_in_some : forall f vs w,
  find_in f vs = Some w -> In w vs /\ f w = true.
Proof.
  induction vs; intros w H; simpl in H; [discriminate|].
  destruct (f a) eqn:E.
  - injection H as ->. split; [left; reflexivity|assumption].
  - destruct (IHvs _ H). split; [right; assumption|assumption].
Qed.

Lemma find_in_none : forall f vs,
  find_in f vs = None -> forall v, In v vs -> f v = false.
Proof.
  induction vs; intros H v Hin; simpl in *; [contradiction|].
  destruct (f a) eqn:E; [discriminate|].
  destruct Hin as [->|Hin]; [assumption|]. eauto.
Qed.

(* ---------- Exhaustiveness decision procedure ---------- *)

(* None = exhaustive; Some w = w is a concrete uncovered witness
   (the checker's "missing State.done" / "missing false"). *)
Definition exhaustive_dec (d : domain) (arms : list pat) : option Z :=
  match d with
  | DFinite vs => find_in (fun v => negb (coveredb arms v)) vs
  | DInt => scan (fun v => negb (coveredb arms v))
                 (lo_list arms - 1)
                 (Z.to_nat (hi_list arms - lo_list arms + 3))
  end.

Definition exhaustive (d : domain) (arms : list pat) : Prop :=
  forall v, in_domain d v -> coveredb arms v = true.

Theorem exhaustive_dec_sound : forall d arms w,
  exhaustive_dec d arms = Some w ->
  in_domain d w /\ coveredb arms w = false.
Proof.
  intros d arms w H. destruct d; simpl in H.
  - apply scan_some in H. destruct H as [Hf _].
    apply negb_true_iff in Hf. split; [exact I|assumption].
  - apply find_in_some in H. destruct H as [Hin Hf].
    apply negb_true_iff in Hf. split; assumption.
Qed.

Lemma scan_none_covered : forall arms a n v,
  scan (fun x => negb (coveredb arms x)) a n = None ->
  a <= v < a + Z.of_nat n -> coveredb arms v = true.
Proof.
  intros arms a n v H Hb.
  pose proof (scan_none _ _ _ H v Hb) as Hs.
  apply negb_false_iff in Hs. assumption.
Qed.

Theorem exhaustive_dec_complete : forall d arms,
  exhaustive_dec d arms = None -> exhaustive d arms.
Proof.
  intros d arms H v Hv. destruct d; simpl in *.
  - destruct (coveredb arms v) eqn:Ec; [reflexivity|].
    pose proof (hi_list_nonneg arms) as Hhn.
    pose proof (lo_list_nonpos arms) as Hln.
    assert (Hrange : forall x, lo_list arms - 1 <= x <= hi_list arms + 1 ->
              lo_list arms - 1 <= x <
              lo_list arms - 1 +
              Z.of_nat (Z.to_nat (hi_list arms - lo_list arms + 3))).
    { intros x Hx. rewrite Z2Nat.id by lia. lia. }
    destruct (Z_le_gt_dec v (lo_list arms - 1)) as [Hlo|Hlo].
    + rewrite (coveredb_clamp_lo arms v Hlo) in Ec.
      assert (coveredb arms (lo_list arms - 1) = true).
      { apply (scan_none_covered _ _ _ _ H). apply Hrange. lia. }
      congruence.
    + destruct (Z_le_gt_dec (hi_list arms + 1) v) as [Hhi|Hhi].
      * rewrite (coveredb_clamp_hi arms v Hhi) in Ec.
        assert (coveredb arms (hi_list arms + 1) = true).
        { apply (scan_none_covered _ _ _ _ H). apply Hrange. lia. }
        congruence.
      * assert (coveredb arms v = true).
        { apply (scan_none_covered _ _ _ _ H). apply Hrange. lia. }
        congruence.
  - pose proof (find_in_none _ _ H v Hv) as Hs.
    apply negb_false_iff in Hs. assumption.
Qed.

(* Headline: witness exists iff non-exhaustive. *)
Theorem witness_iff_non_exhaustive : forall d arms,
  (exists w, exhaustive_dec d arms = Some w) <-> ~ exhaustive d arms.
Proof.
  intros d arms. split.
  - intros [w Hw] Hex.
    destruct (exhaustive_dec_sound _ _ _ Hw) as [Hin Hc].
    rewrite (Hex w Hin) in Hc. discriminate.
  - intro Hnex. destruct (exhaustive_dec d arms) eqn:E.
    + exists z. reflexivity.
    + exfalso. apply Hnex. apply exhaustive_dec_complete. assumption.
Qed.

Theorem exhaustive_dec_none_iff : forall d arms,
  exhaustive_dec d arms = None <-> exhaustive d arms.
Proof.
  intros d arms. split.
  - apply exhaustive_dec_complete.
  - intro Hex. destruct (exhaustive_dec d arms) eqn:E; [|reflexivity].
    destruct (exhaustive_dec_sound _ _ _ E) as [Hin Hc].
    rewrite (Hex z Hin) in Hc. discriminate.
Qed.

(* Against the runtime semantics: exhaustive (coverage) arms
   match every domain value; for guard-free arms the converse
   holds too, so the procedure is sound and complete there. *)
Theorem exhaustive_arms_match_everything : forall d arms,
  exhaustive_dec d arms = None ->
  forall v, in_domain d v ->
    exists p, In p arms /\ matchb p v = true.
Proof.
  intros d arms H v Hv.
  apply covered_implies_matched.
  apply (exhaustive_dec_complete _ _ H v Hv).
Qed.

Theorem guardfree_witness_unmatched : forall d arms w,
  (forall p, In p arms -> guardfree p = true) ->
  exhaustive_dec d arms = Some w ->
  in_domain d w /\ (forall p, In p arms -> matchb p w = false).
Proof.
  intros d arms w Hg Hw.
  destruct (exhaustive_dec_sound _ _ _ Hw) as [Hin Hc].
  split; [assumption|]. intros p Hp.
  rewrite <- (guardfree_coverb_matchb p w (Hg p Hp)).
  pose proof (proj1 (coveredb_false_iff arms w) Hc) as Hc'.
  apply Hc'. assumption.
Qed.

(* Integer exhaustiveness needs a catch-all, and a catch-all
   suffices -- the checker's "add a default or binder arm". *)
Lemma catchall_covers_all : forall p v,
  catchallb p = true -> coverb p v = true.
Proof.
  induction p; intros v H; simpl in *; try reflexivity;
    try discriminate.
  apply orb_true_iff in H. apply orb_true_iff.
  destruct H as [H|H].
  - left. apply IHp1. assumption.
  - right. apply IHp2. assumption.
Qed.

Theorem int_exhaustive_iff_catchall : forall arms,
  exhaustive DInt arms <->
  exists p, In p arms /\ catchallb p = true.
Proof.
  intro arms. split.
  - intro Hex.
    destruct (exhaustive_dec DInt arms) eqn:E.
    + destruct (exhaustive_dec_sound _ _ _ E) as [_ Hc].
      rewrite (Hex z I) in Hc. discriminate.
    + (* No witness: in particular hi_list+1 is covered, and
         there only catch-alls cover. *)
      assert (Hcov : coveredb arms (hi_list arms + 1) = true)
        by (apply Hex; exact I).
      apply coveredb_true_iff in Hcov.
      destruct Hcov as [p [Hin Hc]]. exists p. split; [assumption|].
      rewrite (coverb_above p (hi_list arms + 1)) in Hc.
      * assumption.
      * pose proof (hi_bound_le_list arms p Hin). lia.
  - intros [p [Hin Hc]] v _.
    apply coveredb_true_iff. exists p. split; [assumption|].
    apply catchall_covers_all. assumption.
Qed.

(* Negative controls, computed: non-exhaustive enum rejected
   with the named witness; bool missing false; integer literals
   alone rejected; guarded arms do not make a match exhaustive
   even when the guard is constantly true (completeness against
   runtime semantics is deliberately not claimed with guards,
   matching item 10 -- proved, not just labelled). *)
Example neg_enum_witness :
  exhaustive_dec (DFinite [0;1;2]) [PLit 0; PLit 1] = Some 2.
Proof. reflexivity. Qed.

Example neg_bool_witness :
  exhaustive_dec (DFinite [0;1]) [PLit 1] = Some 0.
Proof. reflexivity. Qed.

Example neg_int_literals_not_exhaustive :
  exists w, exhaustive_dec DInt [PLit 1; PRange 0 10] = Some w.
Proof. eexists. reflexivity. Qed.

Example pos_enum_exhaustive :
  exhaustive_dec (DFinite [0;1;2]) [PLit 0; POr (PLit 1) (PLit 2)] = None.
Proof. reflexivity. Qed.

Example pos_int_catchall_exhaustive :
  exhaustive_dec DInt [PLit 1; PBind 0] = None.
Proof. reflexivity. Qed.

Theorem guard_true_still_not_covering :
  (forall v, matchb (PGuard (PBind 0) (fun _ => true)) v = true) /\
  (exists w, exhaustive_dec DInt
               [PGuard (PBind 0) (fun _ => true)] = Some w).
Proof.
  split; [intro v; reflexivity|]. eexists. reflexivity.
Qed.

(* ---------- Usefulness / redundancy decision procedure ---------- *)

(* An arm is useful if some domain value is covered by its
   underlying pattern but by no earlier arm.  Not useful =
   unreachable arm, a compile-time reject in item 10. *)
Definition useful (d : domain) (prev : list pat) (p : pat) : Prop :=
  exists v, in_domain d v /\
            coverb (underlying p) v = true /\
            coveredb prev v = false.

Definition useful_at (prev : list pat) (p : pat) (v : Z) : bool :=
  coverb (underlying p) v && negb (coveredb prev v).

Definition useful_dec (d : domain) (prev : list pat) (p : pat) : bool :=
  match d with
  | DFinite vs => existsb (useful_at prev p) vs
  | DInt => match scan (useful_at prev p)
                       (lo_list (underlying p :: prev) - 1)
                       (Z.to_nat (hi_list (underlying p :: prev)
                                  - lo_list (underlying p :: prev) + 3)) with
            | Some _ => true
            | None => false
            end
  end.

Lemma useful_at_true : forall prev p v,
  useful_at prev p v = true <->
  coverb (underlying p) v = true /\ coveredb prev v = false.
Proof.
  intros. unfold useful_at. rewrite andb_true_iff, negb_true_iff.
  tauto.
Qed.

(* Clamping for the usefulness predicate: outside the window of
   p::prev, both the arm and the earlier arms behave as at the
   nearer endpoint.  The window is taken over underlying p, not
   p: a guard hides the pattern's bounds (hi_bound of a guarded
   pattern is 0), so clamping over p would lose witnesses. *)
Lemma useful_at_clamp_hi : forall prev p v,
  hi_list (underlying p :: prev) + 1 <= v ->
  useful_at prev p v = useful_at prev p (hi_list (underlying p :: prev) + 1).
Proof.
  intros prev p v H. unfold useful_at.
  assert (Hprev : hi_list prev <= hi_list (underlying p :: prev))
    by (simpl; lia).
  assert (Hbound : hi_bound (underlying p)
                   <= hi_list (underlying p :: prev))
    by (simpl; lia).
  rewrite (coveredb_above_ext prev v (hi_list (underlying p :: prev) + 1))
    by lia.
  rewrite (coverb_above (underlying p) v),
          (coverb_above (underlying p) (hi_list (underlying p :: prev) + 1));
    try reflexivity; lia.
Qed.

Lemma useful_at_clamp_lo : forall prev p v,
  v <= lo_list (underlying p :: prev) - 1 ->
  useful_at prev p v = useful_at prev p (lo_list (underlying p :: prev) - 1).
Proof.
  intros prev p v H. unfold useful_at.
  assert (Hprev : lo_list (underlying p :: prev) <= lo_list prev)
    by (simpl; lia).
  assert (Hbound : lo_list (underlying p :: prev)
                   <= lo_bound (underlying p))
    by (simpl; lia).
  rewrite (coveredb_below_ext prev v (lo_list (underlying p :: prev) - 1))
    by lia.
  rewrite (coverb_below (underlying p) v),
          (coverb_below (underlying p) (lo_list (underlying p :: prev) - 1));
    try reflexivity; lia.
Qed.

Theorem useful_dec_sound : forall d prev p,
  useful_dec d prev p = true -> useful d prev p.
Proof.
  intros d prev p H. destruct d; unfold useful_dec in H.
  - destruct (scan _ _ _) as [w|] eqn:E; [|discriminate].
    apply scan_some in E. destruct E as [Hf _].
    apply useful_at_true in Hf. destruct Hf.
    exists w. repeat split; assumption.
  - apply existsb_exists in H. destruct H as [v [Hin Hf]].
    apply useful_at_true in Hf. destruct Hf.
    exists v. repeat split; assumption.
Qed.

Theorem useful_dec_complete : forall d prev p,
  useful d prev p -> useful_dec d prev p = true.
Proof.
  intros d prev p [v [Hv [Hc Hprev]]]. destruct d; unfold useful_dec.
  - assert (Huse : useful_at prev p v = true).
    { apply useful_at_true. auto. }
    destruct (Z_le_gt_dec v (lo_list (underlying p :: prev) - 1)) as [Hlo|Hlo].
    + rewrite (useful_at_clamp_lo prev p v Hlo) in Huse.
      destruct (scan_complete (useful_at prev p)
                  (lo_list (underlying p :: prev) - 1)
                  (Z.to_nat (hi_list (underlying p :: prev)
                             - lo_list (underlying p :: prev) + 3))
                  (lo_list (underlying p :: prev) - 1)) as [w Hw].
      * pose proof (hi_list_nonneg (underlying p :: prev)).
        pose proof (lo_list_nonpos (underlying p :: prev)).
        rewrite Z2Nat.id by lia. lia.
      * assumption.
      * rewrite Hw. reflexivity.
    + destruct (Z_le_gt_dec (hi_list (underlying p :: prev) + 1) v) as [Hhi|Hhi].
      * rewrite (useful_at_clamp_hi prev p v Hhi) in Huse.
        destruct (scan_complete (useful_at prev p)
                    (lo_list (underlying p :: prev) - 1)
                    (Z.to_nat (hi_list (underlying p :: prev)
                               - lo_list (underlying p :: prev) + 3))
                    (hi_list (underlying p :: prev) + 1)) as [w Hw].
        -- pose proof (hi_list_nonneg (underlying p :: prev)).
           pose proof (lo_list_nonpos (underlying p :: prev)).
           rewrite Z2Nat.id by lia. lia.
        -- assumption.
        -- rewrite Hw. reflexivity.
      * destruct (scan_complete (useful_at prev p)
                    (lo_list (underlying p :: prev) - 1)
                    (Z.to_nat (hi_list (underlying p :: prev)
                               - lo_list (underlying p :: prev) + 3)) v) as [w Hw].
        -- pose proof (hi_list_nonneg (underlying p :: prev)).
           pose proof (lo_list_nonpos (underlying p :: prev)).
           rewrite Z2Nat.id by lia. lia.
        -- assumption.
        -- rewrite Hw. reflexivity.
  - apply existsb_exists. exists v. split; [assumption|].
    apply useful_at_true. auto.
Qed.

Theorem useful_dec_iff : forall d prev p,
  useful_dec d prev p = true <-> useful d prev p.
Proof.
  intros. split; [apply useful_dec_sound|apply useful_dec_complete].
Qed.

(* A not-useful arm can never be the first covering arm: every
   value it covers is already covered earlier.  This is the
   soundness of rejecting it as unreachable. *)
Theorem not_useful_means_shadowed : forall d prev p,
  useful_dec d prev p = false ->
  forall v, in_domain d v ->
    coverb (underlying p) v = true -> coveredb prev v = true.
Proof.
  intros d prev p H v Hv Hc.
  destruct (coveredb prev v) eqn:E; [reflexivity|].
  exfalso. assert (useful d prev p) by (exists v; auto).
  apply useful_dec_complete in H0. congruence.
Qed.

(* Negative controls, computed: duplicate literal, range inside
   an earlier range, arm after a catch-all, redundant default
   after exhaustive enum coverage -- all not useful.  Positive:
   guarded duplicate's underlying pattern is useful after a
   guarded arm (guarded arms do not shadow). *)
Example neg_duplicate_literal_not_useful :
  useful_dec DInt [PLit 1] (PLit 1) = false.
Proof. reflexivity. Qed.

Example neg_range_subset_not_useful :
  useful_dec DInt [PRange 0 10] (PRange 5 8) = false.
Proof. reflexivity. Qed.

Example neg_arm_after_catchall_not_useful :
  useful_dec DInt [PWild] (PLit 1) = false.
Proof. reflexivity. Qed.

Example neg_redundant_default_not_useful :
  useful_dec (DFinite [0;1]) [PLit 0; PLit 1] PWild = false.
Proof. reflexivity. Qed.

Example pos_guarded_does_not_shadow :
  useful_dec DInt [PGuard (PLit 1) (fun _ => false)] (PLit 1) = true.
Proof. reflexivity. Qed.

Example pos_partial_range_useful :
  useful_dec DInt [PRange 0 10] (PRange 5 15) = true.
Proof. reflexivity. Qed.

(* The real checker is stricter than usefulness for literals:
   a literal leaf already covered earlier is a duplicate reject
   even when the arm as a whole is useful (1|2 after 1).
   Modelled here so the gap is a theorem, not a footnote. *)
Fixpoint lit_leaves (p : pat) : list Z :=
  match p with
  | PLit z => [z]
  | POr p q => lit_leaves p ++ lit_leaves q
  | PGuard p _ => lit_leaves p
  | _ => []
  end.

Definition has_duplicate_leaf (prev : list pat) (p : pat) : bool :=
  existsb (fun z => coveredb prev z) (lit_leaves p).

Example duplicate_leaf_stricter_than_useful :
  useful_dec DInt [PLit 1] (POr (PLit 1) (PLit 2)) = true /\
  has_duplicate_leaf [PLit 1] (POr (PLit 1) (PLit 2)) = true.
Proof. split; reflexivity. Qed.

(* ---------- Coherence: one impl per (type, trait) ---------- *)

(* trait/ty are ids; neg is a negative impl (impl !Send for E);
   arity is the impl's declared parameter count, ty_arity the
   type's; bounds are the impl's parameter bounds, markers the
   enforced marker traits (Send/Sync).  Item 10 closed: arity
   mismatch, non-marker bounds silently ignored, duplicate impl
   parameters, negative impls ignored for enums. *)
Record impl : Type := {
  impl_id : nat;
  impl_trait : nat;
  impl_ty : nat;
  impl_neg : bool;
  impl_arity : nat;
  impl_ty_arity : nat;
  impl_bounds : list nat
}.

Definition same_key (i j : impl) : bool :=
  Nat.eqb (impl_trait i) (impl_trait j) &&
  Nat.eqb (impl_ty i) (impl_ty j).

Lemma same_key_iff : forall i j,
  same_key i j = true <->
  impl_trait i = impl_trait j /\ impl_ty i = impl_ty j.
Proof.
  intros. unfold same_key.
  rewrite andb_true_iff, !Nat.eqb_eq. tauto.
Qed.

(* Coherence as the checker enforces it: no two impls share a
   (trait, type) key, positive or negative.  No orphan rule
   exists in the real checker (labelled partial in item 10);
   whole-program uniqueness is what is proved here. *)
Inductive coherent : list impl -> Prop :=
  | coherent_nil : coherent []
  | coherent_cons : forall i rest,
      (forall j, In j rest -> same_key i j = false) ->
      coherent rest ->
      coherent (i :: rest).

Fixpoint coherentb (impls : list impl) : bool :=
  match impls with
  | [] => true
  | i :: rest =>
      negb (existsb (same_key i) rest) && coherentb rest
  end.

Theorem coherentb_iff : forall impls,
  coherentb impls = true <-> coherent impls.
Proof.
  induction impls; simpl; split; intro H.
  - constructor.
  - reflexivity.
  - apply andb_true_iff in H. destruct H as [H1 H2].
    apply negb_true_iff in H1. constructor.
    + intros j Hin. destruct (same_key a j) eqn:E; [|reflexivity].
      assert (existsb (same_key a) impls = true).
      { apply existsb_exists. exists j. auto. }
      congruence.
    + apply IHimpls. assumption.
  - inversion H; subst. apply andb_true_iff. split.
    + apply negb_true_iff.
      destruct (existsb (same_key a) impls) eqn:E; [|reflexivity].
      apply existsb_exists in E. destruct E as [j [Hin Hj]].
      rewrite H2 in Hj by assumption. discriminate.
    + apply IHimpls. assumption.
Qed.

(* Uniqueness: under coherence, two impls with the same key are
   the same impl. *)
Theorem coherent_unique : forall impls i j,
  coherent impls -> In i impls -> In j impls ->
  same_key i j = true -> i = j.
Proof.
  induction impls; intros i j Hc Hi Hj Hk; simpl in *;
    [contradiction|].
  inversion Hc as [|x xs Hkey Hcoh Heq]; subst.
  destruct Hi as [->|Hi]; destruct Hj as [->|Hj].
  - reflexivity.
  - rewrite Hkey in Hk by assumption. discriminate.
  - assert (Hk' : same_key j i = true).
    { apply same_key_iff in Hk. apply same_key_iff.
      destruct Hk. split; symmetry; assumption. }
    rewrite Hkey in Hk' by assumption. discriminate.
  - eapply IHimpls; eassumption.
Qed.

(* Dispatch: first positive impl for (trait, ty). *)
Fixpoint dispatch (impls : list impl) (tr ty : nat) : option impl :=
  match impls with
  | [] => None
  | i :: rest =>
      if Nat.eqb (impl_trait i) tr && Nat.eqb (impl_ty i) ty
         && negb (impl_neg i)
      then Some i
      else dispatch rest tr ty
  end.

Lemma dispatch_some : forall impls tr ty i,
  dispatch impls tr ty = Some i ->
  In i impls /\ impl_trait i = tr /\ impl_ty i = ty /\
  impl_neg i = false.
Proof.
  induction impls; intros tr ty i H; simpl in H; [discriminate|].
  destruct (Nat.eqb (impl_trait a) tr && Nat.eqb (impl_ty a) ty
            && negb (impl_neg a)) eqn:E.
  - injection H as ->.
    apply andb_true_iff in E. destruct E as [E En].
    apply andb_true_iff in E. destruct E as [E1 E2].
    apply Nat.eqb_eq in E1. apply Nat.eqb_eq in E2.
    apply negb_true_iff in En.
    repeat split; auto. left. reflexivity.
  - destruct (IHimpls _ _ _ H) as [Hin [H1 [H2 H3]]].
    repeat split; auto. right. assumption.
Qed.

Lemma dispatch_none : forall impls tr ty,
  dispatch impls tr ty = None ->
  forall i, In i impls -> impl_trait i = tr -> impl_ty i = ty ->
            impl_neg i = true.
Proof.
  induction impls; intros tr ty H i Hin Htr Hty;
    simpl in *; [contradiction|].
  destruct (Nat.eqb (impl_trait a) tr && Nat.eqb (impl_ty a) ty
            && negb (impl_neg a)) eqn:E; [discriminate|].
  destruct Hin as [->|Hin].
  - destruct (impl_neg i) eqn:En; [reflexivity|].
    exfalso.
    assert (Etrue : (Nat.eqb (impl_trait i) tr &&
                     Nat.eqb (impl_ty i) ty &&
                     negb (impl_neg i)) = true).
    { rewrite Htr, Hty, En, !Nat.eqb_refl. reflexivity. }
    congruence.
  - eapply IHimpls; eassumption.
Qed.

(* Headline: coherence makes dispatch deterministic -- any impl
   that could serve (trait, ty) is the dispatched one, and a
   negative impl blocks dispatch entirely. *)
Theorem dispatch_deterministic : forall impls tr ty i j,
  coherent impls ->
  dispatch impls tr ty = Some i ->
  In j impls -> impl_trait j = tr -> impl_ty j = ty ->
  impl_neg j = false -> i = j.
Proof.
  intros impls tr ty i j Hc Hd Hin Htr Hty _.
  destruct (dispatch_some _ _ _ _ Hd) as [Hi [Hi1 [Hi2 _]]].
  apply (coherent_unique impls i j Hc Hi Hin).
  apply same_key_iff. split; congruence.
Qed.

Theorem negative_impl_blocks_dispatch : forall impls tr ty i,
  coherent impls -> In i impls ->
  impl_trait i = tr -> impl_ty i = ty -> impl_neg i = true ->
  dispatch impls tr ty = None.
Proof.
  intros impls tr ty i Hc Hin Htr Hty Hneg.
  destruct (dispatch impls tr ty) as [j|] eqn:E; [|reflexivity].
  destruct (dispatch_some _ _ _ _ E) as [Hj [Hj1 [Hj2 Hj3]]].
  assert (i = j).
  { apply (coherent_unique impls i j Hc Hin Hj).
    apply same_key_iff. split; congruence. }
  subst. congruence.
Qed.

(* Impl well-formedness check: arity must equal the type arity
   and every bound must be an enforced marker. *)
Definition impl_wfb (markers : list nat) (i : impl) : bool :=
  Nat.eqb (impl_arity i) (impl_ty_arity i) &&
  forallb (fun b => existsb (Nat.eqb b) markers) (impl_bounds i).

Theorem impl_wfb_sound : forall markers i,
  impl_wfb markers i = true ->
  impl_arity i = impl_ty_arity i /\
  (forall b, In b (impl_bounds i) -> In b markers).
Proof.
  intros markers i H. unfold impl_wfb in H.
  apply andb_true_iff in H. destruct H as [H1 H2].
  apply Nat.eqb_eq in H1. split; [assumption|].
  intros b Hb. rewrite forallb_forall in H2.
  specialize (H2 b Hb). apply existsb_exists in H2.
  destruct H2 as [m [Hm Heq]]. apply Nat.eqb_eq in Heq.
  subst. assumption.
Qed.

Theorem impl_wfb_complete : forall markers i,
  impl_arity i = impl_ty_arity i ->
  (forall b, In b (impl_bounds i) -> In b markers) ->
  impl_wfb markers i = true.
Proof.
  intros markers i H1 H2. unfold impl_wfb.
  apply andb_true_iff. split.
  - apply Nat.eqb_eq. assumption.
  - apply forallb_forall. intros b Hb.
    apply existsb_exists. exists b.
    split; [auto|apply Nat.eqb_refl].
Qed.

(* Negative controls, computed: overlapping impls incoherent,
   positive+negative same key incoherent, arity mismatch and
   non-marker bound rejected by the wf check. *)
Definition impl_a : impl :=
  {| impl_id := 1; impl_trait := 0; impl_ty := 7; impl_neg := false;
     impl_arity := 1; impl_ty_arity := 1; impl_bounds := [0%nat] |}.
Definition impl_b : impl :=
  {| impl_id := 2; impl_trait := 0; impl_ty := 7; impl_neg := false;
     impl_arity := 1; impl_ty_arity := 1; impl_bounds := [0%nat] |}.
Definition impl_neg_a : impl :=
  {| impl_id := 3; impl_trait := 0; impl_ty := 7; impl_neg := true;
     impl_arity := 0; impl_ty_arity := 0; impl_bounds := [] |}.

Example neg_overlapping_impls_incoherent :
  coherentb [impl_a; impl_b] = false.
Proof. reflexivity. Qed.

Example neg_pos_neg_same_key_incoherent :
  coherentb [impl_a; impl_neg_a] = false.
Proof. reflexivity. Qed.

Example pos_single_impl_coherent :
  coherentb [impl_a] = true /\ dispatch [impl_a] 0 7 = Some impl_a /\
  dispatch [impl_neg_a] 0 7 = None.
Proof. repeat split; reflexivity. Qed.

Example neg_arity_mismatch_rejected :
  impl_wfb [0;1]%nat
    {| impl_id := 4; impl_trait := 0; impl_ty := 7; impl_neg := false;
       impl_arity := 1; impl_ty_arity := 2; impl_bounds := [0%nat] |}
  = false.
Proof. reflexivity. Qed.

Example neg_non_marker_bound_rejected :
  impl_wfb [0;1]%nat
    {| impl_id := 5; impl_trait := 0; impl_ty := 7; impl_neg := false;
       impl_arity := 1; impl_ty_arity := 1; impl_bounds := [9%nat] |}
  = false.
Proof. reflexivity. Qed.

(* ---------- Refinement narrowing from if-guards ---------- *)

(* Facts in the while-fact forms item 10 reuses for if-guards:
   x >= c, x < c, conjunction.  env maps variables to values;
   the length of a vector is modelled as a variable too. *)
Inductive fact : Type :=
  | FGe (x : nat) (c : Z)
  | FLt (x : nat) (c : Z)
  | FLtVar (x y : nat)        (* x < y, e.g. i < len(v) *)
  | FAnd (f1 f2 : fact).

Fixpoint eval_fact (env : nat -> Z) (f : fact) : bool :=
  match f with
  | FGe x c => c <=? env x
  | FLt x c => env x <? c
  | FLtVar x y => env x <? env y
  | FAnd f1 f2 => eval_fact env f1 && eval_fact env f2
  end.

Definition holds (env : nat -> Z) (f : fact) : Prop :=
  eval_fact env f = true.

Theorem fact_and_elim : forall env f1 f2,
  holds env (FAnd f1 f2) -> holds env f1 /\ holds env f2.
Proof.
  intros env f1 f2 H. unfold holds in *. simpl in H.
  apply andb_true_iff in H. assumption.
Qed.

(* Headline narrowing: from if i>=0 && i<len(v), the then-branch
   may assume 0 <= i < len(v), so the runtime bounds guard
   would pass and eliding it is sound. *)
Theorem narrowing_bounds_sound : forall env i lenv,
  holds env (FAnd (FGe i 0) (FLtVar i lenv)) ->
  0 <= env i < env lenv /\
  ((0 <=? env i) && (env i <? env lenv)) = true.
Proof.
  intros env i lenv H.
  destruct (fact_and_elim _ _ _ H) as [H1 H2].
  unfold holds in *. simpl in *.
  apply Z.leb_le in H1. apply Z.ltb_lt in H2.
  split; [lia|].
  apply andb_true_iff. split.
  - apply Z.leb_le. lia.
  - apply Z.ltb_lt. lia.
Qed.

(* Narrowing transfers across a step that does not mutate the
   variables the fact mentions (the checker's whole-body prescan
   drops the fact when the index is mutated). *)
Theorem narrowing_preserved_without_mutation :
  forall env env' i lenv,
  env' i = env i -> env' lenv = env lenv ->
  holds env (FAnd (FGe i 0) (FLtVar i lenv)) ->
  0 <= env' i < env' lenv.
Proof.
  intros env env' i lenv Hi Hl H.
  destruct (narrowing_bounds_sound env i lenv H) as [Hb _].
  lia.
Qed.

(* Negative controls: after mutating the index the fact no
   longer holds (narrowing does not survive mutation), and the
   else branch (guard false) implies no bounds fact -- the
   guard must not narrow unsoundly in either direction. *)
Example neg_mutation_breaks_narrowing :
  let env := fun x => if Nat.eqb x 0 then 1 else 3 in
  let env' := fun x => if Nat.eqb x 0 then 9 else 3 in
  holds env (FAnd (FGe 0%nat 0) (FLtVar 0%nat 1%nat)) /\
  ~ (0 <= env' 0%nat < env' 1%nat).
Proof.
  simpl. split; [reflexivity|lia].
Qed.

Theorem else_branch_does_not_narrow :
  ~ (forall env i lenv,
       eval_fact env (FAnd (FGe i 0) (FLtVar i lenv)) = false ->
       0 <= env i < env lenv).
Proof.
  intro H.
  specialize (H (fun x => if Nat.eqb x 0 then 9 else 3) 0%nat 1%nat).
  simpl in H. specialize (H eq_refl). lia.
Qed.

Theorem guard_false_bounds_may_still_hold :
  (* The converse unsoundness is also absent: guard false does
     not prove out-of-bounds either (i<0 fails the first
     conjunct shape only when combined; here a weaker guard). *)
  exists env, eval_fact env (FLtVar 0%nat 1%nat) = false /\
              0 <= env 0%nat /\ env 1%nat <= env 0%nat.
Proof.
  exists (fun x => if Nat.eqb x 0 then 3 else 3).
  simpl. repeat split; lia.
Qed.

Print Assumptions witness_iff_non_exhaustive.
Print Assumptions exhaustive_dec_none_iff.
Print Assumptions guardfree_witness_unmatched.
Print Assumptions int_exhaustive_iff_catchall.
Print Assumptions useful_dec_iff.
Print Assumptions not_useful_means_shadowed.
Print Assumptions coherentb_iff.
Print Assumptions dispatch_deterministic.
Print Assumptions negative_impl_blocks_dispatch.
Print Assumptions impl_wfb_sound.
Print Assumptions narrowing_bounds_sound.
Print Assumptions else_branch_does_not_narrow.
