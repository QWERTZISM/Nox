/* Unsupported: unions (type punning). */
#include <stdio.h>
#include <stdint.h>

union FloatBits {
    float f;
    uint32_t u;
};

int main(void) {
    union FloatBits v;
    v.f = 1.0f;
    printf("%08x\n", v.u);
    return 0;
}
