/* Unsupported: user-defined variadic function. */
#include <stdio.h>
#include <stdarg.h>

static int sum_all(int count, ...) {
    va_list ap;
    int total = 0;
    int i;
    va_start(ap, count);
    for (i = 0; i < count; i++) {
        total += va_arg(ap, int);
    }
    va_end(ap);
    return total;
}

int main(void) {
    printf("%d\n", sum_all(4, 1, 2, 3, 4));
    return 0;
}
