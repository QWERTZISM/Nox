#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
/* Grow-from-empty checked twin of vector.nx: min-8 then triple
   growth (Nox 0.44 policy), bounds-checked indexing, checked add.
   Headline vector.c is pre-sized unchecked; this decomposes the
   representation+safety cost from codegen cost (as in 0.44). */
static int64_t cadd(int64_t a,int64_t b){int64_t r; if(__builtin_add_overflow(a,b,&r)) abort(); return r;}
static int64_t build_sum(void){
    int64_t n=10000000, len=0, cap=1;
    int64_t *v=malloc((size_t)cap*sizeof(int64_t));
    if(!v) exit(1);
    for(int64_t i=0;i<n;i++){
        if(len==cap){
            cap = cap<8 ? 8 : cap*3;
            v=realloc(v,(size_t)cap*sizeof(int64_t));
            if(!v) exit(1);
        }
        v[len++]=i;
    }
    int64_t total=0;
    for(int64_t j=0;j<n;j++){
        if(j<0||j>=len) abort();
        total=cadd(total,v[j]);
    }
    free(v);
    return cadd(total,len);
}
int main(void){
    int64_t total=0;
    for(int r=0;r<4;r++) total=cadd(total,build_sum());
    printf("%lld\n",(long long)total); return 0;
}
