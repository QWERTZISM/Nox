/* Division and modulo sign rules (C99 truncation toward zero). */
#include <stdio.h>
#include <stdlib.h>

int main(void) {
    int pairs[][2] = {{7, 3}, {-7, 3}, {7, -3}, {-7, -3}, {6, 3}, {-6, 3}, {1, 5}, {-1, 5}};
    int i;
    for (i = 0; i < 8; i++) {
        int a = pairs[i][0];
        int b = pairs[i][1];
        int q = a / b;
        int r = a % b;
        printf("%4d / %3d = %3d, %4d %% %3d = %3d, check q*b+r = %d\n",
               a, b, q, a, b, r, q * b + r);
    }
    printf("abs(-42) = %d, abs(42) = %d\n", abs(-42), abs(42));
    printf("unsigned: 7u / 3u = %u, 7u %% 3u = %u\n", 7u / 3u, 7u % 3u);
    return 0;
}
