/* String library tour: strcpy/strcat/strcmp/strchr/strstr/memcpy. */
#include <stdio.h>
#include <string.h>

int main(void) {
    char buf[64];
    char copy[64];
    const char *words[] = {"apple", "apricot", "banana"};
    int i;

    strcpy(buf, "hello");
    strcat(buf, ", ");
    strcat(buf, "world");
    printf("buf = %s (len %d)\n", buf, (int)strlen(buf));

    memcpy(copy, buf, strlen(buf) + 1);
    printf("copy = %s, equal = %d\n", copy, strcmp(buf, copy) == 0);

    for (i = 0; i < 3; i++) {
        printf("strcmp(%s, apple) sign = %d\n", words[i],
               strcmp(words[i], "apple") < 0 ? -1 :
               strcmp(words[i], "apple") > 0 ? 1 : 0);
    }
    printf("strncmp(apricot, apple, 2) = %d\n",
           strncmp("apricot", "apple", 2));
    printf("strchr(buf, 'w') offset = %d\n", (int)(strchr(buf, 'w') - buf));
    printf("strstr(buf, \"wor\") offset = %d\n", (int)(strstr(buf, "wor") - buf));
    printf("strstr miss is null = %d\n", strstr(buf, "xyz") == NULL);

    memset(copy, '-', 5);
    copy[5] = '\0';
    printf("memset result = %s\n", copy);
    printf("memcmp(abc, abd, 3) sign = %d\n",
           memcmp("abc", "abd", 3) < 0 ? -1 : 1);
    return 0;
}
