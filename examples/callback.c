#include <stdio.h>
#include <stddef.h>
struct __attribute__((packed)) Packet { unsigned char tag; unsigned int data; };
int twice(int (*cb)(int),int x){return cb(cb(x));}
void receive(struct Packet *p){p->data=p->tag+33;}
extern int nx_exercise(void);
extern size_t nx_packet_size(void);
int main(void){
    if(nx_packet_size()!=sizeof(struct Packet))return 1;
    int result=nx_exercise();
    printf("%d\n",result);
    return result!=42;
}
