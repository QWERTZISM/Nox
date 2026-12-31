/* Caesar cipher: encode, decode, and a ROT13 round trip. */
#include <stdio.h>
#include <string.h>

static void caesar(const char *in, char *out, int shift) {
    int i;
    shift = ((shift % 26) + 26) % 26;
    for (i = 0; in[i] != '\0'; i++) {
        char c = in[i];
        if (c >= 'a' && c <= 'z') {
            out[i] = (char)('a' + (c - 'a' + shift) % 26);
        } else if (c >= 'A' && c <= 'Z') {
            out[i] = (char)('A' + (c - 'A' + shift) % 26);
        } else {
            out[i] = c;
        }
    }
    out[i] = '\0';
}

int main(void) {
    const char *plain = "Hello, World! Attack at dawn 0600.";
    char encoded[64];
    char decoded[64];
    char rot[64];

    caesar(plain, encoded, 3);
    caesar(encoded, decoded, -3);
    caesar(plain, rot, 13);
    printf("plain:   %s\n", plain);
    printf("shift 3: %s\n", encoded);
    printf("decoded: %s\n", decoded);
    printf("rot13:   %s\n", rot);
    printf("round trip ok = %d\n", strcmp(plain, decoded) == 0);
    return 0;
}
