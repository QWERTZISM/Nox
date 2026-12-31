// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented OpenSSL RAND
// API surface the Nox host seam uses. Not an OpenSSL header.
#ifndef _NIX_OPENSSL_RAND_H
#define _NIX_OPENSSL_RAND_H
int RAND_bytes(unsigned char *, int);
#endif
