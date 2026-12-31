#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
/* Manual equivalent of alloc_rec.nx: calloc per frame (Nox alloc
   zero-initializes), explicit counter bump + free on exit (C has
   no defer/auto-cleanup). Data-dependent fill. */
static int64_t cleanups=0;
static int64_t work(int64_t depth,int64_t seed){
    int64_t *a=calloc(32,sizeof(int64_t));
    if(!a) exit(1);
    a[0]=seed;
    for(int64_t i=1;i<32;i++)
        a[i]=(a[i-1]*1103515245+12345+depth)&2147483647;
    int64_t sum=0;
    for(int64_t i=0;i<32;i++) sum+=a[i];
    if(depth>0) sum+=work(depth-1,a[31]);
    cleanups+=1;
    free(a);
    return sum;
}
int main(void){
    int64_t total=0;
    for(int r=0;r<20000;r++) total+=work(50,r+1);
    printf("%lld\n%lld\n",(long long)total,(long long)cleanups);
    return 0;
}
