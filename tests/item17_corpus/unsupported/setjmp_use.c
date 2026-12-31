/* Unsupported: setjmp/longjmp. */
#include <stdio.h>
#include <setjmp.h>

static jmp_buf env;

static void fail(void) {
    longjmp(env, 42);
}

int main(void) {
    int code = setjmp(env);
    if (code == 0) {
        fail();
    }
    printf("caught %d\n", code);
    return 0;
}
