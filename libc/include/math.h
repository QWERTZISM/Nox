// SPDX-License-Identifier: MIT
#ifndef _NIX_MATH_H
#define _NIX_MATH_H
#define HUGE_VAL __builtin_huge_val()
#define HUGE_VALF __builtin_huge_valf()
#define INFINITY __builtin_inf()
#define NAN __builtin_nan("")
#define M_PI 3.14159265358979323846
#define M_E 2.71828182845904523536
double fabs(double);
float fabsf(float);
double sqrt(double);
float sqrtf(float);
double pow(double, double);
float powf(float, float);
double exp(double);
double exp2(double);
double expm1(double);
double log(double);
double log2(double);
double log10(double);
double log1p(double);
double sin(double);
double cos(double);
double tan(double);
double asin(double);
double acos(double);
double atan(double);
double atan2(double, double);
double sinh(double);
double cosh(double);
double tanh(double);
double floor(double);
double ceil(double);
double trunc(double);
double round(double);
double rint(double);
double nearbyint(double);
double fmod(double, double);
double remainder(double, double);
double hypot(double, double);
double fmin(double, double);
double fmax(double, double);
double fdim(double, double);
double fma(double, double, double);
double ldexp(double, int);
double frexp(double, int *);
double modf(double, double *);
double scalbn(double, int);
int ilogb(double);
double logb(double);
long lrint(double);
long long llrint(double);
long lround(double);
long long llround(double);
double cbrt(double);
double erf(double);
double erfc(double);
double tgamma(double);
double lgamma(double);
float floorf(float);
float ceilf(float);
float truncf(float);
float roundf(float);
float sinf(float);
float cosf(float);
float expf(float);
float logf(float);
float atan2f(float, float);
float fmodf(float, float);
float hypotf(float, float);
#define isinf(x) __builtin_isinf(x)
#define isnan(x) __builtin_isnan(x)
#define isfinite(x) __builtin_isfinite(x)
#define signbit(x) __builtin_signbit(x)
#endif
