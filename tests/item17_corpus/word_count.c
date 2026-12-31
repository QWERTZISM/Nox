/* Count words, lines, and characters in a fixed text block. */
#include <stdio.h>
#include <string.h>

int main(void) {
    const char *text =
        "the quick brown fox\n"
        "jumps over the lazy dog\n"
        "the dog was not amused\n";
    int words = 0;
    int lines = 0;
    int chars = 0;
    int in_word = 0;
    int longest = 0;
    int current = 0;
    const char *p;

    for (p = text; *p != '\0'; p++) {
        chars++;
        if (*p == '\n') {
            lines++;
        }
        if (*p == ' ' || *p == '\n' || *p == '\t') {
            if (current > longest) {
                longest = current;
            }
            current = 0;
            in_word = 0;
        } else {
            if (!in_word) {
                words++;
                in_word = 1;
            }
            current++;
        }
    }
    printf("chars = %d (strlen %d)\n", chars, (int)strlen(text));
    printf("words = %d lines = %d longest = %d\n", words, lines, longest);
    return 0;
}
