// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented OpenSSL PEM
// API surface the Nox host seam uses. Not an OpenSSL header.
#ifndef _NIX_OPENSSL_PEM_H
#define _NIX_OPENSSL_PEM_H
#include <stdio.h>
#include <openssl/evp.h>
#include <openssl/x509v3.h>
typedef struct bio_st BIO;
BIO *BIO_new_file(const char *, const char *);
BIO *BIO_new_mem_buf(const void *, int);
int BIO_free(BIO *);
X509 *PEM_read_bio_X509(BIO *, X509 **, void *, void *);
EVP_PKEY *PEM_read_bio_PrivateKey(BIO *, EVP_PKEY **, void *, void *);
EVP_PKEY *PEM_read_PrivateKey(FILE *, EVP_PKEY **, void *, void *);
int PEM_write_PrivateKey(FILE *, const EVP_PKEY *, const void *,
                         const unsigned char *, int, void *, void *);
int PEM_write_X509(FILE *, const X509 *);
#endif
