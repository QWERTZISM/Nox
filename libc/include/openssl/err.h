// SPDX-License-Identifier: MIT
#ifndef _NIX_OPENSSL_ERR_H
#define _NIX_OPENSSL_ERR_H
#include <stddef.h>
unsigned long ERR_get_error(void);
void ERR_clear_error(void);
void ERR_error_string_n(unsigned long, char *, size_t);
char *ERR_error_string(unsigned long, char *);
#endif
