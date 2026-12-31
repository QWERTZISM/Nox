(* F1: frontend-to-model-IR refinement, labelled intermediate.

   Target is a straight-line register IR modelling the shapes
   the real frontend was inspected to emit (`nxc-self ir`):
   checked add/sub/mul as llvm.s{add,sub,mul}.with.overflow.i32
   + extractvalue 0 + extractvalue 1 + br i1 flag to a panic
   block (call @nix.panic + unreachable) or the ok block;
   div/rem guards (icmp eq divisor,0 / dividend,INT_MIN /
   divisor,-1, and, branches to division-by-zero / division-
   overflow panic blocks, then sdiv/srem), guards elided when
   the divisor is a literal outside {0,-1}; a fixed array
   int[N] as a zeroinitializer header store plus gep/store per
   element, variable index as load/sext/icmp uge/br panic
   (index out of bounds)/gep/load, literal in-range index
   eliding the check, literal out-of-range index keeping it;
   print of a register as sext + printf, print of a literal
   as printf of the i64 literal; top-level defer print(lit)
   as printf of the literal at the end, LIFO; explicit panic
   as call @nix.panic + unreachable; negation as
   ssub.with.overflow 0,a; variable use as a slot load each
   time; let/assign as a store of the operand.

   emit_prog is the model of that emission for the fragment
   (fragment_ok): one fixed array xs (the header), top-level
   SLet/SAssign/SPrint/SDefer/SPanic statements, and
   ELit/EVar/EAdd/ESub/EMul/EDiv/ERem/ENeg/EIndex expressions
   with every EIndex over xs.  check_real accepts exactly the
   emitted instruction sequence for a fragment program.
   Headline check_real_sound: an accepted sequence has the
   same observable outcome (status, panic reason, print
   trace including LIFO defer prints on normal exit, none on
   panic) as the R1 core model exec of [SBlock p].

   Connection level, honestly: this proves the checker and
   the model emission against the core semantics.  It does
   NOT prove the real frontend emits emit_prog's sequence,
   nor anything about LLVM IR text semantics; that connection
   is the Python translator/shape check against real
   `nxc-self ir` output.  Two labelled boundaries where the
   model is more permissive than the inspected frontend:
   (1) literal-only binops are allowed in the model (the
   frontend may constant-fold them; emit still emits the
   overflow sequence, which is semantics-preserving);
   (2) an out-of-i32 ELit, which a typed frontend rejects
   before emission, is modelled by an always-overflowing
   checked-add sequence so the core model's POverflow trap
   is preserved and the headline needs no literal-range
   side condition.  Array elements xs are stored as given;
   in the frontend they are i32 literals.

   Mutant instruction forms a buggy lowering could emit --
   wrapping arithmetic (IAddWrap/ISubWrap/IMulWrap),
   swallowed panic (IPanicSwallowed, IBranchPanicSwallowed)
   -- are constructors with their mutant semantics, are
   never emitted (check_real_no_mutants), and are shown to
   change observable semantics on concrete inputs, as are
   a dropped bounds check (bare IArrayLoad) and FIFO defer
   cleanup.  ISdiv/ISrem step semantics is checked_div /
   checked_rem itself: with the emitted guards (or the
   literal-divisor elision) and i32 operands the panic case
   of that step is unreachable in accepted sequences, the
   guards having already branched to the panic blocks; the
   step is defined that way so the model stays total.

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
Require Import Nox.TranslationValidation.

(* ---------- Target IR: instructions ---------- *)

Inductive arith_op : Type := OAdd | OSub | OMul.

Inductive rval : Type :=
  | RReg (r : nat)
  | RLit (n : Z).

Inductive rinstr : Type :=
  | IStore (slot : nat) (a : rval)
  | ILoad (r slot : nat)
  | IOverflow (op : arith_op) (pair : nat) (a b : rval)
  | IExtractVal (r pair : nat)
  | IExtractFlag (f pair : nat)
  | IBranchPanic (f : nat) (reason : panic_reason)
  | IBranchPanicSwallowed (f : nat)
  | IIcmpEqLit (f : nat) (a : rval) (n : Z)
  | IAnd (f a b : nat)
  | ISdiv (r : nat) (a b : rval)
  | ISrem (r : nat) (a b : rval)
  | ISext (r : nat) (a : rval)
  | IIcmpUgeLit (f : nat) (a : rval) (n : Z)
  | IArrayZero (slot len : nat)
  | IArrayStoreLit (gep slot idx : nat) (n : Z)
  | IArrayLoad (gep r slot : nat) (a : rval)
  | ISextPrint (v : nat) (a : rval)
  | IPrintLit (n : Z)
  | IPanicCall (reason : panic_reason)
  | IRet
  (* mutant lowerings a buggy pass could emit *)
  | IAddWrap (r : nat) (a b : rval)
  | ISubWrap (r : nat) (a b : rval)
  | IMulWrap (r : nat) (a b : rval)
  | IPanicSwallowed.

(* The one fixed array lives in this slot; variable slots are
   a separate association list, so no collision is possible. *)
Definition array_slot : nat := 1000.

Inductive rregval : Type :=
  | RVInt (n : Z)
  | RVPair (n : Z) (overflow : bool)
  | RVFlag (b : bool).

Record rstate : Type := mkRState {
  regs : list (nat * rregval);
  slots : list (nat * Z);
  arrays : list (nat * list Z);
  trace : list Z
}.

Definition rinit : rstate := mkRState [] [] [] [].

Inductive routcome : Type :=
  | RContinue (s : rstate)
  | RDone (s : rstate)
  | RPanic (reason : panic_reason) (s : rstate).

(* Association lists, newest binding first (shadowing). *)
Fixpoint rlookup {A : Type} (l : list (nat * A)) (k : nat)
  : option A :=
  match l with
  | [] => None
  | (y, v) :: rest => if Nat.eq_dec k y then Some v
                      else rlookup rest k
  end.

Definition rset_reg (s : rstate) (r : nat) (v : rregval) : rstate :=
  mkRState ((r, v) :: regs s) (slots s) (arrays s) (trace s).
Definition rset_slot (s : rstate) (x : nat) (n : Z) : rstate :=
  mkRState (regs s) ((x, n) :: slots s) (arrays s) (trace s).
Definition rset_array (s : rstate) (x : nat) (arr : list Z) : rstate :=
  mkRState (regs s) (slots s) ((x, arr) :: arrays s) (trace s).
Definition rprint (s : rstate) (n : Z) : rstate :=
  mkRState (regs s) (slots s) (arrays s) (trace s ++ [n]).

Definition rval_eval (s : rstate) (a : rval) : option Z :=
  match a with
  | RLit n => Some n
  | RReg r => match rlookup (regs s) r with
              | Some (RVInt n) => Some n
              | _ => None
              end
  end.

Definition arith_eval (op : arith_op) : Z -> Z -> Z :=
  match op with OAdd => Z.add | OSub => Z.sub | OMul => Z.mul end.

Fixpoint list_set (l : list Z) (idx : nat) (n : Z) : list Z :=
  match l, idx with
  | [], _ => []
  | _ :: t, O => n :: t
  | h :: t, S i => h :: list_set t i n
  end.

(* One instruction.  A missing register/slot, or a register
   of the wrong shape, is RPanic PTypeError. *)
Definition rstep (s : rstate) (i : rinstr) : routcome :=
  match i with
  | IStore slot a =>
      match rval_eval s a with
      | Some n => RContinue (rset_slot s slot n)
      | None => RPanic PTypeError s
      end
  | ILoad r slot =>
      match rlookup (slots s) slot with
      | Some n => RContinue (rset_reg s r (RVInt n))
      | None => RPanic PTypeError s
      end
  | IOverflow op pr a b =>
      match rval_eval s a, rval_eval s b with
      | Some x, Some y =>
          let v := arith_eval op x y in
          RContinue (rset_reg s pr
                       (RVPair (wrap_i32 v) (negb (in_i32b v))))
      | _, _ => RPanic PTypeError s
      end
  | IExtractVal r pr =>
      match rlookup (regs s) pr with
      | Some (RVPair n _) => RContinue (rset_reg s r (RVInt n))
      | _ => RPanic PTypeError s
      end
  | IExtractFlag f pr =>
      match rlookup (regs s) pr with
      | Some (RVPair _ b) => RContinue (rset_reg s f (RVFlag b))
      | _ => RPanic PTypeError s
      end
  | IBranchPanic f reason =>
      match rlookup (regs s) f with
      | Some (RVFlag true) => RPanic reason s
      | Some (RVFlag false) => RContinue s
      | _ => RPanic PTypeError s
      end
  | IBranchPanicSwallowed f =>
      match rlookup (regs s) f with
      | Some (RVFlag _) => RContinue s
      | _ => RPanic PTypeError s
      end
  | IIcmpEqLit f a n =>
      match rval_eval s a with
      | Some x => RContinue (rset_reg s f (RVFlag (x =? n)))
      | None => RPanic PTypeError s
      end
  | IAnd f a b =>
      match rlookup (regs s) a, rlookup (regs s) b with
      | Some (RVFlag x), Some (RVFlag y) =>
          RContinue (rset_reg s f (RVFlag (x && y)))
      | _, _ => RPanic PTypeError s
      end
  | ISdiv r a b =>
      match rval_eval s a, rval_eval s b with
      | Some x, Some y =>
          match checked_div x y with
          | Done (VInt n) => RContinue (rset_reg s r (RVInt n))
          | Panic reason => RPanic reason s
          | Done _ => RPanic PTypeError s
          end
      | _, _ => RPanic PTypeError s
      end
  | ISrem r a b =>
      match rval_eval s a, rval_eval s b with
      | Some x, Some y =>
          match checked_rem x y with
          | Done (VInt n) => RContinue (rset_reg s r (RVInt n))
          | Panic reason => RPanic reason s
          | Done _ => RPanic PTypeError s
          end
      | _, _ => RPanic PTypeError s
      end
  | ISext r a =>
      match rval_eval s a with
      | Some x => RContinue (rset_reg s r (RVInt x))
      | None => RPanic PTypeError s
      end
  | IIcmpUgeLit f a n =>
      match rval_eval s a with
      | Some x =>
          (* unsigned compare after sext: flag iff not 0<=x<n *)
          RContinue (rset_reg s f
                       (RVFlag (negb ((0 <=? x) && (x <? n)))))
      | None => RPanic PTypeError s
      end
  | IArrayZero slot len =>
      RContinue (rset_array s slot (repeat 0 len))
  | IArrayStoreLit gep slot idx n =>
      match rlookup (arrays s) slot with
      | Some arr =>
          RContinue (rset_array (rset_reg s gep (RVInt (Z.of_nat idx)))
                                slot (list_set arr idx n))
      | None => RPanic PTypeError s
      end
  | IArrayLoad gep r slot a =>
      match rval_eval s a with
      | Some x =>
          let arr := match rlookup (arrays s) slot with
                     | Some arr => arr | None => [] end in
          RContinue (rset_reg (rset_reg s gep (RVInt x)) r
                              (RVInt (nth (Z.to_nat x) arr 0)))
      | None => RPanic PTypeError s
      end
  | ISextPrint v a =>
      match rval_eval s a with
      | Some x => RContinue (rprint (rset_reg s v (RVInt x)) x)
      | None => RPanic PTypeError s
      end
  | IPrintLit n => RContinue (rprint s n)
  | IPanicCall reason => RPanic reason s
  | IRet => RDone s
  | IAddWrap r a b =>
      match rval_eval s a, rval_eval s b with
      | Some x, Some y =>
          RContinue (rset_reg s r (RVInt (wrap_i32 (x + y))))
      | _, _ => RPanic PTypeError s
      end
  | ISubWrap r a b =>
      match rval_eval s a, rval_eval s b with
      | Some x, Some y =>
          RContinue (rset_reg s r (RVInt (wrap_i32 (x - y))))
      | _, _ => RPanic PTypeError s
      end
  | IMulWrap r a b =>
      match rval_eval s a, rval_eval s b with
      | Some x, Some y =>
          RContinue (rset_reg s r (RVInt (wrap_i32 (x * y))))
      | _, _ => RPanic PTypeError s
      end
  | IPanicSwallowed => RContinue s
  end.

(* Straight-line execution; no fuel needed.  RDone and
   RPanic stop the sequence (ret / panic call + unreachable). *)
Fixpoint rexec (s : rstate) (instrs : list rinstr) : routcome :=
  match instrs with
  | [] => RContinue s
  | i :: rest =>
      match rstep s i with
      | RContinue s' => rexec s' rest
      | other => other
      end
  end.

Lemma rexec_append : forall l1 l2 s,
  rexec s (l1 ++ l2) =
  match rexec s l1 with
  | RContinue s' => rexec s' l2
  | other => other
  end.
Proof.
  induction l1 as [|i rest IH]; intros l2 s; simpl.
  - reflexivity.
  - destruct (rstep s i); simpl; try reflexivity.
    apply IH.
Qed.

(* ---------- Register freshness / frame ---------- *)

Definition fresh (counter : nat) (s : rstate) : Prop :=
  forall r v, In (r, v) (regs s) -> (r < counter)%nat.

Definition reg_frame (counter : nat) (s s' : rstate) : Prop :=
  forall r, (r < counter)%nat ->
    rlookup (regs s') r = rlookup (regs s) r.

Definition operand_bound (next : nat) (a : rval) : Prop :=
  match a with RReg r => (r < next)%nat | RLit _ => True end.

Lemma rlookup_cons_same : forall (A : Type) (l : list (nat * A)) k v,
  rlookup ((k, v) :: l) k = Some v.
Proof.
  intros A l k v. simpl. destruct (Nat.eq_dec k k); congruence.
Qed.

Lemma rlookup_cons_other : forall (A : Type) (l : list (nat * A)) k y v,
  k <> y -> rlookup ((y, v) :: l) k = rlookup l k.
Proof.
  intros A l k y v H. simpl. destruct (Nat.eq_dec k y); congruence.
Qed.

Lemma fresh_mono : forall c c' s,
  (c <= c')%nat -> fresh c s -> fresh c' s.
Proof. intros c c' s Hle Hf r v Hin. specialize (Hf r v Hin). lia. Qed.

Lemma fresh_rset_reg : forall c s r v,
  fresh c s -> (r < c)%nat -> fresh c (rset_reg s r v).
Proof.
  intros c s r v Hf Hr r' v' Hin. simpl in Hin.
  destruct Hin as [Heq | Hin].
  - injection Heq as -> _. exact Hr.
  - apply (Hf r' v' Hin).
Qed.

Lemma reg_frame_refl : forall c s, reg_frame c s s.
Proof. intros c s r _. reflexivity. Qed.

Lemma reg_frame_rset_reg : forall c s r v,
  (c <= r)%nat -> reg_frame c s (rset_reg s r v).
Proof.
  intros c s r v Hle r' Hr'. simpl.
  apply rlookup_cons_other. lia.
Qed.

Lemma reg_frame_trans : forall c s1 s2 s3,
  reg_frame c s1 s2 -> reg_frame c s2 s3 -> reg_frame c s1 s3.
Proof.
  intros c s1 s2 s3 H1 H2 r Hr.
  rewrite (H2 r Hr), (H1 r Hr). reflexivity.
Qed.

Lemma reg_frame_mono : forall c c' s s',
  (c' <= c)%nat -> reg_frame c s s' -> reg_frame c' s s'.
Proof.
  intros c c' s s' Hle Hf r Hr. apply Hf. lia.
Qed.

Lemma rval_eval_frame : forall c s s' a,
  reg_frame c s s' -> operand_bound c a ->
  rval_eval s' a = rval_eval s a.
Proof.
  intros c s s' a Hf Hb. destruct a as [r | n]; simpl.
  - rewrite (Hf r Hb). reflexivity.
  - reflexivity.
Qed.

(* Wrapping is the identity inside i32 range: the extractvalue
   result of a non-overflowing with.overflow call. *)
Lemma wrap_i32_in_range : forall n, in_i32 n -> wrap_i32 n = n.
Proof.
  intros n Hn. unfold wrap_i32, in_i32, i32_min, i32_max in *.
  rewrite Z.mod_small by lia. lia.
Qed.

(* ---------- Expression simulation outcome shape ---------- *)

(* What an emitted expression sequence must do, relative to
   the core outcome: continue with the operand holding the
   value, allocating only registers >= counter (frame +
   freshness for the next sequence), slots/arrays/trace
   untouched; or panic with the same reason, trace/slots/
   arrays untouched.  A non-int Done is impossible in the
   fragment. *)
Definition expr_outcome_ok (counter : nat) (s : rstate)
    (a : rval) (next : nat) (instrs : list rinstr)
    (o : outcome) : Prop :=
  match o with
  | Done (VInt n) =>
      exists s', rexec s instrs = RContinue s' /\
        rval_eval s' a = Some n /\ operand_bound next a /\
        (counter <= next)%nat /\ fresh next s' /\
        reg_frame counter s s' /\
        slots s' = slots s /\ arrays s' = arrays s /\
        trace s' = trace s
  | Panic reason =>
      exists sp, rexec s instrs = RPanic reason sp /\
        trace sp = trace s /\ slots sp = slots s /\
        arrays sp = arrays s
  | Done _ => False
  end.

Ltac conj_split :=
  repeat match goal with |- _ /\ _ => split end.

(* The checked-arithmetic sequence: with.overflow pair at
   counter, extractvalue result at counter+1, extractvalue
   flag at counter+2, branch to the panic block. *)
Definition overflow_instrs (counter : nat) (op : arith_op)
    (a b : rval) : list rinstr :=
  [IOverflow op counter a b;
   IExtractVal ((counter + 1)%nat) counter;
   IExtractFlag ((counter + 2)%nat) counter;
   IBranchPanic ((counter + 2)%nat) POverflow]%nat.

Lemma overflow_seq_sim : forall counter s op a b x y,
  fresh counter s ->
  rval_eval s a = Some x -> rval_eval s b = Some y ->
  expr_outcome_ok counter s (RReg ((counter + 1)%nat)) ((counter + 3)%nat)
    (overflow_instrs counter op a b)
    (checked_bin (arith_eval op) x y).
Proof.
  intros counter s op a b x y Hfresh Ha Hb.
  unfold checked_bin, expr_outcome_ok.
  set (v := arith_eval op x y).
  destruct (in_i32b v) eqn:E.
  - (* in range: flag false, result is the mathematical value *)
    exists (rset_reg (rset_reg (rset_reg s counter
              (RVPair (wrap_i32 v) false))
              ((counter + 1)%nat) (RVInt (wrap_i32 v)))
              ((counter + 2)%nat) (RVFlag false)).
    conj_split.
    + unfold overflow_instrs. cbn [rexec].
      unfold rstep at 1. rewrite Ha, Hb. fold v. rewrite E.
      cbn [negb]. cbv iota.
      unfold rstep at 1. cbn [regs rset_reg].
      rewrite rlookup_cons_same. cbv iota.
      unfold rstep at 1. cbn [regs rset_reg].
      rewrite rlookup_cons_other by lia.
      rewrite rlookup_cons_same. cbv iota.
      unfold rstep at 1. cbn [regs rset_reg].
      rewrite rlookup_cons_same. cbv iota. reflexivity.
    + cbn [rval_eval regs rset_reg].
      rewrite rlookup_cons_other by lia.
      rewrite rlookup_cons_same. f_equal. f_equal.
      apply wrap_i32_in_range. apply in_i32b_true. exact E.
    + simpl. lia.
    + lia.
    + apply fresh_rset_reg; [|lia].
      apply fresh_rset_reg; [|lia].
      apply fresh_rset_reg; [|lia].
      eapply fresh_mono; [|exact Hfresh]. lia.
    + intros r Hr. cbn [regs rset_reg].
      rewrite rlookup_cons_other by lia.
      rewrite rlookup_cons_other by lia.
      rewrite rlookup_cons_other by lia. reflexivity.
    + reflexivity.
    + reflexivity.
    + reflexivity.
  - (* out of range: flag true, branch to panic block *)
    exists (rset_reg (rset_reg (rset_reg s counter
              (RVPair (wrap_i32 v) true))
              ((counter + 1)%nat) (RVInt (wrap_i32 v)))
              ((counter + 2)%nat) (RVFlag true)).
    conj_split.
    + unfold overflow_instrs. cbn [rexec].
      unfold rstep at 1. rewrite Ha, Hb. fold v. rewrite E.
      cbn [negb]. cbv iota.
      unfold rstep at 1. cbn [regs rset_reg].
      rewrite rlookup_cons_same. cbv iota.
      unfold rstep at 1. cbn [regs rset_reg].
      rewrite rlookup_cons_other by lia.
      rewrite rlookup_cons_same. cbv iota.
      unfold rstep at 1. cbn [regs rset_reg].
      rewrite rlookup_cons_same. cbv iota. reflexivity.
    + reflexivity.
    + reflexivity.
    + reflexivity.
Qed.

(* ---------- Fragment ---------- *)

Fixpoint fragment_expr (xs : list Z) (e : expr) : bool :=
  match e with
  | ELit _ | EVar _ => true
  | EAdd a b | ESub a b | EMul a b | EDiv a b | ERem a b =>
      fragment_expr xs a && fragment_expr xs b
  | ENeg a => fragment_expr xs a
  | EIndex ys i => list_eqb_z ys xs && fragment_expr xs i
  | _ => false
  end.

Definition fragment_stmt (xs : list Z) (s : stmt) : bool :=
  match s with
  | SLet _ e | SAssign _ e | SPrint e => fragment_expr xs e
  | SDefer _ | SPanic => true
  | _ => false
  end.

Definition fragment_ok (xs : list Z) (p : list stmt) : bool :=
  forallb (fragment_stmt xs) p.

(* ---------- Emission ---------- *)

(* Div/rem tail.  Guards elided iff the divisor expression
   is a literal outside {0,-1}; otherwise fz/fmin/fneg/fboth
   at counter..counter+3, result at counter+4. *)
Definition div_elided (b : expr) : bool :=
  match b with
  | ELit n => negb ((n =? 0) || (n =? -1))
  | _ => false
  end.

Definition divrem_tail (is_rem : bool) (counter : nat)
    (a b : rval) (bexpr : expr) : list rinstr * rval * nat :=
  if div_elided bexpr then
    ([if is_rem then ISrem counter a b else ISdiv counter a b],
     RReg counter, S counter)
  else
    ([IIcmpEqLit counter b 0;
      IBranchPanic counter PDivByZero;
      IIcmpEqLit ((counter + 1)%nat) a i32_min;
      IIcmpEqLit ((counter + 2)%nat) b (-1);
      IAnd ((counter + 3)%nat) ((counter + 1)%nat) ((counter + 2)%nat);
      IBranchPanic ((counter + 3)%nat) PDivOverflow;
      if is_rem then ISrem ((counter + 4)%nat) a b
      else ISdiv ((counter + 4)%nat) a b],
     RReg ((counter + 4)%nat), (counter + 5)%nat).

(* Register allocation is in frontend definition order:
   operands left-to-right, then the operation's own
   registers (overflow pair/result/flag; div/rem guards then
   result; index sext/flag/gep/result, literal index
   gep/result or flag/gep/result).  Non-fragment expressions
   emit nothing and yield RLit 0 (fragment_ok excludes them). *)
Fixpoint emit_expr (xs : list Z) (counter : nat) (e : expr)
  : list rinstr * rval * nat :=
  match e with
  | ELit n =>
      if in_i32b n then ([], RLit n, counter)
      else (overflow_instrs counter OAdd (RLit i32_max) (RLit 1),
            RLit 0, (counter + 3)%nat)
  | EVar x => ([ILoad counter x], RReg counter, S counter)
  | EAdd a b =>
      match emit_expr xs counter a with (ia, oa, c1) =>
      match emit_expr xs c1 b with (ib, ob, c2) =>
        (ia ++ ib ++ overflow_instrs c2 OAdd oa ob,
         RReg ((c2 + 1)%nat), (c2 + 3)%nat) end end
  | ESub a b =>
      match emit_expr xs counter a with (ia, oa, c1) =>
      match emit_expr xs c1 b with (ib, ob, c2) =>
        (ia ++ ib ++ overflow_instrs c2 OSub oa ob,
         RReg ((c2 + 1)%nat), (c2 + 3)%nat) end end
  | EMul a b =>
      match emit_expr xs counter a with (ia, oa, c1) =>
      match emit_expr xs c1 b with (ib, ob, c2) =>
        (ia ++ ib ++ overflow_instrs c2 OMul oa ob,
         RReg ((c2 + 1)%nat), (c2 + 3)%nat) end end
  | EDiv a b =>
      match emit_expr xs counter a with (ia, oa, c1) =>
      match emit_expr xs c1 b with (ib, ob, c2) =>
      match divrem_tail false c2 oa ob b with (tail, o, next) =>
        (ia ++ ib ++ tail, o, next) end end end
  | ERem a b =>
      match emit_expr xs counter a with (ia, oa, c1) =>
      match emit_expr xs c1 b with (ib, ob, c2) =>
      match divrem_tail true c2 oa ob b with (tail, o, next) =>
        (ia ++ ib ++ tail, o, next) end end end
  | ENeg a =>
      match emit_expr xs counter a with (ia, oa, c1) =>
        (ia ++ overflow_instrs c1 OSub (RLit 0) oa,
         RReg ((c1 + 1)%nat), (c1 + 3)%nat) end
  | EIndex ys i =>
      match i with
      | ELit n =>
          if in_i32b n then
            if (0 <=? n) && (n <? Z.of_nat (length ys)) then
              (* literal in range: check elided, gep+load only *)
              ([IArrayLoad counter ((counter + 1)%nat) array_slot (RLit n)],
               RReg ((counter + 1)%nat), (counter + 2)%nat)%nat
            else
              ([IIcmpUgeLit counter (RLit n)
                  (Z.of_nat (length ys));
                IBranchPanic counter PIndexOutOfBounds;
                IArrayLoad ((counter + 1)%nat) ((counter + 2)%nat)
                  array_slot (RLit n)],
               RReg ((counter + 2)%nat), (counter + 3)%nat)%nat
          else
            (overflow_instrs counter OAdd (RLit i32_max) (RLit 1) ++
             [IArrayLoad ((counter + 3)%nat) ((counter + 4)%nat)
                array_slot (RLit 0)],
             RReg ((counter + 4)%nat), (counter + 5)%nat)%nat
      | _ =>
          match emit_expr xs counter i with (ii, oi, c1) =>
            (ii ++ [ISext c1 oi;
                    IIcmpUgeLit ((c1 + 1)%nat) (RReg c1)
                      (Z.of_nat (length ys));
                    IBranchPanic ((c1 + 1)%nat) PIndexOutOfBounds;
                    IArrayLoad ((c1 + 2)%nat) ((c1 + 3)%nat)
                      array_slot (RReg c1)],
             RReg ((c1 + 3)%nat), (c1 + 4)%nat)%nat end
      end
  | _ => ([], RLit 0, counter)
  end.

Definition emit_stmt (xs : list Z) (counter : nat) (s : stmt)
  : list rinstr * nat :=
  match s with
  | SLet x e =>
      match emit_expr xs counter e with (instrs, o, next) =>
        (instrs ++ [IStore x o], next) end
  | SAssign x e =>
      match emit_expr xs counter e with (instrs, o, next) =>
        (instrs ++ [IStore x o], next) end
  | SPrint e =>
      match emit_expr xs counter e with (instrs, o, next) =>
        match o with
        | RLit n => (instrs ++ [IPrintLit n], next)
        | RReg r => (instrs ++ [ISextPrint next (RReg r)], S next)
        end end
  | SDefer _ => ([], counter)
  | SPanic => ([IPanicCall PExplicit], counter)
  | _ => ([], counter)
  end.

Fixpoint emit_stmts (xs : list Z) (counter : nat) (p : list stmt)
  : list rinstr * nat :=
  match p with
  | [] => ([], counter)
  | s :: rest =>
      match emit_stmt xs counter s with (i1, c1) =>
      match emit_stmts xs c1 rest with (i2, c2) =>
        (i1 ++ i2, c2) end end
  end.

(* Array header: zeroinitializer store, then gep/store per
   element, gep registers allocated 0,1,... first. *)
Fixpoint header_stores (k : nat) (xs : list Z) : list rinstr :=
  match xs with
  | [] => []
  | n :: rest => IArrayStoreLit k array_slot k n ::
                 header_stores (S k) rest
  end.

Definition header_instrs (xs : list Z) : list rinstr :=
  match xs with
  | [] => []
  | _ :: _ => IArrayZero array_slot (length xs) ::
              header_stores 0 xs
  end.

Definition defer_ids (p : list stmt) : list nat :=
  flat_map (fun s => match s with SDefer id => [id] | _ => [] end) p.

(* Header, body, LIFO defer prints, ret. *)
Definition emit_prog (xs : list Z) (p : list stmt) : list rinstr :=
  header_instrs xs ++
  fst (emit_stmts xs (length xs) p) ++
  map (fun id => IPrintLit (Z.of_nat id)) (rev (defer_ids p)) ++
  [IRet].

(* ---------- Checker ---------- *)

Definition panic_reason_eqb (r1 r2 : panic_reason) : bool :=
  match r1, r2 with
  | POverflow, POverflow | PDivByZero, PDivByZero
  | PDivOverflow, PDivOverflow
  | PIndexOutOfBounds, PIndexOutOfBounds
  | PUseAfterMove, PUseAfterMove
  | PMustUseUnchecked, PMustUseUnchecked
  | PExplicit, PExplicit | PTypeError, PTypeError => true
  | _, _ => false
  end.

Definition arith_op_eqb (o1 o2 : arith_op) : bool :=
  match o1, o2 with
  | OAdd, OAdd | OSub, OSub | OMul, OMul => true
  | _, _ => false
  end.

Definition rval_eqb (a b : rval) : bool :=
  match a, b with
  | RReg r, RReg r' => Nat.eqb r r'
  | RLit n, RLit n' => Z.eqb n n'
  | _, _ => false
  end.

Definition rinstr_eqb (i j : rinstr) : bool :=
  match i, j with
  | IStore s a, IStore s' a' => Nat.eqb s s' && rval_eqb a a'
  | ILoad r s, ILoad r' s' => Nat.eqb r r' && Nat.eqb s s'
  | IOverflow op p a b, IOverflow op' p' a' b' =>
      arith_op_eqb op op' && Nat.eqb p p' &&
      rval_eqb a a' && rval_eqb b b'
  | IExtractVal r p, IExtractVal r' p' =>
      Nat.eqb r r' && Nat.eqb p p'
  | IExtractFlag f p, IExtractFlag f' p' =>
      Nat.eqb f f' && Nat.eqb p p'
  | IBranchPanic f r, IBranchPanic f' r' =>
      Nat.eqb f f' && panic_reason_eqb r r'
  | IBranchPanicSwallowed f, IBranchPanicSwallowed f' =>
      Nat.eqb f f'
  | IIcmpEqLit f a n, IIcmpEqLit f' a' n' =>
      Nat.eqb f f' && rval_eqb a a' && Z.eqb n n'
  | IAnd f a b, IAnd f' a' b' =>
      Nat.eqb f f' && Nat.eqb a a' && Nat.eqb b b'
  | ISdiv r a b, ISdiv r' a' b' =>
      Nat.eqb r r' && rval_eqb a a' && rval_eqb b b'
  | ISrem r a b, ISrem r' a' b' =>
      Nat.eqb r r' && rval_eqb a a' && rval_eqb b b'
  | ISext r a, ISext r' a' => Nat.eqb r r' && rval_eqb a a'
  | IIcmpUgeLit f a n, IIcmpUgeLit f' a' n' =>
      Nat.eqb f f' && rval_eqb a a' && Z.eqb n n'
  | IArrayZero s l, IArrayZero s' l' =>
      Nat.eqb s s' && Nat.eqb l l'
  | IArrayStoreLit g s i n, IArrayStoreLit g' s' i' n' =>
      Nat.eqb g g' && Nat.eqb s s' && Nat.eqb i i' && Z.eqb n n'
  | IArrayLoad g r s a, IArrayLoad g' r' s' a' =>
      Nat.eqb g g' && Nat.eqb r r' && Nat.eqb s s' && rval_eqb a a'
  | ISextPrint v a, ISextPrint v' a' =>
      Nat.eqb v v' && rval_eqb a a'
  | IPrintLit n, IPrintLit n' => Z.eqb n n'
  | IPanicCall r, IPanicCall r' => panic_reason_eqb r r'
  | IRet, IRet => true
  | IAddWrap r a b, IAddWrap r' a' b' =>
      Nat.eqb r r' && rval_eqb a a' && rval_eqb b b'
  | ISubWrap r a b, ISubWrap r' a' b' =>
      Nat.eqb r r' && rval_eqb a a' && rval_eqb b b'
  | IMulWrap r a b, IMulWrap r' a' b' =>
      Nat.eqb r r' && rval_eqb a a' && rval_eqb b b'
  | IPanicSwallowed, IPanicSwallowed => true
  | _, _ => false
  end.

Fixpoint rinstr_list_eqb (l1 l2 : list rinstr) : bool :=
  match l1, l2 with
  | [], [] => true
  | i :: r1, j :: r2 => rinstr_eqb i j && rinstr_list_eqb r1 r2
  | _, _ => false
  end.

Definition check_real (xs : list Z) (p : list stmt)
    (instrs : list rinstr) : bool :=
  fragment_ok xs p && rinstr_list_eqb instrs (emit_prog xs p).

Definition is_mutant (i : rinstr) : bool :=
  match i with
  | IAddWrap _ _ _ | ISubWrap _ _ _ | IMulWrap _ _ _
  | IPanicSwallowed | IBranchPanicSwallowed _ => true
  | _ => false
  end.

(* ---------- Observable encodings ---------- *)

(* R3 panic-reason codes, reused. *)
Definition reason_code : panic_reason -> Z :=
  Nox.Correspondence.reason_code.

Definition r_obs (o : routcome) : list Z :=
  match o with
  | RContinue s => 0 :: trace s
  | RDone s => 0 :: trace s
  | RPanic reason s => 1 :: reason_code reason :: trace s
  end.

Definition s_obs (o : s_outcome) : list Z :=
  match o with
  | SDone s => 0 :: (st_trace s ++ map Z.of_nat (st_cleanup s))
  | SPanicOut reason s => 1 :: reason_code reason :: st_trace s
  | SOutOfFuel s => 2 :: st_trace s
  end.

(* Sufficient fuel for exec of [SBlock p]: one level for the
   block, one per statement, one for the empty tail. *)
Definition prog_fuel (p : list stmt) : nat :=
  S (S (length p)).

(* ---------- Checker equality lemmas ---------- *)

Lemma panic_reason_eqb_refl : forall r, panic_reason_eqb r r = true.
Proof. destruct r; reflexivity. Qed.

Lemma panic_reason_eqb_eq : forall r1 r2,
  panic_reason_eqb r1 r2 = true -> r1 = r2.
Proof. intros [] [] H; simpl in H; congruence. Qed.

Lemma arith_op_eqb_refl : forall op, arith_op_eqb op op = true.
Proof. destruct op; reflexivity. Qed.

Lemma arith_op_eqb_eq : forall o1 o2,
  arith_op_eqb o1 o2 = true -> o1 = o2.
Proof. intros [] [] H; simpl in H; congruence. Qed.

Lemma rval_eqb_refl : forall a, rval_eqb a a = true.
Proof.
  destruct a; simpl; rewrite ?Nat.eqb_refl, ?Z.eqb_refl;
    reflexivity.
Qed.

Lemma rval_eqb_eq : forall a b, rval_eqb a b = true -> a = b.
Proof.
  intros [r | n] [r' | n'] H; simpl in H; try discriminate.
  - apply Nat.eqb_eq in H. subst. reflexivity.
  - apply Z.eqb_eq in H. subst. reflexivity.
Qed.

Lemma rinstr_eqb_refl : forall i, rinstr_eqb i i = true.
Proof.
  destruct i; simpl;
    rewrite ?Nat.eqb_refl, ?Z.eqb_refl, ?rval_eqb_refl,
            ?arith_op_eqb_refl, ?panic_reason_eqb_refl;
    reflexivity.
Qed.

Lemma rinstr_eqb_eq : forall i j, rinstr_eqb i j = true -> i = j.
Proof.
  intros i j H. destruct i, j; simpl in H; try discriminate;
    repeat (apply andb_true_iff in H; destruct H as [?H ?H]);
    repeat match goal with
    | H : Nat.eqb _ _ = true |- _ => apply Nat.eqb_eq in H
    | H : Z.eqb _ _ = true |- _ => apply Z.eqb_eq in H
    | H : rval_eqb _ _ = true |- _ => apply rval_eqb_eq in H
    | H : arith_op_eqb _ _ = true |- _ =>
        apply arith_op_eqb_eq in H
    | H : panic_reason_eqb _ _ = true |- _ =>
        apply panic_reason_eqb_eq in H
    end; subst; reflexivity.
Qed.

Lemma rinstr_list_eqb_refl : forall l, rinstr_list_eqb l l = true.
Proof.
  induction l as [|i rest IH]; simpl; [reflexivity|].
  rewrite rinstr_eqb_refl, IH. reflexivity.
Qed.

Lemma rinstr_list_eqb_eq : forall l1 l2,
  rinstr_list_eqb l1 l2 = true -> l1 = l2.
Proof.
  induction l1 as [|i r1 IH]; intros [|j r2] H; simpl in H;
    try discriminate; [reflexivity|].
  apply andb_prop in H. destruct H as [H1 H2].
  apply rinstr_eqb_eq in H1. subst j. f_equal. apply IH. exact H2.
Qed.

(* Completeness for the model emission. *)
Theorem check_real_emit : forall xs p,
  fragment_ok xs p = true ->
  check_real xs p (emit_prog xs p) = true.
Proof.
  intros xs p H. unfold check_real.
  rewrite H, rinstr_list_eqb_refl. reflexivity.
Qed.

Lemma check_real_accepted : forall xs p instrs,
  check_real xs p instrs = true ->
  fragment_ok xs p = true /\ instrs = emit_prog xs p.
Proof.
  intros xs p instrs H. unfold check_real in H.
  apply andb_prop in H. destruct H as [H1 H2].
  split; [exact H1|]. apply rinstr_list_eqb_eq. exact H2.
Qed.

(* Equation lemma: rewriting with this avoids simpl
   unfolding the recursive emit_expr call on the index. *)
Lemma emit_expr_index_nonlit_eq : forall xs ys idx counter,
  (match idx with ELit _ => False | _ => True end) ->
  emit_expr xs counter (EIndex ys idx) =
  match emit_expr xs counter idx with (ii, oi, c1) =>
    (ii ++ [ISext c1 oi;
            IIcmpUgeLit (c1 + 1)%nat (RReg c1)
              (Z.of_nat (length ys));
            IBranchPanic (c1 + 1)%nat PIndexOutOfBounds;
            IArrayLoad (c1 + 2)%nat (c1 + 3)%nat
              array_slot (RReg c1)],
     RReg (c1 + 3)%nat, (c1 + 4)%nat) end.
Proof.
  intros xs ys idx counter H. destruct idx; simpl in H;
    try contradiction; reflexivity.
Qed.

(* ---------- Accepted sequences contain no mutants ---------- *)

Lemma overflow_instrs_no_mutant : forall counter op a b i,
  In i (overflow_instrs counter op a b) -> is_mutant i = false.
Proof.
  intros counter op a b i H. unfold overflow_instrs in H.
  simpl in H. destruct H as [<- | [<- | [<- | [<- | []]]]];
    reflexivity.
Qed.

Lemma divrem_tail_no_mutant : forall is_rem counter a b bexpr i,
  In i (fst (fst (divrem_tail is_rem counter a b bexpr))) ->
  is_mutant i = false.
Proof.
  intros is_rem counter a b bexpr i H.
  unfold divrem_tail in H.
  destruct (div_elided bexpr), is_rem; simpl in H;
    repeat (destruct H as [<- | H]; [reflexivity|]);
    destruct H.
Qed.

Lemma emit_expr_no_mutant : forall xs e counter i,
  In i (fst (fst (emit_expr xs counter e))) -> is_mutant i = false.
Proof.
  intros xs e.
  induction e as [n | b | x
                  | a IHa b IHb | a IHa b IHb | a IHa b IHb
                  | a IHa b IHb | a IHa b IHb | a IHa
                  | a IHa b IHb | a IHa b IHb | ys idx IHidx
                  | a IHa | a IHa];
    intros counter i H; simpl in H.
  - destruct (in_i32b n); simpl in H.
    + destruct H.
    + eapply overflow_instrs_no_mutant. exact H.
  - destruct H.
  - destruct H as [<- | []]. reflexivity.
  - destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:E1.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:E2.
    simpl in H. apply in_app_or in H. destruct H as [H | H].
    + apply (IHa counter i). rewrite E1. exact H.
    + apply in_app_or in H. destruct H as [H | H].
      * apply (IHb c1 i). rewrite E2. exact H.
      * eapply overflow_instrs_no_mutant. exact H.
  - destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:E1.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:E2.
    simpl in H. apply in_app_or in H. destruct H as [H | H].
    + apply (IHa counter i). rewrite E1. exact H.
    + apply in_app_or in H. destruct H as [H | H].
      * apply (IHb c1 i). rewrite E2. exact H.
      * eapply overflow_instrs_no_mutant. exact H.
  - destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:E1.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:E2.
    simpl in H. apply in_app_or in H. destruct H as [H | H].
    + apply (IHa counter i). rewrite E1. exact H.
    + apply in_app_or in H. destruct H as [H | H].
      * apply (IHb c1 i). rewrite E2. exact H.
      * eapply overflow_instrs_no_mutant. exact H.
  - destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:E1.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:E2.
    destruct (divrem_tail false c2 oa ob b) as [[tail o] next] eqn:E3.
    simpl in H. apply in_app_or in H. destruct H as [H | H].
    + apply (IHa counter i). rewrite E1. exact H.
    + apply in_app_or in H. destruct H as [H | H].
      * apply (IHb c1 i). rewrite E2. exact H.
      * apply (divrem_tail_no_mutant false c2 oa ob b i).
        rewrite E3. exact H.
  - destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:E1.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:E2.
    destruct (divrem_tail true c2 oa ob b) as [[tail o] next] eqn:E3.
    simpl in H. apply in_app_or in H. destruct H as [H | H].
    + apply (IHa counter i). rewrite E1. exact H.
    + apply in_app_or in H. destruct H as [H | H].
      * apply (IHb c1 i). rewrite E2. exact H.
      * apply (divrem_tail_no_mutant true c2 oa ob b i).
        rewrite E3. exact H.
  - destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:E1.
    simpl in H. apply in_app_or in H. destruct H as [H | H].
    + apply (IHa counter i). rewrite E1. exact H.
    + eapply overflow_instrs_no_mutant. exact H.
  - destruct H.
  - destruct H.
  - destruct idx as [n | b | x | a b | a b | a b | a b | a b
                   | a | a b | a b | ys0 i0 | a | a].
    + simpl in H. destruct (in_i32b n); simpl in H.
      * destruct ((0 <=? n) && (n <? Z.of_nat (length ys)));
          simpl in H.
        -- destruct H as [<- | []]. reflexivity.
        -- destruct H as [<- | [<- | [<- | []]]]; reflexivity.
      * destruct H as [<- | [<- | [<- | [<- | [<- | []]]]]];
          reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (EBool b)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (EBool b)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (EVar x)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (EVar x)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (EAdd a b)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (EAdd a b)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (ESub a b)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (ESub a b)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (EMul a b)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (EMul a b)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (EDiv a b)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (EDiv a b)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (ERem a b)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (ERem a b)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (ENeg a)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (ENeg a)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (ELt a b)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (ELt a b)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (EEq a b)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (EEq a b)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (EIndex ys0 i0)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (EIndex ys0 i0))
        as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (EOk a)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (EOk a)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
    + change (In i (fst (fst (emit_expr xs counter
                (EIndex ys (EErr a)))))) in H.
      rewrite emit_expr_index_nonlit_eq in H by exact I.
      destruct (emit_expr xs counter (EErr a)) as [[ii oi] c1] eqn:E1.
      simpl in H. apply in_app_or in H. destruct H as [H | H].
      * apply (IHidx counter i). rewrite E1. exact H.
      * destruct H as [<- | [<- | [<- | [<- | []]]]]; reflexivity.
  - destruct H.
  - destruct H.
Qed.

Lemma emit_stmt_no_mutant : forall xs s counter i,
  In i (fst (emit_stmt xs counter s)) -> is_mutant i = false.
Proof.
  intros xs s counter i H. destruct s; simpl in H;
    try destruct H.
  - destruct (emit_expr xs counter e) as [[instrs o] next] eqn:E.
    simpl in H. apply in_app_or in H. destruct H as [H | H].
    + apply (emit_expr_no_mutant xs e counter i).
      rewrite E. exact H.
    + destruct H as [<- | []]. reflexivity.
  - destruct (emit_expr xs counter e) as [[instrs o] next] eqn:E.
    simpl in H. apply in_app_or in H. destruct H as [H | H].
    + apply (emit_expr_no_mutant xs e counter i).
      rewrite E. exact H.
    + destruct H as [<- | []]. reflexivity.
  - destruct (emit_expr xs counter e) as [[instrs o] next] eqn:E.
    destruct o; simpl in H; apply in_app_or in H;
      destruct H as [H | H].
    + apply (emit_expr_no_mutant xs e counter i).
      rewrite E. exact H.
    + destruct H as [<- | []]. reflexivity.
    + apply (emit_expr_no_mutant xs e counter i).
      rewrite E. exact H.
    + destruct H as [<- | []]. reflexivity.
  - subst i. reflexivity.
  - destruct H.
Qed.

Lemma emit_stmts_no_mutant : forall xs p counter i,
  In i (fst (emit_stmts xs counter p)) -> is_mutant i = false.
Proof.
  intros xs p. induction p as [|s rest IH]; intros counter i H;
    simpl in H.
  - destruct H.
  - destruct (emit_stmt xs counter s) as [i1 c1] eqn:E1.
    destruct (emit_stmts xs c1 rest) as [i2 c2] eqn:E2.
    simpl in H. apply in_app_or in H. destruct H as [H | H].
    + apply (emit_stmt_no_mutant xs s counter i).
      rewrite E1. exact H.
    + apply (IH c1 i). rewrite E2. exact H.
Qed.

Lemma header_stores_no_mutant : forall xs k i,
  In i (header_stores k xs) -> is_mutant i = false.
Proof.
  induction xs as [|n rest IH]; intros k i H; simpl in H.
  - destruct H.
  - destruct H as [<- | H]; [reflexivity|].
    apply (IH (S k) i H).
Qed.

Lemma header_instrs_no_mutant : forall xs i,
  In i (header_instrs xs) -> is_mutant i = false.
Proof.
  intros [|n rest] i H; simpl in H.
  - destruct H.
  - destruct H as [<- | [<- | H]];
      [reflexivity | reflexivity |
       apply (header_stores_no_mutant rest 1 i H)].
Qed.

Lemma emit_prog_no_mutant : forall xs p i,
  In i (emit_prog xs p) -> is_mutant i = false.
Proof.
  intros xs p i H. unfold emit_prog in H.
  apply in_app_or in H. destruct H as [H | H].
  - apply (header_instrs_no_mutant xs i H).
  - apply in_app_or in H. destruct H as [H | H].
    + apply (emit_stmts_no_mutant xs p (length xs) i H).
    + apply in_app_or in H. destruct H as [H | H].
      * apply in_map_iff in H. destruct H as [id [<- _]].
        reflexivity.
      * destruct H as [<- | []]. reflexivity.
Qed.

Theorem check_real_no_mutants : forall xs p instrs i,
  check_real xs p instrs = true -> In i instrs ->
  is_mutant i = false.
Proof.
  intros xs p instrs i Hcheck Hin.
  destruct (check_real_accepted xs p instrs Hcheck) as [_ ->].
  apply (emit_prog_no_mutant xs p i Hin).
Qed.

Theorem check_real_no_mutant_constructors : forall xs p instrs,
  check_real xs p instrs = true ->
  (forall r a b, ~ In (IAddWrap r a b) instrs) /\
  (forall r a b, ~ In (ISubWrap r a b) instrs) /\
  (forall r a b, ~ In (IMulWrap r a b) instrs) /\
  (~ In IPanicSwallowed instrs) /\
  (forall f, ~ In (IBranchPanicSwallowed f) instrs).
Proof.
  intros xs p instrs Hcheck.
  conj_split; intros; intro Hin;
    assert (Hm := check_real_no_mutants xs p instrs _ Hcheck Hin);
    simpl in Hm; discriminate.
Qed.

Theorem check_real_rejects_mutant : forall xs p instrs i,
  In i instrs -> is_mutant i = true ->
  check_real xs p instrs = false.
Proof.
  intros xs p instrs i Hin Hmut.
  destruct (check_real xs p instrs) eqn:E; [|reflexivity].
  exfalso.
  rewrite (check_real_no_mutants xs p instrs i E Hin) in Hmut.
  discriminate.
Qed.

(* ---------- Simulation relation ---------- *)

(* Register state vs core store: every variable is either
   absent in both, or an owned int in the store and the
   same int in its slot; the array slot holds xs (absent
   iff xs is empty, when no header is emitted). *)
Definition rel_state (xs : list Z) (store : store) (s : rstate)
  : Prop :=
  (forall x,
     (lookup store x = None /\ rlookup (slots s) x = None) \/
     (exists n, lookup store x = Some (VInt n, Owned) /\
                rlookup (slots s) x = Some n)) /\
  rlookup (arrays s) array_slot =
    match xs with [] => None | _ :: _ => Some xs end.

Lemma rel_state_preserved : forall xs store s s',
  rel_state xs store s -> slots s' = slots s ->
  arrays s' = arrays s -> rel_state xs store s'.
Proof.
  intros xs store s s' [Hslots Harrays] Hs Ha. split.
  - intro x. rewrite Hs. apply Hslots.
  - rewrite Ha. exact Harrays.
Qed.

Lemma lookup_update_other : forall store x y v st,
  y <> x -> lookup (update store x v st) y = lookup store y.
Proof.
  induction store as [|[[z v0] st0] rest IH];
    intros x y v st Hy; simpl.
  - destruct (Nat.eq_dec y x); congruence.
  - destruct (Nat.eq_dec x z) as [-> | Hxz]; simpl.
    + destruct (Nat.eq_dec y z); congruence.
    + destruct (Nat.eq_dec y z) as [-> | Hyz].
      * destruct (Nat.eq_dec z z); congruence.
      * rewrite IH by exact Hy. reflexivity.
Qed.

Lemma rel_state_update : forall xs store s x n,
  rel_state xs store s ->
  rel_state xs (update store x (VInt n) Owned) (rset_slot s x n).
Proof.
  intros xs store s x n [Hslots Harrays]. split.
  - intro y. destruct (Nat.eq_dec y x) as [-> | Hy].
    + right. exists n. split.
      * apply lookup_update_same.
      * cbn [slots rset_slot]. apply rlookup_cons_same.
    + rewrite lookup_update_other by exact Hy.
      cbn [slots rset_slot].
      rewrite rlookup_cons_other by exact Hy.
      apply Hslots.
  - cbn [arrays rset_slot]. exact Harrays.
Qed.

(* The expression simulation statement, proved by induction
   on the expression in emit_expr_sim below. *)
Definition ExprSim (xs : list Z) (e : expr) : Prop :=
  forall counter s store,
    fragment_expr xs e = true -> rel_state xs store s ->
    fresh counter s ->
    let '(instrs, o, next) := emit_expr xs counter e in
    expr_outcome_ok counter s o next instrs (eval store e).

Lemma operand_bound_mono : forall c c' a,
  operand_bound c a -> (c <= c')%nat -> operand_bound c' a.
Proof.
  intros c c' [r | n] Hb Hle; simpl in *; lia.
Qed.

Ltac lookup_compute :=
  repeat (rewrite rlookup_cons_other by lia);
  rewrite rlookup_cons_same.

Ltac fresh_compute H :=
  repeat (apply fresh_rset_reg; [|lia]);
  eapply fresh_mono; [| exact H]; lia.

(* ---------- Emission / evaluation equation lemmas ---------- *)

Lemma emit_expr_lit_eq : forall xs counter n,
  emit_expr xs counter (ELit n) =
  if in_i32b n then ([], RLit n, counter)
  else (overflow_instrs counter OAdd (RLit i32_max) (RLit 1),
        RLit 0, (counter + 3)%nat).
Proof. reflexivity. Qed.

Lemma emit_expr_var_eq : forall xs counter x,
  emit_expr xs counter (EVar x) =
  ([ILoad counter x], RReg counter, S counter).
Proof. reflexivity. Qed.

Lemma emit_expr_add_eq : forall xs counter a b,
  emit_expr xs counter (EAdd a b) =
  match emit_expr xs counter a with (ia, oa, c1) =>
  match emit_expr xs c1 b with (ib, ob, c2) =>
    (ia ++ ib ++ overflow_instrs c2 OAdd oa ob,
     RReg (c2 + 1)%nat, (c2 + 3)%nat) end end.
Proof. reflexivity. Qed.

Lemma emit_expr_sub_eq : forall xs counter a b,
  emit_expr xs counter (ESub a b) =
  match emit_expr xs counter a with (ia, oa, c1) =>
  match emit_expr xs c1 b with (ib, ob, c2) =>
    (ia ++ ib ++ overflow_instrs c2 OSub oa ob,
     RReg (c2 + 1)%nat, (c2 + 3)%nat) end end.
Proof. reflexivity. Qed.

Lemma emit_expr_mul_eq : forall xs counter a b,
  emit_expr xs counter (EMul a b) =
  match emit_expr xs counter a with (ia, oa, c1) =>
  match emit_expr xs c1 b with (ib, ob, c2) =>
    (ia ++ ib ++ overflow_instrs c2 OMul oa ob,
     RReg (c2 + 1)%nat, (c2 + 3)%nat) end end.
Proof. reflexivity. Qed.

Lemma emit_expr_div_eq : forall xs counter a b,
  emit_expr xs counter (EDiv a b) =
  match emit_expr xs counter a with (ia, oa, c1) =>
  match emit_expr xs c1 b with (ib, ob, c2) =>
  match divrem_tail false c2 oa ob b with (tail, o, next) =>
    (ia ++ ib ++ tail, o, next) end end end.
Proof. reflexivity. Qed.

Lemma emit_expr_rem_eq : forall xs counter a b,
  emit_expr xs counter (ERem a b) =
  match emit_expr xs counter a with (ia, oa, c1) =>
  match emit_expr xs c1 b with (ib, ob, c2) =>
  match divrem_tail true c2 oa ob b with (tail, o, next) =>
    (ia ++ ib ++ tail, o, next) end end end.
Proof. reflexivity. Qed.

Lemma emit_expr_neg_eq : forall xs counter a,
  emit_expr xs counter (ENeg a) =
  match emit_expr xs counter a with (ia, oa, c1) =>
    (ia ++ overflow_instrs c1 OSub (RLit 0) oa,
     RReg (c1 + 1)%nat, (c1 + 3)%nat) end.
Proof. reflexivity. Qed.

Lemma eval_add_eq : forall store a b,
  eval store (EAdd a b) =
  match eval store a, eval store b with
  | Done (VInt x), Done (VInt y) => checked_add x y
  | Panic r, _ => Panic r
  | _, Panic r => Panic r
  | _, _ => Panic PTypeError end.
Proof. reflexivity. Qed.

Lemma eval_sub_eq : forall store a b,
  eval store (ESub a b) =
  match eval store a, eval store b with
  | Done (VInt x), Done (VInt y) => checked_sub x y
  | Panic r, _ => Panic r
  | _, Panic r => Panic r
  | _, _ => Panic PTypeError end.
Proof. reflexivity. Qed.

Lemma eval_mul_eq : forall store a b,
  eval store (EMul a b) =
  match eval store a, eval store b with
  | Done (VInt x), Done (VInt y) => checked_mul x y
  | Panic r, _ => Panic r
  | _, Panic r => Panic r
  | _, _ => Panic PTypeError end.
Proof. reflexivity. Qed.

Lemma eval_div_eq : forall store a b,
  eval store (EDiv a b) =
  match eval store a, eval store b with
  | Done (VInt x), Done (VInt y) => checked_div x y
  | Panic r, _ => Panic r
  | _, Panic r => Panic r
  | _, _ => Panic PTypeError end.
Proof. reflexivity. Qed.

Lemma eval_rem_eq : forall store a b,
  eval store (ERem a b) =
  match eval store a, eval store b with
  | Done (VInt x), Done (VInt y) => checked_rem x y
  | Panic r, _ => Panic r
  | _, Panic r => Panic r
  | _, _ => Panic PTypeError end.
Proof. reflexivity. Qed.

Lemma eval_neg_eq : forall store a,
  eval store (ENeg a) =
  match eval store a with
  | Done (VInt x) => checked_neg x
  | Panic r => Panic r
  | _ => Panic PTypeError end.
Proof. reflexivity. Qed.

Lemma eval_index_eq : forall store xs idx,
  eval store (EIndex xs idx) =
  match eval store idx with
  | Done (VInt x) => checked_index xs x
  | Panic r => Panic r
  | _ => Panic PTypeError end.
Proof. reflexivity. Qed.

(* ---------- Div/rem guards ---------- *)

Ltac lookup_compute_all :=
  repeat (rewrite rlookup_cons_other by lia);
  repeat rewrite rlookup_cons_same.

(* Guard sequence, division-by-zero branch taken. *)
Lemma divrem_guard_divzero : forall counter s b y rest,
  rval_eval s b = Some y -> y = 0 ->
  rexec s ([IIcmpEqLit counter b 0;
            IBranchPanic counter PDivByZero] ++ rest) =
  RPanic PDivByZero (rset_reg s counter (RVFlag true)).
Proof.
  intros counter s b y rest Hb ->.
  cbn [rexec app]. unfold rstep at 1. rewrite Hb.
  change (0 =? 0) with true. cbv iota.
  unfold rstep at 1. cbn [regs rset_reg]. lookup_compute.
  cbv iota. reflexivity.
Qed.

(* Guard sequence, division-overflow branch taken:
   dividend INT_MIN, divisor -1 (S3.3, incl. remainder). *)
Lemma divrem_guard_divoverflow : forall counter s a b rest,
  operand_bound counter a -> operand_bound counter b ->
  rval_eval s a = Some i32_min -> rval_eval s b = Some (-1) ->
  rexec s ([IIcmpEqLit counter b 0;
            IBranchPanic counter PDivByZero;
            IIcmpEqLit (counter + 1)%nat a i32_min;
            IIcmpEqLit (counter + 2)%nat b (-1);
            IAnd (counter + 3)%nat (counter + 1)%nat
                 (counter + 2)%nat;
            IBranchPanic (counter + 3)%nat PDivOverflow] ++ rest) =
  RPanic PDivOverflow
    (rset_reg (rset_reg (rset_reg (rset_reg s counter
                (RVFlag false))
                (counter + 1)%nat (RVFlag true))
                (counter + 2)%nat (RVFlag true))
                (counter + 3)%nat (RVFlag true)).
Proof.
  intros counter s a b rest Hba Hbb Ha Hb.
  assert (Hframe1 : reg_frame counter s
             (rset_reg s counter (RVFlag false))).
  { intros r Hr. cbn [regs rset_reg].
    rewrite rlookup_cons_other by lia. reflexivity. }
  assert (Hframe2 : reg_frame counter s
             (rset_reg (rset_reg s counter (RVFlag false))
                       (counter + 1)%nat (RVFlag true))).
  { intros r Hr. cbn [regs rset_reg].
    repeat (rewrite rlookup_cons_other by lia). reflexivity. }
  cbn [rexec app]. unfold rstep at 1. rewrite Hb.
  change (-1 =? 0) with false. cbv iota.
  unfold rstep at 1. cbn [regs rset_reg]. lookup_compute.
  cbv iota.
  unfold rstep at 1.
  rewrite (rval_eval_frame counter s _ a Hframe1 Hba), Ha.
  change (i32_min =? i32_min) with true. cbv iota.
  unfold rstep at 1.
  rewrite (rval_eval_frame counter s _ b Hframe2 Hbb), Hb.
  change (-1 =? -1) with true. cbv iota.
  unfold rstep at 1. cbn [regs rset_reg]. lookup_compute_all.
  cbn [andb]. cbv iota.
  unfold rstep at 1. cbn [regs rset_reg]. lookup_compute.
  cbv iota. reflexivity.
Qed.

(* Guard sequence, neither branch taken: execution reaches
   the sdiv/srem with guard flags in counter..counter+3. *)
Lemma divrem_guards_continue : forall counter s a b x y rest,
  operand_bound counter a -> operand_bound counter b ->
  rval_eval s a = Some x -> rval_eval s b = Some y ->
  (y =? 0) = false ->
  ((x =? i32_min) && (y =? -1)) = false ->
  rexec s ([IIcmpEqLit counter b 0;
            IBranchPanic counter PDivByZero;
            IIcmpEqLit (counter + 1)%nat a i32_min;
            IIcmpEqLit (counter + 2)%nat b (-1);
            IAnd (counter + 3)%nat (counter + 1)%nat
                 (counter + 2)%nat;
            IBranchPanic (counter + 3)%nat PDivOverflow] ++ rest) =
  rexec (rset_reg (rset_reg (rset_reg (rset_reg s counter
                    (RVFlag false))
                    (counter + 1)%nat (RVFlag (x =? i32_min)))
                    (counter + 2)%nat (RVFlag (y =? -1)))
                    (counter + 3)%nat (RVFlag false)) rest.
Proof.
  intros counter s a b x y rest Hba Hbb Ha Hb Hfz Hfboth.
  assert (Hframe1 : reg_frame counter s
             (rset_reg s counter (RVFlag false))).
  { intros r Hr. cbn [regs rset_reg].
    rewrite rlookup_cons_other by lia. reflexivity. }
  assert (Hframe2 : reg_frame counter s
             (rset_reg (rset_reg s counter (RVFlag false))
                       (counter + 1)%nat
                       (RVFlag (x =? i32_min)))).
  { intros r Hr. cbn [regs rset_reg].
    repeat (rewrite rlookup_cons_other by lia). reflexivity. }
  cbn [rexec app]. unfold rstep at 1. rewrite Hb, Hfz. cbv iota.
  unfold rstep at 1. cbn [regs rset_reg]. lookup_compute.
  cbv iota.
  unfold rstep at 1.
  rewrite (rval_eval_frame counter s _ a Hframe1 Hba), Ha.
  cbv iota.
  unfold rstep at 1.
  rewrite (rval_eval_frame counter s _ b Hframe2 Hbb), Hb.
  cbv iota.
  unfold rstep at 1. cbn [regs rset_reg]. lookup_compute_all.
  rewrite Hfboth. cbv iota.
  unfold rstep at 1. cbn [regs rset_reg]. lookup_compute.
  cbv iota. reflexivity.
Qed.

(* The div/rem tail against checked_div / checked_rem.
   With guards present the panic case of the final step is
   reached only through the guard branches above (for i32
   operands); with a literal divisor outside {0,-1} the
   guards are elided and the step itself is the check. *)
Lemma divrem_tail_sim : forall is_rem counter s a b bexpr x y,
  fresh counter s ->
  operand_bound counter a -> operand_bound counter b ->
  rval_eval s a = Some x -> rval_eval s b = Some y ->
  match divrem_tail is_rem counter a b bexpr with
  | (tail, o, next) =>
      expr_outcome_ok counter s o next tail
        (if is_rem then checked_rem x y else checked_div x y)
  end.
Proof.
  intros is_rem counter s a b bexpr x y
         Hfresh Hba Hbb Ha Hb.
  unfold divrem_tail. destruct (div_elided bexpr).
  - (* guards elided: bare sdiv/srem *)
    destruct is_rem; cbn beta iota.
    + destruct (checked_rem x y) as [[n | b0 | n0 | n0] | r]
        eqn:Ec; cbn [expr_outcome_ok].
      * exists (rset_reg s counter (RVInt n)).
        conj_split.
        -- cbn [rexec]. unfold rstep at 1.
           rewrite Ha, Hb, Ec. cbv iota. reflexivity.
        -- cbn [rval_eval regs rset_reg]. lookup_compute.
           reflexivity.
        -- simpl. lia.
        -- lia.
        -- fresh_compute Hfresh.
        -- intros r Hr. cbn [regs rset_reg].
           rewrite rlookup_cons_other by lia. reflexivity.
        -- reflexivity.
        -- reflexivity.
        -- reflexivity.
      * unfold checked_rem in Ec.
        destruct (Z.eq_dec y 0); [discriminate|].
        destruct (in_i32b (Z.quot x y)); discriminate.
      * unfold checked_rem in Ec.
        destruct (Z.eq_dec y 0); [discriminate|].
        destruct (in_i32b (Z.quot x y)); discriminate.
      * unfold checked_rem in Ec.
        destruct (Z.eq_dec y 0); [discriminate|].
        destruct (in_i32b (Z.quot x y)); discriminate.
      * exists s. conj_split.
        -- cbn [rexec]. unfold rstep at 1.
           rewrite Ha, Hb, Ec. cbv iota. reflexivity.
        -- reflexivity.
        -- reflexivity.
        -- reflexivity.
    + destruct (checked_div x y) as [[n | b0 | n0 | n0] | r]
        eqn:Ec; cbn [expr_outcome_ok].
      * exists (rset_reg s counter (RVInt n)).
        conj_split.
        -- cbn [rexec]. unfold rstep at 1.
           rewrite Ha, Hb, Ec. cbv iota. reflexivity.
        -- cbn [rval_eval regs rset_reg]. lookup_compute.
           reflexivity.
        -- simpl. lia.
        -- lia.
        -- fresh_compute Hfresh.
        -- intros r Hr. cbn [regs rset_reg].
           rewrite rlookup_cons_other by lia. reflexivity.
        -- reflexivity.
        -- reflexivity.
        -- reflexivity.
      * unfold checked_div in Ec.
        destruct (Z.eq_dec y 0); [discriminate|].
        destruct (in_i32b (Z.quot x y)); discriminate.
      * unfold checked_div in Ec.
        destruct (Z.eq_dec y 0); [discriminate|].
        destruct (in_i32b (Z.quot x y)); discriminate.
      * unfold checked_div in Ec.
        destruct (Z.eq_dec y 0); [discriminate|].
        destruct (in_i32b (Z.quot x y)); discriminate.
      * exists s. conj_split.
        -- cbn [rexec]. unfold rstep at 1.
           rewrite Ha, Hb, Ec. cbv iota. reflexivity.
        -- reflexivity.
        -- reflexivity.
        -- reflexivity.
  - (* guards present *)
    cbn beta iota.
    assert (Hboth : (x = i32_min /\ y = -1) \/
                    ((x =? i32_min) && (y =? -1)) = false).
    { destruct (x =? i32_min) eqn:Ex;
        destruct (y =? -1) eqn:Ey; simpl.
      - left. split; apply Z.eqb_eq; assumption.
      - right. reflexivity.
      - right. reflexivity.
      - right. reflexivity. }
    destruct (Z.eq_dec y 0) as [Hy0 | Hy0].
    + subst y. destruct is_rem;
        rewrite ?checked_rem_zero, ?checked_div_zero;
        cbn [expr_outcome_ok].
      * exists (rset_reg s counter (RVFlag true)).
        conj_split.
        -- change ([IIcmpEqLit counter b 0;
                    IBranchPanic counter PDivByZero;
                    IIcmpEqLit (counter + 1)%nat a i32_min;
                    IIcmpEqLit (counter + 2)%nat b (-1);
                    IAnd (counter + 3)%nat (counter + 1)%nat
                         (counter + 2)%nat;
                    IBranchPanic (counter + 3)%nat PDivOverflow;
                    ISrem (counter + 4)%nat a b])
             with ([IIcmpEqLit counter b 0;
                    IBranchPanic counter PDivByZero] ++
                   [IIcmpEqLit (counter + 1)%nat a i32_min;
                    IIcmpEqLit (counter + 2)%nat b (-1);
                    IAnd (counter + 3)%nat (counter + 1)%nat
                         (counter + 2)%nat;
                    IBranchPanic (counter + 3)%nat PDivOverflow;
                    ISrem (counter + 4)%nat a b]).
           apply divrem_guard_divzero with (y := 0);
             [exact Hb | reflexivity].
        -- reflexivity.
        -- reflexivity.
        -- reflexivity.
      * exists (rset_reg s counter (RVFlag true)).
        conj_split.
        -- change ([IIcmpEqLit counter b 0;
                    IBranchPanic counter PDivByZero;
                    IIcmpEqLit (counter + 1)%nat a i32_min;
                    IIcmpEqLit (counter + 2)%nat b (-1);
                    IAnd (counter + 3)%nat (counter + 1)%nat
                         (counter + 2)%nat;
                    IBranchPanic (counter + 3)%nat PDivOverflow;
                    ISdiv (counter + 4)%nat a b])
             with ([IIcmpEqLit counter b 0;
                    IBranchPanic counter PDivByZero] ++
                   [IIcmpEqLit (counter + 1)%nat a i32_min;
                    IIcmpEqLit (counter + 2)%nat b (-1);
                    IAnd (counter + 3)%nat (counter + 1)%nat
                         (counter + 2)%nat;
                    IBranchPanic (counter + 3)%nat PDivOverflow;
                    ISdiv (counter + 4)%nat a b]).
           apply divrem_guard_divzero with (y := 0);
             [exact Hb | reflexivity].
        -- reflexivity.
        -- reflexivity.
        -- reflexivity.
    + assert (Hfz : (y =? 0) = false)
        by (apply Z.eqb_neq; exact Hy0).
      destruct Hboth as [[Hx Hy] | Hfboth].
      * subst x y. destruct is_rem;
          rewrite ?rem_intmin_neg1, ?div_intmin_neg1;
          cbn [expr_outcome_ok].
        -- exists (rset_reg (rset_reg (rset_reg
                     (rset_reg s counter (RVFlag false))
                     (counter + 1)%nat (RVFlag true))
                     (counter + 2)%nat (RVFlag true))
                     (counter + 3)%nat (RVFlag true)).
           conj_split.
           ++ change ([IIcmpEqLit counter b 0;
                       IBranchPanic counter PDivByZero;
                       IIcmpEqLit (counter + 1)%nat a i32_min;
                       IIcmpEqLit (counter + 2)%nat b (-1);
                       IAnd (counter + 3)%nat (counter + 1)%nat
                            (counter + 2)%nat;
                       IBranchPanic (counter + 3)%nat
                         PDivOverflow;
                       ISrem (counter + 4)%nat a b])
                with ([IIcmpEqLit counter b 0;
                       IBranchPanic counter PDivByZero;
                       IIcmpEqLit (counter + 1)%nat a i32_min;
                       IIcmpEqLit (counter + 2)%nat b (-1);
                       IAnd (counter + 3)%nat (counter + 1)%nat
                            (counter + 2)%nat;
                       IBranchPanic (counter + 3)%nat
                         PDivOverflow] ++
                      [ISrem (counter + 4)%nat a b]).
              apply divrem_guard_divoverflow;
                assumption.
           ++ reflexivity.
           ++ reflexivity.
           ++ reflexivity.
        -- exists (rset_reg (rset_reg (rset_reg
                     (rset_reg s counter (RVFlag false))
                     (counter + 1)%nat (RVFlag true))
                     (counter + 2)%nat (RVFlag true))
                     (counter + 3)%nat (RVFlag true)).
           conj_split.
           ++ change ([IIcmpEqLit counter b 0;
                       IBranchPanic counter PDivByZero;
                       IIcmpEqLit (counter + 1)%nat a i32_min;
                       IIcmpEqLit (counter + 2)%nat b (-1);
                       IAnd (counter + 3)%nat (counter + 1)%nat
                            (counter + 2)%nat;
                       IBranchPanic (counter + 3)%nat
                         PDivOverflow;
                       ISdiv (counter + 4)%nat a b])
                with ([IIcmpEqLit counter b 0;
                       IBranchPanic counter PDivByZero;
                       IIcmpEqLit (counter + 1)%nat a i32_min;
                       IIcmpEqLit (counter + 2)%nat b (-1);
                       IAnd (counter + 3)%nat (counter + 1)%nat
                            (counter + 2)%nat;
                       IBranchPanic (counter + 3)%nat
                         PDivOverflow] ++
                      [ISdiv (counter + 4)%nat a b]).
              apply divrem_guard_divoverflow;
                assumption.
           ++ reflexivity.
           ++ reflexivity.
           ++ reflexivity.
      * (* guards pass; final step is the checked op *)
        set (sg := rset_reg (rset_reg (rset_reg
                     (rset_reg s counter (RVFlag false))
                     (counter + 1)%nat (RVFlag (x =? i32_min)))
                     (counter + 2)%nat (RVFlag (y =? -1)))
                     (counter + 3)%nat (RVFlag false)).
        assert (Hframeg : reg_frame counter s sg).
        { intros r Hr. unfold sg. cbn [regs rset_reg].
          repeat (rewrite rlookup_cons_other by lia).
          reflexivity. }
        assert (Hag : rval_eval sg a = Some x).
        { rewrite (rval_eval_frame counter s sg a
                     Hframeg Hba). exact Ha. }
        assert (Hbg : rval_eval sg b = Some y).
        { rewrite (rval_eval_frame counter s sg b
                     Hframeg Hbb). exact Hb. }
        destruct is_rem.
        -- destruct (checked_rem x y)
             as [[n | b0 | n0 | n0] | r] eqn:Ec;
             cbn [expr_outcome_ok].
           ++ exists (rset_reg sg (counter + 4)%nat (RVInt n)).
              conj_split.
              ** change ([IIcmpEqLit counter b 0;
                          IBranchPanic counter PDivByZero;
                          IIcmpEqLit (counter + 1)%nat a i32_min;
                          IIcmpEqLit (counter + 2)%nat b (-1);
                          IAnd (counter + 3)%nat
                               (counter + 1)%nat
                               (counter + 2)%nat;
                          IBranchPanic (counter + 3)%nat
                            PDivOverflow;
                          ISrem (counter + 4)%nat a b])
                   with ([IIcmpEqLit counter b 0;
                          IBranchPanic counter PDivByZero;
                          IIcmpEqLit (counter + 1)%nat
                            a i32_min;
                          IIcmpEqLit (counter + 2)%nat b (-1);
                          IAnd (counter + 3)%nat
                               (counter + 1)%nat
                               (counter + 2)%nat;
                          IBranchPanic (counter + 3)%nat
                            PDivOverflow] ++
                         [ISrem (counter + 4)%nat a b]).
                 rewrite (divrem_guards_continue counter s a b
                            x y [ISrem (counter + 4)%nat a b]
                            Hba Hbb Ha Hb Hfz Hfboth).
                 fold sg. cbn [rexec]. unfold rstep at 1.
                 rewrite Hag, Hbg, Ec. cbv iota. reflexivity.
              ** cbn [rval_eval regs rset_reg]. lookup_compute.
                 reflexivity.
              ** simpl. lia.
              ** lia.
              ** unfold sg. fresh_compute Hfresh.
              ** intros r Hr. unfold sg. cbn [regs rset_reg].
                 repeat (rewrite rlookup_cons_other by lia).
                 reflexivity.
              ** reflexivity.
              ** reflexivity.
              ** reflexivity.
           ++ unfold checked_rem in Ec.
              destruct (Z.eq_dec y 0); [discriminate|].
              destruct (in_i32b (Z.quot x y)); discriminate.
           ++ unfold checked_rem in Ec.
              destruct (Z.eq_dec y 0); [discriminate|].
              destruct (in_i32b (Z.quot x y)); discriminate.
           ++ unfold checked_rem in Ec.
              destruct (Z.eq_dec y 0); [discriminate|].
              destruct (in_i32b (Z.quot x y)); discriminate.
           ++ exists sg. conj_split.
              ** change ([IIcmpEqLit counter b 0;
                          IBranchPanic counter PDivByZero;
                          IIcmpEqLit (counter + 1)%nat a i32_min;
                          IIcmpEqLit (counter + 2)%nat b (-1);
                          IAnd (counter + 3)%nat
                               (counter + 1)%nat
                               (counter + 2)%nat;
                          IBranchPanic (counter + 3)%nat
                            PDivOverflow;
                          ISrem (counter + 4)%nat a b])
                   with ([IIcmpEqLit counter b 0;
                          IBranchPanic counter PDivByZero;
                          IIcmpEqLit (counter + 1)%nat
                            a i32_min;
                          IIcmpEqLit (counter + 2)%nat b (-1);
                          IAnd (counter + 3)%nat
                               (counter + 1)%nat
                               (counter + 2)%nat;
                          IBranchPanic (counter + 3)%nat
                            PDivOverflow] ++
                         [ISrem (counter + 4)%nat a b]).
                 rewrite (divrem_guards_continue counter s a b
                            x y [ISrem (counter + 4)%nat a b]
                            Hba Hbb Ha Hb Hfz Hfboth).
                 fold sg. cbn [rexec]. unfold rstep at 1.
                 rewrite Hag, Hbg, Ec. cbv iota. reflexivity.
              ** reflexivity.
              ** reflexivity.
              ** reflexivity.
        -- destruct (checked_div x y)
             as [[n | b0 | n0 | n0] | r] eqn:Ec;
             cbn [expr_outcome_ok].
           ++ exists (rset_reg sg (counter + 4)%nat (RVInt n)).
              conj_split.
              ** change ([IIcmpEqLit counter b 0;
                          IBranchPanic counter PDivByZero;
                          IIcmpEqLit (counter + 1)%nat a i32_min;
                          IIcmpEqLit (counter + 2)%nat b (-1);
                          IAnd (counter + 3)%nat
                               (counter + 1)%nat
                               (counter + 2)%nat;
                          IBranchPanic (counter + 3)%nat
                            PDivOverflow;
                          ISdiv (counter + 4)%nat a b])
                   with ([IIcmpEqLit counter b 0;
                          IBranchPanic counter PDivByZero;
                          IIcmpEqLit (counter + 1)%nat
                            a i32_min;
                          IIcmpEqLit (counter + 2)%nat b (-1);
                          IAnd (counter + 3)%nat
                               (counter + 1)%nat
                               (counter + 2)%nat;
                          IBranchPanic (counter + 3)%nat
                            PDivOverflow] ++
                         [ISdiv (counter + 4)%nat a b]).
                 rewrite (divrem_guards_continue counter s a b
                            x y [ISdiv (counter + 4)%nat a b]
                            Hba Hbb Ha Hb Hfz Hfboth).
                 fold sg. cbn [rexec]. unfold rstep at 1.
                 rewrite Hag, Hbg, Ec. cbv iota. reflexivity.
              ** cbn [rval_eval regs rset_reg]. lookup_compute.
                 reflexivity.
              ** simpl. lia.
              ** lia.
              ** unfold sg. fresh_compute Hfresh.
              ** intros r Hr. unfold sg. cbn [regs rset_reg].
                 repeat (rewrite rlookup_cons_other by lia).
                 reflexivity.
              ** reflexivity.
              ** reflexivity.
              ** reflexivity.
           ++ unfold checked_div in Ec.
              destruct (Z.eq_dec y 0); [discriminate|].
              destruct (in_i32b (Z.quot x y)); discriminate.
           ++ unfold checked_div in Ec.
              destruct (Z.eq_dec y 0); [discriminate|].
              destruct (in_i32b (Z.quot x y)); discriminate.
           ++ unfold checked_div in Ec.
              destruct (Z.eq_dec y 0); [discriminate|].
              destruct (in_i32b (Z.quot x y)); discriminate.
           ++ exists sg. conj_split.
              ** change ([IIcmpEqLit counter b 0;
                          IBranchPanic counter PDivByZero;
                          IIcmpEqLit (counter + 1)%nat a i32_min;
                          IIcmpEqLit (counter + 2)%nat b (-1);
                          IAnd (counter + 3)%nat
                               (counter + 1)%nat
                               (counter + 2)%nat;
                          IBranchPanic (counter + 3)%nat
                            PDivOverflow;
                          ISdiv (counter + 4)%nat a b])
                   with ([IIcmpEqLit counter b 0;
                          IBranchPanic counter PDivByZero;
                          IIcmpEqLit (counter + 1)%nat
                            a i32_min;
                          IIcmpEqLit (counter + 2)%nat b (-1);
                          IAnd (counter + 3)%nat
                               (counter + 1)%nat
                               (counter + 2)%nat;
                          IBranchPanic (counter + 3)%nat
                            PDivOverflow] ++
                         [ISdiv (counter + 4)%nat a b]).
                 rewrite (divrem_guards_continue counter s a b
                            x y [ISdiv (counter + 4)%nat a b]
                            Hba Hbb Ha Hb Hfz Hfboth).
                 fold sg. cbn [rexec]. unfold rstep at 1.
                 rewrite Hag, Hbg, Ec. cbv iota. reflexivity.
              ** reflexivity.
              ** reflexivity.
              ** reflexivity.
Qed.

(* ---------- Binop combination ---------- *)

Lemma binop_overflow_sim : forall xs a b counter s store op,
  ExprSim xs a -> ExprSim xs b ->
  fragment_expr xs a = true -> fragment_expr xs b = true ->
  rel_state xs store s -> fresh counter s ->
  match emit_expr xs counter a with (ia, oa, c1) =>
  match emit_expr xs c1 b with (ib, ob, c2) =>
    expr_outcome_ok counter s (RReg (c2 + 1)%nat) (c2 + 3)%nat
      (ia ++ ib ++ overflow_instrs c2 op oa ob)
      (match eval store a, eval store b with
       | Done (VInt x), Done (VInt y) =>
           checked_bin (arith_eval op) x y
       | Panic r, _ => Panic r
       | _, Panic r => Panic r
       | _, _ => Panic PTypeError end)
  end end.
Proof.
  intros xs a b counter s store op IHa IHb Hfa Hfb Hrel Hfresh.
  destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
  destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:Eb.
  cbn beta iota.
  specialize (IHa counter s store Hfa Hrel Hfresh).
  rewrite Ea in IHa. cbn beta iota in IHa.
  destruct (eval store a) as [[x | b0 | n0 | n0] | r] eqn:Eva;
    cbn [expr_outcome_ok] in IHa.
  - destruct IHa as [s1 [Hia [Hoa [Hbounda [Hc1
      [Hfresh1 [Hframe1 [Hslots1 [Harrays1 Htrace1]]]]]]]]].
    assert (Hrel1 : rel_state xs store s1)
      by (eapply rel_state_preserved;
          [exact Hrel | exact Hslots1 | exact Harrays1]).
    specialize (IHb c1 s1 store Hfb Hrel1 Hfresh1).
    rewrite Eb in IHb. cbn beta iota in IHb.
    destruct (eval store b) as [[y | b1 | n1 | n1] | r2] eqn:Evb;
      cbn [expr_outcome_ok] in IHb;
      cbn beta iota.
    + destruct IHb as [s2 [Hib [Hob [Hboundb [Hc2
        [Hfresh2 [Hframe2 [Hslots2 [Harrays2 Htrace2]]]]]]]]].
      assert (Hoa2 : rval_eval s2 oa = Some x).
      { rewrite (rval_eval_frame c1 s1 s2 oa Hframe2 Hbounda).
        exact Hoa. }
      pose proof (overflow_seq_sim c2 s2 op oa ob x y
                    Hfresh2 Hoa2 Hob) as Htail.
      destruct (checked_bin (arith_eval op) x y)
        as [[n | b2 | n2 | n2] | r3] eqn:Ec;
        cbn [expr_outcome_ok] in Htail |- *.
      * destruct Htail as [s3 [Htail [Hval [Hbound [Hc3
          [Hfresh3 [Hframe3 [Hslots3 [Harrays3 Htrace3]]]]]]]]].
        exists s3. conj_split.
        -- rewrite rexec_append, Hia, rexec_append, Hib.
           exact Htail.
        -- exact Hval.
        -- exact Hbound.
        -- lia.
        -- exact Hfresh3.
        -- apply (reg_frame_trans counter s s1 s3 Hframe1).
           apply (reg_frame_trans counter s1 s2 s3).
           ++ apply (reg_frame_mono c1 counter s1 s2);
                [lia | exact Hframe2].
           ++ apply (reg_frame_mono c2 counter s2 s3);
                [lia | exact Hframe3].
        -- rewrite Hslots3, Hslots2, Hslots1. reflexivity.
        -- rewrite Harrays3, Harrays2, Harrays1. reflexivity.
        -- rewrite Htrace3, Htrace2, Htrace1. reflexivity.
      * destruct Htail.
      * destruct Htail.
      * destruct Htail.
      * destruct Htail as [sp [Htail [Htrace [Hslots Harrays]]]].
        exists sp. conj_split.
        -- rewrite rexec_append, Hia, rexec_append, Hib.
           exact Htail.
        -- rewrite Htrace, Htrace2, Htrace1. reflexivity.
        -- rewrite Hslots, Hslots2, Hslots1. reflexivity.
        -- rewrite Harrays, Harrays2, Harrays1. reflexivity.
    + destruct IHb.
    + destruct IHb.
    + destruct IHb.
    + destruct IHb as [sp [Hib [Htrace [Hslots Harrays]]]].
      cbn [expr_outcome_ok]. exists sp. conj_split.
      * rewrite rexec_append, Hia, rexec_append, Hib.
        reflexivity.
      * rewrite Htrace, Htrace1. reflexivity.
      * rewrite Hslots, Hslots1. reflexivity.
      * rewrite Harrays, Harrays1. reflexivity.
  - destruct IHa.
  - destruct IHa.
  - destruct IHa.
  - destruct IHa as [sp [Hia [Htrace [Hslots Harrays]]]].
    destruct (eval store b) as [[y | b1 | n1 | n1] | r2];
      cbn beta iota; cbn [expr_outcome_ok];
      exists sp; conj_split.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
Qed.

Lemma binop_divrem_sim : forall xs a b counter s store is_rem,
  ExprSim xs a -> ExprSim xs b ->
  fragment_expr xs a = true -> fragment_expr xs b = true ->
  rel_state xs store s -> fresh counter s ->
  match emit_expr xs counter a with (ia, oa, c1) =>
  match emit_expr xs c1 b with (ib, ob, c2) =>
  match divrem_tail is_rem c2 oa ob b with (tail, o, next) =>
    expr_outcome_ok counter s o next (ia ++ ib ++ tail)
      (match eval store a, eval store b with
       | Done (VInt x), Done (VInt y) =>
           if is_rem then checked_rem x y else checked_div x y
       | Panic r, _ => Panic r
       | _, Panic r => Panic r
       | _, _ => Panic PTypeError end)
  end end end.
Proof.
  intros xs a b counter s store is_rem IHa IHb Hfa Hfb
         Hrel Hfresh.
  destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
  destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:Eb.
  destruct (divrem_tail is_rem c2 oa ob b)
    as [[tail o] next] eqn:Etail.
  cbn beta iota.
  specialize (IHa counter s store Hfa Hrel Hfresh).
  rewrite Ea in IHa. cbn beta iota in IHa.
  destruct (eval store a) as [[x | b0 | n0 | n0] | r] eqn:Eva;
    cbn [expr_outcome_ok] in IHa.
  - destruct IHa as [s1 [Hia [Hoa [Hbounda [Hc1
      [Hfresh1 [Hframe1 [Hslots1 [Harrays1 Htrace1]]]]]]]]].
    assert (Hrel1 : rel_state xs store s1)
      by (eapply rel_state_preserved;
          [exact Hrel | exact Hslots1 | exact Harrays1]).
    specialize (IHb c1 s1 store Hfb Hrel1 Hfresh1).
    rewrite Eb in IHb. cbn beta iota in IHb.
    destruct (eval store b) as [[y | b1 | n1 | n1] | r2] eqn:Evb;
      cbn [expr_outcome_ok] in IHb;
      cbn beta iota.
    + destruct IHb as [s2 [Hib [Hob [Hboundb [Hc2
        [Hfresh2 [Hframe2 [Hslots2 [Harrays2 Htrace2]]]]]]]]].
      assert (Hoa2 : rval_eval s2 oa = Some x).
      { rewrite (rval_eval_frame c1 s1 s2 oa Hframe2 Hbounda).
        exact Hoa. }
      assert (Hbounda2 : operand_bound c2 oa)
        by (eapply operand_bound_mono;
            [exact Hbounda | lia]).
      pose proof (divrem_tail_sim is_rem c2 s2 oa ob b x y
                    Hfresh2 Hbounda2 Hboundb Hoa2 Hob) as Htail.
      rewrite Etail in Htail. cbn beta iota in Htail.
      destruct (if is_rem then checked_rem x y
                else checked_div x y)
        as [[n | b2 | n2 | n2] | r3] eqn:Ec;
        cbn [expr_outcome_ok] in Htail |- *.
      * destruct Htail as [s3 [Htail [Hval [Hbound [Hc3
          [Hfresh3 [Hframe3 [Hslots3 [Harrays3 Htrace3]]]]]]]]].
        exists s3. conj_split.
        -- rewrite rexec_append, Hia, rexec_append, Hib.
           exact Htail.
        -- exact Hval.
        -- exact Hbound.
        -- lia.
        -- exact Hfresh3.
        -- apply (reg_frame_trans counter s s1 s3 Hframe1).
           apply (reg_frame_trans counter s1 s2 s3).
           ++ apply (reg_frame_mono c1 counter s1 s2);
                [lia | exact Hframe2].
           ++ apply (reg_frame_mono c2 counter s2 s3);
                [lia | exact Hframe3].
        -- rewrite Hslots3, Hslots2, Hslots1. reflexivity.
        -- rewrite Harrays3, Harrays2, Harrays1. reflexivity.
        -- rewrite Htrace3, Htrace2, Htrace1. reflexivity.
      * destruct Htail.
      * destruct Htail.
      * destruct Htail.
      * destruct Htail as [sp [Htail [Htrace [Hslots Harrays]]]].
        exists sp. conj_split.
        -- rewrite rexec_append, Hia, rexec_append, Hib.
           exact Htail.
        -- rewrite Htrace, Htrace2, Htrace1. reflexivity.
        -- rewrite Hslots, Hslots2, Hslots1. reflexivity.
        -- rewrite Harrays, Harrays2, Harrays1. reflexivity.
    + destruct IHb.
    + destruct IHb.
    + destruct IHb.
    + destruct IHb as [sp [Hib [Htrace [Hslots Harrays]]]].
      cbn [expr_outcome_ok]. exists sp. conj_split.
      * rewrite rexec_append, Hia, rexec_append, Hib.
        reflexivity.
      * rewrite Htrace, Htrace1. reflexivity.
      * rewrite Hslots, Hslots1. reflexivity.
      * rewrite Harrays, Harrays1. reflexivity.
  - destruct IHa.
  - destruct IHa.
  - destruct IHa.
  - destruct IHa as [sp [Hia [Htrace [Hslots Harrays]]]].
    destruct (eval store b) as [[y | b1 | n1 | n1] | r2];
      cbn beta iota; cbn [expr_outcome_ok];
      exists sp; conj_split.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
Qed.

(* ---------- Literal / variable / negation ---------- *)

Lemma lit_sim : forall xs n, ExprSim xs (ELit n).
Proof.
  intros xs n counter s store _ Hrel Hfresh.
  rewrite emit_expr_lit_eq.
  change (eval store (ELit n))
    with (if in_i32b n then Done (VInt n) else Panic POverflow).
  destruct (in_i32b n); cbn beta iota; cbn [expr_outcome_ok].
  - exists s. conj_split.
    + reflexivity.
    + reflexivity.
    + exact I.
    + lia.
    + exact Hfresh.
    + apply reg_frame_refl.
    + reflexivity.
    + reflexivity.
    + reflexivity.
  - pose proof (overflow_seq_sim counter s OAdd
                  (RLit i32_max) (RLit 1) i32_max 1
                  Hfresh eq_refl eq_refl) as Htail.
    change (checked_bin (arith_eval OAdd) i32_max 1)
      with (Panic POverflow) in Htail.
    cbn [expr_outcome_ok] in Htail.
    destruct Htail as [sp [Hexec [Htrace [Hslots Harrays]]]].
    exists sp. conj_split; assumption.
Qed.

Lemma var_sim : forall xs x, ExprSim xs (EVar x).
Proof.
  intros xs x counter s store _ [Hslots Harrays] Hfresh.
  rewrite emit_expr_var_eq. cbn beta iota.
  change (eval store (EVar x))
    with (match lookup store x with
          | Some (v, st) => if readable st then Done v
                            else Panic PUseAfterMove
          | None => Panic PTypeError end).
  destruct (Hslots x) as [[Hlookup Hslot] |
                          [n [Hlookup Hslot]]];
    rewrite Hlookup; cbn beta iota; cbn [expr_outcome_ok].
  - exists s. conj_split.
    + cbn [rexec]. unfold rstep at 1. rewrite Hslot.
      cbv iota. reflexivity.
    + reflexivity.
    + reflexivity.
    + reflexivity.
  - cbn [readable]. cbn [expr_outcome_ok].
    exists (rset_reg s counter (RVInt n)).
    conj_split.
    + cbn [rexec]. unfold rstep at 1. rewrite Hslot.
      cbv iota. reflexivity.
    + cbn [rval_eval regs rset_reg]. lookup_compute.
      reflexivity.
    + simpl. lia.
    + lia.
    + fresh_compute Hfresh.
    + intros r Hr. cbn [regs rset_reg].
      rewrite rlookup_cons_other by lia. reflexivity.
    + reflexivity.
    + reflexivity.
    + reflexivity.
Qed.

Lemma neg_sim : forall xs a,
  ExprSim xs a -> forall counter s store,
  fragment_expr xs a = true -> rel_state xs store s ->
  fresh counter s ->
  let '(instrs, o, next) := emit_expr xs counter (ENeg a) in
  expr_outcome_ok counter s o next instrs (eval store (ENeg a)).
Proof.
  intros xs a IHa counter s store Hfrag Hrel Hfresh.
  rewrite emit_expr_neg_eq, eval_neg_eq.
  specialize (IHa counter s store Hfrag Hrel Hfresh).
  destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
  cbn beta iota in IHa |- *.
  destruct (eval store a) as [[x | b0 | n0 | n0] | r] eqn:Eva;
    cbn [expr_outcome_ok] in IHa.
  - destruct IHa as [s1 [Hia [Hoa [Hbounda [Hc1
      [Hfresh1 [Hframe1 [Hslots1 [Harrays1 Htrace1]]]]]]]]].
    pose proof (overflow_seq_sim c1 s1 OSub (RLit 0) oa 0 x
                  Hfresh1 eq_refl Hoa) as Htail.
    assert (Hchecked : checked_bin (arith_eval OSub) 0 x =
                        checked_neg x).
    { unfold arith_eval, checked_bin, checked_neg.
      replace (0 - x) with (- x) by ring. reflexivity. }
    rewrite Hchecked in Htail.
    destruct (checked_neg x) as [[n | b1 | n1 | n1] | r2] eqn:Ec;
      cbn [expr_outcome_ok] in Htail |- *.
    + destruct Htail as [s2 [Htail [Hval [Hbound [Hc2
        [Hfresh2 [Hframe2 [Hslots2 [Harrays2 Htrace2]]]]]]]]].
      exists s2. conj_split.
      * rewrite rexec_append, Hia. exact Htail.
      * exact Hval.
      * exact Hbound.
      * lia.
      * exact Hfresh2.
      * apply (reg_frame_trans counter s s1 s2 Hframe1).
        apply (reg_frame_mono c1 counter s1 s2);
          [lia | exact Hframe2].
      * rewrite Hslots2, Hslots1. reflexivity.
      * rewrite Harrays2, Harrays1. reflexivity.
      * rewrite Htrace2, Htrace1. reflexivity.
    + destruct Htail.
    + destruct Htail.
    + destruct Htail.
    + destruct Htail as [sp [Htail [Htrace [Hslots Harrays]]]].
      exists sp. conj_split.
      * rewrite rexec_append, Hia. exact Htail.
      * rewrite Htrace, Htrace1. reflexivity.
      * rewrite Hslots, Hslots1. reflexivity.
      * rewrite Harrays, Harrays1. reflexivity.
  - destruct IHa.
  - destruct IHa.
  - destruct IHa.
  - destruct IHa as [sp [Hia [Htrace [Hslots Harrays]]]].
    cbn [expr_outcome_ok]. exists sp. conj_split.
    + rewrite rexec_append, Hia. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
Qed.

(* ---------- Indexing ---------- *)

Lemma emit_expr_index_lit_eq : forall xs ys counter n,
  emit_expr xs counter (EIndex ys (ELit n)) =
  if in_i32b n then
    if (0 <=? n) && (n <? Z.of_nat (length ys)) then
      ([IArrayLoad counter (counter + 1)%nat array_slot (RLit n)],
       RReg (counter + 1)%nat, (counter + 2)%nat)
    else
      ([IIcmpUgeLit counter (RLit n) (Z.of_nat (length ys));
        IBranchPanic counter PIndexOutOfBounds;
        IArrayLoad (counter + 1)%nat (counter + 2)%nat
          array_slot (RLit n)],
       RReg (counter + 2)%nat, (counter + 3)%nat)
  else
    (overflow_instrs counter OAdd (RLit i32_max) (RLit 1) ++
     [IArrayLoad (counter + 3)%nat (counter + 4)%nat
        array_slot (RLit 0)],
     RReg (counter + 4)%nat, (counter + 5)%nat).
Proof. reflexivity. Qed.

(* A bare gep+load, in range: the elided-check form.
   R4 connection: bounds_elision_safe /
   elided_index_correct_under_precondition say the checked
   form is exactly this nth read under 0<=x<length. *)
Lemma array_load_sim : forall xs counter gep r next s a x,
  rlookup (arrays s) array_slot =
    match xs with [] => None | _ :: _ => Some xs end ->
  fresh next s ->
  (counter <= gep)%nat -> (counter <= r)%nat ->
  (gep < next)%nat -> (r < next)%nat -> gep <> r ->
  rval_eval s a = Some x ->
  0 <= x < Z.of_nat (length xs) ->
  expr_outcome_ok counter s (RReg r) next
    [IArrayLoad gep r array_slot a]
    (Done (VInt (nth (Z.to_nat x) xs 0))).
Proof.
  intros xs counter gep r next s a x Harrays Hfresh
         Hgep Hr Hgepnext Hrnext Hneq Ha Hrange.
  destruct xs as [|n0 rest].
  - simpl in Hrange. lia.
  - cbn [expr_outcome_ok].
    exists (rset_reg (rset_reg s gep (RVInt x)) r
              (RVInt (nth (Z.to_nat x) (n0 :: rest) 0))).
    conj_split.
    + cbn [rexec]. unfold rstep at 1. rewrite Ha, Harrays.
      cbv iota. reflexivity.
    + cbn [rval_eval regs rset_reg]. lookup_compute.
      reflexivity.
    + simpl. exact Hrnext.
    + lia.
    + fresh_compute Hfresh.
    + intros r0 Hr0. cbn [regs rset_reg].
      repeat (rewrite rlookup_cons_other by lia).
      reflexivity.
    + reflexivity.
    + reflexivity.
    + reflexivity.
Qed.

Lemma index_lit_sim : forall xs n counter s store,
  rel_state xs store s -> fresh counter s ->
  let '(instrs, o, next) :=
    emit_expr xs counter (EIndex xs (ELit n)) in
  expr_outcome_ok counter s o next instrs
    (eval store (EIndex xs (ELit n))).
Proof.
  intros xs n counter s store [Hslots Harrays] Hfresh.
  rewrite emit_expr_index_lit_eq, eval_index_eq.
  change (eval store (ELit n))
    with (if in_i32b n then Done (VInt n) else Panic POverflow).
  destruct (in_i32b n); cbn beta iota.
  - destruct ((0 <=? n) && (n <? Z.of_nat (length xs)))
      eqn:Er; cbn beta iota.
    + assert (Hrange : 0 <= n < Z.of_nat (length xs)).
      { apply andb_true_iff in Er. destruct Er as [E1 E2].
        split; [apply Z.leb_le | apply Z.ltb_lt]; assumption. }
      rewrite checked_index_in_range by exact Hrange.
      exact (array_load_sim xs counter counter
               (counter + 1)%nat (counter + 2)%nat s
               (RLit n) n Harrays
               (fresh_mono counter (counter + 2)%nat s
                  ltac:(lia) Hfresh)
               ltac:(lia) ltac:(lia) ltac:(lia) ltac:(lia)
               ltac:(lia) eq_refl Hrange).
    + assert (Hrange : ~ (0 <= n < Z.of_nat (length xs))).
      { intros [H1 H2].
        assert (Hb : ((0 <=? n) &&
                      (n <? Z.of_nat (length xs))) = true).
        { apply andb_true_iff. split;
            [apply Z.leb_le | apply Z.ltb_lt]; assumption. }
        rewrite Hb in Er. discriminate. }
      rewrite checked_index_out_of_range by exact Hrange.
      cbn [expr_outcome_ok].
      exists (rset_reg s counter (RVFlag true)).
      conj_split.
      * cbn [rexec]. unfold rstep at 1. cbn [rval_eval].
        rewrite Er. cbn [negb]. cbv iota.
        unfold rstep at 1. cbn [regs rset_reg].
        lookup_compute. cbv iota. reflexivity.
      * reflexivity.
      * reflexivity.
      * reflexivity.
  - cbn [expr_outcome_ok].
    pose proof (overflow_seq_sim counter s OAdd
                  (RLit i32_max) (RLit 1) i32_max 1
                  Hfresh eq_refl eq_refl) as Htail.
    change (checked_bin (arith_eval OAdd) i32_max 1)
      with (Panic POverflow) in Htail.
    cbn [expr_outcome_ok] in Htail.
    destruct Htail as [sp [Hexec [Htrace [Hslots2 Harrays2]]]].
    exists sp. conj_split.
    + rewrite rexec_append, Hexec. reflexivity.
    + exact Htrace.
    + exact Hslots2.
    + exact Harrays2.
Qed.

Lemma index_nonlit_sim : forall xs idx counter s store,
  ExprSim xs idx -> fragment_expr xs idx = true ->
  rel_state xs store s -> fresh counter s ->
  (match idx with ELit _ => False | _ => True end) ->
  let '(instrs, o, next) :=
    emit_expr xs counter (EIndex xs idx) in
  expr_outcome_ok counter s o next instrs
    (eval store (EIndex xs idx)).
Proof.
  intros xs idx counter s store IHidx Hfrag Hrel Hfresh Hnonlit.
  rewrite emit_expr_index_nonlit_eq by exact Hnonlit.
  rewrite eval_index_eq.
  specialize (IHidx counter s store Hfrag Hrel Hfresh).
  destruct (emit_expr xs counter idx) as [[ii oi] c1] eqn:Eidx.
  cbn beta iota in IHidx |- *.
  destruct (eval store idx) as [[x | b0 | n0 | n0] | r] eqn:Evi;
    cbn [expr_outcome_ok] in IHidx.
  - destruct IHidx as [s1 [Hii [Hoi [Hbound [Hc1
      [Hfresh1 [Hframe1 [Hslots1 [Harrays1 Htrace1]]]]]]]]].
    destruct Hrel as [Hslots Harrays].
    destruct ((0 <=? x) && (x <? Z.of_nat (length xs)))
      eqn:Er.
    + assert (Hrange : 0 <= x < Z.of_nat (length xs)).
      { apply andb_true_iff in Er. destruct Er as [E1 E2].
        split; [apply Z.leb_le | apply Z.ltb_lt]; assumption. }
      rewrite checked_index_in_range by exact Hrange.
      destruct xs as [|n0 rest].
      * simpl in Hrange. lia.
      * cbn [expr_outcome_ok].
        exists (rset_reg (rset_reg (rset_reg
                  (rset_reg s1 c1 (RVInt x))
                  (c1 + 1)%nat (RVFlag false))
                  (c1 + 2)%nat (RVInt x))
                  (c1 + 3)%nat
                  (RVInt (nth (Z.to_nat x) (n0 :: rest) 0))).
        conj_split.
        -- rewrite rexec_append, Hii. cbn [rexec app].
           unfold rstep at 1. rewrite Hoi. cbv iota.
           unfold rstep at 1.
           cbn [rval_eval regs rset_reg]. lookup_compute.
           rewrite Er. cbn [negb]. cbv iota.
           unfold rstep at 1. cbn [regs rset_reg].
           lookup_compute. cbv iota.
           unfold rstep at 1.
           cbn [rval_eval regs rset_reg]. lookup_compute.
           cbn [arrays rset_reg]. rewrite Harrays1, Harrays.
           cbv iota. reflexivity.
        -- cbn [rval_eval regs rset_reg]. lookup_compute.
           reflexivity.
        -- simpl. lia.
        -- lia.
        -- fresh_compute Hfresh1.
        -- intros r0 Hr0. cbn [regs rset_reg].
           repeat (rewrite rlookup_cons_other by lia).
           apply Hframe1. exact Hr0.
        -- exact Hslots1.
        -- exact Harrays1.
        -- exact Htrace1.
    + assert (Hrange : ~ (0 <= x < Z.of_nat (length xs))).
      { intros [H1 H2].
        assert (Hb : ((0 <=? x) &&
                      (x <? Z.of_nat (length xs))) = true).
        { apply andb_true_iff. split;
            [apply Z.leb_le | apply Z.ltb_lt]; assumption. }
        rewrite Hb in Er. discriminate. }
      rewrite checked_index_out_of_range by exact Hrange.
      cbn [expr_outcome_ok].
      exists (rset_reg (rset_reg s1 c1 (RVInt x))
                (c1 + 1)%nat (RVFlag true)).
      conj_split.
      * rewrite rexec_append, Hii. cbn [rexec app].
        unfold rstep at 1. rewrite Hoi. cbv iota.
        unfold rstep at 1.
        cbn [rval_eval regs rset_reg]. lookup_compute.
        rewrite Er. cbn [negb]. cbv iota.
        unfold rstep at 1. cbn [regs rset_reg].
        lookup_compute. cbv iota. reflexivity.
      * exact Htrace1.
      * exact Hslots1.
      * exact Harrays1.
  - destruct IHidx.
  - destruct IHidx.
  - destruct IHidx.
  - destruct IHidx as [sp [Hii [Htrace [Hslots Harrays]]]].
    cbn [expr_outcome_ok]. exists sp. conj_split.
    + rewrite rexec_append, Hii. reflexivity.
    + exact Htrace.
    + exact Hslots.
    + exact Harrays.
Qed.

(* Expression simulation for the whole fragment. *)
Theorem emit_expr_sim : forall xs e, ExprSim xs e.
Proof.
  intros xs e.
  induction e as [n | b | x
                  | a IHa b IHb | a IHa b IHb | a IHa b IHb
                  | a IHa b IHb | a IHa b IHb | a IHa
                  | a IHa b IHb | a IHa b IHb | ys idx IHidx
                  | a IHa | a IHa];
    intros counter s store Hfrag Hrel Hfresh.
  - exact (lit_sim xs n counter s store Hfrag Hrel Hfresh).
  - simpl in Hfrag. discriminate.
  - exact (var_sim xs x counter s store Hfrag Hrel Hfresh).
  - simpl in Hfrag. apply andb_prop in Hfrag.
    destruct Hfrag as [Hfa Hfb].
    rewrite emit_expr_add_eq, eval_add_eq.
    destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:Eb.
    cbn beta iota.
    pose proof (binop_overflow_sim xs a b counter s store OAdd
                  IHa IHb Hfa Hfb Hrel Hfresh) as Hsim.
    rewrite Ea, Eb in Hsim. cbn beta iota in Hsim.
    exact Hsim.
  - simpl in Hfrag. apply andb_prop in Hfrag.
    destruct Hfrag as [Hfa Hfb].
    rewrite emit_expr_sub_eq, eval_sub_eq.
    destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:Eb.
    cbn beta iota.
    pose proof (binop_overflow_sim xs a b counter s store OSub
                  IHa IHb Hfa Hfb Hrel Hfresh) as Hsim.
    rewrite Ea, Eb in Hsim. cbn beta iota in Hsim.
    exact Hsim.
  - simpl in Hfrag. apply andb_prop in Hfrag.
    destruct Hfrag as [Hfa Hfb].
    rewrite emit_expr_mul_eq, eval_mul_eq.
    destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:Eb.
    cbn beta iota.
    pose proof (binop_overflow_sim xs a b counter s store OMul
                  IHa IHb Hfa Hfb Hrel Hfresh) as Hsim.
    rewrite Ea, Eb in Hsim. cbn beta iota in Hsim.
    exact Hsim.
  - simpl in Hfrag. apply andb_prop in Hfrag.
    destruct Hfrag as [Hfa Hfb].
    rewrite emit_expr_div_eq, eval_div_eq.
    destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:Eb.
    destruct (divrem_tail false c2 oa ob b)
      as [[tail o] next] eqn:Etail.
    cbn beta iota.
    pose proof (binop_divrem_sim xs a b counter s store false
                  IHa IHb Hfa Hfb Hrel Hfresh) as Hsim.
    rewrite Ea, Eb, Etail in Hsim. cbn beta iota in Hsim.
    exact Hsim.
  - simpl in Hfrag. apply andb_prop in Hfrag.
    destruct Hfrag as [Hfa Hfb].
    rewrite emit_expr_rem_eq, eval_rem_eq.
    destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
    destruct (emit_expr xs c1 b) as [[ib ob] c2] eqn:Eb.
    destruct (divrem_tail true c2 oa ob b)
      as [[tail o] next] eqn:Etail.
    cbn beta iota.
    pose proof (binop_divrem_sim xs a b counter s store true
                  IHa IHb Hfa Hfb Hrel Hfresh) as Hsim.
    rewrite Ea, Eb, Etail in Hsim. cbn beta iota in Hsim.
    exact Hsim.
  - simpl in Hfrag.
    exact (neg_sim xs a IHa counter s store Hfrag Hrel Hfresh).
  - simpl in Hfrag. discriminate.
  - simpl in Hfrag. discriminate.
  - simpl in Hfrag. apply andb_prop in Hfrag.
    destruct Hfrag as [Hys Hfrag].
    apply list_eqb_z_eq in Hys. subst ys.
    destruct idx as [n | b | x | a b | a b | a b | a b | a b
                     | a | a b | a b | ys0 i0 | a | a].
    + exact (index_lit_sim xs n counter s store Hrel Hfresh).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
    + exact (index_nonlit_sim xs _ counter s store
               IHidx Hfrag Hrel Hfresh I).
  - simpl in Hfrag. discriminate.
  - simpl in Hfrag. discriminate.
Qed.

(* ---------- Statement simulation ---------- *)

Lemma emit_stmt_let_eq : forall xs counter x e,
  emit_stmt xs counter (SLet x e) =
  match emit_expr xs counter e with (instrs, o, next) =>
    (instrs ++ [IStore x o], next) end.
Proof. reflexivity. Qed.

Lemma emit_stmt_assign_eq : forall xs counter x e,
  emit_stmt xs counter (SAssign x e) =
  match emit_expr xs counter e with (instrs, o, next) =>
    (instrs ++ [IStore x o], next) end.
Proof. reflexivity. Qed.

Lemma emit_stmt_print_eq : forall xs counter e,
  emit_stmt xs counter (SPrint e) =
  match emit_expr xs counter e with (instrs, o, next) =>
    match o with
    | RLit n => (instrs ++ [IPrintLit n], next)
    | RReg r => (instrs ++ [ISextPrint next (RReg r)], S next)
    end end.
Proof. reflexivity. Qed.

Lemma emit_stmt_defer_eq : forall xs counter id,
  emit_stmt xs counter (SDefer id) = ([], counter).
Proof. reflexivity. Qed.

Lemma emit_stmt_panic_eq : forall xs counter,
  emit_stmt xs counter SPanic = ([IPanicCall PExplicit], counter).
Proof. reflexivity. Qed.

Lemma emit_stmts_cons_eq : forall xs counter s rest,
  emit_stmts xs counter (s :: rest) =
  match emit_stmt xs counter s with (i1, c1) =>
  match emit_stmts xs c1 rest with (i2, c2) =>
    (i1 ++ i2, c2) end end.
Proof. reflexivity. Qed.

Lemma exec_let_eq : forall fuel s x e rest,
  exec (S fuel) s (SLet x e :: rest) =
  match eval (st_store s) e with
  | Done v => exec fuel
      (mkState (update (st_store s) x v Owned)
               (st_defers s) (st_trace s)
               (st_cleanup s) (st_pending s)) rest
  | Panic r => SPanicOut r s end.
Proof. reflexivity. Qed.

Lemma exec_assign_eq : forall fuel s x e rest,
  exec (S fuel) s (SAssign x e :: rest) =
  match eval (st_store s) e with
  | Done v => exec fuel
      (mkState (update (st_store s) x v Owned)
               (st_defers s) (st_trace s)
               (st_cleanup s) (st_pending s)) rest
  | Panic r => SPanicOut r s end.
Proof. reflexivity. Qed.

Lemma exec_print_eq : forall fuel s e rest,
  exec (S fuel) s (SPrint e :: rest) =
  match eval (st_store s) e with
  | Done (VInt n) => exec fuel
      (mkState (st_store s) (st_defers s)
               (st_trace s ++ [n]) (st_cleanup s)
               (st_pending s)) rest
  | Done _ => SPanicOut PTypeError s
  | Panic r => SPanicOut r s end.
Proof. reflexivity. Qed.

Lemma exec_defer_eq : forall fuel s id rest,
  exec (S fuel) s (SDefer id :: rest) =
  exec fuel (mkState (st_store s) (id :: st_defers s)
                     (st_trace s) (st_cleanup s)
                     (st_pending s)) rest.
Proof. reflexivity. Qed.

Lemma exec_panic_eq : forall fuel s rest,
  exec (S fuel) s (SPanic :: rest) = SPanicOut PExplicit s.
Proof. reflexivity. Qed.

(* Body simulation: emitted body instructions against exec
   of the fragment statement list, inside the block scope.
   Normal exit: defers accumulated LIFO, cleanup/pending
   untouched, trace equal.  Panic: same reason and trace,
   no cleanup (defer prints are appended after the body in
   emit_prog and are unreachable on panic). *)
Lemma emit_stmts_sim : forall xs p,
  fragment_ok xs p = true ->
  forall counter st s fuel,
  (length p < fuel)%nat ->
  rel_state xs (st_store s) st ->
  trace st = st_trace s ->
  fresh counter st ->
  let '(instrs, next) := emit_stmts xs counter p in
  match exec fuel s p with
  | SDone s' =>
      exists st', rexec st instrs = RContinue st' /\
        rel_state xs (st_store s') st' /\
        trace st' = st_trace s' /\
        st_cleanup s' = st_cleanup s /\
        st_pending s' = st_pending s /\
        st_defers s' = rev (defer_ids p) ++ st_defers s /\
        fresh next st' /\ (counter <= next)%nat
  | SPanicOut r s' =>
      exists stp, rexec st instrs = RPanic r stp /\
        trace stp = st_trace s' /\
        st_cleanup s' = st_cleanup s /\
        st_pending s' = st_pending s
  | SOutOfFuel _ => False
  end.
Proof.
  intros xs p. induction p as [|stmt rest IH];
    intros Hfrag counter st s fuel Hfuel Hrel Htrace Hfresh.
  - destruct fuel as [|fuel']; [simpl in Hfuel; lia|].
    cbn [emit_stmts exec defer_ids rev app].
    cbn beta iota. exists st. conj_split.
    + reflexivity.
    + exact Hrel.
    + exact Htrace.
    + reflexivity.
    + reflexivity.
    + reflexivity.
    + exact Hfresh.
    + lia.
  - unfold fragment_ok in Hfrag. simpl in Hfrag.
    apply andb_prop in Hfrag.
    destruct Hfrag as [Hfrag_stmt Hfrag_rest].
    fold (fragment_ok xs rest) in Hfrag_rest.
    destruct fuel as [|fuel']; [simpl in Hfuel; lia|].
    assert (Hfuel' : (length rest < fuel')%nat)
      by (simpl in Hfuel; lia).
    rewrite emit_stmts_cons_eq.
    destruct (emit_stmt xs counter stmt) as [i1 c1] eqn:Estmt.
    destruct (emit_stmts xs c1 rest) as [i2 next] eqn:Erest.
    cbn beta iota.
    destruct stmt as [x e | x e | e | c t f | c body | id
                      | body | x e | x | x | x | x | x |];
      simpl in Hfrag_stmt; try discriminate.
    + (* SLet *)
      rewrite emit_stmt_let_eq in Estmt.
      destruct (emit_expr xs counter e)
        as [[instrs_e o] next_e] eqn:Eexpr.
      cbn beta iota in Estmt.
      injection Estmt as Hnext Hinstrs. subst i1 c1.
      pose proof (emit_expr_sim xs e counter st (st_store s)
                    Hfrag_stmt Hrel Hfresh) as Hsim.
      rewrite Eexpr in Hsim. cbn beta iota in Hsim.
      rewrite exec_let_eq.
      destruct (eval (st_store s) e)
        as [[n | b0 | n0 | n0] | r] eqn:Eeval;
        cbn [expr_outcome_ok] in Hsim.
      * destruct Hsim as [s1 [Hexec_e [Hval [Hbound [Hnext_e
          [Hfresh1 [Hframe1 [Hslots1 [Harrays1 Htrace1]]]]]]]]].
        assert (Hrel1 : rel_state xs (st_store s) s1)
          by (eapply rel_state_preserved;
              [exact Hrel | exact Hslots1 | exact Harrays1]).
        specialize (IH Hfrag_rest next_e (rset_slot s1 x n)
          (mkState (update (st_store s) x (VInt n) Owned)
                   (st_defers s) (st_trace s)
                   (st_cleanup s) (st_pending s))
          fuel' Hfuel').
        specialize (IH (rel_state_update xs (st_store s) s1
                          x n Hrel1)).
        assert (Htrace_next :
                  trace (rset_slot s1 x n) = st_trace s)
          by (cbn [trace rset_slot]; rewrite Htrace1, Htrace;
              reflexivity).
        specialize (IH Htrace_next Hfresh1).
        rewrite Erest in IH. cbn beta iota in IH.
        destruct (exec fuel'
          (mkState (update (st_store s) x (VInt n) Owned)
                   (st_defers s) (st_trace s)
                   (st_cleanup s) (st_pending s)) rest)
          as [s' | r2 s' | s'] eqn:Eexec_rest;
          cbn beta iota in IH.
        -- destruct IH as [st' [Hexec_rest [Hrel' [Htrace'
             [Hcleanup [Hpending [Hdefers
             [Hfresh' Hnext]]]]]]]].
           exists st'. conj_split.
           ++ rewrite <- app_assoc, rexec_append, Hexec_e.
              cbn [rexec app]. unfold rstep at 1.
              rewrite Hval. cbv iota. exact Hexec_rest.
           ++ exact Hrel'.
           ++ exact Htrace'.
           ++ exact Hcleanup.
           ++ exact Hpending.
           ++ change (defer_ids (SLet x e :: rest))
                with (defer_ids rest). exact Hdefers.
           ++ exact Hfresh'.
           ++ lia.
        -- destruct IH as [stp [Hexec_rest [Htrace'
             [Hcleanup Hpending]]]].
           exists stp. conj_split.
           ++ rewrite <- app_assoc, rexec_append, Hexec_e.
              cbn [rexec app]. unfold rstep at 1.
              rewrite Hval. cbv iota. exact Hexec_rest.
           ++ exact Htrace'.
           ++ exact Hcleanup.
           ++ exact Hpending.
        -- destruct IH.
      * destruct Hsim.
      * destruct Hsim.
      * destruct Hsim.
      * destruct Hsim as [sp [Hexec_e [Htrace_sp
          [Hslots_sp Harrays_sp]]]].
        exists sp. conj_split.
        -- rewrite <- app_assoc, rexec_append, Hexec_e.
           reflexivity.
        -- rewrite Htrace_sp, Htrace. reflexivity.
        -- reflexivity.
        -- reflexivity.
    + (* SAssign: same shape as SLet *)
      rewrite emit_stmt_assign_eq in Estmt.
      destruct (emit_expr xs counter e)
        as [[instrs_e o] next_e] eqn:Eexpr.
      cbn beta iota in Estmt.
      injection Estmt as Hnext Hinstrs. subst i1 c1.
      pose proof (emit_expr_sim xs e counter st (st_store s)
                    Hfrag_stmt Hrel Hfresh) as Hsim.
      rewrite Eexpr in Hsim. cbn beta iota in Hsim.
      rewrite exec_assign_eq.
      destruct (eval (st_store s) e)
        as [[n | b0 | n0 | n0] | r] eqn:Eeval;
        cbn [expr_outcome_ok] in Hsim.
      * destruct Hsim as [s1 [Hexec_e [Hval [Hbound [Hnext_e
          [Hfresh1 [Hframe1 [Hslots1 [Harrays1 Htrace1]]]]]]]]].
        assert (Hrel1 : rel_state xs (st_store s) s1)
          by (eapply rel_state_preserved;
              [exact Hrel | exact Hslots1 | exact Harrays1]).
        specialize (IH Hfrag_rest next_e (rset_slot s1 x n)
          (mkState (update (st_store s) x (VInt n) Owned)
                   (st_defers s) (st_trace s)
                   (st_cleanup s) (st_pending s))
          fuel' Hfuel').
        specialize (IH (rel_state_update xs (st_store s) s1
                          x n Hrel1)).
        assert (Htrace_next :
                  trace (rset_slot s1 x n) = st_trace s)
          by (cbn [trace rset_slot]; rewrite Htrace1, Htrace;
              reflexivity).
        specialize (IH Htrace_next Hfresh1).
        rewrite Erest in IH. cbn beta iota in IH.
        destruct (exec fuel'
          (mkState (update (st_store s) x (VInt n) Owned)
                   (st_defers s) (st_trace s)
                   (st_cleanup s) (st_pending s)) rest)
          as [s' | r2 s' | s'] eqn:Eexec_rest;
          cbn beta iota in IH.
        -- destruct IH as [st' [Hexec_rest [Hrel' [Htrace'
             [Hcleanup [Hpending [Hdefers
             [Hfresh' Hnext]]]]]]]].
           exists st'. conj_split.
           ++ rewrite <- app_assoc, rexec_append, Hexec_e.
              cbn [rexec app]. unfold rstep at 1.
              rewrite Hval. cbv iota. exact Hexec_rest.
           ++ exact Hrel'.
           ++ exact Htrace'.
           ++ exact Hcleanup.
           ++ exact Hpending.
           ++ change (defer_ids (SAssign x e :: rest))
                with (defer_ids rest). exact Hdefers.
           ++ exact Hfresh'.
           ++ lia.
        -- destruct IH as [stp [Hexec_rest [Htrace'
             [Hcleanup Hpending]]]].
           exists stp. conj_split.
           ++ rewrite <- app_assoc, rexec_append, Hexec_e.
              cbn [rexec app]. unfold rstep at 1.
              rewrite Hval. cbv iota. exact Hexec_rest.
           ++ exact Htrace'.
           ++ exact Hcleanup.
           ++ exact Hpending.
        -- destruct IH.
      * destruct Hsim.
      * destruct Hsim.
      * destruct Hsim.
      * destruct Hsim as [sp [Hexec_e [Htrace_sp
          [Hslots_sp Harrays_sp]]]].
        exists sp. conj_split.
        -- rewrite <- app_assoc, rexec_append, Hexec_e.
           reflexivity.
        -- rewrite Htrace_sp, Htrace. reflexivity.
        -- reflexivity.
        -- reflexivity.
    + (* SPrint *)
      rewrite emit_stmt_print_eq in Estmt.
      destruct (emit_expr xs counter e)
        as [[instrs_e o] next_e] eqn:Eexpr.
      cbn beta iota in Estmt.
      pose proof (emit_expr_sim xs e counter st (st_store s)
                    Hfrag_stmt Hrel Hfresh) as Hsim.
      rewrite Eexpr in Hsim. cbn beta iota in Hsim.
      rewrite exec_print_eq.
      destruct (eval (st_store s) e)
        as [[n | b0 | n0 | n0] | r] eqn:Eeval;
        cbn [expr_outcome_ok] in Hsim.
      * destruct Hsim as [s1 [Hexec_e [Hval [Hbound [Hnext_e
          [Hfresh1 [Hframe1 [Hslots1 [Harrays1 Htrace1]]]]]]]]].
        assert (Hrel1 : rel_state xs (st_store s) s1)
          by (eapply rel_state_preserved;
              [exact Hrel | exact Hslots1 | exact Harrays1]).
        destruct o as [r0 | m].
        -- injection Estmt as Hnext Hinstrs. subst i1 c1.
           specialize (IH Hfrag_rest (S next_e)
             (rprint (rset_reg s1 next_e (RVInt n)) n)
             (mkState (st_store s) (st_defers s)
                      (st_trace s ++ [n]) (st_cleanup s)
                      (st_pending s))
             fuel' Hfuel').
           assert (Hrel_next :
             rel_state xs (st_store s)
               (rprint (rset_reg s1 next_e (RVInt n)) n)).
           { eapply rel_state_preserved; [exact Hrel1 | |];
               reflexivity. }
           specialize (IH Hrel_next).
           assert (Htrace_next :
             trace (rprint (rset_reg s1 next_e (RVInt n)) n) =
             st_trace s ++ [n]).
           { cbn [trace rprint rset_reg].
             rewrite Htrace1, Htrace. reflexivity. }
           specialize (IH Htrace_next).
           assert (Hfresh_next :
             fresh (S next_e)
               (rprint (rset_reg s1 next_e (RVInt n)) n)).
           { cbn [regs rprint]. fresh_compute Hfresh1. }
           specialize (IH Hfresh_next).
           rewrite Erest in IH. cbn beta iota in IH.
           destruct (exec fuel'
             (mkState (st_store s) (st_defers s)
                      (st_trace s ++ [n]) (st_cleanup s)
                      (st_pending s)) rest)
             as [s' | r2 s' | s'] eqn:Eexec_rest;
             cbn beta iota in IH.
           ++ destruct IH as [st' [Hexec_rest [Hrel' [Htrace'
                [Hcleanup [Hpending [Hdefers
                [Hfresh' Hnext]]]]]]]].
              exists st'. conj_split.
              ** rewrite <- app_assoc, rexec_append, Hexec_e.
                 cbn [rexec app]. unfold rstep at 1.
                 rewrite Hval. cbv iota. exact Hexec_rest.
              ** exact Hrel'.
              ** exact Htrace'.
              ** exact Hcleanup.
              ** exact Hpending.
              ** change (defer_ids (SPrint e :: rest))
                   with (defer_ids rest). exact Hdefers.
              ** exact Hfresh'.
              ** lia.
           ++ destruct IH as [stp [Hexec_rest [Htrace'
                [Hcleanup Hpending]]]].
              exists stp. conj_split.
              ** rewrite <- app_assoc, rexec_append, Hexec_e.
                 cbn [rexec app]. unfold rstep at 1.
                 rewrite Hval. cbv iota. exact Hexec_rest.
              ** exact Htrace'.
              ** exact Hcleanup.
              ** exact Hpending.
           ++ destruct IH.
        -- injection Estmt as Hnext Hinstrs. subst i1 c1.
           assert (Hmn : m = n).
           { cbn [rval_eval] in Hval. congruence. }
           subst m.
           specialize (IH Hfrag_rest next_e (rprint s1 n)
             (mkState (st_store s) (st_defers s)
                      (st_trace s ++ [n]) (st_cleanup s)
                      (st_pending s))
             fuel' Hfuel').
           assert (Hrel_next :
             rel_state xs (st_store s) (rprint s1 n)).
           { eapply rel_state_preserved; [exact Hrel1 | |];
               reflexivity. }
           specialize (IH Hrel_next).
           assert (Htrace_next :
             trace (rprint s1 n) = st_trace s ++ [n]).
           { cbn [trace rprint].
             rewrite Htrace1, Htrace. reflexivity. }
           specialize (IH Htrace_next Hfresh1).
           rewrite Erest in IH. cbn beta iota in IH.
           destruct (exec fuel'
             (mkState (st_store s) (st_defers s)
                      (st_trace s ++ [n]) (st_cleanup s)
                      (st_pending s)) rest)
             as [s' | r2 s' | s'] eqn:Eexec_rest;
             cbn beta iota in IH.
           ++ destruct IH as [st' [Hexec_rest [Hrel' [Htrace'
                [Hcleanup [Hpending [Hdefers
                [Hfresh' Hnext]]]]]]]].
              exists st'. conj_split.
              ** rewrite <- app_assoc, rexec_append, Hexec_e.
                 cbn [rexec app]. unfold rstep at 1.
                 cbv iota. exact Hexec_rest.
              ** exact Hrel'.
              ** exact Htrace'.
              ** exact Hcleanup.
              ** exact Hpending.
              ** change (defer_ids (SPrint e :: rest))
                   with (defer_ids rest). exact Hdefers.
              ** exact Hfresh'.
              ** lia.
           ++ destruct IH as [stp [Hexec_rest [Htrace'
                [Hcleanup Hpending]]]].
              exists stp. conj_split.
              ** rewrite <- app_assoc, rexec_append, Hexec_e.
                 cbn [rexec app]. unfold rstep at 1.
                 cbv iota. exact Hexec_rest.
              ** exact Htrace'.
              ** exact Hcleanup.
              ** exact Hpending.
           ++ destruct IH.
      * destruct Hsim.
      * destruct Hsim.
      * destruct Hsim.
      * destruct Hsim as [sp [Hexec_e [Htrace_sp
          [Hslots_sp Harrays_sp]]]].
        destruct o as [r0 | m];
          injection Estmt as Hnext Hinstrs; subst i1 c1;
          exists sp; conj_split.
        -- rewrite <- app_assoc, rexec_append, Hexec_e.
           reflexivity.
        -- rewrite Htrace_sp, Htrace. reflexivity.
        -- reflexivity.
        -- reflexivity.
        -- rewrite <- app_assoc, rexec_append, Hexec_e.
           reflexivity.
        -- rewrite Htrace_sp, Htrace. reflexivity.
        -- reflexivity.
        -- reflexivity.
    + (* SDefer *)
      rewrite emit_stmt_defer_eq in Estmt.
      injection Estmt as Hnext Hinstrs. subst i1 c1.
      rewrite exec_defer_eq.
      specialize (IH Hfrag_rest counter st
        (mkState (st_store s) (id :: st_defers s)
                 (st_trace s) (st_cleanup s) (st_pending s))
        fuel' Hfuel' Hrel Htrace Hfresh).
      rewrite Erest in IH. cbn beta iota in IH.
      destruct (exec fuel'
        (mkState (st_store s) (id :: st_defers s)
                 (st_trace s) (st_cleanup s)
                 (st_pending s)) rest)
        as [s' | r2 s' | s'] eqn:Eexec_rest;
        cbn beta iota in IH.
      * destruct IH as [st' [Hexec_rest [Hrel' [Htrace'
          [Hcleanup [Hpending [Hdefers
          [Hfresh' Hnext]]]]]]]].
        exists st'. conj_split.
        -- cbn [app]. exact Hexec_rest.
        -- exact Hrel'.
        -- exact Htrace'.
        -- exact Hcleanup.
        -- exact Hpending.
        -- change (defer_ids (SDefer id :: rest))
             with (id :: defer_ids rest).
           cbn [rev]. rewrite <- app_assoc. cbn [app].
           exact Hdefers.
        -- exact Hfresh'.
        -- exact Hnext.
      * destruct IH as [stp [Hexec_rest [Htrace'
          [Hcleanup Hpending]]]].
        exists stp. conj_split.
        -- cbn [app]. exact Hexec_rest.
        -- exact Htrace'.
        -- exact Hcleanup.
        -- exact Hpending.
      * destruct IH.
    + (* SPanic *)
      rewrite emit_stmt_panic_eq in Estmt.
      injection Estmt as Hnext Hinstrs. subst i1 c1.
      rewrite exec_panic_eq.
      exists st. conj_split.
      * cbn [rexec app]. unfold rstep at 1. cbv iota.
        reflexivity.
      * exact Htrace.
      * reflexivity.
      * reflexivity.
Qed.

(* ---------- Array header ---------- *)

Lemma list_set_app_length : forall prefix x rest n,
  list_set (prefix ++ x :: rest) (length prefix) n =
  prefix ++ n :: rest.
Proof.
  induction prefix as [|h t IH]; intros x rest n; simpl.
  - reflexivity.
  - rewrite IH. reflexivity.
Qed.

Lemma header_stores_sim : forall xs k s prefix,
  length prefix = k ->
  rlookup (arrays s) array_slot =
    Some (prefix ++ repeat 0 (length xs)) ->
  fresh k s ->
  exists s', rexec s (header_stores k xs) = RContinue s' /\
    rlookup (arrays s') array_slot = Some (prefix ++ xs) /\
    fresh (k + length xs)%nat s' /\
    slots s' = slots s /\ trace s' = trace s.
Proof.
  induction xs as [|n rest IH]; intros k s prefix Hlen Harrays
    Hfresh.
  - exists s. conj_split.
    + reflexivity.
    + cbn [length repeat] in Harrays.
      rewrite app_nil_r in Harrays.
      rewrite app_nil_r. exact Harrays.
    + cbn [length]. replace (k + 0)%nat with k by lia.
      exact Hfresh.
    + reflexivity.
    + reflexivity.
  - cbn [header_stores].
    set (s1 := rset_array (rset_reg s k (RVInt (Z.of_nat k)))
                  array_slot
                  (list_set (prefix ++ repeat 0 (length (n :: rest)))
                            k n)).
    assert (Harrays1 :
      rlookup (arrays s1) array_slot =
      Some ((prefix ++ [n]) ++ repeat 0 (length rest))).
    { unfold s1. cbn [arrays rset_array rset_reg].
      rewrite rlookup_cons_same. f_equal.
      cbn [length repeat]. rewrite <- Hlen.
      rewrite list_set_app_length.
      rewrite <- app_assoc. reflexivity. }
    assert (Hlen1 : length (prefix ++ [n]) = S k).
    { rewrite app_length. simpl. lia. }
    assert (Hfresh1 : fresh (S k) s1).
    { unfold s1. cbn [regs rset_array]. fresh_compute Hfresh. }
    destruct (IH (S k) s1 (prefix ++ [n]) Hlen1 Harrays1
                Hfresh1)
      as [s' [Hexec [Harrays' [Hfresh' [Hslots' Htrace']]]]].
    exists s'. conj_split.
    + cbn [rexec]. unfold rstep at 1. rewrite Harrays.
      cbv iota. exact Hexec.
    + rewrite Harrays'. f_equal.
      rewrite <- app_assoc. reflexivity.
    + replace (k + length (n :: rest))%nat
        with (S k + length rest)%nat by (simpl; lia).
      exact Hfresh'.
    + exact Hslots'.
    + exact Htrace'.
Qed.

Lemma header_sim : forall xs,
  exists st, rexec rinit (header_instrs xs) = RContinue st /\
    rel_state xs [] st /\ trace st = [] /\
    fresh (length xs) st.
Proof.
  intros [|n rest].
  - exists rinit. conj_split.
    + reflexivity.
    + split.
      * intro x. left. split; reflexivity.
      * reflexivity.
    + reflexivity.
    + intros r v Hin. destruct Hin.
  - cbn [header_instrs].
    set (s0 := rset_array rinit array_slot
                 (repeat 0 (length (n :: rest)))).
    assert (Harrays0 :
      rlookup (arrays s0) array_slot =
      Some ([] ++ repeat 0 (length (n :: rest)))).
    { unfold s0. cbn [arrays rset_array app].
      rewrite rlookup_cons_same. reflexivity. }
    assert (Hfresh0 : fresh 0 s0).
    { intros r v Hin. unfold s0 in Hin.
      cbn [regs rset_array rinit] in Hin. destruct Hin. }
    destruct (header_stores_sim (n :: rest) 0 s0 []
                eq_refl Harrays0 Hfresh0)
      as [st [Hexec [Harrays [Hfresh [Hslots Htrace]]]]].
    exists st. conj_split.
    + cbn [rexec]. unfold rstep at 1. cbv iota.
      exact Hexec.
    + split.
      * intro x. left. split; [reflexivity|].
        rewrite Hslots. reflexivity.
      * cbn [app] in Harrays. exact Harrays.
    + rewrite Htrace. reflexivity.
    + replace (length (n :: rest))
        with (0 + length (n :: rest))%nat by lia.
      exact Hfresh.
Qed.

(* ---------- Defer cleanup prints ---------- *)

Lemma cleanup_sim : forall ids st,
  rexec st (map (fun id => IPrintLit (Z.of_nat id)) ids ++
            [IRet]) =
  RDone (mkRState (regs st) (slots st) (arrays st)
                  (trace st ++ map Z.of_nat ids)).
Proof.
  induction ids as [|id rest IH]; intro st.
  - cbn [map app]. cbn [rexec]. unfold rstep at 1.
    cbv iota. rewrite app_nil_r. destruct st. reflexivity.
  - cbn [map app]. cbn [rexec]. unfold rstep at 1.
    cbv iota. rewrite IH. f_equal. destruct st. cbn.
    f_equal. rewrite <- app_assoc. reflexivity.
Qed.

(* ---------- Headline theorem ---------- *)

Theorem check_real_sound : forall xs p instrs fuel,
  check_real xs p instrs = true ->
  (prog_fuel p <= fuel)%nat ->
  r_obs (rexec rinit instrs) =
  s_obs (exec fuel (mkState [] [] [] [] []) [SBlock p]).
Proof.
  intros xs p instrs fuel Hcheck Hfuel.
  destruct (check_real_accepted xs p instrs Hcheck)
    as [Hfrag ->].
  destruct fuel as [|[|fuel']];
    unfold prog_fuel in Hfuel; try lia.
  assert (Hlen : (length p <= fuel')%nat) by lia.
  unfold emit_prog.
  destruct (header_sim xs)
    as [sth [Hheader [Hrelh [Htraceh Hfreshh]]]].
  rewrite rexec_append, Hheader.
  pose proof (emit_stmts_sim xs p Hfrag (length xs) sth
                (mkState [] [] [] [] []) (S fuel')
                ltac:(lia) Hrelh Htraceh Hfreshh) as Hbody.
  destruct (emit_stmts xs (length xs) p) as [body next]
    eqn:Ebody.
  cbn beta iota in Hbody.
  cbn [fst].
  destruct (exec (S fuel') (mkState [] [] [] [] []) p)
    as [s' | r s' | s'] eqn:Eexec;
    cbn beta iota in Hbody.
  - destruct Hbody as [st' [Hbodyexec [Hrel' [Htrace'
      [Hcleanup [Hpending [Hdefers [Hfresh' Hnext]]]]]]]].
    rewrite rexec_append, Hbodyexec, cleanup_sim.
    assert (Hsource :
      exec (S (S fuel')) (mkState [] [] [] [] []) [SBlock p] =
      SDone (mkState (st_store s') [] (st_trace s')
                     (rev (defer_ids p)) [])).
    { change (exec (S (S fuel')) (mkState [] [] [] [] [])
                [SBlock p])
        with (match exec (S fuel') (mkState [] [] [] [] []) p
              with
              | SDone s0 =>
                  match st_pending s0 with
                  | [] => exec (S fuel')
                      (mkState (st_store s0) [] (st_trace s0)
                               (st_cleanup (run_defers s0)) [])
                      []
                  | _ :: _ => SPanicOut PMustUseUnchecked s0
                  end
              | other => other
              end).
      rewrite Eexec, Hpending. cbn [exec].
      f_equal. f_equal.
      cbn [st_cleanup run_defers].
      rewrite Hcleanup, Hdefers. cbn [app].
      rewrite app_nil_r. reflexivity. }
    rewrite Hsource. cbn [r_obs s_obs trace st_trace st_cleanup].
    rewrite Htrace'. reflexivity.
  - destruct Hbody as [stp [Hbodyexec [Htrace'
      [Hcleanup Hpending]]]].
    rewrite rexec_append, Hbodyexec.
    assert (Hsource :
      exec (S (S fuel')) (mkState [] [] [] [] []) [SBlock p] =
      SPanicOut r s').
    { change (exec (S (S fuel')) (mkState [] [] [] [] [])
                [SBlock p])
        with (match exec (S fuel') (mkState [] [] [] [] []) p
              with
              | SDone s0 =>
                  match st_pending s0 with
                  | [] => exec (S fuel')
                      (mkState (st_store s0) [] (st_trace s0)
                               (st_cleanup (run_defers s0)) [])
                      []
                  | _ :: _ => SPanicOut PMustUseUnchecked s0
                  end
              | other => other
              end).
      rewrite Eexec. reflexivity. }
    rewrite Hsource. cbn [r_obs s_obs]. rewrite Htrace'.
    reflexivity.
  - destruct Hbody.
Qed.

(* ---------- Guard / bounds-check elision ---------- *)

(* Divisor literal outside {0,-1}: no guard instructions,
   bare sdiv on the operand registers. *)
Theorem div_guard_elision : forall xs a n counter,
  in_i32 n -> n <> 0 -> n <> -1 ->
  exists ia oa c1,
    emit_expr xs counter a = (ia, oa, c1) /\
    emit_expr xs counter (EDiv a (ELit n)) =
    (ia ++ [ISdiv c1 oa (RLit n)], RReg c1, S c1).
Proof.
  intros xs a n counter Hn Hn0 Hn1.
  destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
  exists ia, oa, c1. split; [reflexivity|].
  rewrite emit_expr_div_eq, Ea.
  assert (Hb : in_i32b n = true)
    by (apply in_i32b_true; exact Hn).
  rewrite emit_expr_lit_eq, Hb. cbn beta iota.
  unfold divrem_tail, div_elided.
  assert (E0 : (n =? 0) = false) by (apply Z.eqb_neq; exact Hn0).
  assert (E1 : (n =? -1) = false)
    by (apply Z.eqb_neq; exact Hn1).
  rewrite E0, E1. cbn. reflexivity.
Qed.

Theorem rem_guard_elision : forall xs a n counter,
  in_i32 n -> n <> 0 -> n <> -1 ->
  exists ia oa c1,
    emit_expr xs counter a = (ia, oa, c1) /\
    emit_expr xs counter (ERem a (ELit n)) =
    (ia ++ [ISrem c1 oa (RLit n)], RReg c1, S c1).
Proof.
  intros xs a n counter Hn Hn0 Hn1.
  destruct (emit_expr xs counter a) as [[ia oa] c1] eqn:Ea.
  exists ia, oa, c1. split; [reflexivity|].
  rewrite emit_expr_rem_eq, Ea.
  assert (Hb : in_i32b n = true)
    by (apply in_i32b_true; exact Hn).
  rewrite emit_expr_lit_eq, Hb. cbn beta iota.
  unfold divrem_tail, div_elided.
  assert (E0 : (n =? 0) = false) by (apply Z.eqb_neq; exact Hn0).
  assert (E1 : (n =? -1) = false)
    by (apply Z.eqb_neq; exact Hn1).
  rewrite E0, E1. cbn. reflexivity.
Qed.

(* Why elision is safe for the guard branches: with a
   nonzero literal divisor neither checked op can take the
   division-by-zero trap, and with divisor <> -1 the
   INT_MIN/-1 division-overflow guard cannot fire. *)
Theorem div_elision_no_guard_panic : forall x n,
  n <> 0 ->
  checked_div x n <> Panic PDivByZero /\
  checked_rem x n <> Panic PDivByZero.
Proof.
  intros x n Hn. unfold checked_div, checked_rem.
  destruct (Z.eq_dec n 0); [congruence|].
  destruct (in_i32b (Z.quot x n)); split; congruence.
Qed.

(* Literal index in range: bounds check elided (gep+load
   only), connected to R4's bounds_elision_safe and
   elided_index_correct_under_precondition: under the
   proved 0<=n<length precondition the checked form is
   exactly the bare nth read the load performs. *)
Theorem index_elision_emit : forall xs n counter,
  in_i32 n -> 0 <= n -> n < Z.of_nat (length xs) ->
  emit_expr xs counter (EIndex xs (ELit n)) =
    ([IArrayLoad counter (counter + 1)%nat array_slot (RLit n)],
     RReg (counter + 1)%nat, (counter + 2)%nat) /\
  checked_index xs n = Done (VInt (nth (Z.to_nat n) xs 0)) /\
  (exists m, checked_index xs n = Done (VInt m)) /\
  Done (VInt (nth (Z.to_nat n) xs 0)) = checked_index xs n.
Proof.
  intros xs n counter Hn H0 Hlt.
  assert (Hb : in_i32b n = true)
    by (apply in_i32b_true; exact Hn).
  assert (Hr : ((0 <=? n) &&
                (n <? Z.of_nat (length xs))) = true).
  { apply andb_true_iff. split;
      [apply Z.leb_le | apply Z.ltb_lt]; assumption. }
  conj_split.
  - rewrite emit_expr_index_lit_eq, Hb, Hr. reflexivity.
  - apply checked_index_in_range. split; assumption.
  - apply bounds_elision_safe; assumption.
  - apply elided_index_correct_under_precondition; assumption.
Qed.

(* Literal index out of range: check kept (icmp uge +
   panic branch before gep+load), and the core traps. *)
Theorem index_check_kept_out_of_range : forall xs n counter,
  in_i32 n -> ~ (0 <= n < Z.of_nat (length xs)) ->
  emit_expr xs counter (EIndex xs (ELit n)) =
    ([IIcmpUgeLit counter (RLit n) (Z.of_nat (length xs));
      IBranchPanic counter PIndexOutOfBounds;
      IArrayLoad (counter + 1)%nat (counter + 2)%nat
        array_slot (RLit n)],
     RReg (counter + 2)%nat, (counter + 3)%nat) /\
  checked_index xs n = Panic PIndexOutOfBounds.
Proof.
  intros xs n counter Hn Hrange. split.
  - assert (Hb : in_i32b n = true)
      by (apply in_i32b_true; exact Hn).
    assert (Hr : ((0 <=? n) &&
                  (n <? Z.of_nat (length xs))) = false).
    { destruct ((0 <=? n) &&
                (n <? Z.of_nat (length xs))) eqn:E;
        [|reflexivity].
      apply andb_true_iff in E. destruct E as [E1 E2].
      apply Z.leb_le in E1. apply Z.ltb_lt in E2.
      exfalso. apply Hrange. split; assumption. }
    rewrite emit_expr_index_lit_eq, Hb, Hr. reflexivity.
  - apply checked_index_out_of_range. exact Hrange.
Qed.

(* ---------- Mutant negative controls ---------- *)
(* Each mutant sequence is rejected by check_real and
   observably differs from the core semantics, so the
   rejection is not vacuous. *)

Example mutant_wrapping_add_differs :
  r_obs (rexec rinit
    [IAddWrap 0 (RLit i32_max) (RLit 1);
     ISextPrint 1 (RReg 0); IRet]) = [0; i32_min] /\
  s_obs (exec 20 (mkState [] [] [] [] [])
    [SBlock [SPrint (EAdd (ELit i32_max) (ELit 1))]]) =
    [1; 1] /\
  check_real [] [SPrint (EAdd (ELit i32_max) (ELit 1))]
    [IAddWrap 0 (RLit i32_max) (RLit 1);
     ISextPrint 1 (RReg 0); IRet] = false.
Proof. repeat split; reflexivity. Qed.

Example mutant_wrapping_mul_differs :
  r_obs (rexec rinit
    [IMulWrap 0 (RLit 100000) (RLit 100000);
     ISextPrint 1 (RReg 0); IRet]) =
    [0; wrap_i32 (100000 * 100000)] /\
  s_obs (exec 20 (mkState [] [] [] [] [])
    [SBlock [SPrint (EMul (ELit 100000) (ELit 100000))]]) =
    [1; 1] /\
  check_real [] [SPrint (EMul (ELit 100000) (ELit 100000))]
    [IMulWrap 0 (RLit 100000) (RLit 100000);
     ISextPrint 1 (RReg 0); IRet] = false.
Proof. repeat split; reflexivity. Qed.

Example mutant_swallowed_panic_differs :
  r_obs (rexec rinit
    [IPanicSwallowed; IPrintLit 7; IRet]) = [0; 7] /\
  s_obs (exec 20 (mkState [] [] [] [] [])
    [SBlock [SPanic; SPrint (ELit 7)]]) = [1; 7] /\
  check_real [] [SPanic; SPrint (ELit 7)]
    [IPanicSwallowed; IPrintLit 7; IRet] = false.
Proof. repeat split; reflexivity. Qed.

Example mutant_branch_swallowed_differs :
  r_obs (rexec rinit
    [IOverflow OAdd 0 (RLit i32_max) (RLit 1);
     IExtractVal 1 0; IExtractFlag 2 0;
     IBranchPanicSwallowed 2;
     ISextPrint 3 (RReg 1); IRet]) = [0; i32_min] /\
  s_obs (exec 20 (mkState [] [] [] [] [])
    [SBlock [SPrint (EAdd (ELit i32_max) (ELit 1))]]) =
    [1; 1] /\
  check_real [] [SPrint (EAdd (ELit i32_max) (ELit 1))]
    [IOverflow OAdd 0 (RLit i32_max) (RLit 1);
     IExtractVal 1 0; IExtractFlag 2 0;
     IBranchPanicSwallowed 2;
     ISextPrint 3 (RReg 1); IRet] = false.
Proof. repeat split; reflexivity. Qed.

(* Dropped bounds check: bare gep+load at index 5 of a
   2-element array silently reads the default 0. *)
Example mutant_dropped_bounds_differs :
  r_obs (rexec rinit
    [IArrayZero array_slot 2;
     IArrayStoreLit 0 array_slot 0 10;
     IArrayStoreLit 1 array_slot 1 20;
     IArrayLoad 2 3 array_slot (RLit 5);
     ISextPrint 4 (RReg 3); IRet]) = [0; 0] /\
  s_obs (exec 20 (mkState [] [] [] [] [])
    [SBlock [SPrint (EIndex [10; 20] (ELit 5))]]) = [1; 4] /\
  check_real [10; 20] [SPrint (EIndex [10; 20] (ELit 5))]
    [IArrayZero array_slot 2;
     IArrayStoreLit 0 array_slot 0 10;
     IArrayStoreLit 1 array_slot 1 20;
     IArrayLoad 2 3 array_slot (RLit 5);
     ISextPrint 4 (RReg 3); IRet] = false.
Proof. repeat split; reflexivity. Qed.

(* FIFO defer cleanup vs the emitted LIFO order. *)
Example mutant_fifo_cleanup_differs :
  r_obs (rexec rinit [IPrintLit 1; IPrintLit 2; IRet]) =
    [0; 1; 2] /\
  s_obs (exec 20 (mkState [] [] [] [] [])
    [SBlock [SDefer 1; SDefer 2]]) = [0; 2; 1] /\
  emit_prog [] [SDefer 1; SDefer 2] =
    [IPrintLit 2; IPrintLit 1; IRet] /\
  check_real [] [SDefer 1; SDefer 2]
    [IPrintLit 1; IPrintLit 2; IRet] = false.
Proof. repeat split; reflexivity. Qed.

(* INT_MIN % -1 traps division overflow (S3.3) in the
   core model and in the emitted guard sequence. *)
Example rem_intmin_neg1_real :
  r_obs (rexec rinit
    (emit_prog [] [SPrint (ERem (ELit i32_min) (ELit (-1)))])) =
    [1; 3] /\
  s_obs (exec 20 (mkState [] [] [] [] [])
    [SBlock [SPrint (ERem (ELit i32_min) (ELit (-1)))]]) =
    [1; 3].
Proof. split; reflexivity. Qed.

(* Accepted end-to-end example, executed in the model. *)
Example check_real_example_accepted :
  check_real [10; 20; 30]
    [SLet 0 (EIndex [10; 20; 30] (ELit 1));
     SPrint (EAdd (EVar 0) (ELit 2));
     SDefer 7]
    (emit_prog [10; 20; 30]
      [SLet 0 (EIndex [10; 20; 30] (ELit 1));
       SPrint (EAdd (EVar 0) (ELit 2));
       SDefer 7]) = true /\
  r_obs (rexec rinit
    (emit_prog [10; 20; 30]
      [SLet 0 (EIndex [10; 20; 30] (ELit 1));
       SPrint (EAdd (EVar 0) (ELit 2));
       SDefer 7])) = [0; 22; 7].
Proof. split; reflexivity. Qed.

(* ---------- Assumption audit (headline theorems) ---------- *)
Print Assumptions check_real_sound.
Print Assumptions check_real_emit.
Print Assumptions check_real_no_mutants.
Print Assumptions check_real_rejects_mutant.
Print Assumptions emit_expr_sim.
Print Assumptions div_guard_elision.
Print Assumptions index_elision_emit.
Print Assumptions rem_intmin_neg1.
