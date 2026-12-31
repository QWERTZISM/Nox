(* Item 25 tranche F: stdlib / tools formal models.
   Local only, 28 Dec 2026.  Checked with Coq 8.18.0.
   No admitted proofs, no axioms: headline theorems end with
   Print Assumptions showing "Closed under the global context".

   Scope, stated plainly.  This file models CONTRACTS of
   core stdlib collections (Vector push/at, HashMap
   put/get, sort sorted+permutation, String concat/len),
   the inferred-effects analyzer (tools/tooling/effects.py,
   item 11), a C-to-Nox transpiler expression subset
   (tools/c2nix.py, item 17), the safety profile checker
   (tools/safety_profile.py, item 20) and the WCET bound
   model (tools/wcet.py, item 20).  It does NOT prove the
   real std/*.nx implementations, the real Python tools,
   generated code, or any chip timing: the correspondence
   between these models and the real artifacts is
   differential-tested (tests/item25f_stdtools.py) and
   otherwise trusted/open, as itemised in
   evidence/formal-item25F-20261228.md.
   SPDX-License-Identifier: MIT *)

Require Import ZArith.
Require Import List.
Require Import Bool.
Require Import Arith.
Require Import Lia.
Require Import Coq.Sorting.Permutation.
Import ListNotations.
Open Scope Z_scope.

(* ============================================================ *)
(* 1. Core stdlib contracts: Vector, String, HashMap, sort     *)
(* ============================================================ *)

(* ---- Vector: model is the sequence of elements.  Real
   Vector<T> (std/vector.nx) push appends, at(i) copies out
   (trapping out of range), get(i) returns Option.  The model
   uses nth_error, i.e. the get/Option view; at-trapping is
   the None case.  Capacity/growth/ownership are not modelled. *)
Definition vec := list Z.
Definition vec_empty : vec := [].
Definition vec_push (v : vec) (x : Z) : vec := v ++ [x].
Definition vec_len (v : vec) : nat := length v.
Definition vec_at (v : vec) (i : nat) : option Z := nth_error v i.
Definition vec_get (v : vec) (i : nat) : option Z := nth_error v i.

Theorem vec_empty_len : vec_len vec_empty = 0%nat.
Proof. reflexivity. Qed.

Theorem vec_push_len : forall v x,
  vec_len (vec_push v x) = S (vec_len v).
Proof.
  intros v x. unfold vec_push, vec_len.
  rewrite app_length. simpl. lia.
Qed.

Theorem vec_push_at_last : forall v x,
  vec_at (vec_push v x) (vec_len v) = Some x.
Proof.
  intros v x. unfold vec_push, vec_at, vec_len.
  rewrite nth_error_app2 by lia.
  rewrite Nat.sub_diag. reflexivity.
Qed.

Theorem vec_push_at_old : forall v x i,
  (i < vec_len v)%nat -> vec_at (vec_push v x) i = vec_at v i.
Proof.
  intros v x i Hi. unfold vec_push, vec_at, vec_len in *.
  rewrite nth_error_app1 by lia. reflexivity.
Qed.

Theorem vec_at_oob : forall v i,
  (vec_len v <= i)%nat -> vec_at v i = None.
Proof.
  intros v i Hi. unfold vec_at, vec_len in *.
  apply nth_error_None. exact Hi.
Qed.

Theorem vec_at_in_range : forall v i,
  (i < vec_len v)%nat -> exists x, vec_at v i = Some x.
Proof.
  intros v i Hi. unfold vec_at, vec_len in *.
  destruct (nth_error v i) eqn:E.
  - exists z. reflexivity.
  - apply nth_error_None in E. lia.
Qed.

Theorem vec_push_in : forall v x y,
  In y (vec_push v x) <-> In y v \/ y = x.
Proof.
  intros v x y. unfold vec_push.
  rewrite in_app_iff. simpl. intuition congruence.
Qed.

(* ---- String: model is the byte sequence (bytes as Z).
   Real String (std/string.nx) length is byte length,
   append/append_owned concatenate bytes.  UTF-8 validity,
   capacity and codepoint operations are not modelled. *)
Definition str := list Z.
Definition str_concat (a b : str) : str := a ++ b.
Definition str_len (s : str) : nat := length s.
Definition str_byte_at (s : str) (i : nat) : option Z :=
  nth_error s i.

Theorem str_concat_len : forall a b,
  str_len (str_concat a b) = (str_len a + str_len b)%nat.
Proof.
  intros a b. unfold str_concat, str_len.
  apply app_length.
Qed.

Theorem str_concat_assoc : forall a b c,
  str_concat (str_concat a b) c = str_concat a (str_concat b c).
Proof.
  intros a b c. unfold str_concat. symmetry. apply app_assoc.
Qed.

Theorem str_concat_nil_l : forall s, str_concat [] s = s.
Proof. intro s. reflexivity. Qed.

Theorem str_concat_nil_r : forall s, str_concat s [] = s.
Proof.
  intro s. unfold str_concat. apply app_nil_r.
Qed.

Theorem str_concat_empty_iff : forall a b,
  str_concat a b = [] <-> a = [] /\ b = [].
Proof.
  intros a b. unfold str_concat.
  destruct a as [|x a]; destruct b as [|y b]; simpl;
    intuition congruence.
Qed.

Theorem str_byte_at_concat_left : forall a b i,
  (i < str_len a)%nat ->
  str_byte_at (str_concat a b) i = str_byte_at a i.
Proof.
  intros a b i Hi. unfold str_concat, str_byte_at, str_len in *.
  rewrite nth_error_app1 by lia. reflexivity.
Qed.

Theorem str_byte_at_concat_right : forall a b i,
  str_byte_at (str_concat a b) (str_len a + i)%nat =
  str_byte_at b i.
Proof.
  intros a b i. unfold str_concat, str_byte_at, str_len.
  rewrite nth_error_app2 by lia.
  replace (length a + i - length a)%nat with i by lia.
  reflexivity.
Qed.

(* ---- HashMap: model is an association list with unique
   keys.  Real HashMap<K,V> (std/hashmap.nx) put inserts or
   replaces (returning true iff insertion), get returns
   Option.  Hashing, probing, iteration order, removal and
   capacity are not modelled. *)
Definition hm := list (Z * Z).

Fixpoint hm_get (m : hm) (k : Z) : option Z :=
  match m with
  | [] => None
  | (k', v) :: t => if Z.eq_dec k k' then Some v else hm_get t k
  end.

Fixpoint hm_put (m : hm) (k v : Z) : hm :=
  match m with
  | [] => [(k, v)]
  | (k', v') :: t =>
      if Z.eq_dec k k' then (k, v) :: t
      else (k', v') :: hm_put t k v
  end.

Definition hm_len (m : hm) : nat := length m.
Definition hm_keys (m : hm) : list Z := map fst m.

Theorem hm_get_put_same : forall m k v,
  hm_get (hm_put m k v) k = Some v.
Proof.
  induction m as [|[k' v'] t IH]; intros k v; simpl.
  - destruct (Z.eq_dec k k); congruence.
  - destruct (Z.eq_dec k k') as [E|E]; simpl.
    + destruct (Z.eq_dec k k); congruence.
    + destruct (Z.eq_dec k k'); [congruence|apply IH].
Qed.

Theorem hm_get_put_other : forall m k v k2,
  k2 <> k -> hm_get (hm_put m k v) k2 = hm_get m k2.
Proof.
  induction m as [|[k' v'] t IH]; intros k v k2 Hne; simpl.
  - destruct (Z.eq_dec k2 k); congruence.
  - destruct (Z.eq_dec k k') as [E|E]; simpl.
    + destruct (Z.eq_dec k2 k) as [E2|E2]; [congruence|].
      destruct (Z.eq_dec k2 k'); congruence.
    + destruct (Z.eq_dec k2 k') as [E2|E2]; [reflexivity|].
      apply IH. exact Hne.
Qed.

Theorem hm_put_len_le_succ : forall m k v,
  (hm_len (hm_put m k v) <= S (hm_len m))%nat.
Proof.
  induction m as [|[k' v'] t IH]; intros k v;
    unfold hm_len in *; simpl.
  - lia.
  - destruct (Z.eq_dec k k'); simpl.
    + lia.
    + specialize (IH k v). lia.
Qed.

Theorem hm_put_len_replace : forall m k v w,
  hm_get m k = Some w -> hm_len (hm_put m k v) = hm_len m.
Proof.
  induction m as [|[k' v'] t IH]; intros k v w Hg;
    unfold hm_len in *; simpl in *.
  - discriminate.
  - destruct (Z.eq_dec k k') as [E|E]; simpl.
    + reflexivity.
    + rewrite (IH k v w Hg). reflexivity.
Qed.

Theorem hm_put_len_insert : forall m k v,
  hm_get m k = None -> hm_len (hm_put m k v) = S (hm_len m).
Proof.
  induction m as [|[k' v'] t IH]; intros k v Hg;
    unfold hm_len in *; simpl in *.
  - reflexivity.
  - destruct (Z.eq_dec k k') as [E|E]; simpl in *.
    + discriminate.
    + rewrite (IH k v Hg). reflexivity.
Qed.

Lemma hm_keys_put_subset : forall m k v x,
  In x (hm_keys (hm_put m k v)) -> x = k \/ In x (hm_keys m).
Proof.
  induction m as [|[k' v'] t IH]; intros k v x Hin;
    unfold hm_keys in *; simpl in *.
  - destruct Hin as [H|[]]. left. symmetry. exact H.
  - destruct (Z.eq_dec k k') as [E|E]; simpl in *.
    + destruct Hin as [H|H].
      * left. symmetry. exact H.
      * right. right. exact H.
    + destruct Hin as [H|H].
      * right. left. exact H.
      * destruct (IH k v x H) as [H1|H1].
        -- left. exact H1.
        -- right. right. exact H1.
Qed.

Theorem hm_put_keys_nodup : forall m k v,
  NoDup (hm_keys m) -> NoDup (hm_keys (hm_put m k v)).
Proof.
  induction m as [|[k' v'] t IH]; intros k v Hnd;
    unfold hm_keys in *; simpl in *.
  - constructor; [simpl; tauto|constructor].
  - inversion Hnd as [|? ? Hnotin Hnd']; subst.
    destruct (Z.eq_dec k k') as [E|E]; simpl.
    + subst k. constructor; assumption.
    + constructor.
      * intro Hin.
        destruct (hm_keys_put_subset t k v k' Hin) as [H1|H1].
        -- apply E. symmetry. exact H1.
        -- apply Hnotin. exact H1.
      * apply IH. exact Hnd'.
Qed.

Theorem hm_put_idempotent : forall m k v,
  hm_put (hm_put m k v) k v = hm_put m k v.
Proof.
  induction m as [|[k' v'] t IH]; intros k v; simpl.
  - destruct (Z.eq_dec k k); congruence.
  - destruct (Z.eq_dec k k') as [E|E]; simpl.
    + destruct (Z.eq_dec k k); congruence.
    + destruct (Z.eq_dec k k'); [congruence|].
      rewrite IH. reflexivity.
Qed.

Theorem hm_get_none_not_key : forall m k,
  NoDup (hm_keys m) -> hm_get m k = None -> ~ In k (hm_keys m).
Proof.
  induction m as [|[k' v'] t IH]; intros k Hnd Hg;
    unfold hm_keys in *; simpl in *.
  - tauto.
  - inversion Hnd as [|? ? Hnotin Hnd']; subst.
    destruct (Z.eq_dec k k') as [E|E].
    + discriminate.
    + intro Hin. destruct Hin as [H|H].
      * apply E. symmetry. exact H.
      * exact (IH k Hnd' Hg H).
Qed.

(* ---- Sort: insertion sort model.  The contract proved is
   exactly the one std/sort.nx documents for its sorts:
   output is sorted (non-decreasing) and a permutation of
   the input, even the permutation half holding regardless
   of comparator behaviour in the real library.  Stability,
   comparator generality, NaN order and complexity are NOT
   modelled here (this insertion sort is not the real
   merge/introsort and makes no stability claim). *)
Inductive sorted_lb (lo : Z) : list Z -> Prop :=
  | slb_nil : sorted_lb lo []
  | slb_cons : forall x t,
      lo <= x -> sorted_lb x t -> sorted_lb lo (x :: t).

Definition sorted_list (l : list Z) : Prop :=
  exists lo, sorted_lb lo l.

Fixpoint insert_sorted (x : Z) (l : list Z) : list Z :=
  match l with
  | [] => [x]
  | y :: t => if Z_le_dec x y then x :: y :: t
              else y :: insert_sorted x t
  end.

Fixpoint isort (l : list Z) : list Z :=
  match l with
  | [] => []
  | x :: t => insert_sorted x (isort t)
  end.

Lemma sorted_lb_all_ge : forall lo l x,
  sorted_lb lo l -> In x l -> lo <= x.
Proof.
  intros lo l x H Hin. revert lo H.
  induction l as [|y t IH]; intros lo H; simpl in Hin.
  - contradiction.
  - inversion H as [|? ? Hle Htail]; subst.
    destruct Hin as [Heq|Hin].
    + subst. exact Hle.
    + assert (y <= x) by (apply (IH Hin y Htail)). lia.
Qed.

Lemma insert_sorted_lb : forall l lo x,
  sorted_lb lo l -> lo <= x -> sorted_lb lo (insert_sorted x l).
Proof.
  induction l as [|y t IH]; intros lo x H Hlox; simpl.
  - constructor; [exact Hlox|constructor].
  - inversion H as [|? ? Hloy Htail]; subst.
    destruct (Z_le_dec x y) as [Hxy|Hxy].
    + constructor; [exact Hlox|].
      constructor; [exact Hxy|exact Htail].
    + constructor; [exact Hloy|].
      apply IH; [exact Htail|lia].
Qed.

Lemma insert_sorted_lb_head : forall l lo x,
  sorted_lb lo l -> x <= lo -> sorted_lb x (insert_sorted x l).
Proof.
  induction l as [|y t IH]; intros lo x H Hxlo; simpl.
  - constructor; [lia|constructor].
  - inversion H as [|? ? Hloy Htail]; subst.
    destruct (Z_le_dec x y) as [Hxy|Hxy].
    + constructor; [lia|].
      constructor; [exact Hxy|exact Htail].
    + lia.
Qed.

Lemma insert_sorted_sorted : forall l x,
  sorted_list l -> sorted_list (insert_sorted x l).
Proof.
  intros l x [lo H].
  destruct (Z_le_dec lo x) as [Hle|Hle].
  - exists lo. apply insert_sorted_lb; assumption.
  - exists x. apply insert_sorted_lb_head with (lo := lo);
      [exact H|lia].
Qed.

Lemma insert_sorted_perm : forall l x,
  Permutation (x :: l) (insert_sorted x l).
Proof.
  induction l as [|y t IH]; intro x; simpl.
  - apply Permutation_refl.
  - destruct (Z_le_dec x y) as [_|_].
    + apply Permutation_refl.
    + eapply Permutation_trans.
      * apply perm_swap.
      * apply perm_skip. apply IH.
Qed.

Theorem isort_perm : forall l, Permutation l (isort l).
Proof.
  induction l as [|x t IH]; simpl.
  - apply Permutation_refl.
  - eapply Permutation_trans.
    + apply perm_skip. exact IH.
    + apply insert_sorted_perm.
Qed.

Theorem isort_sorted : forall l, sorted_list (isort l).
Proof.
  induction l as [|x t IH]; simpl.
  - exists 0. constructor.
  - apply insert_sorted_sorted. exact IH.
Qed.

(* The sort contract as a specification predicate, so the
   statement is about any implementation meeting it, with
   isort as the model witness. *)
Definition sort_spec (f : list Z -> list Z) : Prop :=
  forall l, sorted_list (f l) /\ Permutation l (f l).

Theorem isort_meets_sort_spec : sort_spec isort.
Proof.
  intro l. split; [apply isort_sorted|apply isort_perm].
Qed.

Theorem sort_spec_len : forall f l,
  sort_spec f -> length (f l) = length l.
Proof.
  intros f l Hf. destruct (Hf l) as [_ Hperm].
  symmetry. apply Permutation_length. exact Hperm.
Qed.

Theorem sort_spec_in : forall f l x,
  sort_spec f -> (In x (f l) <-> In x l).
Proof.
  intros f l x Hf. destruct (Hf l) as [_ Hperm].
  split; intro Hin.
  - eapply Permutation_in; [apply Permutation_sym; exact Hperm|exact Hin].
  - eapply Permutation_in; [exact Hperm|exact Hin].
Qed.

Theorem sorted_list_adjacent : forall x y t,
  sorted_list (x :: y :: t) -> x <= y /\ sorted_list (y :: t).
Proof.
  intros x y t [lo H].
  inversion H as [|? ? Hlox Htail]; subst.
  inversion Htail as [|? ? Hxy Htail2]; subst.
  split; [exact Hxy|exists y; constructor; [lia|exact Htail2]].
Qed.

Theorem isort_len : forall l, length (isort l) = length l.
Proof.
  intro l. apply sort_spec_len. apply isort_meets_sort_spec.
Qed.

(* ============================================================ *)
(* 2. Inferred effects soundness (item 11 analyzer model)      *)
(*                                                              *)
(* Real analyzer: nx effects infers, per function, a           *)
(* transitive summary over fs clock network env random         *)
(* process unsafe ffi io.  Unknown callees, calls through      *)
(* values, unsafe blocks and extern calls are top (all         *)
(* effects).  Model: a call graph (edges), a direct-effect     *)
(* set per node, and a node kind.  Inferred = effects of       *)
(* any reachable node, top if any reachable node is            *)
(* unknown/unsafe/extern.  Soundness is relative to the        *)
(* stated assumption that a performed effect at a node is      *)
(* in its direct set or the node is top, and that execution    *)
(* only reaches graph-reachable nodes.  Whether the real       *)
(* token-stream analyzer's direct sets / edges faithfully      *)
(* capture a real program is trusted/differential, not         *)
(* proved here (imports are not followed by the real tool,     *)
(* methods resolve by name: documented over-approximation).    *)
(* ============================================================ *)

Inductive effect : Type :=
  | EFs | EClock | ENetwork | EEnv
  | ERandom | EProcess | EUnsafe | EFfi | EIo.

Definition all_effects : list effect :=
  [EFs; EClock; ENetwork; EEnv; ERandom; EProcess;
   EUnsafe; EFfi; EIo].

Theorem all_effects_complete : forall e, In e all_effects.
Proof.
  intro e. unfold all_effects. destruct e; simpl; tauto.
Qed.

Definition eset := effect -> bool.
Definition eset_empty : eset := fun _ => false.
Definition eset_top : eset := fun _ => true.
Definition eset_union (a b : eset) : eset :=
  fun e => orb (a e) (b e).
Definition eset_subset (a b : eset) : Prop :=
  forall e, a e = true -> b e = true.
Definition eset_pure (a : eset) : Prop :=
  forall e, a e = false.

Theorem eset_union_subset_l : forall a b,
  eset_subset a (eset_union a b).
Proof.
  intros a b e H. unfold eset_union. rewrite H. reflexivity.
Qed.

Theorem eset_subset_top : forall a, eset_subset a eset_top.
Proof. intros a e _. reflexivity. Qed.

Inductive node_kind : Type :=
  | KKnown
  | KUnknownCallee
  | KUnsafeBlock
  | KExternCall.

Definition kind_is_top (k : node_kind) : bool :=
  match k with
  | KKnown => false
  | KUnknownCallee | KUnsafeBlock | KExternCall => true
  end.

(* Reachability in the call graph: reflexive-transitive
   closure of the edge list. *)
Inductive reachable (edges : list (nat * nat)) : nat -> nat -> Prop :=
  | reach_refl : forall f, reachable edges f f
  | reach_step : forall f g h,
      In (f, g) edges -> reachable edges g h ->
      reachable edges f h.

Theorem reachable_edge : forall edges f g,
  In (f, g) edges -> reachable edges f g.
Proof.
  intros edges f g H.
  eapply reach_step; [exact H|apply reach_refl].
Qed.

Theorem reachable_trans : forall edges f g h,
  reachable edges f g -> reachable edges g h ->
  reachable edges f h.
Proof.
  intros edges f g h H1. revert h.
  induction H1 as [f|f g' h' Hedge _ IH]; intros h H2.
  - exact H2.
  - eapply reach_step; [exact Hedge|apply IH; exact H2].
Qed.

(* Inferred effect set, as a predicate: e is inferred for f
   iff some reachable node performs e directly or is top. *)
Definition inferred (edges : list (nat * nat))
    (direct : nat -> eset) (kind : nat -> node_kind)
    (f : nat) (e : effect) : Prop :=
  exists g, reachable edges f g /\
    (direct g e = true \/ kind_is_top (kind g) = true).

Definition inferred_pure edges direct kind f : Prop :=
  forall e, ~ inferred edges direct kind f e.

Theorem inferred_direct : forall edges direct kind f e,
  direct f e = true -> inferred edges direct kind f e.
Proof.
  intros edges direct kind f e H.
  exists f. split; [apply reach_refl|left; exact H].
Qed.

Theorem inferred_top_self : forall edges direct kind f e,
  kind_is_top (kind f) = true ->
  inferred edges direct kind f e.
Proof.
  intros edges direct kind f e H.
  exists f. split; [apply reach_refl|right; exact H].
Qed.

(* Unknown / unsafe / extern are top, hence never pure:
   every effect is inferred, in particular the set is
   non-empty, so no such node can be reported pure. *)
Theorem inferred_unknown_top : forall edges direct kind f e,
  kind f = KUnknownCallee -> inferred edges direct kind f e.
Proof.
  intros edges direct kind f e H.
  apply inferred_top_self. rewrite H. reflexivity.
Qed.

Theorem inferred_unsafe_top : forall edges direct kind f e,
  kind f = KUnsafeBlock -> inferred edges direct kind f e.
Proof.
  intros edges direct kind f e H.
  apply inferred_top_self. rewrite H. reflexivity.
Qed.

Theorem inferred_extern_top : forall edges direct kind f e,
  kind f = KExternCall -> inferred edges direct kind f e.
Proof.
  intros edges direct kind f e H.
  apply inferred_top_self. rewrite H. reflexivity.
Qed.

Theorem top_never_pure : forall edges direct kind f,
  kind_is_top (kind f) = true ->
  ~ inferred_pure edges direct kind f.
Proof.
  intros edges direct kind f Htop Hpure.
  exact (Hpure EFs (inferred_top_self edges direct kind f EFs Htop)).
Qed.

Theorem unknown_never_pure : forall edges direct kind f,
  kind f = KUnknownCallee ->
  ~ inferred_pure edges direct kind f.
Proof.
  intros edges direct kind f H.
  apply top_never_pure. rewrite H. reflexivity.
Qed.

(* Transitive closure: a callee's inferred effects are the
   caller's, through one edge and through any path.  This
   is the "hidden effects are still reported" property. *)
Theorem inferred_callee : forall edges direct kind f g e,
  In (f, g) edges -> inferred edges direct kind g e ->
  inferred edges direct kind f e.
Proof.
  intros edges direct kind f g e Hedge [h [Hreach H]].
  exists h. split; [|exact H].
  eapply reachable_trans; [apply reachable_edge; exact Hedge|exact Hreach].
Qed.

Theorem inferred_transitive : forall edges direct kind f g e,
  reachable edges f g -> inferred edges direct kind g e ->
  inferred edges direct kind f e.
Proof.
  intros edges direct kind f g e Hfg [h [Hreach H]].
  exists h. split; [|exact H].
  eapply reachable_trans; eassumption.
Qed.

Theorem inferred_top_reachable : forall edges direct kind f g e,
  reachable edges f g -> kind_is_top (kind g) = true ->
  inferred edges direct kind f e.
Proof.
  intros edges direct kind f g e Hreach Htop.
  exists g. split; [exact Hreach|right; exact Htop].
Qed.

(* Soundness, superset form.  Actual performed effects are
   given by [performs]; the two assumptions are explicit:
   execution from f only performs effects at reachable
   nodes, and a performed effect is in the node's direct
   set unless the node is top.  Under those, every actual
   effect is inferred: inferred is a superset of actual. *)
Definition actual_effect (edges : list (nat * nat))
    (performs : nat -> eset) (f : nat) (e : effect) : Prop :=
  exists g, reachable edges f g /\ performs g e = true.

Theorem inferred_superset_actual :
  forall edges direct kind performs f e,
    (forall g e', performs g e' = true ->
       direct g e' = true \/ kind_is_top (kind g) = true) ->
    actual_effect edges performs f e ->
    inferred edges direct kind f e.
Proof.
  intros edges direct kind performs f e Hsound
    [g [Hreach Hperf]].
  exists g. split; [exact Hreach|].
  apply Hsound. exact Hperf.
Qed.

(* Trace form of the same statement: any effect event in a
   valid execution trace from f is inferred for f. *)
Definition trace_valid (edges : list (nat * nat))
    (direct : nat -> eset) (kind : nat -> node_kind)
    (f : nat) (trace : list (nat * effect)) : Prop :=
  forall g e, In (g, e) trace ->
    reachable edges f g /\
    (direct g e = true \/ kind_is_top (kind g) = true).

Theorem trace_effect_inferred :
  forall edges direct kind f trace g e,
    trace_valid edges direct kind f trace ->
    In (g, e) trace ->
    inferred edges direct kind f e.
Proof.
  intros edges direct kind f trace g e Hvalid Hin.
  destruct (Hvalid g e Hin) as [Hreach H].
  exists g. split; assumption.
Qed.

(* Least-ness: inferred is the smallest such summary.  Any
   set S covering direct/top effects of all reachable nodes
   covers the inferred set.  Together with soundness this
   pins the model as the least fixpoint, not an arbitrary
   over-approximation. *)
Theorem inferred_least :
  forall edges direct kind f (S : effect -> Prop),
    (forall g e, reachable edges f g ->
       (direct g e = true \/ kind_is_top (kind g) = true) ->
       S e) ->
    forall e, inferred edges direct kind f e -> S e.
Proof.
  intros edges direct kind f S HS e [g [Hreach H]].
  exact (HS g e Hreach H).
Qed.

(* Monotonicity: enlarging direct sets, or turning nodes
   top, can only enlarge the inferred set.  (The real
   analyzer's name-based over-approximation is safe in
   exactly this direction.) *)
Theorem inferred_monotone :
  forall edges direct direct' kind kind' f e,
    (forall g, eset_subset (direct g) (direct' g)) ->
    (forall g, kind_is_top (kind g) = true ->
               kind_is_top (kind' g) = true) ->
    inferred edges direct kind f e ->
    inferred edges direct' kind' f e.
Proof.
  intros edges direct direct' kind kind' f e Hdir Hkind
    [g [Hreach [H|H]]].
  - exists g. split; [exact Hreach|left].
    exact (Hdir g e H).
  - exists g. split; [exact Hreach|right].
    exact (Hkind g H).
Qed.

(* Purity characterisation, necessary direction: a pure
   summary implies no direct effects and a known (non-top)
   node, and every reachable callee is itself pure. *)
Theorem pure_no_direct : forall edges direct kind f,
  inferred_pure edges direct kind f ->
  eset_pure (direct f) /\ kind f = KKnown.
Proof.
  intros edges direct kind f Hpure. split.
  - intro e. destruct (direct f e) eqn:E; [|reflexivity].
    exfalso. exact (Hpure e (inferred_direct edges direct kind f e E)).
  - destruct (kind f) eqn:E; try reflexivity.
    + exfalso. exact (unknown_never_pure edges direct kind f E Hpure).
    + exfalso. apply (top_never_pure edges direct kind f);
        [rewrite E; reflexivity|exact Hpure].
    + exfalso. apply (top_never_pure edges direct kind f);
        [rewrite E; reflexivity|exact Hpure].
Qed.

Theorem pure_callee_pure : forall edges direct kind f g,
  inferred_pure edges direct kind f ->
  reachable edges f g ->
  inferred_pure edges direct kind g.
Proof.
  intros edges direct kind f g Hpure Hreach e Hinferred.
  exact (Hpure e (inferred_transitive edges direct kind f g e
                    Hreach Hinferred)).
Qed.

(* ============================================================ *)
(* 3. Transpiler subset preservation (item 17, c2nix model)    *)
(*                                                              *)
(* Real tool: tools/c2nix.py transpiles a defined C subset     *)
(* to Nox, labelled UNSAFE UNTIL CLEANED, with per-site         *)
(* divergences.  Model: a small expression subset with         *)
(* separate C and Nox ASTs and a structural translation.       *)
(* C signed overflow / division by zero / INT_MIN/-1 are UB:   *)
(* modelled as None (no defined value).  Nox checked           *)
(* arithmetic traps: modelled as Trap.  Unsigned arithmetic    *)
(* wraps exactly in both (real tool emits wrapping ops).      *)
(* Preservation is exact on the subset: defined C value iff    *)
(* same Nox value; C UB iff Nox trap.  The divergence is       *)
(* therefore precisely the UB cases, labelled, never a         *)
(* silently different value.  Pointers, structs, control       *)
(* flow beyond conditional, libc, promotions beyond i32 and    *)
(* the rest of the real subset are not modelled.               *)
(* ============================================================ *)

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

(* Two's-complement wrap to the i32 representative range,
   the value wrapping_* produces for unsigned arithmetic. *)
Definition wrap32 (n : Z) : Z :=
  ((n + 2147483648) mod 4294967296) - 2147483648.

Theorem wrap32_in_i32 : forall n, in_i32 (wrap32 n).
Proof.
  intro n. unfold wrap32, in_i32, i32_min, i32_max.
  pose proof (Z.mod_pos_bound (n + 2147483648) 4294967296
                ltac:(lia)) as [H1 H2].
  lia.
Qed.

Theorem wrap32_id : forall n, in_i32 n -> wrap32 n = n.
Proof.
  intros n [H1 H2]. unfold wrap32, i32_min, i32_max in *.
  rewrite Z.mod_small by lia. lia.
Qed.

Inductive cexpr : Type :=
  | CLit (n : Z)
  | CVar (x : nat)
  | CAdd (a b : cexpr)
  | CSub (a b : cexpr)
  | CMul (a b : cexpr)
  | CDiv (a b : cexpr)
  | CNeg (a : cexpr)
  | CLt (a b : cexpr)
  | CUAdd (a b : cexpr)      (* unsigned +, wraps *)
  | CIf (c a b : cexpr).

Inductive nexpr : Type :=
  | NLit (n : Z)
  | NVar (x : nat)
  | NAdd (a b : nexpr)
  | NSub (a b : nexpr)
  | NMul (a b : nexpr)
  | NDiv (a b : nexpr)
  | NNeg (a : nexpr)
  | NLt (a b : nexpr)
  | NWrapAdd (a b : nexpr)   (* wrapping_add *)
  | NIf (c a b : nexpr).

Fixpoint translate (e : cexpr) : nexpr :=
  match e with
  | CLit n => NLit n
  | CVar x => NVar x
  | CAdd a b => NAdd (translate a) (translate b)
  | CSub a b => NSub (translate a) (translate b)
  | CMul a b => NMul (translate a) (translate b)
  | CDiv a b => NDiv (translate a) (translate b)
  | CNeg a => NNeg (translate a)
  | CLt a b => NLt (translate a) (translate b)
  | CUAdd a b => NWrapAdd (translate a) (translate b)
  | CIf c a b => NIf (translate c) (translate a) (translate b)
  end.

Definition env := nat -> Z.

(* C evaluation: None = undefined behaviour (signed
   overflow, division by zero, INT_MIN/-1, out-of-range
   literal/variable value). *)
Definition c_checked (n : Z) : option Z :=
  if in_i32b n then Some n else None.

Fixpoint eval_c (en : env) (e : cexpr) : option Z :=
  match e with
  | CLit n => c_checked n
  | CVar x => c_checked (en x)
  | CAdd a b =>
      match eval_c en a, eval_c en b with
      | Some x, Some y => c_checked (x + y)
      | _, _ => None
      end
  | CSub a b =>
      match eval_c en a, eval_c en b with
      | Some x, Some y => c_checked (x - y)
      | _, _ => None
      end
  | CMul a b =>
      match eval_c en a, eval_c en b with
      | Some x, Some y => c_checked (x * y)
      | _, _ => None
      end
  | CDiv a b =>
      match eval_c en a, eval_c en b with
      | Some x, Some y =>
          if Z.eq_dec y 0 then None else c_checked (Z.quot x y)
      | _, _ => None
      end
  | CNeg a =>
      match eval_c en a with
      | Some x => c_checked (- x)
      | None => None
      end
  | CLt a b =>
      match eval_c en a, eval_c en b with
      | Some x, Some y => Some (if x <? y then 1 else 0)
      | _, _ => None
      end
  | CUAdd a b =>
      match eval_c en a, eval_c en b with
      | Some x, Some y => Some (wrap32 (x + y))
      | _, _ => None
      end
  | CIf c a b =>
      match eval_c en c with
      | Some x => if Z.eq_dec x 0 then eval_c en b
                  else eval_c en a
      | None => None
      end
  end.

Inductive noutcome : Type :=
  | NDone (v : Z)
  | NTrap.

Definition n_checked (n : Z) : noutcome :=
  if in_i32b n then NDone n else NTrap.

Fixpoint eval_n (en : env) (e : nexpr) : noutcome :=
  match e with
  | NLit n => n_checked n
  | NVar x => n_checked (en x)
  | NAdd a b =>
      match eval_n en a, eval_n en b with
      | NDone x, NDone y => n_checked (x + y)
      | _, _ => NTrap
      end
  | NSub a b =>
      match eval_n en a, eval_n en b with
      | NDone x, NDone y => n_checked (x - y)
      | _, _ => NTrap
      end
  | NMul a b =>
      match eval_n en a, eval_n en b with
      | NDone x, NDone y => n_checked (x * y)
      | _, _ => NTrap
      end
  | NDiv a b =>
      match eval_n en a, eval_n en b with
      | NDone x, NDone y =>
          if Z.eq_dec y 0 then NTrap else n_checked (Z.quot x y)
      | _, _ => NTrap
      end
  | NNeg a =>
      match eval_n en a with
      | NDone x => n_checked (- x)
      | NTrap => NTrap
      end
  | NLt a b =>
      match eval_n en a, eval_n en b with
      | NDone x, NDone y => NDone (if x <? y then 1 else 0)
      | _, _ => NTrap
      end
  | NWrapAdd a b =>
      match eval_n en a, eval_n en b with
      | NDone x, NDone y => NDone (wrap32 (x + y))
      | _, _ => NTrap
      end
  | NIf c a b =>
      match eval_n en c with
      | NDone x => if Z.eq_dec x 0 then eval_n en b
                   else eval_n en a
      | NTrap => NTrap
      end
  end.

(* Exact preservation on the subset, both directions, and
   the divergence characterisation.  Proved together by
   induction: the two evaluations agree case by case. *)
Lemma translate_eval_eq : forall en e,
  eval_n en (translate e) =
  match eval_c en e with
  | Some v => NDone v
  | None => NTrap
  end.
Proof.
  intros en e. revert en.
  induction e as [n|x|a IHa b IHb|a IHa b IHb|a IHa b IHb
                 |a IHa b IHb|a IHa|a IHa b IHb|a IHa b IHb
                 |c IHc a IHa b IHb];
    intro en; simpl; unfold c_checked, n_checked in *.
  - destruct (in_i32b n); reflexivity.
  - destruct (in_i32b (en x)); reflexivity.
  - rewrite IHa, IHb.
    destruct (eval_c en a) as [x|]; destruct (eval_c en b) as [y|];
      simpl; try reflexivity.
    destruct (in_i32b (x + y)); reflexivity.
  - rewrite IHa, IHb.
    destruct (eval_c en a) as [x|]; destruct (eval_c en b) as [y|];
      simpl; try reflexivity.
    destruct (in_i32b (x - y)); reflexivity.
  - rewrite IHa, IHb.
    destruct (eval_c en a) as [x|]; destruct (eval_c en b) as [y|];
      simpl; try reflexivity.
    destruct (in_i32b (x * y)); reflexivity.
  - rewrite IHa, IHb.
    destruct (eval_c en a) as [x|]; destruct (eval_c en b) as [y|];
      simpl; try reflexivity.
    destruct (Z.eq_dec y 0); [reflexivity|].
    destruct (in_i32b (Z.quot x y)); reflexivity.
  - rewrite IHa.
    destruct (eval_c en a) as [x|]; simpl; [|reflexivity].
    destruct (in_i32b (- x)); reflexivity.
  - rewrite IHa, IHb.
    destruct (eval_c en a) as [x|]; destruct (eval_c en b) as [y|];
      simpl; reflexivity.
  - rewrite IHa, IHb.
    destruct (eval_c en a) as [x|]; destruct (eval_c en b) as [y|];
      simpl; reflexivity.
  - rewrite IHc.
    destruct (eval_c en c) as [x|]; simpl; [|reflexivity].
    destruct (Z.eq_dec x 0); [apply IHb|apply IHa].
Qed.

Theorem translate_preserves : forall en e v,
  eval_c en e = Some v <-> eval_n en (translate e) = NDone v.
Proof.
  intros en e v. rewrite translate_eval_eq.
  destruct (eval_c en e) as [w|]; split; congruence.
Qed.

Theorem translate_divergence : forall en e,
  eval_c en e = None <-> eval_n en (translate e) = NTrap.
Proof.
  intros en e. split; intro H.
  - destruct (eval_n en (translate e)) as [v|] eqn:E;
      [|reflexivity].
    apply translate_preserves in E. congruence.
  - destruct (eval_c en e) as [v|] eqn:E; [|reflexivity].
    apply translate_preserves in E. congruence.
Qed.

(* Labelled divergences, concrete: signed overflow, division
   by zero and INT_MIN / -1 are C UB (None) and Nox traps,
   never wrapped values.  Unsigned wrap is exact in both. *)
Theorem divergence_signed_overflow :
  eval_c (fun _ => 0) (CAdd (CLit i32_max) (CLit 1)) = None /\
  eval_n (fun _ => 0)
    (translate (CAdd (CLit i32_max) (CLit 1))) = NTrap.
Proof. split; reflexivity. Qed.

Theorem divergence_div_zero :
  eval_c (fun _ => 0) (CDiv (CLit 1) (CLit 0)) = None /\
  eval_n (fun _ => 0)
    (translate (CDiv (CLit 1) (CLit 0))) = NTrap.
Proof. split; reflexivity. Qed.

Theorem divergence_intmin_div_neg1 :
  eval_c (fun _ => 0) (CDiv (CLit i32_min) (CLit (-1))) = None /\
  eval_n (fun _ => 0)
    (translate (CDiv (CLit i32_min) (CLit (-1)))) = NTrap.
Proof. split; reflexivity. Qed.

Theorem unsigned_wrap_exact :
  eval_c (fun _ => 0) (CUAdd (CLit i32_max) (CLit 1)) =
    Some i32_min /\
  eval_n (fun _ => 0)
    (translate (CUAdd (CLit i32_max) (CLit 1))) = NDone i32_min.
Proof. split; reflexivity. Qed.

(* Defined values on either side are always in i32 range:
   no out-of-range value is ever produced by the subset. *)
Theorem eval_c_in_range : forall en e v,
  eval_c en e = Some v -> in_i32 v.
Proof.
  intros en e. revert en.
  induction e as [n|x|a IHa b IHb|a IHa b IHb|a IHa b IHb
                 |a IHa b IHb|a IHa|a IHa b IHb|a IHa b IHb
                 |c IHc a IHa b IHb];
    intros en v H; simpl in H; unfold c_checked in H.
  - destruct (in_i32b n) eqn:E; [|discriminate].
    inversion H; subst. apply in_i32b_true. exact E.
  - destruct (in_i32b (en x)) eqn:E; [|discriminate].
    inversion H; subst. apply in_i32b_true. exact E.
  - destruct (eval_c en a) as [x|]; [|discriminate].
    destruct (eval_c en b) as [y|]; [|discriminate].
    destruct (in_i32b (x + y)) eqn:E; [|discriminate].
    inversion H; subst. apply in_i32b_true. exact E.
  - destruct (eval_c en a) as [x|]; [|discriminate].
    destruct (eval_c en b) as [y|]; [|discriminate].
    destruct (in_i32b (x - y)) eqn:E; [|discriminate].
    inversion H; subst. apply in_i32b_true. exact E.
  - destruct (eval_c en a) as [x|]; [|discriminate].
    destruct (eval_c en b) as [y|]; [|discriminate].
    destruct (in_i32b (x * y)) eqn:E; [|discriminate].
    inversion H; subst. apply in_i32b_true. exact E.
  - destruct (eval_c en a) as [x|]; [|discriminate].
    destruct (eval_c en b) as [y|]; [|discriminate].
    destruct (Z.eq_dec y 0); [discriminate|].
    destruct (in_i32b (Z.quot x y)) eqn:E; [|discriminate].
    inversion H; subst. apply in_i32b_true. exact E.
  - destruct (eval_c en a) as [x|]; [|discriminate].
    destruct (in_i32b (- x)) eqn:E; [|discriminate].
    inversion H; subst. apply in_i32b_true. exact E.
  - destruct (eval_c en a) as [x|]; [|discriminate].
    destruct (eval_c en b) as [y|]; [|discriminate].
    inversion H; subst. unfold in_i32, i32_min, i32_max.
    destruct (x <? y); lia.
  - destruct (eval_c en a) as [x|]; [|discriminate].
    destruct (eval_c en b) as [y|]; [|discriminate].
    inversion H; subst. apply wrap32_in_i32.
  - destruct (eval_c en c) as [x|]; [|discriminate].
    destruct (Z.eq_dec x 0).
    + eapply IHb. exact H.
    + eapply IHa. exact H.
Qed.

Theorem eval_n_in_range : forall en e v,
  eval_n en (translate e) = NDone v -> in_i32 v.
Proof.
  intros en e v H.
  apply translate_preserves in H.
  eapply eval_c_in_range. exact H.
Qed.

(* ============================================================ *)
(* 4. Safety profile checker soundness (item 20 model)         *)
(*                                                              *)
(* Real tool: tools/safety_profile.py.  SP001 explicit panic   *)
(* always error; SP002 panic sites proven/unproven, unproven   *)
(* warns by default and errors under --strict, definite        *)
(* panics always error; SP003 allocation always error;         *)
(* SP004 unbounded loops error; SP005 recursion error;         *)
(* SP006 unsafe/extern inventoried, error only with            *)
(* --forbid-unsafe.  Model: statements built from classified   *)
(* leaves.  Soundness is relative to the classification:       *)
(* the theorem says an accepted program contains no leaf of    *)
(* the forbidden classes.  Whether the real token-stream       *)
(* checker classifies every real construct correctly (name-    *)
(* based detection, imports not followed) is trusted/          *)
(* differential, not proved.  The non-strict limit is proved   *)
(* as a counterexample, not hidden: non-strict acceptance      *)
(* does NOT imply no-panic.                                    *)
(* ============================================================ *)

Inductive leaf_kind : Type :=
  | LSafe
  | LExplicitPanic
  | LDefinitePanic
  | LUnprovenPanicSite
  | LAlloc
  | LRecursion
  | LUnsafe
  | LExtern.

Inductive sstmt : Type :=
  | SLeaf (k : leaf_kind)
  | SSeq (a b : sstmt)
  | SIf (a b : sstmt)
  | SLoopBounded (body : sstmt)
  | SLoopUnbounded (body : sstmt).

Inductive may_panic : sstmt -> Prop :=
  | mp_explicit : may_panic (SLeaf LExplicitPanic)
  | mp_definite : may_panic (SLeaf LDefinitePanic)
  | mp_unproven : may_panic (SLeaf LUnprovenPanicSite)
  | mp_seq_l : forall a b, may_panic a -> may_panic (SSeq a b)
  | mp_seq_r : forall a b, may_panic b -> may_panic (SSeq a b)
  | mp_if_l : forall a b, may_panic a -> may_panic (SIf a b)
  | mp_if_r : forall a b, may_panic b -> may_panic (SIf a b)
  | mp_loop_b : forall s, may_panic s -> may_panic (SLoopBounded s)
  | mp_loop_u : forall s, may_panic s -> may_panic (SLoopUnbounded s).

(* Panic that is explicit or definite: rejected in both modes. *)
Inductive may_panic_hard : sstmt -> Prop :=
  | mph_explicit : may_panic_hard (SLeaf LExplicitPanic)
  | mph_definite : may_panic_hard (SLeaf LDefinitePanic)
  | mph_seq_l : forall a b, may_panic_hard a -> may_panic_hard (SSeq a b)
  | mph_seq_r : forall a b, may_panic_hard b -> may_panic_hard (SSeq a b)
  | mph_if_l : forall a b, may_panic_hard a -> may_panic_hard (SIf a b)
  | mph_if_r : forall a b, may_panic_hard b -> may_panic_hard (SIf a b)
  | mph_loop_b : forall s, may_panic_hard s ->
      may_panic_hard (SLoopBounded s)
  | mph_loop_u : forall s, may_panic_hard s ->
      may_panic_hard (SLoopUnbounded s).

Inductive may_alloc : sstmt -> Prop :=
  | ma_leaf : may_alloc (SLeaf LAlloc)
  | ma_seq_l : forall a b, may_alloc a -> may_alloc (SSeq a b)
  | ma_seq_r : forall a b, may_alloc b -> may_alloc (SSeq a b)
  | ma_if_l : forall a b, may_alloc a -> may_alloc (SIf a b)
  | ma_if_r : forall a b, may_alloc b -> may_alloc (SIf a b)
  | ma_loop_b : forall s, may_alloc s -> may_alloc (SLoopBounded s)
  | ma_loop_u : forall s, may_alloc s -> may_alloc (SLoopUnbounded s).

Inductive has_unbounded : sstmt -> Prop :=
  | hu_loop : forall s, has_unbounded (SLoopUnbounded s)
  | hu_seq_l : forall a b, has_unbounded a -> has_unbounded (SSeq a b)
  | hu_seq_r : forall a b, has_unbounded b -> has_unbounded (SSeq a b)
  | hu_if_l : forall a b, has_unbounded a -> has_unbounded (SIf a b)
  | hu_if_r : forall a b, has_unbounded b -> has_unbounded (SIf a b)
  | hu_loop_b : forall s, has_unbounded s ->
      has_unbounded (SLoopBounded s).

Inductive has_recursion : sstmt -> Prop :=
  | hr_leaf : has_recursion (SLeaf LRecursion)
  | hr_seq_l : forall a b, has_recursion a -> has_recursion (SSeq a b)
  | hr_seq_r : forall a b, has_recursion b -> has_recursion (SSeq a b)
  | hr_if_l : forall a b, has_recursion a -> has_recursion (SIf a b)
  | hr_if_r : forall a b, has_recursion b -> has_recursion (SIf a b)
  | hr_loop_b : forall s, has_recursion s ->
      has_recursion (SLoopBounded s)
  | hr_loop_u : forall s, has_recursion s ->
      has_recursion (SLoopUnbounded s).

Inductive has_unsafe : sstmt -> Prop :=
  | huns_leaf : has_unsafe (SLeaf LUnsafe)
  | huns_extern : has_unsafe (SLeaf LExtern)
  | huns_seq_l : forall a b, has_unsafe a -> has_unsafe (SSeq a b)
  | huns_seq_r : forall a b, has_unsafe b -> has_unsafe (SSeq a b)
  | huns_if_l : forall a b, has_unsafe a -> has_unsafe (SIf a b)
  | huns_if_r : forall a b, has_unsafe b -> has_unsafe (SIf a b)
  | huns_loop_b : forall s, has_unsafe s ->
      has_unsafe (SLoopBounded s)
  | huns_loop_u : forall s, has_unsafe s ->
      has_unsafe (SLoopUnbounded s).

Definition check_leaf (strict forbid_unsafe : bool)
    (k : leaf_kind) : bool :=
  match k with
  | LSafe => true
  | LExplicitPanic | LDefinitePanic => false
  | LUnprovenPanicSite => negb strict
  | LAlloc | LRecursion => false
  | LUnsafe | LExtern => negb forbid_unsafe
  end.

Fixpoint safety_check (strict forbid_unsafe : bool)
    (s : sstmt) : bool :=
  match s with
  | SLeaf k => check_leaf strict forbid_unsafe k
  | SSeq a b => safety_check strict forbid_unsafe a &&
                safety_check strict forbid_unsafe b
  | SIf a b => safety_check strict forbid_unsafe a &&
               safety_check strict forbid_unsafe b
  | SLoopBounded body => safety_check strict forbid_unsafe body
  | SLoopUnbounded _ => false
  end.

(* Generic soundness engine: if a property P of statements
   is compositional (propagates out of seq/if/loops) and
   every leaf satisfying P is rejected, then acceptance
   implies not P.  Instantiated for each rule below. *)
Lemma safety_check_sound_generic :
  forall (P : sstmt -> Prop) strict forbid_unsafe s,
    (forall k, P (SLeaf k) ->
       check_leaf strict forbid_unsafe k = false) ->
    (forall a b, P (SSeq a b) -> P a \/ P b) ->
    (forall a b, P (SIf a b) -> P a \/ P b) ->
    (forall body, P (SLoopBounded body) -> P body) ->
    safety_check strict forbid_unsafe s = true -> ~ P s.
Proof.
  intros P strict forbid_unsafe s Hleaf Hseq Hif Hloop.
  revert s.
  assert (Hgen : forall s,
    safety_check strict forbid_unsafe s = true -> ~ P s).
  { induction s as [k|a IHa b IHb|a IHa b IHb|body IH|body IH];
      intro Hcheck; simpl in Hcheck.
    - intro HP. rewrite (Hleaf k HP) in Hcheck. discriminate.
    - apply andb_true_iff in Hcheck. destruct Hcheck as [Ha Hb].
      intro HP. destruct (Hseq a b HP) as [HPa|HPb].
      + exact (IHa Ha HPa).
      + exact (IHb Hb HPb).
    - apply andb_true_iff in Hcheck. destruct Hcheck as [Ha Hb].
      intro HP. destruct (Hif a b HP) as [HPa|HPb].
      + exact (IHa Ha HPa).
      + exact (IHb Hb HPb).
    - intro HP. exact (IH Hcheck (Hloop body HP)).
    - discriminate. }
  exact Hgen.
Qed.

Theorem safety_strict_no_panic : forall forbid_unsafe s,
  safety_check true forbid_unsafe s = true -> ~ may_panic s.
Proof.
  intros forbid_unsafe s.
  apply (safety_check_sound_generic may_panic true forbid_unsafe s).
  - intros k HP. inversion HP; reflexivity.
  - intros a b HP. inversion HP; subst; auto.
  - intros a b HP. inversion HP; subst; auto.
  - intros body HP. inversion HP; subst; assumption.
Qed.

Theorem safety_no_hard_panic : forall strict forbid_unsafe s,
  safety_check strict forbid_unsafe s = true ->
  ~ may_panic_hard s.
Proof.
  intros strict forbid_unsafe s.
  apply (safety_check_sound_generic may_panic_hard
           strict forbid_unsafe s).
  - intros k HP. inversion HP; reflexivity.
  - intros a b HP. inversion HP; subst; auto.
  - intros a b HP. inversion HP; subst; auto.
  - intros body HP. inversion HP; subst; assumption.
Qed.

Theorem safety_no_alloc : forall strict forbid_unsafe s,
  safety_check strict forbid_unsafe s = true -> ~ may_alloc s.
Proof.
  intros strict forbid_unsafe s.
  apply (safety_check_sound_generic may_alloc
           strict forbid_unsafe s).
  - intros k HP. inversion HP; reflexivity.
  - intros a b HP. inversion HP; subst; auto.
  - intros a b HP. inversion HP; subst; auto.
  - intros body HP. inversion HP; subst; assumption.
Qed.

Theorem safety_no_unbounded : forall strict forbid_unsafe s,
  safety_check strict forbid_unsafe s = true ->
  ~ has_unbounded s.
Proof.
  intros strict forbid_unsafe s.
  apply (safety_check_sound_generic has_unbounded
           strict forbid_unsafe s).
  - intros k HP. inversion HP.
  - intros a b HP. inversion HP; subst; auto.
  - intros a b HP. inversion HP; subst; auto.
  - intros body HP. inversion HP; subst; assumption.
Qed.

Theorem safety_no_recursion : forall strict forbid_unsafe s,
  safety_check strict forbid_unsafe s = true ->
  ~ has_recursion s.
Proof.
  intros strict forbid_unsafe s.
  apply (safety_check_sound_generic has_recursion
           strict forbid_unsafe s).
  - intros k HP. inversion HP; reflexivity.
  - intros a b HP. inversion HP; subst; auto.
  - intros a b HP. inversion HP; subst; auto.
  - intros body HP. inversion HP; subst; assumption.
Qed.

Theorem safety_forbid_no_unsafe : forall strict s,
  safety_check strict true s = true -> ~ has_unsafe s.
Proof.
  intros strict s.
  apply (safety_check_sound_generic has_unsafe strict true s).
  - intros k HP. inversion HP; reflexivity.
  - intros a b HP. inversion HP; subst; auto.
  - intros a b HP. inversion HP; subst; auto.
  - intros body HP. inversion HP; subst; assumption.
Qed.

(* Combined profile statement, strict + forbid-unsafe:
   acceptance implies no panic leaf, no allocation, no
   unbounded loop, no recursion, no unsafe/extern leaf --
   in the model, i.e. modulo leaf classification. *)
Theorem safety_profile_sound : forall s,
  safety_check true true s = true ->
  ~ may_panic s /\ ~ may_alloc s /\ ~ has_unbounded s /\
  ~ has_recursion s /\ ~ has_unsafe s.
Proof.
  intro s. intro H. repeat split.
  - exact (safety_strict_no_panic true s H).
  - exact (safety_no_alloc true true s H).
  - exact (safety_no_unbounded true true s H).
  - exact (safety_no_recursion true true s H).
  - exact (safety_forbid_no_unsafe true s H).
Qed.

(* The non-strict limit, proved: non-strict acceptance does
   not imply no-panic (an unproven site is accepted), and
   strict rejects exactly that site.  This matches the real
   tool: unproven sites warn by default, error --strict. *)
Theorem safety_nonstrict_limit :
  safety_check false false (SLeaf LUnprovenPanicSite) = true /\
  may_panic (SLeaf LUnprovenPanicSite) /\
  safety_check true false (SLeaf LUnprovenPanicSite) = false.
Proof.
  split; [reflexivity|]. split; [constructor|reflexivity].
Qed.

(* Completeness in the model: a statement with none of the
   forbidden classes is accepted.  So the checker is exact
   on classified leaves -- over/under-approximation in the
   real tool can only come from classification, which is
   the trusted part. *)
Theorem safety_check_complete : forall strict forbid_unsafe s,
  ~ may_panic_hard s ->
  (strict = true -> ~ may_panic s) ->
  ~ may_alloc s -> ~ has_unbounded s -> ~ has_recursion s ->
  (forbid_unsafe = true -> ~ has_unsafe s) ->
  safety_check strict forbid_unsafe s = true.
Proof.
  intros strict forbid_unsafe s.
  induction s as [k|a IHa b IHb|a IHa b IHb|body IH|body IH];
    intros Hhard Hstrict Halloc Hunb Hrec Hunsafe; simpl.
  - destruct k; simpl; try reflexivity.
    + exfalso. apply Hhard. constructor.
    + exfalso. apply Hhard. constructor.
    + destruct strict; [|reflexivity].
      exfalso. apply (Hstrict eq_refl). constructor.
    + exfalso. apply Halloc. constructor.
    + exfalso. apply Hrec. constructor.
    + destruct forbid_unsafe; [|reflexivity].
      exfalso. apply (Hunsafe eq_refl). constructor.
    + destruct forbid_unsafe; [|reflexivity].
      exfalso. apply (Hunsafe eq_refl). constructor.
  - apply andb_true_iff. split.
    + apply IHa;
      [ (intro HP; apply Hhard; apply mph_seq_l; exact HP)
      | (intros Hs HP; apply (Hstrict Hs); apply mp_seq_l; exact HP)
      | (intro HP; apply Halloc; apply ma_seq_l; exact HP)
      | (intro HP; apply Hunb; apply hu_seq_l; exact HP)
      | (intro HP; apply Hrec; apply hr_seq_l; exact HP)
      | (intros Hf HP; apply (Hunsafe Hf); apply huns_seq_l; exact HP) ].
    + apply IHb;
      [ (intro HP; apply Hhard; apply mph_seq_r; exact HP)
      | (intros Hs HP; apply (Hstrict Hs); apply mp_seq_r; exact HP)
      | (intro HP; apply Halloc; apply ma_seq_r; exact HP)
      | (intro HP; apply Hunb; apply hu_seq_r; exact HP)
      | (intro HP; apply Hrec; apply hr_seq_r; exact HP)
      | (intros Hf HP; apply (Hunsafe Hf); apply huns_seq_r; exact HP) ].
  - apply andb_true_iff. split.
    + apply IHa;
      [ (intro HP; apply Hhard; apply mph_if_l; exact HP)
      | (intros Hs HP; apply (Hstrict Hs); apply mp_if_l; exact HP)
      | (intro HP; apply Halloc; apply ma_if_l; exact HP)
      | (intro HP; apply Hunb; apply hu_if_l; exact HP)
      | (intro HP; apply Hrec; apply hr_if_l; exact HP)
      | (intros Hf HP; apply (Hunsafe Hf); apply huns_if_l; exact HP) ].
    + apply IHb;
      [ (intro HP; apply Hhard; apply mph_if_r; exact HP)
      | (intros Hs HP; apply (Hstrict Hs); apply mp_if_r; exact HP)
      | (intro HP; apply Halloc; apply ma_if_r; exact HP)
      | (intro HP; apply Hunb; apply hu_if_r; exact HP)
      | (intro HP; apply Hrec; apply hr_if_r; exact HP)
      | (intros Hf HP; apply (Hunsafe Hf); apply huns_if_r; exact HP) ].
  - apply IH;
      [ (intro HP; apply Hhard; apply mph_loop_b; exact HP)
      | (intros Hs HP; apply (Hstrict Hs); apply mp_loop_b; exact HP)
      | (intro HP; apply Halloc; apply ma_loop_b; exact HP)
      | (intro HP; apply Hunb; apply hu_loop_b; exact HP)
      | (intro HP; apply Hrec; apply hr_loop_b; exact HP)
      | (intros Hf HP; apply (Hunsafe Hf); apply huns_loop_b; exact HP) ].
  - exfalso. apply Hunb. constructor.
Qed.

(* ============================================================ *)
(* 5. WCET model limits (item 20, tools/wcet.py model)         *)
(*                                                              *)
(* Real tool: per-function cycle bound from a documented       *)
(* cost model (for setup 2, iteration 3+body, call overhead    *)
(* 5, ...); unknown loop / recursion / unknown call gives      *)
(* UNBOUNDED with reasons, never a number.  Model below        *)
(* mirrors those composition rules.  The bound is proved       *)
(* valid ONLY under the cost-model assumptions (actual loop    *)
(* iterations within the assumed bounds, per-operation costs    *)
(* as modelled).  The assumption-necessity counterexample       *)
(* and the unknown-exceeds-any-number theorems prove the       *)
(* limits: no unconditional number, and no number at all       *)
(* for unknown constructs.  Chip timing (pipelines, caches,    *)
(* interrupts, optimisation) is outside the model, exactly     *)
(* as the real tool states; stack bound is not modelled.       *)
(* ============================================================ *)

Inductive wstmt : Type :=
  | WCost (c : nat)                 (* known-cost fragment *)
  | WSeq (a b : wstmt)
  | WIf (a b : wstmt)               (* worst branch *)
  | WLoop (id bound : nat) (body : wstmt)
  | WLoopUnknown (id : nat) (body : wstmt)
  | WCallKnown (bound : nat)
  | WCallUnknown (id : nat)
  | WRecursion (id : nat).

(* None = UNBOUNDED.  Costs mirror tools/wcet.py: for setup
   2, per iteration 3 + body, call overhead 5. *)
Fixpoint wcet (s : wstmt) : option nat :=
  match s with
  | WCost c => Some c
  | WSeq a b =>
      match wcet a, wcet b with
      | Some x, Some y => Some (x + y)%nat
      | _, _ => None
      end
  | WIf a b =>
      match wcet a, wcet b with
      | Some x, Some y => Some (Nat.max x y)
      | _, _ => None
      end
  | WLoop _ bound body =>
      match wcet body with
      | Some b => Some (2 + bound * (3 + b))%nat
      | None => None
      end
  | WLoopUnknown _ _ => None
  | WCallKnown bound => Some (5 + bound)%nat
  | WCallUnknown _ => None
  | WRecursion _ => None
  end.

(* Actual worst-path cost under a concrete execution
   environment: [iters id] = actual iterations of loop id,
   [call_cost id] = actual cost of unknown call/recursion
   id.  Known fragments cost exactly their modelled cost;
   that identification IS the cost-model assumption. *)
Fixpoint actual_cost (iters call_cost : nat -> nat)
    (s : wstmt) : nat :=
  match s with
  | WCost c => c
  | WSeq a b => (actual_cost iters call_cost a +
                 actual_cost iters call_cost b)%nat
  | WIf a b => Nat.max (actual_cost iters call_cost a)
                       (actual_cost iters call_cost b)
  | WLoop id _ body =>
      (2 + iters id * (3 + actual_cost iters call_cost body))%nat
  | WLoopUnknown id body =>
      (2 + iters id * (3 + actual_cost iters call_cost body))%nat
  | WCallKnown bound => (5 + bound)%nat
  | WCallUnknown id => (5 + call_cost id)%nat
  | WRecursion id => call_cost id
  end.

(* The cost-model assumptions, as a predicate: every
   bounded loop actually iterates within its bound. *)
Fixpoint loops_within_bounds (iters : nat -> nat)
    (s : wstmt) : Prop :=
  match s with
  | WCost _ => True
  | WSeq a b => loops_within_bounds iters a /\
                loops_within_bounds iters b
  | WIf a b => loops_within_bounds iters a /\
               loops_within_bounds iters b
  | WLoop id bound body =>
      (iters id <= bound)%nat /\ loops_within_bounds iters body
  | WLoopUnknown _ body => loops_within_bounds iters body
  | WCallKnown _ => True
  | WCallUnknown _ => True
  | WRecursion _ => True
  end.

Theorem wcet_sound_under_assumptions :
  forall s b iters call_cost,
    wcet s = Some b ->
    loops_within_bounds iters s ->
    (actual_cost iters call_cost s <= b)%nat.
Proof.
  induction s as [c|a IHa b IHb|a IHa b IHb|id bound body IH
                 |id body IH|bound|id|id];
    intros bound' iters call_cost Hwcet Hassump;
    simpl in *.
  - inversion Hwcet; subst. lia.
  - destruct (wcet a) as [x|] eqn:Ea; [|discriminate].
    destruct (wcet b) as [y|] eqn:Eb; [|discriminate].
    inversion Hwcet; subst. destruct Hassump as [Ha Hb].
    specialize (IHa x iters call_cost eq_refl Ha).
    specialize (IHb y iters call_cost eq_refl Hb). lia.
  - destruct (wcet a) as [x|] eqn:Ea; [|discriminate].
    destruct (wcet b) as [y|] eqn:Eb; [|discriminate].
    inversion Hwcet; subst. destruct Hassump as [Ha Hb].
    specialize (IHa x iters call_cost eq_refl Ha).
    specialize (IHb y iters call_cost eq_refl Hb).
    apply Nat.max_lub; lia.
  - destruct (wcet body) as [x|] eqn:Ebody; [|discriminate].
    inversion Hwcet; subst. destruct Hassump as [Hiter Hbody].
    specialize (IH x iters call_cost eq_refl Hbody).
    assert (Hmul : (iters id * (3 + actual_cost iters call_cost body)
                    <= bound * (3 + x))%nat).
    { apply Nat.mul_le_mono; lia. }
    lia.
  - discriminate.
  - inversion Hwcet; subst. lia.
  - discriminate.
  - discriminate.
Qed.

(* Unknown constructs: UNBOUNDED, never a number, and the
   unknown-ness propagates through composition. *)
Theorem wcet_unknown_loop : forall id body,
  wcet (WLoopUnknown id body) = None.
Proof. reflexivity. Qed.

Theorem wcet_unknown_call : forall id,
  wcet (WCallUnknown id) = None.
Proof. reflexivity. Qed.

Theorem wcet_recursion_unbounded : forall id,
  wcet (WRecursion id) = None.
Proof. reflexivity. Qed.

Theorem wcet_seq_unknown_l : forall a b,
  wcet a = None -> wcet (WSeq a b) = None.
Proof.
  intros a b H. simpl. rewrite H. reflexivity.
Qed.

Theorem wcet_seq_unknown_r : forall a b,
  wcet b = None -> wcet (WSeq a b) = None.
Proof.
  intros a b H. simpl. rewrite H.
  destruct (wcet a); reflexivity.
Qed.

Theorem wcet_if_unknown : forall a b,
  wcet a = None \/ wcet b = None -> wcet (WIf a b) = None.
Proof.
  intros a b [H|H]; simpl; rewrite H.
  - reflexivity.
  - destruct (wcet a); reflexivity.
Qed.

Theorem wcet_loop_unknown_body : forall id bound body,
  wcet body = None -> wcet (WLoop id bound body) = None.
Proof.
  intros id bound body H. simpl. rewrite H. reflexivity.
Qed.

(* No number is sound for an unknown call / unknown loop:
   for every proposed bound there is an execution
   environment exceeding it.  This is why UNBOUNDED must
   not be replaced by a number. *)
Theorem unknown_call_exceeds_any_number : forall n,
  exists call_cost,
    (n < actual_cost (fun _ => 0%nat) call_cost
           (WCallUnknown 0%nat))%nat.
Proof.
  intro n. exists (fun _ => S n). simpl. lia.
Qed.

Theorem unknown_loop_exceeds_any_number : forall n,
  exists iters,
    (n < actual_cost iters (fun _ => 0%nat)
           (WLoopUnknown 0%nat (WCost 1%nat)))%nat.
Proof.
  intro n. exists (fun _ => S n). simpl. lia.
Qed.

(* Assumption necessity: the same bounded loop, executed
   beyond its assumed iteration bound, exceeds the WCET
   number.  The bound is conditional, proved, not a
   hardware guarantee. *)
Theorem wcet_bound_not_unconditional :
  exists s iters call_cost b,
    wcet s = Some b /\
    (b < actual_cost iters call_cost s)%nat /\
    ~ loops_within_bounds iters s.
Proof.
  exists (WLoop 0%nat 1%nat (WCost 10%nat)).
  exists (fun _ => 100%nat). exists (fun _ => 0%nat).
  exists 15%nat. simpl. repeat split; lia.
Qed.

(* Bounded-ness characterisation in the model: a statement
   with no unknown construct gets a number, and a number
   implies no unknown construct. *)
Inductive has_unknown_w : wstmt -> Prop :=
  | huw_loop : forall id body, has_unknown_w (WLoopUnknown id body)
  | huw_call : forall id, has_unknown_w (WCallUnknown id)
  | huw_rec : forall id, has_unknown_w (WRecursion id)
  | huw_seq_l : forall a b, has_unknown_w a -> has_unknown_w (WSeq a b)
  | huw_seq_r : forall a b, has_unknown_w b -> has_unknown_w (WSeq a b)
  | huw_if_l : forall a b, has_unknown_w a -> has_unknown_w (WIf a b)
  | huw_if_r : forall a b, has_unknown_w b -> has_unknown_w (WIf a b)
  | huw_loop_body : forall id bound body,
      has_unknown_w body -> has_unknown_w (WLoop id bound body)
  | huw_uloop_body : forall id body,
      has_unknown_w body -> has_unknown_w (WLoopUnknown id body).

Theorem wcet_some_no_unknown : forall s b,
  wcet s = Some b -> ~ has_unknown_w s.
Proof.
  induction s as [c|a IHa b IHb|a IHa b IHb|id bound body IH
                 |id body IH|bound|id|id];
    intros bound' Hwcet Hunk; inversion Hunk; subst;
    simpl in Hwcet; try discriminate.
  - destruct (wcet a) as [x|]; [|discriminate].
    destruct (wcet b) as [y|]; [|discriminate].
    apply (IHa x eq_refl); assumption.
  - destruct (wcet a) as [x|]; [|discriminate].
    destruct (wcet b) as [y|]; [|discriminate].
    apply (IHb y eq_refl); assumption.
  - destruct (wcet a) as [x|]; [|discriminate].
    destruct (wcet b) as [y|]; [|discriminate].
    apply (IHa x eq_refl); assumption.
  - destruct (wcet a) as [x|]; [|discriminate].
    destruct (wcet b) as [y|]; [|discriminate].
    apply (IHb y eq_refl); assumption.
  - destruct (wcet body) as [x|]; [|discriminate].
    apply (IH x eq_refl); assumption.
Qed.

Theorem wcet_no_unknown_some : forall s,
  ~ has_unknown_w s -> exists b, wcet s = Some b.
Proof.
  induction s as [c|a IHa b IHb|a IHa b IHb|id bound body IH
                 |id body IH|bound|id|id];
    intro Hunk; simpl.
  - exists c. reflexivity.
  - destruct (IHa ltac:(intro H; apply Hunk; constructor; exact H))
      as [x Ex].
    destruct (IHb ltac:(intro H; apply Hunk;
                        apply huw_seq_r; exact H)) as [y Ey].
    rewrite Ex, Ey. exists (x + y)%nat. reflexivity.
  - destruct (IHa ltac:(intro H; apply Hunk; constructor; exact H))
      as [x Ex].
    destruct (IHb ltac:(intro H; apply Hunk;
                        apply huw_if_r; exact H)) as [y Ey].
    rewrite Ex, Ey. exists (Nat.max x y). reflexivity.
  - destruct (IH ltac:(intro H; apply Hunk; constructor; exact H))
      as [x Ex].
    rewrite Ex. exists (2 + bound * (3 + x))%nat. reflexivity.
  - exfalso. apply Hunk. constructor.
  - exists (5 + bound)%nat. reflexivity.
  - exfalso. apply Hunk. constructor.
  - exfalso. apply Hunk. constructor.
Qed.

(* ============================================================ *)
(* Headline bundle + assumption audit                          *)
(* ============================================================ *)

Theorem stdtools_headline :
  sort_spec isort /\
  (forall m k v, hm_get (hm_put m k v) k = Some v) /\
  (forall v x, vec_at (vec_push v x) (vec_len v) = Some x) /\
  (forall a b, str_len (str_concat a b) =
               (str_len a + str_len b)%nat) /\
  (forall edges direct kind f e,
     kind f = KUnknownCallee ->
     inferred edges direct kind f e) /\
  (forall en e v,
     eval_c en e = Some v <->
     eval_n en (translate e) = NDone v) /\
  (forall s, safety_check true true s = true ->
     ~ may_panic s /\ ~ may_alloc s) /\
  (forall s b iters call_cost,
     wcet s = Some b -> loops_within_bounds iters s ->
     (actual_cost iters call_cost s <= b)%nat).
Proof.
  split; [exact isort_meets_sort_spec|].
  split; [exact hm_get_put_same|].
  split; [exact vec_push_at_last|].
  split; [exact str_concat_len|].
  split; [exact inferred_unknown_top|].
  split; [exact translate_preserves|].
  split; [|exact wcet_sound_under_assumptions].
  intros s H. split.
  - exact (safety_strict_no_panic true s H).
  - exact (safety_no_alloc true true s H).
Qed.

Print Assumptions stdtools_headline.
Print Assumptions isort_meets_sort_spec.
Print Assumptions hm_get_put_same.
Print Assumptions vec_push_at_last.
Print Assumptions str_concat_len.
Print Assumptions inferred_superset_actual.
Print Assumptions top_never_pure.
Print Assumptions inferred_transitive.
Print Assumptions translate_preserves.
Print Assumptions translate_divergence.
Print Assumptions safety_profile_sound.
Print Assumptions safety_nonstrict_limit.
Print Assumptions safety_check_complete.
Print Assumptions wcet_sound_under_assumptions.
Print Assumptions wcet_bound_not_unconditional.
Print Assumptions unknown_call_exceeds_any_number.
