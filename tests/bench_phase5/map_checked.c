// SPDX-License-Identifier: MIT
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
/* map.c (open-addressing, same table) with checked arithmetic on
   the key mix and the running total: decomposes safety cost. */
typedef struct { int64_t occupied,key,value; } Cell;
static Cell *table;
static const int64_t CAP=524288;
static int64_t cadd(int64_t a,int64_t b){int64_t r; if(__builtin_add_overflow(a,b,&r)) abort(); return r;}
static int64_t cmul(int64_t a,int64_t b){int64_t r; if(__builtin_mul_overflow(a,b,&r)) abort(); return r;}
static int64_t *probe(int64_t key,int put){
    uint64_t mix=(uint64_t)key ^ ((uint64_t)key>>32);
    uint64_t hash=mix*UINT64_C(0x9E3779B97F4A7C15);
    int64_t idx=(int64_t)(hash&(uint64_t)(CAP-1));
    for(int64_t n=0;n<CAP;n++){
        Cell *c=&table[idx];
        if(!c->occupied){ if(put){c->occupied=1;c->key=key;return &c->value;} return NULL; }
        if(c->key==key) return &c->value;
        idx=(idx+1)&(CAP-1);
    }
    return NULL;
}
int main(void){
    table=calloc((size_t)CAP,sizeof(Cell));
    if(!table) return 1;
    for(int64_t i=0;i<200000;i++){ int64_t *p=probe(cmul(i,2654435761LL)&4294967295LL,1); if(p)*p=i; }
    int64_t total=0;
    for(int64_t r=0;r<100;r++)
        for(int64_t j=0;j<200000;j++){ int64_t *p=probe(cmul(j,2654435761LL)&4294967295LL,0); total=cadd(total,p?*p:-1); }
    printf("%lld\n",(long long)total);
    free(table); return 0;
}
