(* R4 compiler-pass correctness, labelled intermediate:
   a Rocq-verified translation-validation checker.

   Source is the R1/R2 core model (Nox.Core expr/stmt, eval,
   exec).  Target is a model IR (texpr/tstmt, teval, texec)
   whose operations are the lowered forms the frontend is
   supposed to emit: checked arithmetic with a trap branch
   (the llvm.s{add,sub,mul}.with.overflow + panic-branch
   shape), guarded division, bounds-checked indexing,
   explicit defer cleanup insertion at block exit, and
   must-use already discharged statically (R2 typing state;
   the machine obligation list is carried unchanged).

   The checker (check_expr / check_stmt / check_prog) is a
   decidable structural relation between a source program
   and a candidate target program.  Headline theorem
   check_prog_sound: if the checker accepts, target and
   source have identical observable outcomes (value, print
   trace, cleanup order, panic reason) for every fuel and
   initial state.  check_prog_lower: the model lowering
   (lower_stmt/lower_prog) is always accepted, hence
   lower_prog_correct is the simulation/refinement
   statement for model lowering of the subset.

   The checker also accepts one genuine optimization:
   bounds-check elision (TIndexElided) when the index is a
   literal proved in range, and only then
   (check_elided_literal_in_range /
   check_elided_literal_out_of_range /
   elided_index_correct_under_precondition /
   elided_index_counterexample_outside).

   Mutant target forms a buggy lowering could emit --
   wrapping arithmetic, dropped bounds check, swallowed
   panic, dropped cleanup, FIFO instead of LIFO cleanup --
   are constructors of the target IR, are always rejected
   by the checker (check_*_rejected theorems), and are
   shown to actually change semantics on concrete inputs
   (mutant_* examples), so rejection is not vacuous.

   Connection level, honestly: this proves the checker and
   the model lowering.  It does NOT prove that the real
   frontend (bootstrap/*.nx) emits this model IR, nor
   anything about LLVM IR text semantics; that connection
   is differential/shape evidence in
   differential/r4_checker.py (real `nxc-self ir` output
   shape-checked per site, mutants injected into real IR
   text rejected by the shape check) plus R3's 4040-program
   correspondence.  Frontend-code simulation remains
   deferred; see THEOREMS.md R4 and TRUSTED_BASE.md.

   The checker is sound but deliberately incomplete:
   semantically equivalent targets of a different shape
   (e.g. constant folding) are rejected
   (checker_incomplete_by_design).  Completeness is proved
   for the model lowering and the elision optimization.

   No Admitted, no axioms; headline Print Assumptions at
   the end must all show "Closed under the global context".
   SPDX-License-Identifier: MIT *)

Require Import ZArith.
Require Import List.
Require Import Bool.
Require Import Arith.
Require Import Lia.
Import ListNotations.
Open Scope Z_scope.
Require Import Nox.Core.
Require Import Nox.Correspondence.

(* ---------- Target IR: expressions ---------- *)

Inductive texpr : Type :=
  | TLit (n : Z)
  | TBool (b : bool)
  | TVar (x : nat)
  (* checked ops with trap branch: the correct lowering *)
  | TAdd (a b : texpr) | TSub (a b : texpr) | TMul (a b : texpr)
  | TDiv (a b : texpr) | TRem (a b : texpr)
  | TNeg (a : texpr)
  | TLt (a b : texpr) | TEq (a b : texpr)
  | TIndex (xs : list Z) (i : texpr)        (* bounds check kept *)
  | TIndexElided (xs : list Z) (i : texpr)  (* check elided:
                                               only sound under
                                               a proved 0<=i<len *)
  | TOk (a : texpr) | TErr (a : texpr)
  (* mutant lowerings a buggy pass could emit *)
  | TWAdd (a b : texpr) | TWSub (a b : texpr) | TWMul (a b : texpr)
  | TIndexUnchecked (xs : list Z) (i : texpr) (* dropped check *)
  | TAddSwallow (a b : texpr).   (* overflow panic swallowed -> 0 *)

(* Two's-complement wrapping into i32 range (mutant semantics). *)
Definition wrap_i32 (n : Z) : Z :=
  ((n - i32_min) mod 4294967296) + i32_min.

Fixpoint teval (s : store) (e : texpr) : outcome :=
  match e with
  | TLit n => if in_i32b n then Done (VInt n) else Panic POverflow
  | TBool b => Done (VBool b)
  | TVar x =>
      match lookup s x with
      | Some (v, st) => if readable st then Done v
                        else Panic PUseAfterMove
      | None => Panic PTypeError
      end
  | TAdd a b => match teval s a, teval s b with
                | Done (VInt x), Done (VInt y) => checked_add x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | TSub a b => match teval s a, teval s b with
                | Done (VInt x), Done (VInt y) => checked_sub x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | TMul a b => match teval s a, teval s b with
                | Done (VInt x), Done (VInt y) => checked_mul x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | TDiv a b => match teval s a, teval s b with
                | Done (VInt x), Done (VInt y) => checked_div x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | TRem a b => match teval s a, teval s b with
                | Done (VInt x), Done (VInt y) => checked_rem x y
                | Panic r, _ => Panic r
                | _, Panic r => Panic r
                | _, _ => Panic PTypeError end
  | TNeg a => match teval s a with
              | Done (VInt x) => checked_neg x
              | Panic r => Panic r
              | _ => Panic PTypeError end
  | TLt a b => match teval s a, teval s b with
               | Done (VInt x), Done (VInt y) => Done (VBool (x <? y))
               | Panic r, _ => Panic r
               | _, Panic r => Panic r
               | _, _ => Panic PTypeError end
  | TEq a b => match teval s a, teval s b with
               | Done (VInt x), Done (VInt y) => Done (VBool (x =? y))
               | Panic r, _ => Panic r
               | _, Panic r => Panic r
               | _, _ => Panic PTypeError end
  | TIndex xs i => match teval s i with
                   | Done (VInt n) => checked_index xs n
                   | Panic r => Panic r
                   | _ => Panic PTypeError end
  | TIndexElided xs i => match teval s i with
                         | Done (VInt n) =>
                             Done (VInt (nth (Z.to_nat n) xs 0))
                         | Panic r => Panic r
                         | _ => Panic PTypeError end
  | TOk a => match teval s a with
             | Done (VInt x) => Done (VOk x)
             | Panic r => Panic r
             | _ => Panic PTypeError end
  | TErr a => match teval s a with
              | Done (VInt x) => Done (VErr x)
              | Panic r => Panic r
              | _ => Panic PTypeError end
  | TWAdd a b => match teval s a, teval s b with
                 | Done (VInt x), Done (VInt y) =>
                     Done (VInt (wrap_i32 (x + y)))
                 | Panic r, _ => Panic r
                 | _, Panic r => Panic r
                 | _, _ => Panic PTypeError end
  | TWSub a b => match teval s a, teval s b with
                 | Done (VInt x), Done (VInt y) =>
                     Done (VInt (wrap_i32 (x - y)))
                 | Panic r, _ => Panic r
                 | _, Panic r => Panic r
                 | _, _ => Panic PTypeError end
  | TWMul a b => match teval s a, teval s b with
                 | Done (VInt x), Done (VInt y) =>
                     Done (VInt (wrap_i32 (x * y)))
                 | Panic r, _ => Panic r
                 | _, Panic r => Panic r
                 | _, _ => Panic PTypeError end
  | TIndexUnchecked xs i => match teval s i with
                            | Done (VInt n) =>
                                Done (VInt (nth (Z.to_nat n) xs 0))
                            | Panic r => Panic r
                            | _ => Panic PTypeError end
  | TAddSwallow a b => match teval s a, teval s b with
                       | Done (VInt x), Done (VInt y) =>
                           match checked_add x y with
                           | Done v => Done v
                           | Panic _ => Done (VInt 0) end
                       | Panic r, _ => Panic r
                       | _, Panic r => Panic r
                       | _, _ => Panic PTypeError end
  end.

(* Elided and unchecked indexing have identical semantics;
   the difference is purely the checker's precondition. *)
Theorem elided_unchecked_same_semantics : forall s xs i,
  teval s (TIndexElided xs i) = teval s (TIndexUnchecked xs i).
Proof. reflexivity. Qed.

(* ---------- Bounds-check elimination correctness ---------- *)

(* Under the proved precondition the elided form is exactly
   the checked form (against bounds_elision_safe /
   checked_index_in_range from R1). *)
Theorem elided_index_correct_under_precondition : forall xs i,
  0 <= i -> i < Z.of_nat (length xs) ->
  Done (VInt (nth (Z.to_nat i) xs 0)) = checked_index xs i.
Proof.
  intros xs i H1 H2.
  rewrite checked_index_in_range by (split; assumption).
  reflexivity.
Qed.

(* Outside the precondition elision is wrong, both sides:
   the checked form panics, the elided form silently reads
   the default / an in-range element. *)
Theorem elided_index_counterexample_outside :
  checked_index [10; 20] 5 = Panic PIndexOutOfBounds /\
  Done (VInt (nth (Z.to_nat 5) [10; 20] 0)) = Done (VInt 0) /\
  checked_index [10; 20] (-1) = Panic PIndexOutOfBounds /\
  Done (VInt (nth (Z.to_nat (-1)) [10; 20] 0)) = Done (VInt 10).
Proof. repeat split; reflexivity. Qed.

(* ---------- Expression checker and lowering ---------- *)

Fixpoint list_eqb_z (l1 l2 : list Z) : bool :=
  match l1, l2 with
  | [], [] => true
  | x :: r1, y :: r2 => (x =? y) && list_eqb_z r1 r2
  | _, _ => false
  end.

Lemma list_eqb_z_refl : forall l, list_eqb_z l l = true.
Proof.
  induction l as [|x r IH]; simpl; [reflexivity|].
  rewrite Z.eqb_refl, IH. reflexivity.
Qed.

Lemma list_eqb_z_eq : forall l1 l2,
  list_eqb_z l1 l2 = true -> l1 = l2.
Proof.
  induction l1 as [|x r1 IH]; intros [|y r2] H; simpl in H;
    try discriminate; [reflexivity|].
  apply andb_prop in H. destruct H as [H1 H2].
  apply Z.eqb_eq in H1. subst y. f_equal. apply IH. exact H2.
Qed.

Fixpoint check_expr (e : expr) (t : texpr) : bool :=
  match e, t with
  | ELit n, TLit m => n =? m
  | EBool b, TBool c => Bool.eqb b c
  | EVar x, TVar y => Nat.eqb x y
  | EAdd a b, TAdd ta tb => check_expr a ta && check_expr b tb
  | ESub a b, TSub ta tb => check_expr a ta && check_expr b tb
  | EMul a b, TMul ta tb => check_expr a ta && check_expr b tb
  | EDiv a b, TDiv ta tb => check_expr a ta && check_expr b tb
  | ERem a b, TRem ta tb => check_expr a ta && check_expr b tb
  | ENeg a, TNeg ta => check_expr a ta
  | ELt a b, TLt ta tb => check_expr a ta && check_expr b tb
  | EEq a b, TEq ta tb => check_expr a ta && check_expr b tb
  | EIndex xs i, TIndex ys ti =>
      list_eqb_z xs ys && check_expr i ti
  (* elision accepted only for a literal index proved in
     range: the checker's one optimization *)
  | EIndex xs i, TIndexElided ys ti =>
      match i, ti with
      | ELit n, TLit m =>
          list_eqb_z xs ys && (n =? m) && (0 <=? n) &&
          (n <? Z.of_nat (length xs))
      | _, _ => false
      end
  | EOk a, TOk ta => check_expr a ta
  | EErr a, TErr ta => check_expr a ta
  | _, _ => false
  end.

Fixpoint lower_expr (e : expr) : texpr :=
  match e with
  | ELit n => TLit n
  | EBool b => TBool b
  | EVar x => TVar x
  | EAdd a b => TAdd (lower_expr a) (lower_expr b)
  | ESub a b => TSub (lower_expr a) (lower_expr b)
  | EMul a b => TMul (lower_expr a) (lower_expr b)
  | EDiv a b => TDiv (lower_expr a) (lower_expr b)
  | ERem a b => TRem (lower_expr a) (lower_expr b)
  | ENeg a => TNeg (lower_expr a)
  | ELt a b => TLt (lower_expr a) (lower_expr b)
  | EEq a b => TEq (lower_expr a) (lower_expr b)
  | EIndex xs i => TIndex xs (lower_expr i)
  | EOk a => TOk (lower_expr a)
  | EErr a => TErr (lower_expr a)
  end.

(* Checker soundness, expressions: acceptance implies
   identical outcomes in every store. *)
Theorem check_expr_sound : forall e t,
  check_expr e t = true -> forall s, teval s t = eval s e.
Proof.
  induction e; intros t H s; destruct t; simpl in H;
    try discriminate; simpl.
  - apply Z.eqb_eq in H. subst. reflexivity.
  - destruct b, b0; simpl in H; congruence.
  - apply Nat.eqb_eq in H. subst. reflexivity.
  - apply andb_prop in H. destruct H as [H1 H2].
    rewrite (IHe1 t1 H1 s), (IHe2 t2 H2 s). reflexivity.
  - apply andb_prop in H. destruct H as [H1 H2].
    rewrite (IHe1 t1 H1 s), (IHe2 t2 H2 s). reflexivity.
  - apply andb_prop in H. destruct H as [H1 H2].
    rewrite (IHe1 t1 H1 s), (IHe2 t2 H2 s). reflexivity.
  - apply andb_prop in H. destruct H as [H1 H2].
    rewrite (IHe1 t1 H1 s), (IHe2 t2 H2 s). reflexivity.
  - apply andb_prop in H. destruct H as [H1 H2].
    rewrite (IHe1 t1 H1 s), (IHe2 t2 H2 s). reflexivity.
  - rewrite (IHe t H s). reflexivity.
  - apply andb_prop in H. destruct H as [H1 H2].
    rewrite (IHe1 t1 H1 s), (IHe2 t2 H2 s). reflexivity.
  - apply andb_prop in H. destruct H as [H1 H2].
    rewrite (IHe1 t1 H1 s), (IHe2 t2 H2 s). reflexivity.
  - (* EIndex / TIndex *)
    apply andb_prop in H. destruct H as [H1 H2].
    apply list_eqb_z_eq in H1. subst xs0.
    rewrite (IHe t H2 s). reflexivity.
  - (* EIndex / TIndexElided: only literal in-range passes *)
    destruct e; simpl in H; try discriminate.
    destruct t; simpl in H; try discriminate.
    apply andb_prop in H. destruct H as [H Hlt].
    apply andb_prop in H. destruct H as [H Hge].
    apply andb_prop in H. destruct H as [Hxs Hnm].
    apply list_eqb_z_eq in Hxs. subst xs0.
    apply Z.eqb_eq in Hnm. subst n0.
    assert (HgeP : 0 <= n) by (apply Z.leb_le; exact Hge).
    assert (HltP : n < Z.of_nat (length xs))
      by (apply Z.ltb_lt; exact Hlt).
    assert (Heq : teval s (TLit n) = eval s (ELit n))
      by reflexivity.
    rewrite Heq. destruct (eval s (ELit n)) eqn:Ev; simpl.
    + simpl in Ev. destruct (in_i32b n) eqn:E; simpl in Ev;
        [|discriminate].
      destruct v; try discriminate.
      injection Ev as ->.
      rewrite checked_index_in_range by (split; assumption).
      reflexivity.
    + reflexivity.
  - rewrite (IHe t H s). reflexivity.
  - rewrite (IHe t H s). reflexivity.
Qed.

(* Completeness for the model lowering. *)
Theorem check_expr_lower : forall e,
  check_expr e (lower_expr e) = true.
Proof.
  induction e; simpl;
    rewrite ?IHe, ?IHe1, ?IHe2, ?Z.eqb_refl, ?Nat.eqb_refl,
            ?list_eqb_z_refl; try reflexivity.
  destruct b; reflexivity.
Qed.

(* Simulation for expression lowering. *)
Theorem lower_expr_correct : forall e s,
  teval s (lower_expr e) = eval s e.
Proof.
  intros e s. apply check_expr_sound. apply check_expr_lower.
Qed.

(* Observable form: encodings (R3) agree. *)
Theorem check_expr_observable : forall e t s,
  check_expr e t = true ->
  enc_outcome (teval s t) = enc_outcome (eval s e).
Proof.
  intros e t s H. rewrite (check_expr_sound e t H s).
  reflexivity.
Qed.

(* Elision acceptance/rejection is exactly the precondition. *)
Theorem check_elided_literal_in_range : forall xs n,
  0 <= n -> n < Z.of_nat (length xs) ->
  check_expr (EIndex xs (ELit n)) (TIndexElided xs (TLit n)) = true.
Proof.
  intros xs n H1 H2. simpl.
  rewrite list_eqb_z_refl, Z.eqb_refl.
  apply Z.leb_le in H1. apply Z.ltb_lt in H2.
  rewrite H1, H2. reflexivity.
Qed.

Theorem check_elided_literal_out_of_range : forall xs n,
  ~ (0 <= n < Z.of_nat (length xs)) ->
  check_expr (EIndex xs (ELit n)) (TIndexElided xs (TLit n)) = false.
Proof.
  intros xs n H. simpl.
  rewrite list_eqb_z_refl, Z.eqb_refl. simpl.
  destruct (0 <=? n) eqn:E1; simpl; [|reflexivity].
  destruct (n <? Z.of_nat (length xs)) eqn:E2; [|reflexivity].
  apply Z.leb_le in E1. apply Z.ltb_lt in E2.
  exfalso. apply H. split; assumption.
Qed.

Theorem check_elided_nonliteral_rejected : forall xs x,
  check_expr (EIndex xs (EVar x)) (TIndexElided xs (TVar x)) = false.
Proof. reflexivity. Qed.

(* Mutant expression lowerings are always rejected. *)
Theorem check_wrapping_add_rejected : forall a b ta tb,
  check_expr (EAdd a b) (TWAdd ta tb) = false.
Proof. reflexivity. Qed.

Theorem check_wrapping_sub_rejected : forall a b ta tb,
  check_expr (ESub a b) (TWSub ta tb) = false.
Proof. reflexivity. Qed.

Theorem check_wrapping_mul_rejected : forall a b ta tb,
  check_expr (EMul a b) (TWMul ta tb) = false.
Proof. reflexivity. Qed.

Theorem check_unchecked_index_rejected : forall xs i ti,
  check_expr (EIndex xs i) (TIndexUnchecked xs ti) = false.
Proof. intros xs i ti. destruct i, ti; reflexivity. Qed.

Theorem check_swallowed_panic_rejected : forall a b ta tb,
  check_expr (EAdd a b) (TAddSwallow ta tb) = false.
Proof. reflexivity. Qed.

(* ... and the mutants really do change semantics, so
   rejection is not vacuous (negative controls). *)
Example mutant_wrapping_add_differs :
  teval [] (TWAdd (TLit i32_max) (TLit 1)) = Done (VInt i32_min) /\
  eval [] (EAdd (ELit i32_max) (ELit 1)) = Panic POverflow.
Proof. split; reflexivity. Qed.

Example mutant_wrapping_mul_differs :
  teval [] (TWMul (TLit 100000) (TLit 100000)) =
    Done (VInt (wrap_i32 10000000000)) /\
  eval [] (EMul (ELit 100000) (ELit 100000)) = Panic POverflow.
Proof. split; reflexivity. Qed.

Example mutant_unchecked_index_differs :
  teval [] (TIndexUnchecked [10; 20] (TLit 5)) = Done (VInt 0) /\
  eval [] (EIndex [10; 20] (ELit 5)) = Panic PIndexOutOfBounds.
Proof. split; reflexivity. Qed.

Example mutant_swallowed_panic_differs :
  teval [] (TAddSwallow (TLit i32_max) (TLit 1)) = Done (VInt 0) /\
  eval [] (EAdd (ELit i32_max) (ELit 1)) = Panic POverflow.
Proof. split; reflexivity. Qed.

(* Sound but incomplete by design: a constant-folded target
   is semantically equal here yet rejected.  Completeness
   is claimed only for lower_expr and literal elision. *)
Example checker_incomplete_by_design :
  check_expr (EAdd (ELit 1) (ELit 2)) (TLit 3) = false /\
  teval [] (TLit 3) = eval [] (EAdd (ELit 1) (ELit 2)).
Proof. split; reflexivity. Qed.

(* ---------- Target IR: statements ---------- *)

Inductive tstmt : Type :=
  | TLet (x : nat) (e : texpr)
  | TAssign (x : nat) (e : texpr)
  | TPrint (e : texpr)
  | TIf (c : texpr) (t f : list tstmt)
  | TWhile (c : texpr) (body : list tstmt)
  | TDefer (id : nat)
  | TBlock (body : list tstmt)  (* cleanup insertion at exit *)
  | TLetResult (x : nat) (e : texpr)
  | TCheck (x : nat)
  | TMove (x : nat)
  | TBorrow (x : nat)
  | TBorrowMut (x : nat)
  | TDrop (x : nat)
  | TPanic
  (* mutant lowerings *)
  | TBlockNoCleanup (body : list tstmt)   (* cleanup dropped *)
  | TBlockFifoCleanup (body : list tstmt) (* cleanup reordered *)
  | TPanicSwallowed.                      (* panic -> continue *)

(* FIFO cleanup mutant state update. *)
Definition run_defers_fifo (s : state) : state :=
  mkState (st_store s) [] (st_trace s)
          (st_cleanup s ++ rev (st_defers s)) (st_pending s).

(* Fuelled target execution, mirroring Core.exec.  Panic does
   not run defers (S0.1); normal block exit inserts cleanup
   LIFO exactly once; must-use obligation state is carried
   and checked at block exit exactly as in the source. *)
Fixpoint texec (fuel : nat) (s : state) (prog : list tstmt)
  : s_outcome :=
  match fuel with
  | O => SOutOfFuel s
  | S fuel' =>
    match prog with
    | [] => SDone s
    | st :: rest =>
      match st with
      | TLet x e | TAssign x e =>
          match teval (st_store s) e with
          | Done v => texec fuel'
              (mkState (update (st_store s) x v Owned)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (st_pending s)) rest
          | Panic r => SPanicOut r s
          end
      | TPrint e =>
          match teval (st_store s) e with
          | Done (VInt n) => texec fuel'
              (mkState (st_store s) (st_defers s)
                       (st_trace s ++ [n]) (st_cleanup s)
                       (st_pending s)) rest
          | Done _ => SPanicOut PTypeError s
          | Panic r => SPanicOut r s
          end
      | TIf c t f =>
          match teval (st_store s) c with
          | Done (VBool true) =>
              match texec fuel' s t with
              | SDone s' => texec fuel' s' rest
              | other => other end
          | Done (VBool false) =>
              match texec fuel' s f with
              | SDone s' => texec fuel' s' rest
              | other => other end
          | Done _ => SPanicOut PTypeError s
          | Panic r => SPanicOut r s
          end
      | TWhile c body =>
          match teval (st_store s) c with
          | Done (VBool true) =>
              match texec fuel' s body with
              | SDone s' => texec fuel' s' (TWhile c body :: rest)
              | other => other end
          | Done (VBool false) => texec fuel' s rest
          | Done _ => SPanicOut PTypeError s
          | Panic r => SPanicOut r s
          end
      | TDefer id => texec fuel'
          (mkState (st_store s) (id :: st_defers s) (st_trace s)
                   (st_cleanup s) (st_pending s)) rest
      | TBlock body =>
          let inner := mkState (st_store s) [] (st_trace s)
                               (st_cleanup s) [] in
          match texec fuel' inner body with
          | SDone s' =>
              match st_pending s' with
              | _ :: _ => SPanicOut PMustUseUnchecked s'
              | [] => texec fuel'
                (mkState (st_store s') (st_defers s)
                         (st_trace s')
                         (st_cleanup (run_defers s'))
                         (st_pending s)) rest
              end
          | other => other
          end
      | TBlockNoCleanup body =>
          let inner := mkState (st_store s) [] (st_trace s)
                               (st_cleanup s) [] in
          match texec fuel' inner body with
          | SDone s' =>
              match st_pending s' with
              | _ :: _ => SPanicOut PMustUseUnchecked s'
              | [] => texec fuel'
                (mkState (st_store s') (st_defers s)
                         (st_trace s') (st_cleanup s')
                         (st_pending s)) rest
              end
          | other => other
          end
      | TBlockFifoCleanup body =>
          let inner := mkState (st_store s) [] (st_trace s)
                               (st_cleanup s) [] in
          match texec fuel' inner body with
          | SDone s' =>
              match st_pending s' with
              | _ :: _ => SPanicOut PMustUseUnchecked s'
              | [] => texec fuel'
                (mkState (st_store s') (st_defers s)
                         (st_trace s')
                         (st_cleanup (run_defers_fifo s'))
                         (st_pending s)) rest
              end
          | other => other
          end
      | TLetResult x e =>
          match teval (st_store s) e with
          | Done v => texec fuel'
              (mkState (update (st_store s) x v Owned)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (x :: st_pending s)) rest
          | Panic r => SPanicOut r s
          end
      | TCheck x => texec fuel'
          (mkState (st_store s) (st_defers s) (st_trace s)
                   (st_cleanup s)
                   (remove Nat.eq_dec x (st_pending s))) rest
      | TMove x =>
          match lookup (st_store s) x with
          | Some (v, Owned) => texec fuel'
              (mkState (update (st_store s) x v Moved)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (st_pending s)) rest
          | _ => SPanicOut PUseAfterMove s
          end
      | TBorrow x =>
          match lookup (st_store s) x with
          | Some (v, Owned) => texec fuel'
              (mkState (update (st_store s) x v Borrowed)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (st_pending s)) rest
          | _ => SPanicOut PUseAfterMove s
          end
      | TBorrowMut x =>
          match lookup (st_store s) x with
          | Some (v, Owned) => texec fuel'
              (mkState (update (st_store s) x v BorrowMut)
                       (st_defers s) (st_trace s)
                       (st_cleanup s) (st_pending s)) rest
          | _ => SPanicOut PUseAfterMove s
          end
      | TDrop x =>
          match lookup (st_store s) x with
          | Some (v, stt) =>
              if readable stt then texec fuel'
                (mkState (update (st_store s) x v Dropped)
                         (st_defers s) (st_trace s)
                         (st_cleanup s ++ [x]) (st_pending s)) rest
              else SPanicOut PUseAfterMove s
          | None => SPanicOut PUseAfterMove s
          end
      | TPanic => SPanicOut PExplicit s
      | TPanicSwallowed => texec fuel' s rest
      end
    end
  end.

(* ---------- Statement checker and lowering ---------- *)

Fixpoint check_stmt (s : stmt) (t : tstmt) {struct s} : bool :=
  let check_list :=
    fix cl (p : list stmt) (q : list tstmt) : bool :=
      match p, q with
      | [], [] => true
      | s' :: p', t' :: q' => check_stmt s' t' && cl p' q'
      | _, _ => false
      end in
  match s, t with
  | SLet x e, TLet y te => Nat.eqb x y && check_expr e te
  | SAssign x e, TAssign y te => Nat.eqb x y && check_expr e te
  | SPrint e, TPrint te => check_expr e te
  | SIf c a b, TIf te ta tb =>
      check_expr c te && check_list a ta && check_list b tb
  | SWhile c a, TWhile te ta => check_expr c te && check_list a ta
  | SDefer id, TDefer jd => Nat.eqb id jd
  | SBlock a, TBlock ta => check_list a ta
  | SLetResult x e, TLetResult y te =>
      Nat.eqb x y && check_expr e te
  | SCheck x, TCheck y => Nat.eqb x y
  | SMove x, TMove y => Nat.eqb x y
  | SBorrow x, TBorrow y => Nat.eqb x y
  | SBorrowMut x, TBorrowMut y => Nat.eqb x y
  | SDrop x, TDrop y => Nat.eqb x y
  | SPanic, TPanic => true
  | _, _ => false
  end.

Definition check_prog (p : list stmt) (q : list tstmt) : bool :=
  (fix cl (p : list stmt) (q : list tstmt) : bool :=
     match p, q with
     | [], [] => true
     | s' :: p', t' :: q' => check_stmt s' t' && cl p' q'
     | _, _ => false
     end) p q.

Fixpoint lower_stmt (s : stmt) {struct s} : tstmt :=
  let lower_list :=
    fix ll (p : list stmt) : list tstmt :=
      match p with
      | [] => []
      | s' :: p' => lower_stmt s' :: ll p'
      end in
  match s with
  | SLet x e => TLet x (lower_expr e)
  | SAssign x e => TAssign x (lower_expr e)
  | SPrint e => TPrint (lower_expr e)
  | SIf c a b => TIf (lower_expr c) (lower_list a) (lower_list b)
  | SWhile c a => TWhile (lower_expr c) (lower_list a)
  | SDefer id => TDefer id
  | SBlock a => TBlock (lower_list a)
  | SLetResult x e => TLetResult x (lower_expr e)
  | SCheck x => TCheck x
  | SMove x => TMove x
  | SBorrow x => TBorrow x
  | SBorrowMut x => TBorrowMut x
  | SDrop x => TDrop x
  | SPanic => TPanic
  end.

Definition lower_prog (p : list stmt) : list tstmt :=
  (fix ll (p : list stmt) : list tstmt :=
     match p with
     | [] => []
     | s' :: p' => lower_stmt s' :: ll p'
     end) p.

(* Unfolding equations (definitional; used in completeness). *)
Lemma check_stmt_if_eq : forall c a b te ta tb,
  check_stmt (SIf c a b) (TIf te ta tb) =
  check_expr c te && check_prog a ta && check_prog b tb.
Proof. reflexivity. Qed.

Lemma check_stmt_while_eq : forall c a te ta,
  check_stmt (SWhile c a) (TWhile te ta) =
  check_expr c te && check_prog a ta.
Proof. reflexivity. Qed.

Lemma check_stmt_block_eq : forall a ta,
  check_stmt (SBlock a) (TBlock ta) = check_prog a ta.
Proof. reflexivity. Qed.

Lemma lower_stmt_if_eq : forall c a b,
  lower_stmt (SIf c a b) =
  TIf (lower_expr c) (lower_prog a) (lower_prog b).
Proof. reflexivity. Qed.

Lemma lower_stmt_while_eq : forall c a,
  lower_stmt (SWhile c a) = TWhile (lower_expr c) (lower_prog a).
Proof. reflexivity. Qed.

Lemma lower_stmt_block_eq : forall a,
  lower_stmt (SBlock a) = TBlock (lower_prog a).
Proof. reflexivity. Qed.

Lemma check_prog_cons_eq : forall s p t q,
  check_prog (s :: p) (t :: q) = check_stmt s t && check_prog p q.
Proof. reflexivity. Qed.

Lemma lower_prog_cons_eq : forall s p,
  lower_prog (s :: p) = lower_stmt s :: lower_prog p.
Proof. reflexivity. Qed.

(* Sizes, for completeness by strong induction (stmt_ind has
   no hypotheses for nested statement lists). *)
Fixpoint size_stmt (s : stmt) {struct s} : nat :=
  let size_list :=
    fix sl (p : list stmt) : nat :=
      match p with
      | [] => 0%nat
      | s' :: p' => S (size_stmt s' + sl p')
      end in
  match s with
  | SIf _ a b => S (size_list a + size_list b)
  | SWhile _ a => S (size_list a)
  | SBlock a => S (size_list a)
  | _ => 1%nat
  end.

Definition size_prog (p : list stmt) : nat :=
  (fix sl (p : list stmt) : nat :=
     match p with
     | [] => 0%nat
     | s' :: p' => S (size_stmt s' + sl p')
     end) p.

Lemma size_stmt_if_eq : forall c a b,
  size_stmt (SIf c a b) = S (size_prog a + size_prog b).
Proof. reflexivity. Qed.

Lemma size_stmt_while_eq : forall c a,
  size_stmt (SWhile c a) = S (size_prog a).
Proof. reflexivity. Qed.

Lemma size_stmt_block_eq : forall a,
  size_stmt (SBlock a) = S (size_prog a).
Proof. reflexivity. Qed.

Lemma size_prog_cons_eq : forall s p,
  size_prog (s :: p) = S (size_stmt s + size_prog p).
Proof. reflexivity. Qed.

Lemma size_stmt_pos : forall s, (1 <= size_stmt s)%nat.
Proof. destruct s; simpl; lia. Qed.

(* ---------- Checker soundness, statements ---------- *)

(* Headline: checker acceptance implies identical observable
   outcomes -- final state on SDone (hence trace and cleanup
   order), panic reason and state on SPanicOut, out-of-fuel
   state -- for every fuel and initial state. *)
Theorem check_prog_sound : forall fuel p q,
  check_prog p q = true -> forall s, texec fuel s q = exec fuel s p.
Proof.
  induction fuel; intros p q H s.
  - reflexivity.
  - destruct p as [|st p']; destruct q as [|t q'];
      simpl in H; try discriminate; [reflexivity|].
    apply andb_prop in H. destruct H as [Hst Hrest].
    destruct st as [x e|x e|e|c a bb|c a|id|a|x e|x|x|x|x|x|];
    destruct t as [y te|y te|te|te ta tb|te ta|jd|ta|y te|y|y|y|y|y|
                   |ta|ta|];
    simpl in Hst; try discriminate.
    + (* SLet / TLet *)
      apply andb_prop in Hst. destruct Hst as [Hx He].
      apply Nat.eqb_eq in Hx. subst y.
      cbn [texec exec].
      assert (Hev : teval (st_store s) te = eval (st_store s) e)
        by (apply check_expr_sound; exact He).
      destruct (eval (st_store s) e) eqn:Ev;
      destruct (teval (st_store s) te) eqn:Tv; try congruence.
      injection Hev as ->. apply IHfuel. exact Hrest.
    + (* SAssign / TAssign *)
      apply andb_prop in Hst. destruct Hst as [Hx He].
      apply Nat.eqb_eq in Hx. subst y.
      cbn [texec exec].
      assert (Hev : teval (st_store s) te = eval (st_store s) e)
        by (apply check_expr_sound; exact He).
      destruct (eval (st_store s) e) eqn:Ev;
      destruct (teval (st_store s) te) eqn:Tv; try congruence.
      injection Hev as ->. apply IHfuel. exact Hrest.
    + (* SPrint / TPrint *)
      cbn [texec exec].
      assert (Hev : teval (st_store s) te = eval (st_store s) e)
        by (apply check_expr_sound; exact Hst).
      destruct (eval (st_store s) e) eqn:Ev;
      destruct (teval (st_store s) te) eqn:Tv; try congruence.
      injection Hev as ->. destruct v; simpl; try reflexivity.
      apply IHfuel. exact Hrest.
    + (* SIf / TIf *)
      apply andb_prop in Hst. destruct Hst as [Hst Hb2].
      apply andb_prop in Hst. destruct Hst as [He Hb1].
      cbn [texec exec].
      assert (Hev : teval (st_store s) te = eval (st_store s) c)
        by (apply check_expr_sound; exact He).
      destruct (eval (st_store s) c) eqn:Ev;
      destruct (teval (st_store s) te) eqn:Tv; try congruence.
      injection Hev as ->. destruct v; simpl; try reflexivity.
      destruct b.
      * rewrite (IHfuel a ta Hb1 s). destruct (exec fuel s a);
          try reflexivity. apply IHfuel. exact Hrest.
      * rewrite (IHfuel bb tb Hb2 s). destruct (exec fuel s bb);
          try reflexivity. apply IHfuel. exact Hrest.
    + (* SWhile / TWhile *)
      apply andb_prop in Hst. destruct Hst as [He Hb].
      cbn [texec exec].
      assert (Hev : teval (st_store s) te = eval (st_store s) c)
        by (apply check_expr_sound; exact He).
      destruct (eval (st_store s) c) eqn:Ev;
      destruct (teval (st_store s) te) eqn:Tv; try congruence.
      injection Hev as ->. destruct v; simpl; try reflexivity.
      destruct b.
      * rewrite (IHfuel a ta Hb s). destruct (exec fuel s a);
          try reflexivity.
        apply IHfuel. simpl. rewrite He. simpl.
        rewrite Hb. exact Hrest.
      * apply IHfuel. exact Hrest.
    + (* SDefer / TDefer *)
      apply Nat.eqb_eq in Hst. subst jd.
      cbn [texec exec]. apply IHfuel. exact Hrest.
    + (* SBlock / TBlock *)
      cbn [texec exec].
      rewrite (IHfuel a ta Hst
                 (mkState (st_store s) [] (st_trace s)
                          (st_cleanup s) [])).
      destruct (exec fuel
                  (mkState (st_store s) [] (st_trace s)
                           (st_cleanup s) []) a);
        try reflexivity.
      destruct (st_pending s0); [|reflexivity].
      apply IHfuel. exact Hrest.
    + (* SLetResult / TLetResult *)
      apply andb_prop in Hst. destruct Hst as [Hx He].
      apply Nat.eqb_eq in Hx. subst y.
      cbn [texec exec].
      assert (Hev : teval (st_store s) te = eval (st_store s) e)
        by (apply check_expr_sound; exact He).
      destruct (eval (st_store s) e) eqn:Ev;
      destruct (teval (st_store s) te) eqn:Tv; try congruence.
      injection Hev as ->. apply IHfuel. exact Hrest.
    + (* SCheck / TCheck *)
      apply Nat.eqb_eq in Hst. subst y.
      cbn [texec exec]. apply IHfuel. exact Hrest.
    + (* SMove / TMove *)
      apply Nat.eqb_eq in Hst. subst y.
      cbn [texec exec].
      destruct (lookup (st_store s) x) as [[v stt]|];
        [destruct stt; simpl; try reflexivity;
         apply IHfuel; exact Hrest | reflexivity].
    + (* SBorrow / TBorrow *)
      apply Nat.eqb_eq in Hst. subst y.
      cbn [texec exec].
      destruct (lookup (st_store s) x) as [[v stt]|];
        [destruct stt; simpl; try reflexivity;
         apply IHfuel; exact Hrest | reflexivity].
    + (* SBorrowMut / TBorrowMut *)
      apply Nat.eqb_eq in Hst. subst y.
      cbn [texec exec].
      destruct (lookup (st_store s) x) as [[v stt]|];
        [destruct stt; simpl; try reflexivity;
         apply IHfuel; exact Hrest | reflexivity].
    + (* SDrop / TDrop *)
      apply Nat.eqb_eq in Hst. subst y.
      cbn [texec exec].
      destruct (lookup (st_store s) x) as [[v stt]|];
        [destruct (readable stt); simpl; try reflexivity;
         apply IHfuel; exact Hrest | reflexivity].
    + (* SPanic / TPanic *)
      reflexivity.
Qed.

(* Observable form: R3 encodings agree (status, panic reason,
   trace, cleanup). *)
Theorem check_prog_observable : forall fuel p q s,
  check_prog p q = true ->
  enc_s_outcome (texec fuel s q) = enc_s_outcome (exec fuel s p).
Proof.
  intros fuel p q s H.
  rewrite (check_prog_sound fuel p q H s). reflexivity.
Qed.

(* ---------- Completeness for the model lowering ---------- *)

Lemma check_lower_bound : forall n,
  (forall s, (size_stmt s <= n)%nat ->
             check_stmt s (lower_stmt s) = true) /\
  (forall p, (size_prog p <= n)%nat ->
             check_prog p (lower_prog p) = true).
Proof.
  induction n; split; intros.
  - destruct s; simpl in H; lia.
  - destruct p; [reflexivity|].
    rewrite size_prog_cons_eq in H. lia.
  - destruct IHn as [IHs IHp].
    destruct s; simpl;
      rewrite ?Nat.eqb_refl, ?check_expr_lower; try reflexivity.
    + change ((true && check_prog t (lower_prog t)) &&
              check_prog f (lower_prog f) = true).
      assert (Hsize : (size_prog t + size_prog f <= n)%nat)
        by (rewrite size_stmt_if_eq in H; lia).
      rewrite (IHp t) by lia. rewrite (IHp f) by lia.
      reflexivity.
    + change (true && check_prog body (lower_prog body) = true).
      rewrite (IHp body);
        [reflexivity | rewrite size_stmt_while_eq in H; lia].
    + change (check_prog body (lower_prog body) = true).
      rewrite (IHp body);
        [reflexivity | rewrite size_stmt_block_eq in H; lia].
  - destruct IHn as [IHs IHp].
    destruct p; [reflexivity|].
    rewrite lower_prog_cons_eq, check_prog_cons_eq.
    rewrite size_prog_cons_eq in H.
    rewrite (IHs s) by lia. rewrite (IHp p) by lia.
    reflexivity.
Qed.

Theorem check_stmt_lower : forall s,
  check_stmt s (lower_stmt s) = true.
Proof.
  intro s.
  destruct (check_lower_bound (size_stmt s)) as [Hs _].
  apply Hs. lia.
Qed.

Theorem check_prog_lower : forall p,
  check_prog p (lower_prog p) = true.
Proof.
  intro p.
  destruct (check_lower_bound (size_prog p)) as [_ Hp].
  apply Hp. lia.
Qed.

(* Simulation / refinement for model lowering of the subset:
   lowering preserves observable outcomes exactly.  This is
   about lower_stmt/lower_prog above, NOT yet about the real
   frontend code emitting them (see header). *)
Theorem lower_prog_correct : forall fuel p s,
  texec fuel s (lower_prog p) = exec fuel s p.
Proof.
  intros fuel p s. apply check_prog_sound.
  apply check_prog_lower.
Qed.

(* ---------- Mutant statement lowerings ---------- *)

Theorem check_block_no_cleanup_rejected : forall a ta,
  check_stmt (SBlock a) (TBlockNoCleanup ta) = false.
Proof. reflexivity. Qed.

Theorem check_block_fifo_cleanup_rejected : forall a ta,
  check_stmt (SBlock a) (TBlockFifoCleanup ta) = false.
Proof. reflexivity. Qed.

Theorem check_panic_swallowed_rejected :
  check_stmt SPanic TPanicSwallowed = false.
Proof. reflexivity. Qed.

(* Mutants change semantics (negative controls). *)
Example mutant_no_cleanup_differs :
  match texec 20 init_state [TBlockNoCleanup [TDefer 1]] with
  | SDone s => st_cleanup s = []
  | _ => False
  end /\
  match exec 20 init_state [SBlock [SDefer 1]] with
  | SDone s => st_cleanup s = [1]%nat
  | _ => False
  end.
Proof. split; reflexivity. Qed.

Example mutant_fifo_cleanup_differs :
  match texec 20 init_state
          [TBlockFifoCleanup [TDefer 1; TDefer 2]] with
  | SDone s => st_cleanup s = [1; 2]%nat
  | _ => False
  end /\
  match exec 20 init_state [SBlock [SDefer 1; SDefer 2]] with
  | SDone s => st_cleanup s = [2; 1]%nat
  | _ => False
  end.
Proof. split; reflexivity. Qed.

Example mutant_panic_swallowed_differs :
  match texec 20 init_state [TPanicSwallowed; TPrint (TLit 7)] with
  | SDone s => st_trace s = [7]
  | _ => False
  end /\
  match exec 20 init_state [SPanic; SPrint (ELit 7)] with
  | SPanicOut PExplicit s => st_trace s = []
  | _ => False
  end.
Proof. split; reflexivity. Qed.

(* Accepted elision end-to-end, executed in the model. *)
Example elided_literal_accepted_and_correct :
  check_prog [SPrint (EIndex [10; 20; 30] (ELit 1))]
             [TPrint (TIndexElided [10; 20; 30] (TLit 1))] = true /\
  match texec 20 init_state
          [TPrint (TIndexElided [10; 20; 30] (TLit 1))] with
  | SDone s => st_trace s = [20]
  | _ => False
  end.
Proof. split; reflexivity. Qed.

(* ---------- Assumption audit (headline theorems) ---------- *)
Print Assumptions check_expr_sound.
Print Assumptions check_prog_sound.
Print Assumptions check_prog_lower.
Print Assumptions lower_prog_correct.
Print Assumptions elided_index_correct_under_precondition.
Print Assumptions check_elided_literal_out_of_range.
Print Assumptions check_wrapping_add_rejected.
Print Assumptions check_block_no_cleanup_rejected.
