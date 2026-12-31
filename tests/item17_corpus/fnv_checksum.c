/* FNV-1a checksum: defined unsigned wrapping arithmetic. */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

static uint32_t fnv1a32(const char *data) {
    uint32_t hash = 2166136261u;
    size_t i;
    for (i = 0; data[i] != '\0'; i++) {
        hash ^= (uint32_t)(unsigned char)data[i];
        hash *= 16777619u;
    }
    return hash;
}

static uint64_t fnv1a64(const char *data) {
    uint64_t hash = 14695981039346656037ull;
    size_t i;
    for (i = 0; data[i] != '\0'; i++) {
        hash ^= (uint64_t)(unsigned char)data[i];
        hash *= 1099511628211ull;
    }
    return hash;
}

int main(void) {
    const char *inputs[] = {"", "a", "hello", "The quick brown fox"};
    int i;
    unsigned counter = 4294967290u;
    for (i = 0; i < 4; i++) {
        printf("fnv32(\"%s\") = %08x  fnv64 = %016llx\n",
               inputs[i], fnv1a32(inputs[i]),
               (unsigned long long)fnv1a64(inputs[i]));
    }
    printf("wrapping counter:");
    for (i = 0; i < 8; i++) {
        printf(" %u", counter);
        counter += 1u;
    }
    printf("\nunsigned underflow: %u - 1 = %u\n", 0u, 0u - 1u);
    return 0;
}
