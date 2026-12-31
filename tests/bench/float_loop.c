#include <stdio.h>
#include <stdint.h>
int main(void){
    double x=1.0,y=2.0;
    for(int64_t i=0;i<50000000;i++){ x=x*0.75+y*0.25; y=y*0.625+x*0.375; }
    printf("%lld\n%lld\n",(long long)(x*1000000000.0),(long long)(y*1000000000.0)); return 0;
}
