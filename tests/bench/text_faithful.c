#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
/* Faithful-cost twin of text.nx: concat = fresh allocation copying
   both operands (no realloc in-place extension), and the scan
   re-measures strlen(s) for the bounds check on every index,
   mirroring Nox string indexing s[j] (untyped NUL-terminated
   strings carry no length). Decomposes representation cost. */
static int64_t build_scan(void){
    char *s=malloc(1); s[0]=0;
    for(int64_t i=0;i<6000;i++){
        size_t n=strlen(s);
        char *t=malloc(n+9);
        if(!t) exit(1);
        memcpy(t,s,n); memcpy(t+n,"abcdefgh",9);
        free(s); s=t;
    }
    int64_t n=(int64_t)strlen(s), count=0, sum=0;
    for(int64_t j=0;j<n;j++){
        if(j<0||j>=(int64_t)strlen(s)) abort();
        int64_t b=(unsigned char)s[j];
        if(b==99) count++;
        sum+=b;
    }
    free(s);
    return count*1000000+sum+n;
}
int main(void){
    int64_t total=0;
    for(int r=0;r<2;r++) total+=build_scan();
    printf("%lld\n",(long long)total); return 0;
}
