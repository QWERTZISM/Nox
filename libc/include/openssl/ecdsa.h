// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented OpenSSL ECDSA
// API surface the Nox host seam uses. Not an OpenSSL header.
#ifndef _NIX_OPENSSL_ECDSA_H
#define _NIX_OPENSSL_ECDSA_H
#include <openssl/bn.h>
typedef struct ecdsa_sig_st ECDSA_SIG;
ECDSA_SIG *d2i_ECDSA_SIG(ECDSA_SIG **, const unsigned char **, long);
void ECDSA_SIG_free(ECDSA_SIG *);
void ECDSA_SIG_get0(const ECDSA_SIG *, const BIGNUM **, const BIGNUM **);
#endif
