#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Minimal adapter for the system libz3 when the z3 CLI is absent."""
import ctypes as c
import ctypes.util
import sys
from pathlib import Path

lib = c.CDLL(c.util.find_library("z3") or "libz3.so.4")
ptr = c.c_void_p
def bind(name, result, *args):
    fn = getattr(lib, "Z3_" + name)
    fn.restype = result
    fn.argtypes = args
    return fn

if sys.argv[1:] == ["--version"]:
    print(bind("get_full_version", c.c_char_p)().decode())
    sys.exit()
cfg = bind("mk_config", ptr)()
ctx = bind("mk_context", ptr, ptr)(cfg)
bind("del_config", None, ptr)(cfg)
try:
    data = Path(sys.argv[1]).read_bytes()
    run = bind("eval_smtlib2_string", c.c_char_p, ptr, c.c_char_p)
    print(run(ctx, data).decode(), end="")
finally:
    bind("del_context", None, ptr)(ctx)
