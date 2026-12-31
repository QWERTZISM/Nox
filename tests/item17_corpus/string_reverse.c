/* Reverse a string in place; check palindromes. */
#include <stdio.h>
#include <string.h>

static void reverse(char *s) {
    int lo = 0;
    int hi = (int)strlen(s) - 1;
    while (lo < hi) {
        char tmp = s[lo];
        s[lo] = s[hi];
        s[hi] = tmp;
        lo++;
        hi--;
    }
}

static int is_palindrome(const char *s) {
    int lo = 0;
    int hi = (int)strlen(s) - 1;
    while (lo < hi) {
        if (s[lo] != s[hi]) {
            return 0;
        }
        lo++;
        hi--;
    }
    return 1;
}

int main(void) {
    char buf[] = "transpiler";
    const char *tests[] = {"racecar", "hello", "level", "Nox", ""};
    int i;
    printf("before: %s\n", buf);
    reverse(buf);
    printf("after:  %s\n", buf);
    reverse(buf);
    printf("again:  %s\n", buf);
    for (i = 0; i < 5; i++) {
        printf("palindrome(\"%s\") = %d\n", tests[i], is_palindrome(tests[i]));
    }
    return 0;
}
