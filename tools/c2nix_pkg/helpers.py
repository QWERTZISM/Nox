"""c2nix_pkg: runtime helpers emitted into the output (merged).

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .helpers_a import HELPERS_A
from .helpers_b import HELPERS_B


HELPERS = HELPERS_A | HELPERS_B
# write_cstr_prec_limit also needs calloc
HELPERS["write_cstr_prec_limit"] = (
    ["write_cstr_prec", "calloc"], {},
    HELPERS["write_cstr_prec_limit"][2])
