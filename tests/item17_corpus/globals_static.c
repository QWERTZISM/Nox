/* File-scope globals, static storage, and a call counter. */
#include <stdio.h>

static int call_count = 0;
int global_total = 0;
static const int weights[] = {1, 2, 4, 8, 16};
const char *program_name = "globals_static";

static int next_id(void) {
    static int id = 100;
    call_count++;
    return id++;
}

static int accumulate(int value) {
    global_total += value;
    return global_total;
}

int main(void) {
    int i;
    printf("program: %s\n", program_name);
    for (i = 0; i < 4; i++) {
        printf("id = %d, total = %d\n", next_id(), accumulate(weights[i]));
    }
    printf("calls = %d, global_total = %d\n", call_count, global_total);
    printf("weights sum check: %d\n",
           weights[0] + weights[1] + weights[2] + weights[3] + weights[4]);
    return 0;
}
