(* F2: refinement extension beyond the F1 straight-line
   fragment (item 25 tranche A, local only).

   What is proved here, over the existing models
   (Nox.Core, Nox.Soundness, Nox.RealIR):

   1. Identity-literal strength reduction.  The inspected
      frontend emits a plain wrapping add/mul for a+0, 0*a,
      1*a (and a-0, 0+a, a*0, a*1) instead of the checked
      overflow sequence F1's check_real accepts; F1's
      generator avoided those forms.  Here they are proved
      equal to the checked semantics whenever the other
      operand is in i32 range: at the checked_add/sub/mul
      level, at the Core eval level, and at the RealIR
      rstep level for the wrapping instructions the
      frontend actually emits.  The in-range side condition
      is essential and is NOT discharged here for arbitrary
      registers: it must come from the frontend's typing
      (an int register holds an i32), which remains trusted.

   2. CFG semantics: basic blocks (straight-line assign /
      print / panic instructions plus jump / conditional
      branch / return terminators), fuelled execution,
      determinism, a small-step relation with determinism
      and progress, well-formedness (unique labels, all
      targets present), and compilation correctness for
      the if-then-else and while shapes against Core exec
      of SIf / SWhile over the translated bodies.  This is
      a model of the CFG shape, not a proof that the real
      frontend emits these blocks; that correspondence is
      still differential/trusted (see evidence file).

   3. Multi-argument named functions with statement bodies
      and explicit return, recursion and mutual recursion
      via fuel, left-to-right argument evaluation, arity
      and unknown-function traps.  Int-only subset,
      extending Soundness's single-argument fexpr calls.
      No typing judgment for this layer yet (labelled
      partial); determinism and the operational equations
      are proved.

   4. Strings / vectors / closures: checked byte index
      and slice, concat algebra, vector map / checked sum
      / push-index, closure composition and currying over
      Soundness's fexpr, with evaluation equations.

   5. A proved parser for a documented canonical IR-text
      fragment (byte list; opcode and fields in a
      self-delimiting unary/sign-magnitude text encoding,
      one instruction per line) over RealIR rinstr.
      print-parse roundtrip for well-formed (non-mutant,
      literals in i32) instruction lists, and parse
      soundness: a successful parse yields a well-formed
      list whose printing re-parses to itself; mutant
      instructions and out-of-range literals are rejected.
      This replaces the trusted Python translator only for
      this canonical fragment: translating real LLVM-ish
      frontend text into the canonical fragment remains
      trusted/differential, as does LLVM semantics.

   No admitted proofs, axioms, parameters or hypotheses;
   headline Print Assumptions at the end must all show
   "Closed under the global context".
   SPDX-License-Identifier: MIT *)

Require Import ZArith.
Require Import List.
Require Import Bool.
Require Import Arith.
Require Import Lia.
Require Import Wf_nat.
Import ListNotations.
Open Scope Z_scope.
Require Import Nox.Core.
Require Import Nox.Soundness.
Require Import Nox.RealIR.

(* ===================================================== *)
(* 1. Identity-literal strength reduction                *)
(* ===================================================== *)

Lemma f2_in_i32b_of_in_i32 : forall n,
  in_i32 n -> in_i32b n = true.
Proof. intros n H. apply in_i32b_true. exact H. Qed.

Theorem f2_checked_add_0_r : forall a, in_i32 a ->
  checked_add a 0 = Done (VInt a).
Proof.
  intros a Ha. unfold checked_add, checked_bin.
  rewrite ?Z.add_0_r. rewrite (f2_in_i32b_of_in_i32 a Ha).
  reflexivity.
Qed.

Theorem f2_checked_add_0_l : forall a, in_i32 a ->
  checked_add 0 a = Done (VInt a).
Proof.
  intros a Ha. unfold checked_add, checked_bin.
  rewrite ?Z.add_0_l. rewrite (f2_in_i32b_of_in_i32 a Ha).
  reflexivity.
Qed.

Theorem f2_checked_sub_0_r : forall a, in_i32 a ->
  checked_sub a 0 = Done (VInt a).
Proof.
  intros a Ha. unfold checked_sub, checked_bin.
  rewrite ?Z.sub_0_r. rewrite (f2_in_i32b_of_in_i32 a Ha).
  reflexivity.
Qed.

Theorem f2_checked_mul_0_l : forall a, in_i32 a ->
  checked_mul 0 a = Done (VInt 0).
Proof.
  intros a Ha. unfold checked_mul, checked_bin.
  rewrite ?Z.mul_0_l. reflexivity.
Qed.

Theorem f2_checked_mul_0_r : forall a, in_i32 a ->
  checked_mul a 0 = Done (VInt 0).
Proof.
  intros a Ha. unfold checked_mul, checked_bin.
  rewrite ?Z.mul_0_r. reflexivity.
Qed.

Theorem f2_checked_mul_1_l : forall a, in_i32 a ->
  checked_mul 1 a = Done (VInt a).
Proof.
  intros a Ha. unfold checked_mul, checked_bin.
  rewrite ?Z.mul_1_l. rewrite (f2_in_i32b_of_in_i32 a Ha).
  reflexivity.
Qed.

Theorem f2_checked_mul_1_r : forall a, in_i32 a ->
  checked_mul a 1 = Done (VInt a).
Proof.
  intros a Ha. unfold checked_mul, checked_bin.
  rewrite ?Z.mul_1_r. rewrite (f2_in_i32b_of_in_i32 a Ha).
  reflexivity.
Qed.

(* The side condition cannot be dropped: an out-of-range
   operand traps under checked semantics but the plain
   wrapping op would silently produce the wrapped value. *)
Example f2_identity_needs_range :
  checked_add 2147483648 0 = Panic POverflow /\
  checked_mul 1 2147483648 = Panic POverflow /\
  checked_mul 0 2147483648 = Done (VInt 0).
Proof. repeat split; reflexivity. Qed.

(* Core eval level: identity literal next to any
   subexpression that evaluates to an in-range int, and
   panic propagation through the identity form. *)
Theorem f2_eval_add_0_r : forall s e a,
  eval s e = Done (VInt a) -> in_i32 a ->
  eval s (EAdd e (ELit 0)) = Done (VInt a).
Proof.
  intros s e a He Ha. simpl. rewrite He.
  apply f2_checked_add_0_r. exact Ha.
Qed.

Theorem f2_eval_add_0_l : forall s e a,
  eval s e = Done (VInt a) -> in_i32 a ->
  eval s (EAdd (ELit 0) e) = Done (VInt a).
Proof.
  intros s e a He Ha. simpl. rewrite He.
  apply f2_checked_add_0_l. exact Ha.
Qed.

Theorem f2_eval_sub_0_r : forall s e a,
  eval s e = Done (VInt a) -> in_i32 a ->
  eval s (ESub e (ELit 0)) = Done (VInt a).
Proof.
  intros s e a He Ha. simpl. rewrite He.
  apply f2_checked_sub_0_r. exact Ha.
Qed.

Theorem f2_eval_mul_0_l : forall s e a,
  eval s e = Done (VInt a) -> in_i32 a ->
  eval s (EMul (ELit 0) e) = Done (VInt 0).
Proof.
  intros s e a He Ha. simpl. rewrite He.
  apply f2_checked_mul_0_l. exact Ha.
Qed.

Theorem f2_eval_mul_0_r : forall s e a,
  eval s e = Done (VInt a) -> in_i32 a ->
  eval s (EMul e (ELit 0)) = Done (VInt 0).
Proof.
  intros s e a He Ha. simpl. rewrite He.
  apply f2_checked_mul_0_r. exact Ha.
Qed.

Theorem f2_eval_mul_1_l : forall s e a,
  eval s e = Done (VInt a) -> in_i32 a ->
  eval s (EMul (ELit 1) e) = Done (VInt a).
Proof.
  intros s e a He Ha. simpl. rewrite He.
  apply f2_checked_mul_1_l. exact Ha.
Qed.

Theorem f2_eval_mul_1_r : forall s e a,
  eval s e = Done (VInt a) -> in_i32 a ->
  eval s (EMul e (ELit 1)) = Done (VInt a).
Proof.
  intros s e a He Ha. simpl. rewrite He.
  apply f2_checked_mul_1_r. exact Ha.
Qed.

Theorem f2_eval_identity_panic : forall s e r,
  eval s e = Panic r ->
  eval s (EAdd e (ELit 0)) = Panic r /\
  eval s (EMul (ELit 0) e) = Panic r /\
  eval s (EMul (ELit 1) e) = Panic r.
Proof.
  intros s e r He. simpl. rewrite He.
  repeat split; reflexivity.
Qed.

(* RealIR rstep level: the plain wrapping instruction the
   frontend emits for an identity literal computes exactly
   the checked result, for an in-range operand value. *)
Theorem f2_rstep_add_wrap_0_r : forall s r a x,
  rval_eval s a = Some x -> in_i32 x ->
  rstep s (IAddWrap r a (RLit 0)) =
    RContinue (rset_reg s r (RVInt x)) /\
  checked_add x 0 = Done (VInt x).
Proof.
  intros s r a x Ha Hx. split.
  - cbn [rstep rval_eval]. rewrite Ha. cbv beta iota. rewrite ?Z.add_0_r.
    rewrite wrap_i32_in_range by exact Hx. reflexivity.
  - apply f2_checked_add_0_r. exact Hx.
Qed.

Theorem f2_rstep_add_wrap_0_l : forall s r a x,
  rval_eval s a = Some x -> in_i32 x ->
  rstep s (IAddWrap r (RLit 0) a) =
    RContinue (rset_reg s r (RVInt x)) /\
  checked_add 0 x = Done (VInt x).
Proof.
  intros s r a x Ha Hx. split.
  - cbn [rstep rval_eval]. rewrite Ha. cbv beta iota. rewrite ?Z.add_0_l.
    rewrite wrap_i32_in_range by exact Hx. reflexivity.
  - apply f2_checked_add_0_l. exact Hx.
Qed.

Theorem f2_rstep_sub_wrap_0_r : forall s r a x,
  rval_eval s a = Some x -> in_i32 x ->
  rstep s (ISubWrap r a (RLit 0)) =
    RContinue (rset_reg s r (RVInt x)) /\
  checked_sub x 0 = Done (VInt x).
Proof.
  intros s r a x Ha Hx. split.
  - cbn [rstep rval_eval]. rewrite Ha. cbv beta iota. rewrite ?Z.sub_0_r.
    rewrite wrap_i32_in_range by exact Hx. reflexivity.
  - apply f2_checked_sub_0_r. exact Hx.
Qed.

Theorem f2_rstep_mul_wrap_0_l : forall s r a x,
  rval_eval s a = Some x -> in_i32 x ->
  rstep s (IMulWrap r (RLit 0) a) =
    RContinue (rset_reg s r (RVInt 0)) /\
  checked_mul 0 x = Done (VInt 0).
Proof.
  intros s r a x Ha Hx. split.
  - cbn [rstep rval_eval]. rewrite Ha. cbv beta iota. rewrite ?Z.mul_0_l.
    reflexivity.
  - apply f2_checked_mul_0_l. exact Hx.
Qed.

Theorem f2_rstep_mul_wrap_0_r : forall s r a x,
  rval_eval s a = Some x -> in_i32 x ->
  rstep s (IMulWrap r a (RLit 0)) =
    RContinue (rset_reg s r (RVInt 0)) /\
  checked_mul x 0 = Done (VInt 0).
Proof.
  intros s r a x Ha Hx. split.
  - cbn [rstep rval_eval]. rewrite Ha. cbv beta iota. rewrite ?Z.mul_0_r.
    reflexivity.
  - apply f2_checked_mul_0_r. exact Hx.
Qed.

Theorem f2_rstep_mul_wrap_1_l : forall s r a x,
  rval_eval s a = Some x -> in_i32 x ->
  rstep s (IMulWrap r (RLit 1) a) =
    RContinue (rset_reg s r (RVInt x)) /\
  checked_mul 1 x = Done (VInt x).
Proof.
  intros s r a x Ha Hx. split.
  - cbn [rstep rval_eval]. rewrite Ha. cbv beta iota. rewrite ?Z.mul_1_l.
    rewrite wrap_i32_in_range by exact Hx. reflexivity.
  - apply f2_checked_mul_1_l. exact Hx.
Qed.

Theorem f2_rstep_mul_wrap_1_r : forall s r a x,
  rval_eval s a = Some x -> in_i32 x ->
  rstep s (IMulWrap r a (RLit 1)) =
    RContinue (rset_reg s r (RVInt x)) /\
  checked_mul x 1 = Done (VInt x).
Proof.
  intros s r a x Ha Hx. split.
  - cbn [rstep rval_eval]. rewrite Ha. cbv beta iota. rewrite ?Z.mul_1_r.
    rewrite wrap_i32_in_range by exact Hx. reflexivity.
  - apply f2_checked_mul_1_r. exact Hx.
Qed.

(* ===================================================== *)
(* 2. CFG semantics: blocks, branches, if/while shapes   *)
(* ===================================================== *)

(* Straight-line block instructions: the assign/print/
   panic subset of Core stmt.  Defer/block/move/must-use
   are deliberately not in the CFG layer yet (labelled
   partial); they stay in the Core model. *)
Inductive cfg_instr : Type :=
  | CAssign (x : nat) (e : expr)
  | CPrint (e : expr)
  | CPanic.

Inductive cfg_term : Type :=
  | TJump (l : nat)
  | TBranch (c : expr) (lt lf : nat)
  | TReturn.

Definition cfg_block : Type := (list cfg_instr * cfg_term)%type.
Definition cfg_prog : Type := list (nat * cfg_block).

Fixpoint cfg_lookup (prog : cfg_prog) (l : nat)
  : option cfg_block :=
  match prog with
  | [] => None
  | (y, b) :: rest =>
      if Nat.eq_dec l y then Some b else cfg_lookup rest l
  end.

Inductive cfg_instr_outcome : Type :=
  | CfgIDone (s : state)
  | CfgIPanic (r : panic_reason) (s : state).

Fixpoint cfg_exec_instrs (instrs : list cfg_instr) (s : state)
  : cfg_instr_outcome :=
  match instrs with
  | [] => CfgIDone s
  | CAssign x e :: rest =>
      match eval (st_store s) e with
      | Done v => cfg_exec_instrs rest
          (mkState (update (st_store s) x v Owned)
                   (st_defers s) (st_trace s)
                   (st_cleanup s) (st_pending s))
      | Panic r => CfgIPanic r s
      end
  | CPrint e :: rest =>
      match eval (st_store s) e with
      | Done (VInt n) => cfg_exec_instrs rest
          (mkState (st_store s) (st_defers s)
                   (st_trace s ++ [n]) (st_cleanup s)
                   (st_pending s))
      | Done _ => CfgIPanic PTypeError s
      | Panic r => CfgIPanic r s
      end
  | CPanic :: _ => CfgIPanic PExplicit s
  end.

Definition cfg_tr (i : cfg_instr) : stmt :=
  match i with
  | CAssign x e => SAssign x e
  | CPrint e => SPrint e
  | CPanic => SPanic
  end.

(* Block bodies agree with Core exec of the translated
   statements, given enough Core fuel (one per statement
   plus one for the empty tail).  The SOutOfFuel branch
   is unreachable under the fuel hypothesis; it is mapped
   to a type-error panic only to state the equation. *)
Lemma cfg_instrs_core : forall instrs s f,
  (length instrs < f)%nat ->
  (match cfg_exec_instrs instrs s with
   | CfgIDone s' => SDone s'
   | CfgIPanic r s' => SPanicOut r s'
   end) =
  (match exec f s (map cfg_tr instrs) with
   | SDone s' => SDone s'
   | SPanicOut r s' => SPanicOut r s'
   | SOutOfFuel s' => SPanicOut PTypeError s'
   end).
Proof.
  induction instrs as [|i rest IH]; intros s f Hlen.
  - destruct f; [simpl in Hlen; lia | reflexivity].
  - destruct f as [|f]; [simpl in Hlen; lia|].
    assert (Hrest : (length rest < f)%nat)
      by (simpl in Hlen; lia).
    destruct i; simpl.
    + destruct (eval (st_store s) e) as [v|r].
      * apply IH. exact Hrest.
      * reflexivity.
    + destruct (eval (st_store s) e) as [v|r].
      * destruct v; try reflexivity. apply IH. exact Hrest.
      * reflexivity.
    + reflexivity.
Qed.

Lemma cfg_instrs_done_core : forall instrs s s' f,
  cfg_exec_instrs instrs s = CfgIDone s' ->
  (length instrs < f)%nat ->
  exec f s (map cfg_tr instrs) = SDone s'.
Proof.
  intros instrs s s' f H Hlen.
  pose proof (cfg_instrs_core instrs s f Hlen) as Hc.
  rewrite H in Hc. destruct (exec f s (map cfg_tr instrs))
    as [s1|r s1|s1] eqn:E; congruence.
Qed.

Lemma cfg_core_not_out_of_fuel : forall instrs s f s',
  (length instrs < f)%nat ->
  exec f s (map cfg_tr instrs) <> SOutOfFuel s'.
Proof.
  induction instrs as [|i rest IH]; intros s f s' Hlen H.
  - destruct f as [|f]; [simpl in Hlen; lia|].
    simpl in H. discriminate H.
  - destruct f as [|f]; [simpl in Hlen; lia|].
    assert (Hrest : (length rest < f)%nat)
      by (simpl in Hlen; lia).
    destruct i; simpl in H.
    + destruct (eval (st_store s) e) as [v|r].
      * eapply IH; [exact Hrest | exact H].
      * discriminate H.
    + destruct (eval (st_store s) e) as [v|r].
      * destruct v; try discriminate H.
        eapply IH; [exact Hrest | exact H].
      * discriminate H.
    + discriminate H.
Qed.

Lemma cfg_instrs_panic_core : forall instrs s r s' f,
  cfg_exec_instrs instrs s = CfgIPanic r s' ->
  (length instrs < f)%nat ->
  exec f s (map cfg_tr instrs) = SPanicOut r s'.
Proof.
  intros instrs s r s' f H Hlen.
  pose proof (cfg_instrs_core instrs s f Hlen) as Hc.
  rewrite H in Hc. destruct (exec f s (map cfg_tr instrs))
    as [s1|r1 s1|s1] eqn:E.
  - discriminate Hc.
  - congruence.
  - exfalso. eapply cfg_core_not_out_of_fuel;
      [exact Hlen | exact E].
Qed.

Lemma core_done_cfg_instrs : forall instrs s s' f,
  exec f s (map cfg_tr instrs) = SDone s' ->
  (length instrs < f)%nat ->
  cfg_exec_instrs instrs s = CfgIDone s'.
Proof.
  intros instrs s s' f H Hlen.
  pose proof (cfg_instrs_core instrs s f Hlen) as Hc.
  rewrite H in Hc.
  destruct (cfg_exec_instrs instrs s) as [s1|r s1] eqn:E;
    congruence.
Qed.

Lemma core_panic_cfg_instrs : forall instrs s r s' f,
  exec f s (map cfg_tr instrs) = SPanicOut r s' ->
  (length instrs < f)%nat ->
  cfg_exec_instrs instrs s = CfgIPanic r s'.
Proof.
  intros instrs s r s' f H Hlen.
  pose proof (cfg_instrs_core instrs s f Hlen) as Hc.
  rewrite H in Hc.
  destruct (cfg_exec_instrs instrs s) as [s1|r1 s1] eqn:E;
    congruence.
Qed.


(* Fuelled CFG execution.  Fuel counts block entries;
   block bodies are straight-line and need no fuel.
   A missing label is a type-error panic (excluded for
   well-formed programs below). *)
Fixpoint exec_cfg (fuel : nat) (prog : cfg_prog) (l : nat)
  (s : state) : s_outcome :=
  match fuel with
  | O => SOutOfFuel s
  | S f =>
    match cfg_lookup prog l with
    | None => SPanicOut PTypeError s
    | Some (instrs, term) =>
      match cfg_exec_instrs instrs s with
      | CfgIPanic r s' => SPanicOut r s'
      | CfgIDone s' =>
        match term with
        | TReturn => SDone s'
        | TJump l' => exec_cfg f prog l' s'
        | TBranch c lt lf =>
            match eval (st_store s') c with
            | Done (VBool true) => exec_cfg f prog lt s'
            | Done (VBool false) => exec_cfg f prog lf s'
            | Done _ => SPanicOut PTypeError s'
            | Panic r => SPanicOut r s'
            end
        end
      end
    end
  end.

Theorem exec_cfg_deterministic : forall fuel prog l s o1 o2,
  exec_cfg fuel prog l s = o1 ->
  exec_cfg fuel prog l s = o2 -> o1 = o2.
Proof. intros fuel prog l s o1 o2 H1 H2.
  rewrite <- H1, H2. reflexivity. Qed.

(* One-step relation over configurations, for the usual
   determinism/progress statements.  A branch resolves to
   a jump configuration; the jump then loads the block. *)
Inductive cfg_config : Type :=
  | CfgRun (instrs : list cfg_instr) (term : cfg_term)
           (s : state)
  | CfgDone (s : state)
  | CfgPanic (r : panic_reason) (s : state).

Inductive cfg_step (prog : cfg_prog)
  : cfg_config -> cfg_config -> Prop :=
  | StepAssign : forall x e rest term s v,
      eval (st_store s) e = Done v ->
      cfg_step prog (CfgRun (CAssign x e :: rest) term s)
        (CfgRun rest term
          (mkState (update (st_store s) x v Owned)
                   (st_defers s) (st_trace s)
                   (st_cleanup s) (st_pending s)))
  | StepAssignPanic : forall x e rest term s r,
      eval (st_store s) e = Panic r ->
      cfg_step prog (CfgRun (CAssign x e :: rest) term s)
        (CfgPanic r s)
  | StepPrint : forall e rest term s n,
      eval (st_store s) e = Done (VInt n) ->
      cfg_step prog (CfgRun (CPrint e :: rest) term s)
        (CfgRun rest term
          (mkState (st_store s) (st_defers s)
                   (st_trace s ++ [n]) (st_cleanup s)
                   (st_pending s)))
  | StepPrintTypeBool : forall e rest term s b,
      eval (st_store s) e = Done (VBool b) ->
      cfg_step prog (CfgRun (CPrint e :: rest) term s)
        (CfgPanic PTypeError s)
  | StepPrintTypeOk : forall e rest term s n,
      eval (st_store s) e = Done (VOk n) ->
      cfg_step prog (CfgRun (CPrint e :: rest) term s)
        (CfgPanic PTypeError s)
  | StepPrintTypeErr : forall e rest term s n,
      eval (st_store s) e = Done (VErr n) ->
      cfg_step prog (CfgRun (CPrint e :: rest) term s)
        (CfgPanic PTypeError s)
  | StepPrintPanic : forall e rest term s r,
      eval (st_store s) e = Panic r ->
      cfg_step prog (CfgRun (CPrint e :: rest) term s)
        (CfgPanic r s)
  | StepPanicInstr : forall rest term s,
      cfg_step prog (CfgRun (CPanic :: rest) term s)
        (CfgPanic PExplicit s)
  | StepReturn : forall s,
      cfg_step prog (CfgRun [] TReturn s) (CfgDone s)
  | StepJump : forall l instrs term s,
      cfg_lookup prog l = Some (instrs, term) ->
      cfg_step prog (CfgRun [] (TJump l) s)
        (CfgRun instrs term s)
  | StepJumpMissing : forall l s,
      cfg_lookup prog l = None ->
      cfg_step prog (CfgRun [] (TJump l) s)
        (CfgPanic PTypeError s)
  | StepBranchTrue : forall c lt lf s,
      eval (st_store s) c = Done (VBool true) ->
      cfg_step prog (CfgRun [] (TBranch c lt lf) s)
        (CfgRun [] (TJump lt) s)
  | StepBranchFalse : forall c lt lf s,
      eval (st_store s) c = Done (VBool false) ->
      cfg_step prog (CfgRun [] (TBranch c lt lf) s)
        (CfgRun [] (TJump lf) s)
  | StepBranchTypeInt : forall c lt lf s n,
      eval (st_store s) c = Done (VInt n) ->
      cfg_step prog (CfgRun [] (TBranch c lt lf) s)
        (CfgPanic PTypeError s)
  | StepBranchTypeOk : forall c lt lf s n,
      eval (st_store s) c = Done (VOk n) ->
      cfg_step prog (CfgRun [] (TBranch c lt lf) s)
        (CfgPanic PTypeError s)
  | StepBranchTypeErr : forall c lt lf s n,
      eval (st_store s) c = Done (VErr n) ->
      cfg_step prog (CfgRun [] (TBranch c lt lf) s)
        (CfgPanic PTypeError s)
  | StepBranchPanic : forall c lt lf s r,
      eval (st_store s) c = Panic r ->
      cfg_step prog (CfgRun [] (TBranch c lt lf) s)
        (CfgPanic r s).

Theorem cfg_step_deterministic : forall prog c c1 c2,
  cfg_step prog c c1 -> cfg_step prog c c2 -> c1 = c2.
Proof.
  intros prog c c1 c2 H1 H2.
  inversion H1; subst; inversion H2; subst;
    simpl in *; congruence.
Qed.

Theorem cfg_step_progress : forall prog instrs term s,
  exists c', cfg_step prog (CfgRun instrs term s) c'.
Proof.
  intros prog instrs term s.
  destruct instrs as [|i rest].
  - destruct term as [l|c lt lf|].
    + destruct (cfg_lookup prog l) as [[instrs' term']|]
        eqn:E.
      * exists (CfgRun instrs' term' s).
        apply StepJump. exact E.
      * exists (CfgPanic PTypeError s).
        apply StepJumpMissing. exact E.
    + destruct (eval (st_store s) c) as [v|r] eqn:E.
      * destruct v as [n|b|n|n].
        -- exists (CfgPanic PTypeError s).
           eapply StepBranchTypeInt; exact E.
        -- destruct b.
           ++ exists (CfgRun [] (TJump lt) s).
              apply StepBranchTrue. exact E.
           ++ exists (CfgRun [] (TJump lf) s).
              apply StepBranchFalse. exact E.
        -- exists (CfgPanic PTypeError s).
           eapply StepBranchTypeOk; exact E.
        -- exists (CfgPanic PTypeError s).
           eapply StepBranchTypeErr; exact E.
      * exists (CfgPanic r s).
        apply StepBranchPanic. exact E.
    + exists (CfgDone s). apply StepReturn.
  - destruct i as [x e|e|].
    + destruct (eval (st_store s) e) as [v|r] eqn:E.
      * eexists. eapply StepAssign. exact E.
      * exists (CfgPanic r s).
        eapply StepAssignPanic. exact E.
    + destruct (eval (st_store s) e) as [v|r] eqn:E.
      * destruct v as [n|b|n|n].
        -- eexists. eapply StepPrint. exact E.
        -- exists (CfgPanic PTypeError s).
           eapply StepPrintTypeBool; exact E.
        -- exists (CfgPanic PTypeError s).
           eapply StepPrintTypeOk; exact E.
        -- exists (CfgPanic PTypeError s).
           eapply StepPrintTypeErr; exact E.
      * exists (CfgPanic r s).
        eapply StepPrintPanic. exact E.
    + exists (CfgPanic PExplicit s). apply StepPanicInstr.
Qed.

Theorem cfg_done_no_step : forall prog s c,
  ~ cfg_step prog (CfgDone s) c.
Proof. intros prog s c H. inversion H. Qed.

Theorem cfg_panic_no_step : forall prog r s c,
  ~ cfg_step prog (CfgPanic r s) c.
Proof. intros prog r s c H. inversion H. Qed.

(* Well-formed CFG: unique labels, every jump/branch
   target present. *)
Definition cfg_labels (prog : cfg_prog) : list nat :=
  map fst prog.

Definition cfg_targets (term : cfg_term) : list nat :=
  match term with
  | TJump l => [l]
  | TBranch _ lt lf => [lt; lf]%nat
  | TReturn => []
  end.

Definition cfg_wf (prog : cfg_prog) : Prop :=
  NoDup (cfg_labels prog) /\
  (forall l instrs term,
     In (l, (instrs, term)) prog ->
     forall t, In t (cfg_targets term) ->
     exists b, cfg_lookup prog t = Some b).

Lemma cfg_lookup_in : forall prog l b,
  cfg_lookup prog l = Some b -> In (l, b) prog.
Proof.
  induction prog as [|[y b0] rest IH]; intros l b H;
    simpl in H; [discriminate|].
  destruct (Nat.eq_dec l y) as [->|Hne].
  - injection H as H. subst b. left. reflexivity.
  - right. apply IH. exact H.
Qed.

Lemma cfg_lookup_unique : forall prog l b1 b2,
  NoDup (cfg_labels prog) ->
  In (l, b1) prog -> In (l, b2) prog -> b1 = b2.
Proof.
  induction prog as [|[y b0] rest IH]; intros l b1 b2
    Hnd H1 H2; simpl in *; [contradiction|].
  inversion Hnd as [|? ? Hnotin Hnd']; subst.
  destruct H1 as [H1|H1]; destruct H2 as [H2|H2].
  - congruence.
  - injection H1 as Hb1 Hl. subst l b1.
    exfalso. apply Hnotin.
    change y with (fst (y, b2)). apply in_map. exact H2.
  - injection H2 as Hb2 Hl. subst l b2.
    exfalso. apply Hnotin.
    change y with (fst (y, b1)). apply in_map. exact H1.
  - eapply IH; eauto.
Qed.

Theorem cfg_wf_targets_exist : forall prog l instrs term,
  cfg_wf prog ->
  cfg_lookup prog l = Some (instrs, term) ->
  forall t, In t (cfg_targets term) ->
  exists b, cfg_lookup prog t = Some b.
Proof.
  intros prog l instrs term [Hnd Htargets] Hlook t Ht.
  apply (Htargets l instrs term); [|exact Ht].
  apply cfg_lookup_in. exact Hlook.
Qed.

(* If-then-else compilation shape: entry branch, then/else
   blocks jumping to a join/return block.  Correctness is
   against Core exec of SIf over the translated bodies,
   at the stated fuels (4 block entries; Core fuel one
   plus the longer body plus the tail). *)
Definition cfg_if_prog (c : expr) (t f : list cfg_instr)
  : cfg_prog :=
  [(0%nat, ([], TBranch c 1%nat 2%nat));
   (1%nat, (t, TJump 3%nat));
   (2%nat, (f, TJump 3%nat));
   (3%nat, ([], TReturn))].

Theorem cfg_if_prog_wf : forall c t f,
  cfg_wf (cfg_if_prog c t f).
Proof.
  intros c t f. unfold cfg_wf, cfg_if_prog. split.
  - repeat constructor; simpl; intuition congruence.
  - intros l instrs term Hin t0 Ht.
    simpl in Hin.
    destruct Hin as [H|[H|[H|[H|[]]]]];
      injection H as Hterm Hinstrs Hl; subst;
      simpl in Ht;
      intuition (subst; eexists; reflexivity).
Qed.

Theorem cfg_if_correct : forall c t f s,
  exec_cfg 4 (cfg_if_prog c t f) 0%nat s =
  exec (S (S (Nat.max (length t) (length f)))) s
       [SIf c (map cfg_tr t) (map cfg_tr f)].
Proof.
  intros c t f s.
  assert (Ht : (length t <
    S (Nat.max (length t) (length f)))%nat).
  { pose proof (Nat.le_max_l (length t) (length f)). lia. }
  assert (Hf : (length f <
    S (Nat.max (length t) (length f)))%nat).
  { pose proof (Nat.le_max_r (length t) (length f)). lia. }
  change (exec_cfg 4 (cfg_if_prog c t f) 0%nat s) with
    (match eval (st_store s) c with
     | Done (VBool true) =>
         match cfg_exec_instrs t s with
         | CfgIDone s' => SDone s'
         | CfgIPanic r s' => SPanicOut r s'
         end
     | Done (VBool false) =>
         match cfg_exec_instrs f s with
         | CfgIDone s' => SDone s'
         | CfgIPanic r s' => SPanicOut r s'
         end
     | Done _ => SPanicOut PTypeError s
     | Panic r => SPanicOut r s
     end).
  change (exec (S (S (Nat.max (length t) (length f)))) s
            [SIf c (map cfg_tr t) (map cfg_tr f)]) with
    (match eval (st_store s) c with
     | Done (VBool true) =>
         match exec (S (Nat.max (length t) (length f))) s
                 (map cfg_tr t) with
         | SDone s' => SDone s'
         | SPanicOut r s' => SPanicOut r s'
         | SOutOfFuel s' => SOutOfFuel s'
         end
     | Done (VBool false) =>
         match exec (S (Nat.max (length t) (length f))) s
                 (map cfg_tr f) with
         | SDone s' => SDone s'
         | SPanicOut r s' => SPanicOut r s'
         | SOutOfFuel s' => SOutOfFuel s'
         end
     | Done _ => SPanicOut PTypeError s
     | Panic r => SPanicOut r s
     end).
  destruct (eval (st_store s) c) as [v|r] eqn:E.
  - destruct v as [n|b|n|n]; try reflexivity.
    destruct b.
    + destruct (exec (S (Nat.max (length t) (length f))) s
                  (map cfg_tr t)) as [s1|r1 s1|s1] eqn:E1.
      * rewrite (core_done_cfg_instrs _ _ _ _ E1 Ht).
        reflexivity.
      * rewrite (core_panic_cfg_instrs _ _ _ _ _ E1 Ht).
        reflexivity.
      * exfalso. eapply cfg_core_not_out_of_fuel;
          [exact Ht | exact E1].
    + destruct (exec (S (Nat.max (length t) (length f))) s
                  (map cfg_tr f)) as [s1|r1 s1|s1] eqn:E1.
      * rewrite (core_done_cfg_instrs _ _ _ _ E1 Hf).
        reflexivity.
      * rewrite (core_panic_cfg_instrs _ _ _ _ _ E1 Hf).
        reflexivity.
      * exfalso. eapply cfg_core_not_out_of_fuel;
          [exact Hf | exact E1].
  - reflexivity.
Qed.

(* While compilation shape: head branch to body/exit,
   body jumps back to the head. *)
Definition cfg_while_prog (c : expr) (body : list cfg_instr)
  : cfg_prog :=
  [(0%nat, ([], TBranch c 1%nat 2%nat));
   (1%nat, (body, TJump 0%nat));
   (2%nat, ([], TReturn))].

Theorem cfg_while_prog_wf : forall c body,
  cfg_wf (cfg_while_prog c body).
Proof.
  intros c body. unfold cfg_wf, cfg_while_prog. split.
  - repeat constructor; simpl; intuition congruence.
  - intros l instrs term Hin t0 Ht.
    simpl in Hin.
    destruct Hin as [H|[H|[H|[]]]];
      injection H as Hterm Hinstrs Hl; subst;
      simpl in Ht;
      intuition (subst; eexists; reflexivity).
Qed.

Theorem cfg_while_unroll_true : forall c body s f,
  eval (st_store s) c = Done (VBool true) ->
  exec_cfg (S (S f)) (cfg_while_prog c body) 0%nat s =
  match cfg_exec_instrs body s with
  | CfgIDone s' =>
      exec_cfg f (cfg_while_prog c body) 0%nat s'
  | CfgIPanic r s' => SPanicOut r s'
  end.
Proof.
  intros c body s f H. unfold cfg_while_prog. simpl.
  rewrite H. destruct (cfg_exec_instrs body s);
    reflexivity.
Qed.

Theorem cfg_while_unroll_false : forall c body s f,
  eval (st_store s) c = Done (VBool false) ->
  exec_cfg (S (S f)) (cfg_while_prog c body) 0%nat s =
  SDone s.
Proof.
  intros c body s f H. unfold cfg_while_prog. simpl.
  rewrite H. reflexivity.
Qed.

Theorem cfg_while_unroll_panic : forall c body s f r,
  eval (st_store s) c = Panic r ->
  exec_cfg (S f) (cfg_while_prog c body) 0%nat s =
  SPanicOut r s.
Proof.
  intros c body s f r H. unfold cfg_while_prog. simpl.
  rewrite H. reflexivity.
Qed.

(* Core exec fuel monotonicity: a finished (done/panic)
   execution is unchanged by extra fuel.  Needed to
   compose while iterations at a common fuel. *)
Lemma exec_fuel_mono : forall f s prog o,
  exec f s prog = o ->
  (forall s', o <> SOutOfFuel s') ->
  forall f', (f <= f')%nat -> exec f' s prog = o.
Proof.
  induction f as [|f IH]; intros s prog o H Ho f' Hle.
  - simpl in H. exfalso. apply (Ho s). symmetry. exact H.
  - destruct f' as [|f']; [lia|].
    assert (Hle' : (f <= f')%nat) by lia.
    destruct prog as [|st rest]; [simpl in *; exact H|].
    destruct st; simpl in *.
    + destruct (eval (st_store s) e) as [v|r];
        [apply (IH _ _ _ H Ho f' Hle') | exact H].
    + destruct (eval (st_store s) e) as [v|r];
        [apply (IH _ _ _ H Ho f' Hle') | exact H].
    + destruct (eval (st_store s) e) as [v|r].
      * destruct v; try exact H.
        apply (IH _ _ _ H Ho f' Hle').
      * exact H.
    + destruct (eval (st_store s) c) as [v|r].
      * destruct v as [n|b|n|n]; try exact H.
        destruct b.
        -- destruct (exec f s t) as [s1|r1 s1|s1] eqn:E1.
           ++ rewrite (IH _ _ _ E1);
                [| intros s'' Hc; discriminate Hc
                 | exact Hle'].
              exact (IH _ _ _ H Ho f' Hle').
           ++ rewrite (IH _ _ _ E1);
                [| intros s'' Hc; discriminate Hc
                 | exact Hle'].
              exact H.
           ++ exfalso. apply (Ho s1). symmetry. exact H.
        -- destruct (exec f s f0) as [s1|r1 s1|s1] eqn:E1.
           ++ rewrite (IH _ _ _ E1);
                [| intros s'' Hc; discriminate Hc
                 | exact Hle'].
              exact (IH _ _ _ H Ho f' Hle').
           ++ rewrite (IH _ _ _ E1);
                [| intros s'' Hc; discriminate Hc
                 | exact Hle'].
              exact H.
           ++ exfalso. apply (Ho s1). symmetry. exact H.
      * exact H.
    + destruct (eval (st_store s) c) as [v|r].
      * destruct v as [n|b|n|n]; try exact H.
        destruct b.
        -- destruct (exec f s body) as [s1|r1 s1|s1] eqn:E1.
           ++ rewrite (IH _ _ _ E1);
                [| intros s'' Hc; discriminate Hc
                 | exact Hle'].
              exact (IH _ _ _ H Ho f' Hle').
           ++ rewrite (IH _ _ _ E1);
                [| intros s'' Hc; discriminate Hc
                 | exact Hle'].
              exact H.
           ++ exfalso. apply (Ho s1). symmetry. exact H.
        -- apply (IH _ _ _ H Ho f' Hle').
      * exact H.
    + apply (IH _ _ _ H Ho f' Hle').
    + destruct (exec f (mkState (st_store s) []
                          (st_trace s) (st_cleanup s) [])
                  body) as [s1|r1 s1|s1] eqn:E1.
      * destruct (st_pending s1) as [|x xs] eqn:Ep.
        -- rewrite (IH _ _ _ E1);
             [| intros s'' Hc; discriminate Hc
              | exact Hle'].
           rewrite Ep. exact (IH _ _ _ H Ho f' Hle').
        -- rewrite (IH _ _ _ E1);
             [| intros s'' Hc; discriminate Hc
              | exact Hle'].
           rewrite Ep. exact H.
      * rewrite (IH _ _ _ E1);
          [| intros s'' Hc; discriminate Hc | exact Hle'].
        exact H.
      * exfalso. apply (Ho s1). symmetry. exact H.
    + destruct (eval (st_store s) e) as [v|r];
        [apply (IH _ _ _ H Ho f' Hle') | exact H].
    + apply (IH _ _ _ H Ho f' Hle').
    + destruct (lookup (st_store s) x) as [[v stt]|].
      * destruct stt; try exact H.
        apply (IH _ _ _ H Ho f' Hle').
      * exact H.
    + destruct (lookup (st_store s) x) as [[v stt]|].
      * destruct stt; try exact H.
        apply (IH _ _ _ H Ho f' Hle').
      * exact H.
    + destruct (lookup (st_store s) x) as [[v stt]|].
      * destruct stt; try exact H.
        apply (IH _ _ _ H Ho f' Hle').
      * exact H.
    + destruct (lookup (st_store s) x) as [[v stt]|].
      * destruct (readable stt).
        -- apply (IH _ _ _ H Ho f' Hle').
        -- exact H.
      * exact H.
    + exact H.
Qed.

(* While correctness, terminating direction: if the CFG
   loop finishes (done or panic) at some block-entry
   fuel, Core SWhile over the translated body finishes
   the same way at some statement fuel.  The converse
   (Core done => CFG done) is not proved here. *)
Theorem cfg_while_correct_done : forall n c body s s',
  exec_cfg n (cfg_while_prog c body) 0%nat s = SDone s' ->
  exists F, exec F s [SWhile c (map cfg_tr body)] = SDone s'.
Proof.
  intro n. induction n as [n IH] using lt_wf_ind.
  intros c body s s' H. destruct n as [|[|n]].
  - simpl in H. discriminate H.
  - unfold cfg_while_prog in H. simpl in H.
    destruct (eval (st_store s) c) as [v|r];
      [destruct v as [n0|b|n0|n0]; try discriminate H;
       destruct b; discriminate H | discriminate H].
  - destruct (eval (st_store s) c) as [v|r] eqn:E.
    + destruct v as [n0|b|n0|n0].
      * assert (Hbad : exec_cfg (S (S n))
                  (cfg_while_prog c body) 0%nat s =
                  SPanicOut PTypeError s).
        { unfold cfg_while_prog. simpl. rewrite E.
          reflexivity. }
        rewrite Hbad in H. discriminate H.
      * destruct b.
        -- rewrite (cfg_while_unroll_true _ _ _ _ E) in H.
           destruct (cfg_exec_instrs body s) as [s1|r1 s1]
             eqn:Ebody; [|discriminate H].
           destruct (IH n ltac:(lia) _ _ _ _ H) as [F HF].
           exists (S (Nat.max F (S (length body)))).
           change (exec (S (Nat.max F (S (length body)))) s
                     [SWhile c (map cfg_tr body)]) with
             (match eval (st_store s) c with
              | Done (VBool true) =>
                  match exec (Nat.max F (S (length body))) s
                          (map cfg_tr body) with
                  | SDone s2 =>
                      exec (Nat.max F (S (length body))) s2
                        [SWhile c (map cfg_tr body)]
                  | SPanicOut r s2 => SPanicOut r s2
                  | SOutOfFuel s2 => SOutOfFuel s2
                  end
              | Done (VBool false) =>
                  exec (Nat.max F (S (length body))) s []
              | Done _ => SPanicOut PTypeError s
              | Panic r => SPanicOut r s
              end).
           rewrite E.
           rewrite (cfg_instrs_done_core _ _ _ _ Ebody).
           ++ eapply exec_fuel_mono; [exact HF | | ].
              ** intros s'' Hc. discriminate Hc.
              ** pose proof (Nat.le_max_l F
                               (S (length body))). lia.
           ++ pose proof (Nat.le_max_r F
                            (S (length body))). lia.
        -- rewrite (cfg_while_unroll_false _ _ _ _ E) in H.
           injection H as H. subst s'.
           exists 2%nat. simpl. rewrite E. reflexivity.
      * assert (Hbad : exec_cfg (S (S n))
                  (cfg_while_prog c body) 0%nat s =
                  SPanicOut PTypeError s).
        { unfold cfg_while_prog. simpl. rewrite E.
          reflexivity. }
        rewrite Hbad in H. discriminate H.
      * assert (Hbad : exec_cfg (S (S n))
                  (cfg_while_prog c body) 0%nat s =
                  SPanicOut PTypeError s).
        { unfold cfg_while_prog. simpl. rewrite E.
          reflexivity. }
        rewrite Hbad in H. discriminate H.
    + rewrite (cfg_while_unroll_panic _ _ _ _ _ E) in H.
      discriminate H.
Qed.

Theorem cfg_while_correct_panic : forall n c body s r s',
  exec_cfg n (cfg_while_prog c body) 0%nat s =
    SPanicOut r s' ->
  exists F, exec F s [SWhile c (map cfg_tr body)] =
              SPanicOut r s'.
Proof.
  intro n. induction n as [n IH] using lt_wf_ind.
  intros c body s r s' H. destruct n as [|[|n]].
  - simpl in H. discriminate H.
  - unfold cfg_while_prog in H. simpl in H.
    destruct (eval (st_store s) c) as [v|r0] eqn:E.
    + destruct v as [n0|b|n0|n0].
      * exists 1%nat. simpl. rewrite E. exact H.
      * destruct b; discriminate H.
      * exists 1%nat. simpl. rewrite E. exact H.
      * exists 1%nat. simpl. rewrite E. exact H.
    + injection H as Hs Hr. subst r s'.
      exists 1%nat. simpl. rewrite E. reflexivity.
  - destruct (eval (st_store s) c) as [v|r0] eqn:E.
    + destruct v as [n0|b|n0|n0].
      * exists 1%nat. simpl. rewrite E.
        unfold cfg_while_prog in H. simpl in H.
        rewrite E in H. exact H.
      * destruct b.
        -- rewrite (cfg_while_unroll_true _ _ _ _ E) in H.
           destruct (cfg_exec_instrs body s) as [s1|r1 s1]
             eqn:Ebody.
           ++ destruct (IH n ltac:(lia) _ _ _ _ _ H) as [F HF].
              exists (S (Nat.max F (S (length body)))).
              change (exec (S (Nat.max F (S (length body))))
                        s [SWhile c (map cfg_tr body)]) with
                (match eval (st_store s) c with
                 | Done (VBool true) =>
                     match exec (Nat.max F (S (length body)))
                             s (map cfg_tr body) with
                     | SDone s2 =>
                         exec (Nat.max F (S (length body))) s2
                           [SWhile c (map cfg_tr body)]
                     | SPanicOut r2 s2 => SPanicOut r2 s2
                     | SOutOfFuel s2 => SOutOfFuel s2
                     end
                 | Done (VBool false) =>
                     exec (Nat.max F (S (length body))) s []
                 | Done _ => SPanicOut PTypeError s
                 | Panic r2 => SPanicOut r2 s
                 end).
              rewrite E.
              rewrite (cfg_instrs_done_core _ _ _ _ Ebody).
              ** eapply exec_fuel_mono; [exact HF | | ].
                 --- intros s'' Hc. discriminate Hc.
                 --- pose proof (Nat.le_max_l F
                                   (S (length body))). lia.
              ** pose proof (Nat.le_max_r F
                               (S (length body))). lia.
           ++ injection H as Hs Hr. subst r s'.
              exists (S (S (length body))).
              change (exec (S (S (length body))) s
                        [SWhile c (map cfg_tr body)]) with
                (match eval (st_store s) c with
                 | Done (VBool true) =>
                     match exec (S (length body)) s
                             (map cfg_tr body) with
                     | SDone s2 =>
                         exec (S (length body)) s2
                           [SWhile c (map cfg_tr body)]
                     | SPanicOut r2 s2 => SPanicOut r2 s2
                     | SOutOfFuel s2 => SOutOfFuel s2
                     end
                 | Done (VBool false) =>
                     exec (S (length body)) s []
                 | Done _ => SPanicOut PTypeError s
                 | Panic r2 => SPanicOut r2 s
                 end).
              rewrite E.
              rewrite (cfg_instrs_panic_core _ _ _ _ _
                         Ebody) by lia.
              reflexivity.
        -- rewrite (cfg_while_unroll_false _ _ _ _ E) in H.
           discriminate H.
      * exists 1%nat. simpl. rewrite E.
        unfold cfg_while_prog in H. simpl in H.
        rewrite E in H. exact H.
      * exists 1%nat. simpl. rewrite E.
        unfold cfg_while_prog in H. simpl in H.
        rewrite E in H. exact H.
    + rewrite (cfg_while_unroll_panic _ _ _ _ _ E) in H.
      injection H as Hs Hr. subst r s'.
      exists 1%nat. simpl. rewrite E. reflexivity.
Qed.

(* Executed CFG example: sum 1..=10 through the while
   shape, and an if shape taking the else branch. *)
Example cfg_while_sum55 :
  match exec_cfg 100
          (cfg_while_prog (ELt (EVar 0%nat) (ELit 11))
             [CAssign 1%nat (EAdd (EVar 1%nat) (EVar 0%nat));
              CAssign 0%nat (EAdd (EVar 0%nat) (ELit 1))])
          0%nat
          (mkState [(0%nat, VInt 1, Owned);
                    (1%nat, VInt 0, Owned)] [] [] [] [])
  with
  | SDone s => lookup (st_store s) 1%nat =
                 Some (VInt 55, Owned)
  | _ => False
  end.
Proof. vm_compute. reflexivity. Qed.

Example cfg_if_else :
  match exec_cfg 4
          (cfg_if_prog (ELt (ELit 3) (ELit 2))
             [CPrint (ELit 1)] [CPrint (ELit 2)])
          0%nat init_state
  with
  | SDone s => st_trace s = [2]
  | _ => False
  end.
Proof. vm_compute. reflexivity. Qed.

(* ===================================================== *)
(* 3. Multi-argument functions, return, recursion        *)
(* ===================================================== *)

(* Extends Soundness's single-argument fexpr calls: named
   functions take a list of arguments, have statement
   bodies with explicit return, if/while, and locals.
   Values are int/bool only in this layer; strings,
   vectors and closures stay in the fexpr layer (next
   section).  No typing judgment yet for this layer:
   arity and unknown-function failures are dynamic
   type-error panics, proved below. *)
Inductive gval : Type :=
  | GVInt (n : Z)
  | GVBool (b : bool).

Inductive gexpr : Type :=
  | GLit (n : Z)
  | GBool (b : bool)
  | GVar (x : nat)
  | GAdd (a b : gexpr) | GSub (a b : gexpr)
  | GMul (a b : gexpr) | GDiv (a b : gexpr)
  | GRem (a b : gexpr)
  | GLt (a b : gexpr) | GEq (a b : gexpr)
  | GIf (c t f : gexpr)
  | GLet (x : nat) (e body : gexpr)
  | GCall (name : nat) (args : list gexpr).

Inductive gstmt : Type :=
  | GLetS (x : nat) (e : gexpr)
  | GAssignS (x : nat) (e : gexpr)
  | GIfS (c : gexpr) (t f : list gstmt)
  | GWhileS (c : gexpr) (body : list gstmt)
  | GReturn (e : gexpr)
  | GPanicS.

Definition genv : Type := list (nat * gval).
(* name -> (parameters, body) *)
Definition gdefs : Type :=
  list (nat * (list nat * list gstmt)).

Inductive goutcome : Type :=
  | GDone (v : gval)
  | GPanic (r : panic_reason)
  | GOutOfFuel.

Inductive gargs_outcome : Type :=
  | GArgsDone (vs : list gval)
  | GArgsPanic (r : panic_reason)
  | GArgsOutOfFuel.

Inductive gstmt_outcome : Type :=
  | GContinue (env : genv)
  | GReturned (v : gval)
  | GSPanic (r : panic_reason)
  | GSOutOfFuel.

Definition g_lift_int (o : outcome) : goutcome :=
  match o with
  | Done (VInt n) => GDone (GVInt n)
  | Panic r => GPanic r
  | Done _ => GPanic PTypeError
  end.

(* Fuel bounds total evaluation steps across expressions,
   argument lists, statements, loops and calls, so
   recursion and while both consume it.  Arguments are
   evaluated left to right; a panic in an argument stops
   evaluation of the remaining arguments.  A call binds
   parameters in a fresh environment (top-level functions
   capture nothing); falling off the end of a body
   without return is a type-error panic. *)
Fixpoint eval_g (fuel : nat) (defs : gdefs) (env : genv)
  (e : gexpr) : goutcome :=
  match fuel with
  | O => GOutOfFuel
  | S f =>
    match e with
    | GLit n => if in_i32b n then GDone (GVInt n)
                else GPanic POverflow
    | GBool b => GDone (GVBool b)
    | GVar x => match flookup env x with
                | Some v => GDone v
                | None => GPanic PTypeError
                end
    | GAdd a b => g_bin f defs env a b checked_add
    | GSub a b => g_bin f defs env a b checked_sub
    | GMul a b => g_bin f defs env a b checked_mul
    | GDiv a b => g_bin f defs env a b checked_div
    | GRem a b => g_bin f defs env a b checked_rem
    | GLt a b =>
        match eval_g f defs env a, eval_g f defs env b with
        | GDone (GVInt x), GDone (GVInt y) =>
            GDone (GVBool (x <? y))
        | GPanic r, _ => GPanic r
        | _, GPanic r => GPanic r
        | GOutOfFuel, _ => GOutOfFuel
        | _, GOutOfFuel => GOutOfFuel
        | _, _ => GPanic PTypeError
        end
    | GEq a b =>
        match eval_g f defs env a, eval_g f defs env b with
        | GDone (GVInt x), GDone (GVInt y) =>
            GDone (GVBool (x =? y))
        | GPanic r, _ => GPanic r
        | _, GPanic r => GPanic r
        | GOutOfFuel, _ => GOutOfFuel
        | _, GOutOfFuel => GOutOfFuel
        | _, _ => GPanic PTypeError
        end
    | GIf c t f0 =>
        match eval_g f defs env c with
        | GDone (GVBool true) => eval_g f defs env t
        | GDone (GVBool false) => eval_g f defs env f0
        | GDone _ => GPanic PTypeError
        | GPanic r => GPanic r
        | GOutOfFuel => GOutOfFuel
        end
    | GLet x e0 body =>
        match eval_g f defs env e0 with
        | GDone v => eval_g f defs ((x, v) :: env) body
        | GPanic r => GPanic r
        | GOutOfFuel => GOutOfFuel
        end
    | GCall name args =>
        match eval_g_args f defs env args with
        | GArgsDone vs =>
            match flookup defs name with
            | Some (params, body) =>
                if Nat.eq_dec (length params) (length vs)
                then match exec_g f defs
                             (combine params vs) body with
                     | GReturned v => GDone v
                     | GContinue _ => GPanic PTypeError
                     | GSPanic r => GPanic r
                     | GSOutOfFuel => GOutOfFuel
                     end
                else GPanic PTypeError
            | None => GPanic PTypeError
            end
        | GArgsPanic r => GPanic r
        | GArgsOutOfFuel => GOutOfFuel
        end
    end
  end
with g_bin (fuel : nat) (defs : gdefs) (env : genv)
  (a b : gexpr) (op : Z -> Z -> outcome) : goutcome :=
  match fuel with
  | O => GOutOfFuel
  | S f =>
    match eval_g f defs env a, eval_g f defs env b with
    | GDone (GVInt x), GDone (GVInt y) => g_lift_int (op x y)
    | GPanic r, _ => GPanic r
    | _, GPanic r => GPanic r
    | GOutOfFuel, _ => GOutOfFuel
    | _, GOutOfFuel => GOutOfFuel
    | _, _ => GPanic PTypeError
    end
  end
with eval_g_args (fuel : nat) (defs : gdefs) (env : genv)
  (args : list gexpr) : gargs_outcome :=
  match fuel with
  | O => GArgsOutOfFuel
  | S f =>
    match args with
    | [] => GArgsDone []
    | e :: rest =>
        match eval_g f defs env e with
        | GDone v =>
            match eval_g_args f defs env rest with
            | GArgsDone vs => GArgsDone (v :: vs)
            | GArgsPanic r => GArgsPanic r
            | GArgsOutOfFuel => GArgsOutOfFuel
            end
        | GPanic r => GArgsPanic r
        | GOutOfFuel => GArgsOutOfFuel
        end
    end
  end
with exec_g (fuel : nat) (defs : gdefs) (env : genv)
  (prog : list gstmt) : gstmt_outcome :=
  match fuel with
  | O => GSOutOfFuel
  | S f =>
    match prog with
    | [] => GContinue env
    | GLetS x e :: rest =>
        match eval_g f defs env e with
        | GDone v => exec_g f defs ((x, v) :: env) rest
        | GPanic r => GSPanic r
        | GOutOfFuel => GSOutOfFuel
        end
    | GAssignS x e :: rest =>
        match eval_g f defs env e with
        | GDone v => exec_g f defs ((x, v) :: env) rest
        | GPanic r => GSPanic r
        | GOutOfFuel => GSOutOfFuel
        end
    | GIfS c t f0 :: rest =>
        match eval_g f defs env c with
        | GDone (GVBool true) =>
            match exec_g f defs env t with
            | GContinue env' => exec_g f defs env' rest
            | other => other
            end
        | GDone (GVBool false) =>
            match exec_g f defs env f0 with
            | GContinue env' => exec_g f defs env' rest
            | other => other
            end
        | GDone _ => GSPanic PTypeError
        | GPanic r => GSPanic r
        | GOutOfFuel => GSOutOfFuel
        end
    | GWhileS c body :: rest =>
        match eval_g f defs env c with
        | GDone (GVBool true) =>
            match exec_g f defs env body with
            | GContinue env' =>
                exec_g f defs env' (GWhileS c body :: rest)
            | other => other
            end
        | GDone (GVBool false) => exec_g f defs env rest
        | GDone _ => GSPanic PTypeError
        | GPanic r => GSPanic r
        | GOutOfFuel => GSOutOfFuel
        end
    | GReturn e :: _ =>
        match eval_g f defs env e with
        | GDone v => GReturned v
        | GPanic r => GSPanic r
        | GOutOfFuel => GSOutOfFuel
        end
    | GPanicS :: _ => GSPanic PExplicit
    end
  end.

Theorem eval_g_deterministic : forall fuel defs env e o1 o2,
  eval_g fuel defs env e = o1 ->
  eval_g fuel defs env e = o2 -> o1 = o2.
Proof. intros fuel defs env e o1 o2 H1 H2.
  rewrite <- H1, H2. reflexivity. Qed.

Theorem exec_g_deterministic : forall fuel defs env p o1 o2,
  exec_g fuel defs env p = o1 ->
  exec_g fuel defs env p = o2 -> o1 = o2.
Proof. intros fuel defs env p o1 o2 H1 H2.
  rewrite <- H1, H2. reflexivity. Qed.

Theorem g_call_unknown : forall f defs env name args vs,
  eval_g_args f defs env args = GArgsDone vs ->
  flookup defs name = None ->
  eval_g (S f) defs env (GCall name args) =
    GPanic PTypeError.
Proof.
  intros f defs env name args vs Hargs Hlook.
  simpl. rewrite Hargs, Hlook. reflexivity.
Qed.

Theorem g_call_arity_mismatch :
  forall f defs env name args vs params body,
  eval_g_args f defs env args = GArgsDone vs ->
  flookup defs name = Some (params, body) ->
  length params <> length vs ->
  eval_g (S f) defs env (GCall name args) =
    GPanic PTypeError.
Proof.
  intros f defs env name args vs params body
    Hargs Hlook Harity.
  simpl. rewrite Hargs, Hlook.
  destruct (Nat.eq_dec (length params) (length vs));
    congruence.
Qed.

Theorem g_call_return :
  forall f defs env name args vs params body v,
  eval_g_args f defs env args = GArgsDone vs ->
  flookup defs name = Some (params, body) ->
  length params = length vs ->
  exec_g f defs (combine params vs) body = GReturned v ->
  eval_g (S f) defs env (GCall name args) = GDone v.
Proof.
  intros f defs env name args vs params body v
    Hargs Hlook Harity Hbody.
  simpl. rewrite Hargs, Hlook.
  destruct (Nat.eq_dec (length params) (length vs));
    [|congruence].
  rewrite Hbody. reflexivity.
Qed.

Theorem g_call_missing_return :
  forall f defs env name args vs params body env',
  eval_g_args f defs env args = GArgsDone vs ->
  flookup defs name = Some (params, body) ->
  length params = length vs ->
  exec_g f defs (combine params vs) body = GContinue env' ->
  eval_g (S f) defs env (GCall name args) =
    GPanic PTypeError.
Proof.
  intros f defs env name args vs params body env'
    Hargs Hlook Harity Hbody.
  simpl. rewrite Hargs, Hlook.
  destruct (Nat.eq_dec (length params) (length vs));
    [|congruence].
  rewrite Hbody. reflexivity.
Qed.

Theorem g_call_arg_panic :
  forall f defs env name args r,
  eval_g_args f defs env args = GArgsPanic r ->
  eval_g (S f) defs env (GCall name args) = GPanic r.
Proof.
  intros f defs env name args r Hargs.
  simpl. rewrite Hargs. reflexivity.
Qed.

(* Return exits immediately: statements after it in the
   same list are not executed, whatever they are. *)
Theorem g_return_early : forall f defs env e rest,
  exec_g (S f) defs env (GReturn e :: rest) =
  match eval_g f defs env e with
  | GDone v => GReturned v
  | GPanic r => GSPanic r
  | GOutOfFuel => GSOutOfFuel
  end.
Proof. intros f defs env e rest. reflexivity. Qed.

(* Left-to-right argument evaluation: a panic in the
   first argument is the result, regardless of the rest. *)
Theorem g_args_first_panic : forall f defs env e args r,
  eval_g f defs env e = GPanic r ->
  eval_g_args (S f) defs env (e :: args) = GArgsPanic r.
Proof.
  intros f defs env e args r H. simpl. rewrite H.
  reflexivity.
Qed.

Theorem g_args_cons_done : forall f defs env e args v vs,
  eval_g f defs env e = GDone v ->
  eval_g_args f defs env args = GArgsDone vs ->
  eval_g_args (S f) defs env (e :: args) =
    GArgsDone (v :: vs).
Proof.
  intros f defs env e args v vs H1 H2.
  simpl. rewrite H1, H2. reflexivity.
Qed.

(* Param binding: first parameter, and any parameter
   of a duplicate-free parameter list. *)
Lemma g_bind_head : forall (x : nat) (params : list nat)
  (v : gval) (vs : list gval),
  flookup (combine (x :: params) (v :: vs)) x = Some v.
Proof.
  intros x params v vs. simpl.
  destruct (Nat.eq_dec x x); congruence.
Qed.

Lemma g_in_combine_fst : forall (params : list nat)
  (vs : list gval) (x : nat) (v : gval),
  In (x, v) (combine params vs) -> In x params.
Proof.
  induction params as [|y params IH];
    intros vs x v Hin; destruct vs as [|w vs];
    simpl in *; try contradiction.
  destruct Hin as [Hin|Hin].
  - injection Hin as Hv Hx. subst x. left. reflexivity.
  - right. eapply IH. exact Hin.
Qed.

Lemma g_bind_lookup : forall (params : list nat)
  (vs : list gval) (x : nat) (v : gval),
  NoDup params -> length params = length vs ->
  In (x, v) (combine params vs) ->
  flookup (combine params vs) x = Some v.
Proof.
  induction params as [|y params IH];
    intros vs x v Hnd Hlen Hin;
    destruct vs as [|w vs]; simpl in *;
    try contradiction; try congruence.
  inversion Hnd as [|? ? Hnotin Hnd']; subst.
  destruct Hin as [Hin|Hin].
  - injection Hin as Hv Hx. subst x v.
    destruct (Nat.eq_dec y y); congruence.
  - destruct (Nat.eq_dec x y) as [->|Hne].
    + exfalso. apply Hnotin.
      eapply g_in_combine_fst. exact Hin.
    + apply (IH vs x v Hnd'); [congruence | exact Hin].
Qed.

(* Executed examples: two-argument recursion (gcd),
   mutual recursion (even/odd), a while loop with locals
   and return (sum_to), and negative controls. *)
Definition g_gcd_defs : gdefs :=
  [(0%nat, ([0%nat; 1%nat],
    [GIfS (GEq (GVar 1%nat) (GLit 0))
       [GReturn (GVar 0%nat)]
       [GReturn (GCall 0%nat
                   [GVar 1%nat;
                    GRem (GVar 0%nat) (GVar 1%nat)])]]))].

Example g_gcd_21 :
  eval_g 200 g_gcd_defs []
    (GCall 0%nat [GLit 1071; GLit 462]) =
  GDone (GVInt 21).
Proof. vm_compute. reflexivity. Qed.

Example g_gcd_arity_panics :
  eval_g 50 g_gcd_defs [] (GCall 0%nat [GLit 1]) =
  GPanic PTypeError.
Proof. vm_compute. reflexivity. Qed.

Example g_call_unknown_panics :
  eval_g 50 g_gcd_defs [] (GCall 9%nat [GLit 1]) =
  GPanic PTypeError.
Proof. vm_compute. reflexivity. Qed.

Definition g_even_odd_defs : gdefs :=
  [(0%nat, ([0%nat],
    [GIfS (GEq (GVar 0%nat) (GLit 0))
       [GReturn (GBool true)]
       [GReturn (GCall 1%nat
                   [GSub (GVar 0%nat) (GLit 1)])]]));
   (1%nat, ([0%nat],
    [GIfS (GEq (GVar 0%nat) (GLit 0))
       [GReturn (GBool false)]
       [GReturn (GCall 0%nat
                   [GSub (GVar 0%nat) (GLit 1)])]]))].

Example g_even_odd :
  eval_g 200 g_even_odd_defs []
    (GCall 0%nat [GLit 10]) = GDone (GVBool true) /\
  eval_g 200 g_even_odd_defs []
    (GCall 1%nat [GLit 7]) = GDone (GVBool true) /\
  eval_g 200 g_even_odd_defs []
    (GCall 0%nat [GLit 7]) = GDone (GVBool false).
Proof. repeat split; vm_compute; reflexivity. Qed.

Definition g_sum_defs : gdefs :=
  [(0%nat, ([0%nat],
    [GLetS 1%nat (GLit 0);
     GLetS 2%nat (GLit 0);
     GWhileS (GLt (GVar 1%nat) (GVar 0%nat))
       [GAssignS 1%nat (GAdd (GVar 1%nat) (GLit 1));
        GAssignS 2%nat (GAdd (GVar 2%nat) (GVar 1%nat))];
     GReturn (GVar 2%nat)]))].

Example g_sum_to_55 :
  eval_g 500 g_sum_defs [] (GCall 0%nat [GLit 10]) =
  GDone (GVInt 55).
Proof. vm_compute. reflexivity. Qed.

Example g_missing_return_panics :
  eval_g 50 [(0%nat, ([], [GLetS 0%nat (GLit 1)]))] []
    (GCall 0%nat []) = GPanic PTypeError.
Proof. vm_compute. reflexivity. Qed.

Example g_return_skips_panic :
  eval_g 50 [(0%nat, ([], [GReturn (GLit 3); GPanicS]))] []
    (GCall 0%nat []) = GDone (GVInt 3).
Proof. vm_compute. reflexivity. Qed.

Example g_arg_panic_propagates :
  eval_g 50 g_gcd_defs []
    (GCall 0%nat [GDiv (GLit 1) (GLit 0); GLit 2]) =
  GPanic PDivByZero.
Proof. vm_compute. reflexivity. Qed.

(* ===================================================== *)
(* 4. Strings, vectors, closures (fexpr layer)           *)
(* ===================================================== *)

(* Checked byte index into a string (byte list), reusing
   Core checked_index so out-of-range is the same
   PIndexOutOfBounds trap as vector indexing. *)
Definition f2_str_index (bs : list nat) (i : Z) : outcome :=
  checked_index (map Z.of_nat bs) i.

Theorem f2_str_index_oob : forall bs i,
  ~ (0 <= i < Z.of_nat (length bs)) ->
  f2_str_index bs i = Panic PIndexOutOfBounds.
Proof.
  intros bs i H. unfold f2_str_index.
  apply checked_index_out_of_range.
  rewrite map_length. exact H.
Qed.

Theorem f2_str_index_in_range : forall bs i,
  0 <= i < Z.of_nat (length bs) ->
  exists b, f2_str_index bs i = Done (VInt (Z.of_nat b)) /\
            nth_error bs (Z.to_nat i) = Some b.
Proof.
  intros bs i H. unfold f2_str_index.
  rewrite checked_index_in_range.
  - destruct (nth_error bs (Z.to_nat i)) as [b|] eqn:E.
    + exists b. split; [|reflexivity].
      f_equal. f_equal. change 0 with (Z.of_nat 0%nat).
      rewrite map_nth. f_equal.
      eapply nth_error_nth. exact E.
    + exfalso. rewrite nth_error_None in E.
      destruct H as [Hlo Hlt].
      assert (Hle : Z.of_nat (length bs) <= i).
      { apply (proj2 (Z2Nat.inj_le (Z.of_nat (length bs)) i
                        (Nat2Z.is_nonneg (length bs)) Hlo)).
        rewrite Nat2Z.id. exact E. }
      lia.
  - rewrite map_length. exact H.
Qed.

Definition f2_str_slice (bs : list nat) (start len : nat)
  : list nat :=
  firstn len (skipn start bs).

Theorem f2_str_slice_all : forall bs,
  f2_str_slice bs 0%nat (length bs) = bs.
Proof.
  intro bs. unfold f2_str_slice. simpl.
  apply firstn_all2. lia.
Qed.

Theorem f2_str_slice_length_le : forall bs start len,
  (length (f2_str_slice bs start len) <= len)%nat.
Proof.
  intros bs start len. unfold f2_str_slice.
  rewrite firstn_length. lia.
Qed.

Theorem f2_str_slice_concat : forall a b,
  f2_str_slice (a ++ b) 0%nat (length a) = a.
Proof.
  intros a b. unfold f2_str_slice. simpl.
  rewrite firstn_app. rewrite Nat.sub_diag. simpl.
  rewrite app_nil_r. apply firstn_all.
Qed.

(* Concat algebra through the fexpr evaluator. *)
Theorem f2_eval_concat_len : forall f defs env a b,
  eval_f (S (S (S f))) defs env
    (FLen (FConcat (FStrLit a) (FStrLit b))) =
  FDone (FVInt (Z.of_nat (length a + length b))).
Proof.
  intros f defs env a b. simpl. rewrite ?app_length.
  reflexivity.
Qed.

Theorem f2_eval_concat_assoc : forall f defs env a b c,
  eval_f (S (S (S f))) defs env
    (FConcat (FConcat (FStrLit a) (FStrLit b)) (FStrLit c)) =
  eval_f (S (S (S f))) defs env
    (FConcat (FStrLit a) (FConcat (FStrLit b) (FStrLit c))).
Proof.
  intros f defs env a b c. simpl. rewrite ?app_assoc.
  reflexivity.
Qed.

Theorem f2_eval_str_eq_concat : forall f defs env a b,
  eval_f (S (S (S f))) defs env
    (FStrEq (FConcat (FStrLit a) (FStrLit b))
            (FStrLit (a ++ b))) =
  FDone (FVBool true).
Proof.
  intros f defs env a b. simpl.
  destruct (list_eq_dec Nat.eq_dec (a ++ b) (a ++ b));
    congruence.
Qed.

(* Vector push then index at the old length is the pushed
   element; index out of range panics (Soundness example
   generalized). *)
Lemma f2_checked_index_app_last : forall xs n,
  checked_index (xs ++ [n]) (Z.of_nat (length xs)) =
  Done (VInt n).
Proof.
  intros xs n. unfold checked_index.
  rewrite ?app_length. simpl (length [n]).
  assert (H1 : (0 <=? Z.of_nat (length xs)) = true).
  { apply Z.leb_le. apply Nat2Z.is_nonneg. }
  assert (H2 : (Z.of_nat (length xs) <?
                Z.of_nat (length xs + 1)) = true).
  { apply Z.ltb_lt. rewrite Nat2Z.inj_add. simpl. lia. }
  rewrite H1, H2. simpl.
  rewrite Nat2Z.id. rewrite app_nth2 by lia.
  rewrite Nat.sub_diag. reflexivity.
Qed.

Theorem f2_eval_vec_push_index_last :
  forall f defs env xs n, in_i32 n ->
  Z.of_nat (length xs) < 2147483648 ->
  eval_f (S (S (S f))) defs env
    (FVecIndex (FVecPush (FVecLit xs) (FLit n))
               (FLit (Z.of_nat (length xs)))) =
  FDone (FVInt n).
Proof.
  intros f defs env xs n Hn Hsmall. simpl.
  rewrite (f2_in_i32b_of_in_i32 n Hn).
  assert (Hlen : in_i32b (Z.of_nat (length xs)) = true).
  { apply f2_in_i32b_of_in_i32. unfold in_i32, i32_min,
      i32_max.
    split; [pose proof (Nat2Z.is_nonneg (length xs)); lia
           | lia]. }
  rewrite Hlen. unfold lift_int.
  rewrite f2_checked_index_app_last. reflexivity.
Qed.

Theorem f2_eval_vec_index_oob :
  forall f defs env xs i,
  in_i32 i -> ~ (0 <= i < Z.of_nat (length xs)) ->
  eval_f (S (S f)) defs env
    (FVecIndex (FVecLit xs) (FLit i)) =
  FPanic PIndexOutOfBounds.
Proof.
  intros f defs env xs i Hi Hoob. simpl.
  rewrite (f2_in_i32b_of_in_i32 i Hi).
  unfold lift_int.
  rewrite checked_index_out_of_range by exact Hoob.
  reflexivity.
Qed.

Definition f2_vec_map_add (k : Z) (xs : list Z) : list Z :=
  map (fun x => x + k) xs.

Theorem f2_vec_map_add_length : forall k xs,
  length (f2_vec_map_add k xs) = length xs.
Proof. intros k xs. unfold f2_vec_map_add.
  apply map_length. Qed.

Lemma f2_nth_error_map : forall (g : Z -> Z) xs i,
  nth_error (map g xs) i =
  match nth_error xs i with
  | Some x => Some (g x)
  | None => None
  end.
Proof.
  intros g xs i. revert xs.
  induction i as [|i IH]; intros [|x xs]; simpl;
    try reflexivity. apply IH.
Qed.

Theorem f2_vec_map_add_index : forall k xs i x,
  nth_error xs i = Some x ->
  nth_error (f2_vec_map_add k xs) i = Some (x + k).
Proof.
  intros k xs i x H. unfold f2_vec_map_add.
  rewrite f2_nth_error_map, H. reflexivity.
Qed.

(* Checked vector sum: overflow anywhere is POverflow,
   never a wrapped total. *)
Fixpoint f2_vec_sum (xs : list Z) : outcome :=
  match xs with
  | [] => Done (VInt 0)
  | x :: rest =>
      match f2_vec_sum rest with
      | Done (VInt s) => checked_add x s
      | other => other
      end
  end.

Theorem f2_vec_sum_nil : f2_vec_sum [] = Done (VInt 0).
Proof. reflexivity. Qed.

Theorem f2_vec_sum_single : forall x, in_i32 x ->
  f2_vec_sum [x] = Done (VInt x).
Proof.
  intros x Hx. simpl. apply f2_checked_add_0_r.
  exact Hx.
Qed.

Theorem f2_vec_sum_overflow :
  f2_vec_sum [2147483647; 1] = Panic POverflow.
Proof. reflexivity. Qed.

Theorem f2_vec_sum_cons_done : forall x xs s,
  f2_vec_sum xs = Done (VInt s) -> in_i32 (x + s) ->
  f2_vec_sum (x :: xs) = Done (VInt (x + s)).
Proof.
  intros x xs s Hsum Hrange. simpl. rewrite Hsum.
  unfold checked_add, checked_bin.
  rewrite (f2_in_i32b_of_in_i32 _ Hrange). reflexivity.
Qed.

Theorem f2_vec_rev_length : forall xs : list Z,
  length (rev xs) = length xs.
Proof. intro xs. apply rev_length. Qed.

(* Closure composition and currying over fexpr.  The
   composition theorem is for literal lambdas (closed
   components); free-variable capture through composition
   is the labelled remainder. *)
Definition f2_compose (f g : fexpr) : fexpr :=
  FLam 0%nat (FApp f (FApp g (FVar 0%nat))).

Lemma f2_eval_f_app_lam : forall f defs env x body e,
  eval_f (S (S f)) defs env (FApp (FLam x body) e) =
  match eval_f (S f) defs env e with
  | FDone v => eval_f (S f) defs ((x, v) :: env) body
  | FPanic r => FPanic r
  | FOutOfFuel => FOutOfFuel
  end.
Proof. intros f defs env x body e. reflexivity. Qed.

Theorem f2_compose_eval :
  forall f defs env xf bf xg bg e v0 v w,
  eval_f (S (S (S f))) defs env e = FDone v0 ->
  eval_f (S f) defs ((xg, v0) :: (0%nat, v0) :: env) bg =
    FDone v ->
  eval_f (S (S f)) defs ((xf, v) :: (0%nat, v0) :: env) bf =
    FDone w ->
  eval_f (S (S (S (S f)))) defs env
    (FApp (f2_compose (FLam xf bf) (FLam xg bg)) e) =
  FDone w.
Proof.
  intros f defs env xf bf xg bg e v0 v w He Hbg Hbf.
  assert (Hinner :
    eval_f (S (S f)) defs ((0%nat, v0) :: env)
      (FApp (FLam xg bg) (FVar 0%nat)) = FDone v).
  { rewrite f2_eval_f_app_lam.
    change (eval_f (S f) defs ((0%nat, v0) :: env)
              (FVar 0%nat)) with (FDone v0).
    cbv beta iota. rewrite Hbg. reflexivity. }
  unfold f2_compose.
  rewrite f2_eval_f_app_lam. rewrite He.
  rewrite f2_eval_f_app_lam. rewrite Hinner.
  exact Hbf.
Qed.

Example f2_compose_example :
  eval_f 50 [] []
    (FApp (f2_compose (FLam 0%nat (FAdd (FVar 0%nat) (FLit 1)))
                      (FLam 0%nat (FMul (FVar 0%nat) (FLit 2))))
          (FLit 20)) =
  FDone (FVInt 41).
Proof. vm_compute. reflexivity. Qed.

Definition f2_curry_add : fexpr :=
  FLam 0%nat (FLam 1%nat (FAdd (FVar 0%nat) (FVar 1%nat))).

Example f2_curry_partial :
  eval_f 20 [] [] (FApp f2_curry_add (FLit 40)) =
  FDone (FVClos 1%nat (FAdd (FVar 0%nat) (FVar 1%nat))
                [(0%nat, FVInt 40)]).
Proof. vm_compute. reflexivity. Qed.

Example f2_curry_full :
  eval_f 50 [] []
    (FApp (FApp f2_curry_add (FLit 40)) (FLit 2)) =
  FDone (FVInt 42).
Proof. vm_compute. reflexivity. Qed.

Example f2_str_index_slice_example :
  f2_str_index [104; 105]%nat 1 = Done (VInt 105) /\
  f2_str_index [104; 105]%nat 2 = Panic PIndexOutOfBounds /\
  f2_str_slice [104; 105; 33]%nat 1%nat 2%nat =
    [105; 33]%nat.
Proof. repeat split; reflexivity. Qed.

(* ===================================================== *)
(* 5. Proved parser for a canonical IR-text fragment     *)
(* ===================================================== *)

(* Documented fragment.  Text is a byte list (list nat,
   byte values as nat).  One instruction per line:
     line   := opcode fields "\n"        (byte 10)
     opcode := nat                       (unary, below)
     fields := Z*   (count fixed by opcode, see f2_arity)
     nat    := "1"* "0"                  (bytes 49, 48)
     Z      := ("+" | "-") nat           (bytes 43, 45;
                                          "-0" is rejected)
   Field encodings: a nat field is its value as Z; an
   rval is two fields (tag 0 = register, tag 1 = literal,
   then register number / literal value); an arith_op is
   0/1/2 (add/sub/mul); a panic_reason is 0..7 in
   constructor order.  Opcodes 0..18 are the non-mutant
   rinstr constructors in RealIR order; mutant forms
   (swallowed panic / wrapping arithmetic) have opcodes
   19..23 in the printer but no arity, so the parser
   rejects them.  The parser additionally rejects any
   program whose literals are outside i32 (f2_wf_instr).

   This is a canonical fragment, not LLVM text: it
   replaces the trusted Python translator only for text
   in this fragment.  Translating real frontend LLVM-ish
   output into this fragment, and LLVM semantics itself,
   remain trusted/differential.  The unary encoding is
   deliberately simple to prove; it is not a compact
   interchange format (large literals are infeasible),
   which is labelled in the evidence file. *)

Definition f2_print_nat (n : nat) : list nat :=
  repeat 49%nat n ++ [48%nat].

Fixpoint f2_parse_nat (bs : list nat)
  : option (nat * list nat) :=
  match bs with
  | [] => None
  | b :: rest =>
      if Nat.eq_dec b 49%nat then
        match f2_parse_nat rest with
        | Some (n, rest') => Some (S n, rest')
        | None => None
        end
      else if Nat.eq_dec b 48%nat then Some (0%nat, rest)
      else None
  end.

Lemma f2_parse_nat_print : forall n rest,
  f2_parse_nat (f2_print_nat n ++ rest) = Some (n, rest).
Proof.
  induction n as [|n IH]; intro rest.
  - reflexivity.
  - change (f2_parse_nat (f2_print_nat (S n) ++ rest)) with
      (match f2_parse_nat (f2_print_nat n ++ rest) with
       | Some (m, rest') => Some (S m, rest')
       | None => None
       end).
    rewrite IH. reflexivity.
Qed.

Lemma f2_parse_nat_sound : forall bs n rest,
  f2_parse_nat bs = Some (n, rest) ->
  bs = f2_print_nat n ++ rest.
Proof.
  induction bs as [|b bs IH]; intros n rest H;
    simpl in H; [discriminate|].
  destruct (Nat.eq_dec b 49%nat) as [->|H49].
  - destruct (f2_parse_nat bs) as [[n0 rest0]|] eqn:E;
      [|discriminate].
    injection H as Hrest Hn. subst n rest.
    assert (Hbs : bs = f2_print_nat n0 ++ rest0)
      by (apply IH; reflexivity).
    rewrite Hbs. unfold f2_print_nat. simpl.
    rewrite <- app_assoc. reflexivity.
  - destruct (Nat.eq_dec b 48%nat) as [->|H48];
      [|discriminate].
    injection H as Hrest Hn. subst n rest. reflexivity.
Qed.

Definition f2_print_z (z : Z) : list nat :=
  if 0 <=? z then 43%nat :: f2_print_nat (Z.to_nat z)
  else 45%nat :: f2_print_nat (Z.to_nat (- z)).

Definition f2_parse_z (bs : list nat)
  : option (Z * list nat) :=
  match bs with
  | [] => None
  | b :: rest =>
      if Nat.eq_dec b 43%nat then
        match f2_parse_nat rest with
        | Some (n, rest') => Some (Z.of_nat n, rest')
        | None => None
        end
      else if Nat.eq_dec b 45%nat then
        match f2_parse_nat rest with
        | Some (S n, rest') =>
            Some (- Z.of_nat (S n), rest')
        | _ => None
        end
      else None
  end.

Lemma f2_parse_z_print : forall z rest,
  f2_parse_z (f2_print_z z ++ rest) = Some (z, rest).
Proof.
  intros z rest. unfold f2_print_z.
  destruct (Z_le_gt_dec 0 z) as [Hz|Hz].
  - assert (H : (0 <=? z) = true)
      by (apply Z.leb_le; exact Hz).
    rewrite H. simpl. rewrite f2_parse_nat_print.
    rewrite Z2Nat.id by exact Hz. reflexivity.
  - assert (H : (0 <=? z) = false)
      by (apply Z.leb_gt; lia).
    rewrite H. simpl.
    destruct (Z.to_nat (- z)) as [|n] eqn:En.
    + exfalso.
      assert (Hzz : - z = 0).
      { rewrite <- (Z2Nat.id (- z)) by lia.
        rewrite En. reflexivity. }
      lia.
    +
    rewrite f2_parse_nat_print.
    assert (Hz' : z = - Z.of_nat (S n)).
    { rewrite <- En. rewrite Z2Nat.id by lia. lia. }
    rewrite Hz'. reflexivity.
Qed.

Lemma f2_parse_z_sound : forall bs z rest,
  f2_parse_z bs = Some (z, rest) ->
  bs = f2_print_z z ++ rest.
Proof.
  intros bs z rest H. unfold f2_parse_z in H.
  destruct bs as [|b bs]; [discriminate|].
  destruct (Nat.eq_dec b 43%nat) as [->|H43].
  - destruct (f2_parse_nat bs) as [[n rest0]|] eqn:E;
      [|discriminate].
    injection H as Hrest Hz. subst z rest.
    rewrite (f2_parse_nat_sound _ _ _ E).
    unfold f2_print_z.
    assert (Hle : (0 <=? Z.of_nat n) = true).
    { apply Z.leb_le. apply Nat2Z.is_nonneg. }
    rewrite Hle. rewrite Nat2Z.id. reflexivity.
  - destruct (Nat.eq_dec b 45%nat) as [->|H45];
      [|discriminate].
    destruct (f2_parse_nat bs) as [[[|n] rest0]|] eqn:E;
      try discriminate.
    injection H as Hrest Hz. subst z rest.
    rewrite (f2_parse_nat_sound _ _ _ E).
    unfold f2_print_z.
    assert (Hlt : (0 <=? - Z.of_nat (S n)) = false).
    { apply Z.leb_gt. simpl.
      pose proof (Nat2Z.is_nonneg n). lia. }
    change (Z.neg (Pos.of_succ_nat n))
      with (- Z.of_nat (S n)).
    rewrite Hlt.
    assert (Hmag : Z.to_nat (- - Z.of_nat (S n)) = S n).
    { rewrite Z.opp_involutive. apply Nat2Z.id. }
    rewrite Hmag. reflexivity.
Qed.

Fixpoint f2_print_zs (zs : list Z) : list nat :=
  match zs with
  | [] => []
  | z :: rest => f2_print_z z ++ f2_print_zs rest
  end.

Fixpoint f2_parse_zs (count : nat) (bs : list nat)
  : option (list Z * list nat) :=
  match count with
  | O => Some ([], bs)
  | S k =>
      match f2_parse_z bs with
      | Some (z, rest) =>
          match f2_parse_zs k rest with
          | Some (zs, rest') => Some (z :: zs, rest')
          | None => None
          end
      | None => None
      end
  end.

Lemma f2_parse_zs_print : forall zs rest,
  f2_parse_zs (length zs) (f2_print_zs zs ++ rest) =
  Some (zs, rest).
Proof.
  induction zs as [|z zs IH]; intro rest; simpl.
  - reflexivity.
  - rewrite <- app_assoc. rewrite f2_parse_z_print.
    rewrite IH. reflexivity.
Qed.

(* Field decoders. *)
Definition f2_dec_nat (z : Z) : option nat :=
  if 0 <=? z then Some (Z.to_nat z) else None.

Lemma f2_dec_nat_of_nat : forall n,
  f2_dec_nat (Z.of_nat n) = Some n.
Proof.
  intro n. unfold f2_dec_nat.
  assert (H : (0 <=? Z.of_nat n) = true).
  { apply Z.leb_le. apply Nat2Z.is_nonneg. }
  rewrite H. rewrite Nat2Z.id. reflexivity.
Qed.

Definition f2_rval_tag (a : rval) : Z :=
  match a with RReg _ => 0 | RLit _ => 1 end.

Definition f2_rval_val (a : rval) : Z :=
  match a with RReg r => Z.of_nat r | RLit n => n end.

Definition f2_dec_rval (tag val : Z) : option rval :=
  if Z.eq_dec tag 0 then
    match f2_dec_nat val with
    | Some r => Some (RReg r)
    | None => None
    end
  else if Z.eq_dec tag 1 then Some (RLit val)
  else None.

Definition f2_op_code (op : arith_op) : Z :=
  match op with OAdd => 0 | OSub => 1 | OMul => 2 end.

Definition f2_dec_op (code : Z) : option arith_op :=
  if Z.eq_dec code 0 then Some OAdd
  else if Z.eq_dec code 1 then Some OSub
  else if Z.eq_dec code 2 then Some OMul
  else None.

Definition f2_reason_code (r : panic_reason) : Z :=
  match r with
  | POverflow => 0 | PDivByZero => 1 | PDivOverflow => 2
  | PIndexOutOfBounds => 3 | PUseAfterMove => 4
  | PMustUseUnchecked => 5 | PExplicit => 6
  | PTypeError => 7
  end.

Definition f2_dec_reason (code : Z) : option panic_reason :=
  if Z.eq_dec code 0 then Some POverflow
  else if Z.eq_dec code 1 then Some PDivByZero
  else if Z.eq_dec code 2 then Some PDivOverflow
  else if Z.eq_dec code 3 then Some PIndexOutOfBounds
  else if Z.eq_dec code 4 then Some PUseAfterMove
  else if Z.eq_dec code 5 then Some PMustUseUnchecked
  else if Z.eq_dec code 6 then Some PExplicit
  else if Z.eq_dec code 7 then Some PTypeError
  else None.

(* Opcode / field / arity tables for the 19 non-mutant
   constructors (opcodes 0..18); mutants get opcodes
   19..23 and no arity, so the parser rejects them. *)
Definition f2_opcode_of (i : rinstr) : nat :=
  match i with
  | IStore slot a => 0%nat
  | ILoad r slot => 1%nat
  | IOverflow op pr a b => 2%nat
  | IExtractVal r pr => 3%nat
  | IExtractFlag f pr => 4%nat
  | IBranchPanic f reason => 5%nat
  | IIcmpEqLit f a n => 6%nat
  | IAnd f a b => 7%nat
  | ISdiv r a b => 8%nat
  | ISrem r a b => 9%nat
  | ISext r a => 10%nat
  | IIcmpUgeLit f a n => 11%nat
  | IArrayZero slot len => 12%nat
  | IArrayStoreLit gep slot idx n => 13%nat
  | IArrayLoad gep r slot a => 14%nat
  | ISextPrint v a => 15%nat
  | IPrintLit n => 16%nat
  | IPanicCall reason => 17%nat
  | IRet => 18%nat
  | IBranchPanicSwallowed f => 19%nat
  | IAddWrap r a b => 20%nat
  | ISubWrap r a b => 21%nat
  | IMulWrap r a b => 22%nat
  | IPanicSwallowed => 23%nat
  end.

Definition f2_fields_of (i : rinstr) : list Z :=
  match i with
  | IStore slot a => [Z.of_nat slot; f2_rval_tag a; f2_rval_val a]
  | ILoad r slot => [Z.of_nat r; Z.of_nat slot]
  | IOverflow op pr a b => [f2_op_code op; Z.of_nat pr; f2_rval_tag a; f2_rval_val a; f2_rval_tag b; f2_rval_val b]
  | IExtractVal r pr => [Z.of_nat r; Z.of_nat pr]
  | IExtractFlag f pr => [Z.of_nat f; Z.of_nat pr]
  | IBranchPanic f reason => [Z.of_nat f; f2_reason_code reason]
  | IIcmpEqLit f a n => [Z.of_nat f; f2_rval_tag a; f2_rval_val a; n]
  | IAnd f a b => [Z.of_nat f; Z.of_nat a; Z.of_nat b]
  | ISdiv r a b => [Z.of_nat r; f2_rval_tag a; f2_rval_val a; f2_rval_tag b; f2_rval_val b]
  | ISrem r a b => [Z.of_nat r; f2_rval_tag a; f2_rval_val a; f2_rval_tag b; f2_rval_val b]
  | ISext r a => [Z.of_nat r; f2_rval_tag a; f2_rval_val a]
  | IIcmpUgeLit f a n => [Z.of_nat f; f2_rval_tag a; f2_rval_val a; n]
  | IArrayZero slot len => [Z.of_nat slot; Z.of_nat len]
  | IArrayStoreLit gep slot idx n => [Z.of_nat gep; Z.of_nat slot; Z.of_nat idx; n]
  | IArrayLoad gep r slot a => [Z.of_nat gep; Z.of_nat r; Z.of_nat slot; f2_rval_tag a; f2_rval_val a]
  | ISextPrint v a => [Z.of_nat v; f2_rval_tag a; f2_rval_val a]
  | IPrintLit n => [n]
  | IPanicCall reason => [f2_reason_code reason]
  | IRet => []
  | IBranchPanicSwallowed f => []
  | IAddWrap r a b => []
  | ISubWrap r a b => []
  | IMulWrap r a b => []
  | IPanicSwallowed => []
  end.

Definition f2_arity (op : nat) : option nat :=
  match op with
  | 0%nat => Some 3%nat
  | 1%nat => Some 2%nat
  | 2%nat => Some 6%nat
  | 3%nat => Some 2%nat
  | 4%nat => Some 2%nat
  | 5%nat => Some 2%nat
  | 6%nat => Some 4%nat
  | 7%nat => Some 3%nat
  | 8%nat => Some 5%nat
  | 9%nat => Some 5%nat
  | 10%nat => Some 3%nat
  | 11%nat => Some 4%nat
  | 12%nat => Some 2%nat
  | 13%nat => Some 4%nat
  | 14%nat => Some 5%nat
  | 15%nat => Some 3%nat
  | 16%nat => Some 1%nat
  | 17%nat => Some 1%nat
  | 18%nat => Some 0%nat
  | _ => None
  end.

Definition f2_decode (op : nat) (zs : list Z)
  : option rinstr :=
  match op, zs with
  | 0%nat, [a; b; c] => match f2_dec_nat a, f2_dec_rval b c with
      | Some slot, Some a => Some (IStore slot a)
      | _, _ => None
      end
  | 1%nat, [a; b] => match f2_dec_nat a, f2_dec_nat b with
      | Some r, Some slot => Some (ILoad r slot)
      | _, _ => None
      end
  | 2%nat, [a; b; c; d; e; f] => match f2_dec_op a, f2_dec_nat b, f2_dec_rval c d, f2_dec_rval e f with
      | Some op, Some pr, Some a, Some b => Some (IOverflow op pr a b)
      | _, _, _, _ => None
      end
  | 3%nat, [a; b] => match f2_dec_nat a, f2_dec_nat b with
      | Some r, Some pr => Some (IExtractVal r pr)
      | _, _ => None
      end
  | 4%nat, [a; b] => match f2_dec_nat a, f2_dec_nat b with
      | Some f, Some pr => Some (IExtractFlag f pr)
      | _, _ => None
      end
  | 5%nat, [a; b] => match f2_dec_nat a, f2_dec_reason b with
      | Some f, Some reason => Some (IBranchPanic f reason)
      | _, _ => None
      end
  | 6%nat, [a; b; c; d] => match f2_dec_nat a, f2_dec_rval b c, Some d with
      | Some f, Some a, Some n => Some (IIcmpEqLit f a n)
      | _, _, _ => None
      end
  | 7%nat, [a; b; c] => match f2_dec_nat a, f2_dec_nat b, f2_dec_nat c with
      | Some f, Some a, Some b => Some (IAnd f a b)
      | _, _, _ => None
      end
  | 8%nat, [a; b; c; d; e] => match f2_dec_nat a, f2_dec_rval b c, f2_dec_rval d e with
      | Some r, Some a, Some b => Some (ISdiv r a b)
      | _, _, _ => None
      end
  | 9%nat, [a; b; c; d; e] => match f2_dec_nat a, f2_dec_rval b c, f2_dec_rval d e with
      | Some r, Some a, Some b => Some (ISrem r a b)
      | _, _, _ => None
      end
  | 10%nat, [a; b; c] => match f2_dec_nat a, f2_dec_rval b c with
      | Some r, Some a => Some (ISext r a)
      | _, _ => None
      end
  | 11%nat, [a; b; c; d] => match f2_dec_nat a, f2_dec_rval b c, Some d with
      | Some f, Some a, Some n => Some (IIcmpUgeLit f a n)
      | _, _, _ => None
      end
  | 12%nat, [a; b] => match f2_dec_nat a, f2_dec_nat b with
      | Some slot, Some len => Some (IArrayZero slot len)
      | _, _ => None
      end
  | 13%nat, [a; b; c; d] => match f2_dec_nat a, f2_dec_nat b, f2_dec_nat c, Some d with
      | Some gep, Some slot, Some idx, Some n => Some (IArrayStoreLit gep slot idx n)
      | _, _, _, _ => None
      end
  | 14%nat, [a; b; c; d; e] => match f2_dec_nat a, f2_dec_nat b, f2_dec_nat c, f2_dec_rval d e with
      | Some gep, Some r, Some slot, Some a => Some (IArrayLoad gep r slot a)
      | _, _, _, _ => None
      end
  | 15%nat, [a; b; c] => match f2_dec_nat a, f2_dec_rval b c with
      | Some v, Some a => Some (ISextPrint v a)
      | _, _ => None
      end
  | 16%nat, [a] => match Some a with Some n => Some (IPrintLit n) | None => None end
  | 17%nat, [a] => match f2_dec_reason a with Some reason => Some (IPanicCall reason) | None => None end
  | 18%nat, [] => Some IRet
  | _, _ => None
  end.


(* Well-formed instruction for the parser fragment:
   non-mutant, and every literal field in i32 range. *)
Definition f2_rval_lits (a : rval) : list Z :=
  match a with RReg _ => [] | RLit n => [n] end.

Definition f2_z_literals (i : rinstr) : list Z :=
  match i with
  | IStore _ a => f2_rval_lits a
  | ILoad _ _ => []
  | IOverflow _ _ a b => f2_rval_lits a ++ f2_rval_lits b
  | IExtractVal _ _ => []
  | IExtractFlag _ _ => []
  | IBranchPanic _ _ => []
  | IBranchPanicSwallowed _ => []
  | IIcmpEqLit _ a n => f2_rval_lits a ++ [n]
  | IAnd _ _ _ => []
  | ISdiv _ a b => f2_rval_lits a ++ f2_rval_lits b
  | ISrem _ a b => f2_rval_lits a ++ f2_rval_lits b
  | ISext _ a => f2_rval_lits a
  | IIcmpUgeLit _ a n => f2_rval_lits a ++ [n]
  | IArrayZero _ _ => []
  | IArrayStoreLit _ _ _ n => [n]
  | IArrayLoad _ _ _ a => f2_rval_lits a
  | ISextPrint _ a => f2_rval_lits a
  | IPrintLit n => [n]
  | IPanicCall _ => []
  | IRet => []
  | IAddWrap _ _ _ => []
  | ISubWrap _ _ _ => []
  | IMulWrap _ _ _ => []
  | IPanicSwallowed => []
  end.

Definition f2_wf_instr (i : rinstr) : bool :=
  negb (is_mutant i) &&
  forallb in_i32b (f2_z_literals i).

Lemma f2_wf_nonmutant : forall i,
  f2_wf_instr i = true -> is_mutant i = false.
Proof.
  intros i H. unfold f2_wf_instr in H.
  apply andb_true_iff in H. destruct H as [H _].
  destruct (is_mutant i); simpl in H; congruence.
Qed.

Lemma f2_wf_literals_in_range : forall i n,
  f2_wf_instr i = true -> In n (f2_z_literals i) ->
  in_i32 n.
Proof.
  intros i n H Hin. unfold f2_wf_instr in H.
  apply andb_true_iff in H. destruct H as [_ H].
  rewrite forallb_forall in H.
  apply in_i32b_true. apply H. exact Hin.
Qed.

Ltac f2_destruct_fields :=
  repeat match goal with
  | x : rval |- _ => destruct x
  | x : arith_op |- _ => destruct x
  | x : panic_reason |- _ => destruct x
  end.

Lemma f2_decode_fields_of : forall i,
  is_mutant i = false ->
  f2_decode (f2_opcode_of i) (f2_fields_of i) = Some i.
Proof.
  intros i H. destruct i; simpl in H; try discriminate;
    f2_destruct_fields;
    cbn [f2_opcode_of f2_fields_of f2_decode
         f2_rval_tag f2_rval_val f2_op_code f2_reason_code];
    try unfold f2_dec_rval;
    try unfold f2_dec_op;
    try unfold f2_dec_reason;
    cbn [Z.eq_dec];
    rewrite ?f2_dec_nat_of_nat; reflexivity.
Qed.

Lemma f2_arity_opcode_of : forall i,
  is_mutant i = false ->
  f2_arity (f2_opcode_of i) =
  Some (length (f2_fields_of i)).
Proof.
  intros i H. destruct i; simpl in H; try discriminate;
    reflexivity.
Qed.

Definition f2_print_instr (i : rinstr) : list nat :=
  f2_print_nat (f2_opcode_of i) ++
  f2_print_zs (f2_fields_of i) ++ [10%nat].

Definition f2_parse_instr (bs : list nat)
  : option (rinstr * list nat) :=
  match f2_parse_nat bs with
  | Some (op, rest) =>
      match f2_arity op with
      | Some count =>
          match f2_parse_zs count rest with
          | Some (zs, rest') =>
              match rest' with
              | 10%nat :: rest'' =>
                  match f2_decode op zs with
                  | Some i => Some (i, rest'')
                  | None => None
                  end
              | _ => None
              end
          | None => None
          end
      | None => None
      end
  | None => None
  end.

Theorem f2_parse_instr_print : forall i rest,
  is_mutant i = false ->
  f2_parse_instr (f2_print_instr i ++ rest) =
  Some (i, rest).
Proof.
  intros i rest H. unfold f2_parse_instr, f2_print_instr.
  rewrite <- app_assoc. rewrite f2_parse_nat_print.
  rewrite (f2_arity_opcode_of i H).
  rewrite <- app_assoc. rewrite f2_parse_zs_print.
  rewrite (f2_decode_fields_of i H). reflexivity.
Qed.

Definition print_ir_text (instrs : list rinstr) : list nat :=
  concat (map f2_print_instr instrs).

Fixpoint f2_parse_ir_fuel (fuel : nat) (bs : list nat)
  : option (list rinstr) :=
  match fuel with
  | O => match bs with [] => Some [] | _ => None end
  | S f =>
      match f2_parse_instr bs with
      | Some (i, rest) =>
          match f2_parse_ir_fuel f rest with
          | Some instrs => Some (i :: instrs)
          | None => None
          end
      | None => match bs with [] => Some [] | _ => None end
      end
  end.

Definition parse_ir_text (bs : list nat)
  : option (list rinstr) :=
  match f2_parse_ir_fuel (length bs) bs with
  | Some instrs =>
      if forallb f2_wf_instr instrs then Some instrs
      else None
  | None => None
  end.

Lemma f2_print_instr_length : forall i,
  (2 <= length (f2_print_instr i))%nat.
Proof.
  intro i. unfold f2_print_instr, f2_print_nat.
  rewrite app_length, app_length, app_length,
    repeat_length.
  simpl. lia.
Qed.

Lemma f2_print_ir_length : forall instrs,
  (length instrs <= length (print_ir_text instrs))%nat.
Proof.
  induction instrs as [|i rest IH]; simpl.
  - lia.
  - unfold print_ir_text in *. simpl.
    rewrite app_length.
    pose proof (f2_print_instr_length i). lia.
Qed.

Lemma f2_parse_ir_fuel_print : forall instrs fuel,
  Forall (fun i => is_mutant i = false) instrs ->
  (length instrs <= fuel)%nat ->
  f2_parse_ir_fuel fuel (print_ir_text instrs) =
  Some instrs.
Proof.
  induction instrs as [|i rest IH]; intros fuel Hwf Hlen.
  - destruct fuel; reflexivity.
  - destruct fuel as [|fuel]; [simpl in Hlen; lia|].
    inversion Hwf as [|? ? Hi Hrest]; subst.
    unfold print_ir_text in *. simpl.
    rewrite (f2_parse_instr_print i (concat
               (map f2_print_instr rest)) Hi).
    rewrite (IH fuel Hrest) by (simpl in Hlen; lia).
    reflexivity.
Qed.

(* Print-parse roundtrip for well-formed programs. *)
Theorem parse_ir_text_print : forall instrs,
  Forall (fun i => f2_wf_instr i = true) instrs ->
  parse_ir_text (print_ir_text instrs) = Some instrs.
Proof.
  intros instrs Hwf. unfold parse_ir_text.
  rewrite f2_parse_ir_fuel_print.
  - assert (Hforallb : forallb f2_wf_instr instrs = true).
    { rewrite forallb_forall. intros i Hi.
      rewrite Forall_forall in Hwf. apply Hwf. exact Hi. }
    rewrite Hforallb. reflexivity.
  - rewrite Forall_forall in *.
    intros i Hi. apply f2_wf_nonmutant.
    apply Hwf. exact Hi.
  - apply f2_print_ir_length.
Qed.

(* Parse soundness: a successful parse yields a
   well-formed program (non-mutant, literals in i32),
   and printing it re-parses to the same program. *)
Theorem parse_ir_text_sound : forall bs instrs,
  parse_ir_text bs = Some instrs ->
  Forall (fun i => f2_wf_instr i = true) instrs /\
  parse_ir_text (print_ir_text instrs) = Some instrs.
Proof.
  intros bs instrs H. unfold parse_ir_text in H.
  destruct (f2_parse_ir_fuel (length bs) bs)
    as [instrs0|] eqn:E; [|discriminate].
  destruct (forallb f2_wf_instr instrs0) eqn:Hforallb;
    [|discriminate].
  injection H as H. subst instrs0.
  assert (Hwf : Forall (fun i => f2_wf_instr i = true)
                  instrs).
  { rewrite Forall_forall. intros i Hi.
    rewrite forallb_forall in Hforallb.
    apply Hforallb. exact Hi. }
  split; [exact Hwf|].
  apply parse_ir_text_print. exact Hwf.
Qed.

Corollary parse_ir_text_no_mutants : forall bs instrs i,
  parse_ir_text bs = Some instrs -> In i instrs ->
  is_mutant i = false.
Proof.
  intros bs instrs i H Hin.
  destruct (parse_ir_text_sound _ _ H) as [Hwf _].
  rewrite Forall_forall in Hwf.
  apply f2_wf_nonmutant. apply Hwf. exact Hin.
Qed.

Corollary parse_ir_text_literals_in_range :
  forall bs instrs i n,
  parse_ir_text bs = Some instrs -> In i instrs ->
  In n (f2_z_literals i) -> in_i32 n.
Proof.
  intros bs instrs i n H Hin Hlit.
  destruct (parse_ir_text_sound _ _ H) as [Hwf _].
  rewrite Forall_forall in Hwf.
  eapply f2_wf_literals_in_range; [|exact Hlit].
  apply Hwf. exact Hin.
Qed.

(* Rejection: a printed program containing a non-mutant
   but ill-formed instruction (e.g. an out-of-i32 literal)
   is rejected by the well-formedness filter. *)
Theorem parse_ir_text_rejects_illformed : forall instrs i,
  Forall (fun j => is_mutant j = false) instrs ->
  In i instrs -> f2_wf_instr i = false ->
  parse_ir_text (print_ir_text instrs) = None.
Proof.
  intros instrs i Hnonmut Hin Hill.
  unfold parse_ir_text.
  rewrite f2_parse_ir_fuel_print by
    assumption || apply f2_print_ir_length.
  destruct (forallb f2_wf_instr instrs) eqn:Hforallb;
    [|reflexivity].
  rewrite forallb_forall in Hforallb.
  rewrite (Hforallb i Hin) in Hill. discriminate.
Qed.

(* Rejection: a single printed mutant instruction is
   rejected (its opcode has no arity). *)
Theorem parse_ir_text_rejects_mutant : forall i,
  is_mutant i = true ->
  parse_ir_text (print_ir_text [i]) = None.
Proof.
  intros i H. destruct i; simpl in H; try discriminate;
    vm_compute; reflexivity.
Qed.

Example parse_ir_text_example :
  parse_ir_text (print_ir_text
    [IStore 1%nat (RLit 40); IPrintLit 40; IRet]) =
  Some [IStore 1%nat (RLit 40); IPrintLit 40; IRet].
Proof. vm_compute. reflexivity. Qed.

Example parse_ir_text_garbage_rejected :
  parse_ir_text [200%nat] = None /\
  parse_ir_text [49%nat; 48%nat] = None.
Proof. split; vm_compute; reflexivity. Qed.

(* ===================================================== *)
(* Assumption audit (headline theorems)                  *)
(* ===================================================== *)

Print Assumptions f2_checked_add_0_r.
Print Assumptions f2_checked_mul_0_l.
Print Assumptions f2_checked_mul_1_l.
Print Assumptions f2_rstep_add_wrap_0_r.
Print Assumptions f2_rstep_mul_wrap_0_l.
Print Assumptions f2_rstep_mul_wrap_1_l.
Print Assumptions cfg_step_deterministic.
Print Assumptions cfg_step_progress.
Print Assumptions cfg_if_correct.
Print Assumptions cfg_while_correct_done.
Print Assumptions cfg_while_correct_panic.
Print Assumptions exec_fuel_mono.
Print Assumptions g_call_return.
Print Assumptions g_call_arity_mismatch.
Print Assumptions g_return_early.
Print Assumptions f2_compose_eval.
Print Assumptions f2_parse_z_print.
Print Assumptions f2_parse_z_sound.
Print Assumptions f2_parse_instr_print.
Print Assumptions parse_ir_text_print.
Print Assumptions parse_ir_text_sound.
Print Assumptions parse_ir_text_rejects_mutant.
