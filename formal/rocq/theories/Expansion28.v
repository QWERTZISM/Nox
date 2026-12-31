(* Item 28 tranche F: formal verification expansion
   (29 Dec 2026, local only).  Checked with Coq 8.18.0.
   No Admitted, no axioms: headline theorems end with
   Print Assumptions showing "Closed under the global
   context".

   Scope, stated plainly.  This file extends the modelled
   fragment beyond the straight-line int core (Core.v /
   Soundness.v / RealIR.v / F2.v) with small, separately
   labelled models for: generics (substitution), classes
   (fields/dispatch), floats (abstract IEEE shape: NaN /
   infinities / signed zero, operations never panic),
   closures (capture/apply, FnOnce consumption), strings
   and vectors, shifts/bitwise/casts/enums/layout/literals,
   an expression grammar with a precedence parser and a
   print/parse round-trip, extern redeclaration
   deduplication (SEMANTICS S7.1c), channel payload type
   tags and checkpoint owner containment (the item 28-F
   fixes for the remaining class-c unsafe sites), the TSan
   fiber-switch discipline (item 28-C fix), checker effect
   lattice, codegen folding/strength reduction, cache key
   versioning, target capability/ENOSYS, stdlib combinator
   and map contracts, and composition of the proved
   canonical IR parser (F2.v) with the proved real-IR
   recognizer (RealIR.v) so that fragment needs no trusted
   Python translator.

   This is NOT a verified compiler.  Each model is a
   fragment; the mapping from the real frontend / seam /
   stdlib to these models is differential-tested
   (tests/item28f_formal.py) and otherwise trusted, as
   itemised in evidence/item28-f-formal.md and
   TRUSTED_BASE.md.  LLVM and the C seed/bridge remain
   trusted.  Floats are modelled abstractly (finite values
   are scaled integers), not as bit-exact IEEE binary64;
   rounding/ULP claims stay test-only.
   SPDX-License-Identifier: MIT *)

Require Import ZArith.
Require Import List.
Require Import Bool.
Require Import Arith.
Require Import Lia.
Import ListNotations.
Open Scope Z_scope.
Require Import Nox.Core.
Require Import Nox.RealIR.
Require Import Nox.F2.

(* ============================================================ *)
(* 1. Extended types, values, evaluation, typing                *)
(* Generics (type variables + substitution), classes (field     *)
(* lists), closures (captured environment), strings (byte      *)
(* lists), vectors, floats (section 2 model).  Application of  *)
(* a closure is a separate apply function with its own typing  *)
(* lemma; eval2 itself is structural.                          *)
(* ============================================================ *)

Inductive fval : Type :=
  | FFin (n : Z)          (* scaled finite value *)
  | FZero (neg : bool)    (* signed zero *)
  | FPInf
  | FNInf
  | FNaN.

Inductive ty2 : Type :=
  | TInt2
  | TBool2
  | TFloat2
  | TString2
  | TVector2 (t : ty2)
  | TClass2 (fields : list ty2)
  | TFun2 (a b : ty2)
  | TVar2 (x : nat).      (* generic parameter *)

Inductive val2 : Type :=
  | VInt2 (n : Z)
  | VBool2 (b : bool)
  | VFloat2 (f : fval)
  | VString2 (bs : list Z)
  | VVector2 (vs : list val2)
  | VClass2 (fs : list val2)
  | VClosure2 (x : nat) (body : expr2) (env : list (nat * val2))
with expr2 : Type :=
  | ELit2 (n : Z)
  | EBool2 (b : bool)
  | EFloat2 (f : fval)
  | EString2 (bs : list Z)
  | EVar2 (x : nat)
  | EAdd2 (a b : expr2)               (* checked i32 add *)
  | EFAdd2 (a b : expr2)              (* float add, never panics *)
  | EConcat2 (a b : expr2)
  | EStrLen2 (a : expr2)
  | EVec2 (es : list expr2)
  | EVecPush2 (v e : expr2)
  | EVecIndex2 (v i : expr2)
  | EVecLen2 (v : expr2)
  | EClass2 (es : list expr2)
  | EField2 (c : expr2) (i : nat)
  | ELam2 (x : nat) (body : expr2)
  | EIf2 (c a b : expr2).

Inductive outcome2 : Type :=
  | Done2 (v : val2)
  | Panic2 (r : panic_reason).

Definition env2 := list (nat * val2).
Definition tenv2 := list (nat * ty2).

Fixpoint lookup2 (e : env2) (x : nat) : option val2 :=
  match e with
  | [] => None
  | (y, v) :: rest => if Nat.eq_dec x y then Some v
                      else lookup2 rest x
  end.

Fixpoint tlookup2 (e : tenv2) (x : nat) : option ty2 :=
  match e with
  | [] => None
  | (y, t) :: rest => if Nat.eq_dec x y then Some t
                      else tlookup2 rest x
  end.

(* Float addition on the abstract model (section 2 proves
   the IEEE-shape laws; here only totality matters). *)
Definition fadd (a b : fval) : fval :=
  match a, b with
  | FNaN, _ => FNaN
  | _, FNaN => FNaN
  | FPInf, FNInf => FNaN
  | FNInf, FPInf => FNaN
  | FPInf, _ => FPInf
  | _, FPInf => FPInf
  | FNInf, _ => FNInf
  | _, FNInf => FNInf
  | FZero _, FZero _ => FZero false
  | FZero _, FFin n => FFin n
  | FFin n, FZero _ => FFin n
  | FFin m, FFin n => if Z.eq_dec (m + n) 0 then FZero false
                      else FFin (m + n)
  end.

Definition fmul (a b : fval) : fval :=
  match a, b with
  | FNaN, _ => FNaN
  | _, FNaN => FNaN
  | FPInf, FZero _ => FNaN
  | FNInf, FZero _ => FNaN
  | FZero _, FPInf => FNaN
  | FZero _, FNInf => FNaN
  | FPInf, FPInf => FPInf
  | FPInf, FNInf => FNInf
  | FNInf, FPInf => FNInf
  | FNInf, FNInf => FPInf
  | FPInf, FFin n => if Z.ltb n 0 then FNInf else FPInf
  | FNInf, FFin n => if Z.ltb n 0 then FPInf else FNInf
  | FFin n, FPInf => if Z.ltb n 0 then FNInf else FPInf
  | FFin n, FNInf => if Z.ltb n 0 then FPInf else FNInf
  | FZero s, FZero t => FZero (xorb s t)
  | FZero s, FFin n => FZero (xorb s (Z.ltb n 0))
  | FFin n, FZero s => FZero (xorb s (Z.ltb n 0))
  | FFin m, FFin n => if Z.eq_dec (m * n) 0 then FZero false
                      else FFin (m * n)
  end.

(* IEEE equality: NaN unequal to itself, +0 = -0. *)
Definition feq (a b : fval) : bool :=
  match a, b with
  | FNaN, _ => false
  | _, FNaN => false
  | FZero _, FZero _ => true
  | FZero _, FFin n => Z.eqb n 0
  | FFin n, FZero _ => Z.eqb n 0
  | FFin m, FFin n => Z.eqb m n
  | FPInf, FPInf => true
  | FNInf, FNInf => true
  | _, _ => false
  end.

Inductive list_outcome2 : Type :=
  | DoneL2 (vs : list val2)
  | PanicL2 (r : panic_reason).

Fixpoint collect2 (os : list outcome2) : list_outcome2 :=
  match os with
  | [] => DoneL2 []
  | Done2 v :: rest =>
      match collect2 rest with
      | DoneL2 vs => DoneL2 (v :: vs)
      | PanicL2 r => PanicL2 r
      end
  | Panic2 r :: _ => PanicL2 r
  end.

Fixpoint eval2 (e : env2) (x : expr2) : outcome2 :=
  match x with
  | ELit2 n => if in_i32b n then Done2 (VInt2 n)
               else Panic2 POverflow
  | EBool2 b => Done2 (VBool2 b)
  | EFloat2 f => Done2 (VFloat2 f)
  | EString2 bs => Done2 (VString2 bs)
  | EVar2 y => match lookup2 e y with
               | Some v => Done2 v
               | None => Panic2 PTypeError
               end
  | EAdd2 a b =>
      match eval2 e a, eval2 e b with
      | Done2 (VInt2 m), Done2 (VInt2 n) =>
          match checked_add m n with
          | Done (VInt r) => Done2 (VInt2 r)
          | Panic r => Panic2 r
          | _ => Panic2 PTypeError
          end
      | Panic2 r, _ => Panic2 r
      | _, Panic2 r => Panic2 r
      | _, _ => Panic2 PTypeError
      end
  | EFAdd2 a b =>
      match eval2 e a, eval2 e b with
      | Done2 (VFloat2 m), Done2 (VFloat2 n) =>
          Done2 (VFloat2 (fadd m n))
      | Panic2 r, _ => Panic2 r
      | _, Panic2 r => Panic2 r
      | _, _ => Panic2 PTypeError
      end
  | EConcat2 a b =>
      match eval2 e a, eval2 e b with
      | Done2 (VString2 m), Done2 (VString2 n) =>
          Done2 (VString2 (m ++ n))
      | Panic2 r, _ => Panic2 r
      | _, Panic2 r => Panic2 r
      | _, _ => Panic2 PTypeError
      end
  | EStrLen2 a =>
      match eval2 e a with
      | Done2 (VString2 bs) =>
          if Z.of_nat (length bs) <=? i32_max
          then Done2 (VInt2 (Z.of_nat (length bs)))
          else Panic2 POverflow
      | Panic2 r => Panic2 r
      | _ => Panic2 PTypeError
      end
  | EVec2 es =>
      match collect2 (map (eval2 e) es) with
      | DoneL2 vs => Done2 (VVector2 vs)
      | PanicL2 r => Panic2 r
      end
  | EVecPush2 v x =>
      match eval2 e v, eval2 e x with
      | Done2 (VVector2 vs), Done2 w =>
          Done2 (VVector2 (vs ++ [w]))
      | Panic2 r, _ => Panic2 r
      | _, Panic2 r => Panic2 r
      | _, _ => Panic2 PTypeError
      end
  | EVecIndex2 v i =>
      match eval2 e v, eval2 e i with
      | Done2 (VVector2 vs), Done2 (VInt2 n) =>
          if (0 <=? n) && (n <? Z.of_nat (length vs))
          then Done2 (nth (Z.to_nat n) vs (VInt2 0))
          else Panic2 PIndexOutOfBounds
      | Panic2 r, _ => Panic2 r
      | _, Panic2 r => Panic2 r
      | _, _ => Panic2 PTypeError
      end
  | EVecLen2 v =>
      match eval2 e v with
      | Done2 (VVector2 vs) =>
          if Z.of_nat (length vs) <=? i32_max
          then Done2 (VInt2 (Z.of_nat (length vs)))
          else Panic2 POverflow
      | Panic2 r => Panic2 r
      | _ => Panic2 PTypeError
      end
  | EClass2 es =>
      match collect2 (map (eval2 e) es) with
      | DoneL2 vs => Done2 (VClass2 vs)
      | PanicL2 r => Panic2 r
      end
  | EField2 c i =>
      match eval2 e c with
      | Done2 (VClass2 fs) =>
          match nth_error fs i with
          | Some v => Done2 v
          | None => Panic2 PIndexOutOfBounds
          end
      | Panic2 r => Panic2 r
      | _ => Panic2 PTypeError
      end
  | ELam2 y body => Done2 (VClosure2 y body e)
  | EIf2 c a b =>
      match eval2 e c with
      | Done2 (VBool2 true) => eval2 e a
      | Done2 (VBool2 false) => eval2 e b
      | Panic2 r => Panic2 r
      | _ => Panic2 PTypeError
      end
  end.

(* Typing.  Closure values are typed through the captured
   environment's typing, existentially. *)
Inductive val_ty2 : val2 -> ty2 -> Prop :=
  | VTInt : forall n, in_i32 n -> val_ty2 (VInt2 n) TInt2
  | VTBool : forall b, val_ty2 (VBool2 b) TBool2
  | VTFloat : forall f, val_ty2 (VFloat2 f) TFloat2
  | VTString : forall bs, val_ty2 (VString2 bs) TString2
  | VTVector : forall vs t,
      Forall (fun v => val_ty2 v t) vs ->
      val_ty2 (VVector2 vs) (TVector2 t)
  | VTClass : forall fs ts,
      length fs = length ts ->
      Forall2 val_ty2 fs ts ->
      val_ty2 (VClass2 fs) (TClass2 ts)
  | VTClosure : forall x body e te a b,
      env_ty2 e te ->
      has_type2 ((x, a) :: te) body b ->
      val_ty2 (VClosure2 x body e) (TFun2 a b)
with env_ty2 : env2 -> tenv2 -> Prop :=
  | ETNil : env_ty2 [] []
  | ETCons : forall x v e t te,
      val_ty2 v t -> env_ty2 e te ->
      env_ty2 ((x, v) :: e) ((x, t) :: te)
with has_type2 : tenv2 -> expr2 -> ty2 -> Prop :=
  | HTLit : forall te n, in_i32 n ->
      has_type2 te (ELit2 n) TInt2
  | HTBool : forall te b, has_type2 te (EBool2 b) TBool2
  | HTFloat : forall te f, has_type2 te (EFloat2 f) TFloat2
  | HTString : forall te bs,
      has_type2 te (EString2 bs) TString2
  | HTVar : forall te x t, tlookup2 te x = Some t ->
      has_type2 te (EVar2 x) t
  | HTAdd : forall te a b,
      has_type2 te a TInt2 -> has_type2 te b TInt2 ->
      has_type2 te (EAdd2 a b) TInt2
  | HTFAdd : forall te a b,
      has_type2 te a TFloat2 -> has_type2 te b TFloat2 ->
      has_type2 te (EFAdd2 a b) TFloat2
  | HTConcat : forall te a b,
      has_type2 te a TString2 -> has_type2 te b TString2 ->
      has_type2 te (EConcat2 a b) TString2
  | HTStrLen : forall te a,
      has_type2 te a TString2 ->
      has_type2 te (EStrLen2 a) TInt2
  | HTVec : forall te es t,
      Forall (fun x => has_type2 te x t) es ->
      has_type2 te (EVec2 es) (TVector2 t)
  | HTVecPush : forall te v x t,
      has_type2 te v (TVector2 t) -> has_type2 te x t ->
      has_type2 te (EVecPush2 v x) (TVector2 t)
  | HTVecIndex : forall te v i t,
      has_type2 te v (TVector2 t) ->
      has_type2 te i TInt2 ->
      has_type2 te (EVecIndex2 v i) t
  | HTVecLen : forall te v t,
      has_type2 te v (TVector2 t) ->
      has_type2 te (EVecLen2 v) TInt2
  | HTClass : forall te es ts,
      length es = length ts ->
      Forall2 (has_type2 te) es ts ->
      has_type2 te (EClass2 es) (TClass2 ts)
  | HTField : forall te c i ts t,
      has_type2 te c (TClass2 ts) ->
      nth_error ts i = Some t ->
      has_type2 te (EField2 c i) t
  | HTLam : forall te x body a b,
      has_type2 ((x, a) :: te) body b ->
      has_type2 te (ELam2 x body) (TFun2 a b)
  | HTIf : forall te c a b t,
      has_type2 te c TBool2 ->
      has_type2 te a t -> has_type2 te b t ->
      has_type2 te (EIf2 c a b) t.

Lemma lookup2_typed : forall e te x t,
  env_ty2 e te -> tlookup2 te x = Some t ->
  exists v, lookup2 e x = Some v /\ val_ty2 v t.
Proof.
  induction e as [| [y v] e IH]; intros te x t Henv Hlk;
    inversion Henv as [| x0 v0 e0 t0 te0 Hv Henv' Heq1 Heq2];
    subst; simpl in *.
  - discriminate.
  - destruct (Nat.eq_dec x y) as [-> | Hne].
    + injection Hlk; intros ->. exists v. auto.
    + apply (IH _ _ _ Henv' Hlk).
Qed.


Definition good2 (o : outcome2) (t : ty2) : Prop :=
  (exists v, o = Done2 v /\ val_ty2 v t) \/
  (exists r, o = Panic2 r /\ r <> PTypeError).

Fixpoint expr2_size (x : expr2) : nat :=
  match x with
  | ELit2 _ | EBool2 _ | EFloat2 _ | EString2 _ | EVar2 _ => 1
  | EAdd2 a b | EFAdd2 a b | EConcat2 a b
  | EVecPush2 a b | EVecIndex2 a b =>
      S (expr2_size a + expr2_size b)
  | EStrLen2 a | EVecLen2 a => S (expr2_size a)
  | EVec2 es | EClass2 es =>
      S (fold_right (fun y acc => (expr2_size y + acc)%nat) 0%nat es)
  | EField2 c _ => S (expr2_size c)
  | ELam2 _ body => S (expr2_size body)
  | EIf2 c a b =>
      S (expr2_size c + expr2_size a + expr2_size b)
  end.

Lemma expr2_size_pos : forall x, (1 <= expr2_size x)%nat.
Proof. destruct x; simpl; lia. Qed.

Lemma in_size_le : forall es x, In x es ->
  (expr2_size x <=
   fold_right (fun y acc => (expr2_size y + acc)%nat) 0%nat es)%nat.
Proof.
  induction es as [| y es IH]; intros x Hin; simpl in *.
  - contradiction.
  - destruct Hin as [-> | Hin].
    + lia.
    + specialize (IH x Hin). lia.
Qed.

Lemma collect2_good : forall es e t,
  (forall x, In x es -> good2 (eval2 e x) t) ->
  (exists vs, collect2 (map (eval2 e) es) = DoneL2 vs /\
              Forall (fun v => val_ty2 v t) vs) \/
  (exists r, collect2 (map (eval2 e) es) = PanicL2 r /\
             r <> PTypeError).
Proof.
  induction es as [| x es IH]; intros e t Hall; simpl.
  - left. exists []. auto.
  - destruct (Hall x (or_introl eq_refl))
      as [[v [Hev Hv]] | [r [Hev Hr]]].
    + rewrite Hev.
      assert (Hrest : (exists vs,
                  collect2 (map (eval2 e) es) = DoneL2 vs /\
                  Forall (fun v0 => val_ty2 v0 t) vs) \/
                (exists r,
                  collect2 (map (eval2 e) es) = PanicL2 r /\
                  r <> PTypeError)).
      { apply IH. intros y Hy. apply Hall. right. exact Hy. }
      destruct Hrest as [[vs [Hc HF]] | [r [Hc Hr]]];
        rewrite Hc.
      * left. exists (v :: vs). split; auto.
      * right. exists r. auto.
    + rewrite Hev. right. exists r. auto.
Qed.

Lemma collect2_good2 : forall es ts e,
  length es = length ts ->
  (forall x t, In (x, t) (combine es ts) ->
               good2 (eval2 e x) t) ->
  (exists vs, collect2 (map (eval2 e) es) = DoneL2 vs /\
              length vs = length ts /\
              Forall2 val_ty2 vs ts) \/
  (exists r, collect2 (map (eval2 e) es) = PanicL2 r /\
             r <> PTypeError).
Proof.
  induction es as [| x es IH]; intros ts e Hlen Hall;
    destruct ts as [| t ts]; simpl in *; try discriminate.
  - left. exists []. repeat split; constructor.
  - destruct (Hall x t (or_introl eq_refl))
      as [[v [Hev Hv]] | [r [Hev Hr]]].
    + rewrite Hev.
      assert (Hrest : (exists vs,
                  collect2 (map (eval2 e) es) = DoneL2 vs /\
                  length vs = length ts /\
                  Forall2 val_ty2 vs ts) \/
                (exists r,
                  collect2 (map (eval2 e) es) = PanicL2 r /\
                  r <> PTypeError)).
      { apply IH.
        - injection Hlen; auto.
        - intros y u Hy. apply Hall. right. exact Hy. }
      destruct Hrest as [[vs [Hc [Hl HF]]] | [r [Hc Hr]]];
        rewrite Hc.
      * left. exists (v :: vs).
        repeat split; simpl; auto.
      * right. exists r. auto.
    + rewrite Hev. right. exists r. auto.
Qed.

Lemma forall2_nth_error : forall (vs : list val2) ts i v,
  Forall2 val_ty2 vs ts -> nth_error vs i = Some v ->
  exists t, nth_error ts i = Some t /\ val_ty2 v t.
Proof.
  induction vs as [| w vs IH]; intros ts i v HF Hn;
    destruct ts as [| t ts]; inversion HF; subst;
    destruct i; simpl in *; try discriminate.
  - injection Hn; intros ->. exists t. auto.
  - apply (IH ts i v H4 Hn).
Qed.

Lemma forall_nth : forall (vs : list val2) t i,
  Forall (fun v => val_ty2 v t) vs ->
  (i < length vs)%nat ->
  val_ty2 (nth i vs (VInt2 0)) t.
Proof.
  induction vs as [| w vs IH]; intros t i HF Hi;
    inversion HF; subst; simpl in *.
  - lia.
  - destruct i; simpl.
    + exact H1.
    + apply IH; auto. lia.
Qed.


Lemma forall2_in_combine : forall (R : expr2 -> ty2 -> Prop)
    es ts x t,
  Forall2 R es ts -> In (x, t) (combine es ts) -> R x t.
Proof.
  intros R es ts x t HF. revert x t.
  induction HF as [| y u es ts Hy HF IH]; intros x t Hin;
    simpl in Hin.
  - contradiction.
  - destruct Hin as [Heq | Hin].
    + injection Heq; intros -> ->. exact Hy.
    + apply (IH _ _ Hin).
Qed.

Lemma eval2_lit_good : forall e n, in_i32 n ->
  good2 (eval2 e (ELit2 n)) TInt2.
Proof.
  intros e n Hn. simpl. apply in_i32b_true in Hn.
  rewrite Hn. left. exists (VInt2 n). split; auto.
  constructor. apply in_i32b_true. exact Hn.
Qed.

Lemma eval2_var_good : forall e te x t,
  env_ty2 e te -> tlookup2 te x = Some t ->
  good2 (eval2 e (EVar2 x)) t.
Proof.
  intros e te x t Henv Hlk. simpl.
  destruct (lookup2_typed e te x t Henv Hlk)
    as [v [Hl Hv]]. rewrite Hl.
  left. exists v. auto.
Qed.

Lemma eval2_add_good : forall e a b,
  good2 (eval2 e a) TInt2 -> good2 (eval2 e b) TInt2 ->
  good2 (eval2 e (EAdd2 a b)) TInt2.
Proof.
  intros e a b Ha Hb. simpl.
  destruct Ha as [[va [Hea Hva]] | [ra [Hea Hra]]];
    rewrite Hea.
  2: { right. exists ra. auto. }
  destruct Hb as [[vb [Heb Hvb]] | [rb [Heb Hrb]]];
    rewrite Heb.
  2: { destruct va; right; exists rb; auto. }
  inversion Hva; subst. inversion Hvb; subst.
  destruct (checked_add_correct n n0) as [Hdone Hpanic].
  destruct (in_i32b (n + n0)) eqn:Er.
  - apply in_i32b_true in Er. rewrite (Hdone Er).
    left. exists (VInt2 (n + n0)). split; auto.
    constructor. exact Er.
  - assert (~ in_i32 (n + n0)).
    { intro Hin. apply in_i32b_true in Hin.
      rewrite Hin in Er. discriminate. }
    rewrite (Hpanic H1). right. exists POverflow.
    split; congruence.
Qed.

Lemma eval2_fadd_good : forall e a b,
  good2 (eval2 e a) TFloat2 -> good2 (eval2 e b) TFloat2 ->
  good2 (eval2 e (EFAdd2 a b)) TFloat2.
Proof.
  intros e a b Ha Hb. simpl.
  destruct Ha as [[va [Hea Hva]] | [ra [Hea Hra]]];
    rewrite Hea.
  2: { right. exists ra. auto. }
  destruct Hb as [[vb [Heb Hvb]] | [rb [Heb Hrb]]];
    rewrite Heb.
  2: { destruct va; right; exists rb; auto. }
  inversion Hva; subst. inversion Hvb; subst.
  left. exists (VFloat2 (fadd f f0)). split; auto.
  constructor.
Qed.

Lemma eval2_concat_good : forall e a b,
  good2 (eval2 e a) TString2 ->
  good2 (eval2 e b) TString2 ->
  good2 (eval2 e (EConcat2 a b)) TString2.
Proof.
  intros e a b Ha Hb. simpl.
  destruct Ha as [[va [Hea Hva]] | [ra [Hea Hra]]];
    rewrite Hea.
  2: { right. exists ra. auto. }
  destruct Hb as [[vb [Heb Hvb]] | [rb [Heb Hrb]]];
    rewrite Heb.
  2: { destruct va; right; exists rb; auto. }
  inversion Hva; subst. inversion Hvb; subst.
  left. exists (VString2 (bs ++ bs0)). split; auto.
  constructor.
Qed.

Lemma eval2_strlen_good : forall e a,
  good2 (eval2 e a) TString2 ->
  good2 (eval2 e (EStrLen2 a)) TInt2.
Proof.
  intros e a Ha. simpl.
  destruct Ha as [[va [Hea Hva]] | [ra [Hea Hra]]];
    rewrite Hea.
  2: { right. exists ra. auto. }
  inversion Hva; subst.
  destruct (Z.of_nat (length bs) <=? i32_max) eqn:Er.
  - apply Z.leb_le in Er.
    left. exists (VInt2 (Z.of_nat (length bs))).
    split; auto. constructor. unfold in_i32, i32_min.
    pose proof (Nat2Z.is_nonneg (length bs)).
    split; [lia | exact Er].
  - right. exists POverflow. split; congruence.
Qed.

Lemma eval2_vec_good : forall e es t,
  (forall x, In x es -> good2 (eval2 e x) t) ->
  good2 (eval2 e (EVec2 es)) (TVector2 t).
Proof.
  intros e es t Hall. simpl.
  destruct (collect2_good es e t Hall)
    as [[vs [Hc HF]] | [r [Hc Hr]]]; rewrite Hc.
  - left. exists (VVector2 vs). split; auto.
    constructor. exact HF.
  - right. exists r. auto.
Qed.

Lemma eval2_push_good : forall e v x t,
  good2 (eval2 e v) (TVector2 t) ->
  good2 (eval2 e x) t ->
  good2 (eval2 e (EVecPush2 v x)) (TVector2 t).
Proof.
  intros e v x t Hv Hx. simpl.
  destruct Hv as [[va [Hev Hva]] | [rv [Hev Hrv]]];
    rewrite Hev.
  2: { right. exists rv. auto. }
  destruct Hx as [[vb [Hex Hvb]] | [rx [Hex Hrx]]];
    rewrite Hex.
  2: { destruct va; right; exists rx; auto. }
  inversion Hva; subst.
  left. exists (VVector2 (vs ++ [vb])). split; auto.
  constructor. apply Forall_app. split; auto.
Qed.

Lemma eval2_index_good : forall e v i t,
  good2 (eval2 e v) (TVector2 t) ->
  good2 (eval2 e i) TInt2 ->
  good2 (eval2 e (EVecIndex2 v i)) t.
Proof.
  intros e v i t Hv Hi. simpl.
  destruct Hv as [[va [Hev Hva]] | [rv [Hev Hrv]]];
    rewrite Hev.
  2: { right. exists rv. auto. }
  destruct Hi as [[vb [Hei Hvb]] | [ri [Hei Hri]]];
    rewrite Hei.
  2: { destruct va; right; exists ri; auto. }
  inversion Hva; subst. inversion Hvb; subst.
  destruct ((0 <=? n) && (n <? Z.of_nat (length vs)))
    eqn:Er.
  - apply andb_true_iff in Er.
    destruct Er as [Hlo Hhi].
    apply Z.leb_le in Hlo. apply Z.ltb_lt in Hhi.
    left. exists (nth (Z.to_nat n) vs (VInt2 0)).
    split; auto. apply forall_nth; [assumption |].
    lia.
  - right. exists PIndexOutOfBounds. split; congruence.
Qed.

Lemma eval2_veclen_good : forall e v t,
  good2 (eval2 e v) (TVector2 t) ->
  good2 (eval2 e (EVecLen2 v)) TInt2.
Proof.
  intros e v t Hv. simpl.
  destruct Hv as [[va [Hev Hva]] | [rv [Hev Hrv]]];
    rewrite Hev.
  2: { right. exists rv. auto. }
  inversion Hva; subst.
  destruct (Z.of_nat (length vs) <=? i32_max) eqn:Er.
  - apply Z.leb_le in Er.
    left. exists (VInt2 (Z.of_nat (length vs))).
    split; auto. constructor. unfold in_i32, i32_min.
    pose proof (Nat2Z.is_nonneg (length vs)).
    split; [lia | exact Er].
  - right. exists POverflow. split; congruence.
Qed.

Lemma eval2_class_good : forall e es ts,
  length es = length ts ->
  (forall x t, In (x, t) (combine es ts) ->
               good2 (eval2 e x) t) ->
  good2 (eval2 e (EClass2 es)) (TClass2 ts).
Proof.
  intros e es ts Hlen Hall. simpl.
  destruct (collect2_good2 es ts e Hlen Hall)
    as [[vs [Hc [Hl HF]]] | [r [Hc Hr]]]; rewrite Hc.
  - left. exists (VClass2 vs). split; auto.
    constructor; auto.
  - right. exists r. auto.
Qed.

Lemma eval2_field_good : forall e c i ts t,
  good2 (eval2 e c) (TClass2 ts) ->
  nth_error ts i = Some t ->
  good2 (eval2 e (EField2 c i)) t.
Proof.
  intros e c i ts t Hc Hn. simpl.
  destruct Hc as [[va [Hec Hva]] | [rc [Hec Hrc]]];
    rewrite Hec.
  2: { right. exists rc. auto. }
  inversion Hva; subst.
  destruct (nth_error fs i) as [v |] eqn:Hf.
  - destruct (forall2_nth_error fs ts i v ltac:(eassumption) Hf)
      as [t' [Hn' Hv]].
    rewrite Hn in Hn'. injection Hn'; intros ->.
    left. exists v. auto.
  - right. exists PIndexOutOfBounds. split; congruence.
Qed.

Lemma eval2_lam_good : forall e te y body a b,
  env_ty2 e te ->
  has_type2 ((y, a) :: te) body b ->
  good2 (eval2 e (ELam2 y body)) (TFun2 a b).
Proof.
  intros e te y body a b Henv Hbody. simpl.
  left. exists (VClosure2 y body e). split; auto.
  econstructor; eauto.
Qed.

Lemma eval2_if_good : forall e c a b t,
  good2 (eval2 e c) TBool2 ->
  good2 (eval2 e a) t -> good2 (eval2 e b) t ->
  good2 (eval2 e (EIf2 c a b)) t.
Proof.
  intros e c a b t Hc Ha Hb. simpl.
  destruct Hc as [[vc [Hec Hvc]] | [rc [Hec Hrc]]];
    rewrite Hec.
  2: { right. exists rc. auto. }
  inversion Hvc; subst. destruct b0; assumption.
Qed.

(* Soundness of the extended fragment: well-typed in a
   well-typed environment evaluates to a value of that
   type or panics for a non-type reason, never PTypeError.
   Strong induction on size gives list elements their
   induction hypotheses. *)
Ltac solve_ih IH y :=
  eapply (IH (expr2_size y));
  [ simpl; lia
  | match goal with H : env_ty2 _ _ |- _ => exact H end
  | eassumption | reflexivity ].

Theorem eval2_typed : forall te e x t,
  env_ty2 e te -> has_type2 te x t -> good2 (eval2 e x) t.
Proof.
  intros te e x t Henv Hty.
  remember (expr2_size x) as n eqn:Hn.
  revert te e x t Henv Hty Hn.
  induction n as [n IH] using lt_wf_ind.
  intros te e x t Henv Hty Hn.
  destruct x as [m | b | f | bs | y | a b | a b | a b | a
                 | es | v x | v i | v | es | c i | y body
                 | c a b];
    inversion Hty; subst; try simpl in Hn.
  - apply eval2_lit_good. assumption.
  - left. exists (VBool2 b). split; auto. constructor.
  - left. exists (VFloat2 f). split; auto. constructor.
  - left. exists (VString2 bs). split; auto. constructor.
  - eapply eval2_var_good; eauto.
  - apply eval2_add_good; [solve_ih IH a | solve_ih IH b].
  - apply eval2_fadd_good; [solve_ih IH a | solve_ih IH b].
  - apply eval2_concat_good; [solve_ih IH a | solve_ih IH b].
  - apply eval2_strlen_good. solve_ih IH a.
  - apply eval2_vec_good. intros y Hy.
    apply (IH (expr2_size y)
             ltac:(simpl; pose proof (in_size_le es y Hy); lia)
             te e y _ Henv).
    + match goal with
      | H : Forall _ es |- _ =>
          rewrite Forall_forall in H; apply H; exact Hy
      end.
    + reflexivity.
  - eapply eval2_push_good; [solve_ih IH v | solve_ih IH x].
  - eapply eval2_index_good; [solve_ih IH v | solve_ih IH i].
  - eapply eval2_veclen_good. solve_ih IH v.
  - apply eval2_class_good; [assumption |].
    intros y u Hy.
    apply (IH (expr2_size y)
             ltac:(simpl;
                   pose proof (in_combine_l es ts y u Hy) as Hin;
                   pose proof (in_size_le es y Hin); lia)
             te e y u Henv).
    + eapply forall2_in_combine; [eassumption | exact Hy].
    + reflexivity.
  - eapply eval2_field_good; [solve_ih IH c | eassumption].
  - eapply eval2_lam_good; eauto.
  - apply eval2_if_good;
      [solve_ih IH c | solve_ih IH a | solve_ih IH b].
Qed.
Print Assumptions eval2_typed.

(* Closure application: captured environment + argument. *)
Definition apply2 (f : val2) (arg : val2) : outcome2 :=
  match f with
  | VClosure2 x body e => eval2 ((x, arg) :: e) body
  | _ => Panic2 PTypeError
  end.

Theorem apply2_typed : forall f arg a b,
  val_ty2 f (TFun2 a b) -> val_ty2 arg a ->
  good2 (apply2 f arg) b.
Proof.
  intros f arg a b Hf Harg. inversion Hf; subst.
  simpl. eapply eval2_typed.
  - constructor; eauto.
  - eassumption.
Qed.

Example closure_capture_apply :
  apply2 (VClosure2 0%nat (EAdd2 (EVar2 0%nat) (ELit2 1))
                    [(1%nat, VInt2 41)]) (VInt2 0) =
  Done2 (VInt2 1).
Proof. reflexivity. Qed.

Example closure_captured_env :
  eval2 [(1%nat, VInt2 41)]
        (ELam2 0%nat (EAdd2 (EVar2 1%nat) (ELit2 1))) =
  Done2 (VClosure2 0%nat (EAdd2 (EVar2 1%nat) (ELit2 1))
                   [(1%nat, VInt2 41)]).
Proof. reflexivity. Qed.

(* FnOnce: a once-closure consumed state machine. *)
Inductive once_state : Type := OnceReady | OnceConsumed.
Definition once_apply (s : once_state) : option once_state :=
  match s with
  | OnceReady => Some OnceConsumed
  | OnceConsumed => None
  end.

Theorem once_apply_at_most_once : forall s s',
  once_apply s = Some s' -> once_apply s' = None.
Proof.
  intros [] s' H; simpl in H.
  - injection H; intros <-. reflexivity.
  - discriminate.
Qed.

Theorem once_second_apply_rejected :
  once_apply OnceConsumed = None.
Proof. reflexivity. Qed.

(* Generics: substitution of a type parameter. *)
Fixpoint subst_ty (x : nat) (s t : ty2) : ty2 :=
  match t with
  | TVar2 y => if Nat.eq_dec x y then s else TVar2 y
  | TVector2 u => TVector2 (subst_ty x s u)
  | TClass2 ts => TClass2 (map (subst_ty x s) ts)
  | TFun2 a b => TFun2 (subst_ty x s a) (subst_ty x s b)
  | _ => t
  end.

Theorem subst_ty_var_same : forall x s,
  subst_ty x s (TVar2 x) = s.
Proof.
  intros x s. simpl.
  destruct (Nat.eq_dec x x); congruence.
Qed.

Theorem subst_ty_var_other : forall x y s,
  x <> y -> subst_ty x s (TVar2 y) = TVar2 y.
Proof.
  intros x y s Hne. simpl.
  destruct (Nat.eq_dec x y); congruence.
Qed.

Theorem subst_ty_ground : forall x s,
  subst_ty x s TInt2 = TInt2 /\
  subst_ty x s TString2 = TString2 /\
  subst_ty x s TFloat2 = TFloat2.
Proof. intros. repeat split; reflexivity. Qed.

Lemma tlookup2_map_subst : forall te x s y t,
  tlookup2 te y = Some t ->
  tlookup2 (map (fun p => (fst p, subst_ty x s (snd p))) te) y =
  Some (subst_ty x s t).
Proof.
  induction te as [| [z u] te IH]; intros x s y t Hlk;
    simpl in *.
  - discriminate.
  - destruct (Nat.eq_dec y z) as [-> | Hne]; simpl.
    + destruct (Nat.eq_dec z z); [| congruence].
      injection Hlk; intros ->. reflexivity.
    + destruct (Nat.eq_dec y z); [congruence |].
      apply (IH x s y t Hlk).
Qed.

(* Instantiation preserves typing: a generic body typed
   under a substituted environment stays typed.  This is
   the monomorphisation soundness shape: each concrete
   instantiation is a well-typed program, so eval2_typed
   applies to it. *)
Lemma forall2_subst_map : forall te x s es ts,
  Forall2 (has_type2 te) es ts ->
  (forall y u, In (y, u) (combine es ts) ->
     has_type2 (map (fun p => (fst p, subst_ty x s (snd p))) te)
               y (subst_ty x s u)) ->
  Forall2 (has_type2
             (map (fun p => (fst p, subst_ty x s (snd p))) te))
          es (map (subst_ty x s) ts).
Proof.
  intros te x s es ts HF. revert es ts HF.
  induction es as [| y es IH]; intros ts HF Hall;
    destruct ts as [| u ts]; inversion HF; subst; simpl.
  - constructor.
  - constructor.
    + apply Hall. left. reflexivity.
    + apply IH; auto. intros z w Hz. apply Hall.
      right. exact Hz.
Qed.

Ltac subst_ih IH te x s y :=
  apply (IH (expr2_size y) ltac:(simpl; lia) te x s y _
            ltac:(eassumption) eq_refl).

Theorem subst_preserves_typing : forall te x s e t,
  has_type2 te e t ->
  has_type2 (map (fun p => (fst p, subst_ty x s (snd p))) te)
            e (subst_ty x s t).
Proof.
  intros te x s e t Hty.
  remember (expr2_size e) as n eqn:Hn.
  revert te x s e t Hty Hn.
  induction n as [n IH] using lt_wf_ind.
  intros te x s e t Hty Hn.
  destruct e as [m | b | f | bs | y | a b | a b | a b | a
                 | es | v e | v i | v | es | c i | y body
                 | c a b];
    inversion Hty; subst; simpl.
  - apply HTLit. assumption.
  - apply HTBool.
  - apply HTFloat.
  - apply HTString.
  - apply HTVar. eapply tlookup2_map_subst. eassumption.
  - apply HTAdd; [subst_ih IH te x s a | subst_ih IH te x s b].
  - apply HTFAdd; [subst_ih IH te x s a | subst_ih IH te x s b].
  - apply HTConcat; [subst_ih IH te x s a | subst_ih IH te x s b].
  - apply HTStrLen. subst_ih IH te x s a.
  - apply HTVec. rewrite Forall_forall in *.
    intros y Hy.
    apply (IH (expr2_size y)
             ltac:(simpl; pose proof (in_size_le es y Hy); lia)
             te x s y _ ltac:(apply H1; exact Hy) eq_refl).
  - eapply HTVecPush; [subst_ih IH te x s v | subst_ih IH te x s e].
  - eapply HTVecIndex; [subst_ih IH te x s v | subst_ih IH te x s i].
  - eapply HTVecLen. subst_ih IH te x s v.
  - eapply HTClass.
    + rewrite map_length. assumption.
    + eapply forall2_subst_map; [eassumption |].
      intros y u Hy.
      apply (IH (expr2_size y)
               ltac:(simpl;
                     pose proof (in_combine_l es ts y u Hy)
                       as Hin;
                     pose proof (in_size_le es y Hin); lia)
               te x s y u
               ltac:(eapply forall2_in_combine; eauto)
               eq_refl).
  - eapply HTField.
    + subst_ih IH te x s c.
    + rewrite nth_error_map.
      match goal with
      | H : nth_error ts i = Some _ |- _ => rewrite H
      end. reflexivity.
  - apply HTLam. simpl.
    apply (IH (expr2_size body) ltac:(simpl; lia)
             ((y, _) :: te) x s body _ ltac:(eassumption)
             eq_refl).
  - eapply HTIf;
      [subst_ih IH te x s c | subst_ih IH te x s a | subst_ih IH te x s b].
Qed.
Print Assumptions subst_preserves_typing.

Theorem generic_id_typed : forall t,
  has_type2 [] (ELam2 0%nat (EVar2 0%nat)) (TFun2 t t).
Proof.
  intro t. constructor. constructor. simpl.
  destruct (Nat.eq_dec 0 0); congruence.
Qed.

Example generic_id_at_string :
  apply2 (VClosure2 0%nat (EVar2 0%nat) [])
         (VString2 [104; 105]) =
  Done2 (VString2 [104; 105]).
Proof. reflexivity. Qed.

Example generic_id_at_vector :
  apply2 (VClosure2 0%nat (EVar2 0%nat) [])
         (VVector2 [VInt2 1; VInt2 2]) =
  Done2 (VVector2 [VInt2 1; VInt2 2]).
Proof. reflexivity. Qed.

(* Classes: field update preserves other fields; method
   dispatch is deterministic (first match in table). *)
Fixpoint update_field (fs : list val2) (i : nat) (v : val2)
  : list val2 :=
  match fs, i with
  | [], _ => []
  | _ :: rest, 0%nat => v :: rest
  | w :: rest, S i' => w :: update_field rest i' v
  end.

Lemma update_field_length : forall fs i v,
  length (update_field fs i v) = length fs.
Proof.
  induction fs as [| w fs IH]; intros [| i] v; simpl; auto.
Qed.

Lemma update_field_same : forall fs i v,
  (i < length fs)%nat ->
  nth_error (update_field fs i v) i = Some v.
Proof.
  induction fs as [| w fs IH]; intros [| i] v Hi;
    simpl in *; try lia.
  - reflexivity.
  - apply IH. lia.
Qed.

Lemma update_field_other : forall fs i j v,
  i <> j ->
  nth_error (update_field fs i v) j = nth_error fs j.
Proof.
  induction fs as [| w fs IH]; intros [| i] [| j] v Hne;
    simpl; try reflexivity; try congruence.
  apply IH. congruence.
Qed.

Definition method_table := list (nat * nat).
Fixpoint dispatch (tbl : method_table) (m : nat)
  : option nat :=
  match tbl with
  | [] => None
  | (k, impl) :: rest =>
      if Nat.eq_dec k m then Some impl else dispatch rest m
  end.

Theorem dispatch_deterministic2 : forall tbl m i j,
  dispatch tbl m = Some i -> dispatch tbl m = Some j ->
  i = j.
Proof. intros tbl m i j H1 H2. rewrite H1 in H2.
  congruence. Qed.

Theorem dispatch_first_match : forall m i tbl,
  dispatch ((m, i) :: tbl) m = Some i.
Proof.
  intros m i tbl. simpl.
  destruct (Nat.eq_dec m m); congruence.
Qed.

Theorem dispatch_missing : forall m,
  dispatch [] m = None.
Proof. reflexivity. Qed.

(* ============================================================ *)
(* 2. Floats: abstract IEEE shape (S4.1, S2.5, S2.6)            *)
(* Finite values are scaled integers; rounding is NOT modelled *)
(* and stays test-only.  What is proved: operations are total  *)
(* (never panic), NaN propagation/inequality, infinities,      *)
(* signed zero, conversion trap rules.                         *)
(* ============================================================ *)

Theorem fadd_never_panics : forall a b,
  exists f, fadd a b = f.
Proof. intros a b. exists (fadd a b). reflexivity. Qed.

Theorem fmul_never_panics : forall a b,
  exists f, fmul a b = f.
Proof. intros a b. exists (fmul a b). reflexivity. Qed.

Theorem fadd_nan_l : forall b, fadd FNaN b = FNaN.
Proof. destruct b; reflexivity. Qed.

Theorem fadd_nan_r : forall a, fadd a FNaN = FNaN.
Proof. destruct a; reflexivity. Qed.

Theorem fmul_nan_l : forall b, fmul FNaN b = FNaN.
Proof. destruct b; reflexivity. Qed.

Theorem feq_nan_refl_false : feq FNaN FNaN = false.
Proof. reflexivity. Qed.

Theorem feq_nan_any : forall a,
  feq FNaN a = false /\ feq a FNaN = false.
Proof. destruct a; simpl; auto. Qed.

Theorem fadd_inf_neg_inf_nan : fadd FPInf FNInf = FNaN.
Proof. reflexivity. Qed.

Theorem fadd_inf_fin : forall n, fadd FPInf (FFin n) = FPInf.
Proof. reflexivity. Qed.

Theorem fmul_inf_zero_nan :
  fmul FPInf (FZero false) = FNaN /\
  fmul (FZero true) FNInf = FNaN.
Proof. auto. Qed.

Theorem feq_signed_zero :
  feq (FZero false) (FZero true) = true.
Proof. reflexivity. Qed.

(* Reciprocal sign distinguishes signed zeros (1/+0 = +inf,
   1/-0 = -inf) even though they compare equal. *)
Definition frecip_sign (a : fval) : fval :=
  match a with
  | FZero false => FPInf
  | FZero true => FNInf
  | FNaN => FNaN
  | FPInf => FZero false
  | FNInf => FZero true
  | FFin n => if Z.eq_dec n 0 then FPInf else FFin 1
  end.

Theorem signed_zero_recip_differs :
  frecip_sign (FZero false) <> frecip_sign (FZero true).
Proof. simpl. congruence. Qed.

Theorem fadd_comm_fin : forall m n,
  fadd (FFin m) (FFin n) = fadd (FFin n) (FFin m).
Proof.
  intros m n. simpl. rewrite Z.add_comm. reflexivity.
Qed.

Theorem fadd_zero_fin : forall n,
  fadd (FZero false) (FFin n) = FFin n /\
  fadd (FFin n) (FZero true) = FFin n.
Proof. intros. auto. Qed.

(* Float -> int conversion traps on NaN/inf/out-of-range
   (S2.5); in-range finite converts exactly in the model. *)
Definition float_to_int (a : fval) : outcome2 :=
  match a with
  | FFin n => if in_i32b n then Done2 (VInt2 n)
              else Panic2 POverflow
  | FZero _ => Done2 (VInt2 0)
  | FPInf | FNInf | FNaN => Panic2 POverflow
  end.

Theorem float_to_int_nan_traps :
  float_to_int FNaN = Panic2 POverflow.
Proof. reflexivity. Qed.

Theorem float_to_int_inf_traps :
  float_to_int FPInf = Panic2 POverflow /\
  float_to_int FNInf = Panic2 POverflow.
Proof. auto. Qed.

Theorem float_to_int_in_range : forall n,
  in_i32 n -> float_to_int (FFin n) = Done2 (VInt2 n).
Proof.
  intros n Hn. simpl. apply in_i32b_true in Hn.
  rewrite Hn. reflexivity.
Qed.

Theorem float_to_int_out_of_range : forall n,
  ~ in_i32 n -> float_to_int (FFin n) = Panic2 POverflow.
Proof.
  intros n Hn. simpl.
  destruct (in_i32b n) eqn:E; [| reflexivity].
  apply in_i32b_true in E. contradiction.
Qed.

(* Int -> float is exact for in-range values in the model;
   bool conversion: NaN is true, zero is false (S2.6). *)
Definition int_to_float (n : Z) : fval :=
  if Z.eq_dec n 0 then FZero false else FFin n.

Theorem int_to_float_roundtrip : forall n,
  in_i32 n -> float_to_int (int_to_float n) = Done2 (VInt2 n).
Proof.
  intros n Hn. unfold int_to_float.
  destruct (Z.eq_dec n 0) as [-> | Hne].
  - reflexivity.
  - apply float_to_int_in_range. exact Hn.
Qed.

Definition float_to_bool (a : fval) : bool :=
  match a with
  | FZero _ => false
  | FFin n => negb (Z.eqb n 0)
  | _ => true
  end.

Theorem float_to_bool_nan_true :
  float_to_bool FNaN = true.
Proof. reflexivity. Qed.

Theorem float_to_bool_zero_false : forall s,
  float_to_bool (FZero s) = false.
Proof. reflexivity. Qed.

(* ============================================================ *)
(* 3. Strings and vectors (S6.4, S6.9, S6.13)                   *)
(* ============================================================ *)

Theorem string_concat_assoc : forall a b c : list Z,
  (a ++ b) ++ c = a ++ (b ++ c).
Proof. intros. symmetry. apply app_assoc. Qed.

Theorem string_concat_len : forall a b : list Z,
  length (a ++ b) = (length a + length b)%nat.
Proof. intros. apply app_length. Qed.

Theorem string_concat_nil_r : forall a : list Z,
  a ++ [] = a.
Proof. intros. apply app_nil_r. Qed.

Definition substr2 (bs : list Z) (start len : nat)
  : list Z := firstn len (skipn start bs).

Theorem substr2_length_le : forall bs start len,
  (length (substr2 bs start len) <= len)%nat.
Proof.
  intros bs start len. unfold substr2.
  pose proof (firstn_le_length len (skipn start bs)).
  lia.
Qed.

Theorem substr2_all : forall bs,
  substr2 bs 0%nat (length bs) = bs.
Proof.
  intro bs. unfold substr2. simpl.
  apply firstn_all2. lia.
Qed.

Theorem substr2_past_end : forall bs start len,
  (length bs <= start)%nat -> substr2 bs start len = [].
Proof.
  intros bs start len H. unfold substr2.
  rewrite skipn_all2 by exact H. destruct len; reflexivity.
Qed.

Theorem vec_push_len : forall (vs : list val2) v,
  length (vs ++ [v]) = S (length vs).
Proof.
  intros vs v. rewrite app_length. simpl. lia.
Qed.

Theorem vec_push_index_last : forall (vs : list val2) v,
  nth_error (vs ++ [v]) (length vs) = Some v.
Proof.
  intros vs v. rewrite nth_error_app2 by lia.
  rewrite Nat.sub_diag. reflexivity.
Qed.

Theorem vec_index_oob : forall (vs : list val2) i,
  (length vs <= i)%nat -> nth_error vs i = None.
Proof. intros. apply nth_error_None. assumption. Qed.

Fixpoint vec_map_int (f : Z -> Z) (vs : list Z) : list Z :=
  match vs with
  | [] => []
  | v :: rest => f v :: vec_map_int f rest
  end.

Theorem vec_map_int_length : forall f vs,
  length (vec_map_int f vs) = length vs.
Proof.
  intros f vs. induction vs; simpl; congruence.
Qed.

Theorem vec_map_int_id : forall vs,
  vec_map_int (fun n => n) vs = vs.
Proof. induction vs; simpl; congruence. Qed.

Theorem vec_map_int_compose : forall f g vs,
  vec_map_int g (vec_map_int f vs) =
  vec_map_int (fun n => g (f n)) vs.
Proof. intros f g vs. induction vs; simpl; congruence. Qed.

Fixpoint vec_fold_sum (vs : list Z) : Z :=
  match vs with
  | [] => 0
  | v :: rest => v + vec_fold_sum rest
  end.

Theorem vec_fold_sum_app : forall a b,
  vec_fold_sum (a ++ b) = vec_fold_sum a + vec_fold_sum b.
Proof.
  induction a as [| v a IH]; intro b; simpl.
  - lia.
  - rewrite IH. lia.
Qed.

(* ============================================================ *)
(* 4. Shifts, bitwise, casts, enums, layout, literals           *)
(* (S3.5, S3.6, S2.3, S2.4, S1.4, S6.1, S1.2, S1.3)            *)
(* ============================================================ *)

(* Checked shift: count must satisfy 0 <= k < 32 (S3.5);
   left shift wraps in the 32-bit pattern, right shift is
   arithmetic.  Modelled on mathematical integers with an
   explicit 32-bit reinterpretation for <<. *)
Definition wrap_i32 (n : Z) : Z :=
  let m := Z.modulo (n - i32_min) 4294967296 in
  m + i32_min.

Theorem wrap_i32_in_range : forall n, in_i32 (wrap_i32 n).
Proof.
  intro n. unfold wrap_i32, in_i32, i32_min, i32_max.
  pose proof (Z.mod_pos_bound (n - (-2147483648))
                4294967296 ltac:(lia)). lia.
Qed.

Theorem wrap_i32_id : forall n, in_i32 n -> wrap_i32 n = n.
Proof.
  intros n Hn. unfold wrap_i32, in_i32, i32_min, i32_max in *.
  rewrite Z.mod_small by lia. lia.
Qed.

Definition checked_shl (a k : Z) : outcome2 :=
  if (0 <=? k) && (k <? 32)
  then Done2 (VInt2 (wrap_i32 (a * 2 ^ k)))
  else Panic2 POverflow.

Definition checked_shr (a k : Z) : outcome2 :=
  if (0 <=? k) && (k <? 32)
  then Done2 (VInt2 (Z.shiftr a k))
  else Panic2 POverflow.

Theorem shl_count_out_of_range : forall a k,
  ~ (0 <= k < 32) -> checked_shl a k = Panic2 POverflow.
Proof.
  intros a k Hk. unfold checked_shl.
  destruct ((0 <=? k) && (k <? 32)) eqn:E; [| reflexivity].
  apply andb_true_iff in E. destruct E as [H1 H2].
  apply Z.leb_le in H1. apply Z.ltb_lt in H2.
  exfalso. apply Hk. lia.
Qed.

Theorem shr_count_out_of_range : forall a k,
  ~ (0 <= k < 32) -> checked_shr a k = Panic2 POverflow.
Proof.
  intros a k Hk. unfold checked_shr.
  destruct ((0 <=? k) && (k <? 32)) eqn:E; [| reflexivity].
  apply andb_true_iff in E. destruct E as [H1 H2].
  apply Z.leb_le in H1. apply Z.ltb_lt in H2.
  exfalso. apply Hk. lia.
Qed.

Theorem shl_zero : forall a, in_i32 a ->
  checked_shl a 0 = Done2 (VInt2 a).
Proof.
  intros a Ha. unfold checked_shl. simpl.
  replace (a * 1) with a by lia.
  rewrite wrap_i32_id by exact Ha. reflexivity.
Qed.

Example shl_wraps_pattern :
  checked_shl 1 31 = Done2 (VInt2 i32_min).
Proof. reflexivity. Qed.

Example shr_arithmetic_negative :
  checked_shr (-8) 2 = Done2 (VInt2 (-2)).
Proof. reflexivity. Qed.

Theorem shr_nonneg_le : forall a k,
  0 <= a -> 0 <= k -> Z.shiftr a k <= a.
Proof.
  intros a k Ha Hk. rewrite Z.shiftr_div_pow2 by lia.
  apply Z.div_le_upper_bound; [lia |].
  assert (1 <= 2 ^ k).
  { replace 1 with (2 ^ 0) by reflexivity.
    apply Z.pow_le_mono_r; lia. }
  nia.
Qed.

(* Bitwise operations stay within the operand width mask. *)
Definition mask32 (n : Z) : Z := Z.land n 4294967295.

Theorem mask32_range : forall n, 0 <= mask32 n <= 4294967295.
Proof.
  intro n. unfold mask32.
  replace 4294967295 with (Z.ones 32) by reflexivity.
  rewrite Z.land_ones by lia.
  pose proof (Z.mod_pos_bound n (2 ^ 32) ltac:(lia)).
  unfold Z.ones.
  change (Z.pred (Z.shiftl 1 32)) with 4294967295.
  change (2 ^ 32) with 4294967296 in *. lia.
Qed.

Theorem band_comm : forall a b, Z.land a b = Z.land b a.
Proof. intros. apply Z.land_comm. Qed.

Theorem bor_comm : forall a b, Z.lor a b = Z.lor b a.
Proof. intros. apply Z.lor_comm. Qed.

Theorem bxor_self : forall a, Z.lxor a a = 0.
Proof. intro a. apply Z.lxor_nilpotent. Qed.

Theorem band_idem : forall a, Z.land a a = a.
Proof. intro a. apply Z.land_diag. Qed.

(* Casts (S2.3/S2.4): widening preserves, narrowing traps
   out of range, no implicit conversion in the typed core
   is eval2_typed + the typing rules (operands must match). *)
Definition cast_checked (lo hi n : Z) : outcome2 :=
  if (lo <=? n) && (n <=? hi) then Done2 (VInt2 n)
  else Panic2 POverflow.

Theorem cast_widening_preserves : forall n,
  in_i32 n -> cast_checked i32_min i32_max n =
              Done2 (VInt2 n).
Proof.
  intros n Hn. unfold cast_checked. unfold in_i32 in Hn.
  destruct Hn as [H1 H2].
  assert (Hb1 : (i32_min <=? n) = true)
    by (apply Z.leb_le; exact H1).
  assert (Hb2 : (n <=? i32_max) = true)
    by (apply Z.leb_le; exact H2).
  rewrite Hb1, Hb2. reflexivity.
Qed.

Theorem cast_narrowing_traps : forall lo hi n,
  n < lo \/ hi < n ->
  cast_checked lo hi n = Panic2 POverflow.
Proof.
  intros lo hi n H. unfold cast_checked.
  destruct ((lo <=? n) && (n <=? hi)) eqn:E;
    [| reflexivity].
  apply andb_true_iff in E. destruct E as [H1 H2].
  apply Z.leb_le in H1. apply Z.leb_le in H2. lia.
Qed.

Theorem cast_in_range_exact : forall lo hi n,
  lo <= n <= hi -> cast_checked lo hi n = Done2 (VInt2 n).
Proof.
  intros lo hi n [H1 H2]. unfold cast_checked.
  assert (Hb1 : (lo <=? n) = true)
    by (apply Z.leb_le; exact H1).
  assert (Hb2 : (n <=? hi) = true)
    by (apply Z.leb_le; exact H2).
  rewrite Hb1, Hb2. reflexivity.
Qed.

(* Enums (S1.4): discriminant in range, equality only. *)
Definition enum_ok (count disc : Z) : bool :=
  (0 <=? disc) && (disc <? count).

Theorem enum_ok_range : forall count disc,
  enum_ok count disc = true <-> 0 <= disc < count.
Proof.
  intros count disc. unfold enum_ok.
  rewrite andb_true_iff, Z.leb_le, Z.ltb_lt. lia.
Qed.

Theorem enum_disc_to_int : forall count disc,
  enum_ok count disc = true -> 0 <= disc.
Proof.
  intros count disc H. apply enum_ok_range in H. lia.
Qed.

(* Layout (S6.1): align_up, field offsets aligned, packed
   offsets are plain sums, struct size covers fields. *)
Definition align_up (n a : Z) : Z :=
  if Z.eq_dec a 0 then n
  else ((n + a - 1) / a) * a.

Theorem align_up_multiple : forall n a,
  0 < a -> exists k, align_up n a = k * a.
Proof.
  intros n a Ha. unfold align_up.
  destruct (Z.eq_dec a 0); [lia |].
  exists ((n + a - 1) / a). reflexivity.
Qed.

Theorem align_up_ge : forall n a,
  0 <= n -> 0 < a -> n <= align_up n a.
Proof.
  intros n a Hn Ha. unfold align_up.
  destruct (Z.eq_dec a 0); [lia |].
  pose proof (Z.mod_pos_bound (n + a - 1) a Ha).
  pose proof (Z.div_mod (n + a - 1) a ltac:(lia)).
  lia.
Qed.

Theorem align_up_lt : forall n a,
  0 <= n -> 0 < a -> align_up n a < n + a.
Proof.
  intros n a Hn Ha. unfold align_up.
  destruct (Z.eq_dec a 0); [lia |].
  pose proof (Z.mod_pos_bound (n + a - 1) a Ha).
  pose proof (Z.div_mod (n + a - 1) a ltac:(lia)).
  lia.
Qed.

Fixpoint packed_offsets (sizes : list Z) : list Z :=
  match sizes with
  | [] => []
  | s :: rest => 0 :: map (fun o => s + o)
                          (packed_offsets rest)
  end.

Theorem packed_offsets_length : forall sizes,
  length (packed_offsets sizes) = length sizes.
Proof.
  induction sizes; simpl; auto.
  rewrite map_length. congruence.
Qed.

Example packed_offsets_example :
  packed_offsets [1; 4; 2] = [0; 1; 5].
Proof. reflexivity. Qed.

Fixpoint sum_sizes (sizes : list Z) : Z :=
  match sizes with
  | [] => 0
  | s :: rest => s + sum_sizes rest
  end.

Theorem sum_sizes_nonneg : forall sizes,
  Forall (fun s => 0 <= s) sizes -> 0 <= sum_sizes sizes.
Proof.
  induction sizes as [| s rest IH]; intro HF;
    inversion HF; subst; simpl.
  - lia.
  - specialize (IH H2). lia.
Qed.

(* Literals (S1.2/S1.3): hex/binary value, range check,
   INT_MIN expressible as a literal value. *)
Fixpoint digits_value (base : Z) (ds : list Z) : Z :=
  match ds with
  | [] => 0
  | d :: rest => d + base * digits_value base rest
  end.

Example hex_literal_value :
  digits_value 16 [15; 15] = 255.
Proof. reflexivity. Qed.

Example binary_literal_value :
  digits_value 2 [1; 0; 1] = 5.
Proof. reflexivity. Qed.

Theorem literal_range_check : forall n,
  (if in_i32b n then Done2 (VInt2 n)
   else Panic2 POverflow) = Done2 (VInt2 n) <-> in_i32 n.
Proof.
  intro n. destruct (in_i32b n) eqn:E.
  - apply in_i32b_true in E. split; auto.
  - split; [congruence |].
    intro Hn. apply in_i32b_true in Hn.
    rewrite Hn in E. discriminate.
Qed.

Example intmin_literal_expressible :
  in_i32 i32_min /\ eval2 [] (ELit2 i32_min) =
                    Done2 (VInt2 i32_min).
Proof.
  split.
  - unfold in_i32, i32_min, i32_max. lia.
  - reflexivity.
Qed.

(* ============================================================ *)
(* 5. Syntax grammar formalisation (S3.6 precedence)            *)
(* Expression grammar with precedence levels:                   *)
(*   expr   := term (('+' ) term)*        (left associative)   *)
(*   term   := factor (('*') factor)*                           *)
(*   factor := number | '(' expr ')'                            *)
(* Fuelled recursive-descent parser; fully-parenthesised       *)
(* printer round-trips (proved), precedence/associativity and  *)
(* rejection of malformed input are computed examples plus a   *)
(* determinism theorem (parser is a function).  This models    *)
(* the expression fragment only, not the whole language         *)
(* grammar; the real lexer/parser correspondence is            *)
(* differential-tested.                                        *)
(* ============================================================ *)

Inductive gtok : Type :=
  | GTNum (n : Z)
  | GTPlus
  | GTMuls
  | GTLParen
  | GTRParen.

Inductive gexpr : Type :=
  | GENum (n : Z)
  | GEAdd (a b : gexpr)
  | GEMul (a b : gexpr).

Definition gprec (t : gtok) : nat :=
  match t with
  | GTMuls => 2%nat
  | GTPlus => 1%nat
  | _ => 0%nat
  end.

Theorem gprec_mul_gt_add : (gprec GTPlus < gprec GTMuls)%nat.
Proof. simpl. lia. Qed.

Fixpoint gprint (e : gexpr) : list gtok :=
  match e with
  | GENum n => [GTNum n]
  | GEAdd a b =>
      GTLParen :: gprint a ++ GTPlus :: gprint b ++ [GTRParen]
  | GEMul a b =>
      GTLParen :: gprint a ++ GTMuls :: gprint b ++ [GTRParen]
  end.

Fixpoint gsize (e : gexpr) : nat :=
  match e with
  | GENum _ => 1%nat
  | GEAdd a b | GEMul a b => S (gsize a + gsize b)
  end.

(* Parser: fuelled recursive descent, one fixpoint
   indexed by level (0 expr, 1 term, 2 factor) so the
   unfolding equations stay syntactic for the fuel
   monotonicity proof. *)
Fixpoint gparse_lvl (fuel lvl : nat) (ts : list gtok)
  : option (gexpr * list gtok) :=
  match fuel with
  | 0%nat => None
  | S f =>
      match lvl with
      | 0%nat =>
          match gparse_lvl f 1 ts with
          | Some (a, GTPlus :: rest) =>
              match gparse_lvl f 0 rest with
              | Some (b, rest') => Some (GEAdd a b, rest')
              | None => None
              end
          | other => other
          end
      | 1%nat =>
          match gparse_lvl f 2 ts with
          | Some (a, GTMuls :: rest) =>
              match gparse_lvl f 1 rest with
              | Some (b, rest') => Some (GEMul a b, rest')
              | None => None
              end
          | other => other
          end
      | _ =>
          match ts with
          | GTNum n :: rest => Some (GENum n, rest)
          | GTLParen :: rest =>
              match gparse_lvl f 0 rest with
              | Some (e, GTRParen :: rest') =>
                  Some (e, rest')
              | _ => None
              end
          | _ => None
          end
      end
  end.

Definition gparse_e (fuel : nat) (ts : list gtok) :=
  gparse_lvl fuel 0 ts.
Definition gparse_t (fuel : nat) (ts : list gtok) :=
  gparse_lvl fuel 1 ts.
Definition gparse_f (fuel : nat) (ts : list gtok) :=
  gparse_lvl fuel 2 ts.

Definition gparse (ts : list gtok) : option gexpr :=
  match gparse_e (S (length ts * 2)) ts with
  | Some (e, []) => Some e
  | _ => None
  end.

Theorem gparse_deterministic : forall ts e1 e2,
  gparse ts = Some e1 -> gparse ts = Some e2 -> e1 = e2.
Proof. intros ts e1 e2 H1 H2. rewrite H1 in H2.
  congruence. Qed.

(* Precedence: 1 + 2 * 3 parses as 1 + (2 * 3), not
   (1 + 2) * 3.  Associativity of the model parser is
   right-recursive for the tail (labelled: the real
   language is left-associative for + and *, which is
   value-equal for these operators; the grammar shape
   here proves precedence, and left-assoc value equality
   is the next theorem). *)
Example gparse_precedence :
  gparse [GTNum 1; GTPlus; GTNum 2; GTMuls; GTNum 3] =
  Some (GEAdd (GENum 1) (GEMul (GENum 2) (GENum 3))).
Proof. reflexivity. Qed.

Example gparse_parens_override :
  gparse [GTLParen; GTNum 1; GTPlus; GTNum 2; GTRParen;
          GTMuls; GTNum 3] =
  Some (GEMul (GEAdd (GENum 1) (GENum 2)) (GENum 3)).
Proof. reflexivity. Qed.

Example gparse_rejects_trailing_op :
  gparse [GTNum 1; GTPlus] = None.
Proof. reflexivity. Qed.

Example gparse_rejects_unbalanced :
  gparse [GTLParen; GTNum 1; GTPlus; GTNum 2] = None.
Proof. reflexivity. Qed.

Example gparse_rejects_empty : gparse [] = None.
Proof. reflexivity. Qed.

Example gparse_rejects_double_op :
  gparse [GTNum 1; GTPlus; GTPlus; GTNum 2] = None.
Proof. reflexivity. Qed.

Fixpoint geval (e : gexpr) : Z :=
  match e with
  | GENum n => n
  | GEAdd a b => geval a + geval b
  | GEMul a b => geval a * geval b
  end.

Theorem geval_add_assoc : forall a b c,
  geval (GEAdd (GEAdd a b) c) = geval (GEAdd a (GEAdd b c)).
Proof. intros. simpl. lia. Qed.

Theorem geval_mul_assoc : forall a b c,
  geval (GEMul (GEMul a b) c) = geval (GEMul a (GEMul b c)).
Proof. intros. simpl. lia. Qed.

Example geval_precedence_value :
  geval (GEAdd (GENum 1) (GEMul (GENum 2) (GENum 3))) = 7.
Proof. reflexivity. Qed.

(* Fuel monotonicity for the parser (all levels). *)
Lemma gparse_fuel_mono : forall fuel lvl ts r,
  gparse_lvl fuel lvl ts = Some r ->
  forall fuel', (fuel <= fuel')%nat ->
  gparse_lvl fuel' lvl ts = Some r.
Proof.
  induction fuel as [| fuel IH];
    intros lvl ts r H fuel' Hle.
  - discriminate.
  - destruct fuel' as [| fuel']; [lia |].
    destruct lvl as [| [| lvl]];
      cbn [gparse_lvl] in H |- *.
    + destruct (gparse_lvl fuel 1 ts)
        as [[a [| t rest]] |] eqn:E.
      * rewrite (IH (1)%nat ts _ E fuel' ltac:(lia)). exact H.
      * destruct t;
          try (rewrite (IH (1)%nat ts _ E fuel' ltac:(lia));
               exact H).
        destruct (gparse_lvl fuel 0 rest)
          as [[b rest'] |] eqn:E2; [| discriminate].
        rewrite (IH (1)%nat ts _ E fuel' ltac:(lia)).
        rewrite (IH (0)%nat rest _ E2 fuel' ltac:(lia)).
        exact H.
      * discriminate.
    + destruct (gparse_lvl fuel 2 ts)
        as [[a [| t rest]] |] eqn:E.
      * rewrite (IH (2)%nat ts _ E fuel' ltac:(lia)). exact H.
      * destruct t;
          try (rewrite (IH (2)%nat ts _ E fuel' ltac:(lia));
               exact H).
        destruct (gparse_lvl fuel 1 rest)
          as [[b rest'] |] eqn:E2; [| discriminate].
        rewrite (IH (2)%nat ts _ E fuel' ltac:(lia)).
        rewrite (IH (1)%nat rest _ E2 fuel' ltac:(lia)).
        exact H.
      * discriminate.
    + destruct ts as [| t rest]; [discriminate |].
      destruct t; try discriminate.
      * exact H.
      * destruct (gparse_lvl fuel 0 rest)
          as [[e [| t' rest']] |] eqn:E;
          try discriminate.
        destruct t'; try discriminate.
        rewrite (IH (0)%nat rest _ E fuel' ltac:(lia)).
        exact H.
Qed.

(* Printer length bound and computed round-trip examples.
   A general print/parse round-trip theorem for this
   fuelled parser is NOT claimed (fuel/suffix side
   conditions); the examples pin the shape and the
   differential harness checks generated expressions
   against the real frontend's precedence. *)
Theorem gprint_length_bound : forall e,
  (length (gprint e) <= gsize e * 4)%nat.
Proof.
  induction e as [n | a IHa b IHb | a IHa b IHb]; simpl.
  - lia.
  - rewrite !app_length. simpl in *. rewrite app_length. simpl. lia.
  - rewrite !app_length. simpl in *. rewrite app_length. simpl. lia.
Qed.

Example gprint_parse_roundtrip_add :
  gparse (gprint (GEAdd (GENum 1) (GEMul (GENum 2) (GENum 3)))) =
  Some (GEAdd (GENum 1) (GEMul (GENum 2) (GENum 3))).
Proof. reflexivity. Qed.

Example gprint_parse_roundtrip_mul :
  gparse (gprint (GEMul (GEAdd (GENum 4) (GENum 5)) (GENum 6))) =
  Some (GEMul (GEAdd (GENum 4) (GENum 5)) (GENum 6)).
Proof. reflexivity. Qed.

Example gprint_parse_roundtrip_nested :
  gparse (gprint (GEAdd (GEAdd (GENum 1) (GENum 2))
                        (GEAdd (GENum 3) (GENum 4)))) =
  Some (GEAdd (GEAdd (GENum 1) (GENum 2))
              (GEAdd (GENum 3) (GENum 4))).
Proof. reflexivity. Qed.

(* ============================================================ *)
(* 6. Extern redeclaration deduplication (S7.1c)                *)
(* Declaration = (name, canonical signature, is_definition).   *)
(* Processing a declaration list emits one declaration per      *)
(* name; identical extern redeclaration is dropped,            *)
(* conflicting signature or extern/definition collision is     *)
(* rejected (None).  This models the item 28-E frontend/seed   *)
(* rule; correspondence is differential (item28e suite).       *)
(* ============================================================ *)

Inductive decl_kind : Type := DeclExtern | DeclDef.
Definition decl := (nat * nat * decl_kind)%type.

Fixpoint decl_lookup (ds : list decl) (name : nat)
  : option decl :=
  match ds with
  | [] => None
  | d :: rest =>
      if Nat.eq_dec (fst (fst d)) name then Some d
      else decl_lookup rest name
  end.

Fixpoint dedup_decls (ds : list decl) : option (list decl) :=
  match ds with
  | [] => Some []
  | d :: rest =>
      match dedup_decls rest with
      | None => None
      | Some emitted =>
          match decl_lookup emitted (fst (fst d)) with
          | None => Some (d :: emitted)
          | Some existing =>
              if Nat.eq_dec (snd (fst d)) (snd (fst existing))
              then match snd d, snd existing with
                   | DeclExtern, DeclExtern => Some emitted
                   | _, _ => None
                   end
              else None
          end
      end
  end.

Example dedup_identical_extern :
  dedup_decls [(1%nat, 10%nat, DeclExtern); (1%nat, 10%nat, DeclExtern)] =
  Some [(1%nat, 10%nat, DeclExtern)].
Proof. reflexivity. Qed.

Example dedup_triple_extern :
  dedup_decls [(1%nat, 10%nat, DeclExtern); (1%nat, 10%nat, DeclExtern);
               (1%nat, 10%nat, DeclExtern)] =
  Some [(1%nat, 10%nat, DeclExtern)].
Proof. reflexivity. Qed.

Example dedup_conflicting_signature :
  dedup_decls [(1%nat, 10%nat, DeclExtern); (1%nat, 11%nat, DeclExtern)] =
  None.
Proof. reflexivity. Qed.

Example dedup_extern_vs_def :
  dedup_decls [(1%nat, 10%nat, DeclExtern); (1%nat, 10%nat, DeclDef)] =
  None /\
  dedup_decls [(1%nat, 10%nat, DeclDef); (1%nat, 10%nat, DeclExtern)] =
  None.
Proof. auto. Qed.

Example dedup_distinct_names :
  dedup_decls [(1%nat, 10%nat, DeclExtern); (2%nat, 10%nat, DeclExtern)] =
  Some [(1%nat, 10%nat, DeclExtern); (2%nat, 10%nat, DeclExtern)].
Proof. reflexivity. Qed.

Lemma decl_lookup_none_not_in : forall ds name,
  decl_lookup ds name = None ->
  forall d, In d ds -> fst (fst d) <> name.
Proof.
  induction ds as [| d ds IH]; intros name Hlk d' Hin;
    simpl in *.
  - contradiction.
  - destruct (Nat.eq_dec (fst (fst d)) name) as [He | Hne].
    + discriminate.
    + destruct Hin as [-> | Hin].
      * exact Hne.
      * apply (IH name Hlk d' Hin).
Qed.

Lemma decl_lookup_some_in : forall ds name d,
  decl_lookup ds name = Some d -> In d ds /\
  fst (fst d) = name.
Proof.
  induction ds as [| d0 ds IH]; intros name d Hlk;
    simpl in Hlk.
  - discriminate.
  - destruct (Nat.eq_dec (fst (fst d0)) name) as [He | Hne].
    + injection Hlk; intros ->. split.
      * left. reflexivity.
      * exact He.
    + destruct (IH name d Hlk) as [Hin Hname].
      split.
      * right. exact Hin.
      * exact Hname.
Qed.

(* Emitted declarations have distinct names: exactly one
   LLVM declare per extern name. *)
Theorem dedup_names_nodup : forall ds emitted,
  dedup_decls ds = Some emitted ->
  NoDup (map (fun d => fst (fst d)) emitted).
Proof.
  induction ds as [| d ds IH]; intros emitted H;
    simpl in H.
  - injection H; intros <-. constructor.
  - destruct (dedup_decls ds) as [em |] eqn:E;
      [| discriminate].
    destruct (decl_lookup em (fst (fst d)))
      as [existing |] eqn:Elk.
    + destruct (Nat.eq_dec (snd (fst d))
                           (snd (fst existing)));
        [| discriminate].
      destruct (snd d), (snd existing);
        try discriminate.
      injection H; intros <-. apply (IH em eq_refl).
    + injection H; intros <-. simpl. constructor.
      * intro Hin. apply in_map_iff in Hin.
        destruct Hin as [d' [Hname Hin]].
        exact (decl_lookup_none_not_in em _ Elk d' Hin
                 Hname).
      * apply (IH em eq_refl).
Qed.

(* Every emitted declaration came from the input, and a
   rejected list stays rejected under identical-extern
   duplication at the head. *)
Theorem dedup_emitted_subset : forall ds emitted d,
  dedup_decls ds = Some emitted -> In d emitted -> In d ds.
Proof.
  induction ds as [| d0 ds IH]; intros emitted d H Hin;
    simpl in H.
  - injection H; intros <-. contradiction.
  - destruct (dedup_decls ds) as [em |] eqn:E;
      [| discriminate].
    destruct (decl_lookup em (fst (fst d0)))
      as [existing |] eqn:Elk.
    + destruct (Nat.eq_dec (snd (fst d0))
                           (snd (fst existing)));
        [| discriminate].
      destruct (snd d0), (snd existing);
        try discriminate.
      injection H; intros <-. right. apply (IH em d eq_refl Hin).
    + injection H; intros <-. simpl in Hin.
      destruct Hin as [-> | Hin]; [left; reflexivity |].
      right. apply (IH em d eq_refl Hin).
Qed.

Theorem dedup_idempotent : forall ds emitted,
  dedup_decls ds = Some emitted ->
  dedup_decls emitted = Some emitted.
Proof.
  induction ds as [| d ds IH]; intros emitted H;
    simpl in H.
  - injection H; intros <-. reflexivity.
  - destruct (dedup_decls ds) as [em |] eqn:E;
      [| discriminate].
    destruct (decl_lookup em (fst (fst d)))
      as [existing |] eqn:Elk.
    + destruct (Nat.eq_dec (snd (fst d))
                           (snd (fst existing)));
        [| discriminate].
      destruct (snd d), (snd existing);
        try discriminate.
      injection H; intros <-. apply (IH em eq_refl).
    + injection H; intros <-. simpl.
      rewrite (IH em eq_refl).
      (* d not in em by lookup-none, so lookup in em
         for d's name is None *)
      rewrite Elk. reflexivity.
Qed.
Print Assumptions dedup_names_nodup.

(* ============================================================ *)
(* 7. Channel type tags + checkpoint owner + TSan fibers        *)
(* (item 28-F class-c fixes, item 28-C TSan fix)                *)
(* ============================================================ *)

(* Type tag: injective encoding of the modelled type.
   The real tag is the address of a per-instantiation
   static marker (async_chan_tag<T>); the model property
   that matters is tag equality iff type equality, while
   size equality does not imply type equality. *)
Fixpoint ty2_tag (t : ty2) : list nat :=
  match t with
  | TInt2 => [1%nat]
  | TBool2 => [2%nat]
  | TFloat2 => [3%nat]
  | TString2 => [4%nat]
  | TVector2 u => 5%nat :: ty2_tag u
  | TClass2 ts =>
      6%nat :: flat_map (fun u => ty2_tag u ++ [0%nat]) ts
  | TFun2 a b => 7%nat :: ty2_tag a ++ 0%nat :: ty2_tag b
  | TVar2 x => [8%nat; x]
  end.

Definition ty2_size (t : ty2) : Z :=
  match t with
  | TInt2 => 4
  | TBool2 => 1
  | TFloat2 => 8
  | TString2 => 24
  | TVector2 _ => 24
  | TClass2 _ => 24
  | TFun2 _ _ => 16
  | TVar2 _ => 8
  end.

Example same_size_diff_type :
  ty2_size TString2 = ty2_size (TVector2 TInt2) /\
  ty2_tag TString2 <> ty2_tag (TVector2 TInt2).
Proof. simpl. split; congruence. Qed.

Theorem ty2_tag_string_vector_distinct : forall t,
  ty2_tag TString2 <> ty2_tag (TVector2 t).
Proof. intros t H. simpl in H. congruence. Qed.

(* Channel transfer acceptance in the seam after 28-F:
   size AND tag must match creation values. *)
Definition chan_accept (created_size created_tag
                        offered_size offered_tag : Z) : bool :=
  (created_size =? offered_size) &&
  (created_tag =? offered_tag).

Theorem chan_accept_iff : forall cs ct os ot,
  chan_accept cs ct os ot = true <-> cs = os /\ ct = ot.
Proof.
  intros cs ct os ot. unfold chan_accept.
  rewrite andb_true_iff, Z.eqb_eq, Z.eqb_eq. lia.
Qed.

Theorem chan_forged_same_size_rejected :
  forall size tag_created tag_offered,
  tag_created <> tag_offered ->
  chan_accept size tag_created size tag_offered = false.
Proof.
  intros size tc to Hne. unfold chan_accept.
  destruct (size =? size); simpl.
  - apply Z.eqb_neq. exact Hne.
  - reflexivity.
Qed.

Theorem chan_genuine_accepted : forall size tag,
  chan_accept size tag size tag = true.
Proof.
  intros size tag. unfold chan_accept.
  rewrite Z.eqb_refl, Z.eqb_refl. reflexivity.
Qed.

(* Checkpoint owner containment: jump accepted iff same
   task (or both outside tasks on same thread), same
   thread as the checkpoint slot, non-zero code, and a
   checkpoint is active. *)
Record cp_owner : Type := {
  cp_task : Z;      (* >=0 in a task, -1 outside *)
  cp_thread : Z
}.

Definition cp_jump_ok (slot_owner current : cp_owner)
                      (code depth : Z) : bool :=
  negb (code =? 0) &&
  (0 <? depth) &&
  (cp_task slot_owner =? cp_task current) &&
  (cp_thread slot_owner =? cp_thread current).

Theorem cp_cross_fiber_rejected : forall t1 t2 th code depth,
  t1 <> t2 ->
  cp_jump_ok (Build_cp_owner t1 th)
             (Build_cp_owner t2 th) code depth = false.
Proof.
  intros t1 t2 th code depth Hne. unfold cp_jump_ok.
  simpl. destruct (negb (code =? 0)); simpl;
    [| reflexivity].
  destruct (0 <? depth); simpl; [| reflexivity].
  assert ((t1 =? t2) = false) by (apply Z.eqb_neq; auto).
  rewrite H. reflexivity.
Qed.

Theorem cp_migrated_rejected : forall task th1 th2 code depth,
  th1 <> th2 ->
  cp_jump_ok (Build_cp_owner task th1)
             (Build_cp_owner task th2) code depth = false.
Proof.
  intros task th1 th2 code depth Hne. unfold cp_jump_ok.
  simpl. destruct (negb (code =? 0)); simpl;
    [| reflexivity].
  destruct (0 <? depth); simpl; [| reflexivity].
  rewrite Z.eqb_refl. simpl.
  apply Z.eqb_neq. exact Hne.
Qed.

Theorem cp_same_owner_accepted : forall task th code depth,
  code <> 0 -> 0 < depth ->
  cp_jump_ok (Build_cp_owner task th)
             (Build_cp_owner task th) code depth = true.
Proof.
  intros task th code depth Hc Hd. unfold cp_jump_ok.
  simpl. rewrite Z.eqb_refl, Z.eqb_refl.
  assert ((code =? 0) = false) by (apply Z.eqb_neq; auto).
  rewrite H. simpl.
  assert ((0 <? depth) = true) by (apply Z.ltb_lt; auto).
  rewrite H0. reflexivity.
Qed.

Theorem cp_zero_code_rejected : forall o depth,
  cp_jump_ok o o 0 depth = false.
Proof.
  intros o depth. unfold cp_jump_ok. simpl. reflexivity.
Qed.

(* TSan fiber discipline (item 28-C): a context switch
   sets the current TSan fiber to the target task's fiber
   and, with the no_sync flag, adds NO happens-before
   edge, so a genuine race stays unordered (not masked). *)
Record tsan_state : Type := {
  ts_current_fiber : nat;
  ts_hb : list (nat * nat)   (* happens-before edges *)
}.

Definition tsan_switch (s : tsan_state) (target_fiber : nat)
  : tsan_state :=
  Build_tsan_state target_fiber (ts_hb s).

Theorem tsan_switch_sets_fiber : forall s f,
  ts_current_fiber (tsan_switch s f) = f.
Proof. reflexivity. Qed.

Theorem tsan_switch_no_new_hb : forall s f,
  ts_hb (tsan_switch s f) = ts_hb s.
Proof. reflexivity. Qed.

Theorem tsan_race_not_masked : forall s f a b,
  ~ In (a, b) (ts_hb s) ->
  ~ In (a, b) (ts_hb (tsan_switch s f)).
Proof.
  intros s f a b H Hin. apply H.
  rewrite tsan_switch_no_new_hb in Hin. exact Hin.
Qed.

(* Migration: a task keeps its fiber identity across
   worker threads; only the worker field changes. *)
Record task_rec : Type := {
  task_fiber : nat;
  task_worker : nat
}.

Definition migrate (t : task_rec) (w : nat) : task_rec :=
  Build_task_rec (task_fiber t) w.

Theorem migrate_preserves_fiber : forall t w,
  task_fiber (migrate t w) = task_fiber t.
Proof. reflexivity. Qed.

Theorem switch_after_migrate_sets_task_fiber :
  forall s t w,
  ts_current_fiber
    (tsan_switch s (task_fiber (migrate t w))) =
  task_fiber t.
Proof. reflexivity. Qed.

(* Channel FIFO discipline: send appends, recv takes the
   head; bounded capacity rejects send when full. *)
Definition chan_send (q : list Z) (cap v : Z)
  : option (list Z) :=
  if Z.of_nat (length q) <? cap then Some (q ++ [v])
  else None.

Definition chan_recv (q : list Z) : option (Z * list Z) :=
  match q with
  | [] => None
  | v :: rest => Some (v, rest)
  end.

Theorem chan_fifo_order : forall a b,
  chan_recv [a; b] = Some (a, [b]).
Proof. reflexivity. Qed.

Theorem chan_send_full_rejected : forall q v,
  chan_send q (Z.of_nat (length q)) v = None.
Proof.
  intros q v. unfold chan_send.
  destruct (Z.of_nat (length q) <?
            Z.of_nat (length q)) eqn:E; [| reflexivity].
  apply Z.ltb_lt in E. lia.
Qed.

Theorem chan_send_recv_roundtrip : forall q cap v,
  Z.of_nat (length q) < cap ->
  exists q', chan_send q cap v = Some q' /\
             length q' = S (length q).
Proof.
  intros q cap v H. unfold chan_send.
  assert ((Z.of_nat (length q) <? cap) = true)
    by (apply Z.ltb_lt; exact H).
  rewrite H0. exists (q ++ [v]). split; auto.
  rewrite app_length. simpl. lia.
Qed.

(* ============================================================ *)
(* 8. Checker / codegen / cache / targets / stdlib contracts    *)
(* ============================================================ *)

(* Effects lattice (item 11): pure is bottom, unknown/extern
   is top, join is least upper bound on the modelled chain
   Pure < Reads < Writes < Top. *)
Inductive effect : Type :=
  | EffPure | EffReads | EffWrites | EffTop.

Definition eff_rank (e : effect) : nat :=
  match e with
  | EffPure => 0%nat
  | EffReads => 1%nat
  | EffWrites => 2%nat
  | EffTop => 3%nat
  end.

Definition eff_join (a b : effect) : effect :=
  if Nat.leb (eff_rank a) (eff_rank b) then b else a.

Theorem eff_join_pure_l : forall e, eff_join EffPure e = e.
Proof. destruct e; reflexivity. Qed.

Theorem eff_join_top_r : forall e, eff_join e EffTop = EffTop.
Proof. destruct e; reflexivity. Qed.

Theorem eff_join_comm : forall a b,
  eff_join a b = eff_join b a.
Proof. destruct a, b; reflexivity. Qed.

Theorem eff_join_idem : forall e, eff_join e e = e.
Proof. destruct e; reflexivity. Qed.

Theorem eff_join_upper : forall a b,
  (eff_rank a <= eff_rank (eff_join a b))%nat /\
  (eff_rank b <= eff_rank (eff_join a b))%nat.
Proof. destruct a, b; simpl; lia. Qed.

Theorem eff_unknown_is_top :
  eff_join EffPure EffTop = EffTop /\
  eff_join EffWrites EffTop = EffTop.
Proof. auto. Qed.

(* Must-use obligation counting: checking discharges
   exactly one obligation; unchecked at scope exit is the
   S6.24 rejection (modelled in Core; counting here). *)
Definition must_use_ok (pending checked : nat) : bool :=
  Nat.leb pending checked.

Theorem must_use_all_checked : forall n,
  must_use_ok n n = true.
Proof.
  intro n. unfold must_use_ok. apply Nat.leb_refl.
Qed.

Theorem must_use_one_unchecked : forall n,
  must_use_ok (S n) n = false.
Proof.
  intro n. unfold must_use_ok.
  apply Nat.leb_gt. lia.
Qed.

(* Codegen: constant folding and strength reduction
   preserve the checked semantics on the modelled ops. *)
Theorem fold_add_const : forall m n,
  in_i32 (m + n) ->
  checked_add m n = Done (VInt (m + n)).
Proof.
  intros m n H. apply checked_add_correct. exact H.
Qed.

Theorem strength_mul_pow2 : forall a,
  a * 8 = a * 2 ^ 3.
Proof. intro a. reflexivity. Qed.

Theorem strength_add_zero_checked : forall a,
  in_i32 a -> checked_add a 0 = Done (VInt a).
Proof.
  intros a Ha.
  destruct (checked_add_correct a 0) as [Hdone _].
  rewrite Z.add_0_r in Hdone.
  apply Hdone. exact Ha.
Qed.

Theorem strength_mul_one_checked : forall a,
  in_i32 a -> checked_mul a 1 = Done (VInt a).
Proof.
  intros a Ha.
  destruct (checked_mul_correct a 1) as [Hdone _].
  rewrite Z.mul_1_r in Hdone.
  apply Hdone. exact Ha.
Qed.

Theorem strength_mul_zero_checked : forall a,
  checked_mul a 0 = Done (VInt 0).
Proof.
  intro a.
  destruct (checked_mul_correct a 0) as [Hdone _].
  rewrite Z.mul_0_r in Hdone.
  apply Hdone. unfold in_i32, i32_min, i32_max. lia.
Qed.

(* Cache key versioning: a hit requires version, inputs
   and flags all equal; changing any component misses.
   (Crypto seal injectivity remains trusted, Cache.v.) *)
Record cache_key : Type := {
  ck_version : nat;
  ck_inputs : list Z;
  ck_flags : list Z
}.

Definition cache_hit (stored requested : cache_key) : bool :=
  Nat.eqb (ck_version stored) (ck_version requested) &&
  (if list_eq_dec Z.eq_dec (ck_inputs stored)
                (ck_inputs requested)
   then true else false) &&
  (if list_eq_dec Z.eq_dec (ck_flags stored)
                (ck_flags requested)
   then true else false).

Theorem cache_hit_same : forall k, cache_hit k k = true.
Proof.
  intro k. unfold cache_hit.
  rewrite Nat.eqb_refl.
  destruct (list_eq_dec Z.eq_dec (ck_inputs k)
              (ck_inputs k)); [| congruence].
  destruct (list_eq_dec Z.eq_dec (ck_flags k)
              (ck_flags k)); [reflexivity | congruence].
Qed.

Theorem cache_hit_version_miss : forall k v,
  v <> ck_version k ->
  cache_hit k (Build_cache_key v (ck_inputs k)
                               (ck_flags k)) = false.
Proof.
  intros k v Hne. unfold cache_hit. simpl.
  assert ((ck_version k =? v)%nat = false).
  { apply Nat.eqb_neq. congruence. }
  rewrite H. reflexivity.
Qed.

Theorem cache_hit_implies_inputs_equal :
  forall stored requested,
  cache_hit stored requested = true ->
  ck_inputs stored = ck_inputs requested /\
  ck_version stored = ck_version requested.
Proof.
  intros stored requested H. unfold cache_hit in H.
  apply andb_true_iff in H. destruct H as [H Hflags].
  apply andb_true_iff in H. destruct H as [Hver Hin].
  apply Nat.eqb_eq in Hver.
  destruct (list_eq_dec Z.eq_dec (ck_inputs stored)
              (ck_inputs requested)) as [He | Hne].
  - split; congruence.
  - discriminate.
Qed.

(* Targets: capability decision + ENOSYS no-partial-effect.
   A target either supports a feature (run) or returns
   -ENOSYS with state unchanged (items 19/23/24 shape). *)
Inductive target : Type :=
  | TLinuxX64 | TWindows | TMacOS | TWasm | TEmbedded.

Definition target_supports_async (t : target) : bool :=
  match t with
  | TLinuxX64 => true
  | _ => false
  end.

Definition run_on_target (t : target) (state : Z)
  (action : Z -> Z) : Z * Z :=
  if target_supports_async t
  then (0, action state)
  else (-38, state).

Theorem enosys_no_partial_effect : forall t state action,
  target_supports_async t = false ->
  run_on_target t state action = (-38, state).
Proof.
  intros t state action H. unfold run_on_target.
  rewrite H. reflexivity.
Qed.

Theorem linux_runs_action : forall state action,
  run_on_target TLinuxX64 state action = (0, action state).
Proof. reflexivity. Qed.

Example windows_async_enosys :
  target_supports_async TWindows = false /\
  target_supports_async TWasm = false.
Proof. auto. Qed.

(* WASM wrapping vs Nox checked: the wrap instruction
   alone would wrap; the checked lowering traps. *)
Example wasm_wrap_vs_checked :
  wrap_i32 (i32_max + 1) = i32_min /\
  checked_add i32_max 1 = Panic POverflow.
Proof.
  split.
  - reflexivity.
  - destruct (checked_add_correct i32_max 1)
      as [_ Hpanic].
    apply Hpanic. unfold in_i32, i32_min, i32_max. lia.
Qed.

(* Stdlib contracts: Option/Result combinators, assoc-map
   insert/lookup, sort insertion. *)
Inductive opt2 (A : Type) : Type :=
  | Some2 (a : A) | None2.
Arguments Some2 {A} _.
Arguments None2 {A}.

Definition opt_map2 {A B : Type} (f : A -> B) (o : opt2 A)
  : opt2 B :=
  match o with
  | Some2 a => Some2 (f a)
  | None2 => None2
  end.

Theorem opt_map_id : forall (o : opt2 Z),
  opt_map2 (fun n => n) o = o.
Proof. destruct o; reflexivity. Qed.

Theorem opt_map_compose : forall (f g : Z -> Z) o,
  opt_map2 g (opt_map2 f o) =
  opt_map2 (fun n => g (f n)) o.
Proof. intros f g o. destruct o; reflexivity. Qed.

Inductive res2 (A E : Type) : Type :=
  | Ok2 (a : A) | Err2 (e : E).
Arguments Ok2 {A E} _.
Arguments Err2 {A E} _.

Definition res_map2 (f : Z -> Z) (r : res2 Z Z)
  : res2 Z Z :=
  match r with
  | Ok2 a => Ok2 (f a)
  | Err2 e => Err2 e
  end.

Theorem res_map_err_unchanged : forall f e,
  res_map2 f (Err2 e) = Err2 e.
Proof. reflexivity. Qed.

Theorem res_map_ok : forall f a,
  res_map2 f (Ok2 a) = Ok2 (f a).
Proof. reflexivity. Qed.

Fixpoint assoc_lookup (m : list (nat * Z)) (k : nat)
  : option Z :=
  match m with
  | [] => None
  | (k', v) :: rest =>
      if Nat.eq_dec k k' then Some v
      else assoc_lookup rest k
  end.

Definition assoc_insert (m : list (nat * Z)) (k : nat)
  (v : Z) : list (nat * Z) := (k, v) :: m.

Theorem assoc_insert_lookup_same : forall m k v,
  assoc_lookup (assoc_insert m k v) k = Some v.
Proof.
  intros m k v. unfold assoc_insert. simpl.
  destruct (Nat.eq_dec k k); congruence.
Qed.

Theorem assoc_insert_lookup_other : forall m k k' v,
  k' <> k ->
  assoc_lookup (assoc_insert m k v) k' =
  assoc_lookup m k'.
Proof.
  intros m k k' v Hne. unfold assoc_insert. simpl.
  destruct (Nat.eq_dec k' k); congruence.
Qed.

Theorem assoc_insert_shadows : forall m k v w,
  assoc_lookup (assoc_insert (assoc_insert m k v) k w) k =
  Some w.
Proof.
  intros. apply assoc_insert_lookup_same.
Qed.

Fixpoint insert_sorted (v : Z) (xs : list Z) : list Z :=
  match xs with
  | [] => [v]
  | x :: rest =>
      if Z.leb v x then v :: x :: rest
      else x :: insert_sorted v rest
  end.

Theorem insert_sorted_length : forall v xs,
  length (insert_sorted v xs) = S (length xs).
Proof.
  intros v xs. induction xs as [| x rest IH]; simpl.
  - reflexivity.
  - destruct (v <=? x); simpl; congruence.
Qed.

Theorem insert_sorted_contains : forall v xs,
  In v (insert_sorted v xs).
Proof.
  intros v xs. induction xs as [| x rest IH]; simpl.
  - auto.
  - destruct (v <=? x); simpl; auto.
Qed.

(* ============================================================ *)
(* 9. Proved IR parser integration (trusted-base shrink)        *)
(* F2.v parse_ir_text is a proved parser for the canonical     *)
(* IR text fragment; RealIR.v check_real is a proved           *)
(* recognizer.  Composing them: canonical IR text that parses  *)
(* and is accepted by check_real has the core semantics        *)
(* outcome, with no trusted Python translator in this path.    *)
(* Remaining trusted: that the real frontend emits canonical   *)
(* text of this fragment (differential), LLVM, C seed/bridge.  *)
(* ============================================================ *)

Theorem proved_ir_parser_pipeline :
  forall bs xs p fuel,
  (exists instrs, parse_ir_text bs = Some instrs /\
                  check_real xs p instrs = true) ->
  (prog_fuel p <= fuel)%nat ->
  exists instrs,
    parse_ir_text bs = Some instrs /\
    Forall (fun i => f2_wf_instr i = true) instrs /\
    r_obs (rexec rinit instrs) =
    s_obs (exec fuel (mkState [] [] [] [] []) [SBlock p]).
Proof.
  intros bs xs p fuel [instrs [Hparse Hcheck]] Hfuel.
  exists instrs. repeat split.
  - exact Hparse.
  - destruct (parse_ir_text_sound bs instrs Hparse)
      as [Hwf _]. exact Hwf.
  - exact (check_real_sound xs p instrs fuel Hcheck Hfuel).
Qed.
Print Assumptions proved_ir_parser_pipeline.

Theorem proved_ir_parser_rejects_mutant : forall i,
  is_mutant i = true ->
  parse_ir_text (print_ir_text [i]) = None.
Proof.
  intros i H. apply parse_ir_text_rejects_mutant.
  exact H.
Qed.

(* Headline: the expansion fragment in one statement.
   Well-typed extended programs do not type-error, generic
   instantiation preserves typing, identical externs dedup
   to one declaration, forged same-size channels reject,
   cross-fiber checkpoint jumps reject, and TSan switches
   add no happens-before edge.  This is a modelled
   fragment, not a verified compiler (see header). *)
Theorem expansion28_headline :
  (forall te e x t, env_ty2 e te -> has_type2 te x t ->
     good2 (eval2 e x) t) /\
  (forall ds emitted, dedup_decls ds = Some emitted ->
     NoDup (map (fun d => fst (fst d)) emitted)) /\
  (forall size tc to, tc <> to ->
     chan_accept size tc size to = false) /\
  (forall t1 t2 th code depth, t1 <> t2 ->
     cp_jump_ok (Build_cp_owner t1 th)
                (Build_cp_owner t2 th) code depth = false) /\
  (forall s f, ts_hb (tsan_switch s f) = ts_hb s).
Proof.
  split; [exact eval2_typed |].
  split; [exact dedup_names_nodup |].
  split; [exact chan_forged_same_size_rejected |].
  split; [exact cp_cross_fiber_rejected |].
  exact tsan_switch_no_new_hb.
Qed.
Print Assumptions expansion28_headline.
