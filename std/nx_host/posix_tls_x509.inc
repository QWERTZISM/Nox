// SPDX-License-Identifier: MIT
/* X.509 inspection/generation + EC account keys (0.95),
   split from posix_reactor_ssl.inc for the 1,200-line
   structure cap; included after it in nx_host.c. */
#ifndef __APPLE__
/* ---- X.509 inspection / generation / EC keys (0.95) ---- */
static long long ssl_asn1_time_epoch(const ASN1_TIME *value) {
    struct tm tmv;
    memset(&tmv, 0, sizeof(tmv));
    if (!value || ASN1_TIME_to_tm(value, &tmv) != 1) return -1;
    /* Days-from-civil (Howard Hinnant), UTC: no timegm
       dependency (absent from the bundled libc headers). */
    long long y = (long long)tmv.tm_year + 1900;
    long long m = (long long)tmv.tm_mon + 1;
    long long d = (long long)tmv.tm_mday;
    y -= m <= 2;
    long long era = (y >= 0 ? y : y - 399) / 400;
    long long yoe = y - era * 400;
    long long doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    long long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    long long days = era * 146097 + doe - 719468;
    return days * 86400 + (long long)tmv.tm_hour * 3600 +
           (long long)tmv.tm_min * 60 + (long long)tmv.tm_sec;
}
static int ssl_inspect_x509(X509 *cert) {
    out_len = 0;
    char name[512], num[96];
    X509_NAME_oneline(X509_get_subject_name(cert), name, sizeof(name));
    if (ssl_info_line("subject", name)) return -ENOMEM;
    X509_NAME_oneline(X509_get_issuer_name(cert), name, sizeof(name));
    if (ssl_info_line("issuer", name)) return -ENOMEM;
    BIGNUM *serial = ASN1_INTEGER_to_BN(X509_get_serialNumber(cert), NULL);
    char *serial_hex = serial ? BN_bn2hex(serial) : NULL;
    if (ssl_info_line("serial", serial_hex ? serial_hex : "")) {
        if (serial_hex) OPENSSL_free(serial_hex);
        if (serial) BN_free(serial);
        return -ENOMEM;
    }
    if (serial_hex) OPENSSL_free(serial_hex);
    if (serial) BN_free(serial);
    if (buf_append(&out_buf, &out_len, &out_cap, "sans=", 5))
        return -ENOMEM;
    ssl_append_sans(cert);
    if (buf_append(&out_buf, &out_len, &out_cap, "\n", 1)) return -ENOMEM;
    snprintf(num, sizeof(num), "%lld",
             ssl_asn1_time_epoch(X509_get_notBefore(cert)));
    if (ssl_info_line("not_before", num)) return -ENOMEM;
    snprintf(num, sizeof(num), "%lld",
             ssl_asn1_time_epoch(X509_get_notAfter(cert)));
    if (ssl_info_line("not_after", num)) return -ENOMEM;
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned int digest_len = 0;
    X509_digest(cert, EVP_sha256(), digest, &digest_len);
    char hex[EVP_MAX_MD_SIZE * 2 + 1];
    for (unsigned int i = 0; i < digest_len; i++)
        snprintf(hex + i * 2, 3, "%02x", digest[i]);
    hex[digest_len * 2] = 0;
    if (ssl_info_line("fingerprint_sha256", hex)) return -ENOMEM;
    snprintf(num, sizeof(num), "%d", X509_check_ca(cert) ? 1 : 0);
    if (ssl_info_line("is_ca", num)) return -ENOMEM;
    const char *sig = OBJ_nid2ln(X509_get_signature_nid(cert));
    if (ssl_info_line("sig_alg", sig ? sig : "")) return -ENOMEM;
    EVP_PKEY *pub = X509_get_pubkey(cert);
    const char *key_alg = pub ? OBJ_nid2sn(EVP_PKEY_base_id(pub)) : "";
    if (ssl_info_line("key_alg", key_alg ? key_alg : "")) {
        if (pub) EVP_PKEY_free(pub);
        return -ENOMEM;
    }
    if (pub) EVP_PKEY_free(pub);
    return (int)out_len;
}
int nx2_x509_inspect_file(const char *path) {
    BIO *bio = BIO_new_file(path, "r");
    if (!bio) { capture_ssl_error(); return -EIO; }
    X509 *cert = PEM_read_bio_X509(bio, NULL, NULL, NULL);
    BIO_free(bio);
    if (!cert) { capture_ssl_error(); return -EIO; }
    int rc = ssl_inspect_x509(cert);
    X509_free(cert);
    return rc;
}
int nx2_x509_inspect_staged(void) {
    if (!stage_len) return -EINVAL;
    BIO *bio = BIO_new_mem_buf(stage_buf, (int)stage_len);
    if (!bio) return -ENOMEM;
    X509 *cert = PEM_read_bio_X509(bio, NULL, NULL, NULL);
    BIO_free(bio);
    if (!cert) { capture_ssl_error(); return -EIO; }
    int rc = ssl_inspect_x509(cert);
    X509_free(cert);
    return rc;
}
int nx2_x509_verify_pair(const char *certfile, const char *keyfile) {
    BIO *bio = BIO_new_file(certfile, "r");
    if (!bio) { capture_ssl_error(); return -EIO; }
    X509 *cert = PEM_read_bio_X509(bio, NULL, NULL, NULL);
    BIO_free(bio);
    FILE *kf = fopen(keyfile, "r");
    EVP_PKEY *key = kf ? PEM_read_PrivateKey(kf, NULL, NULL, NULL) : NULL;
    if (kf) fclose(kf);
    int ok = cert && key && X509_check_private_key(cert, key) == 1;
    if (!ok) capture_ssl_error();
    if (cert) X509_free(cert);
    if (key) EVP_PKEY_free(key);
    return ok ? 0 : -EIO;
}
static EVP_PKEY *ssl_load_or_create_ec(const char *path) {
    FILE *existing = fopen(path, "r");
    if (existing) {
        EVP_PKEY *key = PEM_read_PrivateKey(existing, NULL, NULL, NULL);
        fclose(existing);
        if (key) return key;
        ERR_clear_error();
        return NULL; /* present but unreadable: never overwrite */
    }
    EVP_PKEY *key = EVP_PKEY_Q_keygen(NULL, NULL, "EC", "P-256");
    if (!key) return NULL;
    FILE *out = fopen(path, "w");
    if (!out || PEM_write_PrivateKey(out, key, NULL, NULL, 0, NULL,
                                     NULL) != 1) {
        if (out) fclose(out);
        EVP_PKEY_free(key);
        return NULL;
    }
    fclose(out);
    return key;
}
static GENERAL_NAMES *ssl_sans_from_csv(const char *csv) {
    GENERAL_NAMES *names = sk_GENERAL_NAME_new_null();
    if (!names) return NULL;
    if (!csv || !*csv) return names;
    char copy[1024];
    snprintf(copy, sizeof(copy), "%s", csv);
    char *save = NULL;
    for (char *tok = strtok_r(copy, ",", &save); tok;
         tok = strtok_r(NULL, ",", &save)) {
        while (*tok == ' ') tok++;
        if (!*tok) continue;
        GENERAL_NAME *gn = GENERAL_NAME_new();
        unsigned char addr[16];
        if (inet_pton(AF_INET, tok, addr) == 1) {
            ASN1_OCTET_STRING *ip = ASN1_OCTET_STRING_new();
            ASN1_OCTET_STRING_set(ip, addr, 4);
            GENERAL_NAME_set0_value(gn, GEN_IPADD, ip);
        } else if (inet_pton(AF_INET6, tok, addr) == 1) {
            ASN1_OCTET_STRING *ip = ASN1_OCTET_STRING_new();
            ASN1_OCTET_STRING_set(ip, addr, 16);
            GENERAL_NAME_set0_value(gn, GEN_IPADD, ip);
        } else {
            ASN1_IA5STRING *dns = ASN1_IA5STRING_new();
            ASN1_STRING_set(dns, tok, -1);
            GENERAL_NAME_set0_value(gn, GEN_DNS, dns);
        }
        sk_GENERAL_NAME_push(names, gn);
    }
    return names;
}
static int ssl_hex_value(int c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
int nx2_x509_selfsigned(const char *cert_out, const char *key_out,
                        const char *cn, const char *sans_csv,
                        long long days, const char *acme_hex) {
    if (!cert_out || !key_out || days < 1 || days > 3650)
        return -EINVAL;
    EVP_PKEY *key = ssl_load_or_create_ec(key_out);
    if (!key) { capture_ssl_error(); return -EIO; }
    X509 *cert = X509_new();
    int ok = cert != NULL;
    if (ok) {
        unsigned char serial_bytes[8];
        RAND_bytes(serial_bytes, sizeof(serial_bytes));
        serial_bytes[0] &= 0x7f;
        BIGNUM *serial = BN_bin2bn(serial_bytes, sizeof(serial_bytes), NULL);
        ok = serial && BN_to_ASN1_INTEGER(
                           serial, X509_get_serialNumber(cert)) != NULL;
        if (serial) BN_free(serial);
    }
    if (ok) ok = X509_set_version(cert, 2) == 1;
    if (ok) ok = X509_gmtime_adj((ASN1_TIME *)X509_get_notBefore(cert), -60) != NULL;
    if (ok) ok = X509_gmtime_adj((ASN1_TIME *)X509_get_notAfter(cert),
                                 (long)days * 86400L) != NULL;
    if (ok) ok = X509_set_pubkey(cert, key) == 1;
    if (ok) {
        X509_NAME *subject = X509_get_subject_name(cert);
        ok = X509_NAME_add_entry_by_txt(
                 subject, "CN", MBSTRING_ASC,
                 (const unsigned char *)(cn && *cn ? cn : "localhost"),
                 -1, -1, 0) == 1 &&
             X509_set_issuer_name(cert, subject) == 1;
    }
    if (ok) {
        GENERAL_NAMES *sans = ssl_sans_from_csv(sans_csv);
        if (sans && sk_GENERAL_NAME_num(sans) > 0)
            ok = X509_add1_ext_i2d(cert, NID_subject_alt_name, sans,
                                   0, X509V3_ADD_DEFAULT) == 1;
        if (sans) sk_GENERAL_NAME_pop_free(sans, GENERAL_NAME_free);
    }
    if (ok) {
        X509_EXTENSION *ext = X509V3_EXT_conf_nid(
            NULL, NULL, NID_basic_constraints, "critical,CA:FALSE");
        ok = ext && X509_add_ext(cert, ext, -1) == 1;
        if (ext) X509_EXTENSION_free(ext);
    }
    if (ok) {
        X509_EXTENSION *ext = X509V3_EXT_conf_nid(
            NULL, NULL, NID_key_usage, "critical,digitalSignature");
        ok = ext && X509_add_ext(cert, ext, -1) == 1;
        if (ext) X509_EXTENSION_free(ext);
    }
    if (ok) {
        X509_EXTENSION *ext = X509V3_EXT_conf_nid(
            NULL, NULL, NID_ext_key_usage, "serverAuth");
        ok = ext && X509_add_ext(cert, ext, -1) == 1;
        if (ext) X509_EXTENSION_free(ext);
    }
    if (ok && acme_hex && *acme_hex) {
        /* RFC 8737 tls-alpn-01: critical acmeIdentifier
           (1.3.6.1.5.5.7.1.31) whose value is an OCTET STRING
           wrapping the SHA-256 of the key authorization. */
        if (strlen(acme_hex) != 64) ok = 0;
        unsigned char digest[32];
        for (int i = 0; ok && i < 32; i++) {
            int hi = ssl_hex_value((unsigned char)acme_hex[i * 2]);
            int lo = ssl_hex_value((unsigned char)acme_hex[i * 2 + 1]);
            if (hi < 0 || lo < 0) ok = 0;
            else digest[i] = (unsigned char)(hi * 16 + lo);
        }
        if (ok) {
            unsigned char wrapped[34];
            wrapped[0] = 0x04;
            wrapped[1] = 0x20;
            memcpy(wrapped + 2, digest, 32);
            ASN1_OCTET_STRING *value = ASN1_OCTET_STRING_new();
            ASN1_OCTET_STRING_set(value, wrapped, sizeof(wrapped));
            ASN1_OBJECT *oid = OBJ_txt2obj("1.3.6.1.5.5.7.1.31", 1);
            X509_EXTENSION *ext =
                X509_EXTENSION_create_by_OBJ(NULL, oid, 1, value);
            ok = ext && X509_add_ext(cert, ext, -1) == 1;
            if (ext) X509_EXTENSION_free(ext);
            if (oid) ASN1_OBJECT_free(oid);
            ASN1_OCTET_STRING_free(value);
        }
    }
    if (ok) ok = X509_sign(cert, key, EVP_sha256()) > 0;
    if (ok) {
        FILE *out = fopen(cert_out, "w");
        ok = out && PEM_write_X509(out, cert) == 1;
        if (out) fclose(out);
    }
    if (!ok) capture_ssl_error();
    if (cert) X509_free(cert);
    EVP_PKEY_free(key);
    return ok ? 0 : -EIO;
}
int nx2_x509_csr(const char *key_out, const char *cn,
                 const char *sans_csv) {
    if (!key_out) return -EINVAL;
    EVP_PKEY *key = ssl_load_or_create_ec(key_out);
    if (!key) { capture_ssl_error(); return -EIO; }
    X509_REQ *req = X509_REQ_new();
    int ok = req != NULL;
    if (ok) ok = X509_REQ_set_version(req, 0) == 1;
    if (ok) {
        X509_NAME *subject = X509_REQ_get_subject_name(req);
        ok = X509_NAME_add_entry_by_txt(
                 subject, "CN", MBSTRING_ASC,
                 (const unsigned char *)(cn && *cn ? cn : "localhost"),
                 -1, -1, 0) == 1;
    }
    if (ok) ok = X509_REQ_set_pubkey(req, key) == 1;
    if (ok) {
        GENERAL_NAMES *sans = ssl_sans_from_csv(sans_csv);
        if (sans && sk_GENERAL_NAME_num(sans) > 0) {
            X509_EXTENSION *ext = X509V3_EXT_i2d(
                NID_subject_alt_name, 0, sans);
            STACK_OF(X509_EXTENSION) *exts = sk_X509_EXTENSION_new_null();
            if (ext) sk_X509_EXTENSION_push(exts, ext);
            ok = ext && X509_REQ_add_extensions(req, exts) == 1;
            sk_X509_EXTENSION_pop_free(exts, X509_EXTENSION_free);
        }
        if (sans) sk_GENERAL_NAME_pop_free(sans, GENERAL_NAME_free);
    }
    if (ok) ok = X509_REQ_sign(req, key, EVP_sha256()) > 0;
    int len = ok ? i2d_X509_REQ(req, NULL) : -1;
    if (len > 0) {
        if (buf_reserve(&out_buf, &out_cap, (size_t)len)) len = -1;
        else {
            unsigned char *p = out_buf;
            len = i2d_X509_REQ(req, &p);
            out_len = len > 0 ? (size_t)len : 0;
        }
    }
    if (len <= 0) capture_ssl_error();
    if (req) X509_REQ_free(req);
    EVP_PKEY_free(key);
    return len > 0 ? len : -EIO;
}
int nx2_ec_account_key(const char *key_path) {
    if (!key_path) return -EINVAL;
    EVP_PKEY *key = ssl_load_or_create_ec(key_path);
    if (!key) { capture_ssl_error(); return -EIO; }
    BIGNUM *x = NULL, *y = NULL;
    int ok = EVP_PKEY_get_bn_param(key, OSSL_PKEY_PARAM_EC_PUB_X, &x) == 1 &&
             EVP_PKEY_get_bn_param(key, OSSL_PKEY_PARAM_EC_PUB_Y, &y) == 1;
    char *x_hex = ok ? BN_bn2hex(x) : NULL;
    char *y_hex = ok ? BN_bn2hex(y) : NULL;
    out_len = 0;
    if (x_hex && y_hex) {
        /* Left-pad to 64 hex chars (32-byte coordinates). */
        char padded[65];
        const char *parts[2] = {x_hex, y_hex};
        const char *labels[2] = {"x", "y"};
        for (int i = 0; i < 2; i++) {
            size_t n = strlen(parts[i]);
            memset(padded, '0', 64);
            if (n > 64) n = 64;
            memcpy(padded + 64 - n, parts[i], n);
            padded[64] = 0;
            for (int j = 0; j < 64; j++)
                if (padded[j] >= 'A' && padded[j] <= 'F')
                    padded[j] += 32;
            ssl_info_line(labels[i], padded);
        }
    } else ok = 0;
    if (x_hex) OPENSSL_free(x_hex);
    if (y_hex) OPENSSL_free(y_hex);
    if (x) BN_free(x);
    if (y) BN_free(y);
    EVP_PKEY_free(key);
    if (!ok) { capture_ssl_error(); return -EIO; }
    return (int)out_len;
}
int nx2_ec_sign_staged(const char *key_path) {
    if (!key_path) return -EINVAL;
    FILE *kf = fopen(key_path, "r");
    EVP_PKEY *key = kf ? PEM_read_PrivateKey(kf, NULL, NULL, NULL) : NULL;
    if (kf) fclose(kf);
    if (!key) { capture_ssl_error(); return -EIO; }
    EVP_MD_CTX *md = EVP_MD_CTX_new();
    size_t sig_len = 0;
    int ok = md && EVP_DigestSignInit(md, NULL, EVP_sha256(), NULL,
                                      key) == 1 &&
             EVP_DigestSignUpdate(md, stage_buf, stage_len) == 1 &&
             EVP_DigestSignFinal(md, NULL, &sig_len) == 1;
    unsigned char *der = ok ? malloc(sig_len) : NULL;
    ok = ok && der && EVP_DigestSignFinal(md, der, &sig_len) == 1;
    int written = -1;
    if (ok) {
        const unsigned char *p = der;
        ECDSA_SIG *sig = d2i_ECDSA_SIG(NULL, &p, (long)sig_len);
        if (sig) {
            const BIGNUM *r = NULL, *s = NULL;
            ECDSA_SIG_get0(sig, &r, &s);
            if (buf_reserve(&out_buf, &out_cap, 64) == 0 &&
                BN_bn2binpad(r, out_buf, 32) == 32 &&
                BN_bn2binpad(s, out_buf + 32, 32) == 32) {
                out_len = 64;
                written = 64;
            }
            ECDSA_SIG_free(sig);
        }
    }
    if (der) free(der);
    if (md) EVP_MD_CTX_free(md);
    EVP_PKEY_free(key);
    if (written < 0) capture_ssl_error();
    return written < 0 ? -EIO : written;
}

int nx2_ssl_wrap_session(int ctx_id, int fd, const char *hostname) {
    /* Client wrap resuming the staged DER session (empty stage
       = fresh handshake). Server side ignores the stage. */
    SSL_CTX *ctx = ssl_ctx_at(ctx_id);
    if (!ctx) return -EBADF;
    ignore_sigpipe();
    SSL *ssl = SSL_new(ctx);
    if (!ssl) { capture_ssl_error(); return -EIO; }
    SSL_set_fd(ssl, fd);
    int server = ssl_ctx_server[ctx_id];
    int verify = ssl_ctx_verify[ctx_id];
    if (!server && hostname && *hostname) {
        SSL_set_tlsext_host_name(ssl, hostname);
        if (verify != 0) {
            SSL_set1_host(ssl, hostname);
            SSL_set_hostflags(ssl, X509_CHECK_FLAG_NO_PARTIAL_WILDCARDS);
        }
    }
    if (!server && stage_len > 0) {
        const unsigned char *p = stage_buf;
        SSL_SESSION *session = d2i_SSL_SESSION(NULL, &p, (long)stage_len);
        if (session) {
            SSL_set_session(ssl, session);
            SSL_SESSION_free(session);
        } else {
            ERR_clear_error(); /* stale/corrupt cache entry: fresh */
        }
    }
    ERR_clear_error();
    int rc = server ? SSL_accept(ssl) : SSL_connect(ssl);
    ssl_last_verify_code = (long long)SSL_get_verify_result(ssl);
    if (rc != 1) {
        capture_ssl_error();
        SSL_free(ssl);
        return -EIO;
    }
    if (!server && verify != 0 && ssl_last_verify_code != X509_V_OK) {
        snprintf(ssl_error_text, sizeof(ssl_error_text),
                 "certificate verify failed: %s",
                 X509_verify_cert_error_string((long)ssl_last_verify_code));
        SSL_free(ssl);
        return -EIO;
    }
    pthread_mutex_lock(&ssl_table_lock);
    int id = -1;
    for (int i = 0; i < SSL_MAX; i++)
        if (!ssls[i]) { id = i; break; }
    if (id >= 0) ssls[id] = ssl;
    pthread_mutex_unlock(&ssl_table_lock);
    if (id < 0) { SSL_free(ssl); return -ENOSPC; }
    return id;
}
#else /* __APPLE__: no OpenSSL in the SDK; labelled unavailable */
int nx2_ssl_ctx_new(int server, int verify) { (void)server; (void)verify; return -38; }
int nx2_ssl_ctx_free(int id) { (void)id; return -38; }
int nx2_ssl_ctx_load_verify(int id, const char *a, const char *b) { (void)id; (void)a; (void)b; return -38; }
int nx2_ssl_ctx_load_cert(int id, const char *a, const char *b) { (void)id; (void)a; (void)b; return -38; }
int nx2_ssl_ctx_set_min_version(int id, int v) { (void)id; (void)v; return -38; }
int nx2_ssl_wrap(int c, int fd, const char *h) { (void)c; (void)fd; (void)h; return -38; }
int nx2_ssl_read(int id, int max) { (void)id; (void)max; return -38; }
int nx2_ssl_write_staged(int id) { (void)id; return -38; }
int nx2_ssl_shutdown(int id) { (void)id; return -38; }
int nx2_ssl_free(int id) { (void)id; return -38; }
long long nx2_ssl_verify_result(int id) { (void)id; return -38; }
int nx2_ssl_version(int id) { (void)id; return -38; }
int nx2_ssl_cipher(int id) { (void)id; return -38; }
int nx2_ssl_peer_subject(int id) { (void)id; return -38; }
int nx2_ssl_ctx_set_alpn(int id, const char *p) { (void)id; (void)p; return -38; }
int nx2_ssl_alpn(int id) { (void)id; return -38; }
int nx2_ssl_ctx_set_max_version(int ctx, int v) { (void)ctx; (void)v; return -38; }
int nx2_ssl_ctx_set_ciphers(int ctx, const char *a) { (void)ctx; (void)a; return -38; }
int nx2_ssl_ctx_set_ciphersuites(int ctx, const char *a) { (void)ctx; (void)a; return -38; }
int nx2_ssl_ctx_set_groups(int ctx, const char *a) { (void)ctx; (void)a; return -38; }
int nx2_ssl_ctx_set_verify(int ctx, int v) { (void)ctx; (void)v; return -38; }
int nx2_ssl_ctx_set_client_ca(int ctx, const char *a) { (void)ctx; (void)a; return -38; }
int nx2_ssl_ctx_set_tickets(int ctx, int on) { (void)ctx; (void)on; return -38; }
int nx2_ssl_ctx_set_session_cache(int ctx, int mode, long long t) { (void)ctx; (void)mode; (void)t; return -38; }
int nx2_ssl_ctx_rotate_ticket_keys(int ctx) { (void)ctx; return -38; }
int nx2_ssl_ctx_add_sni(int ctx, const char *a, const char *b, const char *c) { (void)ctx; (void)a; (void)b; (void)c; return -38; }
int nx2_ssl_ctx_clear_sni(int ctx) { (void)ctx; return -38; }
int nx2_ssl_ctx_set_sni_strict(int ctx, int on) { (void)ctx; (void)on; return -38; }
int nx2_ssl_ctx_load_cert_mem_staged(int ctx) { (void)ctx; return -38; }
int nx2_ssl_ctx_load_key_file(int ctx, const char *a) { (void)ctx; (void)a; return -38; }
int nx2_ssl_ctx_load_key_mem_staged(int ctx) { (void)ctx; return -38; }
int nx2_ssl_wrap_session(int ctx, int fd, const char *h) { (void)ctx; (void)fd; (void)h; return -38; }
int nx2_ssl_session_export(int id) { (void)id; return -38; }
int nx2_ssl_session_reused(int id) { (void)id; return -38; }
int nx2_ssl_info(int id) { (void)id; return -38; }
int nx2_ssl_sni(int id) { (void)id; return -38; }
int nx2_x509_inspect_file(const char *a) { (void)a; return -38; }
int nx2_x509_inspect_staged(void) {  return -38; }
int nx2_x509_verify_pair(const char *a, const char *b) { (void)a; (void)b; return -38; }
int nx2_x509_selfsigned(const char *a, const char *b, const char *c, const char *d, long long days, const char *e) { (void)a; (void)b; (void)c; (void)d; (void)days; (void)e; return -38; }
int nx2_x509_csr(const char *a, const char *b, const char *c) { (void)a; (void)b; (void)c; return -38; }
int nx2_ec_account_key(const char *a) { (void)a; return -38; }
int nx2_ec_sign_staged(const char *a) { (void)a; return -38; }
int nx2_ssl_last_error(void) { return set_out_text("OpenSSL unavailable on macOS"); }
long long nx2_ssl_last_verify(void) { return -1; }
#endif


/* ---- pprof-equivalent runtime stats (0.91, std/web) ----
   Go net/http/pprof shape, Nox-honest content: heap/process
   stats from getrusage + (Linux) /proc/self + mallinfo2, an
   OS-thread dump from /proc/self/task, and a SIGPROF CPU
   sampler (ITIMER_PROF, PC histogram, dladdr symbolisation
   at dump time). Fiber dump lives in posix_fs_async.inc
   (nx2_pprof_fibers) beside the task table. Non-Linux POSIX
   gets getrusage basics and labelled -ENOSYS for the rest;
   nothing is fabricated. */
#if defined(__linux__)
#include <dirent.h>
#include <dlfcn.h>
#include <malloc.h>
#include <ucontext.h>
#endif
static int pprof_append(const char *text) {
    return buf_append(&out_buf, &out_len, &out_cap, text,
                      strlen(text)) ? -ENOMEM : 0;
}
#if defined(__linux__)
static long long pprof_status_kb(const char *key) {
    FILE *f = fopen("/proc/self/status", "r");
    if (!f) return -1;
    char line[256];
    long long value = -1;
    size_t key_len = strlen(key);
    while (fgets(line, sizeof(line), f)) {
        if (strncmp(line, key, key_len) == 0 &&
            line[key_len] == ':') {
            value = strtoll(line + key_len + 1, NULL, 10);
            break;
        }
    }
    fclose(f);
    return value;
}
static long long pprof_count_dir(const char *path) {
    DIR *dir = opendir(path);
    if (!dir) return -1;
    long long count = 0;
    struct dirent *entry;
    while ((entry = readdir(dir)) != NULL)
        if (entry->d_name[0] != '.') count++;
    closedir(dir);
    return count;
}
#endif
int nx2_pprof_stats(void) {
    struct rusage ru;
    memset(&ru, 0, sizeof(ru));
    getrusage(RUSAGE_SELF, &ru);
    long long rss_bytes = -1, threads = -1, open_fds = -1;
    long long arena = -1, inuse = -1, heap_free = -1;
#if defined(__linux__)
    long long rss_kb = pprof_status_kb("VmRSS");
    if (rss_kb >= 0) rss_bytes = rss_kb * 1024;
    threads = pprof_status_kb("Threads");
    open_fds = pprof_count_dir("/proc/self/fd");
    struct mallinfo2 mi = mallinfo2();
    arena = (long long)mi.arena;
    inuse = (long long)mi.uordblks;
    heap_free = (long long)mi.fordblks;
#endif
    char text[1024];
    snprintf(text, sizeof(text),
             "pid=%lld\nrss_bytes=%lld\nmaxrss_kb=%lld\n"
             "heap_arena_bytes=%lld\nheap_inuse_bytes=%lld\n"
             "heap_free_bytes=%lld\nthreads=%lld\nopen_fds=%lld\n"
             "cpu_user_ms=%lld\ncpu_sys_ms=%lld\n"
             "minor_faults=%lld\nmajor_faults=%lld\n"
             "voluntary_ctxt=%lld\ninvoluntary_ctxt=%lld\n",
             (long long)getpid(), rss_bytes,
             (long long)ru.ru_maxrss, arena, inuse, heap_free,
             threads, open_fds,
             (long long)ru.ru_utime.tv_sec * 1000 +
                 ru.ru_utime.tv_usec / 1000,
             (long long)ru.ru_stime.tv_sec * 1000 +
                 ru.ru_stime.tv_usec / 1000,
             (long long)ru.ru_minflt, (long long)ru.ru_majflt,
             (long long)ru.ru_nvcsw, (long long)ru.ru_nivcsw);
    out_len = 0;
    if (pprof_append(text)) return -ENOMEM;
    return (int)out_len;
}
int nx2_pprof_threads(void) {
#if defined(__linux__)
    DIR *dir = opendir("/proc/self/task");
    if (!dir) return -ENOSYS;
    out_len = 0;
    if (pprof_append("tid state comm utime_ticks stime_ticks "
                     "wchan\n")) { closedir(dir); return -ENOMEM; }
    struct dirent *entry;
    while ((entry = readdir(dir)) != NULL) {
        if (entry->d_name[0] == '.') continue;
        char path[512], line[1024];
        snprintf(path, sizeof(path), "/proc/self/task/%s/stat",
                 entry->d_name);
        FILE *f = fopen(path, "r");
        if (!f) continue;
        char *got = fgets(line, sizeof(line), f);
        fclose(f);
        if (!got) continue;
        char *open_paren = strchr(line, '(');
        char *close_paren = strrchr(line, ')');
        if (!open_paren || !close_paren) continue;
        *close_paren = '\0';
        const char *comm = open_paren + 1;
        /* Fields after comm: state is field 3, utime 14,
           stime 15 (proc_pid_stat). Walk tokens. */
        char *rest = close_paren + 1;
        char state = '?';
        long long utime = -1, stime = -1;
        for (int field = 3; field <= 15; field++) {
            while (*rest == ' ') rest++;
            char *end = rest;
            while (*end && *end != ' ' && *end != '\n') end++;
            if (field == 3 && rest < end) state = *rest;
            if (field == 14) utime = strtoll(rest, NULL, 10);
            if (field == 15) stime = strtoll(rest, NULL, 10);
            rest = end;
        }
        char wchan[128] = "-";
        snprintf(path, sizeof(path), "/proc/self/task/%s/wchan",
                 entry->d_name);
        f = fopen(path, "r");
        if (f) {
            if (fgets(wchan, sizeof(wchan), f)) {
                size_t n = strlen(wchan);
                while (n && (wchan[n - 1] == '\n' ||
                             wchan[n - 1] == ' '))
                    wchan[--n] = '\0';
                if (!n) snprintf(wchan, sizeof(wchan), "-");
            }
            fclose(f);
        }
        char out_line[512];
        snprintf(out_line, sizeof(out_line),
                 "%s %c %s %lld %lld %s\n", entry->d_name, state,
                 comm, utime, stime, wchan);
        if (pprof_append(out_line)) { closedir(dir); return -ENOMEM; }
    }
    closedir(dir);
    return (int)out_len;
#else
    return -ENOSYS;
#endif
}
/* CPU sampling moved to profile_kinds.inc (0.110):
   symbolised stacks, folded/proto export. The legacy
   nx2_pprof_profile_* entry points live there. */

/* ---- allocation counters for benchmarks (0.97) ----
   Go testing.B reports allocs/op and B/op from runtime
   counters. Nox has no runtime allocator hook (alloc()
   lowers to calloc, growth to realloc), so on Linux/glibc
   the seam interposes weak malloc/calloc/realloc/free
   wrappers that count calls and requested bytes with
   relaxed atomics and forward to the next definition
   (dlsym RTLD_NEXT): libc normally, ThreadSanitizer's
   allocator under --race. Forwarding to __libc_* instead
   would bypass TSan's allocator and segfault (measured);
   when the seam itself is compiled with
   -fsanitize=thread the wrappers are not defined at all
   (__SANITIZE_THREAD__) and the counters report -1.
   Allocations during dlsym resolution itself are served
   from a static bootstrap arena (free is a no-op for
   arena pointers). dlsym is a weak reference: on a libc
   where it is not linked in, forwarding falls back to
   __libc_*. Allocations made inside libc/OpenSSL through
   internal entry points are not counted; public
   malloc/calloc/realloc calls from the program and
   linked libraries are. Non-glibc POSIX (macOS, musl)
   returns -1: labelled unavailable. */
#if defined(__linux__) && defined(__GLIBC__) \
    && !defined(__SANITIZE_THREAD__)
extern void *__libc_malloc(size_t bytes);
extern void *__libc_calloc(size_t count, size_t size);
extern void *__libc_realloc(void *ptr, size_t bytes);
extern void __libc_free(void *ptr);
__attribute__((weak)) extern void *dlsym(void *handle,
                                          const char *symbol);
typedef void *(*Nx2MallocFn)(size_t);
typedef void *(*Nx2CallocFn)(size_t, size_t);
typedef void *(*Nx2ReallocFn)(void *, size_t);
typedef void (*Nx2FreeFn)(void *);
static Nx2MallocFn nx2_real_malloc;
static Nx2CallocFn nx2_real_calloc;
static Nx2ReallocFn nx2_real_realloc;
static Nx2FreeFn nx2_real_free;
static _Atomic int nx2_alloc_state; /* 0 new, 1 resolving, 2 ready */
static _Atomic long long nx2_alloc_calls;
static _Atomic long long nx2_alloc_requested;
#define NX2_BOOTSTRAP_BYTES 65536
static _Alignas(16) char nx2_bootstrap[NX2_BOOTSTRAP_BYTES];
static _Atomic size_t nx2_bootstrap_used;
static void *nx2_bootstrap_alloc(size_t bytes) {
    size_t total = (bytes + 16 + 15) & ~(size_t)15;
    size_t offset = __atomic_fetch_add(&nx2_bootstrap_used,
                                       total, __ATOMIC_RELAXED);
    if (offset + total > NX2_BOOTSTRAP_BYTES) return NULL;
    char *base = nx2_bootstrap + offset;
    memcpy(base, &bytes, sizeof(bytes));
    memset(base + 16, 0, bytes);
    return base + 16;
}
static int nx2_is_bootstrap(void *ptr) {
    char *p = (char *)ptr;
    return p >= nx2_bootstrap + 16
        && p < nx2_bootstrap + NX2_BOOTSTRAP_BYTES;
}
static void nx2_alloc_resolve(void) {
    int expected = 0;
    if (!__atomic_compare_exchange_n(&nx2_alloc_state,
            &expected, 1, 0, __ATOMIC_RELAXED,
            __ATOMIC_RELAXED))
        return;
    nx2_real_malloc = __libc_malloc;
    nx2_real_calloc = __libc_calloc;
    nx2_real_realloc = __libc_realloc;
    nx2_real_free = __libc_free;
    if (dlsym) {
        void *next = (void *)-1; /* RTLD_NEXT */
        void *sym;
        sym = dlsym(next, "malloc");
        if (sym) memcpy(&nx2_real_malloc, &sym, sizeof(sym));
        sym = dlsym(next, "calloc");
        if (sym) memcpy(&nx2_real_calloc, &sym, sizeof(sym));
        sym = dlsym(next, "realloc");
        if (sym) memcpy(&nx2_real_realloc, &sym, sizeof(sym));
        sym = dlsym(next, "free");
        if (sym) memcpy(&nx2_real_free, &sym, sizeof(sym));
    }
    __atomic_store_n(&nx2_alloc_state, 2, __ATOMIC_RELAXED);
}
static int nx2_alloc_ready(void) {
    if (__atomic_load_n(&nx2_alloc_state, __ATOMIC_RELAXED)
            == 2)
        return 1;
    nx2_alloc_resolve();
    return __atomic_load_n(&nx2_alloc_state, __ATOMIC_RELAXED)
        == 2;
}
static void nx2_alloc_note(size_t bytes) {
    __atomic_add_fetch(&nx2_alloc_calls, 1, __ATOMIC_RELAXED);
    __atomic_add_fetch(&nx2_alloc_requested,
                       (long long)bytes, __ATOMIC_RELAXED);
}
__attribute__((weak)) void *malloc(size_t bytes) {
    if (!nx2_alloc_ready())
        return nx2_bootstrap_alloc(bytes);
    nx2_alloc_note(bytes);
    void *ptr = nx2_real_malloc(bytes);
    nxprof_alloc_note(ptr, bytes);
    return ptr;
}
__attribute__((weak)) void *calloc(size_t count, size_t size) {
    if (!nx2_alloc_ready())
        return nx2_bootstrap_alloc(count * size);
    nx2_alloc_note(count * size);
    void *ptr = nx2_real_calloc(count, size);
    nxprof_alloc_note(ptr, count * size);
    return ptr;
}
__attribute__((weak)) void *realloc(void *ptr, size_t bytes) {
    if (ptr && nx2_is_bootstrap(ptr)) {
        void *fresh = malloc(bytes);
        if (fresh && bytes) {
            size_t old_bytes;
            memcpy(&old_bytes, (char *)ptr - 16,
                   sizeof(old_bytes));
            memcpy(fresh, ptr,
                   old_bytes < bytes ? old_bytes : bytes);
        }
        return fresh;
    }
    if (!nx2_alloc_ready())
        return nx2_bootstrap_alloc(bytes);
    if (bytes) nx2_alloc_note(bytes);
    void *grown = nx2_real_realloc(ptr, bytes);
    nxprof_realloc_note(ptr, grown, bytes);
    return grown;
}
__attribute__((weak)) void free(void *ptr) {
    if (!ptr || nx2_is_bootstrap(ptr)) return;
    if (!nx2_alloc_ready()) return; /* leak rather than crash */
    nxprof_free_note(ptr);
    nx2_real_free(ptr);
}
static int nx2_alloc_probe(void) {
    static _Atomic int probed;
    static _Atomic int live;
    if (__atomic_load_n(&probed, __ATOMIC_RELAXED))
        return __atomic_load_n(&live, __ATOMIC_RELAXED);
    long long before = __atomic_load_n(&nx2_alloc_calls,
                                       __ATOMIC_RELAXED);
    void *p = calloc(1, 16);
    long long after = __atomic_load_n(&nx2_alloc_calls,
                                      __ATOMIC_RELAXED);
    if (p) free(p);
    int ok = after > before ? 1 : 0;
    __atomic_store_n(&live, ok, __ATOMIC_RELAXED);
    __atomic_store_n(&probed, 1, __ATOMIC_RELAXED);
    return ok;
}
long long nx2_alloc_count(void) {
    if (!nx2_alloc_probe()) return -1;
    return __atomic_load_n(&nx2_alloc_calls, __ATOMIC_RELAXED);
}
long long nx2_alloc_bytes(void) {
    if (!nx2_alloc_probe()) return -1;
    return __atomic_load_n(&nx2_alloc_requested,
                           __ATOMIC_RELAXED);
}
#else
long long nx2_alloc_count(void) { return -1; }
long long nx2_alloc_bytes(void) { return -1; }
#endif
