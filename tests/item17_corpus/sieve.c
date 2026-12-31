/* Sieve of Eratosthenes: primes below 100 and their sum. */
#include <stdio.h>
#include <stdbool.h>

#define LIMIT 100

int main(void) {
    bool composite[LIMIT];
    int i;
    int j;
    int count = 0;
    int sum = 0;

    for (i = 0; i < LIMIT; i++) {
        composite[i] = false;
    }
    for (i = 2; i * i < LIMIT; i++) {
        if (!composite[i]) {
            for (j = i * i; j < LIMIT; j += i) {
                composite[j] = true;
            }
        }
    }
    for (i = 2; i < LIMIT; i++) {
        if (!composite[i]) {
            printf("%d ", i);
            count++;
            sum += i;
        }
    }
    printf("\ncount = %d sum = %d\n", count, sum);
    return 0;
}
