/* Run-length encoding and decoding of a byte string. */
#include <stdio.h>
#include <string.h>

static int rle_encode(const char *in, char *out) {
    int i = 0;
    int o = 0;
    while (in[i] != '\0') {
        int run = 1;
        while (in[i + run] == in[i]) {
            run++;
        }
        o += sprintf(out + o, "%c%d", in[i], run);
        i += run;
    }
    out[o] = '\0';
    return o;
}

static int rle_decode(const char *in, char *out) {
    int i = 0;
    int o = 0;
    while (in[i] != '\0') {
        char c = in[i++];
        int run = 0;
        while (in[i] >= '0' && in[i] <= '9') {
            run = run * 10 + (in[i] - '0');
            i++;
        }
        while (run-- > 0) {
            out[o++] = c;
        }
    }
    out[o] = '\0';
    return o;
}

int main(void) {
    const char *samples[] = {"aaabbbbcdd", "xyz", "aaaaaaaaaaaa", "aabbaa"};
    char encoded[64];
    char decoded[64];
    int i;
    for (i = 0; i < 4; i++) {
        int elen = rle_encode(samples[i], encoded);
        int dlen = rle_decode(encoded, decoded);
        printf("%s -> %s -> %s (ok=%d, %d->%d bytes)\n",
               samples[i], encoded, decoded,
               strcmp(samples[i], decoded) == 0, dlen, elen);
    }
    return 0;
}
