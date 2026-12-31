#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
/* Same algorithm as text.nx: repeated exact-size realloc+memcpy
   append (quadratic copy), then byte scan. Unchecked C. */
static int64_t build_scan(void){
    char *s=NULL; size_t n=0;
    for(int64_t i=0;i<6000;i++){
        s=realloc(s,n+9);
        if(!s) exit(1);
        memcpy(s+n,"abcdefgh",9);
        n+=8;
    }
    int64_t count=0,sum=0;
    for(size_t j=0;j<n;j++){
        int64_t b=(unsigned char)s[j];
        if(b==99) count++;
        sum+=b;
    }
    free(s);
    return count*1000000+sum+(int64_t)n;
}
int main(void){
    int64_t total=0;
    for(int r=0;r<2;r++) total+=build_scan();
    printf("%lld\n",(long long)total); return 0;
}
