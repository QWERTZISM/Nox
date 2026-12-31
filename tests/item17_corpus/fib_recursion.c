/* Fibonacci numbers: naive recursion plus an iterative cross-check. */
#include <stdio.h>

static long fib(int n) {
    if (n < 2) {
        return n;
    }
    return fib(n - 1) + fib(n - 2);
}

static long fib_iter(int n) {
    long a = 0;
    long b = 1;
    int i;
    for (i = 0; i < n; i++) {
        long next = a + b;
        a = b;
        b = next;
    }
    return a;
}

int main(void) {
    int i;
    for (i = 0; i <= 15; i++) {
        printf("fib(%d) = %ld\n", i, fib(i));
    }
    printf("iter(30) = %ld\n", fib_iter(30));
    printf("agree = %d\n", fib(20) == fib_iter(20));
    return 0;
}
