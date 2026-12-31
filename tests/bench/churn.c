#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
/* Manual equivalent of churn.nx: outer array of inner growable
   arrays (min-8 then triple growth, same policy as Nox Vector),
   push 1000x50, pop-and-sum in reverse, free everything. */
typedef struct { int64_t *data; int64_t len, cap; } Vec;
static void vpush(Vec *v, int64_t x){
    if(v->len==v->cap){
        int64_t nc = v->cap<8 ? 8 : v->cap*3;
        v->data=realloc(v->data,(size_t)nc*sizeof(int64_t));
        if(!v->data) exit(1);
        v->cap=nc;
    }
    v->data[v->len++]=x;
}
static int64_t run(void){
    Vec outer={NULL,0,0};
    for(int64_t i=0;i<1000;i++){
        Vec inner={NULL,0,0};
        for(int64_t j=0;j<50;j++) vpush(&inner,i*50+j);
        if(outer.len==outer.cap){
            int64_t nc = outer.cap<8 ? 8 : outer.cap*3;
            outer.data=realloc(outer.data,(size_t)nc*sizeof(Vec));
            if(!outer.data) exit(1);
            outer.cap=nc;
        }
        ((Vec*)outer.data)[outer.len++]=inner;
    }
    int64_t total=0;
    while(outer.len>0){
        Vec inner=((Vec*)outer.data)[--outer.len];
        while(inner.len>0) total+=inner.data[--inner.len];
        free(inner.data);
    }
    free(outer.data);
    return total;
}
int main(void){
    int64_t total=0;
    for(int r=0;r<2000;r++) total+=run();
    printf("%lld\n",(long long)total); return 0;
}
