// SPDX-License-Identifier: MIT
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
/* fib.c with Nox-equivalent checked arithmetic (trap on overflow). */
static int64_t cadd(int64_t a,int64_t b){int64_t r; if(__builtin_add_overflow(a,b,&r)) abort(); return r;}
static int64_t csub(int64_t a,int64_t b){int64_t r; if(__builtin_sub_overflow(a,b,&r)) abort(); return r;}
static int64_t fib(int64_t n){ if(n<2) return n; return cadd(fib(csub(n,1)),fib(csub(n,2))); }
int main(void){ printf("%lld\n",(long long)fib(36)); return 0; }
