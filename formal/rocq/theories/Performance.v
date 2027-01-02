(* SPDX-License-Identifier: MIT *)
(* Local transformation lemmas. These model the preconditions at lowering,
   assuming the frontend has correctly decoded typed operands. *)
From Coq Require Import ZArith Lia List.
Open Scope Z_scope.

Definition div_trap64 (x y : Z) : Prop :=
  y = 0 \/ (x = -9223372036854775808 /\ y = -1).

(* bootstrap/frontend_core.nx const_small bounds each accepted decimal.
   frontend_types.nx lower_binary retains the zero test for div and rem. *)
Theorem small_numerator_guard : forall x y : Z,
  -2147483648 <= x <= 2147483648 ->
  (div_trap64 x y <-> y = 0).
Proof. unfold div_trap64. lia. Qed.

(* The owned temporary contained a byte-for-byte copy. Prefix and suffix
   observations depend only on this sequence. No pointer escapes. *)
Definition matching_edges (s edge : list Z) : Prop * Prop :=
  ((exists tail, s = edge ++ tail)%list, (exists head, s = head ++ edge)%list).
Theorem borrow_edges : forall s edge,
  matching_edges (map (fun x => x) s) edge = matching_edges s edge.
Proof. intros. rewrite map_id. reflexivity. Qed.

(* Each lane is first restricted to 0x30..0x3f. Adding six cannot
   carry into another byte, and preserves the upper nibble exactly
   for decimal digits. *)
Theorem decimal_lane : forall b : Z,
  (b / 16 = 3 /\ (b + 6) / 16 = 3) <-> 48 <= b <= 57.
Proof. intro b. pose proof (Z.div_mod b 16 ltac:(lia)). pose proof (Z.mod_pos_bound b 16 ltac:(lia)).
  pose proof (Z.div_mod (b+6) 16 ltac:(lia)). pose proof (Z.mod_pos_bound (b+6) 16 ltac:(lia)). lia. Qed.
Theorem decimal_no_carry : forall b : Z,
  b / 16 = 3 -> 0 <= b + 6 < 256.
Proof. intro b. pose proof (Z.div_mod b 16 ltac:(lia)). pose proof (Z.mod_pos_bound b 16 ltac:(lia)). lia. Qed.

(* Cache delivery. A staged readback is checked independently of the
   stream. Equality here is of reported digests. No injectivity, atomic
   filesystem semantics or cryptographic security is assumed or proved. *)
Definition delivery (d : list Z -> Z) (expected : Z)
    (chunks : list (list Z)) (prior staged : list Z) : list Z :=
  if (Z.eqb (d (List.concat chunks)) expected && Z.eqb (d staged) expected)%bool
  then staged else prior.

Theorem delivery_publish : forall d expected chunks prior staged,
  delivery d expected chunks prior staged <> prior ->
  d (List.concat chunks) = expected /\ d staged = expected /\
  delivery d expected chunks prior staged = staged.
Proof.
  intros. unfold delivery in *.
  destruct (Z.eqb (d (List.concat chunks)) expected && Z.eqb (d staged) expected)%bool eqn:Hboth.
  - apply Bool.andb_true_iff in Hboth. rewrite !Z.eqb_eq in Hboth. tauto.
  - contradiction.
Qed.

(* find_text checks the final byte before comparing the prefix. *)
Theorem anchored_match : forall (s p : Z -> Z) i m,
  0 < m ->
  ((forall j, 0 <= j < m -> s (i+j) = p j) <->
   (s (i+(m-1)) = p (m-1) /\ forall j, 0 <= j < m-1 -> s (i+j) = p j)).
Proof.
  intros s p i m Hm. split.
  - intro H. split. apply H. lia. intros. apply H. lia.
  - intros [Hlast Hprefix] j Hj.
    destruct (Z.eq_dec j (m-1)) as [->|Hne]. exact Hlast.
    apply Hprefix. lia.
Qed.

(* The two mask loads cover valid endpoints. Every full match survives. *)
Theorem endpoint_lanes : forall (s p : Z -> Z) n m i w k,
  0 < m -> 0 <= i -> i+w <= n-(m-1) -> 0 <= k < w ->
  0 <= i+k < n /\ 0 <= i+k+(m-1) < n /\
  ((forall j, 0 <= j < m -> s (i+k+j) = p j) <->
   (s (i+k) = p 0 /\ s (i+k+(m-1)) = p (m-1) /\
    forall j, 0 < j < m-1 -> s (i+k+j) = p j)).
Proof.
  intros s p n m i w k Hm Hi Hw Hk.
  split; [lia|]. split; [lia|]. split.
  - intro H. split. rewrite <- (Z.add_0_r (i+k)). apply H. lia.
    split. apply H. lia. intros. apply H. lia.
  - intros [A [B C]] j Hj.
    destruct (Z.eq_dec j 0) as [->|D]. now rewrite Z.add_0_r.
    destruct (Z.eq_dec j (m-1)) as [->|E]. exact B.
    apply C. lia.
Qed.

(* text_edge_matches splits the outstanding suffix into a complete
   vector and the remaining bytes, at either legal edge offset. *)
Theorem edge_chunk : forall (s p : Z -> Z) n m off i,
  0 <= m <= n -> (off=0 \/ off=n-m) -> 0 <= i <= m-16 ->
  0 <= off+i /\ off+i+15 < n /\
  ((forall j, i <= j < m -> s (off+j) = p j) <->
   ((forall j, i <= j < i+16 -> s (off+j) = p j) /\
    (forall j, i+16 <= j < m -> s (off+j) = p j))).
Proof.
  intros s p n m off i H E I. split; [lia|]. split; [lia|].
  split. intro A. split; intros; apply A; lia.
  intros [B C] j J. destruct (Z_lt_ge_dec j (i+16)).
  apply B; lia. apply C; lia.
Qed.

(* src/backend.c holds load_lock when deciding whether to initialize a
   family. Registering the selected family twice leaves the same set. *)
Definition register_family (seen : Z -> bool) (target : Z) :=
  fun k => if Z.eqb k target then true else seen k.
Theorem register_once : forall seen t k,
  register_family (register_family seen t) t k = register_family seen t k /\
  (k <> t -> register_family seen t k = seen k).
Proof.
  intros. unfold register_family. destruct (Z.eqb k t) eqn:E.
  - apply Z.eqb_eq in E. split; congruence.
  - split; reflexivity.
Qed.

(* The guarded body is exactly repeated byte appends into spare capacity. *)
Fixpoint byte_pushes (a : list Z) (b : Z) (k : nat) : list Z :=
  match k with
  | O => a
  | S j => byte_pushes (a ++ (b :: nil))%list b j
  end.
Theorem fill_pushes : forall k a b,
  byte_pushes a b k = (a ++ repeat b k)%list.
Proof.
  induction k; intros; simpl.
  - now rewrite app_nil_r.
  - rewrite IHk, <- app_assoc. reflexivity.
Qed.
Theorem fill_spare : forall (len cap n : Z),
  0 <= len <= cap -> cap <= 67108864 -> 0 <= n <= cap-len ->
  len <= len+n <= cap /\ (forall j, 0 <= j < n -> len+j < cap).
Proof. intros. split; [lia|]. intros. lia. Qed.

(* Unsigned powers of two and typed integer identities. Negative
   one still requires the existing signed minimum guard. *)
Theorem unsigned_pow2_ops : forall x k : Z, 0 <= k ->
  Z.shiftr x k = x / 2^k /\ Z.land x (2^k-1) = x mod 2^k.
Proof.
  intros. split. now apply Z.shiftr_div_pow2.
  replace (2^k-1) with (Z.ones k) by (rewrite Z.ones_equiv; lia).
  now apply Z.land_ones.
Qed.
Theorem signed_unit_ops : forall x : Z,
  Z.quot x 1 = x /\ Z.rem x 1 = 0 /\
  Z.quot x (-1) = -x /\ Z.rem x (-1) = 0.
Proof.
  intro x. replace (-1) with (Z.opp 1) by reflexivity.
  rewrite (Z.quot_opp_r x 1), (Z.rem_opp_r x 1) by lia.
  rewrite Z.quot_1_r, Z.rem_1_r. auto.
Qed.

(* Packed-relative-relocation and default outputs must not alias in
   the whole-build cache. This models the extra field before hashing. *)
Definition relocation_key (inputs : list Z) (packed : bool) := (inputs,packed).
Theorem separate_relocation_modes : forall a b,
  relocation_key a true <> relocation_key b false.
Proof. unfold relocation_key. intros. discriminate. Qed.

(* Adding a common load bias to grouped offsets is pointwise. This
   assumes the linker and loader agree on the decoded offsets. *)
Theorem relocate_groups : forall (a b : list Z) base,
  map (Z.add base) (a ++ b) =
  (map (Z.add base) a ++ map (Z.add base) b)%list.
Proof. intros. apply map_app. Qed.

(* frontend_division.nx lower_checked_scale. Unsigned shift limit is
   the all-ones word shifted right by k. The source value is already
   evaluated, so both paths preserve operand effects. *)
Theorem checked_scale : forall x w k : Z,
  0 <= k < w -> 0 <= x < 2^w ->
  (x <= Z.shiftr (2^w-1) k <-> x * 2^k < 2^w) /\
  (x <= Z.shiftr (2^w-1) k ->
    Z.shiftl x k = x * 2^k /\ 0 <= Z.shiftl x k < 2^w).
Proof.
  intros x w k H X.
  rewrite Z.shiftr_div_pow2, Z.shiftl_mul_pow2 by lia.
  assert (P : 0 < 2^k) by (apply Z.pow_pos_nonneg; lia).
  assert (E : x <= (2^w-1)/2^k <-> x * 2^k < 2^w).
  { split.
    - intro Hle. pose proof (Z.mul_div_le (2^w-1) (2^k) P).
      pose proof (Z.mul_le_mono_nonneg_l _ _ (2^k) ltac:(lia) Hle).
      rewrite Z.mul_comm. lia.
    - intro. apply Z.div_le_lower_bound; [lia|]. rewrite Z.mul_comm. lia. }
  split; [exact E|]. intro A. apply E in A.
  split; [reflexivity|]. split; [apply Z.mul_nonneg_nonneg|]; lia.
Qed.

(* An exact (template, ordered arguments) hit after type checking
   returns the registered name, without creating another owner. *)
Definition instance_eq (a b : Z * list Z) : {a=b}+{a<>b}.
Proof. decide equality; [apply list_eq_dec|]; apply Z.eq_dec. Defined.
Definition recent_lookup (names : Z * list Z -> Z)
    (cached request : Z * list Z) (value : Z) :=
  if instance_eq cached request
  then value else names request.
Theorem reuse_instance : forall names cached request value,
  names cached = value ->
  recent_lookup names cached request value = names request.
Proof.
  intros. unfold recent_lookup.
  destruct (instance_eq cached request);
    congruence.
Qed.

(* The jobs see frozen stubs and results are consumed in index order.
   This also models streaming normalized IR into object generation. *)
Theorem ordered_codegen : forall (scan : Z -> list Z) (emit : list Z -> Z)
    (first rest : list Z),
  map emit (map scan (first ++ rest)) =
  (map (fun n => emit (scan n)) first ++
   map (fun n => emit (scan n)) rest)%list.
Proof. intros. rewrite map_map, map_app. reflexivity. Qed.

(* Unit inputs before hashing. Only an unchanged public stub (including
   generic bodies) and an unchanged client can reuse the same query. *)
Definition client_key (client stub : list Z) := (client,stub).
Theorem client_invalidation : forall a b s t,
  client_key a s = client_key b t <-> a=b /\ s=t.
Proof. unfold client_key. intros. split; [intro H; inversion H|intros [-> ->]]; auto. Qed.

(* Assume authenticated records, complete tracked inputs and exact
   digest identity. Permissions are a separate delivery precondition. *)
Definition link_hit (objects deps current libraries : list Z)
    (valid executable : bool) :=
  objects = current /\ deps = libraries /\ valid = true /\ executable = true.
Theorem verified_relink : forall (link : list Z -> list Z -> Z)
    a b c d valid executable,
  link_hit a b c d valid executable ->
  link a b = link c d /\ valid = true /\ executable = true.
Proof. intros link a b c d valid executable [-> [-> H]]. auto. Qed.

(* frontend_fill.nx. Elements are either the range index or a constant.
   The loop has one push with no observers or other effects. *)
Fixpoint append_each (f : nat -> Z) (a : list Z) (i n : nat) : list Z :=
  match n with
  | O => a
  | S k => append_each f (a ++ (f i :: nil))%list (S i) k
  end.

Theorem range_append : forall n f a i,
  append_each f a i n = (a ++ map f (seq i n))%list.
Proof.
  induction n; intros; simpl.
  - now rewrite app_nil_r.
  - rewrite IHn, <- app_assoc. reflexivity.
Qed.

(* For four- and eight-byte elements the byte count fits even on
   32-bit targets. The prefix is retained and the end is exclusive. *)
Theorem range_fill_bytes : forall len cap n width,
  0 <= len <= cap -> cap <= 67108864 -> 0 <= n <= cap-len ->
  (width = 4 \/ width = 8) ->
  0 <= len * width /\ 0 <= n * width /\
  len * width + n * width <= cap * width /\ cap * width < 2147483648.
Proof. intros len cap n width H K L [-> | ->]; lia. Qed.

Print Assumptions range_append.
Print Assumptions range_fill_bytes.

(* Identifiers encoded injectively as integers. Given complete tokenization
   and a fresh destination, the original stream can be recovered exactly.
   This does not establish scoping or the correctness of LSP text ranges. *)
Definition rename_ident (src dst x : Z) :=
  if Z.eq_dec x src then dst else x.
Theorem rename_fresh_inverse : forall ids src dst,
  ~ In dst ids ->
  map (rename_ident dst src) (map (rename_ident src dst) ids) = ids.
Proof.
  induction ids as [|x xs IH]; intros src dst H; simpl in *.
  - reflexivity.
  - rewrite IH by intuition.
    unfold rename_ident. destruct (Z.eq_dec x src) as [-> | Hne].
    + destruct (Z.eq_dec dst dst); congruence.
    + destruct (Z.eq_dec x dst); intuition congruence.
Qed.

(* Assuming check is a deterministic function of the tracked frontend
   inputs, projecting away the backend preserves a successful verdict. *)
Definition verdict_key (frontend : list Z) (backend : Z) (check : bool) :=
  (frontend, if check then None else Some backend).
Theorem verdict_reuse : forall (analyze : list Z -> bool) a b u v kind,
  verdict_key a u true = verdict_key b v kind ->
  analyze a = true -> kind = true /\ analyze b = true.
Proof.
  intros analyze a b u v kind H A. destruct kind; inversion H; subst; auto.
Qed.
Print Assumptions rename_fresh_inverse.
Print Assumptions verdict_reuse.
