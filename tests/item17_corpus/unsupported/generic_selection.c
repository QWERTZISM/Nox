/* Unsupported: _Generic selection. */
#include <stdio.h>

#define TYPE_NAME(x) _Generic((x), \
    int: "int", \
    double: "double", \
    default: "other")

int main(void) {
    printf("%s %s %s\n", TYPE_NAME(1), TYPE_NAME(1.5), TYPE_NAME("s"));
    return 0;
}
