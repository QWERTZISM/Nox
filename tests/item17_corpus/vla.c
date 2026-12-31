/* Unsupported: variable-length array. */
#include <stdio.h>

static int sum_vla(int n) {
    int values[n];
    int i;
    int total = 0;
    for (i = 0; i < n; i++) {
        values[i] = i + 1;
        total += values[i];
    }
    return total;
}

int main(void) {
    printf("%d\n", sum_vla(10));
    return 0;
}
