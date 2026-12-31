/* SPDX-License-Identifier: MIT
 * C consumer proving the nixstats ABI from plain C. */
#include <stdio.h>
#include "nixstats.h"

static double square(double x) { return x * x; }

int main(void) {
    double values[] = {2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0};
    mini_nixstats_reset();
    for (int i = 0; i < 8; i++) mini_nixstats_push(values[i]);
    struct NixStatsSummary s = mini_nixstats_summary();
    printf("%d %lld %.2f %.2f\n", mini_nixstats_version_code(),
           s.count, s.mean, mini_nixstats_variance());
    mini_nixstats_reset();
    printf("%.4f\n", mini_nixstats_ema_push(100.0, 3));
    printf("%.4f\n", mini_nixstats_ema_push(110.0, 3));
    printf("%d %.1f\n", mini_nixstats_label_len("nixstats"),
           mini_nixstats_apply(square, 9.0));
    return 0;
}
