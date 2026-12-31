/* Character classification, done manually and via <ctype.h>. */
#include <stdio.h>
#include <ctype.h>
#include <string.h>

static int my_is_digit(char c) {
    return c >= '0' && c <= '9';
}

static int my_is_alpha(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
}

static char my_to_upper(char c) {
    if (c >= 'a' && c <= 'z') {
        return (char)(c - 'a' + 'A');
    }
    return c;
}

static char my_to_lower(char c) {
    if (c >= 'A' && c <= 'Z') {
        return (char)(c - 'A' + 'a');
    }
    return c;
}

int main(void) {
    const char *text = "Hello, Nox 2026! x=42.";
    char upper[64];
    char lower[64];
    int digits = 0;
    int alphas = 0;
    int spaces = 0;
    int punct = 0;
    int agree = 1;
    size_t i;

    for (i = 0; text[i] != '\0'; i++) {
        char c = text[i];
        upper[i] = my_to_upper(c);
        lower[i] = my_to_lower(c);
        if (my_is_digit(c)) digits++;
        if (my_is_alpha(c)) alphas++;
        if (c == ' ') spaces++;
        if (ispunct((unsigned char)c)) punct++;
        if (my_is_digit(c) != (isdigit((unsigned char)c) != 0)) agree = 0;
        if (my_is_alpha(c) != (isalpha((unsigned char)c) != 0)) agree = 0;
    }
    upper[i] = '\0';
    lower[i] = '\0';

    printf("text:  %s\nupper: %s\nlower: %s\n", text, upper, lower);
    printf("digits=%d alphas=%d spaces=%d punct=%d len=%d\n",
           digits, alphas, spaces, punct, (int)strlen(text));
    printf("manual agrees with ctype = %d\n", agree);
    printf("atoi-style value of '42' = %d\n",
           ('4' - '0') * 10 + ('2' - '0'));
    return 0;
}
