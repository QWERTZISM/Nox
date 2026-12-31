/* Macros, conditional compilation, and include guards in one file. */
#include <stdio.h>

#define VERSION_MAJOR 2
#define VERSION_MINOR 7
#define SQUARE(x) ((x) * (x))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define ARRAY_LEN(a) ((int)(sizeof(a) / sizeof((a)[0])))
#define DEBUG 1
/* #define EXPERIMENTAL */

#if VERSION_MAJOR >= 2
#define EDITION "modern"
#else
#define EDITION "legacy"
#endif

#ifdef DEBUG
#define LOG(msg) printf("[debug] %s\n", msg)
#else
#define LOG(msg)
#endif

#ifndef EXPERIMENTAL
#define FEATURE_STATE "stable"
#endif

int main(void) {
    int values[] = {3, 9, 4, 9, 1, 7};
    int i;
    int biggest = values[0];
    int smallest = values[0];

    LOG("starting");
    printf("version %d.%d (%s, %s)\n",
           VERSION_MAJOR, VERSION_MINOR, EDITION, FEATURE_STATE);
    printf("square(9) = %d, square(2+3) = %d\n", SQUARE(9), SQUARE(2 + 3));
    printf("max(4, 11) = %d, min(4, 11) = %d\n", MAX(4, 11), MIN(4, 11));
    for (i = 0; i < ARRAY_LEN(values); i++) {
        biggest = MAX(biggest, values[i]);
        smallest = MIN(smallest, values[i]);
    }
    printf("len = %d, biggest = %d, smallest = %d\n",
           ARRAY_LEN(values), biggest, smallest);
    return 0;
}
