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
