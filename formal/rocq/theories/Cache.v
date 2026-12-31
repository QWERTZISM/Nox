(* Item 25 tranche C: formal model of the item-8 / item-22
   caches (tools/tooling/incremental.py Store and
   tools/tooling/defcache.py canonicalisation + reachability).

   Model choices, stated plainly because they are the trusted
   boundary of everything below:

   - The real cache key is SHA-256 of a canonical JSON record
     of every tracked input, and the real seal is HMAC-SHA256
     under a per-user secret.  Here the key is instead the
     full input tuple under an explicit length-prefixed
     encoding (proved injective below), the payload digest in
     the manifest is the full payload bytes, and the seal is
     the pair (secret, encoded manifest).  Equality of real
     SHA-256 / HMAC values implying equality of the modelled
     tuples is therefore a cryptographic assumption about the
     real system, labelled TRUSTED in the evidence file; it is
     not assumed anywhere in this file, it is replaced by a
     definition whose injectivity is proved.
   - Completeness of the input record (that the launcher
     really enumerates the whole import closure, toolchain,
     flags, target and environment) is a property of the
     callers in the nx launcher, not of this model: here a hit
     proves the *recorded* inputs are byte-identical to the
     *requested* inputs.
   - Filesystem behaviour (atomic rename, symlink refusal,
     permissions, TOCTOU) is not modelled; a torn pair is
     modelled only as a missing component.
   - Defcache canonicalisation is modelled as alpha-renaming:
     SSA locals by an injective renumbering (the concrete
     first-appearance counter, extended injectively off the
     appearance list) and constant globals by full content
     bytes.  The real code renames globals to a truncated
     64-bit content hash; collision-freedom of that truncation
     is TRUSTED, not proved.  LLVM/link semantics are not
     modelled; the expression language below is the semantic
     model alpha-equivalence is proved against.
   - Unreachable-define dropping is modelled against an
     abstract keep set that contains the roots and is closed
     under calls.  That the real _reachable computes such a
     set is checked by the differential harness on samples,
     not proved here.

   Checked with Coq 8.18.0.  Headline theorems end with
   Print Assumptions showing the closed-context message.
   SPDX-License-Identifier: MIT *)

Require Import List.
Require Import Arith.
Require Import Bool.
Require Import Lia.
Import ListNotations.

Definition bytes : Type := list nat.

(* ---------- byte equality and association lookup ---------- *)

Fixpoint bytes_eqb (a b : bytes) : bool :=
  match a, b with
  | [], [] => true
  | x :: xs, y :: ys => Nat.eqb x y && bytes_eqb xs ys
  | _, _ => false
  end.

Lemma bytes_eqb_eq : forall a b, bytes_eqb a b = true <-> a = b.
Proof.
  induction a as [|x xs IH]; destruct b as [|y ys]; simpl;
    try (split; congruence).
  rewrite andb_true_iff, Nat.eqb_eq, IH.
  split; [intros [-> ->]; reflexivity
         | intros H; inversion H; auto].
Qed.

Lemma bytes_eqb_refl : forall a, bytes_eqb a a = true.
Proof. intro a. apply bytes_eqb_eq. reflexivity. Qed.

Lemma bytes_eqb_neq : forall a b, a <> b -> bytes_eqb a b = false.
Proof.
  intros a b H. destruct (bytes_eqb a b) eqn:E; [|reflexivity].
  apply bytes_eqb_eq in E. contradiction.
Qed.

Fixpoint lookup_by {A B : Type} (eqb : A -> A -> bool)
    (l : list (A * B)) (k : A) : option B :=
  match l with
  | [] => None
  | (k', v) :: t => if eqb k k' then Some v else lookup_by eqb t k
  end.

Lemma lookup_by_some_in :
  forall (A B : Type) (eqb : A -> A -> bool) (l : list (A * B))
    (k : A) (v : B),
    lookup_by eqb l k = Some v ->
    exists k', In (k', v) l /\ eqb k k' = true.
Proof.
  intros A B eqb l. induction l as [|[k' v'] t IH]; simpl;
    intros k v H; [discriminate|].
  destruct (eqb k k') eqn:E.
  - inversion H; subst. exists k'. auto.
  - destruct (IH k v H) as [k'' [Hin Heq]].
    exists k''. auto.
Qed.

Lemma existsb_eqb_true_of_in :
  forall (A : Type) (eqb : A -> A -> bool),
    (forall x y, eqb x y = true <-> x = y) ->
    forall (keep : list A) (a : A),
      In a keep -> existsb (eqb a) keep = true.
Proof.
  intros A eqb Heqb keep a Hin. apply existsb_exists.
  exists a. split; [exact Hin|]. apply Heqb. reflexivity.
Qed.

(* Filtering an association list to a keep set does not change
   lookup of a kept key: the first matching entry is kept, and
   no earlier entry can become the first match. *)
Lemma lookup_by_filter_keep :
  forall (A B : Type) (eqb : A -> A -> bool),
    (forall x y, eqb x y = true <-> x = y) ->
    forall (l : list (A * B)) (keep : list A) (k : A),
      In k keep ->
      lookup_by eqb
        (filter (fun p => existsb (eqb (fst p)) keep) l) k
      = lookup_by eqb l k.
Proof.
  intros A B eqb Heqb l. induction l as [|[a v] t IH];
    intros keep k Hkeep; simpl; [reflexivity|].
  destruct (existsb (eqb a) keep) eqn:Ekeep; simpl.
  - destruct (eqb k a); [reflexivity|]. apply IH. exact Hkeep.
  - destruct (eqb k a) eqn:Ek.
    + apply Heqb in Ek. subst a.
      rewrite (existsb_eqb_true_of_in A eqb Heqb keep k Hkeep)
        in Ekeep. discriminate.
    + apply IH. exact Hkeep.
Qed.

Lemma filter_keep_in :
  forall (A B : Type) (eqb : A -> A -> bool),
    (forall x y, eqb x y = true <-> x = y) ->
    forall (l : list (A * B)) (keep : list A) (p : A * B),
      In p (filter (fun q => existsb (eqb (fst q)) keep) l) ->
      In (fst p) keep.
Proof.
  intros A B eqb Heqb l keep p Hin.
  apply filter_In in Hin. destruct Hin as [_ Hex].
  apply existsb_exists in Hex. destruct Hex as [x [Hin Heq]].
  apply Heqb in Heq. rewrite Heq. exact Hin.
Qed.

(* ---------- injective length-prefixed encoding ---------- *)

Definition enc (bs : bytes) : bytes := length bs :: bs.

Lemma app_eq_len :
  forall (a b r s : bytes),
    length a = length b -> a ++ r = b ++ s -> a = b /\ r = s.
Proof.
  induction a as [|x xs IH]; destruct b as [|y ys]; simpl;
    intros r s Hlen Happ; try discriminate.
  - auto.
  - inversion Hlen. inversion Happ. subst.
    destruct (IH ys r s H0 H2) as [H1 H3]. subst. auto.
Qed.

Lemma enc_parse :
  forall a b r s, enc a ++ r = enc b ++ s -> a = b /\ r = s.
Proof.
  intros a b r s H. unfold enc in H. simpl in H.
  inversion H. subst. eapply app_eq_len; eauto.
Qed.

Lemma enc_inj : forall a b, enc a = enc b -> a = b.
Proof.
  intros a b H.
  assert (enc a ++ [] = enc b ++ []) by (rewrite !app_nil_r; exact H).
  apply enc_parse in H0. tauto.
Qed.

Definition enc_many (l : list bytes) : bytes :=
  length l :: concat (map enc l).

Lemma concat_enc_parse_aux :
  forall n (l1 l2 : list bytes) r s,
    length l1 = n -> length l2 = n ->
    concat (map enc l1) ++ r = concat (map enc l2) ++ s ->
    l1 = l2 /\ r = s.
Proof.
  induction n as [|n IH]; destruct l1 as [|a l1];
    destruct l2 as [|b l2]; simpl; intros r s H1 H2 Happ;
    try discriminate.
  - auto.
  - injection H1 as H1'. injection H2 as H2'.
    rewrite <- app_assoc, <- app_assoc in Happ.
    apply enc_parse in Happ. destruct Happ as [Hab Happ]. subst b.
    destruct (IH l1 l2 r s H1' H2' Happ) as [Hl Hr]. subst. auto.
Qed.

Lemma enc_many_parse :
  forall l1 l2 r s,
    enc_many l1 ++ r = enc_many l2 ++ s -> l1 = l2 /\ r = s.
Proof.
  intros l1 l2 r s H. unfold enc_many in H. simpl in H.
  inversion H. subst.
  eapply concat_enc_parse_aux; eauto.
Qed.

Definition enc_pair (p : bytes * bytes) : bytes :=
  enc (fst p) ++ enc (snd p).

Definition enc_closure (c : list (bytes * bytes)) : bytes :=
  length c :: concat (map enc_pair c).

Lemma concat_pair_parse_aux :
  forall n (l1 l2 : list (bytes * bytes)) r s,
    length l1 = n -> length l2 = n ->
    concat (map enc_pair l1) ++ r
    = concat (map enc_pair l2) ++ s ->
    l1 = l2 /\ r = s.
Proof.
  induction n as [|n IH]; destruct l1 as [|a l1];
    destruct l2 as [|b l2]; cbn [length concat map];
    intros r s H1 H2 Happ; try discriminate.
  - auto.
  - injection H1 as H1'. injection H2 as H2'.
    unfold enc_pair in Happ.
    rewrite <- !app_assoc in Happ.
    apply enc_parse in Happ. destruct Happ as [Hfst Happ].
    apply enc_parse in Happ. destruct Happ as [Hsnd Happ].
    destruct a as [a1 a2]; destruct b as [b1 b2]; simpl in *.
    subst b1. subst b2.
    destruct (IH l1 l2 r s H1' H2' Happ) as [Hl Hr]. subst. auto.
Qed.

Lemma enc_closure_parse :
  forall c1 c2 r s,
    enc_closure c1 ++ r = enc_closure c2 ++ s -> c1 = c2 /\ r = s.
Proof.
  intros c1 c2 r s H. unfold enc_closure in H. simpl in H.
  inversion H. subst.
  eapply concat_pair_parse_aux; eauto.
Qed.

(* ---------- cache inputs and the content-addressed key ---------- *)

(* Mirrors verdict_inputs / defcache unit inputs: kind is the
   domain separator, closure is the tracked reads as
   (logical path, content) pairs, then toolchain fingerprint,
   flags, target, and caller extras.  In the real system the
   closure contents and toolchain are themselves digests; here
   they are the full bytes, which is exactly the injectivity
   the real digests are trusted to provide. *)
Record inputs : Type := {
  in_kind : bytes;
  in_closure : list (bytes * bytes);
  in_toolchain : bytes;
  in_flags : list bytes;
  in_target : bytes;
  in_extra : bytes
}.

Definition encode_inputs (i : inputs) : bytes :=
  enc (in_kind i)
  ++ (enc_closure (in_closure i)
      ++ (enc (in_toolchain i)
          ++ (enc_many (in_flags i)
              ++ (enc (in_target i) ++ enc (in_extra i))))).

Definition cache_key (i : inputs) : bytes := encode_inputs i.

Theorem encode_inputs_inj :
  forall i j, encode_inputs i = encode_inputs j -> i = j.
Proof.
  intros i j H. unfold encode_inputs in H.
  apply enc_parse in H. destruct H as [Hkind H].
  apply enc_closure_parse in H. destruct H as [Hclosure H].
  apply enc_parse in H. destruct H as [Htool H].
  apply enc_many_parse in H. destruct H as [Hflags H].
  apply enc_parse in H. destruct H as [Htarget Hextra].
  apply enc_inj in Hextra.
  destruct i; destruct j; simpl in *; subst; reflexivity.
Qed.

Theorem cache_key_inj :
  forall i j, cache_key i = cache_key j -> i = j.
Proof. intros i j H. apply encode_inputs_inj. exact H. Qed.

Theorem cache_key_components :
  forall i j, cache_key i = cache_key j ->
    in_kind i = in_kind j
    /\ in_closure i = in_closure j
    /\ in_toolchain i = in_toolchain j
    /\ in_flags i = in_flags j
    /\ in_target i = in_target j
    /\ in_extra i = in_extra j.
Proof.
  intros i j H. apply cache_key_inj in H. subst j.
  repeat split; reflexivity.
Qed.

(* Changing any single recorded component changes the key, so
   a changed source in the closure, a different toolchain, a
   different flag set or a different target can never hit an
   entry stored for the old inputs. *)
Theorem cache_key_sensitive :
  forall i j,
    in_kind i <> in_kind j
    \/ in_closure i <> in_closure j
    \/ in_toolchain i <> in_toolchain j
    \/ in_flags i <> in_flags j
    \/ in_target i <> in_target j
    \/ in_extra i <> in_extra j ->
    cache_key i <> cache_key j.
Proof.
  intros i j Hdiff Hkey.
  apply cache_key_components in Hkey.
  destruct Hdiff as [H|[H|[H|[H|[H|H]]]]];
    destruct Hkey as [H1 [H2 [H3 [H4 [H5 H6]]]]]; contradiction.
Qed.

Definition inputs_eqb (i j : inputs) : bool :=
  bytes_eqb (encode_inputs i) (encode_inputs j).

Lemma inputs_eqb_eq :
  forall i j, inputs_eqb i j = true <-> i = j.
Proof.
  intros i j. unfold inputs_eqb. rewrite bytes_eqb_eq.
  split; [apply encode_inputs_inj | intros ->; reflexivity].
Qed.

(* ---------- manifest, seal, entry, verification ---------- *)

Record manifest : Type := {
  m_format : nat;
  m_kind : bytes;
  m_key : bytes;
  m_inputs : inputs;
  m_digest : bytes;
  m_size : nat
}.

Definition encode_manifest (m : manifest) : bytes :=
  enc [m_format m]
  ++ (enc (m_kind m)
      ++ (enc (m_key m)
          ++ (enc (encode_inputs (m_inputs m))
              ++ (enc (m_digest m) ++ enc [m_size m])))).

Theorem encode_manifest_inj :
  forall m n, encode_manifest m = encode_manifest n -> m = n.
Proof.
  intros m n H. unfold encode_manifest in H.
  apply enc_parse in H. destruct H as [Hformat H].
  apply enc_parse in H. destruct H as [Hkind H].
  apply enc_parse in H. destruct H as [Hkey H].
  apply enc_parse in H. destruct H as [Hinputs H].
  apply enc_parse in H. destruct H as [Hdigest Hsize].
  apply enc_inj in Hsize.
  apply encode_inputs_inj in Hinputs.
  inversion Hformat. inversion Hsize.
  destruct m; destruct n; simpl in *; subst; reflexivity.
Qed.

(* The seal is the pair (secret, encoded manifest).  A forger
   who does not hold the secret cannot produce this pair for a
   manifest of their choosing; in the real system that
   unforgeability is HMAC's, here it is the definition of
   equality on the pair. *)
Definition seal : Type := (bytes * bytes)%type.

Definition seal_for (secret : bytes) (m : manifest) : seal :=
  (secret, encode_manifest m).

Definition seal_eqb (s t : seal) : bool :=
  bytes_eqb (fst s) (fst t) && bytes_eqb (snd s) (snd t).

Lemma seal_eqb_eq : forall s t, seal_eqb s t = true <-> s = t.
Proof.
  intros [a b] [c d]. unfold seal_eqb. simpl.
  rewrite andb_true_iff, !bytes_eqb_eq.
  split; [intros [-> ->]; auto
         | intros H; inversion H; auto].
Qed.

Theorem seal_for_inj :
  forall secret m n,
    seal_for secret m = seal_for secret n -> m = n.
Proof.
  intros secret m n H. apply encode_manifest_inj.
  unfold seal_for in H. congruence.
Qed.

Theorem seal_for_neq_secret :
  forall s s' m n, s <> s' -> seal_for s m <> seal_for s' n.
Proof.
  intros s s' m n Hneq Heq. apply Hneq.
  assert (fst (seal_for s m) = fst (seal_for s' n))
    by (rewrite Heq; reflexivity).
  exact H.
Qed.

Theorem seal_for_neq_manifest :
  forall secret m n, m <> n -> seal_for secret m <> seal_for secret n.
Proof.
  intros secret m n Hneq Heq.
  apply seal_for_inj in Heq. contradiction.
Qed.

Record entry : Type := {
  e_manifest : manifest;
  e_payload : bytes;
  e_seal : seal
}.

(* Mirrors Store.get: format, kind, manifest key against the
   requested key, recorded inputs against the requested inputs
   (including the recomputed key of the recorded inputs), seal
   verification, payload digest and payload size. *)
Definition verify (secret kind : bytes) (inp : inputs)
    (e : entry) : bool :=
  Nat.eqb (m_format (e_manifest e)) 1
  && bytes_eqb (m_kind (e_manifest e)) kind
  && bytes_eqb (m_key (e_manifest e)) (cache_key inp)
  && inputs_eqb (m_inputs (e_manifest e)) inp
  && bytes_eqb (cache_key (m_inputs (e_manifest e)))
       (cache_key inp)
  && seal_eqb (e_seal e) (seal_for secret (e_manifest e))
  && bytes_eqb (m_digest (e_manifest e)) (e_payload e)
  && Nat.eqb (m_size (e_manifest e)) (length (e_payload e)).

Lemma verify_true_iff :
  forall secret kind inp e,
    verify secret kind inp e = true <->
    m_format (e_manifest e) = 1
    /\ m_kind (e_manifest e) = kind
    /\ m_key (e_manifest e) = cache_key inp
    /\ m_inputs (e_manifest e) = inp
    /\ cache_key (m_inputs (e_manifest e)) = cache_key inp
    /\ e_seal e = seal_for secret (e_manifest e)
    /\ m_digest (e_manifest e) = e_payload e
    /\ m_size (e_manifest e) = length (e_payload e).
Proof.
  intros secret kind inp e. unfold verify.
  rewrite !andb_true_iff, !Nat.eqb_eq, !bytes_eqb_eq,
    inputs_eqb_eq, seal_eqb_eq. tauto.
Qed.

(* A raw cache slot: a complete pair, or a torn pair left by a
   crash / concurrent store (payload without manifest,
   manifest and seal without payload), or nothing. *)
Inductive raw_entry : Type :=
  | Complete (e : entry)
  | Torn_no_payload (m : manifest) (s : seal)
  | Torn_no_manifest (payload : bytes)
  | Missing.

Definition lookup (secret kind : bytes) (inp : inputs)
    (raw : raw_entry) : option bytes :=
  match raw with
  | Complete e =>
      if verify secret kind inp e then Some (e_payload e) else None
  | _ => None
  end.

Definition make_manifest (kind : bytes) (inp : inputs)
    (payload : bytes) : manifest :=
  {| m_format := 1;
     m_kind := kind;
     m_key := cache_key inp;
     m_inputs := inp;
     m_digest := payload;
     m_size := length payload |}.

Definition make_entry (secret kind : bytes) (inp : inputs)
    (payload : bytes) : entry :=
  {| e_manifest := make_manifest kind inp payload;
     e_payload := payload;
     e_seal := seal_for secret (make_manifest kind inp payload) |}.

Theorem store_then_hit :
  forall secret kind inp payload,
    lookup secret kind inp
      (Complete (make_entry secret kind inp payload))
    = Some payload.
Proof.
  intros secret kind inp payload.
  assert (Hv : verify secret kind inp
                 (make_entry secret kind inp payload) = true).
  { apply verify_true_iff. unfold make_entry, make_manifest.
    simpl. repeat split; reflexivity. }
  unfold lookup. rewrite Hv. reflexivity.
Qed.

(* The headline cache theorem: a hit delivers the stored
   payload only when the recorded inputs are byte-identical to
   the requested inputs -- closure, toolchain, flags and
   target included -- the seal is valid for exactly this
   manifest under this secret, and the payload matches the
   sealed digest and size. *)
Theorem hit_spec :
  forall secret kind inp e p,
    lookup secret kind inp (Complete e) = Some p ->
    p = e_payload e
    /\ m_format (e_manifest e) = 1
    /\ m_kind (e_manifest e) = kind
    /\ m_key (e_manifest e) = cache_key inp
    /\ m_inputs (e_manifest e) = inp
    /\ e_seal e = seal_for secret (e_manifest e)
    /\ m_digest (e_manifest e) = p
    /\ m_size (e_manifest e) = length p
    /\ in_closure (m_inputs (e_manifest e)) = in_closure inp
    /\ in_toolchain (m_inputs (e_manifest e)) = in_toolchain inp
    /\ in_flags (m_inputs (e_manifest e)) = in_flags inp
    /\ in_target (m_inputs (e_manifest e)) = in_target inp.
Proof.
  intros secret kind inp e p H. unfold lookup in H.
  destruct (verify secret kind inp e) eqn:E; [|discriminate].
  apply verify_true_iff in E.
  destruct E as [H1 [H2 [H3 [H4 [_ [H6 [H7 H8]]]]]]].
  inversion H. subst p.
  repeat split; try assumption; rewrite H4; reflexivity.
Qed.

Lemma miss_of_verify_false :
  forall secret kind inp e,
    verify secret kind inp e = false ->
    lookup secret kind inp (Complete e) = None.
Proof.
  intros secret kind inp e H. unfold lookup. rewrite H.
  reflexivity.
Qed.

Lemma verify_false_of :
  forall secret kind inp e,
    ~ (m_format (e_manifest e) = 1
       /\ m_kind (e_manifest e) = kind
       /\ m_key (e_manifest e) = cache_key inp
       /\ m_inputs (e_manifest e) = inp
       /\ cache_key (m_inputs (e_manifest e)) = cache_key inp
       /\ e_seal e = seal_for secret (e_manifest e)
       /\ m_digest (e_manifest e) = e_payload e
       /\ m_size (e_manifest e) = length (e_payload e)) ->
    verify secret kind inp e = false.
Proof.
  intros secret kind inp e H.
  destruct (verify secret kind inp e) eqn:E; [|reflexivity].
  apply verify_true_iff in E. contradiction.
Qed.

(* Forgery: any seal other than the seal of exactly this
   manifest under exactly this secret is rejected, including a
   coherently forged payload+manifest pair carrying a seal
   made for a different manifest, and a seal made under a
   foreign secret (a cache restored from another user). *)
Theorem forged_seal_rejected :
  forall secret kind inp e,
    e_seal e <> seal_for secret (e_manifest e) ->
    lookup secret kind inp (Complete e) = None.
Proof.
  intros secret kind inp e Hbad. apply miss_of_verify_false.
  apply verify_false_of. intros [_ [_ [_ [_ [_ [Hseal _]]]]]].
  contradiction.
Qed.

Theorem coherent_forgery_rejected :
  forall secret kind inp e m0,
    e_seal e = seal_for secret m0 ->
    m0 <> e_manifest e ->
    lookup secret kind inp (Complete e) = None.
Proof.
  intros secret kind inp e m0 Hseal Hneq.
  apply forged_seal_rejected. rewrite Hseal.
  apply seal_for_neq_manifest. exact Hneq.
Qed.

Theorem foreign_secret_rejected :
  forall secret secret' kind inp e,
    e_seal e = seal_for secret' (e_manifest e) ->
    secret' <> secret ->
    lookup secret kind inp (Complete e) = None.
Proof.
  intros secret secret' kind inp e Hseal Hneq.
  apply forged_seal_rejected. rewrite Hseal.
  apply seal_for_neq_secret. exact Hneq.
Qed.

Theorem foreign_secret_miss :
  forall secret secret' kind inp payload,
    secret' <> secret ->
    lookup secret' kind inp
      (Complete (make_entry secret kind inp payload)) = None.
Proof.
  intros secret secret' kind inp payload Hneq.
  eapply foreign_secret_rejected with (secret' := secret).
  - reflexivity.
  - intro H. apply Hneq. symmetry. exact H.
Qed.

(* Corruption: a payload that does not match the sealed digest
   (bit flip, swapped artifact, truncation changing the size)
   and a manifest whose recorded inputs, key, kind or format
   do not match the request are all rejected and rebuilt. *)
Theorem corrupt_payload_rejected :
  forall secret kind inp e,
    e_payload e <> m_digest (e_manifest e) ->
    lookup secret kind inp (Complete e) = None.
Proof.
  intros secret kind inp e Hbad. apply miss_of_verify_false.
  apply verify_false_of.
  intros [_ [_ [_ [_ [_ [_ [Hdigest _]]]]]]].
  apply Hbad. symmetry. exact Hdigest.
Qed.

Theorem corrupt_manifest_rejected :
  forall secret kind inp e,
    m_format (e_manifest e) <> 1
    \/ m_kind (e_manifest e) <> kind
    \/ m_key (e_manifest e) <> cache_key inp
    \/ m_inputs (e_manifest e) <> inp
    \/ m_size (e_manifest e) <> length (e_payload e) ->
    lookup secret kind inp (Complete e) = None.
Proof.
  intros secret kind inp e Hbad. apply miss_of_verify_false.
  apply verify_false_of.
  intros [H1 [H2 [H3 [H4 [_ [_ [_ H8]]]]]]].
  destruct Hbad as [H|[H|[H|[H|H]]]]; contradiction.
Qed.

Theorem torn_rejected :
  forall secret kind inp m s payload,
    lookup secret kind inp (Torn_no_payload m s) = None
    /\ lookup secret kind inp (Torn_no_manifest payload) = None
    /\ lookup secret kind inp Missing = None.
Proof. intros. repeat split; reflexivity. Qed.

Theorem changed_inputs_miss :
  forall secret kind inp inp' payload,
    inp' <> inp ->
    lookup secret kind inp'
      (Complete (make_entry secret kind inp payload)) = None.
Proof.
  intros secret kind inp inp' payload Hneq.
  apply corrupt_manifest_rejected. right. right. right. left.
  simpl. intro H. apply Hneq. symmetry. exact H.
Qed.

Theorem changed_kind_miss :
  forall secret kind kind' inp payload,
    kind' <> kind ->
    lookup secret kind' inp
      (Complete (make_entry secret kind inp payload)) = None.
Proof.
  intros secret kind kind' inp payload Hneq.
  apply corrupt_manifest_rejected. right. left.
  simpl. intro H. apply Hneq. symmetry. exact H.
Qed.

(* ---------- defcache canonicalisation: alpha-renaming ---------- *)

Inductive val : Type :=
  | VNum (n : nat)
  | VBytes (bs : bytes).

Inductive expr : Type :=
  | EConst (n : nat)
  | EVar (x : nat)
  | EGlobal (g : bytes)
  | EAdd (a b : expr).

Fixpoint eval (env : nat -> option nat)
    (genv : bytes -> option bytes) (e : expr) : option val :=
  match e with
  | EConst n => Some (VNum n)
  | EVar x => option_map VNum (env x)
  | EGlobal g => option_map VBytes (genv g)
  | EAdd a b =>
      match eval env genv a, eval env genv b with
      | Some (VNum x), Some (VNum y) => Some (VNum (x + y))
      | _, _ => None
      end
  end.

Fixpoint rename_expr (r : nat -> nat) (gr : bytes -> bytes)
    (e : expr) : expr :=
  match e with
  | EConst n => EConst n
  | EVar x => EVar (r x)
  | EGlobal g => EGlobal (gr g)
  | EAdd a b => EAdd (rename_expr r gr a) (rename_expr r gr b)
  end.

Lemma eval_rename :
  forall (r : nat -> nat) (gr : bytes -> bytes)
    env env' genv genv' e,
    (forall x, env' (r x) = env x) ->
    (forall g, genv' (gr g) = genv g) ->
    eval env' genv' (rename_expr r gr e) = eval env genv e.
Proof.
  intros r gr env env' genv genv' e. revert env env'.
  induction e; intros env env' Henv Hgenv; simpl.
  - reflexivity.
  - rewrite Henv. reflexivity.
  - rewrite Hgenv. reflexivity.
  - rewrite (IHe1 env env' Henv Hgenv),
      (IHe2 env env' Henv Hgenv). reflexivity.
Qed.

Definition update (env : nat -> option nat) (x n : nat)
    : nat -> option nat :=
  fun y => if Nat.eq_dec y x then Some n else env y.

(* An SSA unit: straight-line numeric assignments, then a
   final expression.  Assignments are the SSA definitions;
   renaming them is the _normalize renumbering. *)
Fixpoint exec_list (assigns : list (nat * expr))
    (env : nat -> option nat) (genv : bytes -> option bytes)
    (final : expr) : option val :=
  match assigns with
  | [] => eval env genv final
  | (x, e) :: t =>
      match eval env genv e with
      | Some (VNum n) =>
          exec_list t (update env x n) genv final
      | _ => None
      end
  end.

Definition rename_assigns (r : nat -> nat) (gr : bytes -> bytes)
    (assigns : list (nat * expr)) : list (nat * expr) :=
  map (fun p => (r (fst p), rename_expr r gr (snd p))) assigns.

Definition injective (r : nat -> nat) : Prop :=
  forall x y, r x = r y -> x = y.

(* Alpha-renaming preserves semantics.  Injectivity of the SSA
   renumbering is essential: without it two distinct SSA
   values collapse into one slot and a later read can observe
   the wrong assignment.  The global renaming needs only the
   environment correspondence, which content naming supplies
   below. *)
Theorem exec_rename :
  forall (r : nat -> nat) (gr : bytes -> bytes)
    assigns env env' genv genv' final,
    injective r ->
    (forall x, env' (r x) = env x) ->
    (forall g, genv' (gr g) = genv g) ->
    exec_list (rename_assigns r gr assigns) env' genv'
      (rename_expr r gr final)
    = exec_list assigns env genv final.
Proof.
  intros r gr assigns. induction assigns as [|[x e] t IH];
    intros env env' genv genv' final Hinj Henv Hgenv; simpl.
  - apply eval_rename; assumption.
  - unfold rename_assigns in *. simpl in *.
    rewrite (eval_rename r gr env env' genv genv' e Henv Hgenv).
    destruct (eval env genv e) as [[n|bs]|]; try reflexivity.
    apply IH; try assumption.
    intro z. unfold update.
    destruct (Nat.eq_dec (r z) (r x)) as [Hrz|Hrz];
      destruct (Nat.eq_dec z x) as [Hzx|Hzx].
    + reflexivity.
    + exfalso. apply Hzx. apply Hinj. exact Hrz.
    + exfalso. apply Hrz. rewrite Hzx. reflexivity.
    + apply Henv.
Qed.

(* The concrete SSA renumbering: index of first appearance in
   the appearance list (the v0, v1, ... counter of _normalize),
   extended injectively to names that never appear. *)
Fixpoint first_pos (l : list nat) (x : nat) : nat :=
  match l with
  | [] => 0
  | y :: ys => if Nat.eq_dec x y then 0 else S (first_pos ys x)
  end.

Lemma nth_error_first_pos :
  forall l x, In x l -> nth_error l (first_pos l x) = Some x.
Proof.
  induction l as [|y ys IH]; intros x Hin; simpl in *.
  - contradiction.
  - destruct (Nat.eq_dec x y) as [->|Hneq].
    + reflexivity.
    + simpl. apply IH. destruct Hin as [H|H];
        [congruence | exact H].
Qed.

Lemma first_pos_injective_on :
  forall l x y,
    In x l -> In y l -> first_pos l x = first_pos l y -> x = y.
Proof.
  intros l x y Hx Hy Hpos.
  pose proof (nth_error_first_pos l x Hx) as Hnx.
  pose proof (nth_error_first_pos l y Hy) as Hny.
  rewrite Hpos in Hnx. rewrite Hnx in Hny.
  inversion Hny. reflexivity.
Qed.

Lemma first_pos_lt :
  forall l x, In x l -> first_pos l x < length l.
Proof.
  induction l as [|y ys IH]; intros x Hin; simpl in *.
  - contradiction.
  - destruct (Nat.eq_dec x y).
    + lia.
    + assert (first_pos ys x < length ys).
      { apply IH. destruct Hin as [H|H]; [congruence|exact H]. }
      lia.
Qed.

Definition canon_ssa (appearance : list nat) (x : nat) : nat :=
  if in_dec Nat.eq_dec x appearance
  then first_pos appearance x
  else S (length appearance + x).

Theorem canon_ssa_injective :
  forall appearance, injective (canon_ssa appearance).
Proof.
  intros appearance x y H. unfold canon_ssa in H.
  destruct (in_dec Nat.eq_dec x appearance) as [Hx|Hx];
    destruct (in_dec Nat.eq_dec y appearance) as [Hy|Hy].
  - eapply first_pos_injective_on; eauto.
  - pose proof (first_pos_lt appearance x Hx). lia.
  - pose proof (first_pos_lt appearance y Hy). lia.
  - lia.
Qed.

(* Constant globals renamed by content.  The tag byte keeps
   renamed names (0 :: content) disjoint from names that were
   not renamed (1 :: original), so the correspondence below
   holds for every name, present or not.  Two globals with the
   same content -- the same panic message or string literal in
   two programs -- receive the same canonical name; different
   contents receive different canonical names. *)
Definition globals : Type := list (bytes * bytes).

Definition genv_of (G : globals) : bytes -> option bytes :=
  lookup_by bytes_eqb G.

Definition canon_global_name (G : globals) (g : bytes) : bytes :=
  match lookup_by bytes_eqb G g with
  | Some c => 0 :: c
  | None => 1 :: g
  end.

Definition canon_genv (G : globals) (name : bytes)
    : option bytes :=
  match name with
  | 0 :: c =>
      if existsb (fun p => bytes_eqb (snd p) c) G
      then Some c else None
  | _ => None
  end.

Theorem canon_genv_correspondence :
  forall G g, canon_genv G (canon_global_name G g) = genv_of G g.
Proof.
  intros G g. unfold canon_global_name, genv_of.
  destruct (lookup_by bytes_eqb G g) as [c|] eqn:E.
  - unfold canon_genv.
    assert (existsb (fun p => bytes_eqb (snd p) c) G = true).
    { apply existsb_exists.
      destruct (lookup_by_some_in _ _ _ _ _ _ E)
        as [k' [Hin _]].
      exists (k', c). split; [exact Hin|].
      simpl. apply bytes_eqb_refl. }
    rewrite H. reflexivity.
  - reflexivity.
Qed.

Theorem canon_name_content_only :
  forall G G' g g' c,
    lookup_by bytes_eqb G g = Some c ->
    lookup_by bytes_eqb G' g' = Some c ->
    canon_global_name G g = canon_global_name G' g'.
Proof.
  intros G G' g g' c H1 H2. unfold canon_global_name.
  rewrite H1, H2. reflexivity.
Qed.

Theorem canon_name_distinguishes_content :
  forall G g g' c c',
    lookup_by bytes_eqb G g = Some c ->
    lookup_by bytes_eqb G g' = Some c' ->
    canon_global_name G g = canon_global_name G g' ->
    c = c'.
Proof.
  intros G g g' c c' H1 H2 Heq. unfold canon_global_name in Heq.
  rewrite H1, H2 in Heq. inversion Heq. reflexivity.
Qed.

(* Defcache canonicalisation soundness, combined: SSA
   renumbering by first appearance plus constant-global
   renaming by content preserves the semantics of a unit,
   under the corresponding renamed environment. *)
Theorem defcache_canon_preserves :
  forall appearance G assigns env env' final,
    (forall x, env' (canon_ssa appearance x) = env x) ->
    exec_list
      (rename_assigns (canon_ssa appearance)
         (canon_global_name G) assigns)
      env' (canon_genv G)
      (rename_expr (canon_ssa appearance)
         (canon_global_name G) final)
    = exec_list assigns env (genv_of G) final.
Proof.
  intros appearance G assigns env env' final Henv.
  apply exec_rename.
  - apply canon_ssa_injective.
  - exact Henv.
  - intro g. apply canon_genv_correspondence.
Qed.

Corollary defcache_canon_preserves_closed :
  forall appearance G assigns final,
    exec_list
      (rename_assigns (canon_ssa appearance)
         (canon_global_name G) assigns)
      (fun _ => None) (canon_genv G)
      (rename_expr (canon_ssa appearance)
         (canon_global_name G) final)
    = exec_list assigns (fun _ => None) (genv_of G) final.
Proof.
  intros. apply defcache_canon_preserves. intro x. reflexivity.
Qed.

(* Pointwise environment agreement is enough for equal
   semantics; no function extensionality is needed. *)
Lemma eval_ext :
  forall env1 env2 genv1 genv2 e,
    (forall x, env1 x = env2 x) ->
    (forall g, genv1 g = genv2 g) ->
    eval env1 genv1 e = eval env2 genv2 e.
Proof.
  intros env1 env2 genv1 genv2 e. revert env1 env2.
  induction e; intros env1 env2 Henv Hgenv; simpl.
  - reflexivity.
  - rewrite Henv. reflexivity.
  - rewrite Hgenv. reflexivity.
  - rewrite (IHe1 env1 env2 Henv Hgenv),
      (IHe2 env1 env2 Henv Hgenv). reflexivity.
Qed.

Lemma exec_ext :
  forall assigns env1 env2 genv1 genv2 final,
    (forall x, env1 x = env2 x) ->
    (forall g, genv1 g = genv2 g) ->
    exec_list assigns env1 genv1 final
    = exec_list assigns env2 genv2 final.
Proof.
  induction assigns as [|[x e] t IH];
    intros env1 env2 genv1 genv2 final Henv Hgenv; simpl.
  - apply eval_ext; assumption.
  - rewrite (eval_ext env1 env2 genv1 genv2 e Henv Hgenv).
    destruct (eval env2 genv2 e) as [[n|bs]|]; try reflexivity.
    apply IH; [|exact Hgenv].
    intro y. unfold update.
    destruct (Nat.eq_dec y x); [reflexivity|apply Henv].
Qed.

Lemma canon_genv_agree_of_same_contents :
  forall G1 G2,
    (forall c, existsb (fun p => bytes_eqb (snd p) c) G1
               = existsb (fun p => bytes_eqb (snd p) c) G2) ->
    forall name, canon_genv G1 name = canon_genv G2 name.
Proof.
  intros G1 G2 H name. destruct name as [|[|n] c]; simpl;
    try reflexivity. rewrite H. reflexivity.
Qed.

(* Cross-program reuse soundness: two units from different
   programs whose canonical forms are identical, evaluated
   under pointwise-agreeing renamed environments (the empty
   environment and same-content globals are the intended
   instance), have identical semantics, so serving one
   program's sealed object for the other's unit cannot change
   observable behaviour in this model. *)
Theorem canon_equal_semantics_equal :
  forall app1 G1 assigns1 env1 env1' final1
         app2 G2 assigns2 env2 env2' final2,
    (forall x, env1' (canon_ssa app1 x) = env1 x) ->
    (forall x, env2' (canon_ssa app2 x) = env2 x) ->
    (forall x, env1' x = env2' x) ->
    (forall name, canon_genv G1 name = canon_genv G2 name) ->
    rename_assigns (canon_ssa app1) (canon_global_name G1) assigns1
    = rename_assigns (canon_ssa app2) (canon_global_name G2) assigns2 ->
    rename_expr (canon_ssa app1) (canon_global_name G1) final1
    = rename_expr (canon_ssa app2) (canon_global_name G2) final2 ->
    exec_list assigns1 env1 (genv_of G1) final1
    = exec_list assigns2 env2 (genv_of G2) final2.
Proof.
  intros app1 G1 assigns1 env1 env1' final1
         app2 G2 assigns2 env2 env2' final2
         Henv1 Henv2 Henv' Hgenv Hassigns Hfinal.
  rewrite <- (defcache_canon_preserves app1 G1 assigns1
                env1 env1' final1 Henv1).
  rewrite <- (defcache_canon_preserves app2 G2 assigns2
                env2 env2' final2 Henv2).
  rewrite Hassigns, Hfinal.
  apply exec_ext; assumption.
Qed.

(* ---------- unreachable-define dropping ---------- *)

Inductive dexpr : Type :=
  | DConst (n : nat)
  | DCall (d : nat)
  | DAdd (a b : dexpr).

Fixpoint calls_of (e : dexpr) : list nat :=
  match e with
  | DConst _ => []
  | DCall d => [d]
  | DAdd a b => calls_of a ++ calls_of b
  end.

Definition defines : Type := list (nat * dexpr).

Fixpoint eval_def (fuel : nat) (defs : defines) (e : dexpr)
    : option nat :=
  match fuel with
  | 0 => None
  | S f =>
      match e with
      | DConst n => Some n
      | DCall d =>
          match lookup_by Nat.eqb defs d with
          | Some body => eval_def f defs body
          | None => None
          end
      | DAdd a b =>
          match eval_def f defs a, eval_def f defs b with
          | Some x, Some y => Some (x + y)
          | _, _ => None
          end
      end
  end.

(* Reachability from the entry roots (main, nix_rt_* and weak
   defines in the real code) through call edges. *)
Inductive reach (defs : defines) (roots : list nat)
    : nat -> Prop :=
  | reach_root : forall r, In r roots -> reach defs roots r
  | reach_call : forall d c body,
      reach defs roots d ->
      lookup_by Nat.eqb defs d = Some body ->
      In c (calls_of body) ->
      reach defs roots c.

Definition keep_closed (defs : defines) (keep : list nat) : Prop :=
  forall d body c,
    In d keep ->
    lookup_by Nat.eqb defs d = Some body ->
    In c (calls_of body) ->
    In c keep.

Definition drop_unreachable (keep : list nat) (defs : defines)
    : defines :=
  filter (fun p => existsb (Nat.eqb (fst p)) keep) defs.

Lemma reach_in_keep :
  forall defs roots keep d,
    (forall r, In r roots -> In r keep) ->
    keep_closed defs keep ->
    reach defs roots d ->
    In d keep.
Proof.
  intros defs roots keep d Hroots Hclosed Hreach.
  induction Hreach as [r Hr | d c body _ IH Hlookup Hcall].
  - apply Hroots. exact Hr.
  - eapply Hclosed; eauto.
Qed.

Theorem dropped_not_reachable :
  forall defs roots keep d,
    (forall r, In r roots -> In r keep) ->
    keep_closed defs keep ->
    ~ In d keep ->
    ~ reach defs roots d.
Proof.
  intros defs roots keep d Hroots Hclosed Hnot Hreach.
  apply Hnot. eapply reach_in_keep; eauto.
Qed.

Lemma eval_drop_preserves_aux :
  forall fuel defs keep e,
    keep_closed defs keep ->
    (forall c, In c (calls_of e) -> In c keep) ->
    eval_def fuel (drop_unreachable keep defs) e
    = eval_def fuel defs e.
Proof.
  induction fuel as [|f IH]; intros defs keep e Hclosed Hcalls;
    [reflexivity|].
  destruct e as [n|d|a b]; simpl.
  - reflexivity.
  - assert (Hd : In d keep) by (apply Hcalls; simpl; auto).
    unfold drop_unreachable.
    rewrite (lookup_by_filter_keep nat dexpr Nat.eqb Nat.eqb_eq
               defs keep d Hd).
    destruct (lookup_by Nat.eqb defs d) as [body|] eqn:E;
      [|reflexivity].
    apply IH; [exact Hclosed|].
    intros c Hc. eapply Hclosed; eauto.
  - assert (Ha : forall c, In c (calls_of a) -> In c keep).
    { intros c Hc. apply Hcalls. simpl. apply in_or_app. auto. }
    assert (Hb : forall c, In c (calls_of b) -> In c keep).
    { intros c Hc. apply Hcalls. simpl. apply in_or_app. auto. }
    rewrite (IH defs keep a Hclosed Ha),
      (IH defs keep b Hclosed Hb). reflexivity.
Qed.

(* Dropping every define outside a root-containing,
   call-closed keep set preserves the semantics of every
   reachable call, at every fuel bound (so also in the limit:
   divergence and results are both preserved). *)
Theorem drop_unreachable_preserves_reachable :
  forall fuel defs roots keep d,
    (forall r, In r roots -> In r keep) ->
    keep_closed defs keep ->
    reach defs roots d ->
    eval_def fuel (drop_unreachable keep defs) (DCall d)
    = eval_def fuel defs (DCall d).
Proof.
  intros fuel defs roots keep d Hroots Hclosed Hreach.
  apply eval_drop_preserves_aux; [exact Hclosed|].
  intros c Hc. simpl in Hc. destruct Hc as [->|[]].
  eapply reach_in_keep; eauto.
Qed.

Corollary drop_unreachable_preserves_root :
  forall fuel defs roots keep root,
    (forall r, In r roots -> In r keep) ->
    keep_closed defs keep ->
    In root roots ->
    eval_def fuel (drop_unreachable keep defs) (DCall root)
    = eval_def fuel defs (DCall root).
Proof.
  intros fuel defs roots keep root Hroots Hclosed Hroot.
  eapply drop_unreachable_preserves_reachable; eauto.
  apply reach_root. exact Hroot.
Qed.

(* The same filter argument for globals: dropping globals
   outside the keep set does not change lookup of a kept
   global.  (The real code additionally always keeps mutable
   globals; that only enlarges the keep set.) *)
Lemma drop_globals_preserves_kept :
  forall (keep : list bytes) (G : globals) (g : bytes),
    In g keep ->
    genv_of (filter (fun p => existsb (bytes_eqb (fst p)) keep) G) g
    = genv_of G g.
Proof.
  intros keep G g Hg. unfold genv_of.
  apply lookup_by_filter_keep with (eqb := bytes_eqb);
    [exact bytes_eqb_eq | exact Hg].
Qed.

Print Assumptions cache_key_inj.
Print Assumptions cache_key_sensitive.
Print Assumptions store_then_hit.
Print Assumptions hit_spec.
Print Assumptions coherent_forgery_rejected.
Print Assumptions foreign_secret_miss.
Print Assumptions corrupt_payload_rejected.
Print Assumptions corrupt_manifest_rejected.
Print Assumptions torn_rejected.
Print Assumptions changed_inputs_miss.
Print Assumptions canon_ssa_injective.
Print Assumptions canon_genv_correspondence.
Print Assumptions defcache_canon_preserves.
Print Assumptions canon_equal_semantics_equal.
Print Assumptions dropped_not_reachable.
Print Assumptions drop_unreachable_preserves_reachable.
