#include <stdint.h>
extern uint32_t nx_register_roundtrip(uintptr_t address, uint32_t value);

int main(void) {
    // Only ordinary memory is used in the test.
    volatile uint32_t cell = 0;
    uint32_t result = nx_register_roundtrip((uintptr_t)&cell, 42);
    return result != 42 || cell != 42;
}
