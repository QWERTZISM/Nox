/* Tiny string->int hash table with linear probing. */
#include <stdio.h>
#include <string.h>

#define TABLE_SIZE 16

struct Entry {
    const char *key;
    int value;
    int used;
};

static unsigned hash_key(const char *s) {
    unsigned h = 5381u;
    while (*s != '\0') {
        h = h * 33u + (unsigned char)*s;
        s++;
    }
    return h;
}

static void table_put(struct Entry *table, const char *key, int value) {
    unsigned slot = hash_key(key) % TABLE_SIZE;
    while (table[slot].used && strcmp(table[slot].key, key) != 0) {
        slot = (slot + 1u) % TABLE_SIZE;
    }
    table[slot].key = key;
    table[slot].value = value;
    table[slot].used = 1;
}

static int table_get(const struct Entry *table, const char *key, int fallback) {
    unsigned slot = hash_key(key) % TABLE_SIZE;
    int tries;
    for (tries = 0; tries < TABLE_SIZE; tries++) {
        if (!table[slot].used) {
            return fallback;
        }
        if (strcmp(table[slot].key, key) == 0) {
            return table[slot].value;
        }
        slot = (slot + 1u) % TABLE_SIZE;
    }
    return fallback;
}

int main(void) {
    struct Entry table[TABLE_SIZE];
    const char *names[] = {"apple", "banana", "cherry", "date", "elderberry"};
    int i;
    for (i = 0; i < TABLE_SIZE; i++) {
        table[i].key = NULL;
        table[i].value = 0;
        table[i].used = 0;
    }
    for (i = 0; i < 5; i++) {
        table_put(table, names[i], (i + 1) * 100);
    }
    table_put(table, "banana", 222);
    for (i = 0; i < 5; i++) {
        printf("%s -> %d\n", names[i], table_get(table, names[i], -1));
    }
    printf("fig -> %d\n", table_get(table, "fig", -1));
    return 0;
}
