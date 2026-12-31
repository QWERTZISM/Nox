/* Student records: array of structs, average, best, grade bands. */
#include <stdio.h>
#include <string.h>

struct Student {
    char name[24];
    int id;
    double score;
};

static char grade_of(double score) {
    if (score >= 90.0) return 'A';
    if (score >= 80.0) return 'B';
    if (score >= 70.0) return 'C';
    if (score >= 60.0) return 'D';
    return 'F';
}

int main(void) {
    struct Student roster[] = {
        {"Ada", 101, 92.5},
        {"Bjarne", 102, 78.0},
        {"Grace", 103, 97.25},
        {"Dennis", 104, 64.5},
        {"Edsger", 105, 88.0},
    };
    int n = (int)(sizeof(roster) / sizeof(roster[0]));
    int i;
    double total = 0.0;
    struct Student *best = &roster[0];

    for (i = 0; i < n; i++) {
        total += roster[i].score;
        if (roster[i].score > best->score) {
            best = &roster[i];
        }
        printf("%-8s id=%d score=%5.1f grade=%c\n",
               roster[i].name, roster[i].id, roster[i].score,
               grade_of(roster[i].score));
    }
    printf("average = %.2f\n", total / n);
    printf("best = %s (%d chars)\n", best->name, (int)strlen(best->name));
    return 0;
}
