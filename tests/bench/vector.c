#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
static int64_t build_sum(void){
    int64_t n=10000000;
    int64_t *v=malloc((size_t)n*sizeof(int64_t));
    if(!v) exit(1);
    for(int64_t i=0;i<n;i++) v[i]=i;
    int64_t total=0;
    for(int64_t j=0;j<n;j++) total+=v[j];
    free(v);
    return total+n;
}
int main(void){
    int64_t total=0;
    for(int r=0;r<4;r++) total+=build_sum();
    printf("%lld\n",(long long)total); return 0;
}
