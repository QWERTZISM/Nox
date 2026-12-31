/* Unsupported: long double. */
#include <stdio.h>

int main(void) {
    long double pi = 3.14159265358979323846L;
    long double area = pi * 2.0L * 2.0L;
    printf("%.10Lf\n", area);
    return 0;
}
