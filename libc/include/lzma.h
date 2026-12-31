// SPDX-License-Identifier: MIT
// Minimal original declarations for the documented liblzma API
// surface the Nox host seam uses. Not the liblzma header.
#ifndef _NIX_LZMA_H
#define _NIX_LZMA_H
#include <stddef.h>
#include <stdint.h>
typedef enum {
    LZMA_OK = 0,
    LZMA_STREAM_END = 1,
    LZMA_NO_CHECK = 2,
    LZMA_UNSUPPORTED_CHECK = 3,
    LZMA_GET_CHECK = 4,
    LZMA_MEM_ERROR = 5,
    LZMA_MEMLIMIT_ERROR = 6,
    LZMA_FORMAT_ERROR = 7,
    LZMA_OPTIONS_ERROR = 8,
    LZMA_DATA_ERROR = 9,
    LZMA_BUF_ERROR = 10,
    LZMA_PROG_ERROR = 11
} lzma_ret;
typedef enum {
    LZMA_RUN = 0,
    LZMA_SYNC_FLUSH = 1,
    LZMA_FULL_FLUSH = 2,
    LZMA_FINISH = 3
} lzma_action;
typedef enum {
    LZMA_CHECK_NONE = 0,
    LZMA_CHECK_CRC32 = 1,
    LZMA_CHECK_CRC64 = 4,
    LZMA_CHECK_SHA256 = 10
} lzma_check;
typedef struct lzma_allocator_s {
    void *(*alloc)(void *, size_t, size_t);
    void (*free)(void *, void *);
    void *opaque;
} lzma_allocator;
typedef struct {
    const uint8_t *next_in;
    size_t avail_in;
    uint64_t total_in;
    uint8_t *next_out;
    size_t avail_out;
    uint64_t total_out;
    const lzma_allocator *allocator;
    void *internal;
    void *reserved_ptr1;
    void *reserved_ptr2;
    void *reserved_ptr3;
    void *reserved_ptr4;
    uint64_t seek_pos;
    size_t reserved_int2;
    size_t reserved_int3;
    size_t reserved_int4;
    int reserved_enum1;
    int reserved_enum2;
} lzma_stream;
#define LZMA_STREAM_INIT { 0 }
lzma_ret lzma_easy_encoder(lzma_stream *, uint32_t, lzma_check);
lzma_ret lzma_stream_decoder(lzma_stream *, uint64_t, uint32_t);
lzma_ret lzma_code(lzma_stream *, lzma_action);
void lzma_end(lzma_stream *);
#endif
