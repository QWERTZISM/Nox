#include <pthread.h>
#include <stdint.h>
#include <stdio.h>

enum { THREADS = 4, STEPS = 50000 };
extern void mini_increment(void);
extern uint32_t mini_snapshot(void);

static void *worker(void *unused) {
    (void)unused;
    for (int i = 0; i < STEPS; ++i) mini_increment();
    return NULL;
}
int main(void) {
    pthread_t threads[THREADS];
    for (int i = 0; i < THREADS; ++i)
        if (pthread_create(&threads[i], NULL, worker, NULL)) return 2;
    for (int i = 0; i < THREADS; ++i)
        if (pthread_join(threads[i], NULL)) return 3;
    uint32_t result = mini_snapshot();
    printf("%u\n", (unsigned)result);
    return result != THREADS * STEPS;
}
