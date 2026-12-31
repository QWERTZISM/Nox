"""c2nix_pkg: AST parser.

Split mechanically from tools/c2nix.py; see that file's
docstring for the exact defined C subset.  Behaviour is
unchanged."""

from .common import Unsupported, err
from .preprocessor import parse_int_literal
from .semantics import const_eval_int
from .types import (BOOL, DOUBLE, FIXED_WIDTH, FLOAT, INT, LONG,
                    StructInfo, TYPE_KEYWORDS, UINT, ULONG, VOID,
                    is_float, node)


# --------------------------------------------------------------------------
# AST parser
# --------------------------------------------------------------------------

STORAGE_WORDS = {"typedef", "static", "extern", "register", "auto",
                 "inline", "_Noreturn", "__inline", "__inline__"}
QUAL_WORDS = {"const", "volatile", "restrict", "_Atomic", "__restrict",
              "__restrict__", "__const", "__volatile__", "_Thread_local",
              "thread_local"}


class Parser:
    def __init__(self, toks, filename):
        self.toks = toks
        self.i = 0
        self.filename = filename
        self.typedefs = {}     # name -> type
        # Qualifiers are not part of the type tuples, so a typedef's
        # top-level const (typedef char * const p) and, for pointer
        # typedefs, its pointee const (typedef const char *s) are
        # tracked alongside: `cint x` is const, `cstring p` is a
        # mutable pointer to const, `const intptr p` is a const
        # pointer (the qualifier applies to the typedef as a whole).
        self.typedef_const = {}          # name -> top-level const
        self.typedef_pointee_const = {}  # name -> pointee const
        self.structs = {}      # name -> StructInfo
        self.enums = {}        # name -> {enumerator: value}
        self.enumerators = {}  # enumerator name -> (value, enum name)
        self.anon_counter = 0
        # built-in typedefs available without headers in the subset
        for name, t in FIXED_WIDTH.items():
            self.typedefs[name] = t

    # -- token helpers -----------------------------------------------------
    def peek(self, k=0):
        j = min(self.i + k, len(self.toks) - 1)
        return self.toks[j]

    def next(self):
        t = self.toks[self.i]
        if self.i < len(self.toks) - 1:
            self.i += 1
        return t

    def at(self, text):
        return self.peek().text == text

    def accept(self, text):
        if self.at(text):
            return self.next()
        return None

    def expect(self, text):
        t = self.next()
        if t.text != text:
            err(t, f"expected '{text}', found "
                   f"{t.text if t.text else t.kind!r}")
        return t

    def expect_ident(self, what="identifier"):
        t = self.next()
        if t.kind != "ident":
            err(t, f"expected {what}")
        return t

    # -- top level ---------------------------------------------------------
    def parse_program(self):
        items = []
        while self.peek().kind != "eof":
            if self.accept(";"):
                continue
            items.extend(self.parse_external())
        return items

    def is_type_start(self, tok=None):
        t = tok or self.peek()
        if t.kind != "ident":
            return False
        return (t.text in TYPE_KEYWORDS or t.text in STORAGE_WORDS
                or t.text in QUAL_WORDS or t.text in self.typedefs)

    def parse_external(self):
        start = self.peek()
        if start.text == "_Static_assert":
            self.next()
            self.expect("(")
            cond = self.parse_assign_expr()
            msg = None
            if self.accept(","):
                mt = self.next()
                if mt.kind != "string":
                    err(mt, "_Static_assert message must be a string")
                msg = mt.value
            self.expect(")")
            self.expect(";")
            return [node("static_assert", start, cond=cond, msg=msg)]
        specs = self.parse_decl_specifiers()
        if self.accept(";"):
            # struct/enum definition or bare declaration
            return []
        items = []
        first = True
        while True:
            decl = self.parse_declarator(specs["type"], abstract_ok=False)
            if decl["type"][0] == "func":
                if specs["typedef"]:
                    err(start, "typedef of a function type is not in "
                               "the subset (function pointers)")
                if self.at("{"):
                    if not first:
                        err(start, "malformed function definition")
                    body = self.parse_block()
                    items.append(node("func_def", start,
                                      name=decl["name"],
                                      type=decl["type"], body=body,
                                      static=specs["static"]))
                    return items
                if self.is_type_start() and not self.at(";"):
                    err(self.peek(), "old-style (K&R) function definitions "
                                     "are not in the subset")
                items.append(node("func_decl", start, name=decl["name"],
                                  type=decl["type"],
                                  static=specs["static"]))
            else:
                init = None
                if self.accept("="):
                    init = self.parse_initializer()
                if specs["typedef"]:
                    self.register_typedef(specs, decl)
                    items.append(node("typedef", start, name=decl["name"],
                                      type=decl["type"]))
                else:
                    if specs["extern"] and init is None:
                        err(start, f"extern variable '{decl['name']}' "
                                   "defined in another translation unit "
                                   "is not in the subset")
                    items.append(node("global_decl", start,
                                      name=decl["name"],
                                      type=decl["type"], init=init,
                                      static=specs["static"],
                                      const=self.decl_is_const(specs,
                                                               decl),
                                      pointee_const=self.
                                      decl_pointee_const(specs, decl)))
            first = False
            if self.accept(","):
                continue
            self.expect(";")
            return items

    # -- declaration specifiers --------------------------------------------
    def parse_decl_specifiers(self):
        storage = {"typedef": False, "static": False, "extern": False,
                   "const": False, "volatile": False,
                   "typedef_const": False,
                   "typedef_pointee_const": False}
        words = []
        base_type = None
        saw_any = False
        while True:
            t = self.peek()
            if t.kind != "ident":
                break
            w = t.text
            if w in STORAGE_WORDS:
                self.next()
                saw_any = True
                if w == "typedef":
                    storage["typedef"] = True
                elif w == "static":
                    storage["static"] = True
                elif w == "extern":
                    storage["extern"] = True
                continue
            if w in QUAL_WORDS:
                self.next()
                saw_any = True
                if w == "const" or w == "__const":
                    storage["const"] = True
                elif w in ("volatile", "__volatile__"):
                    storage["volatile"] = True
                elif w == "_Atomic":
                    err(t, "_Atomic is not in the subset")
                elif w in ("_Thread_local", "thread_local"):
                    err(t, "thread-local storage is not in the subset")
                continue
            if w in ("struct", "union"):
                self.next()
                saw_any = True
                base_type = self.parse_struct_spec(w == "union", t)
                continue
            if w == "enum":
                self.next()
                saw_any = True
                base_type = self.parse_enum_spec(t)
                continue
            if w in TYPE_KEYWORDS and w not in FIXED_WIDTH:
                self.next()
                saw_any = True
                words.append(w)
                continue
            if w in self.typedefs and base_type is None and not words:
                self.next()
                saw_any = True
                base_type = self.typedefs[w]
                storage["typedef_const"] = \
                    self.typedef_const.get(w, False)
                storage["typedef_pointee_const"] = \
                    self.typedef_pointee_const.get(w, False)
                continue
            break
        if not saw_any:
            t = self.peek()
            err(t, f"expected a declaration, found "
                   f"{t.text if t.text else t.kind!r} (implicit int and "
                   "implicit function declarations are not in the subset)")
        if words:
            if base_type is not None:
                err(self.peek(), "malformed type specifiers")
            base_type = self.type_from_words(words)
        if base_type is None:
            err(self.peek(), "missing type in declaration")
        storage["type"] = base_type
        return storage

    def type_from_words(self, words):
        ws = list(words)
        if "long" in ws and "double" in ws:
            err(self.peek(), "long double is not in the subset")
        if "_Complex" in ws:
            err(self.peek(), "_Complex is not in the subset")
        if "void" in ws:
            if len(ws) != 1:
                err(self.peek(), "malformed void type")
            return VOID
        if "_Bool" in ws or "bool" in ws:
            return BOOL
        if "float" in ws:
            return FLOAT
        if "double" in ws:
            return DOUBLE
        signed = True
        if "unsigned" in ws:
            signed = False
        # 'signed' alone means int
        if "char" in ws:
            return ("int", 8, signed)
        if "short" in ws:
            return ("int", 16, signed)
        longs = ws.count("long")
        if longs >= 1:
            return ("int", 64, signed)
        if "int" in ws or "signed" in ws or "unsigned" in ws:
            return ("int", 32, signed)
        err(self.peek(), f"unknown type {' '.join(words)}")

    def parse_struct_spec(self, is_union, kw_tok):
        name = None
        if self.peek().kind == "ident":
            name = self.next().text
        if self.at("{"):
            self.next()
            if name is None:
                self.anon_counter += 1
                name = f"c2nix_anon{self.anon_counter}"
            info = self.structs.get(name)
            if info is None:
                info = StructInfo(name, is_union)
                self.structs[name] = info
            if info.defined:
                err(kw_tok, f"redefinition of struct {name}")
            fields = []
            field_const = {}
            while not self.at("}"):
                if self.peek().kind == "eof":
                    err(kw_tok, "unterminated struct definition")
                fspecs = self.parse_decl_specifiers()
                if self.accept(";"):
                    # anonymous struct/union member: not in subset unless
                    # it was just a nested definition
                    if fspecs["type"][0] in ("struct", "union"):
                        continue
                    err(kw_tok, "anonymous struct members are not in "
                                "the subset")
                while True:
                    if self.at(":"):
                        err(self.peek(), "bitfields are not in the subset")
                    decl = self.parse_declarator(fspecs["type"],
                                                 abstract_ok=False)
                    if self.at(":"):
                        err(self.peek(), "bitfields are not in the subset")
                    if decl["type"][0] == "func":
                        err(kw_tok, "function members are not in the subset")
                    fields.append((decl["name"], decl["type"],
                                   self.peek()))
                    field_const[decl["name"]] = \
                        self.decl_is_const(fspecs, decl)
                    if self.accept(","):
                        continue
                    break
                self.expect(";")
            self.expect("}")
            info.fields = fields
            info.field_const = field_const
            info.is_union = is_union
            info.defined = True
            return ("union" if is_union else "struct", name)
        if name is None:
            err(kw_tok, "expected struct name or definition")
        if name not in self.structs:
            self.structs[name] = StructInfo(name, is_union)
        return ("union" if is_union else "struct", name)

    def parse_enum_spec(self, kw_tok):
        name = None
        if self.peek().kind == "ident":
            name = self.next().text
        if self.at("{"):
            self.next()
            if name is None:
                self.anon_counter += 1
                name = f"c2nix_enum{self.anon_counter}"
            members = {}
            value = 0
            while not self.at("}"):
                idtok = self.expect_ident("enumerator name")
                if self.accept("="):
                    expr = self.parse_assign_expr()
                    value = const_eval_int(expr, self)
                    if value is None:
                        err(idtok, "enumerator value must be an integer "
                                   "constant expression")
                members[idtok.text] = value
                self.enumerators[idtok.text] = (value, name)
                value += 1
                if not self.accept(","):
                    break
            self.expect("}")
            self.enums[name] = members
            return ("enum", name)
        if name is None:
            err(kw_tok, "expected enum name or definition")
        return ("enum", name)

    # -- declarators ---------------------------------------------------------
    def parse_declarator(self, base_type, abstract_ok):
        # Pointer stars.  A qualifier after a star qualifies that
        # pointer itself: in `const char * const p` the specifier
        # const makes the pointee const and the qualifier after the
        # star makes p a const pointer; in `const char *p` only the
        # pointee is const and p stays mutable.  star_const[i] is
        # the const qualifier after the i-th star (left to right);
        # the last star is the outermost pointer.
        star_const = []
        while self.accept("*"):
            star_qual_const = False
            while self.peek().text in QUAL_WORDS:
                if self.peek().text in ("const", "__const"):
                    star_qual_const = True
                self.next()
            star_const.append(star_qual_const)
        stars = len(star_const)
        name = None
        inner = None
        if self.at("("):
            # parenthesized declarator or function-pointer declarator
            save = self.i
            self.next()
            if self.at("*"):
                err(self.peek(), "function pointers and pointers to "
                                 "arrays are not in the subset")
            inner = self.parse_declarator(base_type, abstract_ok)
            self.expect(")")
            name = inner["name"]
            suffix_type, suffix_kinds = \
                self.parse_declarator_suffixes(None)
            if not inner["star_const"] and not inner["suffix_kinds"]:
                # plain parenthesized name: `const char *(p)` is the
                # same declarator as `const char *p`
                t = base_type
                for _ in range(stars):
                    t = ("ptr", t)
                result_type = suffix_type(t) if suffix_type else t
                return {"name": name, "type": result_type,
                        "star_const": star_const,
                        "suffix_kinds": suffix_kinds}
            # suffixes apply to inner result below
            result_type = suffix_type(inner["type"]) \
                if suffix_type else inner["type"]
            for _ in range(stars):
                result_type = ("ptr", result_type)
            return {"name": name, "type": result_type,
                    "star_const": inner["star_const"] + star_const,
                    "suffix_kinds": suffix_kinds
                    or inner["suffix_kinds"]}
        if self.peek().kind == "ident" and self.peek().text not in \
                TYPE_KEYWORDS:
            name = self.next().text
        elif not abstract_ok:
            err(self.peek(), "expected a declarator name")
        result_type = base_type
        # suffixes bind tighter than stars: int *a[3] = array of ptr
        suffix_type, suffix_kinds = self.parse_declarator_suffixes(None)
        # build: apply stars first to base, then wrap suffixes outside?
        # C: declarator suffixes wrap the pointed-to type construction:
        #   int *a[3]  -> array(3, ptr(int))
        #   int (*a)[3] -> ptr(array)  (rejected above)
        #   int *f()   -> func returning ptr(int)
        #   int f()[3] -> illegal
        t = base_type
        for _ in range(stars):
            t = ("ptr", t)
        result_type = suffix_type(t) if suffix_type else t
        return {"name": name, "type": result_type,
                "star_const": star_const, "suffix_kinds": suffix_kinds}

    def decl_is_const(self, specs, decl):
        """Top-level const of the declared entity: may it be assigned
        to?  (For an array, the element const, since the array name
        itself is never assignable and elements are what get stored
        to.)  The specifier const qualifies the base type, so it
        only reaches the entity when no pointer star intervenes:
        `const char *p` is mutable, `char * const p` and
        `const char * const p` are not, `const int x` is, and
        `const intptr p` (typedef int *intptr) is a const pointer
        because the qualifier applies to the typedef as a whole."""
        return self._decl_const(specs, decl["star_const"],
                                decl["suffix_kinds"])

    def _decl_const(self, specs, star_const, suffix_kinds):
        if suffix_kinds:
            if suffix_kinds[0] == "func":
                return False
            # array: recurse to the element type construction
            return self._decl_const(specs, star_const,
                                    suffix_kinds[1:])
        if star_const:
            return star_const[-1]
        return bool(specs["const"] or specs.get("typedef_const"))

    def decl_pointee_const(self, specs, decl):
        """For a pointer declaration, is the pointed-to type const
        at its top level (`const char *p`, `char * const *pp`)?
        Only meaningful when decl["type"] is a pointer."""
        if decl["type"][0] != "ptr" or decl["suffix_kinds"]:
            return False
        star_const = decl["star_const"]
        if len(star_const) >= 2:
            return star_const[-2]
        if len(star_const) == 1:
            return bool(specs["const"]
                        or specs.get("typedef_const"))
        # pointer comes from a typedef: `cstring p` points to const,
        # `const cptr p` still points to mutable
        return bool(specs.get("typedef_pointee_const"))

    def register_typedef(self, specs, decl):
        self.typedefs[decl["name"]] = decl["type"]
        self.typedef_const[decl["name"]] = \
            self.decl_is_const(specs, decl)
        self.typedef_pointee_const[decl["name"]] = \
            self.decl_pointee_const(specs, decl)

    def parse_declarator_suffixes(self, _unused):
        """Return (wrap, kinds): a function wrapping a base type with
        [] / () suffixes (None if there are no suffixes) and the
        suffix kinds left to right.  Suffixes apply left to right
        as outermost-first: a[2][3] is array(2, array(3, elem))."""
        suffixes = []
        while True:
            if self.at("["):
                lb = self.next()
                # qualifiers inside brackets (static/const) are ignored
                while self.peek().text in ("static", "const", "volatile",
                                           "restrict"):
                    self.next()
                if self.accept("]"):
                    suffixes.append(("array", None, lb))
                else:
                    size_expr = self.parse_assign_expr()
                    self.expect("]")
                    suffixes.append(("array", size_expr, lb))
                continue
            if self.at("("):
                lp = self.next()
                params, variadic = self.parse_params(lp)
                suffixes.append(("func", params, variadic, lp))
                continue
            break
        if not suffixes:
            return None, []

        def wrap(base):
            t = base
            for suf in reversed(suffixes):
                if suf[0] == "array":
                    size = None
                    if suf[1] is not None:
                        size = const_eval_int(suf[1], self)
                        if size is None:
                            # VLA: keep the expression
                            t = ("vla", t, suf[1])
                            continue
                        if size < 0:
                            err(suf[2], "negative array size")
                    t = ("array", t, size)
                else:
                    _, params, variadic, lp = suf
                    if t[0] == "array":
                        err(lp, "function returning an array is not "
                                "valid C")
                    t = ("func", t, params, variadic)
            return t
        return wrap, [suf[0] for suf in suffixes]

    def parse_params(self, lp_tok):
        params = []
        variadic = False
        if self.at(")"):
            self.next()
            return params, variadic  # unspecified params: treat as ()
        if self.peek().text == "void" and self.peek(1).text == ")":
            self.next()
            self.next()
            return params, variadic
        while True:
            if self.at("..."):
                self.next()
                variadic = True
                self.expect(")")
                return params, variadic
            specs = self.parse_decl_specifiers()
            decl = self.parse_declarator(specs["type"], abstract_ok=True)
            ptype = decl["type"]
            if ptype[0] in ("array", "vla"):
                # array parameter decays to a pointer: the pointer
                # itself is mutable (`const int a[]` is a mutable
                # pointer to const elements), the element const
                # becomes the pointee const
                ptype = ("ptr", ptype[1])
                pconst = False
                pointee_const = self.decl_is_const(specs, decl)
            elif ptype[0] == "func":
                err(lp_tok, "function parameters (function pointers) are "
                            "not in the subset")
            else:
                pconst = self.decl_is_const(specs, decl)
                pointee_const = self.decl_pointee_const(specs, decl)
            params.append((decl["name"], ptype, pconst, pointee_const))
            if self.accept(","):
                continue
            self.expect(")")
            return params, variadic

    def parse_type_name(self):
        specs = self.parse_decl_specifiers()
        decl = self.parse_declarator(specs["type"], abstract_ok=True)
        return decl["type"]

    # -- initializers --------------------------------------------------------
    def parse_initializer(self):
        if self.at("{"):
            lb = self.next()
            items = []
            while not self.at("}"):
                designator = None
                if self.at("."):
                    self.next()
                    dtok = self.expect_ident("field designator")
                    designator = ("field", dtok.text)
                    self.expect("=")
                elif self.at("["):
                    self.next()
                    idx = self.parse_assign_expr()
                    self.expect("]")
                    self.expect("=")
                    designator = ("index", idx)
                items.append((designator, self.parse_initializer()))
                if not self.accept(","):
                    break
            self.expect("}")
            return node("init_list", lb, items=items)
        return self.parse_assign_expr()

    # -- statements ----------------------------------------------------------
    def parse_block(self):
        lb = self.expect("{")
        stmts = []
        while not self.at("}"):
            if self.peek().kind == "eof":
                err(lb, "unterminated block")
            stmts.extend(self.parse_statement())
        self.expect("}")
        return node("block", lb, stmts=stmts)

    def parse_statement(self):
        t = self.peek()
        if t.text == "{":
            return [self.parse_block()]
        if t.text == ";":
            self.next()
            return [node("empty", t)]
        if t.text == "if":
            self.next()
            self.expect("(")
            cond = self.parse_expr()
            self.expect(")")
            then = self.parse_statement()
            els = None
            if self.accept("else"):
                els = self.parse_statement()
            return [node("if", t, cond=cond, then=then, els=els)]
        if t.text == "while":
            self.next()
            self.expect("(")
            cond = self.parse_expr()
            self.expect(")")
            body = self.parse_statement()
            return [node("while", t, cond=cond, body=body)]
        if t.text == "do":
            self.next()
            body = self.parse_statement()
            wt = self.next()
            if wt.text != "while":
                err(wt, "expected 'while' after do-body")
            self.expect("(")
            cond = self.parse_expr()
            self.expect(")")
            self.expect(";")
            return [node("do", t, cond=cond, body=body)]
        if t.text == "for":
            self.next()
            self.expect("(")
            init = None
            if self.at(";"):
                self.next()
            elif self.is_type_start():
                init = self.parse_local_decl()
            else:
                init = [node("expr_stmt", t, expr=self.parse_expr())]
                self.expect(";")
            cond = None
            if not self.at(";"):
                cond = self.parse_expr()
            self.expect(";")
            step = None
            if not self.at(")"):
                step = self.parse_expr()
            self.expect(")")
            body = self.parse_statement()
            return [node("for", t, init=init, cond=cond, step=step,
                         body=body)]
        if t.text == "switch":
            self.next()
            self.expect("(")
            cond = self.parse_expr()
            self.expect(")")
            body = self.parse_statement()
            return [node("switch", t, cond=cond, body=body)]
        if t.text == "case":
            self.next()
            value = self.parse_assign_expr()
            self.expect(":")
            return [node("case", t, value=value)]
        if t.text == "default":
            self.next()
            self.expect(":")
            return [node("default", t)]
        if t.text == "break":
            self.next()
            self.expect(";")
            return [node("break", t)]
        if t.text == "continue":
            self.next()
            self.expect(";")
            return [node("continue", t)]
        if t.text == "return":
            self.next()
            expr = None
            if not self.at(";"):
                expr = self.parse_expr()
            self.expect(";")
            return [node("return", t, expr=expr)]
        if t.text == "goto":
            self.next()
            name = self.expect_ident("label name")
            self.expect(";")
            return [node("goto", t, name=name.text)]
        if t.text == "_Static_assert":
            self.next()
            self.expect("(")
            cond = self.parse_assign_expr()
            if self.accept(","):
                self.next()
            self.expect(")")
            self.expect(";")
            return [node("static_assert", t, cond=cond, msg=None)]
        if t.kind == "ident" and self.peek(1).text == ":":
            self.next()
            self.next()
            return [node("label", t, name=t.text)]
        if self.is_type_start():
            # declaration (but a typedef name could start an expression
            # statement like `Point(1,2);` -- that is not valid C as a
            # statement either, and `x = ...` starts with a variable;
            # a typedef name followed by an operator is an expression)
            if (t.text in self.typedefs and t.text not in TYPE_KEYWORDS
                    and self.peek(1).text in ("=", "(", "[", ".", "->",
                                              "++", "--", "+", "-", "*",
                                              "/", "%", "<", ">", "==",
                                              "!=", "&&", "||", "&", "|",
                                              "^", "?", ",", ";")):
                expr = self.parse_expr()
                self.expect(";")
                return [node("expr_stmt", t, expr=expr)]
            return self.parse_local_decl()
        expr = self.parse_expr()
        self.expect(";")
        return [node("expr_stmt", t, expr=expr)]

    def parse_local_decl(self):
        start = self.peek()
        specs = self.parse_decl_specifiers()
        if self.accept(";"):
            return []
        decls = []
        while True:
            decl = self.parse_declarator(specs["type"], abstract_ok=False)
            if decl["type"][0] == "func":
                decls.append(node("func_decl", start, name=decl["name"],
                                  type=decl["type"], static=False))
            else:
                init = None
                if self.accept("="):
                    init = self.parse_initializer()
                if specs["typedef"]:
                    self.register_typedef(specs, decl)
                    decls.append(node("typedef", start,
                                      name=decl["name"],
                                      type=decl["type"]))
                else:
                    decls.append(node("decl", start, name=decl["name"],
                                      type=decl["type"], init=init,
                                      static=specs["static"],
                                      const=self.decl_is_const(specs,
                                                               decl),
                                      pointee_const=self.
                                      decl_pointee_const(specs, decl),
                                      extern=specs["extern"]))
            if self.accept(","):
                continue
            self.expect(";")
            return decls

    # -- expressions ---------------------------------------------------------
    def parse_expr(self):
        left = self.parse_assign_expr()
        while self.at(","):
            op = self.next()
            right = self.parse_assign_expr()
            left = node("comma", op, left=left, right=right)
        return left

    ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
                  "<<=", ">>="}

    def parse_assign_expr(self):
        left = self.parse_ternary()
        if self.peek().text in self.ASSIGN_OPS:
            op = self.next()
            right = self.parse_assign_expr()
            return node("assign", op, op=op.text, left=left, right=right)
        return left

    def parse_ternary(self):
        cond = self.parse_binary(1)
        if self.at("?"):
            qt = self.next()
            then = self.parse_expr()
            self.expect(":")
            els = self.parse_ternary()
            return node("ternary", qt, cond=cond, then=then, els=els)
        return cond

    BIN_PREC = {
        "||": 1, "&&": 2, "|": 3, "^": 4, "&": 5,
        "==": 6, "!=": 6, "<": 7, ">": 7, "<=": 7, ">=": 7,
        "<<": 8, ">>": 8, "+": 9, "-": 9, "*": 10, "/": 10, "%": 10,
    }

    def parse_binary(self, min_prec):
        left = self.parse_unary()
        while True:
            op = self.peek().text
            prec = self.BIN_PREC.get(op, 0)
            if prec < min_prec:
                return left
            optok = self.next()
            right = self.parse_binary(prec + 1)
            left = node("binary", optok, op=op, left=left, right=right)

    def parse_unary(self):
        t = self.peek()
        if t.text in ("++", "--"):
            self.next()
            operand = self.parse_unary()
            return node("preinc", t, op=t.text, operand=operand)
        if t.text in ("-", "+", "!", "~", "*", "&"):
            self.next()
            operand = self.parse_unary()
            kind = {"-": "neg", "+": "pos", "!": "not", "~": "bitnot",
                    "*": "deref", "&": "addr"}[t.text]
            return node(kind, t, operand=operand)
        if t.text in ("sizeof", "_Alignof", "alignof"):
            self.next()
            if self.at("("):
                save = self.i
                self.next()
                if self.is_type_start():
                    typ = self.parse_type_name()
                    self.expect(")")
                    return node("sizeof_type" if t.text == "sizeof"
                                else "alignof_type", t, type=typ)
                self.i = save
            operand = self.parse_unary()
            return node("sizeof_expr" if t.text == "sizeof"
                        else "alignof_expr", t, operand=operand)
        if t.text == "(":
            # cast or compound literal or parenthesized expression
            save = self.i
            self.next()
            if self.is_type_start():
                typ = self.parse_type_name()
                self.expect(")")
                if self.at("{"):
                    init = self.parse_initializer()
                    return node("compound_literal", t, type=typ, init=init)
                operand = self.parse_unary()
                return node("cast", t, type=typ, operand=operand)
            self.i = save
        return self.parse_postfix()

    def parse_postfix(self):
        expr = self.parse_primary()
        while True:
            t = self.peek()
            if t.text == "(":
                self.next()
                args = []
                if not self.at(")"):
                    while True:
                        args.append(self.parse_assign_expr())
                        if not self.accept(","):
                            break
                self.expect(")")
                expr = node("call", t, func=expr, args=args)
                continue
            if t.text == "[":
                self.next()
                index = self.parse_expr()
                self.expect("]")
                expr = node("subscript", t, base=expr, index=index)
                continue
            if t.text in (".", "->"):
                self.next()
                field = self.expect_ident("member name")
                expr = node("member", t, base=expr, field=field.text,
                            arrow=(t.text == "->"))
                continue
            if t.text in ("++", "--"):
                self.next()
                expr = node("postinc", t, op=t.text, operand=expr)
                continue
            return expr

    def parse_primary(self):
        t = self.next()
        if t.kind == "number":
            return number_node(t)
        if t.kind == "char":
            return node("char_lit", t, value=t.value)
        if t.kind == "string":
            data = t.value
            while self.peek().kind == "string":
                data += self.next().value
            return node("string_lit", t, data=data)
        if t.kind == "ident":
            if t.text == "offsetof" and self.at("("):
                self.next()
                typ = self.parse_type_name()
                self.expect(",")
                field = self.expect_ident("offsetof field")
                self.expect(")")
                return node("offsetof", t, type=typ, field=field.text)
            return node("ident", t, name=t.text)
        if t.text == "(":
            expr = self.parse_expr()
            self.expect(")")
            return expr
        err(t, f"expected an expression, found "
               f"{t.text if t.text else t.kind!r}")


def number_node(tok):
    text = tok.text
    low = text.lower()
    # float?
    is_float = False
    if low.startswith("0x"):
        core = low[2:]
        if "." in core or "p" in core:
            is_float = True
    elif any(c in low for c in ".e") and not low.startswith("0b"):
        # 'e' could be... decimal only here
        is_float = True
    if is_float or (text[-1] in "fF" and not low.startswith("0x")
                    and any(c in low for c in ".e")):
        suffix_f = text[-1] in "fF"
        core = text[:-1] if suffix_f else text
        core = core.rstrip("lL")
        try:
            value = float.fromhex(core) if core.lower().startswith("0x") \
                else float(core)
        except ValueError:
            err(tok, f"malformed floating literal {text}")
        return node("float_lit", tok, value=value,
                    type=FLOAT if suffix_f else DOUBLE)
    try:
        value, suffix = parse_int_literal(text)
    except Unsupported:
        err(tok, f"malformed integer literal {text}")
    has_u = "u" in suffix
    longs = suffix.count("l")
    decimal = not (low.startswith("0x") or low.startswith("0b")
                   or (len(text) > 1 and text[0] == "0"
                       and text[1].isdigit()))
    typ = int_literal_type(value, has_u, longs, decimal, tok)
    return node("int_lit", tok, value=value, type=typ)


def int_literal_type(value, has_u, longs, decimal, tok):
    candidates = []
    if has_u and longs:
        candidates = [ULONG]
    elif has_u:
        candidates = [UINT, ULONG]
    elif longs >= 2:
        candidates = [LONG] if decimal else [LONG, ULONG]
    elif longs == 1:
        candidates = [LONG] if decimal else [LONG, ULONG]
    else:
        candidates = [INT, LONG] if decimal else [INT, UINT, LONG, ULONG]
    for t in candidates:
        bits, signed = t[1], t[2]
        limit = (1 << (bits - 1)) - 1 if signed else (1 << bits) - 1
        if value <= limit:
            return t
    err(tok, "integer literal is too large for its type")
