/* Enum + switch state machine: a tiny traffic light / lexer state. */
#include <stdio.h>

enum Light { RED, GREEN, YELLOW };
enum LexState { ST_START, ST_NUMBER, ST_WORD, ST_DONE };

static const char *light_name(enum Light light) {
    switch (light) {
        case RED: return "red";
        case GREEN: return "green";
        case YELLOW: return "yellow";
        default: return "?";
    }
}

static enum Light next_light(enum Light light) {
    switch (light) {
        case RED: return GREEN;
        case GREEN: return YELLOW;
        case YELLOW: return RED;
        default: return RED;
    }
}

static int light_seconds(enum Light light) {
    switch (light) {
        case RED: return 30;
        case GREEN: return 25;
        case YELLOW: return 5;
        default: return 0;
    }
}

int main(void) {
    enum Light light = RED;
    enum LexState state = ST_START;
    const char *input = "42abc";
    int i;

    for (i = 0; i < 6; i++) {
        printf("%s for %ds\n", light_name(light), light_seconds(light));
        light = next_light(light);
    }

    for (i = 0; input[i] != '\0'; i++) {
        char c = input[i];
        switch (state) {
            case ST_START:
                state = (c >= '0' && c <= '9') ? ST_NUMBER : ST_WORD;
                break;
            case ST_NUMBER:
                if (!(c >= '0' && c <= '9')) {
                    state = ST_WORD;
                }
                break;
            case ST_WORD:
                break;
            case ST_DONE:
                break;
        }
        printf("char %c -> state %d\n", c, (int)state);
    }
    printf("final state = %d (word = %d)\n", (int)state, (int)ST_WORD);
    return 0;
}
