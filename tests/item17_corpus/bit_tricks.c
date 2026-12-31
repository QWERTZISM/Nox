/* Bit tricks: popcount, power-of-two, reversal, masks. */
#include <stdio.h>

static int popcount(unsigned x) {
    int count = 0;
    while (x != 0u) {
        x &= x - 1u;
        count++;
    }
    return count;
}

static int is_power_of_two(unsigned x) {
    return x != 0u && (x & (x - 1u)) == 0u;
}

static unsigned reverse_bits8(unsigned x) {
    unsigned result = 0u;
    int i;
    for (i = 0; i < 8; i++) {
        result = (result << 1) | (x & 1u);
        x >>= 1;
    }
    return result;
}

int main(void) {
    unsigned values[] = {0u, 1u, 7u, 16u, 255u, 1023u, 0xDEADBEEFu};
    int i;
    for (i = 0; i < 7; i++) {
        printf("0x%08x popcount=%d pow2=%d\n",
               values[i], popcount(values[i]), is_power_of_two(values[i]));
    }
    printf("reverse8(0x96) = 0x%02x\n", reverse_bits8(0x96u));
    printf("set bit 5 of 0 = %u, clear bit 3 of 255 = %u, toggle = %u\n",
           0u | (1u << 5), 255u & ~(1u << 3), 0xFFu ^ 0x0Fu);
    printf("low nibble of 0xAB = %u, high nibble = %u\n",
           0xABu & 0x0Fu, (0xABu >> 4) & 0x0Fu);
    return 0;
}
