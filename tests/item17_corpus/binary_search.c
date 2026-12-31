/* Binary search: hits, misses, and probe counts. */
#include <stdio.h>

static int binary_search(const int *a, int n, int target, int *probes) {
    int lo = 0;
    int hi = n - 1;
    *probes = 0;
    while (lo <= hi) {
        int mid = lo + (hi - lo) / 2;
        (*probes)++;
        if (a[mid] == target) {
            return mid;
        } else if (a[mid] < target) {
            lo = mid + 1;
        } else {
            hi = mid - 1;
        }
    }
    return -1;
}

int main(void) {
    int a[] = {2, 5, 8, 12, 16, 23, 38, 56, 72, 91};
    int targets[] = {2, 23, 91, 24, 0, 100, 56};
    int n = (int)(sizeof(a) / sizeof(a[0]));
    int t = (int)(sizeof(targets) / sizeof(targets[0]));
    int i;
    for (i = 0; i < t; i++) {
        int probes = 0;
        int idx = binary_search(a, n, targets[i], &probes);
        printf("search %d -> index %d (%d probes)\n", targets[i], idx, probes);
    }
    return 0;
}
