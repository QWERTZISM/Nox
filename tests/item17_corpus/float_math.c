/* Floating point: Newton square root, averages, variance. */
#include <stdio.h>
#include <math.h>

static double newton_sqrt(double x) {
    double guess = x / 2.0;
    int i;
    if (x <= 0.0) {
        return 0.0;
    }
    for (i = 0; i < 20; i++) {
        guess = 0.5 * (guess + x / guess);
    }
    return guess;
}

int main(void) {
    double readings[] = {2.5, 3.75, 1.25, 4.0, 3.5, 2.0};
    int n = (int)(sizeof(readings) / sizeof(readings[0]));
    int i;
    double sum = 0.0;
    double mean;
    double var = 0.0;

    for (i = 0; i < n; i++) {
        sum += readings[i];
    }
    mean = sum / n;
    for (i = 0; i < n; i++) {
        double d = readings[i] - mean;
        var += d * d;
    }
    var /= n;

    printf("sqrt(2)  newton = %.10f libm = %.10f\n", newton_sqrt(2.0), sqrt(2.0));
    printf("sqrt(144) = %.6f\n", newton_sqrt(144.0));
    printf("mean = %.6f variance = %.6f stddev = %.6f\n",
           mean, var, newton_sqrt(var));
    printf("fabs(-3.5) = %.1f floor(3.7) = %.1f ceil(3.2) = %.1f\n",
           fabs(-3.5), floor(3.7), ceil(3.2));
    printf("pow(2, 10) = %.1f\n", pow(2.0, 10.0));
    return 0;
}
