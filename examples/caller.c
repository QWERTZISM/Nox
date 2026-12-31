#include <stdint.h>
#include <stdio.h>
extern long long nx_gcd(long long, long long);
int main(void) {
    long long value = nx_gcd(84, 30);
    printf("%lld\n", value);
    return value != 6;
}
