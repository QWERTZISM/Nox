"""c2nix_pkg: Emitter assembled from its section mixins.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .emitter_call import EmitterCallMixin
from .emitter_core import EmitterCoreMixin
from .emitter_decl_stmt import EmitterDeclStmtMixin
from .emitter_expr import EmitterExprMixin
from .emitter_program import EmitterProgramMixin


class Emitter(EmitterCoreMixin, EmitterExprMixin,
              EmitterDeclStmtMixin, EmitterCallMixin,
              EmitterProgramMixin):
    """The C-to-Nox emitter (methods split across emitter_* mixins)."""
