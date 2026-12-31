; Nox Bootstrap 0.122 -- bounds-elision proof obligations
; (SMT-LIB, z3).  SPDX-License-Identifier: MIT
;
; MODEL, NOT A COMPILER PROOF.  Formalizes the arithmetic core of
; the bounds-check elimination in SEMANTICS S6.3 (tests/
; bounds_elim.py): a guard on access v[i+j] may be omitted only
; when the loop shape proves 0 <= i+j < len on every iteration
; and a whole-body prescan proves nothing shrinks the container
; or moves the induction variable.  This file proves the
; arithmetic obligations and shows the unproven shapes really
; have out-of-bounds witnesses (consistency checks 1-2 and the
; "not proven" theorems are stated as: elision would be unsound,
; i.e. the negation of the safety claim is satisfiable -- those
; are recorded as sat checks, NOT counted as theorems).
; tests/formal_expansion.py checks the IR/runtime side.
;
; Variables: i induction value, j constant offset, k slack in
; the bound (range(0, len-k)), len container length at loop
; entry, len2 length at access time (len2 = len iff no shrink).
(set-logic ALL)
(declare-const i Int) (declare-const j Int) (declare-const k Int)
(declare-const len Int) (declare-const len2 Int)
(declare-const n Int)

(define-fun in-bounds ((idx Int) (l Int)) Bool
  (and (<= 0 idx) (< idx l)))

; Consistency 1 (sat): range(0, len+1) really can go out of
; bounds -- the bound must end the range exactly (S6.3).
(push)
(assert (>= len 0)) (assert (<= 0 i)) (assert (< i (+ len 1)))
(assert (not (in-bounds i len)))
(check-sat)
(pop)
; Consistency 2 (sat): if the container may shrink (len2 < len),
; a range-proven index can be out of bounds at access time --
; elision without the no-shrink prescan would be unsound.
(push)
(assert (>= len 1)) (assert (<= 0 i)) (assert (< i len))
(assert (< len2 len)) (assert (>= len2 0))
(assert (not (in-bounds i len2)))
(check-sat)
(pop)

; B1 range loop: 0<=i<len-k, 0<=j<=k, no shrink => i+j in bounds.
(push)
(assert (>= len 0)) (assert (<= 0 i)) (assert (< i (- len k)))
(assert (<= 0 j)) (assert (<= j k)) (assert (= len2 len))
(assert (not (in-bounds (+ i j) len2)))
(check-sat)
(pop)
; B2 guarded while: 0<=i and i<len-k (either conjunct order is
; the same arithmetic), 0<=j<=k, no shrink => in bounds.
(push)
(assert (>= len 0)) (assert (and (<= 0 i) (< i (- len k))))
(assert (<= 0 j)) (assert (<= j k)) (assert (= len2 len))
(assert (not (in-bounds (+ i j) len2)))
(check-sat)
(pop)
; B3 plain while: nonneg constant init gives 0<=i on entry and
; B4 preserves it, so at an access before the increment both
; v.at(i) and v.set(i+j) in the same iteration are in bounds.
(push)
(assert (>= len 0)) (assert (<= 0 i)) (assert (< i (- len k)))
(assert (<= 0 j)) (assert (<= j k)) (assert (= len2 len))
(assert (not (and (in-bounds i len2)
                  (in-bounds (+ i j) len2))))
(check-sat)
(pop)
; B4 plain-while induction step: i>=0 and i=i+c with c>0 keeps
; the next i nonneg (so B3's hypothesis is an invariant).
(push)
(declare-const c Int)
(assert (<= 0 i)) (assert (> c 0))
(assert (not (<= 0 (+ i c))))
(check-sat)
(pop)
; B5 fixed array: range(0, N-k) with j<=k and N-k+j<=N proves
; a[i+j] inside the fixed extent N.
(push)
(assert (>= n 0)) (assert (<= 0 i)) (assert (< i (- n k)))
(assert (<= 0 j)) (assert (<= j k))
(assert (not (in-bounds (+ i j) n)))
(check-sat)
(pop)
; B6 constant index: 0<=k<N proves a[k] (the constant a[k] case).
(push)
(assert (<= 0 k)) (assert (< k n))
(assert (not (in-bounds k n)))
(check-sat)
(pop)
; B7 growth is safe: if the container only grows (len2>=len),
; a range-proven index stays in bounds.  (The compiler is more
; conservative -- any shrink-capable body defeats the proof --
; but growth alone cannot invalidate the arithmetic.)
(push)
(assert (>= len 0)) (assert (<= 0 i)) (assert (< i (- len k)))
(assert (<= 0 j)) (assert (<= j k)) (assert (>= len2 len))
(assert (not (in-bounds (+ i j) len2)))
(check-sat)
(pop)
; B8 nested range loops over the same container: both indices
; proven independently, both accesses in bounds.
(push)
(declare-const i2 Int)
(assert (>= len 0))
(assert (<= 0 i)) (assert (< i len))
(assert (<= 0 i2)) (assert (< i2 len))
(assert (= len2 len))
(assert (not (and (in-bounds i len2) (in-bounds i2 len2))))
(check-sat)
(pop)
; B9 empty container: range(0, len-k) with len<=k admits no i,
; so the elided access is unreachable, never out of bounds.
(push)
(assert (<= len k)) (assert (<= 0 i)) (assert (< i (- len k)))
(check-sat)
(pop)
; B10 the offset slack is exact: j=k is the largest safe offset
; uniformly -- for j=k+1 there is a witness i=len-k-1 (when the
; range is nonempty) with i+j=len, out of bounds.  Stated as:
; no proof of safety for j>k exists (negation of safety is sat
; is consistency 1's shape); here the theorem is the boundary
; identity i_max + k = len - 1.
(push)
(assert (>= len 1)) (assert (>= k 0)) (assert (< k len))
(assert (= i (- (- len k) 1)))
(assert (not (and (in-bounds (+ i k) len)
                  (= (+ i k) (- len 1))
                  (not (in-bounds (+ i (+ k 1)) len)))))
(check-sat)
(pop)
; B11 (item 9) range(lo, len-k) with lo>0 and negative offset:
; lo<=i<len-k and -lo<=j<=k imply 0<=i+j<len.  This is the
; arithmetic obligation for at(i-1) in range(1, len).
(push)
(declare-const lo Int)
(assert (>= lo 0)) (assert (<= lo i)) (assert (< i (- len k)))
(assert (<= (- lo) j)) (assert (<= j k)) (assert (= len2 len))
(assert (not (in-bounds (+ i j) len2)))
(check-sat)
(pop)
; B12 (item 9) the lo bound is exact: j=-(lo+1) with i=lo gives
; i+j=-1, out of bounds -- negative offsets beyond lo keep guard.
(push)
(declare-const lo Int)
(assert (>= lo 0)) (assert (= i lo)) (assert (< i len))
(assert (= j (- (- lo) 1)))
(assert (not (not (in-bounds (+ i j) len))))
(check-sat)
(pop)
