/* Typedefs: struct alias, integer aliases, struct return by value. */
#include <stdio.h>
#include <stdint.h>

typedef struct {
    double x;
    double y;
} Point;

typedef int32_t i32;
typedef uint8_t byte;

static Point point_add(Point a, Point b) {
    Point result;
    result.x = a.x + b.x;
    result.y = a.y + b.y;
    return result;
}

static double point_dist2(Point a, Point b) {
    double dx = a.x - b.x;
    double dy = a.y - b.y;
    return dx * dx + dy * dy;
}

int main(void) {
    Point p = {1.5, 2.5};
    Point q = {4.5, 6.5};
    Point r = point_add(p, q);
    i32 signed_val = -12345;
    byte octet = 200;

    printf("p = (%.1f, %.1f), q = (%.1f, %.1f)\n", p.x, p.y, q.x, q.y);
    printf("p + q = (%.1f, %.1f)\n", r.x, r.y);
    printf("dist2(p, q) = %.1f\n", point_dist2(p, q));
    printf("i32 = %d, byte = %u, byte + 100 wraps = %u\n",
           signed_val, octet, (byte)(octet + 100));
    return 0;
}
