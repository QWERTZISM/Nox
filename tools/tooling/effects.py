#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Inferred effects analyzer (item 11; Blood needs/fails rows,
adapted to Nox with no syntax change).

`nx effects file... [--json] [--warn-hidden] [--strict]` infers,
per named function / method / constructor / destructor / closure
(and `<toplevel>` for top-level statements), the set of effects it
can perform:

    fs  clock  network  env  random  process  unsafe  ffi  io

Inference is a call-graph fixpoint over the analyzed files taken
together (cross-file calls between the given files resolve;
imports are not followed, so a callee from an imported file that
is not itself analyzed is seeded by name or unknown, below).
Direct effects come from the unit's own body; transitive effects
union in every resolved callee, so recursion and mutual recursion
converge.  Closure bodies are attributed to the enclosing unit
(the closure value carries its effects) and also reported as
their own unit; a call through the variable a closure literal was
bound to resolves to that closure.  Generic functions are
analyzed once, like any other function, and generic calls
(`name<T>(...)`) resolve to them.

Seeding: known std/builtin/extern names get effects from an
explicit table plus name-pattern rules (segments of the
snake/camel name: `read_file`/`*_dir` -> fs, `http_*`/`socket_*`
-> network, `time_*`/`*_now` -> clock, `getenv`/`env_*` -> env,
`random_*` -> random, `process_*`/`exec*` -> process,
`print`/`input` -> io, `ptr_*`/`text_byte` -> unsafe,
`c_*`/`nx_*` host bridges -> ffi+unsafe).  Known pure builtins
(len, math, string computation, Result.ok/err, ...) seed no
effect.  Anything else -- an unknown callee, a call through a
parameter/local callable value, a call of a call result -- is
top: all effects, with the `unknown` flag set, because nothing
sound can be said about it.  An `unsafe { }` block and an extern
declaration or call are likewise top (unsafe+ffi included) but
known, so `unknown` stays false: unsafe code can do anything,
and that is exactly what top records.

Error sets (the fails row): a unit's direct errors are the error
type names of `Result<T, E>` in its return type and in
`Result<...>.err(...)` constructions in its body; the reported
`errors` union those transitively over resolved callees.  An
unknown callee makes the error set open-ended, which the
`unknown` flag records.

Hidden effects: effects a reader cannot see at the unit's own
body -- transitive-only effects, an unknown callee reached
through a helper, and direct effects of a pure-sounding name
(get_/compute_/is_/parse_/...) that the name does not suggest.
These feed lint L012 (opt-in, see lint.py) and
`--warn-hidden`/`--strict`.  No syntax is added: nothing here
is mandatory, and an unannotated program is never rejected by
default.

Token-stream analysis only, like lint/vet: no type checker is
re-run, method calls resolve by name (all same-named local
methods, over-approximating), and field initializers inside a
class body are not attributed.  Over-approximation is always
toward top, never toward pure.
"""
import re

from .lex import tokenize

EFFECTS = ("clock", "env", "ffi", "fs", "io", "network",
           "process", "random", "unsafe")
ALL_EFFECTS = frozenset(EFFECTS)

# ------------------------------------------------------------- seeding
# Explicit std/builtin seeds: name -> effects.  Checked before the
# pattern rules and before the pure tables, so a known effectful
# name is never talked into purity by a pattern.
SEED = {
    # io
    "print": {"io"}, "println": {"io"}, "eprint": {"io"},
    "eprintln": {"io"}, "input": {"io"}, "read_line": {"io"},
    "readline": {"io"}, "prompt": {"io"}, "puts": {"io"},
    "printf": {"io"}, "fprintf": {"io"}, "panicf": {"io"},
    "read": {"io"}, "write": {"io"}, "close": {"io"},
    "flush": {"io"},
    # fs
    "read_file": {"fs"}, "write_file": {"fs"}, "open_file": {"fs"},
    "close_file": {"fs"}, "delete_file": {"fs"},
    "remove_file": {"fs"}, "rename_file": {"fs"},
    "copy_file": {"fs"}, "append_file": {"fs"},
    "file_exists": {"fs"}, "path_exists": {"fs"},
    "path_kind": {"fs"}, "read_text": {"fs"}, "write_text": {"fs"},
    "read_bytes": {"fs"}, "write_bytes": {"fs"},
    "list_dir": {"fs"}, "make_dir": {"fs"}, "remove_dir": {"fs"},
    "rename_path": {"fs"}, "real_path": {"fs"},
    "temp_dir": {"fs"}, "current_dir": {"fs"},
    "sha256_file": {"fs"}, "home_dir": {"fs", "env"},
    "executable_dir": {"fs", "env"},
    "mkdir": {"fs"}, "rmdir": {"fs"}, "unlink": {"fs"},
    "rename": {"fs"}, "access": {"fs"}, "stat": {"fs"},
    "chmod": {"fs"}, "symlink": {"fs"}, "readlink": {"fs"},
    # clock
    "now": {"clock"}, "clock": {"clock"}, "sleep": {"clock"},
    "monotonic": {"clock"}, "time_now": {"clock"},
    "time_time": {"clock"}, "time_monotonic": {"clock"},
    "perf_counter": {"clock"}, "get_tick_count": {"clock"},
    # network
    "socket": {"network"}, "connect": {"network"},
    "listen": {"network"}, "accept": {"network"},
    "send": {"network"}, "recv": {"network"},
    "sendall": {"network"}, "fetch": {"network"},
    "download": {"network"}, "upload": {"network"},
    "http_get": {"network"}, "http_post": {"network"},
    "dns_lookup": {"network"}, "resolve_host": {"network"},
    # env
    "getenv": {"env"}, "setenv": {"env"}, "unsetenv": {"env"},
    "environ": {"env"}, "env": {"env"},
    "args": {"env", "process"}, "argv": {"env", "process"},
    # random
    "random": {"random"}, "rand": {"random"},
    "randint": {"random"}, "urandom": {"random"},
    "random_below": {"random"}, "uuid": {"random"},
    "uuid4": {"random"},
    # process
    "process_start": {"process"}, "process_run": {"process"},
    "process_arg": {"process"}, "system": {"process"},
    "exec": {"process"}, "fork": {"process"}, "exit": {"process"},
    "abort": {"process"}, "kill": {"process"},
    "getpid": {"process"}, "popen": {"process"},
    "nx_execute": {"process", "ffi", "unsafe"},
    # unsafe / ffi
    "text_byte": {"unsafe"}, "text_part": {"unsafe"},
    "text_join": {"unsafe"}, "memcpy": {"unsafe"},
    "memset": {"unsafe"}, "memmove": {"unsafe"},
    "transmute": {"unsafe"}, "addr_of": {"unsafe"},
    "asm": {"unsafe", "ffi"},
    "inline_asm": {"unsafe", "ffi"},
}

# Known pure builtins / computation helpers: no listed effect.
PURE = {
    "len", "abs", "min", "max", "clamp", "sqrt", "pow", "floor",
    "ceil", "round", "trunc", "sin", "cos", "tan", "asin", "acos",
    "atan", "atan2", "sinh", "cosh", "tanh", "exp", "log", "log2",
    "log10", "concat", "substr", "substring", "to_string",
    "to_int", "to_float", "clone", "copy", "swap", "sort",
    "reverse", "contains", "starts_with", "ends_with", "index_of",
    "trim", "upper", "lower", "split", "replace", "hash", "sha256",
    "assert", "panic", "unreachable", "drop", "move", "borrow",
    "borrow_mut", "end_view", "alloc", "slice", "sizeof", "typeof",
    "is_ok", "is_err", "ok", "err", "some", "none", "value_or",
    "sprintf", "format", "errorf", "parse", "io_error", "int", "long", "float",
    "double", "bool", "char", "string", "unsigned", "signed",
    "byte", "void", "short", "range", "at", "byte_at",
    "take", "unwrap_err", "reserve", "with_capacity", "equals",
}
# Pure method names (receiver unknown): container/string/Result
# computation.  A same-named local method still wins over this.
PURE_METHODS = PURE | {
    "length", "size", "count", "capacity", "is_empty", "unwrap",
    "unwrap_or", "expect", "push", "pop", "append", "insert",
    "remove", "clear", "get", "set", "keys", "values", "items",
    "first", "last", "join", "to_int", "to_float", "from",
    "into", "value_at", "equals_text",
}
# Pure value constructors / conversions by capitalized name.
PURE_TYPES = {
    "Result", "Option", "Vector", "HashMap", "HashSet", "String",
    "Box", "Arc", "Rc", "Mutex", "RwLock", "Some", "None", "Ok",
    "Err", "Pair", "Tuple", "List", "Dict", "Set", "Map", "Queue",
    "Stack", "Deque", "Error",
}
# Segments that make a name a pure computation regardless of a
# network-ish prefix: http_parse_request parses, it does not dial.
_PURE_SEGMENTS = {"parse", "format", "encode", "decode", "escape",
                  "unescape", "serialize", "deserialize"}
_PURE_PREFIXES = ("is_", "has_", "can_", "should_", "to_", "as_",
                  "get_", "make_", "check_", "validate_",
                  "compute_", "calc_", "string_", "str_", "text_",
                  "append_",
                  "vector_", "list_", "dict_", "map_", "set_",
                  "math_", "json_", "xml_", "base64_", "hex_",
                  "utf8_", "unicode_", "regex_", "sort_", "search_")
_PURE_SUFFIXES = ("_count", "_len", "_length", "_size", "_name",
                  "_string", "_push", "_pop", "_append", "_insert",
                  "_remove", "_contains", "_index_of", "_error")
_FS_SEGMENTS = {"mkdir", "rmdir", "unlink", "rename", "stat",
                "lstat", "chmod", "chown", "symlink", "readlink",
                "truncate", "fsync", "fopen", "fclose", "fread",
                "fwrite"}
_NETWORK_PREFIXES = ("socket_", "tcp_", "udp_", "http_", "https_",
                     "ws_", "websocket_", "dns_", "tls_", "ftp_",
                     "smtp_", "imap_", "pop3_", "net_", "send_",
                     "recv_", "accept_", "listen_", "connect_")
_KEYWORDS = {
    "if", "else", "while", "for", "in", "return", "let", "const",
    "struct", "class", "interface", "enum", "switch", "case",
    "default", "break", "continue", "defer", "import", "extern",
    "unsafe", "scoped", "static", "public", "private", "extends",
    "namespace", "as", "true", "false", "self", "super",
    "constructor", "destructor", "function", "closure", "impl",
    "implements", "where", "mut", "once", "copy", "rec", "move",
    "borrow", "borrow_mut", "drop", "panic", "assert",
    "unreachable", "thread_local", "packed", "callback",
}
_MODIFIERS = {"public", "private", "static", "const", "extern",
              "unsafe", "async", "packed", "thread_local", "final",
              "override", "virtual", "abstract"}
# Pure-sounding name prefixes and the name segments that suggest
# each effect, for the hidden-effect judgment.
_PURE_SOUNDING = ("get_", "compute_", "calc_", "is_", "has_",
                  "can_", "to_", "parse_", "format_", "check_",
                  "validate_", "convert_", "encode_", "decode_")
_SUGGESTS = {
    "fs": {"file", "files", "dir", "path", "fs", "load", "save",
           "read", "write", "open", "delete", "remove", "rename",
           "list", "stat", "store"},
    "clock": {"time", "clock", "now", "sleep", "date", "wait",
              "deadline", "tick"},
    "network": {"http", "socket", "tcp", "udp", "net", "fetch",
                "download", "upload", "connect", "send", "recv",
                "dns", "tls", "request", "network"},
    "env": {"env", "getenv", "environ"},
    "random": {"random", "rand", "rng", "shuffle", "uuid"},
    "process": {"process", "exec", "spawn", "run", "system",
                "exit", "kill", "signal", "command"},
    "unsafe": {"unsafe", "raw", "ptr"},
    "ffi": {"ffi", "c", "extern", "native"},
    "io": {"print", "log", "read", "write", "input", "output",
           "prompt", "display", "show"},
}

_SEGMENT_RE = re.compile(r"[A-Z]+(?![a-z])|[A-Z][a-z]*|[a-z]+|[0-9]+")


def _segments(name):
    out = []
    for part in name.split("_"):
        out += [s.lower() for s in _SEGMENT_RE.findall(part)]
    return out


def _normalized(name):
    return "_".join(_segments(name))


def classify(name, method=False):
    """Seed effects for an unresolved callee name.

    Returns (effects, known): known pure is (set(), True),
    unknown is (ALL_EFFECTS, False) -- top.
    """
    norm = _normalized(name)
    for key in (name, norm):
        if key in SEED:
            return set(SEED[key]), True
    if name in PURE or norm in PURE:
        return set(), True
    if method and (name in PURE_METHODS or norm in PURE_METHODS):
        return set(), True
    if name in PURE_TYPES:
        return set(), True
    if method and name == "log":
        return {"io"}, True
    segs = set(_segments(name))
    if segs & _PURE_SEGMENTS and not (segs & {"file", "files",
                                               "dir", "socket"}):
        return set(), True
    if "path_join" in norm or "path_split" in norm or \
            "path_basename" in norm or "path_dirname" in norm:
        return set(), True
    effects = set()
    if norm.startswith(("c_", "nx_", "nx2_")):
        effects |= {"ffi", "unsafe"}
    if norm.startswith(("fs_", "file_", "dir_")) or \
            norm.endswith(("_file", "_files", "_dir", "_directory")) \
            or segs & _FS_SEGMENTS:
        effects.add("fs")
    if "mmap" in segs:
        effects |= {"fs", "unsafe"}
    if norm.startswith(("time_", "clock_", "date_")) or \
            norm.endswith("_now") or \
            segs & {"monotonic", "sleep", "usleep", "deadline",
                    "tick", "time"}:
        effects.add("clock")
    if norm.startswith(_NETWORK_PREFIXES) or \
            norm.endswith(("_connect", "_listen", "_accept")) or \
            segs & {"socket", "websocket", "sendall"}:
        effects.add("network")
    if norm.startswith(("env_", "os_")) or \
            norm.endswith(("_env", "_environ")) or \
            segs & {"getenv", "setenv", "unsetenv", "environ"}:
        effects.add("env")
        if norm.startswith("os_"):
            effects.add("fs")
    if norm.startswith(("random_", "rand_", "rng_")) or \
            norm.endswith(("_random", "_rand")) or \
            segs & {"urandom", "randint"}:
        effects.add("random")
    if norm.startswith(("process_", "subprocess_", "signal_",
                        "exec_", "spawn_")) or \
            norm.endswith(("_exec", "_spawn")) or \
            segs & {"fork", "execve", "execl", "popen", "waitpid",
                    "getpid", "spawn"}:
        effects.add("process")
    if norm.startswith(("log_", "logging_", "print_")) or \
            norm.endswith("_println") or \
            segs & {"println", "readline", "prompt"}:
        effects.add("io")
    if norm.startswith(("ptr_", "raw_", "unsafe_")) or \
            segs & {"memcpy", "memset", "memmove", "transmute"}:
        effects.add("unsafe")
    if effects:
        return effects, True
    if norm.startswith(_PURE_PREFIXES) or \
            norm.endswith(_PURE_SUFFIXES):
        return set(), True
    return set(ALL_EFFECTS), False


# -------------------------------------------------------------- parsing
class _Unit:
    __slots__ = ("file", "line", "col", "name", "bare", "kind",
                 "generic", "type_params", "declaration", "owner",
                 "body", "decl_range", "parent", "exclude",
                 "params", "locals", "closure_vars", "value_vars", "direct",
                 "direct_errors", "direct_unknown", "edges",
                 "callees", "effects", "errors", "unknown", "include")

    def __init__(self, **kw):
        self.body = None          # (start, end) token range inside {}
        self.decl_range = (0, 0)  # whole declaration token range
        self.parent = None        # enclosing unit index or None
        self.exclude = []         # nested decl ranges to skip
        self.params = set()
        self.locals = set()
        self.closure_vars = {}    # var name -> closure unit index
        self.value_vars = {}      # var name -> [function unit indexes]
        self.direct = set()
        self.direct_errors = set()
        self.direct_unknown = False
        self.edges = set()
        self.callees = set()
        self.effects = set()
        self.errors = set()
        self.unknown = False
        self.include = True
        self.generic = False
        self.type_params = []
        self.declaration = False
        self.owner = None         # enclosing class/struct name
        for key, value in kw.items():
            setattr(self, key, value)


class _Parser:
    """One file: collect units, type names and excluded ranges."""

    def __init__(self, text, path, units, types):
        self.path = path
        self.code = [t for t in tokenize(text, path)
                     if t[0] != "comment"]
        self.units = units        # shared across files
        self.types = types        # shared set of type names
        self.top_exclude = []     # ranges excluded from <toplevel>
        self.toplevel = self._add_unit(
            name="<toplevel>", bare="<toplevel>", kind="toplevel",
            line=1, col=1)
        self.toplevel.include = False  # until it does something

    # -- token helpers
    def val(self, i):
        return self.code[i][1] if 0 <= i < len(self.code) else ""

    def kind(self, i):
        return self.code[i][0] if 0 <= i < len(self.code) else ""

    def match(self, i, opener, closer):
        depth = 0
        for j in range(i, len(self.code)):
            v = self.code[j][1]
            if v == opener:
                depth += 1
            elif v == closer:
                depth -= 1
                if depth == 0:
                    return j
        return len(self.code) - 1

    def match_angle(self, i):
        """Index of '>' closing the '<' at i (>> closes two)."""
        depth = 0
        for j in range(i, len(self.code)):
            v = self.code[j][1]
            if v == "<":
                depth += 1
            elif v == ">":
                depth -= 1
                if depth == 0:
                    return j
            elif v == ">>":
                depth -= 2
                if depth <= 0:
                    return j
            elif v in (";", "{", "}"):
                return None
        return None

    def _add_unit(self, **kw):
        unit = _Unit(file=self.path, **kw)
        self.units.append(unit)
        return unit

    def _register(self, parent, start, end):
        """Exclude [start, end) from the enclosing unit's own scan
        (or from <toplevel> when there is no enclosing unit)."""
        if parent is not None:
            self.units[parent].exclude.append((start, end))
        else:
            self.top_exclude.append((start, end))

    # -- main scan: [start, end) with context
    def scan(self, start, end, parent, owner, prefix):
        i = start
        while i < end:
            v = self.val(i)
            if v in ("class", "struct", "interface", "enum") and \
                    self.kind(i + 1) == "ident":
                i = self._scan_type(i, end, parent, prefix)
            elif v == "namespace" and self.kind(i + 1) == "ident":
                i = self._scan_namespace(i, end, parent, prefix)
            elif v == "impl" or (v == "unsafe" and
                                 self.val(i + 1) == "impl"):
                i = self._scan_impl(i, end, parent, prefix)
            elif v == "function" and self.kind(i + 1) == "ident":
                i = self._scan_function(i, end, parent, owner, prefix)
            elif v in ("constructor", "destructor") and owner and \
                    self.val(i + 1) == "(":
                i = self._scan_ctor(i, end, parent, owner, prefix)
            elif v == "closure":
                i = self._scan_closure(i, end, parent, owner, prefix)
            elif v == "callback" and self.kind(i + 1) == "ident":
                i = self._skip_decl(i, end, parent)
            else:
                i += 1

    def _header_end(self, i, end):
        """First '{' or ';' at nesting depth 0 from i."""
        depth = 0
        j = i
        while j < end:
            v = self.val(j)
            if v in ("(", "["):
                depth += 1
            elif v in (")", "]"):
                depth -= 1
            elif v == "<":
                close = self.match_angle(j)
                if close is not None:
                    j = close
            elif depth == 0 and v in ("{", ";"):
                return j
            j += 1
        return end

    def _scan_type(self, i, end, parent, prefix):
        name = self.val(i + 1)
        self.types.add(name)
        qualified = f"{prefix}{name}"
        head = self._header_end(i + 2, end)
        if self.val(head) != "{":
            self._register(parent, i, min(head + 1, end))
            return head + 1
        close = self.match(head, "{", "}")
        self._register(parent, i, close + 1)
        # Methods inside belong to this type; field declarations
        # and initializers are not attributed to any unit.
        self.scan(head + 1, close, parent, qualified, prefix)
        return close + 1

    def _scan_namespace(self, i, end, parent, prefix):
        name = self.val(i + 1)
        head = self._header_end(i + 2, end)
        if self.val(head) != "{":
            return head + 1
        close = self.match(head, "{", "}")
        self._register(parent, i, close + 1)
        self.scan(head + 1, close, parent, None, f"{prefix}{name}.")
        return close + 1

    def _scan_impl(self, i, end, parent, prefix):
        head = self._header_end(i, end)
        if self.val(head) != "{":
            self._register(parent, i, min(head + 1, end))
            return head + 1
        owner = "impl"
        for j in range(i, head):
            if self.val(j) == "for" and self.kind(j + 1) == "ident":
                owner = self.val(j + 1)
        close = self.match(head, "{", "}")
        self._register(parent, i, close + 1)
        self.scan(head + 1, close, parent, f"{prefix}{owner}",
                  prefix)
        return close + 1

    def _skip_decl(self, i, end, parent):
        if self.kind(i + 1) == "ident":
            self.types.add(self.val(i + 1))
        head = self._header_end(i, end)
        self._register(parent, i, min(head + 1, end))
        return head + 1

    def _decl_start(self, i):
        """Walk back over modifiers (public/extern/unsafe/...)."""
        j = i
        while j > 0 and self.val(j - 1) in _MODIFIERS:
            j -= 1
        return j

    def _params(self, open_i):
        """(param names, index of ')') for the '(' at open_i."""
        close = self.match(open_i, "(", ")")
        names, depth, seg = set(), 0, []
        segments = []
        for j in range(open_i + 1, close):
            v = self.val(j)
            if v in ("(", "[", "<"):
                depth += 1
            elif v in (")", "]", ">", ">>"):
                depth -= 1
            if v == "," and depth == 0:
                segments.append(seg)
                seg = []
            else:
                seg.append(j)
        segments.append(seg)
        for seg in segments:
            for j in seg:
                if self.val(j) == ":":
                    break
                if self.kind(j) == "ident" and \
                        self.val(j) not in _KEYWORDS and \
                        self.val(j) not in ("mut", "ref"):
                    names.add(self.val(j))
                    break
        return names, close

    def _result_errors(self, start, end):
        """Error type names of Result<T, E> in tokens [start, end)."""
        errors = set()
        i = start
        while i < end:
            if self.val(i) == "Result" and self.val(i + 1) == "<":
                close = self.match_angle(i + 1)
                if close is not None and close < end:
                    args, depth, seg = [], 0, []
                    for j in range(i + 2, close):
                        v = self.val(j)
                        if v in ("<", "(", "["):
                            depth += 1
                        elif v in (">", ")", "]"):
                            depth -= 1
                        elif v == ">>":
                            depth -= 2
                        if v == "," and depth == 0:
                            args.append(seg)
                            seg = []
                        else:
                            seg.append(j)
                    args.append(seg)
                    if len(args) >= 2:
                        name = "".join(self.val(j) for j in args[1])
                        if name:
                            errors.add(name)
                    i = close
            i += 1
        return errors

    def _signature(self, i, end):
        """From just after a name: optional <generics>, (params),
        optional : return-type, then '{' body or ';' declaration.
        Returns (type_params, params, errors, head_index)."""
        type_params = []
        if self.val(i) == "<":
            close = self.match_angle(i)
            if close is not None:
                depth, seg = 0, []
                segments = []
                for j in range(i + 1, close):
                    v = self.val(j)
                    if v == "<":
                        depth += 1
                    elif v in (">", ">>"):
                        depth -= 1
                    if v == "," and depth == 0:
                        segments.append(seg)
                        seg = []
                    else:
                        seg.append(j)
                segments.append(seg)
                for seg in segments:
                    for j in seg:
                        if self.kind(j) == "ident":
                            type_params.append(self.val(j))
                            break
                i = close + 1
        params = set()
        if self.val(i) == "(":
            params, close = self._params(i)
            i = close + 1
        head = self._header_end(i, end)
        errors = self._result_errors(i, head)
        return type_params, params, errors, head

    def _finish_unit(self, unit, head, end, parent, owner, prefix,
                     scan_owner=None):
        """Attach body (or declaration) at head; recurse for
        nested units.  Returns the index past the unit."""
        idx = len(self.units) - 1
        if self.val(head) == "{":
            close = self.match(head, "{", "}")
            unit.body = (head + 1, close)
            unit.decl_range = (unit.decl_range[0], close + 1)
            self._register(parent, *unit.decl_range)
            self.scan(head + 1, close, idx, scan_owner, prefix)
            return close + 1
        unit.declaration = True
        unit.decl_range = (unit.decl_range[0], min(head + 1, end))
        self._register(parent, *unit.decl_range)
        return head + 1

    def _scan_function(self, i, end, parent, owner, prefix):
        name = self.val(i + 1)
        start = self._decl_start(i)
        modifiers = {self.val(j) for j in range(start, i)}
        type_params, params, errors, head = \
            self._signature(i + 2, end)
        if owner:
            qualified = f"{owner}.{name}"
            kind = "method"
        else:
            qualified = f"{prefix}{name}"
            kind = "function"
        if "extern" in modifiers:
            kind = "extern"
        unit = self._add_unit(
            name=qualified, bare=name, kind=kind,
            line=self.code[i + 1][2], col=self.code[i + 1][3],
            owner=owner, parent=parent)
        unit.generic = bool(type_params)
        unit.type_params = type_params
        unit.params = params
        unit.direct_errors = errors
        unit.decl_range = (start, start)
        if kind == "extern":
            # An extern declaration is top: the foreign code can
            # do anything.  Known, so not `unknown`.
            unit.direct = set(ALL_EFFECTS)
        return self._finish_unit(unit, head, end, parent, owner,
                                 prefix)

    def _scan_ctor(self, i, end, parent, owner, prefix):
        name = self.val(i)
        start = self._decl_start(i)
        _tp, params, errors, head = self._signature(i + 1, end)
        unit = self._add_unit(
            name=f"{owner}.{name}", bare=name, kind=name,
            line=self.code[i][2], col=self.code[i][3],
            owner=owner, parent=parent)
        unit.params = params
        unit.direct_errors = errors
        unit.decl_range = (start, start)
        return self._finish_unit(unit, head, end, parent, owner,
                                 prefix)

    def _scan_closure(self, i, end, parent, owner, prefix):
        j = i + 1
        if self.val(j) in ("mut", "once"):
            j += 1
        if self.kind(j) == "ident":
            # closure Name(...); -- a closure type declaration.
            return self._skip_decl(i, end, parent)
        captures = set()
        rec_name = None
        if self.val(j) == "[":
            close = self.match(j, "[", "]")
            for k in range(j + 1, close):
                if self.val(k) == "rec" and \
                        self.kind(k + 1) == "ident":
                    rec_name = self.val(k + 1)
                if self.kind(k) == "ident" and \
                        self.val(k) not in _KEYWORDS and \
                        self.val(k + 1) == ":":
                    captures.add(self.val(k))
            j = close + 1
        type_params, params, errors, head = self._signature(j, end)
        enclosing = self.units[parent] if parent is not None \
            else self.toplevel
        line, col = self.code[i][2], self.code[i][3]
        unit = self._add_unit(
            name=f"{enclosing.name}.<closure@{line}>",
            bare="<closure>", kind="closure", line=line, col=col,
            owner=owner, parent=parent)
        unit.generic = bool(type_params)
        unit.type_params = type_params
        unit.params = params | captures
        unit.direct_errors = errors
        unit.decl_range = (i, i)
        idx = len(self.units) - 1
        # The closure value carries its body's effects: attribute
        # them to the enclosing unit whether or not it is called
        # here.  A bound variable resolves calls to this closure.
        enclosing.edges.add(idx)
        bound = rec_name or self._bound_name(i)
        if bound:
            enclosing.closure_vars[bound] = idx
            if rec_name:
                unit.closure_vars[rec_name] = idx
        return self._finish_unit(unit, head, end, parent, owner,
                                 prefix, scan_owner=owner)

    def _bound_name(self, i):
        """`let f [: T] = closure ...` / `f = closure ...`."""
        if self.val(i - 1) != "=":
            return None
        j = i - 2
        if self.kind(j) == "ident" and self.val(j - 1) != ":":
            return self.val(j)          # f = closure / let f = ...
        # let f:Type = closure ... : walk back over the type.
        depth = 0
        while j >= 0:
            v = self.val(j)
            if v in (">", "]", ")"):
                depth += 1
            elif v in ("<", "[", "("):
                depth -= 1
            elif depth == 0 and v == ":" and \
                    self.kind(j - 1) == "ident":
                return self.val(j - 1)
            elif depth == 0 and v in (";", "{", "}"):
                return None
            j -= 1
        return None


# ------------------------------------------------------------- analysis
def _own_tokens(parser, unit):
    """Token indexes of a unit's own body, skipping nested decls.
    For <toplevel>: everything not inside a declaration, minus
    import statements."""
    if unit.kind == "toplevel":
        start, end = 0, len(parser.code)
        exclude = sorted(parser.top_exclude)
    elif unit.body is not None:
        start, end = unit.body
        exclude = sorted(unit.exclude)
    else:
        return []
    out, ei = [], 0
    i = start
    while i < end:
        while ei < len(exclude) and exclude[ei][1] <= i:
            ei += 1
        if ei < len(exclude) and exclude[ei][0] <= i < exclude[ei][1]:
            i = exclude[ei][1]
            continue
        if unit.kind == "toplevel" and parser.val(i) == "import":
            while i < end and parser.val(i) != ";":
                i += 1
            i += 1
            continue
        out.append(i)
        i += 1
    return out


def _own_result_errors(parser, own):
    """Result<T, E> error names among a unit's own tokens only
    (a nested closure's Result must not leak into the parent)."""
    errors = set()
    for pos, i in enumerate(own):
        if parser.val(i) != "Result" or pos + 1 >= len(own) or \
                parser.val(own[pos + 1]) != "<":
            continue
        close = parser.match_angle(own[pos + 1])
        if close is None:
            continue
        inner = [j for j in own[pos + 2:] if j < close]
        args, depth, seg = [], 0, []
        for j in inner:
            v = parser.val(j)
            if v in ("<", "(", "["):
                depth += 1
            elif v in (">", ")", "]"):
                depth -= 1
            elif v == ">>":
                depth -= 2
            if v == "," and depth == 0:
                args.append(seg)
                seg = []
            else:
                seg.append(j)
        args.append(seg)
        if len(args) >= 2:
            name = "".join(parser.val(j) for j in args[1])
            if name:
                errors.add(name)
    return errors


def _analyze_unit(parser, unit, units, by_bare, methods, ctors,
                  types):
    own = _own_tokens(parser, unit)
    if unit.kind == "toplevel" and own:
        unit.include = True
        unit.line = parser.code[own[0]][2]
        unit.col = parser.code[own[0]][3]
    # Local bindings shadow same-named functions when called.
    for pos, i in enumerate(own):
        if parser.val(i) in ("let", "const", "for") and \
                pos + 1 < len(own) and \
                parser.kind(own[pos + 1]) == "ident":
            unit.locals.add(parser.val(own[pos + 1]))
    # let g = helper; -- a function value bound to a local: calls
    # through g resolve to helper, like a bound closure.
    for pos, i in enumerate(own):
        if parser.val(i) in ("let", "const") and \
                pos + 3 < len(own) and \
                parser.kind(own[pos + 1]) == "ident" and \
                parser.val(own[pos + 2]) == "=" and \
                parser.kind(own[pos + 3]) == "ident" and \
                parser.val(own[pos + 3]) in by_bare and \
                (pos + 4 >= len(own) or
                 parser.val(own[pos + 4]) in (";", ",")):
            unit.value_vars[parser.val(own[pos + 1])] = \
                by_bare[parser.val(own[pos + 3])]
    # Result<...>.err(...) in the body: the type names the error.
    # A bare .err( without the type adds nothing nameable.
    unit.direct_errors |= _own_result_errors(parser, own)

    def prefer_local(targets):
        # A definition in the same file shadows same-named units
        # from other analyzed files (variants, test doubles).
        local = [t for t in targets if units[t].file == unit.file]
        return local or targets

    def resolve_bare(name):
        """Edge or seed for a bare call name(...)."""
        unit.callees.add(name)
        if name in unit.closure_vars:
            unit.edges.add(unit.closure_vars[name])
            return
        if name in unit.value_vars:
            unit.edges.update(unit.value_vars[name])
            return
        if name in unit.params or name in unit.locals:
            unit.direct |= ALL_EFFECTS
            unit.direct_unknown = True
            return
        targets = by_bare.get(name, [])
        if targets:
            unit.edges.update(prefer_local(targets))
            return
        if name in ctors:
            unit.edges.update(prefer_local(ctors[name]))
            return
        if name in types:
            return  # local struct/enum construction: pure
        effects, known = classify(name)
        unit.direct |= effects
        if not known:
            unit.direct_unknown = True

    def resolve_method(name, receiver):
        unit.callees.add(name)
        if receiver in ("Result", "Option") and \
                name in ("ok", "err", "some", "none"):
            return
        if receiver == "self" and unit.owner:
            targets = [t for t in methods.get(name, [])
                       if units[t].owner == unit.owner]
            if targets:
                unit.edges.update(targets)
                return
        if receiver and receiver[:1].isupper():
            targets = [t for t in methods.get(name, [])
                       if units[t].owner and
                       units[t].owner.split(".")[-1] == receiver]
            if targets:
                unit.edges.update(targets)
                return
            if receiver in types or name[:1].isupper():
                return  # local type static / enum variant: pure
        targets = methods.get(name, [])
        if targets:
            # No receiver type: every same-named method in the
            # file (else in the analyzed set) is a possible
            # target (over-approximation).
            unit.edges.update(prefer_local(targets))
            return
        effects, known = classify(name, method=True)
        unit.direct |= effects
        if not known:
            unit.direct_unknown = True

    pos = 0
    while pos < len(own):
        i = own[pos]
        v = parser.val(i)
        nxt = own[pos + 1] if pos + 1 < len(own) else None
        prev = own[pos - 1] if pos > 0 else None
        if v == "unsafe" and nxt is not None and \
                (parser.val(nxt) == "{" or
                 (parser.val(nxt) == "scoped" and
                  pos + 2 < len(own) and
                  parser.val(own[pos + 2]) == "{")):
            # Unsafe code can do anything: top, but known.
            unit.direct |= ALL_EFFECTS
            pos += 1
            continue
        if v == "asm" and nxt is not None and \
                parser.val(nxt) in ("{", "("):
            unit.direct |= {"unsafe", "ffi"}
            pos += 1
            continue
        if v == "print" and (nxt is None or parser.val(nxt) != "(") \
                and (prev is None or parser.val(prev) != "."):
            unit.direct.add("io")
            pos += 1
            continue
        if parser.kind(i) != "ident" or v in _KEYWORDS:
            # Call of a call/index result: f()() / table[i]() --
            # the callee value is unknown.  (An immediately
            # invoked closure literal is already attributed.)
            if v == "(" and prev is not None and \
                    parser.val(prev) in (")", "]"):
                unit.direct |= ALL_EFFECTS
                unit.direct_unknown = True
            pos += 1
            continue
        # Method call: .name( / ::name( / ?.name(
        if prev is not None and parser.val(prev) in (".", "::", "?."):
            receiver = None
            if pos >= 2:
                recv_i = own[pos - 2]
                if parser.kind(recv_i) == "ident":
                    receiver = parser.val(recv_i)
                elif parser.val(recv_i) == ">":
                    # Result<T, E>.err(...) -- walk to the type name
                    depth, j = 0, pos - 2
                    while j >= 0:
                        rv = parser.val(own[j])
                        if rv in (">", ">>"):
                            depth += 1 if rv == ">" else 2
                        elif rv == "<":
                            depth -= 1
                            if depth == 0:
                                if j > 0:
                                    receiver = parser.val(own[j - 1])
                                break
                        j -= 1
            after = _call_after(parser, own, pos)
            if after is not None:
                resolve_method(v, receiver)
                pos = after
                continue
            pos += 1
            continue
        after = _call_after(parser, own, pos)
        if after is not None:
            if v == "invoke":
                # invoke(f, ...): resolve a closure/local argument.
                arg = own[after] if after < len(own) else None
                # `after` points just past '(' of the call.
                if arg is not None and parser.kind(arg) == "ident" \
                        and (parser.val(arg) in unit.closure_vars
                             or parser.val(arg) in by_bare):
                    resolve_bare(parser.val(arg))
                else:
                    unit.callees.add(v)
                    unit.direct |= ALL_EFFECTS
                    unit.direct_unknown = True
            else:
                resolve_bare(v)
            pos = after
            continue
        # Bare reference to a local function (passed as a value):
        # its effects travel with the value, like a closure.
        if v in by_bare and v not in unit.params and \
                v not in unit.locals and \
                (prev is None or parser.val(prev) not in
                 ("function", "let", "const", ":")):
            unit.callees.add(v)
            unit.edges.update(prefer_local(by_bare[v]))
        pos += 1


def _call_after(parser, own, pos):
    """If own[pos] is a callee name followed by '(' or by a
    generic argument list then '(', return the own-index just
    past '('.  Otherwise None."""
    if pos + 1 >= len(own):
        return None
    nxt = own[pos + 1]
    if parser.val(nxt) == "(":
        return pos + 2
    if parser.val(nxt) == "<":
        close = parser.match_angle(nxt)
        type_like = close is not None and all(
            parser.kind(j) == "ident" or
            parser.val(j) in (",", "::", "<", ">", ">>", "[", "]",
                              "*", ":", "...", "?")
            for j in range(nxt + 1, close))
        if type_like:
            # The '>' must be the next own token and '(' follow.
            if pos + 2 < len(own) and own[pos + 2] <= close:
                j = pos + 2
                while j < len(own) and own[j] <= close:
                    j += 1
                if j < len(own) and parser.val(own[j]) == "(":
                    return j + 1
    return None


def _hidden(unit):
    """Effects not visible in the unit's own body/name."""
    if unit.kind in ("toplevel", "extern") or unit.declaration:
        return []
    hidden = set(unit.effects) - set(unit.direct)
    if unit.unknown and not unit.direct_unknown:
        hidden |= set(unit.effects)
    name = _normalized(unit.bare)
    if name.startswith(_PURE_SOUNDING):
        hidden |= set(unit.direct)
    suggested = {e for e, words in _SUGGESTS.items()
                 if words & set(_segments(unit.bare))}
    return sorted(hidden - suggested)


def analyze_sources(sources):
    """Analyze [(path, text), ...] together as one program.

    Returns the report dict (schema nix-effects/1)."""
    units, types, parsers = [], set(), []
    for path, text in sources:
        parser = _Parser(text, path, units, types)
        start = len(units) - 1  # the parser's <toplevel>
        parser.scan(0, len(parser.code), None, None, "")
        parsers.append((parser, start, len(units)))
    by_bare, methods, ctors = {}, {}, {}
    for idx, unit in enumerate(units):
        if unit.kind in ("function", "extern"):
            by_bare.setdefault(unit.bare, []).append(idx)
        elif unit.kind == "method":
            methods.setdefault(unit.bare, []).append(idx)
        elif unit.kind == "constructor" and unit.owner:
            ctors.setdefault(unit.owner.split(".")[-1],
                             []).append(idx)
    for parser, start, stop in parsers:
        for unit in units[start:stop]:
            _analyze_unit(parser, unit, units, by_bare, methods,
                          ctors, types)
    # Fixpoint: transitive effects / errors / unknown.
    for unit in units:
        unit.effects = set(unit.direct)
        unit.errors = set(unit.direct_errors)
        unit.unknown = unit.direct_unknown
    changed = True
    while changed:
        changed = False
        for unit in units:
            for target in unit.edges:
                other = units[target]
                if not other.effects <= unit.effects or \
                        not other.errors <= unit.errors or \
                        (other.unknown and not unit.unknown):
                    unit.effects |= other.effects
                    unit.errors |= other.errors
                    unit.unknown = unit.unknown or other.unknown
                    changed = True
    functions = []
    for unit in units:
        if not unit.include:
            continue
        if unit.kind == "toplevel" and not unit.effects and \
                not unit.unknown and not unit.errors and \
                not unit.callees:
            continue
        functions.append({
            "file": unit.file,
            "line": unit.line,
            "col": unit.col,
            "name": unit.name,
            "kind": unit.kind,
            "generic": unit.generic,
            "type_params": list(unit.type_params),
            "declaration": unit.declaration,
            "direct_effects": sorted(unit.direct),
            "transitive_effects": sorted(unit.effects),
            "effects": sorted(unit.effects),
            "hidden_effects": _hidden(unit),
            "direct_errors": sorted(unit.direct_errors),
            "errors": sorted(unit.errors),
            "unknown": unit.unknown,
            "direct_unknown": unit.direct_unknown,
            "callees": sorted(unit.callees),
        })
    functions.sort(key=lambda f: (f["file"], f["line"], f["col"],
                                  f["name"]))
    report = {"schema": "nix-effects/1",
              "files": [path for path, _text in sources],
              "functions": functions}
    report["warnings"] = hidden_warnings(report)
    return report


def analyze_text(text, path="<input>"):
    """Analyze one source text; see analyze_sources."""
    return analyze_sources([(path, text)])


def hidden_warnings(report, severity="warning"):
    """L012 hidden-effect findings for a report, as dicts with
    file/line/col/code/severity/message (lint's tuple shape)."""
    warnings = []
    for fn in report["functions"]:
        if fn["kind"] == "closure":
            continue  # the enclosing unit carries the warning
        hidden = fn["hidden_effects"]
        hidden_unknown = fn["unknown"] and not fn["direct_unknown"]
        if not hidden and not hidden_unknown:
            continue
        what = ", ".join(hidden) if hidden else "unknown"
        if hidden_unknown and hidden:
            what += ", unknown"
        warnings.append({
            "file": fn["file"], "line": fn["line"],
            "col": fn["col"], "code": "L012",
            "severity": severity,
            "message": f"hidden effect(s) {what} in "
                       f"{fn['name']!r}: not visible in its own "
                       "body or name; run `nx effects` to see "
                       "the inferred row, or rename/document it",
        })
    return warnings


def format_report(report):
    """One line per unit, effects sorted."""
    lines = []
    for fn in report["functions"]:
        lines.append(
            f"{fn['file']}:{fn['line']}: {fn['name']} "
            f"({fn['kind']}) "
            f"effects=[{','.join(fn['effects'])}] "
            f"direct=[{','.join(fn['direct_effects'])}] "
            f"errors=[{','.join(fn['errors'])}] "
            f"unknown={'true' if fn['unknown'] else 'false'}")
    return "\n".join(lines) + ("\n" if lines else "")
