// SPDX-License-Identifier: MIT
#ifndef _NIX_MACH_O_DYLD_H
#define _NIX_MACH_O_DYLD_H
#include <stdint.h>
int _NSGetExecutablePath(char *, uint32_t *);
uint32_t _dyld_image_count(void);
const char *_dyld_get_image_name(uint32_t);
#endif
