# Documented LLVM selection order (0.74 hardening): prefer the
# documented backends 19.1 then 17, then the measured fallback 20.1.
# Never silently pick an unmeasured newer LLVM (23.1 was previously
# selected by ldconfig cache order). User-local restore at
# ~/workspace/llvm-local/root (apt .deb extraction, no sudo) is
# checked after the system cache, with an rpath so the driver runs
# without LD_LIBRARY_PATH. Override with LLVM_LIB=... or
# LLVM_VERSION=19.1|17|20.1.
LLVM_VERSION ?=
LLVM_LIB ?= $(shell \
  local=$(HOME)/workspace/llvm-local/root/usr/lib/x86_64-linux-gnu; \
  for v in $(if $(LLVM_VERSION),$(LLVM_VERSION),19.1 17 20.1); do \
    if [ "$$v" = 17 ]; then f=libLLVM-17.so.1; else f=libLLVM.so.$$v; fi; \
    if ldconfig -p 2>/dev/null | grep -q "^[[:space:]]*$$f "; then \
      echo "-l:$$f"; exit 0; fi; \
    if [ -f "$$local/$$f" ]; then \
      echo "-L$$local -Wl,-rpath,$$local -l:$$f"; exit 0; fi; \
  done)
# Lazy libLLVM (0.122 tranche B): drivers no longer link
# libLLVM (no DT_NEEDED), so check/--help/frontend errors
# never map it; src/backend.c dlopens it on first backend
# use. The build-time selection above is therefore turned
# into an embedded soname plus the RUNPATH dlopen needs
# to find a user-local tree, instead of a -l flag.
# LLVM_LIB keeps its old meaning as the selection input
# (and stays defined for anything that inspects it);
# LLVM_LINK is what driver link lines use. An empty
# selection no longer fails the link: the driver builds,
# check-only use works, and backend modes fail at load
# time with the names tried (NIX_LLVM_LIB overrides).
UNAME_S := $(shell uname -s)
ifeq ($(UNAME_S),Darwin)
# macOS (item 24): ldconfig/.so selection above finds nothing;
# probe Homebrew's versioned llvm formulae in the same
# measured order (19, then 17, then 20). LLVM_LIB=... and
# NIX_LLVM_LIB still override.
ifeq ($(LLVM_LIB),)
LLVM_LIB := $(shell for v in $(if $(LLVM_VERSION),$(LLVM_VERSION),19 17 20); do \
  case $$v in 19.1) v=19;; 20.1) v=20;; esac; \
  for d in /opt/homebrew/opt/llvm@$$v /usr/local/opt/llvm@$$v; do \
    if [ -f "$$d/lib/libLLVM.dylib" ]; then echo "$$d/lib/libLLVM.dylib"; exit 0; fi; \
  done; done)
endif
endif
LLVM_SONAME := $(shell echo '$(LLVM_LIB)' | awk '{for(i=1;i<=NF;i++){if($$i ~ /^-l:/){sub(/^-l:/,"",$$i);print $$i;exit} if($$i ~ /\.(so|dylib)/){n=split($$i,p,"/");print p[n];exit}}}')
LLVM_RPATH := $(shell echo '$(LLVM_LIB)' | awk '{for(i=1;i<=NF;i++){if($$i ~ /^-Wl,-rpath,/){print $$i;exit} if($$i ~ /^-L/){sub(/^-L/,"",$$i);print "-Wl,-rpath," $$i;exit} if($$i ~ /\.(so|dylib)/ && $$i ~ /\//){sub(/\/[^\/]*$$/,"",$$i);print "-Wl,-rpath," $$i;exit}}}')
ifeq ($(LLVM_SONAME),)
$(warning no libLLVM selected; backend modes will try fallback sonames and NIX_LLVM_LIB at run time)
endif
ifeq ($(UNAME_S),Linux)
LLVM_DL_LIBS := -ldl -pthread
else ifeq ($(UNAME_S),Darwin)
LLVM_DL_LIBS := -pthread
else
LLVM_DL_LIBS :=
endif
LLVM_LINK := -DNIX_LLVM_SONAME='"$(LLVM_SONAME)"' $(LLVM_RPATH) $(LLVM_DL_LIBS)
# macOS host services use CommonCrypto; -lcrypto is Linux-only.
ifeq ($(UNAME_S),Darwin)
HOST_CRYPTO_LIBS :=
else
HOST_CRYPTO_LIBS := -lcrypto
endif
CFLAGS ?= -O2 -g -std=c17 -Wall -Wextra -Wpedantic
# The C frontend is distributed separately. Reuse an installed seed
# by passing C_SEED=/absolute/path/to/nixc on the make command line.
.DEFAULT_GOAL := nxc-self
C_SEED_DIR ?= ../nox-c-seed
.PHONY: check-c-seed
nixc: check-c-seed
ifeq ($(strip $(C_SEED)),)
	$(MAKE) -C "$(C_SEED_DIR)" nixc
	@cmp -s "$(C_SEED_DIR)/nixc" "$@" || cp "$(C_SEED_DIR)/nixc" "$@"
else
	@test -x "$(C_SEED)"
	@cmp -s "$(C_SEED)" "$@" || cp "$(C_SEED)" "$@"
endif
# Relink drivers when the selected backend or toolchain changes.
.PHONY: FORCE_NIX_CONFIG
.nix-build-config: FORCE_NIX_CONFIG
	@set -e; tmp=$$(mktemp .nix-config.XXXXXX); trap 'rm -f "$$tmp"' EXIT; \
	printf '%s\n' '$(CC)' '$(CFLAGS)' '$(LLVM_LINK)' > "$$tmp"; \
	cmp -s "$$tmp" "$@" || mv "$$tmp" "$@"
nxc nxc-hybrid nxc-self ir-object: .nix-build-config
test: test-projects test-std nixc ir-object nxc nxc-hybrid nxc-self standalone std/host.o std/nx_host.o nx-registry
	python3 tests/test.py
	python3 tests/test_core2.py
	python3 tests/adversarial.py
	python3 tests/semantics.py
	python3 tests/panic.py
	python3 tests/abi.py
	python3 tests/cross.py
	python3 tests/libc.py
	python3 tests/alloc_race.py
	python3 tests/phase1_stabilization.py
	python3 tests/phase2_conformance.py
	python3 tests/phase3_profiles.py
	python3 tests/phase4_tooling.py
	python3 tests/phase5_regressions.py
	python3 tests/modules.py
	python3 tests/tooling.py
	python3 tests/compile_cache.py
	python3 tests/incremental.py
	python3 tests/item12_property.py
	python3 tests/item12_model.py
	python3 tests/item12_diff_mutation.py
	python3 tests/item13a_collections.py
	python3 tests/item13a_slot_btree.py
	python3 tests/item13a_combinators_iter.py
	python3 tests/item13a_atomic_tz.py
	python3 tests/item13a_cli.py
	python3 tests/item13b_slice_sort_bytes.py
	python3 tests/item13b_path_url_watch_walk.py
	python3 tests/item13b_sync_arena.py
	python3 tests/item13b_json_yaml.py
	python3 tests/item13b_cron_grammar.py
	python3 tests/item13c_regex_unicode.py
	python3 tests/item13c_http_depth.py
	python3 tests/item13c_terminal.py
	python3 tests/item13c_mcp.py
	python3 tests/item13d_apps.py
	python3 tests/item13d_libs.py
	python3 tests/item13d_proto.py
	python3 tests/item13d_ui_pty.py
	python3 tests/item14_scope.py
	python3 tests/item14_derive.py
	python3 tests/item15_asm_simd.py
	python3 tests/item15_kernels.py
	python3 tests/item15_sha256.py
	python3 tests/item15_f16_int128.py
	python3 tests/item15_binfmt.py
	python3 tests/item15_blas.py
	python3 tests/item16_wasm.py
	python3 tests/item17_transpiler.py
	python3 tests/item18_driver.py
	python3 tests/item19_targets.py
	python3 tests/item19_embedded.py
	python3 tests/item20_safety.py
	python3 tests/item20_wcet.py
	python3 tests/item21_spirv_gen.py
	python3 tests/item21_compute.py
	python3 tests/item21_graphics.py
	python3 tests/item21_integration.py
	python3 tests/item22_defcache.py
	python3 tests/perf_specialize.py
	python3 tests/perf_range_fill.py
	python3 tests/perf_units.py
	python3 tests/item24_macos.py
	python3 tests/item25a_f2.py
	python3 tests/item25b_checker.py
	python3 tests/item25c_cache.py
	python3 tests/item25d_codegen.py
	python3 tests/item25e_targets.py
	python3 tests/item25f_stdtools.py
	python3 tests/must_use_result.py
	python3 tests/bounds_elim.py
	python3 tests/item9_bounds.py
	python3 tests/item9_hash.py
	python3 tests/item9_bench.py
	python3 tests/p1_compiler.py
	python3 tests/p1_collections.py
	python3 tests/p1_runtime.py
	python3 tests/p1_crypto_png.py
	python3 tests/p2_sort.py
	python3 tests/p3_json.py
	python3 tests/p3_sort.py
	python3 tests/p3_compiler.py
	python3 tests/p2_runtime.py
	python3 tests/p2_crypto_png.py
	python3 tests/p2_compiler.py
	python3 tests/platforms.py
	python3 tests/release.py
	python3 tests/strings.py
	python3 tests/views_arena.py
	python3 tests/unicode_stream.py
	python3 tests/unicode_collate_json.py
	python3 tests/p3_unicode.py
	python3 tests/p4_sort_stringmap.py
	python3 tests/p4_runtime.py
	python3 tests/p4_crypto_inflate.py
	python3 tests/p4_platform.py
	python3 tests/p5_compiler.py
	python3 tests/p5_strings.py
	python3 tests/p5_stdlib.py
	python3 tests/p5_tooling.py
	python3 tests/p5_runtime.py
	python3 tests/item28c_tsan_select.py
	python3 tests/item28d_library_audit.py
	python3 tests/item28e_tools_targets.py
	python3 tests/item28f_formal.py
	python3 tests/item28g_security.py
	python3 tests/item29_module_private.py
	python3 tests/item29_checkpoint.py
	python3 tests/item29_ir_inspection.py
	python3 tests/item29_tls_acme.py
	python3 tests/item29_targets_matrix.py
	python3 tests/item29_security_closure.py
	python3 tests/p6_seam.py
	python3 tests/p6_numeric.py
	python3 tests/p6_tooling.py
	python3 tests/p6_image_lang.py
	python3 tests/python_print.py
	python3 tests/literals.py
	python3 tests/rename_nx.py
	python3 tests/closures.py
	python3 tests/async.py
	python3 tests/concurrency.py
	python3 tests/send_sync.py
	python3 tests/stdlib_nx.py
	python3 tests/stdlib_nx2.py
	python3 tests/stdlib_nx3.py
	python3 tests/crypto_depth.py
	python3 tests/nui.py
	python3 tests/web.py
	python3 tests/web_backend.py
	python3 tests/web_jobs.py
	python3 tests/web_single.py
	python3 tests/registry.py
	python3 tests/http2_grpc.py
	python3 tests/http_depth.py
	python3 tests/profile.py
	python3 tests/context_concurrency.py
	python3 tests/mysql.py
	python3 tests/database_sql.py
	python3 tests/encoding.py
	python3 tests/tls.py
	python3 tests/observability.py
	python3 tests/testing.py
	python3 tests/tooling_parity.py
	python3 tests/ecosystem.py
	python3 tests/docs_examples.py
	python3 tests/kernel.py
	python3 tests/cinterop.py
	python3 tests/formal_ownership.py
	python3 tests/formal_compiler.py
	python3 tests/formal_expansion.py
	@set -e; temp=$$(mktemp -d); trap 'rm -rf "$$temp"' EXIT; \
	python3 tests/fuzz_compiler.py fuzz --tree . --out "$$temp/fuzz" --seed-inputs 300 --self-inputs 60; \
	python3 tests/fuzz_compiler.py diff --tree . --out "$$temp/diff" --programs 200 --executed 20
	python3 tests/checked_arithmetic.py
	python3 tests/stability.py
	python3 tests/ci.py
	python3 tests/guard_budgets.py
	python3 tests/ir_buffer.py
	python3 tests/structure.py
	python3 tests/building_docs.py
	python3 tests/effects_item11.py
	python3 tests/item10_checker.py
	python3 tests/testing_fakes_item11.py
	python3 tests/vector_versioning.py
	python3 tests/map_model.py
	python3 tests/record_scale.py
clean:
	rm -f .nix-build-config nx-registry ir-object nx-native bootstrap/native.o std/host.o std/nx_host.o nx-pkg nx-imports std/audit.o std/threads.o nxc-recovered baremetal/self.elf baremetal/self.o baremetal/self-start.o nxir nxc-next nxc-self bootstrap/stage2.o nixc nxc nxc-hybrid bootstrap/hybrid.o bootstrap/rules.o bootstrap/parser.o bootstrap/lexer.o bootstrap/driver.o tokenizer expression mini ir-object baremetal/kernel.elf baremetal/kernel.o baremetal/start.o
# Item 8: verdict-cached / changed-path-selected suite runs.
# `make test` above remains the authoritative gate; these are
# labelled helpers (tools/test_select.py).
.PHONY: test-cached test-affected
test-cached:
	python3 tools/test_select.py
test-affected:
	python3 tools/test_select.py --changed $(CHANGED)
.PHONY: test clean release
# Deterministic release archive (P2 item 2): sorted entries, fixed
# timestamps/modes; see release.py. GATES records gate evidence, e.g.
# make release GATES="6941 PASS".
GATES ?= unrecorded
release:
	python3 release.py --gates "$(GATES)"
# Regenerate shipped locks + compiler pins after a version bump
# (0.74: stale locks previously surfaced mid-gate).
.PHONY: relock
relock:
	python3 tools/relock.py
.PHONY: test-projects
test-projects: nixc nx-native nx-pkg nx-imports nxc nxc-hybrid nxc-self standalone
	python3 tests/projects.py
	python3 tests/separate.py
	python3 tests/packages.py
	python3 tests/native.py
	python3 tests/ownership.py
	python3 tests/valen_group.py
.PHONY: test-std
test-std: nxc nxc-hybrid nxc-self standalone
	python3 tests/stdlib.py

tokenizer: nixc bootstrap/tokenizer.nx std/io.nx std/result.nx std/text.nx
	./nixc build bootstrap/tokenizer.nx -o tokenizer

expression: nixc bootstrap/expression.nx std/text.nx
	./nixc build bootstrap/expression.nx -o expression

mini: nixc bootstrap/mini.nx bootstrap/frontend.nx bootstrap/frontend_core.nx bootstrap/frontend_division.nx bootstrap/frontend_types.nx bootstrap/frontend_instances.nx bootstrap/frontend_sendsync.nx bootstrap/frontend_records.nx bootstrap/frontend_ownership.nx bootstrap/frontend_expr.nx bootstrap/frontend_cinterop.nx bootstrap/frontend_literal.nx bootstrap/frontend_closure.nx bootstrap/frontend_print.nx bootstrap/frontend_vector.nx bootstrap/frontend_bounds.nx bootstrap/frontend_fill.nx bootstrap/frontend_stmt.nx bootstrap/frontend_pattern.nx bootstrap/frontend_program.nx bootstrap/diag.nx bootstrap/tables.nx bootstrap/tables_b.nx std/text.nx std/result.nx bootstrap/rules.nx bootstrap/parser.nx bootstrap/lexer.nx bootstrap/runtime.nx
	./nixc build bootstrap/mini.nx -o mini

ir-object: bootstrap/bridge.c bootstrap/bridge_direct_link.inc bootstrap/tiny_backend.inc bootstrap/libc_link.c bootstrap/libc_link.h src/backend.c src/backend.h
	$(CC) $(CFLAGS) -DIR_OBJECT_MAIN bootstrap/bridge.c bootstrap/libc_link.c src/backend.c $(LLVM_LINK) -o $@

.PHONY: baremetal
baremetal: baremetal/kernel.elf
baremetal/kernel.elf: nixc baremetal/kernel.nx baremetal/start.S baremetal/image.ld
	./nixc obj baremetal/kernel.nx --freestanding --target x86_64 -O0 -o baremetal/kernel.o
	$(CC) -m64 -c baremetal/start.S -o baremetal/start.o
	$(LD) -T baremetal/image.ld -o $@ baremetal/start.o baremetal/kernel.o

bootstrap/driver.o: nixc bootstrap/driver.nx bootstrap/frontend.nx bootstrap/frontend_core.nx bootstrap/frontend_division.nx bootstrap/frontend_types.nx bootstrap/frontend_instances.nx bootstrap/frontend_sendsync.nx bootstrap/frontend_records.nx bootstrap/frontend_ownership.nx bootstrap/frontend_expr.nx bootstrap/frontend_cinterop.nx bootstrap/frontend_literal.nx bootstrap/frontend_closure.nx bootstrap/frontend_print.nx bootstrap/frontend_vector.nx bootstrap/frontend_bounds.nx bootstrap/frontend_fill.nx bootstrap/frontend_stmt.nx bootstrap/frontend_pattern.nx bootstrap/frontend_program.nx bootstrap/diag.nx bootstrap/tables.nx bootstrap/tables_b.nx std/text.nx std/result.nx bootstrap/rules.nx bootstrap/commands.nx bootstrap/parser.nx bootstrap/lexer.nx bootstrap/runtime.nx
	./nixc obj bootstrap/driver.nx -o $@
nxc: bootstrap/driver.o bootstrap/bridge.c bootstrap/bridge_direct_link.inc bootstrap/tiny_backend.inc bootstrap/libc_link.c bootstrap/libc_link.h src/backend.h src/backend.c
	$(CC) $(CFLAGS) bootstrap/driver.o bootstrap/bridge.c bootstrap/libc_link.c src/backend.c $(LLVM_LINK) -o $@

bootstrap/rules.o: nxc bootstrap/rules.nx
	rm -f $@
	./nxc lib bootstrap/rules.nx -o $@

bootstrap/hybrid.o: nixc bootstrap/hybrid.nx bootstrap/rules_bridge.nx bootstrap/frontend.nx bootstrap/frontend_core.nx bootstrap/frontend_division.nx bootstrap/frontend_types.nx bootstrap/frontend_instances.nx bootstrap/frontend_sendsync.nx bootstrap/frontend_records.nx bootstrap/frontend_ownership.nx bootstrap/frontend_expr.nx bootstrap/frontend_cinterop.nx bootstrap/frontend_literal.nx bootstrap/frontend_closure.nx bootstrap/frontend_print.nx bootstrap/frontend_vector.nx bootstrap/frontend_bounds.nx bootstrap/frontend_fill.nx bootstrap/frontend_stmt.nx bootstrap/frontend_pattern.nx bootstrap/frontend_program.nx bootstrap/diag.nx bootstrap/tables.nx bootstrap/tables_b.nx bootstrap/commands.nx std/text.nx std/result.nx bootstrap/parser_bridge.nx bootstrap/lexer_bridge.nx bootstrap/runtime.nx
	./nixc obj bootstrap/hybrid.nx -o $@

nxc-hybrid: bootstrap/hybrid.o bootstrap/rules.o bootstrap/parser.o bootstrap/lexer.o bootstrap/bridge.c bootstrap/bridge_direct_link.inc bootstrap/tiny_backend.inc bootstrap/libc_link.c bootstrap/libc_link.h src/backend.h src/backend.c
	$(CC) $(CFLAGS) bootstrap/hybrid.o bootstrap/rules.o bootstrap/parser.o bootstrap/lexer.o bootstrap/bridge.c bootstrap/libc_link.c src/backend.c $(LLVM_LINK) -o $@

.PHONY: bootstrap-check
bootstrap-check: nxc-hybrid
	@set -e; temp=$$(mktemp -d); trap 'rm -f "$$temp/rules.o" "$$temp/lexer.o" "$$temp/parser.o"; rmdir "$$temp"' EXIT; \
	./nxc-hybrid lib bootstrap/rules.nx -o "$$temp/rules.o"; \
	cmp bootstrap/rules.o "$$temp/rules.o"; \
	./nxc-hybrid lib bootstrap/lexer.nx -o "$$temp/lexer.o"; \
	cmp bootstrap/lexer.o "$$temp/lexer.o"; \
	./nxc-hybrid lib bootstrap/parser.nx -o "$$temp/parser.o"; \
	cmp bootstrap/parser.o "$$temp/parser.o"; echo "Rebuilt compiler rules, parser and lexer are byte-identical"

bootstrap/lexer.o: nxc bootstrap/lexer.nx
	rm -f $@
	./nxc lib bootstrap/lexer.nx -o $@

bootstrap/parser.o: nxc bootstrap/parser.nx
	rm -f $@
	./nxc lib bootstrap/parser.nx -o $@

bootstrap/stage2.o: nxc-hybrid compiler.nx bootstrap/frontend.nx bootstrap/frontend_core.nx bootstrap/frontend_division.nx bootstrap/frontend_types.nx bootstrap/frontend_instances.nx bootstrap/frontend_sendsync.nx bootstrap/frontend_records.nx bootstrap/frontend_ownership.nx bootstrap/frontend_expr.nx bootstrap/frontend_cinterop.nx bootstrap/frontend_literal.nx bootstrap/frontend_closure.nx bootstrap/frontend_print.nx bootstrap/frontend_vector.nx bootstrap/frontend_bounds.nx bootstrap/frontend_fill.nx bootstrap/frontend_stmt.nx bootstrap/frontend_pattern.nx bootstrap/frontend_program.nx bootstrap/diag.nx bootstrap/tables.nx bootstrap/tables_b.nx bootstrap/commands.nx bootstrap/parser.nx bootstrap/lexer.nx bootstrap/rules.nx bootstrap/runtime.nx std/text.nx std/result.nx
	rm -f $@
	./nxc-hybrid obj compiler.nx -o $@

nxc-self: bootstrap/stage2.o bootstrap/bridge.c bootstrap/bridge_direct_link.inc bootstrap/tiny_backend.inc bootstrap/libc_link.c bootstrap/libc_link.h src/backend.h src/backend.c
	$(CC) $(CFLAGS) bootstrap/stage2.o bootstrap/bridge.c bootstrap/libc_link.c src/backend.c $(LLVM_LINK) -o $@

.PHONY: selfhost-check
selfhost-check: bootstrap-check nxc-self
	@set -e; temp=$$(mktemp -d); trap 'rm -rf "$$temp"' EXIT; \
	./nxc-self obj compiler.nx -o "$$temp/stage3.o"; \
	cmp bootstrap/stage2.o "$$temp/stage3.o"; \
	$(CC) $(CFLAGS) "$$temp/stage3.o" bootstrap/bridge.c bootstrap/libc_link.c src/backend.c $(LLVM_LINK) -o "$$temp/stage3"; \
	"$$temp/stage3" build examples/mini_records.nx -o "$$temp/sample"; \
	"$$temp/sample" > "$$temp/got"; printf 'sample\n42\n2\n' > "$$temp/expected"; \
	cmp "$$temp/expected" "$$temp/got"; echo "Stage 2 and 3 compiler objects are byte-identical. Stage 3 sample passed."

# Use an existing Nox compiler without invoking the C frontend. The seed
# may embed an older runtime, so compare two generations built by new code.
SEED ?= ./nxc-self
.PHONY: upgrade
upgrade: std/threads.o std/audit.o
	@set -eu; tmp=$$(mktemp -d ./upgrade.XXXXXX); trap 'rm -rf "$$tmp"' EXIT; \
	compiler="$(SEED)"; \
	for stage in 1 2 3; do \
	    "$$compiler" obj compiler.nx -o "$$tmp/$$stage.o"; \
	    $(CC) $(CFLAGS) "$$tmp/$$stage.o" bootstrap/bridge.c bootstrap/libc_link.c src/backend.c $(LLVM_LINK) -o "$$tmp/driver$$stage"; \
	    compiler="$$tmp/driver$$stage"; \
	done; \
	cmp "$$tmp/2.o" "$$tmp/3.o"; \
	"$$compiler" build examples/mini_loans.nx -o "$$tmp/check"; \
	"$$tmp/check" > "$$tmp/result"; printf '42\n42\n' > "$$tmp/expected"; \
	cmp "$$tmp/result" "$$tmp/expected"; \
	mv -f "$$compiler" ./nxc-next; ./nxc-next --version

# Accept an installed driver as the only compiler input. The emitted
# standalone frontend is linked by the seed with the system toolchain.
.PHONY: standalone
standalone: $(SEED)
	@set -eu; tmp=$$(mktemp -d ./nxir.XXXXXX); trap 'rm -rf "$$tmp"' EXIT; \
	"$(SEED)" build nxir.nx -o "$$tmp/nxir"; \
	"$$tmp/nxir" nxir.nx > "$$tmp/self.ll"; \
	"$(SEED)" ir nxir.nx > "$$tmp/seed.ll"; \
	cmp "$$tmp/seed.ll" "$$tmp/self.ll"; \
	mv -f "$$tmp/nxir" ./nxir; ./nxir --version

# Recover the full driver from a standalone IR emitter, including the
# previous release's emitter. No C frontend or installed driver required.
IR_SEED ?= ./nxir
.PHONY: recover baremetal-self
recover: ir-object std/threads.o std/audit.o
	@set -eu; tmp=$$(mktemp -d ./recover.XXXXXX); trap 'rm -rf "$$tmp"' EXIT; \
	"$(IR_SEED)" compiler.nx > "$$tmp/seed.ll"; \
	./ir-object "$$tmp/seed.ll" "$$tmp/1.o"; \
	for stage in 1 2 3; do \
	    $(CC) $(CFLAGS) "$$tmp/$$stage.o" bootstrap/bridge.c bootstrap/libc_link.c src/backend.c $(LLVM_LINK) -o "$$tmp/driver"; \
	    if [ "$$stage" -lt 3 ]; then "$$tmp/driver" obj compiler.nx -o "$$tmp/$$((stage+1)).o"; fi; \
	done; \
	cmp "$$tmp/2.o" "$$tmp/3.o"; \
	"$$tmp/driver" obj baremetal/kernel.nx --freestanding -o "$$tmp/kernel.o"; \
	test -z "$$(nm -u "$$tmp/kernel.o")"; \
	mv -f "$$tmp/driver" ./nxc-recovered; ./nxc-recovered --version

baremetal-self: baremetal/self.elf
baremetal/self.elf: $(SEED) baremetal/kernel.nx baremetal/start.S baremetal/image.ld
	rm -f baremetal/self.o
	"$(SEED)" obj baremetal/kernel.nx --freestanding --target x86_64 -O0 -o baremetal/self.o
	$(CC) -m64 -c baremetal/start.S -o baremetal/self-start.o
	$(LD) -T baremetal/image.ld -o $@ baremetal/self-start.o baremetal/self.o

# This object is linked into user programs, so keep compiler-only
# sanitizer flags out of it. The driver finds it relative to itself.
nxc nxc-hybrid nxc-self: | std/threads.o std/audit.o
std/threads.o: std/threads.c
	$(CC) -O2 -std=c17 -Wall -Wextra -Wpedantic -fPIC -ffunction-sections -fdata-sections -pthread -c $< -o $@
std/audit.o: std/audit.c std/allocator.h
	$(CC) -O2 -std=c17 -Wall -Wextra -Wpedantic -fPIC -ffunction-sections -fdata-sections -pthread -c $< -o $@

nx-imports: nxc-self project_imports.nx bootstrap/lexer.nx project_interface.nx
	rm -f $@
	./nxc-self build project_imports.nx -o $@

.PHONY: nx-tools
nx-tools: nx-native nx-pkg nx-imports ir-object

nx-pkg: nxc-self project_metadata.nx project_package.nx bootstrap/lexer.nx
	rm -f $@
	./nxc-self build project_package.nx -o $@

# Package registry server (0.82): pure Nox on std/web, built as a
# normal nx project so std staging and seam linking stay identical
# to user programs. Serve with ./nx-registry --port N --data DIR
# or `nx registry-serve`. Local proof; no public registry/domain.
nx-registry: nxc-self nx-pkg nx-imports projects/registry-server/main.nx projects/registry-server/nix.toml projects/registry-server/nix.lock std/nx_host.o
	cd projects/registry-server && ../../nx build --locked
	cp projects/registry-server/build/registry-server $@

# User-local dev headers (sqlite3/lzma) restored under
# ~/workspace/llvm-local/root when system -dev packages are absent
# (VM restart wipes them; 0.74 hardening).
LOCAL_INC := $(if $(wildcard $(HOME)/workspace/llvm-local/root/usr/include/sqlite3.h),-I$(HOME)/workspace/llvm-local/root/usr/include,)
LOCAL_LIB := $(if $(wildcard $(HOME)/workspace/llvm-local/root/usr/lib/x86_64-linux-gnu/libsqlite3.so),-L$(HOME)/workspace/llvm-local/root/usr/lib/x86_64-linux-gnu,)
std/host.o: std/host.c std/host/float.inc std/host/float2.inc
	$(CC) -std=c17 -O2 -Wall -Wextra -Wpedantic -ffunction-sections -fdata-sections $(LOCAL_INC) -c $< -o $@
std/nx_host.o: std/nx_host.c std/nx_host/common.inc std/nx_host/profile_core.inc std/nx_host/profile_kinds.inc std/nx_host/cinterop.inc std/nx_host/win_sockets.inc std/nx_host/win_reactor_stubs.inc std/nx_host/win_threads_fs.inc std/nx_host/posix_sockets.inc std/nx_host/posix_reactor_ssl.inc std/nx_host/posix_tls_x509.inc std/nx_host/posix_sqlite_compression.inc std/nx_host/posix_subprocess_threads.inc std/nx_host/posix_fs.inc std/nx_host/posix_async_core.inc std/nx_host/posix_async_core2.inc std/nx_host/posix_async_spawn.inc std/nx_host/posix_async_sched.inc std/nx_host/posix_fs_async.inc
	$(CC) -std=c17 -O2 -Wall -Wextra -Wpedantic -ffunction-sections -fdata-sections -pthread $(LOCAL_INC) -c $< -o $@

nx-native: nxc-self project_native.nx project_metadata.nx bootstrap/lexer.nx std/host.o std/host.nx std/fs.nx std/outcome.nx std/option.nx std/text.nx project_interface.nx project_units.nx
	rm -f bootstrap/native.o
	./nxc-self obj project_native.nx -o bootstrap/native.o
	$(CC) bootstrap/native.o std/host.o $(HOST_CRYPTO_LIBS) -lm -o $@

# Item 23: native Windows compiler build (mingw cross-compile).
# Produces dist-windows/ with nxc-self.exe + Windows
# runtime objects. The driver loads libLLVM.dll at runtime
# (place it beside the exe or set NIX_LLVM_LIB); check/ir work
# without it, build/obj need it. MSVC is not claimed.
MINGW_CC ?= x86_64-w64-mingw32-gcc
.PHONY: windows-driver
windows-driver: nxc-self
	mkdir -p dist-windows/std
	./nxc-self obj compiler.nx --target windows -o dist-windows/stage2-windows.o
	$(MINGW_CC) $(CFLAGS) -static -Wl,--no-insert-timestamp -DNIX_LLVM_SONAME='""' dist-windows/stage2-windows.o bootstrap/bridge.c bootstrap/libc_link.c src/backend.c -o dist-windows/nxc-self.exe
	$(MINGW_CC) -O2 -std=c17 -Wall -Wextra -Wpedantic -ffunction-sections -fdata-sections -c std/threads.c -o dist-windows/std/threads.o
	$(MINGW_CC) -O2 -std=c17 -Wall -Wextra -Wpedantic -ffunction-sections -fdata-sections -c std/audit.c -o dist-windows/std/audit.o
	$(MINGW_CC) -O2 -std=c17 -Wall -Wextra -Wpedantic -ffunction-sections -fdata-sections -c std/host.c -o dist-windows/std/host.o
	$(MINGW_CC) -O2 -std=c17 -Wall -Wextra -Wpedantic -ffunction-sections -fdata-sections -c std/nx_host.c -o dist-windows/std/nx_host.o

# Item 24: macOS compiler build readiness (cross-compile, no
# Apple SDK needed). Produces dist-macos/{x86_64,arm64}/ with
# nxc-self Mach-O executables and runtime objects,
# compiled against the bundled headers and linked with ld.lld
# against the bundled libSystem/sqlite/z/bz2 abilists. The
# binaries are unsigned and unexecuted here: native macOS
# execution is owed a real Mac, and build/obj need libLLVM
# (19.1, 17 or 20.1) beside the driver or via NIX_LLVM_LIB.
MACOS_CLANG ?= clang
MACOS_LLD ?= ld.lld
.PHONY: macos-driver
macos-driver: nxc-self
	@set -e; \
	for spec in "x86_64 x86_64-apple-darwin macos" "arm64 arm64-apple-darwin macos-arm64"; do \
		set -- $$spec; arch=$$1; triple=$$2; target=$$3; \
		out=dist-macos/$$arch; mkdir -p $$out/std $$out/obj; \
		./nxc-self obj compiler.nx --target $$target -o $$out/obj/stage2.o; \
		for src in bootstrap/bridge.c bootstrap/libc_link.c src/backend.c std/threads.c std/audit.c std/host.c std/nx_host.c; do \
			obj=$$out/obj/$$(basename $$src .c).o; \
			$(MACOS_CLANG) --target=$$triple -mmacosx-version-min=13.0 -nostdinc -Ilibc/include -Istd -O2 -std=c17 -Wall -Wextra -Wpedantic -ffunction-sections -fdata-sections -DNIX_LLVM_SONAME='""' -c $$src -o $$obj; \
		done; \
		cp $$out/obj/threads.o $$out/obj/audit.o $$out/obj/host.o $$out/obj/nx_host.o $$out/std/; \
		$(MACOS_LLD) -flavor darwin -arch $$arch -platform_version macos 13.0 13.0 -U _nx2_panic_task_id -U _nx2_panic_task_name -o $$out/nxc-self $$out/obj/stage2.o $$out/obj/bridge.o $$out/obj/libc_link.o $$out/obj/backend.o libc/abilists/macos/libSystem.tbd libc/abilists/macos/libsqlite3.tbd libc/abilists/macos/libz.tbd libc/abilists/macos/libbz2.tbd; \
		chmod +x $$out/nxc-self; \
		echo "macos-driver: $$out/nxc-self (unsigned, unexecuted)"; \
	done
