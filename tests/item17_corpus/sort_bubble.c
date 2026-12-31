/* Bubble sort with early exit; prints the array after each pass. */
#include <stdio.h>

static void print_array(const int *a, int n) {
    int i;
    for (i = 0; i < n; i++) {
        printf("%d%s", a[i], i + 1 < n ? " " : "\n");
    }
}

int main(void) {
    int a[] = {64, 34, 25, 12, 22, 11, 90, 5};
    int n = (int)(sizeof(a) / sizeof(a[0]));
    int i;
    int j;
    int swaps = 0;

    print_array(a, n);
    for (i = 0; i < n - 1; i++) {
        int swapped = 0;
        for (j = 0; j < n - 1 - i; j++) {
            if (a[j] > a[j + 1]) {
                int tmp = a[j];
                a[j] = a[j + 1];
                a[j + 1] = tmp;
                swapped = 1;
                swaps++;
            }
        }
        print_array(a, n);
        if (!swapped) {
            break;
        }
    }
    printf("swaps = %d\n", swaps);
    return 0;
}
