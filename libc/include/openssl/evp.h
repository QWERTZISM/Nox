// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented OpenSSL EVP
// API surface the Nox host seam uses. Not an OpenSSL header.
#ifndef _NIX_OPENSSL_EVP_H
#define _NIX_OPENSSL_EVP_H
#include <stddef.h>
#include <openssl/bn.h>
typedef struct evp_md_st EVP_MD;
typedef struct evp_md_ctx_st EVP_MD_CTX;
typedef struct engine_st ENGINE;
typedef struct evp_pkey_st EVP_PKEY;
#define EVP_MAX_MD_SIZE 64
const EVP_MD *EVP_sha256(void);
const EVP_MD *EVP_sha1(void);
const EVP_MD *EVP_md5(void);
EVP_MD_CTX *EVP_MD_CTX_new(void);
void EVP_MD_CTX_free(EVP_MD_CTX *);
int EVP_DigestInit_ex(EVP_MD_CTX *, const EVP_MD *, ENGINE *);
int EVP_DigestUpdate(EVP_MD_CTX *, const void *, size_t);
int EVP_DigestFinal_ex(EVP_MD_CTX *, unsigned char *, unsigned int *);
int EVP_Digest(const void *, size_t, unsigned char *, unsigned int *,
               const EVP_MD *, ENGINE *);
EVP_PKEY *EVP_PKEY_Q_keygen(void *, const char *, const char *,
                            const char *, ...);
void EVP_PKEY_free(EVP_PKEY *);
int EVP_PKEY_get_base_id(const EVP_PKEY *);
#define EVP_PKEY_base_id EVP_PKEY_get_base_id
int EVP_PKEY_get_bn_param(const EVP_PKEY *, const char *, BIGNUM **);
int EVP_DigestSignInit(EVP_MD_CTX *, void **, const EVP_MD *, ENGINE *,
                       EVP_PKEY *);
int EVP_DigestSignUpdate(EVP_MD_CTX *, const void *, size_t);
int EVP_DigestSignFinal(EVP_MD_CTX *, unsigned char *, size_t *);
void CRYPTO_free(void *, const char *, int);
#define OPENSSL_free(addr) CRYPTO_free((addr), __FILE__, __LINE__)
#endif
