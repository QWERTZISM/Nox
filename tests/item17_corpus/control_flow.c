/* Control flow: do-while, continue, short-circuit, nested loops. */
#include <stdio.h>

static int counter = 0;

static int bump(int value) {
    counter++;
    return value;
}

int main(void) {
    int i;
    int sum = 0;
    int n = 1;

    for (i = 1; i <= 20; i++) {
        if (i % 3 == 0) {
            continue;
        }
        if (i > 15) {
            break;
        }
        sum += i;
    }
    printf("sum skipping multiples of 3 up to 15 = %d\n", sum);

    do {
        printf("doubling: %d\n", n);
        n *= 2;
    } while (n < 100);

    /* Short-circuit: bump must run only when needed. */
    printf("and: %d, counter = %d\n", 0 && bump(1), counter);
    printf("or:  %d, counter = %d\n", 1 || bump(1), counter);
    printf("and2: %d, counter = %d\n", 1 && bump(5), counter);

    for (i = 0; i < 3; i++) {
        int j;
        for (j = 0; j < 3; j++) {
            if (i == j) {
                printf(" X");
            } else {
                printf(" .");
            }
        }
        printf("\n");
    }
    printf("ternary chain: %s\n",
           sum > 100 ? "big" : sum > 50 ? "medium" : "small");
    return 0;
}
