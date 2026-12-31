/* Pointer swap, pointer walking, and pointer differences. */
#include <stdio.h>

static void swap_ints(int *a, int *b) {
    int tmp = *a;
    *a = *b;
    *b = tmp;
}

int main(void) {
    int x = 17;
    int y = 42;
    int values[] = {10, 20, 30, 40, 50, 60};
    int *p;
    int *end = values + 6;
    int sum = 0;

    printf("before swap: x=%d y=%d\n", x, y);
    swap_ints(&x, &y);
    printf("after swap:  x=%d y=%d\n", x, y);

    for (p = values; p < end; p++) {
        printf("*p = %d (offset %d)\n", *p, (int)(p - values));
        sum += *p;
    }
    printf("sum = %d\n", sum);
    printf("values[2] via pointer = %d\n", *(values + 2));
    p = &values[5];
    printf("walking back: %d %d %d\n", *p, *(p - 1), *(p - 3));
    return 0;
}
