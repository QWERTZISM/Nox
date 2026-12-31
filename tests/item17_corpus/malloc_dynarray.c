/* Growable int array on the heap with malloc/realloc/free. */
#include <stdio.h>
#include <stdlib.h>

struct IntVec {
    int *data;
    int len;
    int cap;
};

static void vec_push(struct IntVec *v, int value) {
    if (v->len == v->cap) {
        int new_cap = v->cap == 0 ? 4 : v->cap * 2;
        int *grown = realloc(v->data, (size_t)new_cap * sizeof(int));
        if (grown == NULL) {
            fprintf(stderr, "out of memory\n");
            exit(1);
        }
        v->data = grown;
        v->cap = new_cap;
        printf("grew to cap %d\n", v->cap);
    }
    v->data[v->len] = value;
    v->len++;
}

int main(void) {
    struct IntVec v;
    int i;
    long sum = 0;
    v.data = NULL;
    v.len = 0;
    v.cap = 0;

    for (i = 1; i <= 10; i++) {
        vec_push(&v, i * i);
    }
    for (i = 0; i < v.len; i++) {
        printf("%d ", v.data[i]);
        sum += v.data[i];
    }
    printf("\nlen = %d cap = %d sum = %ld\n", v.len, v.cap, sum);
    free(v.data);
    return 0;
}
