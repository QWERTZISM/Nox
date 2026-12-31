/* SPDX-License-Identifier: MIT */
/* nx_host.c fragment (0.85 split): posix_sqlite_compression. Included by
   std/nx_host.c inside the POSIX branch, original order. */
/* ---- sqlite3 ---- */
enum { SQLITE_DB_MAX = 64, SQLITE_STMT_MAX = 256 };
static sqlite3 *sqlite_dbs[SQLITE_DB_MAX];
static sqlite3_stmt *sqlite_stmts[SQLITE_STMT_MAX];
static int sqlite_stmt_db[SQLITE_STMT_MAX];
/* Prepared-statement cache (0.113): prepare/finalize per
   request was a top jobs/DB cost. A finalized cached statement
   is reset and kept for the next prepare of the same SQL on
   the same connection; in-use entries are never handed out
   twice. DDL (CREATE/DROP/ALTER) invalidates the connection's
   cache so schema changes cannot serve stale statements, and
   close finalizes everything for the connection. */
static char *sqlite_stmt_sql[SQLITE_STMT_MAX];
static int sqlite_stmt_cached[SQLITE_STMT_MAX];
static int sqlite_stmt_in_use[SQLITE_STMT_MAX];
static pthread_mutex_t sqlite_table_lock = PTHREAD_MUTEX_INITIALIZER;
/* Short-nap busy handler (0.114 jobs tranche): SQLite's default
   busy handler sleeps progressively (1,2,5,10,15,20,25...100 ms),
   so a writer waiting on another process's transaction overshoots
   the lock release by milliseconds and, on a reactor thread,
   stalls every connection that worker owns. This handler naps
   250 us between retries up to the per-connection budget.
   PRAGMA busy_timeout issued by user code replaces it with the
   default handler (documented in std/web/jobs.nx); the supported
   knob is nx2_sqlite_busy_timeout. */
static sqlite3 *sqlite_db_at(int id);
static int sqlite_busy_budget_ms[SQLITE_DB_MAX];
static int sqlite_busy_handler(void *arg, int count) {
    int budget_ms = *(int *)arg;
    if (budget_ms <= 0) return 0;
    if ((long long)count * 250 >= (long long)budget_ms * 1000)
        return 0;
    struct timespec nap = {0, 250000};
    nanosleep(&nap, NULL);
    return 1;
}
int nx2_sqlite_busy_timeout(int id, long long ms) {
    sqlite3 *db = sqlite_db_at(id);
    if (!db) return -EBADF;
    if (ms < 0) ms = 0;
    if (ms > 3600000) ms = 3600000;
    sqlite_busy_budget_ms[id] = (int)ms;
    int rc = sqlite3_busy_handler(db, sqlite_busy_handler,
                                  &sqlite_busy_budget_ms[id]);
    return rc == SQLITE_OK ? 0 : -rc;
}
int nx2_sqlite_open(const char *path) {
    sqlite3 *db = NULL;
    int rc = sqlite3_open_v2(path, &db,
                             SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE |
                                 SQLITE_OPEN_FULLMUTEX,
                             NULL);
    if (rc != SQLITE_OK) {
        if (db) sqlite3_close(db);
        return -rc;
    }
    pthread_mutex_lock(&sqlite_table_lock);
    int id = -1;
    for (int i = 0; i < SQLITE_DB_MAX; i++)
        if (!sqlite_dbs[i]) { id = i; break; }
    if (id >= 0) sqlite_dbs[id] = db;
    pthread_mutex_unlock(&sqlite_table_lock);
    if (id < 0) { sqlite3_close(db); return -ENOSPC; }
    nx2_sqlite_busy_timeout(id, 5000);
    return id;
}
static sqlite3 *sqlite_db_at(int id) {
    return id >= 0 && id < SQLITE_DB_MAX ? sqlite_dbs[id] : NULL;
}
static sqlite3_stmt *sqlite_stmt_at(int id) {
    return id >= 0 && id < SQLITE_STMT_MAX ? sqlite_stmts[id] : NULL;
}
int nx2_sqlite_close(int id) {
    pthread_mutex_lock(&sqlite_table_lock);
    sqlite3 *db = sqlite_db_at(id);
    if (db) sqlite_dbs[id] = NULL;
    sqlite3_stmt *doomed[SQLITE_STMT_MAX];
    int doomed_count = 0;
    if (db) {
        for (int i = 0; i < SQLITE_STMT_MAX; i++) {
            if (sqlite_stmts[i] && sqlite_stmt_db[i] == id) {
                doomed[doomed_count++] = sqlite_stmts[i];
                sqlite_stmts[i] = NULL;
                free(sqlite_stmt_sql[i]);
                sqlite_stmt_sql[i] = NULL;
                sqlite_stmt_cached[i] = 0;
                sqlite_stmt_in_use[i] = 0;
            }
        }
    }
    pthread_mutex_unlock(&sqlite_table_lock);
    if (!db) return -EBADF;
    for (int i = 0; i < doomed_count; i++)
        sqlite3_finalize(doomed[i]);
    int rc = sqlite3_close(db);
    return rc == SQLITE_OK ? 0 : -rc;
}
static int sqlite_sql_is_ddl(const char *sql) {
    while (*sql == ' ' || *sql == '\t' || *sql == '\n' ||
           *sql == '\r')
        sql++;
    const char *words[] = {"CREATE", "DROP", "ALTER", "REINDEX",
                           "VACUUM", NULL};
    for (int w = 0; words[w]; w++) {
        size_t n = strlen(words[w]);
        size_t i = 0;
        while (i < n && sql[i] &&
               (sql[i] == words[w][i] ||
                sql[i] == words[w][i] + ('a' - 'A')))
            i++;
        if (i == n) return 1;
    }
    return 0;
}
static void sqlite_cache_invalidate(int db_id) {
    sqlite3_stmt *doomed[SQLITE_STMT_MAX];
    int doomed_count = 0;
    pthread_mutex_lock(&sqlite_table_lock);
    for (int i = 0; i < SQLITE_STMT_MAX; i++) {
        if (sqlite_stmts[i] && sqlite_stmt_db[i] == db_id &&
            sqlite_stmt_cached[i]) {
            if (sqlite_stmt_in_use[i]) {
                /* Finalize on return instead of caching. */
                sqlite_stmt_cached[i] = 0;
            } else {
                doomed[doomed_count++] = sqlite_stmts[i];
                sqlite_stmts[i] = NULL;
                free(sqlite_stmt_sql[i]);
                sqlite_stmt_sql[i] = NULL;
                sqlite_stmt_cached[i] = 0;
            }
        }
    }
    pthread_mutex_unlock(&sqlite_table_lock);
    for (int i = 0; i < doomed_count; i++)
        sqlite3_finalize(doomed[i]);
}
int nx2_sqlite_prepare(int id, const char *sql) {
    sqlite3 *db = sqlite_db_at(id);
    if (!db) return -EBADF;
    if (sqlite_sql_is_ddl(sql)) sqlite_cache_invalidate(id);
    pthread_mutex_lock(&sqlite_table_lock);
    for (int i = 0; i < SQLITE_STMT_MAX; i++) {
        if (sqlite_stmts[i] && sqlite_stmt_db[i] == id &&
            sqlite_stmt_cached[i] && !sqlite_stmt_in_use[i] &&
            sqlite_stmt_sql[i] &&
            strcmp(sqlite_stmt_sql[i], sql) == 0) {
            sqlite_stmt_in_use[i] = 1;
            pthread_mutex_unlock(&sqlite_table_lock);
            return i;
        }
    }
    pthread_mutex_unlock(&sqlite_table_lock);
    sqlite3_stmt *stmt = NULL;
    const char *tail = NULL;
    int rc = sqlite3_prepare_v2(db, sql, -1, &stmt, &tail);
    if (rc != SQLITE_OK) return -rc;
    if (!stmt) return -1001; /* empty statement */
    while (tail && (*tail == ' ' || *tail == '\t' || *tail == '\n' ||
                    *tail == '\r' || *tail == ';'))
        tail++;
    if (tail && *tail) {
        sqlite3_finalize(stmt);
        return -1002; /* multiple statements: use executescript */
    }
    pthread_mutex_lock(&sqlite_table_lock);
    int sid = -1;
    for (int i = 0; i < SQLITE_STMT_MAX; i++)
        if (!sqlite_stmts[i]) { sid = i; break; }
    if (sid >= 0) {
        sqlite_stmts[sid] = stmt;
        sqlite_stmt_db[sid] = id;
        free(sqlite_stmt_sql[sid]);
        size_t sql_len = strlen(sql) + 1;
        sqlite_stmt_sql[sid] = malloc(sql_len);
        if (sqlite_stmt_sql[sid])
            memcpy(sqlite_stmt_sql[sid], sql, sql_len);
        sqlite_stmt_cached[sid] = sqlite_stmt_sql[sid] != NULL;
        sqlite_stmt_in_use[sid] = 1;
    }
    pthread_mutex_unlock(&sqlite_table_lock);
    if (sid < 0) { sqlite3_finalize(stmt); return -ENOSPC; }
    return sid;
}
int nx2_sqlite_bind_int(int stmt_id, int idx, long long value) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    if (!stmt) return -EBADF;
    int rc = sqlite3_bind_int64(stmt, idx, value);
    return rc == SQLITE_OK ? 0 : -rc;
}
int nx2_sqlite_bind_double(int stmt_id, int idx, double value) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    if (!stmt) return -EBADF;
    int rc = sqlite3_bind_double(stmt, idx, value);
    return rc == SQLITE_OK ? 0 : -rc;
}
int nx2_sqlite_bind_null(int stmt_id, int idx) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    if (!stmt) return -EBADF;
    int rc = sqlite3_bind_null(stmt, idx);
    return rc == SQLITE_OK ? 0 : -rc;
}
int nx2_sqlite_bind_text(int stmt_id, int idx, const char *text) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    if (!stmt) return -EBADF;
    int rc = sqlite3_bind_text(stmt, idx, text, -1, SQLITE_TRANSIENT);
    return rc == SQLITE_OK ? 0 : -rc;
}
int nx2_sqlite_bind_staged(int stmt_id, int idx, int kind) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    if (!stmt) return -EBADF;
    int rc = kind == 4
                 ? sqlite3_bind_blob(stmt, idx, stage_buf, (int)stage_len,
                                     SQLITE_TRANSIENT)
                 : sqlite3_bind_text(stmt, idx, (const char *)stage_buf,
                                     (int)stage_len, SQLITE_TRANSIENT);
    return rc == SQLITE_OK ? 0 : -rc;
}
int nx2_sqlite_step(int stmt_id) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    if (!stmt) return -EBADF;
    int rc = sqlite3_step(stmt);
    if (rc == SQLITE_ROW) return 1;
    if (rc == SQLITE_DONE) return 0;
    return -rc;
}
int nx2_sqlite_column_count(int stmt_id) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    return stmt ? sqlite3_column_count(stmt) : -EBADF;
}
int nx2_sqlite_column_type(int stmt_id, int i) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    return stmt ? sqlite3_column_type(stmt, i) : -EBADF;
}
long long nx2_sqlite_column_int(int stmt_id, int i) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    return stmt ? (long long)sqlite3_column_int64(stmt, i) : 0;
}
double nx2_sqlite_column_double(int stmt_id, int i) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    return stmt ? sqlite3_column_double(stmt, i) : 0.0;
}
int nx2_sqlite_column_bytes(int stmt_id, int i) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    if (!stmt) return -EBADF;
    const void *data = sqlite3_column_blob(stmt, i);
    int n = sqlite3_column_bytes(stmt, i);
    if (n < 0) n = 0;
    return set_out(data ? data : "", (size_t)n);
}
int nx2_sqlite_column_name(int stmt_id, int i) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    if (!stmt) return -EBADF;
    const char *name = sqlite3_column_name(stmt, i);
    return set_out_text(name ? name : "");
}
int nx2_sqlite_finalize(int stmt_id) {
    pthread_mutex_lock(&sqlite_table_lock);
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    int cached = stmt && sqlite_stmt_cached[stmt_id];
    if (stmt && !cached) {
        sqlite_stmts[stmt_id] = NULL;
        free(sqlite_stmt_sql[stmt_id]);
        sqlite_stmt_sql[stmt_id] = NULL;
        sqlite_stmt_in_use[stmt_id] = 0;
    }
    pthread_mutex_unlock(&sqlite_table_lock);
    if (!stmt) return -EBADF;
    if (cached) {
        /* Return to cache: reset + clear bindings so the next
           prepare of this SQL starts clean. */
        sqlite3_clear_bindings(stmt);
        int rc = sqlite3_reset(stmt);
        pthread_mutex_lock(&sqlite_table_lock);
        if (sqlite_stmts[stmt_id] == stmt)
            sqlite_stmt_in_use[stmt_id] = 0;
        pthread_mutex_unlock(&sqlite_table_lock);
        return rc == SQLITE_OK ? 0 : -rc;
    }
    int rc = sqlite3_finalize(stmt);
    return rc == SQLITE_OK ? 0 : -rc;
}
int nx2_sqlite_reset(int stmt_id) {
    sqlite3_stmt *stmt = sqlite_stmt_at(stmt_id);
    if (!stmt) return -EBADF;
    sqlite3_clear_bindings(stmt);
    int rc = sqlite3_reset(stmt);
    return rc == SQLITE_OK ? 0 : -rc;
}
long long nx2_sqlite_changes(int id) {
    sqlite3 *db = sqlite_db_at(id);
    return db ? sqlite3_changes(db) : -EBADF;
}
long long nx2_sqlite_last_rowid(int id) {
    sqlite3 *db = sqlite_db_at(id);
    return db ? (long long)sqlite3_last_insert_rowid(db) : -EBADF;
}
int nx2_sqlite_errmsg(int id) {
    sqlite3 *db = sqlite_db_at(id);
    return db ? set_out_text(sqlite3_errmsg(db)) : -EBADF;
}

/* ---- zlib deflate/inflate (framing lives in .nx) ---- */
int nx2_zlib_compress(int level, int wbits) {
    z_stream zs;
    memset(&zs, 0, sizeof(zs));
    if (deflateInit2(&zs, level, Z_DEFLATED, wbits, 8,
                     Z_DEFAULT_STRATEGY) != Z_OK)
        return -1000;
    zs.next_in = stage_buf;
    zs.avail_in = (uInt)stage_len;
    out_len = 0;
    unsigned char chunk[65536];
    int rc;
    do {
        zs.next_out = chunk;
        zs.avail_out = sizeof(chunk);
        rc = deflate(&zs, Z_FINISH);
        size_t produced = sizeof(chunk) - zs.avail_out;
        if (produced && buf_append(&out_buf, &out_len, &out_cap, chunk, produced)) {
            deflateEnd(&zs);
            return -ENOMEM;
        }
        if (rc != Z_OK && rc != Z_STREAM_END && rc != Z_BUF_ERROR) {
            deflateEnd(&zs);
            return rc;
        }
    } while (rc != Z_STREAM_END);
    deflateEnd(&zs);
    return (int)out_len;
}
int nx2_zlib_decompress(int wbits, long long max_out) {
    if (max_out < 0) return -EINVAL;
    z_stream zs;
    memset(&zs, 0, sizeof(zs));
    if (inflateInit2(&zs, wbits) != Z_OK) return -1000;
    zs.next_in = stage_buf;
    zs.avail_in = (uInt)stage_len;
    out_len = 0;
    unsigned char chunk[65536];
    int rc;
    do {
        zs.next_out = chunk;
        zs.avail_out = sizeof(chunk);
        rc = inflate(&zs, Z_NO_FLUSH);
        size_t produced = sizeof(chunk) - zs.avail_out;
        if ((long long)(out_len + produced) > max_out) {
            inflateEnd(&zs);
            return -1001; /* output cap (zip-bomb guard) */
        }
        if (produced && buf_append(&out_buf, &out_len, &out_cap, chunk, produced)) {
            inflateEnd(&zs);
            return -ENOMEM;
        }
        if (rc != Z_OK && rc != Z_STREAM_END) {
            inflateEnd(&zs);
            return rc == Z_BUF_ERROR ? -1002 : rc;
        }
    } while (rc != Z_STREAM_END);
    inflateEnd(&zs);
    return (int)out_len;
}


/* ---- streaming inflate (0.122 P4) ----
   Chunked pull model over the same staged/out buffers:
   nx2_inflate_open(wbits, max_out) -> handle id >= 0
   (wbits as inflateInit2: 8..15 zlib, -8..-15 raw,
   24..31 gzip, 47 auto; max_out is the total delivered
   cap, zip-bomb guard). nx2_inflate_feed(id) consumes the
   staged bytes as the next input chunk;
   nx2_inflate_drain(id) produces the next chunk from
   input already fed. Each call delivers at most 65536
   bytes in the out buffer and returns 0 = need more
   input, 1 = more output pending (call drain), 2 =
   stream ended. Errors are negative and poison the
   stream (close it; further feed/drain return -1003):
   -1001 output cap exceeded (bytes up to the cap are
   delivered first, total never exceeds max_out; likewise
   bytes produced before a data error are delivered and
   the error surfaces on the next drain/feed),
   -1002 truncated (finish before stream end), other
   negative values are zlib return codes / -errno.
   Unconsumed input is retained per stream, bounded by
   NX2_INFLATE_PENDING_MAX; feeding beyond that without
   draining is -EINVAL and consumes nothing. After stream
   end, nx2_inflate_unused(id) is the count of fed bytes
   past the end of the zlib stream (trailing garbage is
   reported, not silently dropped). nx2_inflate_finish(id)
   returns 2 if ended, 1 if input is still pending
   (drain first), -1002 if the stream is truncated.
   Handles are a fixed table; stale/double close is
   -EBADF, table full is -ENOSPC. One mutex serializes
   steps (each step is at most 64 KiB of output); the
   staged/out buffers stay thread-local as elsewhere. */
enum { NX2_INFLATE_MAX = 64,
       NX2_INFLATE_CHUNK = 65536,
       NX2_INFLATE_PENDING_MAX = 1048576 };
typedef struct {
    z_stream zs;
    long long max_out;
    long long total_out;
    long long unused;
    unsigned char *pending;
    size_t pending_len, pending_cap, pending_pos;
    int ended;
    int failed;
    int pending_error;
} nx2_inflate_stream;
static nx2_inflate_stream *nx2_inflate_table[NX2_INFLATE_MAX];
static pthread_mutex_t nx2_inflate_lock =
    PTHREAD_MUTEX_INITIALIZER;
static nx2_inflate_stream *nx2_inflate_at(int id) {
    return id >= 0 && id < NX2_INFLATE_MAX
               ? nx2_inflate_table[id]
               : NULL;
}
int nx2_inflate_open(int wbits, long long max_out) {
    if (max_out < 0) return -EINVAL;
    if (!((wbits >= 8 && wbits <= 15) ||
          (wbits <= -8 && wbits >= -15) ||
          (wbits >= 24 && wbits <= 31) || wbits == 47))
        return -EINVAL;
    nx2_inflate_stream *stream =
        calloc(1, sizeof(nx2_inflate_stream));
    if (!stream) return -ENOMEM;
    if (inflateInit2(&stream->zs, wbits) != Z_OK) {
        free(stream);
        return -1000;
    }
    stream->max_out = max_out;
    pthread_mutex_lock(&nx2_inflate_lock);
    int id = -1;
    for (int i = 0; i < NX2_INFLATE_MAX; i++)
        if (!nx2_inflate_table[i]) { id = i; break; }
    if (id >= 0) nx2_inflate_table[id] = stream;
    pthread_mutex_unlock(&nx2_inflate_lock);
    if (id < 0) {
        inflateEnd(&stream->zs);
        free(stream);
        return -ENOSPC;
    }
    return id;
}
/* One inflate step; caller holds nx2_inflate_lock and has
   already merged any staged input into pending (feed) or
   not (drain). Input is pending if any, else the staged
   buffer directly (feed fast path, no copy). */
static int nx2_inflate_step(nx2_inflate_stream *stream,
                            int use_stage) {
    if (stream->failed) {
        out_len = 0;
        return stream->pending_error
                   ? stream->pending_error
                   : -1003;
    }
    if (stream->ended) { out_len = 0; return 2; }
    if (buf_reserve(&out_buf, &out_cap, NX2_INFLATE_CHUNK))
        return -ENOMEM;
    int from_pending = stream->pending_pos < stream->pending_len;
    unsigned char *input;
    size_t input_len;
    if (from_pending) {
        input = stream->pending + stream->pending_pos;
        input_len = stream->pending_len - stream->pending_pos;
    } else if (use_stage) {
        input = stage_buf ? stage_buf : out_buf;
        input_len = stage_len;
    } else {
        /* Drain with no fed input left: inflate may still
           hold output internally (a match copy longer than
           the last chunk), so call it with avail_in = 0;
           Z_BUF_ERROR then means need more input. */
        input = out_buf;
        input_len = 0;
    }
    stream->zs.next_in = input;
    stream->zs.avail_in = (uInt)input_len;
    stream->zs.next_out = out_buf;
    stream->zs.avail_out = NX2_INFLATE_CHUNK;
    int rc = inflate(&stream->zs, Z_NO_FLUSH);
    size_t produced = NX2_INFLATE_CHUNK - stream->zs.avail_out;
    size_t leftover = stream->zs.avail_in;
    if (rc == Z_STREAM_END) {
        stream->ended = 1;
        stream->unused = (long long)leftover;
        stream->pending_len = 0;
        stream->pending_pos = 0;
    } else if (from_pending) {
        stream->pending_pos = stream->pending_len - leftover;
        if (stream->pending_pos >= stream->pending_len) {
            stream->pending_len = 0;
            stream->pending_pos = 0;
        }
    } else if (leftover > 0) {
        /* Retain unconsumed staged bytes for drain. */
        if (buf_reserve(&stream->pending, &stream->pending_cap,
                        leftover))
            return -ENOMEM;
        memcpy(stream->pending,
               input + (input_len - leftover), leftover);
        stream->pending_len = leftover;
        stream->pending_pos = 0;
    }
    if (rc != Z_OK && rc != Z_STREAM_END &&
        rc != Z_BUF_ERROR) {
        stream->failed = 1;
        if (produced == 0) {
            out_len = 0;
            return rc;
        }
        /* Deliver the bytes produced before the error
           (e.g. rows before a bad Adler checksum); the
           error surfaces on the next drain/feed. */
        if ((long long)produced >
            stream->max_out - stream->total_out)
            produced =
                (size_t)(stream->max_out - stream->total_out);
        stream->pending_error = rc;
        stream->total_out += (long long)produced;
        out_len = produced;
        return 1;
    }
    if ((long long)produced >
        stream->max_out - stream->total_out) {
        /* Output cap: deliver up to the cap, then the
           cap error surfaces on the next drain/feed. */
        size_t allowed =
            (size_t)(stream->max_out - stream->total_out);
        stream->failed = 1;
        stream->pending_error = -1001;
        if (allowed == 0) {
            out_len = 0;
            return -1001;
        }
        stream->total_out += (long long)allowed;
        out_len = allowed;
        return 1;
    }
    stream->total_out += (long long)produced;
    out_len = produced;
    if (stream->ended) return 2;
    if (stream->zs.avail_out == 0 || leftover > 0) return 1;
    return 0;
}
int nx2_inflate_feed(int id) {
    pthread_mutex_lock(&nx2_inflate_lock);
    nx2_inflate_stream *stream = nx2_inflate_at(id);
    if (!stream) {
        pthread_mutex_unlock(&nx2_inflate_lock);
        return -EBADF;
    }
    if (stream->ended) {
        pthread_mutex_unlock(&nx2_inflate_lock);
        return -EINVAL;
    }
    int use_stage = 1;
    if (stream->pending_pos < stream->pending_len &&
        stage_len > 0) {
        /* Merge staged input behind pending input, bounded. */
        size_t held = stream->pending_len - stream->pending_pos;
        if (held + stage_len > NX2_INFLATE_PENDING_MAX) {
            pthread_mutex_unlock(&nx2_inflate_lock);
            return -EINVAL;
        }
        if (stream->pending_pos > 0) {
            memmove(stream->pending,
                    stream->pending + stream->pending_pos, held);
            stream->pending_len = held;
            stream->pending_pos = 0;
        }
        if (buf_append(&stream->pending, &stream->pending_len,
                       &stream->pending_cap, stage_buf,
                       stage_len)) {
            pthread_mutex_unlock(&nx2_inflate_lock);
            return -ENOMEM;
        }
        use_stage = 0;
    }
    int rc = nx2_inflate_step(stream, use_stage);
    pthread_mutex_unlock(&nx2_inflate_lock);
    return rc;
}
int nx2_inflate_drain(int id) {
    pthread_mutex_lock(&nx2_inflate_lock);
    nx2_inflate_stream *stream = nx2_inflate_at(id);
    int rc = stream ? nx2_inflate_step(stream, 0) : -EBADF;
    pthread_mutex_unlock(&nx2_inflate_lock);
    return rc;
}
int nx2_inflate_finish(int id) {
    pthread_mutex_lock(&nx2_inflate_lock);
    nx2_inflate_stream *stream = nx2_inflate_at(id);
    int rc;
    if (!stream) rc = -EBADF;
    else if (stream->failed) rc = -1003;
    else if (stream->ended) rc = 2;
    else if (stream->pending_pos < stream->pending_len) rc = 1;
    else rc = -1002; /* truncated: no more input coming */
    pthread_mutex_unlock(&nx2_inflate_lock);
    return rc;
}
long long nx2_inflate_unused(int id) {
    pthread_mutex_lock(&nx2_inflate_lock);
    nx2_inflate_stream *stream = nx2_inflate_at(id);
    long long rc = stream ? stream->unused : -EBADF;
    pthread_mutex_unlock(&nx2_inflate_lock);
    return rc;
}
int nx2_inflate_close(int id) {
    pthread_mutex_lock(&nx2_inflate_lock);
    nx2_inflate_stream *stream = nx2_inflate_at(id);
    if (stream) nx2_inflate_table[id] = NULL;
    pthread_mutex_unlock(&nx2_inflate_lock);
    if (!stream) return -EBADF;
    inflateEnd(&stream->zs);
    free(stream->pending);
    free(stream);
    return 0;
}


/* ---- bz2 / lzma (tier 3 seam; framing is the library format) ---- */
int nx2_bz2_compress(int level) {
    if (level < 1 || level > 9) return -EINVAL;
    bz_stream zs; memset(&zs, 0, sizeof(zs));
    if (BZ2_bzCompressInit(&zs, level, 0, 0) != BZ_OK) return -1000;
    zs.next_in = (char *)stage_buf; zs.avail_in = (unsigned)stage_len;
    out_len = 0; unsigned char chunk[65536]; int rc;
    do {
        zs.next_out = (char *)chunk; zs.avail_out = sizeof(chunk);
        rc = BZ2_bzCompress(&zs, BZ_FINISH);
        size_t produced = sizeof(chunk) - zs.avail_out;
        if (produced && buf_append(&out_buf, &out_len, &out_cap, chunk, produced)) {
            BZ2_bzCompressEnd(&zs); return -ENOMEM;
        }
        if (rc != BZ_FINISH_OK && rc != BZ_STREAM_END) {
            BZ2_bzCompressEnd(&zs); return -1000 + rc;
        }
    } while (rc != BZ_STREAM_END);
    BZ2_bzCompressEnd(&zs);
    return (int)out_len;
}
int nx2_bz2_decompress(long long max_out) {
    if (max_out < 0) return -EINVAL;
    bz_stream zs; memset(&zs, 0, sizeof(zs));
    if (BZ2_bzDecompressInit(&zs, 0, 0) != BZ_OK) return -1000;
    zs.next_in = (char *)stage_buf; zs.avail_in = (unsigned)stage_len;
    out_len = 0; unsigned char chunk[65536]; int rc;
    do {
        zs.next_out = (char *)chunk; zs.avail_out = sizeof(chunk);
        rc = BZ2_bzDecompress(&zs);
        size_t produced = sizeof(chunk) - zs.avail_out;
        if ((long long)(out_len + produced) > max_out) {
            BZ2_bzDecompressEnd(&zs); return -1001;
        }
        if (produced && buf_append(&out_buf, &out_len, &out_cap, chunk, produced)) {
            BZ2_bzDecompressEnd(&zs); return -ENOMEM;
        }
        if (rc != BZ_OK && rc != BZ_STREAM_END) {
            BZ2_bzDecompressEnd(&zs); return -1000 + rc;
        }
        if (rc == BZ_OK && produced == 0 && zs.avail_in == 0) {
            BZ2_bzDecompressEnd(&zs); return -1002; /* truncated */
        }
    } while (rc != BZ_STREAM_END);
    BZ2_bzDecompressEnd(&zs);
    return (int)out_len;
}
#ifdef __APPLE__
/* No xz/liblzma in the Apple SDK (0.74): labelled unavailable,
   same treatment as OpenSSL above. */
int nx2_lzma_compress(int preset) { (void)preset; return -NX2_ENOSYS; }
int nx2_lzma_decompress(long long max_out) { (void)max_out; return -NX2_ENOSYS; }
#else
int nx2_lzma_compress(int preset) {
    if (preset < 0 || preset > 9) return -EINVAL;
    lzma_stream zs = LZMA_STREAM_INIT;
    if (lzma_easy_encoder(&zs, (uint32_t)preset, LZMA_CHECK_CRC64) != LZMA_OK)
        return -1000;
    zs.next_in = stage_buf; zs.avail_in = stage_len;
    out_len = 0; unsigned char chunk[65536]; lzma_ret rc;
    do {
        zs.next_out = chunk; zs.avail_out = sizeof(chunk);
        rc = lzma_code(&zs, LZMA_FINISH);
        size_t produced = sizeof(chunk) - zs.avail_out;
        if (produced && buf_append(&out_buf, &out_len, &out_cap, chunk, produced)) {
            lzma_end(&zs); return -ENOMEM;
        }
        if (rc != LZMA_OK && rc != LZMA_STREAM_END) {
            lzma_end(&zs); return -1000 - (int)rc;
        }
    } while (rc != LZMA_STREAM_END);
    lzma_end(&zs);
    return (int)out_len;
}
int nx2_lzma_decompress(long long max_out) {
    if (max_out < 0) return -EINVAL;
    lzma_stream zs = LZMA_STREAM_INIT;
    if (lzma_stream_decoder(&zs, UINT64_MAX, 0) != LZMA_OK) return -1000;
    zs.next_in = stage_buf; zs.avail_in = stage_len;
    out_len = 0; unsigned char chunk[65536]; lzma_ret rc;
    do {
        zs.next_out = chunk; zs.avail_out = sizeof(chunk);
        rc = lzma_code(&zs, LZMA_FINISH);
        size_t produced = sizeof(chunk) - zs.avail_out;
        if ((long long)(out_len + produced) > max_out) {
            lzma_end(&zs); return -1001;
        }
        if (produced && buf_append(&out_buf, &out_len, &out_cap, chunk, produced)) {
            lzma_end(&zs); return -ENOMEM;
        }
        if (rc != LZMA_OK && rc != LZMA_STREAM_END) {
            lzma_end(&zs); return -1000 - (int)rc;
        }
        if (rc == LZMA_OK && produced == 0 && zs.avail_in == 0) {
            lzma_end(&zs); return -1002;
        }
    } while (rc != LZMA_STREAM_END);
    lzma_end(&zs);
    return (int)out_len;
}
#endif /* __APPLE__ lzma */


/* ---- brotli / zstd / argon2id (0.122 P6 tranche F) ----
   Same staged contract as zlib/bz2/lzma above: stage is
   the input, out is the result, return is the output
   length or a negative code (-38 unavailable, -1001
   output cap, -1002 truncated/trailing, -22 bad argument,
   other negatives are data/library errors; the .nx layer
   maps these to err 38/2/1/22). Argon2 staging is
   password||salt for hashing and password||encoded for
   verify, with the password length passed explicitly;
   verify returns 0 match, 1 mismatch, negative on error.
   Unlike zlib/bz2/lzma these libraries have no header or
   stub in the bundled libc tree (libc/include, abilists)
   and libargon2 has no dev symlink/header on the build
   host, so no system header is included and every library
   entry point is a weak extern with a hand-written
   prototype (public C APIs); argon2 is dlopened instead
   (see below) so its absence fails closed at runtime.
   The native Linux link adds
   -lbrotlienc -lbrotlidec -lzstd only
   when the program references the nx2_ entry points
   (bridge.c DT_NEEDED mask, like zlib). Where the library
   is not linked -- bundled-libc/cross links, which ignore
   the new mask bits -- the weak symbols resolve to NULL
   and every call fails closed with -38 rather than
   failing the link or faking a result. macOS is labelled
   unavailable (-38, like lzma/OpenSSL above: the SDK has
   none of these libraries); Windows stubs are in
   win_reactor_stubs.inc. Decompression is streamed in
   64 KiB chunks with the cap checked before each append,
   so a zip bomb never materializes past max_out; the
   int return also caps output at INT_MAX (err -1001). */
#if defined(__APPLE__)
int nx2_brotli_available(void) { return 0; }
int nx2_brotli_compress(int quality) {
    (void)quality; return -NX2_ENOSYS;
}
int nx2_brotli_decompress(long long max_out) {
    (void)max_out; return -NX2_ENOSYS;
}
int nx2_zstd_available(void) { return 0; }
int nx2_zstd_compress(int level) {
    (void)level; return -NX2_ENOSYS;
}
int nx2_zstd_decompress(long long max_out) {
    (void)max_out; return -NX2_ENOSYS;
}
int nx2_argon2_available(void) { return 0; }
int nx2_argon2id_hash(long long pwd_len, int t_cost,
                      int m_kib, int lanes, int dklen,
                      int encoded) {
    (void)pwd_len; (void)t_cost; (void)m_kib; (void)lanes;
    (void)dklen; (void)encoded; return -NX2_ENOSYS;
}
int nx2_argon2id_verify(long long pwd_len) {
    (void)pwd_len; return -NX2_ENOSYS;
}
#else
__attribute__((weak)) extern size_t
BrotliEncoderMaxCompressedSize(size_t input_size);
__attribute__((weak)) extern int BrotliEncoderCompress(
    int quality, int lgwin, int mode, size_t input_size,
    const unsigned char *input_buffer,
    size_t *encoded_size, unsigned char *encoded_buffer);
__attribute__((weak)) extern void *
BrotliDecoderCreateInstance(void *alloc, void *free_fn,
                            void *opaque);
__attribute__((weak)) extern int
BrotliDecoderDecompressStream(void *state,
                              size_t *available_in,
                              const unsigned char **next_in,
                              size_t *available_out,
                              unsigned char **next_out,
                              size_t *total_out);
__attribute__((weak)) extern void
BrotliDecoderDestroyInstance(void *state);
__attribute__((weak)) extern size_t
ZSTD_compressBound(size_t src_size);
__attribute__((weak)) extern size_t ZSTD_compress(
    void *dst, size_t dst_capacity, const void *src,
    size_t src_size, int level);
__attribute__((weak)) extern unsigned
ZSTD_isError(size_t code);
__attribute__((weak)) extern void *ZSTD_createDCtx(void);
__attribute__((weak)) extern size_t
ZSTD_freeDCtx(void *dctx);
typedef struct {
    const void *src;
    size_t size, pos;
} nx2_zstd_in_buf;
typedef struct {
    void *dst;
    size_t size, pos;
} nx2_zstd_out_buf;
__attribute__((weak)) extern size_t
ZSTD_decompressStream(void *dctx, nx2_zstd_out_buf *output,
                      nx2_zstd_in_buf *input);
/* Argon2 is dlopened, never DT_NEEDED (Phase 1, N37): a
   hard link made absence a loader failure before main,
   contradicting the documented fail-closed err 38 contract.
   The library is loaded once on first use; if it or any
   entry point is missing, every call returns -NX2_ENOSYS
   and argon2_available() is false. No result is faked. */
#include <dlfcn.h>
typedef int (*nx2_argon2_raw_fn)(uint32_t, uint32_t, uint32_t,
    const void *, size_t, const void *, size_t, void *, size_t);
typedef int (*nx2_argon2_encoded_fn)(uint32_t, uint32_t, uint32_t,
    const void *, size_t, const void *, size_t, size_t, char *,
    size_t);
typedef int (*nx2_argon2_verify_fn)(const char *, const void *,
    size_t);
static nx2_argon2_raw_fn nx2_argon2_raw;
static nx2_argon2_encoded_fn nx2_argon2_encoded;
static nx2_argon2_verify_fn nx2_argon2_verify_fn_ptr;
static int nx2_argon2_tried;
static void nx2_argon2_load(void) {
    if (__atomic_exchange_n(&nx2_argon2_tried, 1,
                            __ATOMIC_ACQ_REL))
        return;
    void *lib = dlopen("libargon2.so.1", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return;
    /* memcpy form: ISO C forbids object->function pointer
       casts under -Wpedantic; POSIX dlsym requires it. */
    void *sym;
    sym = dlsym(lib, "argon2id_hash_raw");
    memcpy(&nx2_argon2_raw, &sym, sizeof sym);
    sym = dlsym(lib, "argon2id_hash_encoded");
    memcpy(&nx2_argon2_encoded, &sym, sizeof sym);
    sym = dlsym(lib, "argon2id_verify");
    memcpy(&nx2_argon2_verify_fn_ptr, &sym, sizeof sym);
    if (!nx2_argon2_raw || !nx2_argon2_encoded ||
        !nx2_argon2_verify_fn_ptr) {
        nx2_argon2_raw = NULL;
        nx2_argon2_encoded = NULL;
        nx2_argon2_verify_fn_ptr = NULL;
    }
}

int nx2_brotli_available(void) {
    return BrotliEncoderCompress &&
                   BrotliDecoderCreateInstance
               ? 1
               : 0;
}
int nx2_brotli_compress(int quality) {
    if (quality < 0 || quality > 11) return -EINVAL;
    if (!BrotliEncoderCompress ||
        !BrotliEncoderMaxCompressedSize)
        return -NX2_ENOSYS;
    size_t bound = BrotliEncoderMaxCompressedSize(stage_len);
    if (bound < 16) bound = 16; /* empty input frame */
    if (bound > (size_t)INT_MAX) return -1001;
    if (buf_reserve(&out_buf, &out_cap, bound))
        return -ENOMEM;
    size_t encoded = bound;
    const unsigned char *input =
        stage_buf ? stage_buf : (const unsigned char *)"";
    /* lgwin 22 (library default window), mode 0 generic. */
    if (!BrotliEncoderCompress(quality, 22, 0, stage_len,
                               input, &encoded, out_buf))
        return -1000;
    out_len = encoded;
    return (int)out_len;
}
int nx2_brotli_decompress(long long max_out) {
    if (max_out < 0) return -EINVAL;
    if (!BrotliDecoderCreateInstance ||
        !BrotliDecoderDecompressStream ||
        !BrotliDecoderDestroyInstance)
        return -NX2_ENOSYS;
    void *state =
        BrotliDecoderCreateInstance(NULL, NULL, NULL);
    if (!state) return -ENOMEM;
    const unsigned char *next_in =
        stage_buf ? stage_buf : (const unsigned char *)"";
    size_t available_in = stage_len;
    out_len = 0;
    for (;;) {
        unsigned char chunk[65536];
        unsigned char *next_out = chunk;
        size_t available_out = sizeof(chunk);
        /* Result: 0 error, 1 success, 2 need more input,
           3 need more output. All input is already staged,
           so 2 means the stream is truncated. */
        int rc = BrotliDecoderDecompressStream(
            state, &available_in, &next_in, &available_out,
            &next_out, NULL);
        size_t produced = sizeof(chunk) - available_out;
        if (produced) {
            if ((long long)produced >
                    max_out - (long long)out_len ||
                out_len + produced > (size_t)INT_MAX) {
                BrotliDecoderDestroyInstance(state);
                return -1001;
            }
            if (buf_append(&out_buf, &out_len, &out_cap,
                           chunk, produced)) {
                BrotliDecoderDestroyInstance(state);
                return -ENOMEM;
            }
        }
        if (rc == 1) {
            int trailing = available_in > 0;
            BrotliDecoderDestroyInstance(state);
            return trailing ? -1002 : (int)out_len;
        }
        if (rc == 2) {
            BrotliDecoderDestroyInstance(state);
            return -1002;
        }
        if (rc != 3) {
            BrotliDecoderDestroyInstance(state);
            return -1000;
        }
    }
}
int nx2_zstd_available(void) {
    return ZSTD_compress && ZSTD_createDCtx ? 1 : 0;
}
int nx2_zstd_compress(int level) {
    if (level < 1 || level > 22) return -EINVAL;
    if (!ZSTD_compress || !ZSTD_compressBound ||
        !ZSTD_isError)
        return -NX2_ENOSYS;
    size_t bound = ZSTD_compressBound(stage_len);
    if (ZSTD_isError(bound)) return -1000;
    if (bound > (size_t)INT_MAX) return -1001;
    if (buf_reserve(&out_buf, &out_cap, bound))
        return -ENOMEM;
    const unsigned char *input =
        stage_buf ? stage_buf : (const unsigned char *)"";
    size_t written = ZSTD_compress(out_buf, bound, input,
                                   stage_len, level);
    if (ZSTD_isError(written)) return -1000;
    out_len = written;
    return (int)out_len;
}
int nx2_zstd_decompress(long long max_out) {
    if (max_out < 0) return -EINVAL;
    if (!ZSTD_createDCtx || !ZSTD_decompressStream ||
        !ZSTD_freeDCtx || !ZSTD_isError)
        return -NX2_ENOSYS;
    void *dctx = ZSTD_createDCtx();
    if (!dctx) return -ENOMEM;
    nx2_zstd_in_buf input = {
        stage_buf ? stage_buf : (const unsigned char *)"",
        stage_len, 0};
    out_len = 0;
    /* A zero return from decompressStream means a frame
       (or skippable frame) ended exactly; anything else at
       input exhaustion is a truncated frame. Concatenated
       frames are decoded in sequence; trailing garbage
       errors inside the library. Empty input never enters
       the loop and is truncated, not an empty result. */
    size_t last = 1;
    while (input.pos < input.size) {
        unsigned char chunk[65536];
        nx2_zstd_out_buf output = {chunk, sizeof(chunk), 0};
        size_t before = input.pos;
        size_t rc =
            ZSTD_decompressStream(dctx, &output, &input);
        if (ZSTD_isError(rc)) {
            ZSTD_freeDCtx(dctx);
            return -1000;
        }
        if (output.pos) {
            if ((long long)output.pos >
                    max_out - (long long)out_len ||
                out_len + output.pos > (size_t)INT_MAX) {
                ZSTD_freeDCtx(dctx);
                return -1001;
            }
            if (buf_append(&out_buf, &out_len, &out_cap,
                           chunk, output.pos)) {
                ZSTD_freeDCtx(dctx);
                return -ENOMEM;
            }
        }
        if (!output.pos && input.pos == before && rc != 0) {
            ZSTD_freeDCtx(dctx);
            return -1000; /* no progress: fail closed */
        }
        last = rc;
    }
    ZSTD_freeDCtx(dctx);
    if (last != 0) return -1002;
    return (int)out_len;
}
int nx2_argon2_available(void) {
    nx2_argon2_load();
    return nx2_argon2_raw ? 1 : 0;
}
/* Parameter caps, re-checked here so no caller can drive
   the library into an unbounded allocation: password at
   most 4096 bytes, salt 8..128 (library minimum is 8),
   t 1..10, memory 8*lanes..1 GiB in KiB, lanes 1..16,
   tag 16..64 bytes. The .nx layer checks the same caps
   first and labels violations err 22. */
static int nx2_argon2_params_ok(long long pwd_len,
                                long long salt_len,
                                int t_cost, int m_kib,
                                int lanes, int dklen) {
    return pwd_len >= 0 && pwd_len <= 4096 &&
           salt_len >= 8 && salt_len <= 128 &&
           t_cost >= 1 && t_cost <= 10 && lanes >= 1 &&
           lanes <= 16 && m_kib >= 8 * lanes &&
           m_kib <= 1048576 && dklen >= 16 && dklen <= 64;
}
int nx2_argon2id_hash(long long pwd_len, int t_cost,
                      int m_kib, int lanes, int dklen,
                      int encoded) {
    nx2_argon2_load();
    if (!nx2_argon2_raw ||
        (encoded && !nx2_argon2_encoded))
        return -NX2_ENOSYS;
    long long salt_len = (long long)stage_len - pwd_len;
    if (!nx2_argon2_params_ok(pwd_len, salt_len, t_cost,
                              m_kib, lanes, dklen))
        return -EINVAL;
    const unsigned char *pwd =
        stage_buf ? stage_buf : (const unsigned char *)"";
    const unsigned char *salt = pwd + pwd_len;
    int rc;
    if (encoded) {
        /* PHC text: params + base64 salt/tag, bounded by
           the caps above well under 1024 bytes. */
        if (buf_reserve(&out_buf, &out_cap, 1024))
            return -ENOMEM;
        rc = nx2_argon2_encoded(
            (uint32_t)t_cost, (uint32_t)m_kib,
            (uint32_t)lanes, pwd, (size_t)pwd_len, salt,
            (size_t)salt_len, (size_t)dklen, (char *)out_buf,
            1024);
        if (rc != 0) return rc < 0 ? rc : -1000;
        out_len = strlen((const char *)out_buf);
        return (int)out_len;
    }
    if (buf_reserve(&out_buf, &out_cap, (size_t)dklen))
        return -ENOMEM;
    rc = nx2_argon2_raw((uint32_t)t_cost, (uint32_t)m_kib,
                           (uint32_t)lanes, pwd,
                           (size_t)pwd_len, salt,
                           (size_t)salt_len, out_buf,
                           (size_t)dklen);
    if (rc != 0) return rc < 0 ? rc : -1000;
    out_len = (size_t)dklen;
    return (int)out_len;
}
/* Read one "key=<digits>" parameter from a PHC string;
   -1 when absent or not a plain non-negative integer. */
static long long nx2_argon2_phc_param(const char *text,
                                      const char *key) {
    const char *at = strstr(text, key);
    if (!at) return -1;
    at += strlen(key);
    if (*at < '0' || *at > '9') return -1;
    long long value = 0;
    while (*at >= '0' && *at <= '9') {
        value = value * 10 + (*at - '0');
        if (value > 16777216) return value; /* over any cap */
        at++;
    }
    return value;
}
int nx2_argon2id_verify(long long pwd_len) {
    nx2_argon2_load();
    if (!nx2_argon2_verify_fn_ptr) return -NX2_ENOSYS;
    if (pwd_len < 0 || pwd_len > 4096 ||
        pwd_len > (long long)stage_len)
        return -EINVAL;
    size_t encoded_len = stage_len - (size_t)pwd_len;
    if (encoded_len == 0 || encoded_len > 1024)
        return -EINVAL;
    char *encoded = malloc(encoded_len + 1);
    if (!encoded) return -ENOMEM;
    memcpy(encoded, stage_buf + pwd_len, encoded_len);
    encoded[encoded_len] = 0;
    /* Fail closed before the library allocates from
       attacker-chosen PHC parameters: same caps as hash. */
    long long m_kib = nx2_argon2_phc_param(encoded, "m=");
    long long t_cost = nx2_argon2_phc_param(encoded, "t=");
    long long lanes = nx2_argon2_phc_param(encoded, "p=");
    if (strncmp(encoded, "$argon2id$", 10) != 0 ||
        memchr(encoded, 0, encoded_len) || m_kib < 8 ||
        m_kib > 1048576 || t_cost < 1 || t_cost > 10 ||
        lanes < 1 || lanes > 16) {
        free(encoded);
        return -EINVAL;
    }
    const unsigned char *pwd =
        stage_buf ? stage_buf : (const unsigned char *)"";
    int rc = nx2_argon2_verify_fn_ptr(encoded, pwd, (size_t)pwd_len);
    free(encoded);
    if (rc == 0) return 0;
    if (rc == -35) return 1; /* ARGON2_VERIFY_MISMATCH */
    return rc < 0 ? rc : -1000;
}
#endif /* __APPLE__ brotli/zstd/argon2 */
