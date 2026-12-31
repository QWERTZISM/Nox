/* Unsupported: inline assembly. */
#include <stdio.h>

int main(void) {
    int value = 41;
    __asm__ volatile ("incl %0" : "+r" (value));
    printf("%d\n", value);
    return 0;
}
