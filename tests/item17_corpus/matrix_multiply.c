/* 3x3 matrix multiplication and trace. */
#include <stdio.h>

#define N 3

static void print_matrix(const int m[N][N]) {
    int i;
    int j;
    for (i = 0; i < N; i++) {
        for (j = 0; j < N; j++) {
            printf("%4d", m[i][j]);
        }
        printf("\n");
    }
}

int main(void) {
    int a[N][N] = {{1, 2, 3}, {4, 5, 6}, {7, 8, 9}};
    int b[N][N] = {{9, 8, 7}, {6, 5, 4}, {3, 2, 1}};
    int c[N][N];
    int i;
    int j;
    int k;
    int trace = 0;

    for (i = 0; i < N; i++) {
        for (j = 0; j < N; j++) {
            int acc = 0;
            for (k = 0; k < N; k++) {
                acc += a[i][k] * b[k][j];
            }
            c[i][j] = acc;
        }
    }
    printf("A * B =\n");
    print_matrix(c);
    for (i = 0; i < N; i++) {
        trace += c[i][i];
    }
    printf("trace = %d\n", trace);
    return 0;
}
