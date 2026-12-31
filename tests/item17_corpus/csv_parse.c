/* Parse CSV-ish rows: name,age,city with strtok and atoi. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void) {
    char data[] =
        "ada,36,london\n"
        "grace,85,new york\n"
        "alan,41,london\n"
        "edsger,72,nuenen\n";
    char *lines[16];
    int line_count = 0;
    char *line;
    int rows = 0;
    int age_total = 0;
    int london = 0;
    int i;

    /* Split into lines first; strtok keeps only one state. */
    line = strtok(data, "\n");
    while (line != NULL && line_count < 16) {
        lines[line_count++] = line;
        line = strtok(NULL, "\n");
    }
    for (i = 0; i < line_count; i++) {
        char *name = strtok(lines[i], ",");
        char *age_text = strtok(NULL, ",");
        char *city = strtok(NULL, ",");
        int age = atoi(age_text);
        printf("row %d: %s is %d, lives in %s\n", rows, name, age, city);
        age_total += age;
        if (strcmp(city, "london") == 0) {
            london++;
        }
        rows++;
    }
    printf("rows = %d, mean age = %.1f, in london = %d\n",
           rows, (double)age_total / rows, london);
    return 0;
}
