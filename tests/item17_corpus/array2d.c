/* 2D array: grid fill, row/column sums, transpose, diagonals. */
#include <stdio.h>

#define ROWS 4
#define COLS 5

int main(void) {
    int grid[ROWS][COLS];
    int i;
    int j;
    int total = 0;

    for (i = 0; i < ROWS; i++) {
        for (j = 0; j < COLS; j++) {
            grid[i][j] = i * COLS + j + 1;
        }
    }
    for (i = 0; i < ROWS; i++) {
        int row_sum = 0;
        for (j = 0; j < COLS; j++) {
            printf("%3d", grid[i][j]);
            row_sum += grid[i][j];
        }
        printf("  | row sum %d\n", row_sum);
        total += row_sum;
    }
    printf("column sums:");
    for (j = 0; j < COLS; j++) {
        int col_sum = 0;
        for (i = 0; i < ROWS; i++) {
            col_sum += grid[i][j];
        }
        printf(" %d", col_sum);
    }
    printf("\ntotal = %d\n", total);
    printf("transpose[2] row:");
    for (i = 0; i < ROWS; i++) {
        printf(" %d", grid[i][2]);
    }
    printf("\ndiagonal:");
    for (i = 0; i < ROWS; i++) {
        printf(" %d", grid[i][i]);
    }
    printf("\n");
    return 0;
}
