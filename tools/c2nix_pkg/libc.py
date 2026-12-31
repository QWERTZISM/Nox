"""c2nix_pkg: libc mapping tables.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .types import (CHAR, DOUBLE, FLOAT, INT, LONG, SIZE_T, UINT,
                    ULONG, VOID)


# --------------------------------------------------------------------------
# Libc tables
# --------------------------------------------------------------------------

def _math_extern(name):
    return (DOUBLE, [DOUBLE],
            f"extern function {name}(x: double): double;",
            f"extern {name} (libm)")


def _math2_extern(name):
    return (DOUBLE, [DOUBLE, DOUBLE],
            f"extern function {name}(x: double, y: double): double;",
            f"extern {name} (libm)")


def _mathf_extern(name):
    return (FLOAT, [FLOAT],
            f"extern function {name}(x: float): float;",
            f"extern {name} (libm)")


LIBC_EXTERN = {
    "abs": (INT, [INT], "extern function abs(x: int): int;",
            "extern abs"),
    "labs": (LONG, [LONG], "extern function labs(x: long long): "
             "long long;", "extern labs"),
    "llabs": (LONG, [LONG], "extern function llabs(x: long long): "
              "long long;", "extern llabs"),
    "atoi": (INT, [("ptr", CHAR)],
             "extern function atoi(s: unsigned long long): int;",
             "extern atoi"),
    "atol": (LONG, [("ptr", CHAR)],
             "extern function atol(s: unsigned long long): long long;",
             "extern atol"),
    "atoll": (LONG, [("ptr", CHAR)],
              "extern function atoll(s: unsigned long long): "
              "long long;", "extern atoll"),
    "atof": (DOUBLE, [("ptr", CHAR)],
             "extern function atof(s: unsigned long long): double;",
             "extern atof"),
    "rand": (INT, [], "extern function rand(): int;", "extern rand"),
    "srand": (VOID, [UINT],
              "extern function srand(seed: unsigned int): void;",
              "extern srand"),
    "clock": (LONG, [], "extern function clock(): long long;",
              "extern clock"),
    "system": (INT, [("ptr", CHAR)],
               "extern function system(cmd: unsigned long long): int;",
               "extern system"),
}
for _m in ("sqrt", "fabs", "floor", "ceil", "sin", "cos", "tan",
           "asin", "acos", "atan", "exp", "log", "log10", "round",
           "trunc", "sinh", "cosh", "tanh", "cbrt"):
    LIBC_EXTERN[_m] = _math_extern(_m)
for _m in ("pow", "atan2", "fmod", "fmin", "fmax", "hypot"):
    LIBC_EXTERN[_m] = _math2_extern(_m)
for _m in ("sqrtf", "fabsf", "floorf", "ceilf", "sinf", "cosf",
           "expf", "logf"):
    LIBC_EXTERN[_m] = _mathf_extern(_m)
LIBC_EXTERN["powf"] = (FLOAT, [FLOAT, FLOAT],
                       "extern function powf(x: float, y: float): "
                       "float;", "extern powf (libm)")

LIBC_HELPERS = {
    "strtol": (LONG, [("ptr", CHAR), ("ptr", ("ptr", CHAR)), INT],
               "strtol", "parsing helper (extern name reserved)"),
    "strtoll": (LONG, [("ptr", CHAR), ("ptr", ("ptr", CHAR)), INT],
                "strtol", "parsing helper (extern name reserved)"),
    "strtoul": (ULONG, [("ptr", CHAR), ("ptr", ("ptr", CHAR)), INT],
                "strtoul", "parsing helper (extern name reserved)"),
    "strtod": (DOUBLE, [("ptr", CHAR), ("ptr", ("ptr", CHAR))],
               "strtod", "scan + extern atof helper"),
    "malloc": (("ptr", VOID), [SIZE_T], "malloc",
               "extern malloc with size header (UNSAFE)"),
    "calloc": (("ptr", VOID), [SIZE_T, SIZE_T], "calloc",
               "malloc + zero-fill helper (UNSAFE)"),
    "realloc": (("ptr", VOID), [("ptr", VOID), SIZE_T], "realloc",
                "malloc + copy helper (UNSAFE)"),
    "memcpy": (("ptr", VOID),
               [("ptr", VOID), ("ptr", VOID), SIZE_T], "memcpy",
               "byte-loop helper (UNSAFE)"),
    "memmove": (("ptr", VOID),
                [("ptr", VOID), ("ptr", VOID), SIZE_T], "memmove",
                "byte-loop helper (UNSAFE)"),
    "memset": (("ptr", VOID), [("ptr", VOID), INT, SIZE_T], "memset",
               "byte-loop helper (UNSAFE)"),
    "memcmp": (INT, [("ptr", VOID), ("ptr", VOID), SIZE_T], "memcmp",
               "byte-loop helper (UNSAFE)"),
    "memchr": (("ptr", VOID), [("ptr", VOID), INT, SIZE_T], "memchr",
               "byte-loop helper (UNSAFE)"),
    "strlen": (SIZE_T, [("ptr", CHAR)], "strlen",
               "byte-loop helper (UNSAFE)"),
    "strcmp": (INT, [("ptr", CHAR), ("ptr", CHAR)], "strcmp",
               "byte-loop helper (UNSAFE)"),
    "strncmp": (INT, [("ptr", CHAR), ("ptr", CHAR), SIZE_T], "strncmp",
                "byte-loop helper (UNSAFE)"),
    "strcpy": (("ptr", CHAR), [("ptr", CHAR), ("ptr", CHAR)], "strcpy",
               "byte-loop helper (UNSAFE, unbounded)"),
    "strncpy": (("ptr", CHAR),
                [("ptr", CHAR), ("ptr", CHAR), SIZE_T], "strncpy",
                "byte-loop helper (UNSAFE)"),
    "strcat": (("ptr", CHAR), [("ptr", CHAR), ("ptr", CHAR)], "strcat",
               "byte-loop helper (UNSAFE, unbounded)"),
    "strncat": (("ptr", CHAR),
                [("ptr", CHAR), ("ptr", CHAR), SIZE_T], "strncat",
                "byte-loop helper (UNSAFE)"),
    "strdup": (("ptr", CHAR), [("ptr", CHAR)], "strdup",
               "malloc + copy helper (UNSAFE)"),
    "strchr": (("ptr", CHAR), [("ptr", CHAR), INT], "strchr",
               "byte-loop helper (UNSAFE)"),
    "strrchr": (("ptr", CHAR), [("ptr", CHAR), INT], "strrchr",
                "byte-loop helper (UNSAFE)"),
    "strstr": (("ptr", CHAR), [("ptr", CHAR), ("ptr", CHAR)], "strstr",
               "byte-loop helper (UNSAFE)"),
    "strtok": (("ptr", CHAR), [("ptr", CHAR), ("ptr", CHAR)], "strtok",
               "stateful byte-loop helper (UNSAFE: modifies the "
               "buffer in place, static scan state, NULL first "
               "argument continues the previous scan)"),
    "strtok_r": (("ptr", CHAR),
                 [("ptr", CHAR), ("ptr", CHAR), ("ptr", ("ptr", CHAR))],
                 "strtok_r",
                 "stateful byte-loop helper (UNSAFE: modifies the "
                 "buffer in place, scan state in caller's saveptr, "
                 "NULL first argument continues the previous scan)"),
}

LIBC_SPECIAL = {
    "printf", "fprintf", "sprintf", "snprintf", "puts", "fputs",
    "putchar", "fputc", "getchar", "assert", "exit", "abort", "free",
    "time", "perror", "isdigit", "isalpha", "isalnum", "isspace",
    "isupper", "islower", "isxdigit", "isprint", "isgraph", "isblank",
    "iscntrl", "ispunct", "toupper", "tolower",
    "isnan", "isinf", "isfinite",
}

LIBC = LIBC_SPECIAL | set(LIBC_EXTERN) | set(LIBC_HELPERS)

LIBC_SIGNATURES = {}
for _name, (_ret, _params, _decl, _map) in LIBC_EXTERN.items():
    LIBC_SIGNATURES[_name] = (_ret, _params)
for _name, (_ret, _params, _helper, _map) in LIBC_HELPERS.items():
    LIBC_SIGNATURES[_name] = (_ret, _params)
LIBC_SIGNATURES.update({
    "printf": (INT, []), "fprintf": (INT, []), "sprintf": (INT, []),
    "snprintf": (INT, []), "puts": (INT, [("ptr", CHAR)]),
    "putchar": (INT, [INT]), "getchar": (INT, []),
    "exit": (VOID, [INT]), "abort": (VOID, []),
    "free": (VOID, [("ptr", VOID)]), "time": (LONG, [("ptr", LONG)]),
})
