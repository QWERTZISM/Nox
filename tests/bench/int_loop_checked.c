#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
/* int_loop.c with Nox-equivalent checked arithmetic: every + and *
   overflow-checked with trap-on-overflow (abort stands in for
   llvm.trap). Decomposes safety cost vs codegen cost. */
static int64_t cadd(int64_t a,int64_t b){int64_t r; if(__builtin_add_overflow(a,b,&r)) abort(); return r;}
static int64_t cmul(int64_t a,int64_t b){int64_t r; if(__builtin_mul_overflow(a,b,&r)) abort(); return r;}
int main(void){
    int64_t x=123456789;
    for(int64_t i=0;i<200000000;i++)
        x=cadd(cmul(x^(x>>13),1103515245),cadd(12345,i))&2147483647;
    printf("%lld\n",(long long)x); return 0;
}
