/* Multi-function program with prototypes before definitions. */
#include <stdio.h>

static int is_even(int n);
static int collatz_steps(int n);
static void print_collatz(int n);
static double harmonic(int n);

int main(void) {
    int starts[] = {6, 27, 12, 100};
    int i;
    for (i = 0; i < 4; i++) {
        print_collatz(starts[i]);
    }
    printf("harmonic(10) = %.6f\n", harmonic(10));
    printf("even checks: %d %d %d %d\n",
           is_even(0), is_even(1), is_even(42), is_even(-3));
    return 0;
}

static int is_even(int n) {
    return n % 2 == 0;
}

static int collatz_steps(int n) {
    int steps = 0;
    while (n != 1) {
        if (is_even(n)) {
            n /= 2;
        } else {
            n = 3 * n + 1;
        }
        steps++;
    }
    return steps;
}

static void print_collatz(int n) {
    printf("collatz(%d) takes %d steps\n", n, collatz_steps(n));
}

static double harmonic(int n) {
    double sum = 0.0;
    int i;
    for (i = 1; i <= n; i++) {
        sum += 1.0 / i;
    }
    return sum;
}
