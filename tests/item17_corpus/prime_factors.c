/* Prime factorisation by trial division. */
#include <stdio.h>

static void factorise(long n) {
    long d;
    int first = 1;
    printf("%ld = ", n);
    if (n < 2) {
        printf("%ld\n", n);
        return;
    }
    for (d = 2; d * d <= n; d++) {
        while (n % d == 0) {
            printf("%s%ld", first ? "" : " x ", d);
            first = 0;
            n /= d;
        }
    }
    if (n > 1) {
        printf("%s%ld", first ? "" : " x ", n);
    }
    printf("\n");
}

int main(void) {
    long numbers[] = {2, 12, 97, 360, 1024, 999983, 720720};
    int i;
    for (i = 0; i < 7; i++) {
        factorise(numbers[i]);
    }
    return 0;
}
