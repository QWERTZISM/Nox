/* printf formatting variety: widths, precision, bases, signs. */
#include <stdio.h>

int main(void) {
    int n = 42;
    unsigned u = 3000000000u;
    long big = 123456789L;
    long long huge = 9007199254740993LL;
    double pi = 3.14159265358979;
    char grade = 'A';
    const char *name = "Nox";

    printf("int: %d %+d %05d %-6d|\n", n, n, n, n);
    printf("neg: %d %+d\n", -7, -7);
    printf("unsigned: %u\n", u);
    printf("long: %ld, long long: %lld\n", big, huge);
    printf("hex: %x %X %#x, octal: %o %#o\n", 255, 255, 255, 64, 64);
    printf("char: %c (%d), string: %s [%8s] [%-8s] [%.2s]\n",
           grade, (int)grade, name, name, name, name);
    printf("float: %f %.2f %8.3f %-8.3f|\n", pi, pi, pi, pi);
    printf("sci: %e %E, general: %g %g\n", 12345.678, 0.0000123, pi, 100000.0);
    printf("percent: 100%%\n");
    printf("size_t: %zu bytes for int\n", sizeof(int));
    printf("mixed: %s has %d items at $%.2f each\n", "cart", 3, 9.5);
    puts("puts adds a newline");
    putchar('x');
    putchar('\n');
    return 0;
}
