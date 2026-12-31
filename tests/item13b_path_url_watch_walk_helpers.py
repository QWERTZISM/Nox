# SPDX-License-Identifier: MIT
"""Helpers for tests/item13b_path_url_watch_walk.py: path/url helpers, oracles and corpora,
extracted verbatim to keep each file under the
1200-line cap. The suite entry point stays
tests/item13b_path_url_watch_walk.py; it imports these names back."""
import json
import posixpath
import random
from pathlib import PurePosixPath
from urllib.parse import unquote


def lit(text):
    return json.dumps(text, ensure_ascii=False)


ENC_HELPERS = """
function enc(s:String):string {
    if s.length()==0 {return "%00";}
    let e=url_percent_encode(s.to_string());
    return e.to_string();
}
function enc_opt(o:Option<String>):string {
    if o.is_none() {return "%01";}
    return enc(o.take());
}
function enc_opt_ll(o:Option<long long>):string {
    if o.is_none() {return "none";}
    let out=String();
    out.append_i64(o.take());
    return out.to_string();
}
"""


def dec(field):
    if field == "%00":
        return ""
    if field == "%01":
        return None
    return unquote(field)


# -------------------------------------------------- path
def path_corpus():
    fixed = [
        "", ".", "..", "/", "//", "///", "//a/b", "a/",
        "a//b", "./a", "a/./b", "a/../b", "../a", "a/..",
        ".bashrc", "a.", "a.tar.gz", ".a.b", "..a",
        "a..b", "...", "سلام/دنیا.txt", "a b/c d", "-",
        "~", "a/.hidden", "/a/b/c.txt", "a/b/c/",
        "../../x", "/../x", "/a/../../x", "a/../../b",
        "//../x", ".gitignore", "x.tar.bz2", "noext",
        "a/.", "a/..", "./.././x", "داده/پروندهٔ نهایی.md",
        "a/b/../../../c", "/a/b/../../../c", "..hidden",
        "a...b", ".a", "a/.b.c", "sp ace/file name.txt",
    ]
    rng = random.Random(13)
    pool = ["a", "bb", "ccc.txt", ".hidden", "..", ".",
            "سلام", "x-y_z", "file.tar.gz", "a b", "~",
            "داده.md", "v1.2", "...", "..a", "a."]
    generated = []
    for _ in range(140):
        depth = rng.randint(0, 5)
        parts = [rng.choice(pool) for _ in range(depth)]
        text = "/".join(parts)
        prefix = rng.choice(["", "/", "//", "./", "../"])
        suffix = rng.choice(["", "/", "//"])
        generated.append(prefix + text + suffix)
    return fixed + generated


def normalize_oracle(text):
    """posixpath.normpath, except absolute root escape
    is an error (the labelled divergence)."""
    p = PurePosixPath(text)
    if p.is_absolute():
        depth = 0
        for part in p.parts[1:]:
            if part == "..":
                depth -= 1
                if depth < 0:
                    return "err22"
            else:
                depth += 1
    return posixpath.normpath(text) if text else "."


# --------------------------------------------------- url
URL_VALID = [
    # (input, expected to_string) -- to_string follows
    # RFC recomposition + scheme/host lowercasing.
    ("http://a/b/c/d;p?q",
     "http://a/b/c/d;p?q"),
    ("HTTP://User:Pass@Host.COM:8080/a/b?x=1&y#frag",
     "http://User:Pass@host.com:8080/a/b?x=1&y#frag"),
    ("https://[::1]:443/p", "https://[::1]:443/p"),
    ("https://[2001:DB8::1]/p",
     "https://[2001:db8::1]/p"),
    ("mailto:someone@example.com",
     "mailto:someone@example.com"),
    ("a/b:c", "a/b:c"),
    ("./a:b", "./a:b"),
    ("//h/p", "//h/p"),
    ("?q", "?q"),
    ("#f", "#f"),
    ("", ""),
    ("http://h", "http://h/"),
    ("http://h?", "http://h/?"),
    ("http://h#", "http://h/#"),
    ("ftp://h/%41", "ftp://h/%41"),
    ("http://h/p%20q?x=%2f#y%41",
     "http://h/p%20q?x=%2f#y%41"),
    ("urn:isbn:0451450523", "urn:isbn:0451450523"),
    ("postgres://u:p@db.internal:5432/app?ssl=true",
     "postgres://u:p@db.internal:5432/app?ssl=true"),
    ("http://h/سلام", "http://h/سلام"),
    ("relative/path?query#frag",
     "relative/path?query#frag"),
    ("g;x=1/../y", "g;x=1/../y"),
    ("ws://h:80/socket", "ws://h:80/socket"),
    ("http://h:0/", "http://h:0/"),
    ("http://h:65535/", "http://h:65535/"),
    ("a+b-c.d://h/", "a+b-c.d://h/"),
]
URL_INVALID = [
    "http://h:/p",          # empty port (urllib: None)
    "http://h:99999/p",     # port range
    "http://h:abc/p",       # port digits
    "http://h:80x/p",
    "1http://x",            # scheme must start alpha
    "ht tp://x",            # space
    "http://h/p q",         # space in path
    "http://h/%zz",         # bad percent
    "http://h/%2",          # short percent
    "http://h/%",           # lone percent
    "http:///p",            # empty host
    "http://[::1/p",        # unclosed bracket
    "http://[xyz]/p",       # bad IPv6 chars/no colon
    "http://[127.0.0.1]/p",  # bracketed IPv4
    "http://h\\p",          # backslash
    "http://h/<x>",         # angle brackets
    "http://h/{x}",
    "http://h|p",
    ":noscheme",
    "http://user name@h/",
    "http://h/p?q=%zz",
    "http://h/p#f%2",
    "http://سلام.example/",  # non-ASCII host, no IDNA
    "http://user@h@evil/p",  # '@' inside userinfo
]
RFC_BASE = "http://a/b/c/d;p?q"
RFC_REFS = [
    ("g:h", "g:h"), ("g", "http://a/b/c/g"),
    ("./g", "http://a/b/c/g"),
    ("g/", "http://a/b/c/g/"),
    ("/g", "http://a/g"), ("//g", "http://g/"),
    ("?y", "http://a/b/c/d;p?y"),
    ("g?y", "http://a/b/c/g?y"),
    ("#s", "http://a/b/c/d;p?q#s"),
    ("g#s", "http://a/b/c/g#s"),
    ("g?y#s", "http://a/b/c/g?y#s"),
    (";x", "http://a/b/c/;x"),
    ("g;x", "http://a/b/c/g;x"),
    ("g;x?y#s", "http://a/b/c/g;x?y#s"),
    ("", "http://a/b/c/d;p?q"),
    (".", "http://a/b/c/"), ("./", "http://a/b/c/"),
    ("..", "http://a/b/"), ("../", "http://a/b/"),
    ("../g", "http://a/b/g"),
    ("../..", "http://a/"), ("../../", "http://a/"),
    ("../../g", "http://a/g"),
    ("../../../g", "http://a/g"),
    ("../../../../g", "http://a/g"),
    ("/./g", "http://a/g"), ("/../g", "http://a/g"),
    ("g.", "http://a/b/c/g."),
    (".g", "http://a/b/c/.g"),
    ("g..", "http://a/b/c/g.."),
    ("..g", "http://a/b/c/..g"),
    ("./../g", "http://a/b/g"),
    ("./g/.", "http://a/b/c/g/"),
    ("g/./h", "http://a/b/c/g/h"),
    ("g/../h", "http://a/b/c/h"),
    ("g;x=1/./y", "http://a/b/c/g;x=1/y"),
    ("g;x=1/../y", "http://a/b/c/y"),
    ("g?y/./x", "http://a/b/c/g?y/./x"),
    ("g?y/../x", "http://a/b/c/g?y/../x"),
    ("g#s/./x", "http://a/b/c/g#s/./x"),
    ("g#s/../x", "http://a/b/c/g#s/../x"),
    # Strict RFC: same-scheme refs are not merged
    # (urljoin diverges on both of these).
    ("http:g", "http:g"), ("http:", "http:"),
]
QUERY_CORPUS = [
    "", "a=1", "a=1&b=2", "a=1&&b&c=&d=e+f%20g",
    "q=سلام+دنیا", "a=%41%42", "x=1;x=2",
    "bare", "a=b=c", "=v", "k=", "a=+%2B",
    "name=John+Doe&age=30&city=Tehran%20City",
]
PERCENT_CORPUS = [
    "", "abcXYZ019-._~", "a b/c?d#e", "سلام",
    "100% sure!", "a+b=c&d", "a\tb\nc", "café",
]


# ------------------------------------------- walk/ignore
# (scenario name, [(base, gitignore text)],
#  [(candidate rel path, is_dir)])
GITIGNORE_SCENARIOS = [
    ("star-log-negation",
     [("", "*.log\n!important.log\n")],
     [("a.log", False), ("important.log", False),
      ("x/a.log", False), ("x/important.log", False),
      ("a.txt", False)]),
    ("dir-only",
     [("", "build/\n")],
     [("build", True), ("build/out.o", False),
      ("x/build", True), ("x/build/y", False),
      ("buildfile", False)]),
    ("anchored-root",
     [("", "/build\n")],
     [("build", True), ("x/build", True),
      ("build/y", False)]),
    ("anchored-middle",
     [("", "foo/bar\n")],
     [("foo/bar", False), ("x/foo/bar", False),
      ("foo/x/bar", False), ("foo/bar/baz", False)]),
    ("double-star-leading",
     [("", "**/foo\n")],
     [("foo", False), ("a/foo", False),
      ("a/b/foo", True), ("a/foobar", False)]),
    ("double-star-middle",
     [("", "a/**/b\n")],
     [("a/b", False), ("a/x/b", False),
      ("a/x/y/b", True), ("a/x/y", False)]),
    ("double-star-trailing",
     [("", "abc/**\n!abc/keep\n")],
     [("abc", True), ("abc/keep", False),
      ("abc/x", False), ("abc/x/y", False)]),
    ("double-star-alone",
     [("", "**\n")],
     [("a", False), ("a/b", False), ("c", True)]),
    ("doc-pdf",
     [("", "doc/**/*.pdf\n")],
     [("doc/a.pdf", False), ("doc/x/a.pdf", False),
      ("doc/x/y/a.txt", False), ("other/a.pdf", False)]),
    ("question",
     [("", "file?.txt\n")],
     [("file1.txt", False), ("file12.txt", False),
      ("file.txt", False), ("x/file9.txt", False)]),
    ("classes",
     [("", "[a-c].txt\n[!x].md\n[^y].rst\n")],
     [("a.txt", False), ("d.txt", False),
      ("x.md", False), ("z.md", False),
      ("y.rst", False), ("z.rst", False)]),
    ("posix-class",
     [("", "[[:digit:]].txt\n[[:alpha:]].md\n")],
     [("1.txt", False), ("a.txt", False),
      ("b.md", False), ("2.md", False)]),
    ("class-bracket-first",
     [("", "[]a].txt\n")],
     [("].txt", False), ("a.txt", False),
      ("b.txt", False)]),
    ("comments-escapes",
     [("", "# comment\n\\#hash\n\\!bang\n\n")],
     [("#hash", False), ("!bang", False),
      ("hash", False)]),
    ("trailing-space",
     [("", "foo\\ \nbar  \n")],
     [("foo ", False), ("foo", False),
      ("bar", False), ("bar ", False)]),
    ("reinclude-dirs-txt",
     [("", "*\n!*/\n!*.txt\n")],
     [("a.txt", False), ("dir", True),
      ("dir/a.txt", False), ("dir/b.log", False),
      ("top.log", False)]),
    ("parent-excluded",
     [("", "build/\n!build/keep.txt\n")],
     [("build", True), ("build/keep.txt", False)]),
    ("star-literal-escape",
     [("", "a\\*b\n")],
     [("a*b", False), ("axb", False)]),
    ("hidden",
     [("", ".*\n!.gitignore\n")],
     [(".hidden", False), (".gitignore", False),
      ("visible", False), ("x/.hidden", False)]),
    ("nested-override",
     [("", "*.log\n"), ("sub", "!keep.log\n")],
     [("a.log", False), ("sub/keep.log", False),
      ("sub/other.log", False),
      ("other/keep.log", False)]),
    ("nested-anchored",
     [("", ""), ("sub", "/only.txt\n")],
     [("sub/only.txt", False),
      ("sub/deep/only.txt", False),
      ("only.txt", False)]),
    ("crlf",
     [("", "*.log\r\n")],
     [("a.log", False), ("a.txt", False)]),
    ("persian",
     [("", "*.log\nسلام/\n")],
     [("داده.log", False), ("سلام", True),
      ("سلام/فایل.txt", False), ("داده.txt", False)]),
    ("space-names",
     [("", "my file.txt\n")],
     [("my file.txt", False), ("my", False)]),
    ("negation-order",
     [("", "*.txt\n!a.txt\na.txt\n")],
     [("a.txt", False), ("b.txt", False)]),
    ("dir-pattern-file-same-name",
     [("", "thing/\n")],
     [("thing", True)]),
]
