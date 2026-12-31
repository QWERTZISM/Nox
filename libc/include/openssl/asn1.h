// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented OpenSSL ASN.1
// API surface the Nox host seam uses. Not an OpenSSL header.
#ifndef _NIX_OPENSSL_ASN1_H
#define _NIX_OPENSSL_ASN1_H
#include <stddef.h>
#include <time.h>
typedef struct asn1_string_st ASN1_STRING;
typedef ASN1_STRING ASN1_OCTET_STRING;
typedef ASN1_STRING ASN1_IA5STRING;
typedef ASN1_STRING ASN1_TIME;
typedef ASN1_STRING ASN1_INTEGER;
typedef struct asn1_object_st ASN1_OBJECT;
#define MBSTRING_FLAG 0x1000
#define MBSTRING_ASC (MBSTRING_FLAG|1)
ASN1_OCTET_STRING *ASN1_OCTET_STRING_new(void);
void ASN1_OCTET_STRING_free(ASN1_OCTET_STRING *);
int ASN1_OCTET_STRING_set(ASN1_OCTET_STRING *, const unsigned char *, int);
ASN1_IA5STRING *ASN1_IA5STRING_new(void);
int ASN1_STRING_set(ASN1_STRING *, const void *, int);
int ASN1_STRING_length(const ASN1_STRING *);
const unsigned char *ASN1_STRING_get0_data(const ASN1_STRING *);
int ASN1_TIME_to_tm(const ASN1_TIME *, struct tm *);
#endif
