/* Unsupported: function pointers. */
#include <stdio.h>

static int add(int a, int b) { return a + b; }
static int mul(int a, int b) { return a * b; }

int main(void) {
    int (*op)(int, int) = add;
    printf("%d\n", op(2, 3));
    op = mul;
    printf("%d\n", op(2, 3));
    return 0;
}
