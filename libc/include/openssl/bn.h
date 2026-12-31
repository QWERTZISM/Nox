// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented OpenSSL BN
// API surface the Nox host seam uses. Not an OpenSSL header.
#ifndef _NIX_OPENSSL_BN_H
#define _NIX_OPENSSL_BN_H
#include <openssl/asn1.h>
typedef struct bignum_st BIGNUM;
BIGNUM *BN_bin2bn(const unsigned char *, int, BIGNUM *);
int BN_bn2binpad(const BIGNUM *, unsigned char *, int);
char *BN_bn2hex(const BIGNUM *);
void BN_free(BIGNUM *);
ASN1_INTEGER *BN_to_ASN1_INTEGER(const BIGNUM *, ASN1_INTEGER *);
BIGNUM *ASN1_INTEGER_to_BN(const ASN1_INTEGER *, BIGNUM *);
#endif
