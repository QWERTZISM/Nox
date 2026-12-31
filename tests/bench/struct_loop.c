#include <stdio.h>
#include <stdint.h>
typedef struct { int64_t x,y; } Point;
typedef struct { Point center; int64_t w,h; } Plot;
static Plot shift(Plot p,int64_t dx,int64_t dy){
    p.center.x=(p.center.x*31+dx)&1048575;
    p.center.y=(p.center.y*17+dy)&1048575;
    p.w+=p.center.x; p.h+=p.center.y; return p;
}
int main(void){
    Plot p={{10,20},0,0};
    for(int64_t i=0;i<50000000;i++) p=shift(p,(p.h&7)+1,(p.w&7)+1);
    printf("%lld\n%lld\n%lld\n%lld\n",(long long)p.center.x,(long long)p.center.y,(long long)p.w,(long long)p.h);
    return 0;
}
