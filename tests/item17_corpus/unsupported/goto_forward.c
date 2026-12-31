/* Unsupported: goto. */
#include <stdio.h>

int main(void) {
    int i;
    for (i = 0; i < 10; i++) {
        if (i == 4) {
            goto done;
        }
        printf("%d\n", i);
    }
done:
    printf("stopped at %d\n", i);
    return 0;
}
