#include "../std/allocator.h"
#include <stdlib.h>
#include <stdio.h>
static int allocations, growths, releases;
void *nix_rt_calloc(size_t n,size_t size){ allocations++;return calloc(n,size); }
void *nix_rt_realloc(void *p,size_t size){ growths++;return realloc(p,size); }
void nix_rt_free(void *p){ releases++;free(p); }
extern int nx_sample(void);
int main(void){
    int result=nx_sample();
    printf("%d %d %d %d\n",result,allocations,growths,releases);
    return result!=42 || allocations!=1 || growths!=1 || releases!=1;
}
