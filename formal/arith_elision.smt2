; SPDX-License-Identifier: MIT
; Mathematical model of const_small and arith_proven(_c).
; a,b are well-typed integers. top is 2^(width-1).
(set-logic QF_NIA)
(declare-const a Int)
(declare-const b Int)
(declare-const op Int)
(declare-const top Int)
(declare-const u Bool)
(define-fun fits ((x Int)) Bool
  (ite u (and (<= 0 x) (< x (* 2 top))) (and (<= (- top) x) (< x top))))
(define-fun small ((x Int)) Bool (and (<= (- 2147483648) x) (<= x 2147483648)))
(define-fun r () Int (ite (= op 0) (+ a b) (ite (= op 1) (- a b) (* a b))))
(define-fun identity () Bool
 (or (and (= op 0) (or (= a 0) (= b 0)))
     (and (= op 1) (= b 0))
     (and (= op 2) (or (= a 0) (= b 0) (= a 1) (= b 1)))))
(assert (and (<= 0 op) (<= op 2)))
(assert (or (= top 128) (= top 32768) (= top 2147483648) (= top 9223372036854775808)))
(assert (and (fits a) (fits b)))
; Original 64-bit predicate admitted 0u - 1u.
(push)
(assert (and u (= top 9223372036854775808) (= op 1) (= a 0) (= b 1) (not (fits r))))
(check-sat)
(pop)
(push)
(assert (and identity (not (fits r))))
(check-sat)
(pop)
(assert (and (small a) (small b)))
; Evaluating both constants in signed long long is defined.
(push)
(assert (or (< r (- 9223372036854775808)) (>= r 9223372036854775808)))
(check-sat)
(pop)
; 64-bit optimized branch vs target range.
(push)
(assert (and (= top 9223372036854775808) (or (not u) (>= r 0)) (not (fits r))))
(check-sat)
(pop)
; Narrow signed/unsigned checks compared with mathematical ranges.
(assert (< top 9223372036854775808))
(assert (ite u (and (>= r 0) (< r (* top 2))) (and (>= r (- 0 top)) (< r top))))
(assert (not (fits r)))
(check-sat)
