// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented OpenSSL OBJ
// API surface the Nox host seam uses. Not an OpenSSL header.
#ifndef _NIX_OPENSSL_OBJECTS_H
#define _NIX_OPENSSL_OBJECTS_H
#include <openssl/asn1.h>
#define NID_key_usage 83
#define NID_subject_alt_name 85
#define NID_basic_constraints 87
#define NID_ext_key_usage 126
ASN1_OBJECT *OBJ_txt2obj(const char *, int);
void ASN1_OBJECT_free(ASN1_OBJECT *);
const char *OBJ_nid2sn(int);
const char *OBJ_nid2ln(int);
#endif
