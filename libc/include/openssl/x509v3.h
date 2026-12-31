// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented OpenSSL X.509
// API surface the Nox host seam uses. Not an OpenSSL header.
#ifndef _NIX_OPENSSL_X509V3_H
#define _NIX_OPENSSL_X509V3_H
#include <openssl/ssl.h>
#include <openssl/evp.h>
#include <openssl/asn1.h>
#include <openssl/objects.h>
#define X509_V_OK 0
#define X509_CHECK_FLAG_NO_PARTIAL_WILDCARDS 4
#define GEN_DNS 2
#define GEN_IPADD 7
#define X509V3_ADD_DEFAULT 0L
typedef struct x509_req_st X509_REQ;
typedef struct x509_extension_st X509_EXTENSION;
typedef struct general_name_st {
    int type;
    union {
        ASN1_IA5STRING *dNSName;
        ASN1_OCTET_STRING *iPAddress;
    } d;
} GENERAL_NAME;
typedef STACK_OF(GENERAL_NAME) GENERAL_NAMES;
X509_NAME *X509_get_subject_name(const X509 *);
X509_NAME *X509_get_issuer_name(const X509 *);
char *X509_NAME_oneline(const X509_NAME *, char *, int);
int X509_NAME_add_entry_by_txt(X509_NAME *, const char *, int,
                               const unsigned char *, int, int, int);
void X509_free(X509 *);
const char *X509_verify_cert_error_string(long);
X509 *X509_new(void);
int X509_set_version(X509 *, long);
ASN1_INTEGER *X509_get_serialNumber(X509 *);
ASN1_TIME *X509_getm_notBefore(const X509 *);
ASN1_TIME *X509_getm_notAfter(const X509 *);
#define X509_get_notBefore X509_getm_notBefore
#define X509_get_notAfter X509_getm_notAfter
ASN1_TIME *X509_gmtime_adj(ASN1_TIME *, long);
int X509_set_pubkey(X509 *, EVP_PKEY *);
EVP_PKEY *X509_get_pubkey(X509 *);
int X509_set_issuer_name(X509 *, X509_NAME *);
int X509_add_ext(X509 *, X509_EXTENSION *, int);
int X509_add1_ext_i2d(X509 *, int, void *, int, unsigned long);
int X509_sign(X509 *, EVP_PKEY *, const EVP_MD *);
int X509_check_private_key(const X509 *, const EVP_PKEY *);
int X509_check_ca(const X509 *);
int X509_digest(const X509 *, const EVP_MD *, unsigned char *,
                unsigned int *);
int X509_get_signature_nid(const X509 *);
void *X509_get_ext_d2i(const X509 *, int, int *, int *);
X509_EXTENSION *X509V3_EXT_conf_nid(void *, void *, int, const char *);
X509_EXTENSION *X509V3_EXT_i2d(int, int, void *);
X509_EXTENSION *X509_EXTENSION_create_by_OBJ(X509_EXTENSION **,
                                             ASN1_OBJECT *, int,
                                             ASN1_OCTET_STRING *);
void X509_EXTENSION_free(X509_EXTENSION *);
X509_REQ *X509_REQ_new(void);
void X509_REQ_free(X509_REQ *);
int X509_REQ_set_version(X509_REQ *, long);
X509_NAME *X509_REQ_get_subject_name(const X509_REQ *);
int X509_REQ_set_pubkey(X509_REQ *, EVP_PKEY *);
int X509_REQ_add_extensions(X509_REQ *, STACK_OF(X509_EXTENSION) *);
int X509_REQ_sign(X509_REQ *, EVP_PKEY *, const EVP_MD *);
int i2d_X509_REQ(X509_REQ *, unsigned char **);
GENERAL_NAME *GENERAL_NAME_new(void);
void GENERAL_NAME_free(GENERAL_NAME *);
void GENERAL_NAME_set0_value(GENERAL_NAME *, int, void *);
struct stack_st_OPENSSL;
struct stack_st_OPENSSL *OPENSSL_sk_new_null(void);
int OPENSSL_sk_num(const struct stack_st_OPENSSL *);
void *OPENSSL_sk_value(const struct stack_st_OPENSSL *, int);
int OPENSSL_sk_push(struct stack_st_OPENSSL *, const void *);
void OPENSSL_sk_pop_free(struct stack_st_OPENSSL *,
                         void (*)(void *));
#define sk_X509_new_null() \
    ((STACK_OF(X509) *)OPENSSL_sk_new_null())
#define sk_X509_num(sk) \
    OPENSSL_sk_num((const struct stack_st_OPENSSL *)(sk))
#define sk_X509_value(sk, i) \
    ((X509 *)OPENSSL_sk_value( \
        (const struct stack_st_OPENSSL *)(sk), (i)))
#define sk_X509_push(sk, x) \
    OPENSSL_sk_push((struct stack_st_OPENSSL *)(sk), (x))
#define sk_X509_pop_free(sk, freefunc) \
    OPENSSL_sk_pop_free((struct stack_st_OPENSSL *)(sk), \
                        (void (*)(void *))(freefunc))
#define sk_GENERAL_NAME_new_null() \
    ((STACK_OF(GENERAL_NAME) *)OPENSSL_sk_new_null())
#define sk_GENERAL_NAME_num(sk) \
    OPENSSL_sk_num((const struct stack_st_OPENSSL *)(sk))
#define sk_GENERAL_NAME_value(sk, i) \
    ((GENERAL_NAME *)OPENSSL_sk_value( \
        (const struct stack_st_OPENSSL *)(sk), (i)))
#define sk_GENERAL_NAME_push(sk, x) \
    OPENSSL_sk_push((struct stack_st_OPENSSL *)(sk), (x))
#define sk_GENERAL_NAME_pop_free(sk, freefunc) \
    OPENSSL_sk_pop_free((struct stack_st_OPENSSL *)(sk), \
                        (void (*)(void *))(freefunc))
#define sk_X509_EXTENSION_new_null() \
    ((STACK_OF(X509_EXTENSION) *)OPENSSL_sk_new_null())
#define sk_X509_EXTENSION_push(sk, x) \
    OPENSSL_sk_push((struct stack_st_OPENSSL *)(sk), (x))
#define sk_X509_EXTENSION_pop_free(sk, freefunc) \
    OPENSSL_sk_pop_free((struct stack_st_OPENSSL *)(sk), \
                        (void (*)(void *))(freefunc))
#endif
