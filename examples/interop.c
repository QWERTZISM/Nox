#include <stddef.h>
#include <stdio.h>
struct Pair { int x; double y; };
extern void nx_update(struct Pair *, int *);
extern size_t nx_pair_size(void);
extern size_t nx_pair_alignment(void);
int main(void) {
    if (nx_pair_size() != sizeof(struct Pair) ||
        nx_pair_alignment() != _Alignof(struct Pair)) return 1;
    struct Pair p = {9, 2.5};
    int result = 0;
    nx_update(&p, &result);
    printf("%d %.1f %d\n", p.x, p.y, result);
    return p.x != 10 || p.y != 5.0 || result != 10;
}
