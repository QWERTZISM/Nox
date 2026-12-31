/* Euclid's algorithm: gcd, lcm, and reducing fractions. */
#include <stdio.h>

static long gcd(long a, long b) {
    while (b != 0) {
        long r = a % b;
        a = b;
        b = r;
    }
    return a;
}

static long lcm(long a, long b) {
    return a / gcd(a, b) * b;
}

int main(void) {
    long pairs[][2] = {{48, 36}, {17, 5}, {270, 192}, {100, 10}, {7, 7}};
    int i;
    for (i = 0; i < 5; i++) {
        long a = pairs[i][0];
        long b = pairs[i][1];
        printf("gcd(%ld, %ld) = %ld, lcm = %ld\n", a, b, gcd(a, b), lcm(a, b));
    }
    printf("84/126 reduced = %ld/%ld\n", 84L / gcd(84, 126), 126L / gcd(84, 126));
    return 0;
}
