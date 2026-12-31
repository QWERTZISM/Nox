/* SPDX-License-Identifier: MIT
 * nixstats — C header for the Nox statistics library.
 *
 * Link against libnixstats.a (static) or libnixstats.so (shared),
 * built from nixstats.nx with the Nox compiler in --lib mode; the
 * exported symbols carry the compiler's mini_ prefix. MIT licensed;
 * see ../../LICENSE.
 *
 * ABI contract (SEMANTICS S7.1a/S7.1b): only scalars, the
 * eightbyte-aligned struct below, a NUL-terminated string parameter
 * and a function-pointer callback cross the boundary. Aggregate
 * shapes that do not match the C ABI are rejected by the compiler
 * in library mode. The accumulator state is process-global and not
 * thread-safe.
 */
#ifndef NIXSTATS_H
#define NIXSTATS_H

#ifdef __cplusplus
extern "C" {
#endif

struct NixStatsSummary {
    long long count;
    double mean;
};

/* 600 for the 0.60.0-dev library. */
int mini_nixstats_version_code(void);
void mini_nixstats_reset(void);
void mini_nixstats_push(double x);
long long mini_nixstats_count(void);
double mini_nixstats_mean(void);
double mini_nixstats_variance(void);
struct NixStatsSummary mini_nixstats_summary(void);
double mini_nixstats_ema_push(double x, int period);
int mini_nixstats_label_len(const char *label);
double mini_nixstats_apply(double (*cb)(double), double x);

#ifdef __cplusplus
}
#endif

#endif /* NIXSTATS_H */
