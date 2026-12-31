# Library profile catalog — Phase 3 (27 Dec 2026)

Every `std/**/*.nx` module classified by brief stdlib order
(1 core, 2 CLI, 3 services, 4 data, 5 numeric, 6 C ABI/UI)
and support level. **Supported** = public API exercised by
in-tree suites/apps; **optional** = selectable backend or
platform module, import only when needed so CLI/embedded
binaries stay small; **experimental** = public but depth
not yet profile-verified; **internal** = implementation
detail, no compatibility commitment. Name coverage is not
depth: a module is supported only where executed behaviour
backs it (see STATUS.md Phase 3 evidence). One primary API
per common task: `std/nx/*` Python-named modules are the
primary surface for CLI/data tasks, base `std/*` for core
types/concurrency, `std/web/*` for services, `std/nui/*`
for UI. Legacy aliases remain but are not primary.

Counts by order/level: order1/experimental=7, order1/internal=18, order1/optional=3, order1/supported=76, order2/internal=1, order2/optional=1, order2/supported=27, order3/experimental=2, order3/internal=10, order3/optional=25, order3/supported=26, order4/internal=8, order4/optional=2, order4/supported=46, order5/optional=6, order5/supported=3, order6/internal=8, order6/optional=37. Total 306 modules.

## Order 1

| Module | Level |
|---|---|

| `std/arena.nx` | supported |
| `std/bit.nx` | supported |
| `std/bitset.nx` | supported |
| `std/btree.nx` | supported |
| `std/bytes_text.nx` | supported |
| `std/charts.nx` | experimental |
| `std/coverage.nx` | experimental |
| `std/cron.nx` | supported |
| `std/deflate_stream.nx` | internal |
| `std/encoding_gob_decode.nx` | internal |
| `std/endian.nx` | supported |
| `std/fast_hash.nx` | internal |
| `std/field_patch.nx` | supported |
| `std/fixed_array.nx` | supported |
| `std/fuzz.nx` | experimental |
| `std/generic.nx` | supported |
| `std/grammar.nx` | supported |
| `std/grammar_core.nx` | internal |
| `std/grammar_peg.nx` | internal |
| `std/graph.nx` | supported |
| `std/hashmap.nx` | supported |
| `std/heap.nx` | supported |
| `std/host.nx` | internal |
| `std/httptest.nx` | experimental |
| `std/image_codecs.nx` | experimental |
| `std/iter.nx` | supported |
| `std/jsonrpc.nx` | supported |
| `std/jwt.nx` | experimental |
| `std/math.nx` | supported |
| `std/mmap.nx` | optional |
| `std/numeric.nx` | supported |
| `std/nx/array.nx` | supported |
| `std/nx/bisect.nx` | supported |
| `std/nx/calendar.nx` | supported |
| `std/nx/collections.nx` | supported |
| `std/nx/dataclasses.nx` | supported |
| `std/nx/datetime.nx` | supported |
| `std/nx/decimal.nx` | supported |
| `std/nx/enum.nx` | supported |
| `std/nx/fractions.nx` | supported |
| `std/nx/functools.nx` | supported |
| `std/nx/heapq.nx` | supported |
| `std/nx/itertools.nx` | supported |
| `std/nx/math.nx` | supported |
| `std/nx/operator.nx` | supported |
| `std/nx/random.nx` | supported |
| `std/nx/re.nx` | supported |
| `std/nx/statistics.nx` | supported |
| `std/nx/string.nx` | supported |
| `std/nx/time.nx` | supported |
| `std/nx/typing.nx` | supported |
| `std/nx/unittest.nx` | supported |
| `std/nx/uuid.nx` | supported |
| `std/nx/weakref.nx` | supported |
| `std/oauth2.nx` | experimental |
| `std/option.nx` | supported |
| `std/outcome.nx` | supported |
| `std/parse.nx` | supported |
| `std/profile.nx` | optional |
| `std/regex_linear.nx` | supported |
| `std/regex_unicode.nx` | supported |
| `std/regex_unicode_core.nx` | internal |
| `std/regex_unicode_parse.nx` | internal |
| `std/regex_unicode_tables.nx` | internal |
| `std/regex_unicode_vm.nx` | internal |
| `std/result.nx` | supported |
| `std/result_int_combinators.nx` | supported |
| `std/scoped.nx` | supported |
| `std/search.nx` | supported |
| `std/set.nx` | supported |
| `std/sha256_hw.nx` | internal |
| `std/simd_text.nx` | supported |
| `std/slice.nx` | supported |
| `std/slog_attr.nx` | internal |
| `std/slotmap.nx` | supported |
| `std/soa.nx` | supported |
| `std/sort.nx` | supported |
| `std/sql_conn.nx` | internal |
| `std/sql_types.nx` | internal |
| `std/string.nx` | supported |
| `std/string_map.nx` | supported |
| `std/string_ops.nx` | supported |
| `std/strings.nx` | supported |
| `std/testing.nx` | supported |
| `std/testing_bench.nx` | supported |
| `std/testing_core.nx` | supported |
| `std/testing_fakes.nx` | supported |
| `std/testing_model.nx` | supported |
| `std/testing_property.nx` | supported |
| `std/text.nx` | supported |
| `std/trace_otlp.nx` | optional |
| `std/trace_propagation.nx` | internal |
| `std/trie.nx` | supported |
| `std/typed_arena.nx` | supported |
| `std/tz.nx` | supported |
| `std/unicode.nx` | supported |
| `std/unicode_bidi.nx` | supported |
| `std/unicode_bidi_tables.nx` | internal |
| `std/unicode_collate.nx` | supported |
| `std/unicode_collate_tables.nx` | internal |
| `std/unicode_tables.nx` | internal |
| `std/utf16.nx` | supported |
| `std/vector.nx` | supported |
| `std/worklist.nx` | supported |

## Order 2

| Module | Level |
|---|---|
| `std/atomic_write.nx` | supported |
| `std/cli.nx` | supported |
| `std/cli_core.nx` | internal |
| `std/context.nx` | supported |
| `std/fs.nx` | supported |
| `std/io.nx` | supported |
| `std/nx/argparse.nx` | supported |
| `std/nx/configparser.nx` | supported |
| `std/nx/difflib.nx` | supported |
| `std/nx/fnmatch.nx` | supported |
| `std/nx/gettext.nx` | supported |
| `std/nx/glob.nx` | supported |
| `std/nx/io.nx` | supported |
| `std/nx/locale.nx` | supported |
| `std/nx/logging.nx` | supported |
| `std/nx/os.nx` | supported |
| `std/nx/pathlib.nx` | supported |
| `std/nx/pprint.nx` | supported |
| `std/nx/shutil.nx` | supported |
| `std/nx/subprocess.nx` | supported |
| `std/nx/sys.nx` | supported |
| `std/nx/tempfile.nx` | supported |
| `std/nx/textwrap.nx` | supported |
| `std/path.nx` | supported |
| `std/slog.nx` | supported |
| `std/stream.nx` | supported |
| `std/walk.nx` | supported |
| `std/watch.nx` | supported |
| `std/web/context.nx` | optional |

## Order 3

| Module | Level |
|---|---|

| `std/async.nx` | supported |
| `std/barrier.nx` | supported |
| `std/context_async.nx` | supported |
| `std/dns.nx` | supported |
| `std/errgroup.nx` | supported |
| `std/grpc_depth.nx` | optional |
| `std/health.nx` | experimental |
| `std/http_depth2.nx` | supported |
| `std/http_depth2_core.nx` | internal |
| `std/http_depth2_state.nx` | internal |
| `std/mcp.nx` | supported |
| `std/metrics.nx` | optional |
| `std/nx/asyncio.nx` | supported |
| `std/nx/contextlib.nx` | supported |
| `std/nx/ftplib.nx` | supported |
| `std/nx/http_client.nx` | supported |
| `std/nx/http_server.nx` | supported |
| `std/nx/queue.nx` | supported |
| `std/nx/smtplib.nx` | supported |
| `std/nx/socket.nx` | supported |
| `std/nx/ssl.nx` | supported |
| `std/nx/threading.nx` | supported |
| `std/nx/urllib_parse.nx` | supported |
| `std/nx/urllib_request.nx` | supported |
| `std/nx/websockets.nx` | supported |
| `std/observability.nx` | optional |
| `std/otel_depth.nx` | optional |
| `std/otel_otlp.nx` | optional |
| `std/proto_depth.nx` | optional |
| `std/proto_gen.nx` | optional |
| `std/proto_gen_decode.nx` | internal |
| `std/proto_gen_schema.nx` | internal |
| `std/proto_gen_service.nx` | internal |
| `std/proto_wkt.nx` | optional |
| `std/sync.nx` | supported |
| `std/sync_go.nx` | supported |
| `std/task_scope.nx` | supported |
| `std/thread_job.nx` | supported |
| `std/threads.nx` | supported |
| `std/tls.nx` | optional |
| `std/tls_acme.nx` | experimental |
| `std/trace.nx` | optional |
| `std/url.nx` | supported |
| `std/web/data.nx` | optional |
| `std/web/grpc.nx` | optional |
| `std/web/hpack.nx` | internal |
| `std/web/http2.nx` | optional |
| `std/web/http2_client.nx` | optional |
| `std/web/http2_connection.nx` | internal |
| `std/web/http2_frames.nx` | internal |
| `std/web/http2_types.nx` | internal |
| `std/web/http_depth.nx` | optional |
| `std/web/http_parse.nx` | internal |
| `std/web/jobs.nx` | optional |
| `std/web/mysql.nx` | optional |
| `std/web/observability.nx` | optional |
| `std/web/pprof.nx` | optional |
| `std/web/protobuf.nx` | optional |
| `std/web/router.nx` | optional |
| `std/web/server.nx` | optional |
| `std/web/supervisor.nx` | optional |
| `std/web/task.nx` | optional |
| `std/web/web.nx` | optional |

## Order 4

| Module | Level |
|---|---|

| `std/cbor.nx` | supported |
| `std/compress.nx` | supported |
| `std/encoding.nx` | supported |
| `std/encoding_ascii.nx` | supported |
| `std/encoding_gob.nx` | supported |
| `std/encoding_json.nx` | supported |
| `std/encoding_multipart.nx` | supported |
| `std/encoding_text.nx` | supported |
| `std/json_codec.nx` | supported |
| `std/msgpack.nx` | supported |
| `std/nx/aes.nx` | supported |
| `std/nx/aes_core.nx` | internal |
| `std/nx/base64.nx` | supported |
| `std/nx/bignum.nx` | supported |
| `std/nx/bz2.nx` | supported |
| `std/nx/chacha.nx` | supported |
| `std/nx/common.nx` | internal |
| `std/nx/common2.nx` | internal |
| `std/nx/crypto_hash.nx` | supported |
| `std/nx/crypto_rng.nx` | supported |
| `std/nx/csv.nx` | supported |
| `std/nx/ctypes.nx` | supported |
| `std/nx/der.nx` | supported |
| `std/nx/ecdsa.nx` | supported |
| `std/nx/ed25519.nx` | supported |
| `std/nx/email.nx` | supported |
| `std/nx/fernet.nx` | supported |
| `std/nx/gzip.nx` | supported |
| `std/nx/hashlib.nx` | supported |
| `std/nx/hkdf.nx` | supported |
| `std/nx/hmac.nx` | supported |
| `std/nx/html.nx` | supported |
| `std/nx/http_common.nx` | internal |
| `std/nx/json.nx` | supported |
| `std/nx/lzma.nx` | supported |
| `std/nx/pickle.nx` | supported |
| `std/nx/png.nx` | supported |
| `std/nx/rsa.nx` | supported |
| `std/nx/seam.nx` | internal |
| `std/nx/secrets.nx` | supported |
| `std/nx/sqlite3.nx` | supported |
| `std/nx/struct.nx` | supported |
| `std/nx/tarfile.nx` | supported |
| `std/nx/tomllib.nx` | supported |
| `std/nx/x25519.nx` | supported |
| `std/nx/x509.nx` | supported |
| `std/nx/x509_issue.nx` | supported |
| `std/nx/xml.nx` | supported |
| `std/nx/zipfile.nx` | supported |
| `std/nx/zlib.nx` | supported |
| `std/sql.nx` | optional |
| `std/sql_migrate.nx` | optional |
| `std/yaml.nx` | supported |
| `std/yaml_core.nx` | internal |
| `std/yaml_parse.nx` | internal |
| `std/yaml_scalar.nx` | internal |

## Order 5

| Module | Level |
|---|---|
| `std/bigmath.nx` | optional |
| `std/blas.nx` | optional |
| `std/cpu.nx` | optional |
| `std/f16.nx` | supported |
| `std/int128.nx` | supported |
| `std/fft.nx` | optional |
| `std/nx/ct.nx` | supported |
| `std/simd.nx` | optional |
| `std/simd_hw.nx` | optional |

## Order 6

| Module | Level |
|---|---|
| `std/ansi.nx` | optional |
| `std/binfmt.nx` | optional |
| `std/binfmt_pe.nx` | optional |
| `std/ansi_utf8.nx` | internal |
| `std/ansi_width.nx` | internal |
| `std/cinterop.nx` | optional |
| `std/nui/basics.nx` | optional |
| `std/nui/charts.nx` | optional |
| `std/nui/chrome.nx` | optional |
| `std/nui/code.nx` | optional |
| `std/nui/complete.nx` | optional |
| `std/nui/complete2.nx` | optional |
| `std/nui/complete3.nx` | optional |
| `std/nui/conversation.nx` | optional |
| `std/nui/core.nx` | optional |
| `std/nui/creative.nx` | optional |
| `std/nui/data.nx` | optional |
| `std/nui/devtools.nx` | optional |
| `std/nui/font.nx` | optional |
| `std/nui/glyphs.nx` | optional |
| `std/nui/gpu.nx` | optional |
| `std/nui/inputs.nx` | optional |
| `std/nui/navigation.nx` | optional |
| `std/nui/nui.nx` | optional |
| `std/nui/osdepth.nx` | optional |
| `std/nui/overlays.nx` | optional |
| `std/nui/planning.nx` | optional |
| `std/nui/platform_mac.nx` | optional |
| `std/nui/platform_win.nx` | optional |
| `std/nui/platform_x11.nx` | optional |
| `std/nui/render.nx` | optional |
| `std/nui/textshape.nx` | optional |
| `std/nui/theme.nx` | optional |
| `std/nui/util.nx` | optional |
| `std/pty.nx` | optional |
| `std/terminal.nx` | optional |
| `std/terminal_input.nx` | internal |
| `std/terminal_screen.nx` | internal |
| `std/tui.nx` | optional |
| `std/tui_text.nx` | internal |
| `std/tui_widget.nx` | internal |
| `std/ui_host.nx` | optional |
| `std/vt.nx` | optional |
| `std/vt_charset.nx` | internal |
| `std/vt_emulator.nx` | internal |

