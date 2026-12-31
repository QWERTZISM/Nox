/* DIVERGENCE EXPECTED: signed integer overflow is undefined
 * behaviour in C. The C build may wrap, trap, or optimise oddly;
 * Nox checked arithmetic traps instead. The harness only checks
 * that the transpiler report lists this in "divergences" /
 * "ub_risks"; stdout equality is NOT required. */
#include <stdio.h>
#include <limits.h>

int main(void) {
    volatile int big = INT_MAX;
    int wrapped = big + 1;
    printf("INT_MAX = %d\n", INT_MAX);
    printf("INT_MAX + 1 = %d\n", wrapped);
    printf("wrapped negative = %d\n", wrapped < 0);
    return 0;
}
