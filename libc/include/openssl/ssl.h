// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented OpenSSL TLS
// API surface the Nox host seam uses. Not an OpenSSL header.
#ifndef _NIX_OPENSSL_SSL_H
#define _NIX_OPENSSL_SSL_H
#include <stddef.h>
#include <stdint.h>
typedef struct ssl_st SSL;
typedef struct ssl_ctx_st SSL_CTX;
typedef struct ssl_method_st SSL_METHOD;
typedef struct x509_st X509;
typedef struct x509_name_st X509_NAME;
typedef struct ssl_session_st SSL_SESSION;
typedef struct evp_pkey_st EVP_PKEY;
#define STACK_OF(type) struct stack_st_##type
struct stack_st_X509;
struct stack_st_X509_NAME;
struct stack_st_X509_EXTENSION;
struct stack_st_GENERAL_NAME;
#define SSL_FILETYPE_PEM 1
#define SSL_FILETYPE_ASN1 2
#define SSL_VERIFY_NONE 0
#define SSL_VERIFY_PEER 1
#define SSL_VERIFY_FAIL_IF_NO_PEER_CERT 2
#define SSL_VERIFY_CLIENT_ONCE 4
#define SSL_ERROR_NONE 0
#define SSL_ERROR_SSL 1
#define SSL_ERROR_WANT_READ 2
#define SSL_ERROR_WANT_WRITE 3
#define SSL_ERROR_WANT_X509_LOOKUP 4
#define SSL_ERROR_SYSCALL 5
#define SSL_ERROR_ZERO_RETURN 6
#define SSL_ERROR_WANT_CONNECT 7
#define SSL_ERROR_WANT_ACCEPT 8
#define TLS1_VERSION 0x0301
#define TLS1_1_VERSION 0x0302
#define TLS1_2_VERSION 0x0303
#define TLS1_3_VERSION 0x0304
#define SSL_OP_BIT(n) ((uint64_t)1 << (uint64_t)(n))
#define SSL_OP_NO_TICKET SSL_OP_BIT(14)
#define SSL_OP_CIPHER_SERVER_PREFERENCE SSL_OP_BIT(22)
#define SSL_SESS_CACHE_OFF 0x0000
#define SSL_SESS_CACHE_CLIENT 0x0001
#define SSL_SESS_CACHE_SERVER 0x0002
#define SSL_SESS_CACHE_BOTH (SSL_SESS_CACHE_CLIENT|SSL_SESS_CACHE_SERVER)
#define SSL_AD_INTERNAL_ERROR 80
#define SSL_AD_UNRECOGNIZED_NAME 112
#define TLSEXT_NAMETYPE_host_name 0
#define SSL_TLSEXT_ERR_OK 0
#define SSL_TLSEXT_ERR_ALERT_WARNING 1
#define SSL_TLSEXT_ERR_ALERT_FATAL 2
#define SSL_TLSEXT_ERR_NOACK 3
const SSL_METHOD *TLS_client_method(void);
const SSL_METHOD *TLS_server_method(void);
const SSL_METHOD *TLS_method(void);
SSL_CTX *SSL_CTX_new(const SSL_METHOD *);
void SSL_CTX_free(SSL_CTX *);
int SSL_CTX_set_min_proto_version(SSL_CTX *, int);
int SSL_CTX_set_max_proto_version(SSL_CTX *, int);
void SSL_CTX_set_verify(SSL_CTX *, int, int (*)(int, void *));
int SSL_CTX_load_verify_locations(SSL_CTX *, const char *, const char *);
int SSL_CTX_set_default_verify_paths(SSL_CTX *);
int SSL_CTX_use_certificate_chain_file(SSL_CTX *, const char *);
int SSL_CTX_use_PrivateKey_file(SSL_CTX *, const char *, int);
int SSL_CTX_check_private_key(const SSL_CTX *);
SSL *SSL_new(SSL_CTX *);
void SSL_free(SSL *);
int SSL_set_fd(SSL *, int);
int SSL_connect(SSL *);
int SSL_accept(SSL *);
int SSL_read(SSL *, void *, int);
int SSL_write(SSL *, const void *, int);
int SSL_shutdown(SSL *);
int SSL_get_error(const SSL *, int);
const char *SSL_get_version(const SSL *);
const char *SSL_get_cipher_name(const SSL *);
long SSL_get_verify_result(const SSL *);
X509 *SSL_get_peer_certificate(const SSL *);
int SSL_set_tlsext_host_name(SSL *, const char *);
int SSL_set1_host(SSL *, const char *);
void SSL_set_hostflags(SSL *, unsigned int);
int SSL_pending(const SSL *);
int SSL_CTX_set_alpn_protos(SSL_CTX *, const unsigned char *,
                            unsigned int);
void SSL_CTX_set_alpn_select_cb(
    SSL_CTX *,
    int (*)(SSL *, const unsigned char **, unsigned char *,
            const unsigned char *, unsigned int, void *),
    void *);
void SSL_get0_alpn_selected(const SSL *,
                            const unsigned char **,
                            unsigned int *);
uint64_t SSL_CTX_set_options(SSL_CTX *, uint64_t);
uint64_t SSL_CTX_clear_options(SSL_CTX *, uint64_t);
int SSL_CTX_set_cipher_list(SSL_CTX *, const char *);
int SSL_CTX_set_ciphersuites(SSL_CTX *, const char *);
#define SSL_CTRL_SET_GROUPS_LIST 92
#define SSL_CTRL_EXTRA_CHAIN_CERT 14
#define SSL_CTRL_CHAIN 88
#define SSL_CTRL_GET_NEGOTIATED_GROUP 134
#define SSL_CTX_set1_groups_list(ctx, s) \
    SSL_CTX_ctrl((ctx), SSL_CTRL_SET_GROUPS_LIST, 0, (char *)(s))
void SSL_CTX_set_client_CA_list(SSL_CTX *, STACK_OF(X509_NAME) *);
STACK_OF(X509_NAME) *SSL_load_client_CA_file(const char *);
int SSL_CTX_set_num_tickets(SSL_CTX *, size_t);
long SSL_CTX_ctrl(SSL_CTX *, int, long, void *);
long SSL_ctrl(SSL *, int, long, void *);
long SSL_CTX_callback_ctrl(SSL_CTX *, int, void (*)(void));
#define SSL_CTRL_MODE 33
#define SSL_CTRL_SET_SESS_CACHE_MODE 44
#define SSL_CTRL_SET_TLSEXT_SERVERNAME_CB 53
#define SSL_CTRL_SET_TLSEXT_SERVERNAME_ARG 54
#define SSL_CTRL_SET_TLSEXT_TICKET_KEYS 59
#define SSL_CTRL_CLEAR_EXTRA_CHAIN_CERTS 83
#define SSL_CTRL_CHAIN_CERT 89
#define SSL_CTX_set_session_cache_mode(ctx, m) \
    SSL_CTX_ctrl((ctx), SSL_CTRL_SET_SESS_CACHE_MODE, (m), NULL)
long SSL_CTX_set_timeout(SSL_CTX *, long);
int SSL_CTX_set_session_id_context(SSL_CTX *, const unsigned char *,
                                   unsigned int);
#define SSL_CTX_set_tlsext_ticket_keys(ctx, keys, keylen) \
    SSL_CTX_ctrl((ctx), SSL_CTRL_SET_TLSEXT_TICKET_KEYS, (keylen), (keys))
int SSL_CTX_use_certificate(SSL_CTX *, X509 *);
#define SSL_CTX_add_extra_chain_cert(ctx, x509) \
    SSL_CTX_ctrl((ctx), SSL_CTRL_EXTRA_CHAIN_CERT, 0, (char *)(x509))
#define SSL_CTX_clear_extra_chain_certs(ctx) \
    SSL_CTX_ctrl((ctx), SSL_CTRL_CLEAR_EXTRA_CHAIN_CERTS, 0, NULL)
int SSL_CTX_use_PrivateKey(SSL_CTX *, EVP_PKEY *);
#define SSL_CTX_set_tlsext_servername_callback(ctx, cb) \
    SSL_CTX_callback_ctrl((ctx), SSL_CTRL_SET_TLSEXT_SERVERNAME_CB, \
                          (void (*)(void))(cb))
#define SSL_CTX_set_tlsext_servername_arg(ctx, arg) \
    SSL_CTX_ctrl((ctx), SSL_CTRL_SET_TLSEXT_SERVERNAME_ARG, 0, (arg))
int SSL_use_certificate(SSL *, X509 *);
int SSL_use_PrivateKey(SSL *, EVP_PKEY *);
int SSL_check_private_key(const SSL *);
#define SSL_set0_chain(s, sk) \
    SSL_ctrl((s), SSL_CTRL_CHAIN, 0, (char *)(sk))
#define SSL_clear_chain_certs(s) SSL_set0_chain((s), NULL)
#define SSL_add1_chain_cert(s, x509) \
    SSL_ctrl((s), SSL_CTRL_CHAIN_CERT, 1, (char *)(x509))
const char *SSL_get_servername(const SSL *, int);
#define SSL_get_negotiated_group(s) \
    SSL_ctrl((SSL *)(s), SSL_CTRL_GET_NEGOTIATED_GROUP, 0, NULL)
int SSL_session_reused(const SSL *);
SSL_SESSION *SSL_get1_session(SSL *);
int SSL_set_session(SSL *, SSL_SESSION *);
void SSL_SESSION_free(SSL_SESSION *);
int i2d_SSL_SESSION(SSL_SESSION *, unsigned char **);
SSL_SESSION *d2i_SSL_SESSION(SSL_SESSION **, const unsigned char **,
                             long);
#endif
