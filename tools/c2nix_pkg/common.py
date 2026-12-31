"""c2nix_pkg: shared constants and the located-error type.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""


SUBSET_VERSION = 1


class Unsupported(Exception):
    def __init__(self, line, col, message):
        super().__init__(message)
        self.line = line
        self.col = col
        self.message = message


def err(tok, message):
    raise Unsupported(tok.line, tok.col, message)
