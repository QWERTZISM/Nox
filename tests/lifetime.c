#include <stddef.h>
#include <stdlib.h>
#include <stdio.h>
extern int nx_exercise(void);
extern void nx_early(void), nx_normal(void);
extern void *__real_calloc(size_t,size_t);
extern void __real_free(void *);
static int allocated, freed;
void *__wrap_calloc(size_t n,size_t size){
    allocated++;
    return __real_calloc(n,size);
}
void __wrap_free(void *p){
    if (!p) abort();
    freed++;
    __real_free(p);
}
int main(void){
    if(nx_exercise()!=6)return 1;
    nx_early();
    nx_normal();
    printf("%d %d\n",allocated,freed);
    return allocated!=freed;
}
