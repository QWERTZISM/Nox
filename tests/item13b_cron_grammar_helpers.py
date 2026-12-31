# SPDX-License-Identifier: MIT
"""Helpers for tests/item13b_cron_grammar.py: cron/grammar oracles and case generators,
extracted verbatim to keep each file under the
1200-line cap. The suite entry point stays
tests/item13b_cron_grammar.py; it imports these names back."""
import calendar
from datetime import datetime, timedelta, timezone


def nix_str(s):
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def bstr(v):
    return "true" if v else "false"


def epoch_of(y, mo, d, h=0, mi=0, s=0):
    return calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0))


# ------------------------------------------------ cron oracle
MONTHS = {n: i + 1 for i, n in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL",
     "AUG", "SEP", "OCT", "NOV", "DEC"])}
DOWS = {n: i for i, n in enumerate(
    ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"])}
ALIASES = {
    "@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *", "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *", "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}
FIELD_RANGE = [(0, 59), (0, 59), (0, 23), (1, 31),
               (1, 12), (0, 7)]


class CronOracle:
    """Field-set oracle from the documented spec."""

    def __init__(self, expr):
        expr = ALIASES.get(expr.strip(), expr.strip())
        fields = expr.split()
        assert len(fields) in (5, 6), expr
        self.has_seconds = len(fields) == 6
        kinds = list(range(0, 6)) if self.has_seconds \
            else list(range(1, 6))
        self.sets = {0: {0}}
        self.star = {}
        self.dom_last = False
        self.dow_last = set()
        self.dow_nth = {}
        for kind, text in zip(kinds, fields):
            self.sets[kind] = self.parse_field(kind, text)
        self.tods = sorted(
            h * 3600 + m * 60 + s
            for h in self.sets[2] for m in self.sets[1]
            for s in self.sets[0])

    def value(self, kind, tok):
        if tok.isdigit():
            return int(tok)
        table = MONTHS if kind == 4 else DOWS
        return table[tok.upper()]

    def parse_field(self, kind, text):
        lo, hi = FIELD_RANGE[kind]
        self.star[kind] = text.startswith("*") \
            or text == "?"
        if text == "?":
            return {v % 7 if kind == 5 else v
                    for v in range(lo, hi + 1)}
        out = set()
        for elem in text.split(","):
            if kind == 3 and elem.upper() == "L":
                self.dom_last = True
                continue
            if kind == 5 and elem.upper() == "L":
                self.dow_last.add(6)
                continue
            if kind == 5 and elem.upper().endswith("L") \
                    and "#" not in elem:
                v = self.value(kind, elem[:-1])
                self.dow_last.add(v % 7)
                continue
            if kind == 5 and "#" in elem:
                a, b = elem.split("#")
                v = self.value(kind, a)
                self.dow_nth.setdefault(int(b),
                                        set()).add(v % 7)
                continue
            base, slash, step = elem.partition("/")
            step = int(step) if slash else 1
            if base == "*":
                a, b = lo, hi
            elif "-" in base:
                x, y = base.split("-")
                a = self.value(kind, x)
                b = self.value(kind, y)
            else:
                a = self.value(kind, base)
                b = hi if slash else a
            for v in range(a, b + 1, step):
                out.add(v % 7 if kind == 5 else v)
        return out

    def day_matches(self, day):
        # day: datetime.date; cron dow Sunday=0.
        if day.month not in self.sets[4]:
            return False
        dim = calendar.monthrange(day.year, day.month)[1]
        dow = (day.weekday() + 1) % 7
        dom_ok = day.day in self.sets[3] or (
            self.dom_last and day.day == dim)
        dow_ok = dow in self.sets[5] \
            or (dow in self.dow_last and day.day + 7 > dim) \
            or dow in self.dow_nth.get(
                (day.day - 1) // 7 + 1, set())
        if self.star[3] or self.star[5]:
            return dom_ok and dow_ok
        return dom_ok or dow_ok

    def matches_local(self, dt):
        return dt.second in self.sets[0] \
            and dt.minute in self.sets[1] \
            and dt.hour in self.sets[2] \
            and self.day_matches(dt.date())

    def matches(self, epoch, offset):
        dt = datetime.fromtimestamp(epoch + offset,
                                    timezone.utc)
        return self.matches_local(dt)

    def search(self, epoch, offset, direction):
        local = epoch + offset + direction
        day0, tod = divmod(local, 86400)
        base = datetime.fromtimestamp(day0 * 86400,
                                      timezone.utc).date()
        for i in range(4401):
            day = base + timedelta(days=direction * i)
            if not self.day_matches(day):
                continue
            bound = tod if i == 0 else (
                0 if direction > 0 else 86399)
            cands = [t for t in self.tods
                     if (t >= bound if direction > 0
                         else t <= bound)]
            if cands:
                t = cands[0] if direction > 0 else cands[-1]
                days = (day - datetime(1970, 1, 1).date()).days
                return days * 86400 + t - offset
        return None

    def next_after(self, epoch, offset=0):
        return self.search(epoch, offset, 1)

    def prev_before(self, epoch, offset=0):
        return self.search(epoch, offset, -1)


def brute_next(expr, epoch, offset, max_days=4):
    """Minute scan, independent of the oracle search."""
    oracle = CronOracle(expr)
    assert not oracle.has_seconds
    t = epoch + 1
    t += (60 - t % 60) % 60
    limit = epoch + max_days * 86400
    while t <= limit:
        if oracle.matches(t, offset):
            return t
        t += 60
    return None


CRON_EXPRS = [
    "* * * * *", "*/15 * * * *", "0 * * * *",
    "30 4 * * *", "0 0 * * *", "0 0 1 * *",
    "0 0 29 2 *", "0 0 31 1,3,5,7,8,10,12 *",
    "0 9-17 * * MON-FRI", "0 0 * * 0", "0 0 * * 7",
    "0 0 * * SUN", "15,45 8,20 * * *",
    "0 0 13 * FRI", "0 0 */2 * FRI", "0 0 1-7 * MON",
    "0 0 L * *", "0 0 15,L * *", "0 0 * * 5L",
    "0 0 * * FRIL", "0 0 * * L", "30 6 * * 1#1",
    "30 6 * * 5#3", "0 0 * JAN,MAR,MAY *",
    "0 0 1 JAN *", "*/7 */5 * * *", "5/20 * * * *",
    "0 0 ? * MON", "0 0 15 * ?", "0 0 ? * ?",
    "30 * * * * *", "*/20 * * * * *",
    "15 30 4 * * *", "0 0 0 29 2 *",
    "@daily", "@hourly", "@weekly", "@monthly",
    "@yearly", "0 0 31 4 *", "0 0 30 2 *",
    "59 23 31 12 *", "0 0 1 1 *", "0 12 * * SAT,SUN",
    "0 0 * * MON,WED,FRI", "10-50/10 * * * *",
]
CRON_EPOCHS = [
    epoch_of(2024, 1, 1), epoch_of(2024, 2, 28, 23, 59),
    epoch_of(2023, 12, 31, 23, 59, 30),
    epoch_of(2025, 6, 15, 12, 34, 56),
    epoch_of(2096, 3, 1), epoch_of(2024, 3, 10, 6, 30),
]
CRON_OFFSETS = [0, 19800, -18000, 20700, 3600, -12600]


# ------------------------------------------------ grammar oracles
def sexp_escape(text):
    out = []
    for ch in text:
        b = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif b < 32 or b == 127:
            out.append(f"\\x{b:02x}")
        else:
            out.append(ch)
    return "".join(out)


def render_sexp(node):
    name, text, children = node
    if not children:
        return f'({name} "{sexp_escape(text)}")'
    inner = " ".join(render_sexp(c) for c in children)
    return f"({name} {inner})"


class ArithOracle:
    """Recursive descent mirroring the documented
    capture structure of peg_arithmetic_grammar."""

    def __init__(self, text):
        self.s = text
        self.i = 0

    def ws(self):
        while self.i < len(self.s) \
                and self.s[self.i] in " \t\n\r":
            self.i += 1

    def parse(self):
        node = self.expr()
        if node is None:
            return None
        self.ws()
        if self.i != len(self.s):
            return None
        return node

    def expr(self):
        first = self.term()
        if first is None:
            return None
        children = [first]
        start = self.i
        while True:
            save = self.i
            self.ws()
            if self.i < len(self.s) \
                    and self.s[self.i] in "+-":
                op = self.s[self.i]
                self.i += 1
                rhs = self.term()
                if rhs is None:
                    self.i = save
                    break
                children.append(("op", op, []))
                children.append(rhs)
            else:
                self.i = save
                break
        return ("expr", self.s[start:self.i], children)

    def term(self):
        first = self.factor()
        if first is None:
            return None
        children = [first]
        while True:
            save = self.i
            self.ws()
            if self.i < len(self.s) \
                    and self.s[self.i] in "*/%":
                op = self.s[self.i]
                self.i += 1
                rhs = self.factor()
                if rhs is None:
                    self.i = save
                    break
                children.append(("op", op, []))
                children.append(rhs)
            else:
                self.i = save
                break
        return ("term", "", children)

    def factor(self):
        self.ws()
        if self.i >= len(self.s):
            return None
        ch = self.s[self.i]
        if ch == "-":
            self.i += 1
            inner = self.factor()
            if inner is None:
                return None
            return ("neg", "", [inner])
        if ch.isdigit():
            start = self.i
            while self.i < len(self.s) \
                    and self.s[self.i].isdigit():
                self.i += 1
            if self.i < len(self.s) \
                    and self.s[self.i] == ".":
                j = self.i + 1
                if j < len(self.s) \
                        and self.s[j].isdigit():
                    self.i = j
                    while self.i < len(self.s) \
                            and self.s[self.i].isdigit():
                        self.i += 1
            return ("num", self.s[start:self.i], [])
        if ch == "(":
            self.i += 1
            inner = self.expr()
            if inner is None:
                return None
            self.ws()
            if self.i >= len(self.s) \
                    or self.s[self.i] != ")":
                return None
            self.i += 1
            return inner
        return None


class JsonOracle:
    """Recursive descent mirroring peg_json_grammar."""

    def __init__(self, text):
        self.s = text
        self.i = 0

    def ws(self):
        while self.i < len(self.s) \
                and self.s[self.i] in " \t\n\r":
            self.i += 1

    def parse(self):
        node = self.value()
        if node is None:
            return None
        self.ws()
        if self.i != len(self.s):
            return None
        return node

    def value(self):
        self.ws()
        if self.i >= len(self.s):
            return None
        ch = self.s[self.i]
        if ch == "{":
            return self.obj()
        if ch == "[":
            return self.arr()
        if ch == '"':
            return self.string()
        if ch == "-" or ch.isdigit():
            return self.number()
        for word in ("true", "false", "null"):
            if self.s.startswith(word, self.i):
                self.i += len(word)
                return (word, word, [])
        return None

    def obj(self):
        start = self.i
        self.i += 1
        self.ws()
        children = []
        if self.i < len(self.s) and self.s[self.i] == "}":
            self.i += 1
            return ("object", self.s[start:self.i],
                    children)
        while True:
            pair = self.pair()
            if pair is None:
                return None
            children.append(pair)
            self.ws()
            if self.i < len(self.s) \
                    and self.s[self.i] == ",":
                self.i += 1
                continue
            break
        self.ws()
        if self.i >= len(self.s) or self.s[self.i] != "}":
            return None
        self.i += 1
        return ("object", self.s[start:self.i], children)

    def pair(self):
        self.ws()
        key = self.string()
        if key is None:
            return None
        self.ws()
        if self.i >= len(self.s) or self.s[self.i] != ":":
            return None
        self.i += 1
        val = self.value()
        if val is None:
            return None
        return ("pair", "", [key, val])

    def arr(self):
        start = self.i
        self.i += 1
        self.ws()
        children = []
        if self.i < len(self.s) and self.s[self.i] == "]":
            self.i += 1
            return ("array", self.s[start:self.i],
                    children)
        while True:
            val = self.value()
            if val is None:
                return None
            children.append(val)
            self.ws()
            if self.i < len(self.s) \
                    and self.s[self.i] == ",":
                self.i += 1
                continue
            break
        self.ws()
        if self.i >= len(self.s) or self.s[self.i] != "]":
            return None
        self.i += 1
        return ("array", self.s[start:self.i], children)

    def string(self):
        if self.i >= len(self.s) or self.s[self.i] != '"':
            return None
        start = self.i
        self.i += 1
        while self.i < len(self.s):
            ch = self.s[self.i]
            if ch == '"':
                self.i += 1
                return ("string", self.s[start:self.i],
                        [])
            if ch == "\\":
                if self.i + 1 >= len(self.s):
                    return None
                esc = self.s[self.i + 1]
                if esc == "u":
                    hexpart = self.s[self.i + 2:self.i + 6]
                    if len(hexpart) != 4 or any(
                            c not in
                            "0123456789abcdefABCDEF"
                            for c in hexpart):
                        return None
                    self.i += 6
                elif esc in '"\\/bfnrt':
                    self.i += 2
                else:
                    return None
            elif ord(ch) < 32:
                return None
            else:
                self.i += 1
        return None

    def number(self):
        start = self.i
        if self.s[self.i] == "-":
            self.i += 1
        if self.i >= len(self.s):
            return None
        if self.s[self.i] == "0":
            self.i += 1
        elif self.s[self.i] in "123456789":
            while self.i < len(self.s) \
                    and self.s[self.i].isdigit():
                self.i += 1
        else:
            return None
        if self.i < len(self.s) and self.s[self.i] == ".":
            j = self.i + 1
            if j >= len(self.s) \
                    or not self.s[j].isdigit():
                return None
            self.i = j
            while self.i < len(self.s) \
                    and self.s[self.i].isdigit():
                self.i += 1
        if self.i < len(self.s) \
                and self.s[self.i] in "eE":
            j = self.i + 1
            if j < len(self.s) and self.s[j] in "+-":
                j += 1
            if j >= len(self.s) \
                    or not self.s[j].isdigit():
                return None
            self.i = j
            while self.i < len(self.s) \
                    and self.s[self.i].isdigit():
                self.i += 1
        return ("number", self.s[start:self.i], [])


def gen_arith(rng, depth=0):
    if depth > 3 or rng.random() < 0.35:
        if rng.random() < 0.3:
            return f"{rng.randint(0,99)}.{rng.randint(0,99)}"
        return str(rng.randint(0, 999))
    kind = rng.random()
    if kind < 0.15:
        return "-" + gen_arith(rng, depth + 1)
    if kind < 0.3:
        return "(" + gen_arith(rng, depth + 1) + ")"
    op = rng.choice("+-*/%")
    left = gen_arith(rng, depth + 1)
    right = gen_arith(rng, depth + 1)
    sp1 = rng.choice(["", " ", "  "])
    sp2 = rng.choice(["", " ", "\t"])
    return f"{left}{sp1}{op}{sp2}{right}"


def gen_json_value(rng, depth=0):
    choices = ["int", "float", "str", "bool", "null"]
    if depth < 3:
        choices += ["list", "dict", "list", "dict"]
    kind = rng.choice(choices)
    if kind == "int":
        return rng.randint(-100000, 100000)
    if kind == "float":
        return rng.choice([0.5, -1.25, 3.14159, 1e10,
                           2.5e-7, 100.0])
    if kind == "str":
        return rng.choice([
            "", "hello", "a\"b", "back\\slash",
            "line\nbreak", "tab\there", "héllo",
            "snowman ☃", "ctrlx", "/path/to"])
    if kind == "bool":
        return rng.choice([True, False])
    if kind == "null":
        return None
    if kind == "list":
        return [gen_json_value(rng, depth + 1)
                for _ in range(rng.randint(0, 4))]
    return {rng.choice(["a", "b", "key", "x y", "é"]):
            gen_json_value(rng, depth + 1)
            for _ in range(rng.randint(0, 3))}
