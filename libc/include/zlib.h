// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented zlib API
// surface the Nox host seam uses. Not the zlib header.
#ifndef _NIX_ZLIB_H
#define _NIX_ZLIB_H
#include <stddef.h>
typedef unsigned char Bytef;
typedef unsigned int uInt;
typedef unsigned long uLong;
typedef void *voidpf;
typedef voidpf (*alloc_func)(voidpf, uInt, uInt);
typedef void (*free_func)(voidpf, voidpf);
typedef struct z_stream_s {
    const Bytef *next_in;
    uInt avail_in;
    uLong total_in;
    Bytef *next_out;
    uInt avail_out;
    uLong total_out;
    char *msg;
    void *state;
    alloc_func zalloc;
    free_func zfree;
    voidpf opaque;
    int data_type;
    uLong adler;
    uLong reserved;
} z_stream;
#define Z_NO_FLUSH 0
#define Z_PARTIAL_FLUSH 1
#define Z_SYNC_FLUSH 2
#define Z_FULL_FLUSH 3
#define Z_FINISH 4
#define Z_OK 0
#define Z_STREAM_END 1
#define Z_NEED_DICT 2
#define Z_ERRNO (-1)
#define Z_STREAM_ERROR (-2)
#define Z_DATA_ERROR (-3)
#define Z_MEM_ERROR (-4)
#define Z_BUF_ERROR (-5)
#define Z_VERSION_ERROR (-6)
#define Z_NO_COMPRESSION 0
#define Z_BEST_SPEED 1
#define Z_BEST_COMPRESSION 9
#define Z_DEFAULT_COMPRESSION (-1)
#define Z_DEFLATED 8
#define Z_DEFAULT_STRATEGY 0
const char *zlibVersion(void);
int deflateInit_(z_stream *, int, const char *, int);
int deflateInit2_(z_stream *, int, int, int, int, int, const char *, int);
int inflateInit2_(z_stream *, int, const char *, int);
int deflate(z_stream *, int);
int deflateEnd(z_stream *);
int inflateInit_(z_stream *, const char *, int);
int inflate(z_stream *, int);
int inflateEnd(z_stream *);
#define deflateInit(strm, level) \
    deflateInit_((strm), (level), zlibVersion(), (int)sizeof(z_stream))
#define deflateInit2(strm, level, method, windowBits, memLevel, strategy) \
    deflateInit2_((strm), (level), (method), (windowBits), (memLevel), \
                  (strategy), zlibVersion(), (int)sizeof(z_stream))
#define inflateInit2(strm, windowBits) \
    inflateInit2_((strm), (windowBits), zlibVersion(), (int)sizeof(z_stream))
#define inflateInit(strm) \
    inflateInit_((strm), zlibVersion(), (int)sizeof(z_stream))
uLong crc32(uLong, const Bytef *, uInt);
uLong adler32(uLong, const Bytef *, uInt);
uLong compressBound(uLong);
int compress(Bytef *, uLong *, const Bytef *, uLong);
int uncompress(Bytef *, uLong *, const Bytef *, uLong);
#endif
