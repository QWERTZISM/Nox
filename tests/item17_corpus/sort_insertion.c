/* Insertion sort of words by length, then alphabetically. */
#include <stdio.h>
#include <string.h>

int main(void) {
    const char *words[] = {"pear", "fig", "banana", "kiwi", "plum", "date", "fig"};
    int n = (int)(sizeof(words) / sizeof(words[0]));
    int i;
    int j;

    for (i = 1; i < n; i++) {
        const char *key = words[i];
        j = i - 1;
        while (j >= 0 && (strlen(words[j]) > strlen(key) ||
                          (strlen(words[j]) == strlen(key) &&
                           strcmp(words[j], key) > 0))) {
            words[j + 1] = words[j];
            j--;
        }
        words[j + 1] = key;
    }
    for (i = 0; i < n; i++) {
        printf("%s (%d)\n", words[i], (int)strlen(words[i]));
    }
    return 0;
}
