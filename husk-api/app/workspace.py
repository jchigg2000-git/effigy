"""Blind-edit workspace: husk a source tree, let a model edit the husk, land the edits.

The service husks one string per request and can map a *diagnosis* back
(`POST /dehusk`). This module is the write path. It husks a whole directory with
the deterministic solutions composed -- comments and string literals become
placeholders, identifiers become `fpe` pseudonyms, file paths are enciphered
with the same cipher as the identifiers so the husk resolves against itself --
and it carries the edits a model makes to that husk back onto the real files.

    husk_tree(src, out)      source tree  -> husk tree + a private state directory
    land(out)                edited husk  -> a diff on the real source (or applies it)

What is guaranteed, and tested (tests/test_workspace.py):

  * Round trip. A file is only written to the husk after `_restore(husk)` has
    reproduced its source byte for byte. A file that fails is refused, not
    shipped approximately.
  * Line alignment. Every transform keeps the newline count, so husk line N is
    source line N. Landing replaces only the lines the editor changed; every
    other line is copied from the source, never re-derived.
  * Protected terms. A name the caller declares (`protect`) that survives
    anywhere in the husk, contents or paths, refuses the whole run.

What is NOT guaranteed: that the husk hides the problem domain. Control flow,
call graph, arity and coupling are preserved on purpose, and RSCH-1B measured
that structure alone identifies the domain well above chance (LIMITATIONS.md
§2.0.2). The husk removes the author's vocabulary, which is a different and
smaller claim. Numbers, external import paths, tool directives and the fixed
spared-word lists stay in plain text; `HuskReport.residue` lists them.

The state directory holds the re-identification maps and a pristine copy of the
husk. It re-identifies the source: it never goes where the husk goes.
"""

from __future__ import annotations

import contextlib
import dataclasses
import difflib
import hashlib
import json
import os
import re
import secrets
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from app.solutions import fpe
from app.solutions._husk_check import normalize_protected_terms
from app.solutions.literal_tagging import _RUNE_RE, _classify, _format_placeholder

FORMAT = 1
NOTE_NAME = "EFFIGY.md"

# Extension -> the name fpe's lexer table takes. Only these are husked; every
# other file is left out of the husk rather than copied in plain text.
LANGUAGES = {
    ".py": "python", ".pyi": "python",
    ".go": "go",
    ".js": "js", ".jsx": "jsx", ".mjs": "js", ".cjs": "js", ".ts": "ts", ".tsx": "tsx",
    ".c": "c", ".h": "c",
    ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp", ".hxx": "cpp",
    ".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".cs": "csharp", ".rs": "rust",
}
_JS = frozenset({"js", "jsx", "ts", "tsx"})
_C = frozenset({"c", "cpp"})

_SKIP_DIRS = frozenset({
    "node_modules", "__pycache__", "venv", "env", "dist", "build", "target",
    "vendor", "coverage", "site-packages",
})
_MAX_BYTES = 2_000_000

# Lexers under which a `#` token is a comment. Elsewhere it is a preprocessor
# directive, a Rust attribute or a shebang, all of which pass through verbatim.
_HASH_COMMENT_LEXERS = frozenset({"default", "python"})

# Comments a tool reads. Blanking one changes what the file means to its
# toolchain (a Go build tag, a type-checker suppression), so they stay verbatim
# and are listed in the residue.
_DIRECTIVE_RE = re.compile(
    r"go:\w|\+build\b|nolint\b|NOLINT|@ts-\w|eslint-|prettier-ignore|"
    r"(?:istanbul|c8|v8)\s+ignore|type:\s*ignore|noqa\b|pylint:|mypy:|pyright:|"
    r"ruff:|fmt:\s*(?:on|off|skip)|pragma\b|-\*-|coding[:=]|<reference\s|@jsx\s|"
    r"@(?:vitest|jest)-environment|clang-format\s|rustfmt::"
)
# The speech act of a comment survives as its placeholder class (O5 in
# husk-algorithms.md: marker density is itself an architectural signal).
_MARKER_RE = re.compile(r"@?(TODO|FIXME|HACK|XXX|BUG|NOTE|WARNING|DEPRECATED)\b", re.IGNORECASE)
# Directive prologues: a placeholder there changes how the file is compiled.
_KEEP_LITERALS = frozenset({"use strict", "use client", "use server"})

# One placeholder as _format_placeholder writes it, with the `+N` line suffix
# this module adds. `<seg>` is the only nested bracket (the crumb-3 skeleton).
_PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z-]*:(?:[^<>\n]|<seg>)*?\d+(?:\+\d+)?>")

# The same shape as fpe's identifier branch: 2+ characters, not digit-led.
_WORD_RE = re.compile(r"[^\W\d]\w+")

# Dot-separated parts of a file name that stay as they are: extensions, and the
# infixes tools key on (`x.test.tsx`, `x.d.ts`, `vite.config.ts`).
_KEEP_DOT_PARTS = frozenset(e.lstrip(".") for e in LANGUAGES) | frozenset({
    "json", "css", "scss", "html", "md", "sql", "svg", "test", "spec", "config",
    "d", "min", "mock", "stories", "module",
})
# File stems a toolchain resolves by name.
_KEEP_STEMS = frozenset({"index", "__init__", "__main__", "conftest", "mod"})


# Two-letter string prefixes (rb"...", Rf'...'). fpe's tokenizer reads one glued
# to a quote as part of the literal, so a pseudonym of that shape would not
# come back as an identifier.
_PREFIX_SHAPED = frozenset(a + b for a in "rRbBfFuUtT" for b in "rRbBfFuUtT")


def _tree_spared(languages: set[str], crumb_level: int) -> frozenset[str]:
    """One spared list for the whole tree: the words any of its languages
    spares, and the prefix shapes. fpe spares per lexer, so in a mixed tree
    `value` would stay plain in the Kotlin files and be enciphered in the
    TypeScript ones. Passing the union as options.spare keeps a name's
    treatment the same in every file, and, because spared words are reserved,
    keeps every pseudonym clear of a word that is plain somewhere else."""
    words = set(_PREFIX_SHAPED)
    for language in languages:
        words |= fpe._spared_words(crumb_level, fpe._lexer_for({"language": language}))
    return frozenset(words)


class WorkspaceError(Exception):
    """The run was refused. Nothing was written."""


# --------------------------------------------------------------------------
# tokens


def _split_literal(tok: str, lexer: fpe._Lexer) -> tuple[str, str, str] | None:
    """(prefix, quote, body) of a string-literal token as fpe's tokenizer hands
    it over, or None when the token is not one."""
    first = tok[0]
    if first in "\"'`":
        prefix = 0
    elif lexer.cs_interpolation and first in "$@":
        prefix = tok.find('"')
        if prefix < 0:
            return None
    elif head := fpe._FIELD_HEAD_RE.match(tok):
        prefix = head.end()
    else:
        return None
    rest = tok[prefix:]
    for q in ('"""', "'''"):
        if len(rest) >= 6 and rest.startswith(q) and rest.endswith(q):
            return tok[:prefix], q, rest[3:-3]
    q = rest[:1]
    if q and q in "\"'`" and len(rest) >= 2 and rest.endswith(q):
        return tok[:prefix], q, rest[1:-1]
    return None


def _split_raw(tok: str) -> tuple[str, str, str]:
    """(head, body, tail) of a Rust raw string token: r#"body"#."""
    i = tok.index('"')
    closer = len(tok) - 1 - tok[:i].count("#")
    return tok[:i + 1], tok[i + 1:closer], tok[closer:]


def _kind(tok: str, lexer: fpe._Lexer) -> str:
    if tok.startswith(("/*", "//")):
        return "comment"
    if tok.lstrip(" \t").startswith("#"):
        return "comment" if lexer.name in _HASH_COMMENT_LEXERS else "other"
    if _split_literal(tok, lexer) is not None:
        return "string"
    if tok[0].isalpha() or tok[0] == "_":
        return "ident"
    return "other"


_BLOCK_OPEN_RE = re.compile(r"/\*+!?[ \t]*")
_BLOCK_LEADER_RE = re.compile(r"[ \t]*(?:\*+(?!/)[ \t]*)?")
_BLOCK_CLOSE_RE = re.compile(r"[ \t]*\*/\Z")
_LINE_HEAD_RE = re.compile(r"(?://+!?|\#+!?)[ \t]*")
_TRAILING_RE = re.compile(r"[ \t\r]*\Z")


def _comment_lines(tok: str) -> Iterator[tuple[str, str, str]]:
    """(head, body, tail) for each line of a comment token. Head and tail are
    the delimiters and the whitespace around them; body is the prose.

    Only the first line of a block comment may open and only the last may
    close, so a delimiter nested mid-comment (Rust) is prose and is hidden with
    it, which keeps the nesting balanced."""
    lines = tok.split("\n")
    block = tok.startswith("/*")
    for i, line in enumerate(lines):
        if block and i == len(lines) - 1 and (m := _BLOCK_CLOSE_RE.search(line)):
            end = m.start()
        else:
            end = _TRAILING_RE.search(line).start()
        if not block:
            head = _LINE_HEAD_RE.match(line, 0, end)
        elif i == 0:
            head = _BLOCK_OPEN_RE.match(line, 0, end)
        else:
            head = _BLOCK_LEADER_RE.match(line, 0, end)
        start = head.end() if head else 0
        yield line[:start], line[start:end], line[end:]


# Code embedded in a literal (`{x}` in an f-string, `${x}` in a template) is
# held aside under a private-use mark while the text around it is rewritten.
_MARK_OPEN, _MARK_CLOSE = "\ue000", "\ue001"
_MARK_RE = re.compile(_MARK_OPEN + r"(\d+)" + _MARK_CLOSE)


def _marked(tok: str) -> bool:
    return _MARK_OPEN in tok or _MARK_CLOSE in tok


def _runs(body: str) -> list[tuple[bool, str]] | None:
    """A literal body whose embedded code is marked, as (is_code, text) runs.
    A code run is the whole hole, delimiters and format spec included:
    `{<mark>!r:>10}`, `${<mark>}`, `$<mark>`. None when a mark is not sitting in
    a hole this reads."""
    runs: list[tuple[bool, str]] = []
    pos = 0
    while m := _MARK_RE.search(body, pos):
        j = m.start()
        while j > pos and body[j - 1] in " \t\r\n":
            j -= 1
        if body.startswith("${", j - 2) and j - 2 >= pos:
            start, depth = j - 2, 1
        elif j - 1 >= pos and body[j - 1] == "{":
            start, depth = j - 1, 1
        elif j - 1 >= pos and body[j - 1] == "$":
            start, depth = j - 1, 0
        else:
            return None
        end = m.end()
        while depth:
            if end >= len(body):
                return None
            depth += {"{": 1, "}": -1}.get(body[end], 0)
            end += 1
        runs += [(False, body[pos:start]), (True, body[start:end])]
        pos = end
    runs.append((False, body[pos:]))
    return runs


def _unmark(text: str, held: list[str]) -> str:
    return _MARK_RE.sub(lambda m: held[int(m.group(1))], text)


# --------------------------------------------------------------------------
# forward: hide prose, then encipher identifiers


class _Vocabulary:
    """Placeholders for the whole tree. One content, one placeholder, in every
    file: a message repeated across four handlers reads as the same tag four
    times, which is the duplication a reviewer is looking for."""

    def __init__(self, crumb_level: int):
        self.crumb = crumb_level
        self._index: dict[tuple[str, str], int] = {}
        self._counters: dict[str, int] = {}
        # placeholder -> the one line of text it stands for
        self.placeholders: dict[str, str] = {}

    def _idx(self, counter: str, content: str) -> int:
        key = (counter, content)
        if key not in self._index:
            self._index[key] = self._counters.get(counter, 0)
            self._counters[counter] = self._index[key] + 1
        return self._index[key]

    def literal(self, content: str) -> str:
        """The placeholder text for a literal body. A body of N lines becomes N
        lines: the base tag, then `<TAG:n+i>` per continuation line with its
        indentation kept, so husk lines stay aligned with source lines."""
        klass = _classify(content)
        idx = self._idx("LIT" if self.crumb == 0 else klass, content)
        base = _format_placeholder(klass, idx, self.crumb, content)
        lines = content.split("\n")
        if len(lines) == 1:
            self.placeholders[base] = content
            return base
        out = []
        for i, line in enumerate(lines):
            cr = "\r" if line.endswith("\r") else ""
            core = line[:len(line) - len(cr)]
            piece = core if i == 0 else core.lstrip(" \t")
            indent = core[:len(core) - len(piece)]
            if not piece:
                out.append(indent + cr)
                continue
            key = base if i == 0 else f"{base[:-1]}+{i}>"
            self.placeholders[key] = piece
            out.append(indent + key + cr)
        return "\n".join(out)

    def comment(self, body: str) -> str:
        klass = "CMT"
        if self.crumb >= 1 and (m := _MARKER_RE.match(body)):
            klass = m.group(1).upper()
        key = f"<{klass}:{self._idx(klass, body)}>"
        self.placeholders[key] = body
        return key


@dataclass
class _Forward:
    """What one tree-wide husk run accumulates."""
    vocab: _Vocabulary
    imports: dict[str, str] = field(default_factory=dict)      # husked spec -> original
    external_imports: Counter = field(default_factory=Counter)
    directives: Counter = field(default_factory=Counter)

    def hide(self, text: str, lexer: fpe._Lexer, specs: dict[str, str | None],
             uses: dict[str, int]) -> str:
        """`text` with comment prose and string literals replaced. `specs` maps
        this file's import specifiers to their husked form, or None to keep;
        `uses` says how many times each is imported. Only that many literals,
        counted from the top of the file, are treated as the import: a later
        string that merely equals an import path is hidden like any other."""
        left = dict(uses)
        flat = dataclasses.replace(lexer, js_templates=False)
        nesting = 0

        def embedded(src: str) -> str:
            nonlocal nesting
            nesting += 1
            try:
                return fpe._substitute(src, replace, lexer if nesting < fpe._MAX_NESTING else flat,
                                       on_raw=raw)
            finally:
                nesting -= 1

        def around_code(tok: str) -> str | None:
            """A literal that carries code, with the code left in place (pass B
            enciphers it) and each run of text around it hidden. None when the
            token carries no code, or the result would not show the lexer the
            same holes: then the whole body is hidden, as for any literal."""
            if _marked(tok):
                return None
            held: list[str] = []

            def hold(src: str) -> str:
                held.append(embedded(src))
                return f"{_MARK_OPEN}{len(held) - 1}{_MARK_CLOSE}"

            marked = fpe._map_embedded_code(tok, lexer, hold)
            if marked is None or not held or (split := _split_literal(marked, lexer)) is None:
                return None
            prefix, quote, body = split
            if (runs := _runs(body)) is None:
                return None
            new = prefix + quote + _unmark("".join(
                run if is_code or not run else self.vocab.literal(run)
                for is_code, run in runs), held) + quote
            seen: list[str] = []
            fpe._map_embedded_code(new, lexer, lambda src: seen.append(src) or src)
            return new if seen == held else None

        def body_of(body: str, quote: str) -> str | None:
            if not body or body in _KEEP_LITERALS:
                return None
            if quote == "'" and _RUNE_RE.fullmatch(body):
                return None
            if left.get(body, 0) > 0:
                left[body] -= 1
                husked = specs[body]
                if husked is None:
                    self.external_imports[body] += 1
                    return None
                self.imports[husked] = body
                return husked
            return self.vocab.literal(body)

        def replace(tok: str) -> str:
            kind = _kind(tok, lexer)
            if kind == "comment":
                return self._hide_comment(tok)
            if kind == "string":
                prefix, quote, body = _split_literal(tok, lexer)
                if left.get(body, 0) <= 0 and (split := around_code(tok)) is not None:
                    return split
                hidden = body_of(body, quote)
                return tok if hidden is None else prefix + quote + hidden + quote
            return tok

        def raw(tok: str) -> str:
            head, body, tail = _split_raw(tok)
            hidden = body_of(body, '"')
            return tok if hidden is None else head + hidden + tail

        return fpe._substitute(text, replace, lexer, on_raw=raw)

    def _hide_comment(self, tok: str) -> str:
        if tok.startswith("#!"):
            return tok
        out = []
        for head, body, tail in _comment_lines(tok):
            if not body:
                out.append(head + tail)
            elif _DIRECTIVE_RE.match(body):
                self.directives[(head + body).strip()] += 1
                out.append(head + body + tail)
            else:
                out.append(head + self.vocab.comment(body) + tail)
        return "\n".join(out)


# --------------------------------------------------------------------------
# reverse


@dataclass
class _Maps:
    identifiers: dict[str, str]     # pseudonym -> identifier
    placeholders: dict[str, str]    # placeholder -> one line of prose
    imports: dict[str, str]         # husked import specifier -> original
    path_words: dict[str, str] = field(default_factory=dict)
    modules: tuple[str, ...] = ()   # husked Go module paths of the tree
    _prose: dict[str, str] | None = field(default=None, repr=False, compare=False)

    def prose_names(self) -> dict[str, str]:
        """The pseudonyms that are rewritten in prose: all but the short ones
        shaped like an ordinary word."""
        if self._prose is None:
            self._prose = {p: o for names in (self.path_words, self.identifiers)
                           for p, o in names.items()
                           if len(p) >= 5 or not _WORDLIKE_RE.fullmatch(p)}
        return self._prose


# A pseudonym that could pass for a word of prose: lower case, Capitalised or
# ALL CAPS, and short.
_WORDLIKE_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+")


def _restore(text: str, language: str, maps: _Maps) -> str:
    """Husked code back to source. Token-aware, unlike /dehusk: in code a
    pseudonym is rewritten wherever the lexer sees that identifier. In the
    comments and strings the editor wrote, a pseudonym is rewritten too, unless
    it is under five characters and shaped like an ordinary word (`to`, `Run`),
    because there it is more likely the word than the name."""
    lexer = fpe._lexer_for({"language": language})
    flat = dataclasses.replace(lexer, js_templates=False)
    nesting = 0
    in_prose = maps.prose_names()
    # An import the editor wrote is a path, and is restored like one: every
    # word of it, as the path of a file the editor added is.
    new_specs = {spec for spec in _import_specs(text, language)
                 if spec not in maps.imports and _in_tree_spec(spec, language, maps)}

    def word(m: re.Match) -> str:
        return in_prose.get(m.group(0), m.group(0))

    def prose(tok: str) -> str:
        """Placeholders back to their text; pseudonyms in the text around them
        back to their names. A placeholder's own restored text is not rescanned."""
        out, last = [], 0
        for m in _PLACEHOLDER_RE.finditer(tok):
            out.append(_WORD_RE.sub(word, tok[last:m.start()]))
            out.append(maps.placeholders.get(m.group(0), m.group(0)))
            last = m.end()
        out.append(_WORD_RE.sub(word, tok[last:]))
        return "".join(out)

    def code(src: str) -> str:
        nonlocal nesting
        nesting += 1
        try:
            return fpe._substitute(src, replace, lexer if nesting < fpe._MAX_NESTING else flat,
                                   on_raw=raw)
        finally:
            nesting -= 1

    def replace(tok: str) -> str:
        kind = _kind(tok, lexer)
        if kind == "ident":
            return maps.identifiers.get(tok, tok)
        if kind == "comment":
            return prose(tok)
        if kind == "string":
            prefix, quote, body = _split_literal(tok, lexer)
            if body in maps.imports:
                return prefix + quote + maps.imports[body] + quote
            if body in new_specs:
                return prefix + quote + _restore_path(body, maps) + quote
            if _marked(tok):
                mapped = fpe._map_embedded_code(tok, lexer, code)
                return prose(tok if mapped is None else mapped)
            # Code embedded in the literal (`${x}`, f"{x}") is restored as
            # code, the text around it as prose, and neither is read twice.
            held: list[str] = []

            def hold(src: str) -> str:
                held.append(code(src))
                return f"{_MARK_OPEN}{len(held) - 1}{_MARK_CLOSE}"

            marked = fpe._map_embedded_code(tok, lexer, hold)
            if marked is None:
                return prose(tok)
            return "".join(held[int(part)] if i % 2 else prose(part)
                           for i, part in enumerate(_MARK_RE.split(marked)))
        return tok

    def raw(tok: str) -> str:
        return prose(tok)

    return fpe._substitute(text, replace, lexer, on_raw=raw)


# --------------------------------------------------------------------------
# imports and paths


_GO_IMPORT_BLOCK_RE = re.compile(r"^[ \t]*import[ \t]*\((.*?)^[ \t]*\)", re.MULTILINE | re.DOTALL)
_GO_IMPORT_LINE_RE = re.compile(r'^[ \t]*import[ \t]+(?:([\w.]+)[ \t]+)?"([^"\n]+)"', re.MULTILINE)
_GO_SPEC_RE = re.compile(r'^[ \t]*(?:([\w.]+)[ \t]+)?"([^"\n]+)"', re.MULTILINE)
_GO_MODULE_RE = re.compile(r"^module[ \t]+(\S+)", re.MULTILINE)
_JS_SPEC_RE = re.compile(
    r"""(?:\bfrom|\bimport|\brequire\s*\(|\bimport\s*\(|\.mock\s*\()\s*(["'])([^"'\n]+)\1""")
_JS_IMPORT_RE = re.compile(
    r"""\bimport\s+(?:type\s+)?([^;'"]*?)\s+from\s*(["'])([^"'\n]+)\2""")
_C_INCLUDE_RE = re.compile(r'^[ \t]*#[ \t]*(?:include|import)[ \t]*"([^"\n]+)"', re.MULTILINE)
_PY_IMPORT_RE = re.compile(r"^[ \t]*import[ \t]+([^\n#]+)", re.MULTILINE)
_PY_FROM_RE = re.compile(
    r"^[ \t]*from[ \t]+(\.*[\w.]*)[ \t]+import[ \t]+(\([^)]*\)|[^\n#]+)", re.MULTILINE)
_NAME_RE = re.compile(r"[^\W\d]\w*\Z")


def _go_imports(text: str) -> list[tuple[str | None, str]]:
    """(alias, path) for every import in a Go file."""
    found = [(m.group(1), m.group(2)) for m in _GO_IMPORT_LINE_RE.finditer(text)]
    for block in _GO_IMPORT_BLOCK_RE.finditer(text):
        found += [(m.group(1), m.group(2)) for m in _GO_SPEC_RE.finditer(block.group(1))]
    return found


def _js_in_repo(spec: str) -> bool:
    return spec in (".", "..") or spec.startswith(("./", "../", "@/", "~/"))


def _import_specs(text: str, language: str) -> list[str]:
    """Every import specifier written as a string literal, in file order. A
    text scan: a specifier quoted in a comment is counted too."""
    if language == "go":
        return [spec for _, spec in _go_imports(text)]
    if language in _JS:
        return [m.group(2) for m in _JS_SPEC_RE.finditer(text)]
    if language in _C:
        return [m.group(1) for m in _C_INCLUDE_RE.finditer(text)]
    return []


def _in_tree_spec(spec: str, language: str, maps: _Maps) -> bool:
    """Whether a specifier in husked text names a path inside the husk (Go and
    JS/TS; a C include cannot be told from its text)."""
    if language == "go":
        return any(spec == m or spec.startswith(m + "/") for m in maps.modules)
    return language in _JS and _js_in_repo(spec)


class _Paths:
    """Enciphers path segments with the identifier cipher, so `store/` on disk,
    `"app/internal/store"` in an import and `store.Open` in code all get the
    same pseudonym and the husk resolves against itself."""

    def __init__(self, crumb_level: int, spare: frozenset[str]):
        self._options = {"language": "go", "spare": sorted(spare)}
        self._crumb = crumb_level
        self._cache: dict[str, str] = {}
        self.words: dict[str, str] = {}       # pseudonym -> original word

    def _word(self, m: re.Match) -> str:
        word = m.group(0)
        if word not in self._cache:
            self._cache[word] = fpe.husk(word, self._crumb, self._options)[0]
            if self._cache[word] != word:
                self.words[self._cache[word]] = word
        return self._cache[word]

    def segment(self, name: str) -> str:
        if name in ("", ".", "..", "@", "~"):
            return name
        if name[0] == ".":
            return "." + self.segment(name[1:])
        stem, *rest = name.split(".")
        if stem in _KEEP_STEMS:
            out = [stem]
        elif stem.endswith("_test") and len(stem) > 5:        # Go's test-file suffix
            out = [_WORD_RE.sub(self._word, stem[:-5]) + "_test"]
        else:
            out = [_WORD_RE.sub(self._word, stem)]
        out += [p if p in _KEEP_DOT_PARTS else _WORD_RE.sub(self._word, p) for p in rest]
        return ".".join(out)

    def path(self, rel: str) -> str:
        return "/".join(self.segment(s) for s in rel.split("/"))


def _restore_path(rel: str, maps: _Maps) -> str:
    """A path the editor created, back to real names: each word that is a known
    pseudonym is mapped back, extensions and kept stems are left alone."""
    def word(m: re.Match) -> str:
        w = m.group(0)
        return maps.path_words.get(w) or maps.identifiers.get(w, w)

    def segment(name: str) -> str:
        stem, *rest = name.split(".")
        if stem in _KEEP_STEMS:
            out = [stem]
        elif stem.endswith("_test") and len(stem) > 5:        # as _Paths.segment
            out = [_WORD_RE.sub(word, stem[:-5]) + "_test"]
        else:
            out = [_WORD_RE.sub(word, stem)]
        out += [p if p in _KEEP_DOT_PARTS else _WORD_RE.sub(word, p) for p in rest]
        return ".".join(out)

    return "/".join(segment(seg) for seg in rel.split("/"))


def _go_module(path: Path, root: Path, cache: dict[Path, str | None]) -> str | None:
    """The module path of the nearest go.mod at or above `path`, inside `root`."""
    d = path.parent
    trail = []
    while True:
        if d in cache:
            found = cache[d]
            break
        trail.append(d)
        mod = d / "go.mod"
        found = None
        if mod.is_file():
            m = _GO_MODULE_RE.search(mod.read_text(encoding="utf-8", errors="replace"))
            found = m.group(1) if m else None
        if found or d == root or root not in d.parents:
            break
        d = d.parent
    for t in trail:
        cache[t] = found
    return found


def _spec_ownership(text: str, language: str, path: Path, root: Path,
                    modules: dict[Path, str | None]) -> tuple[dict[str, bool], Counter]:
    """This file's import specifiers that are string literals: each marked True
    when it names a path inside the tree and False when it is external, and how
    many times each is imported."""
    found = _import_specs(text, language)
    module = _go_module(path, root, modules) if language == "go" and found else None
    own: dict[str, bool] = {}
    for spec in found:
        if language == "go":
            own[spec] = module is not None and (spec == module or spec.startswith(module + "/"))
        elif language in _JS:
            own[spec] = _js_in_repo(spec)
        else:
            own[spec] = (path.parent / spec).exists() or (root / spec).exists()
    return own, Counter(found)


def external_names(files: list[tuple[str, str, str, dict[str, bool]]]) -> frozenset[str]:
    """Names the source takes from outside the tree: the bindings of external
    imports and the members read off them (`http.StatusOK`, `useState`).

    `files` is (relative path, language, text, _spec_ownership of it). Go, JS/TS
    and Python only. This is a text scan, not a resolver: a local that shadows
    an import has its members spared too, and a name spared here is spared
    wherever it appears in the tree, including where it is the source's own
    symbol of the same name."""
    own_py = {part.split(".")[0] for rel, lang, _, _ in files if lang == "python"
              for part in PurePosixPath(rel).parts}
    names: set[str] = set()
    for _, lang, text, own in files:
        bindings: set[str] = set()
        if lang == "go":
            for alias, spec in _go_imports(text):
                if own.get(spec) or alias in ("_", "."):
                    continue
                segs = [s for s in spec.split("/") if not re.fullmatch(r"v\d+", s)]
                last = alias or (segs[-1] if segs else "").split(".")[0]
                bindings.add(last.removeprefix("go-"))
        elif lang in _JS:
            for m in _JS_IMPORT_RE.finditer(text):
                if _js_in_repo(m.group(3)):
                    continue
                clause = m.group(1)
                if braces := re.search(r"\{([^}]*)\}", clause):
                    for item in braces.group(1).split(","):
                        bindings.add(item.split(" as ")[0].replace("type ", "").strip())
                    clause = clause[:braces.start()] + clause[braces.end():]
                for item in clause.split(","):
                    bindings.add(item.replace("* as", "").strip())
        elif lang == "python":
            for m in _PY_IMPORT_RE.finditer(text):
                for item in m.group(1).split(","):
                    mod, _, alias = item.strip().partition(" as ")
                    top = mod.strip().split(".")[0]
                    if top and top not in own_py:
                        bindings.add(alias.strip() or top)
            for m in _PY_FROM_RE.finditer(text):
                mod = m.group(1)
                if mod.startswith(".") or mod.split(".")[0] in own_py:
                    continue
                bindings.add(mod.split(".")[0])
                for item in m.group(2).strip("()").split(","):
                    bindings.add(item.split(" as ")[0].strip())
        bindings = {b for b in bindings if _NAME_RE.match(b)}
        names |= bindings
        if bindings:
            member = re.compile(
                r"(?<![\w.])(?:" + "|".join(map(re.escape, sorted(bindings))) + r")\.([^\W\d]\w*)")
            names |= set(member.findall(text))
    return frozenset(n for n in names if len(n) > 1)


# --------------------------------------------------------------------------
# husk a tree


@dataclass
class HuskReport:
    out: Path
    state: Path
    files: int
    refused: dict[str, str]
    not_husked: Counter
    key_id: str
    residue: dict
    counts: dict


@contextlib.contextmanager
def _workspace_key() -> Iterator[str]:
    """Use the caller's FPE_KEY, else a random key for this run only. The maps
    in the state directory are what reverse the husk, so the key need not
    outlive the run; a random one means two husks of one tree share no
    pseudonyms, and a demo key in a local .env is never what enciphers a tree."""
    if os.environ.get("FPE_KEY"):
        yield "env"
        return
    os.environ["FPE_KEY"] = secrets.token_hex(16)
    try:
        yield "random-per-run"
    finally:
        del os.environ["FPE_KEY"]


def _walk(root: Path, skip: frozenset[str] = _SKIP_DIRS) -> Iterator[Path]:
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in skip and not x.startswith("."))
        for name in sorted(names):
            p = Path(d) / name
            if not p.is_symlink():
                yield p


def _read(path: Path) -> str | None:
    """The file as text with its line endings untouched, or None if it is not UTF-8."""
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return None


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _inside(a: Path, b: Path) -> bool:
    return a == b or b in a.parents


def default_state(out: Path) -> Path:
    return out.with_name(out.name + ".effigy-state")


def _plain_view(husked_path: str, husk: str, language: str, maps: _Maps) -> str:
    """The husked path and text with every pseudonym blanked: what is left is
    what a reader gets of the source. A protected term is looked for here, so
    that three letters of random cipher output do not refuse a run."""
    lexer = fpe._lexer_for({"language": language})
    depth = 0

    def path_word(m: re.Match) -> str:
        return " " if m.group(0) in maps.path_words else m.group(0)

    def inner(src: str) -> str:
        nonlocal depth
        if depth >= fpe._MAX_NESTING:
            return src
        depth += 1
        try:
            return fpe._substitute(src, blank, lexer)
        finally:
            depth -= 1

    def blank(tok: str) -> str:
        kind = _kind(tok, lexer)
        if kind == "ident":
            return " " if tok in maps.identifiers else tok
        if kind == "string":
            # An in-tree import keeps the words that were spared: only its
            # pseudonyms are blanked.
            if _split_literal(tok, lexer)[2] in maps.imports:
                return _WORD_RE.sub(path_word, tok)
            mapped = fpe._map_embedded_code(tok, lexer, inner)
            return tok if mapped is None else mapped
        return tok

    return _WORD_RE.sub(path_word, husked_path) + "\n" + fpe._substitute(husk, blank, lexer)


def _residue(husks: dict[str, tuple[str, str]], maps: _Maps, fwd: _Forward) -> dict:
    """What a reader of the husk still sees of the source, measured on the husk
    text itself: every identifier that is not a pseudonym, every long number."""
    plain: Counter = Counter()
    numbers: Counter = Counter()

    def scan(text: str, lexer: fpe._Lexer, depth: int = 0) -> str:
        def see(tok: str) -> str:
            kind = _kind(tok, lexer)
            if kind == "ident":
                if tok not in maps.identifiers:
                    plain[tok] += 1
            elif kind == "string" and depth < fpe._MAX_NESTING:
                fpe._map_embedded_code(tok, lexer, lambda src: scan(src, lexer, depth + 1))
            elif tok[0].isdigit() and sum(c.isdigit() for c in tok) >= 5:
                numbers[tok] += 1
            return tok

        return fpe._substitute(text, see, lexer)

    for language, text in husks.values():
        scan(text, fpe._lexer_for({"language": language}))
    return {
        "plain_identifiers": dict(plain.most_common()),
        "long_numbers": dict(numbers.most_common()),
        "external_imports": dict(fwd.external_imports.most_common()),
        "tool_directives": dict(fwd.directives.most_common()),
    }


_NOTE = """\
# This is a husk

This tree is a structure-preserving stand-in for private source code, produced
by effigy. Control flow, call graph and file layout are the real thing. Names
are not: identifiers and paths are consistent pseudonyms, and the text of every
string literal and comment has been replaced by a placeholder.

You can edit it. Your edits will be carried back to the real source.

- A pseudonym such as `{pseudonym}` names the same thing everywhere it appears,
  in every file. Keep using it for that thing.
- A placeholder such as `<MSG:12>` or `<CMT:4>` stands for one line of hidden
  text. Leave it in place, move it, copy it or delete it, but do not change
  what is between the angle brackets. `<TODO:n>` and `<FIXME:n>` are comments
  that carried that marker. The same placeholder is the same text everywhere.
- Code inside an interpolated string (`{{name}}` in an f-string, `${{name}}` in a
  template) is shown and is yours to edit; the text around it is placeholders.
  Keep a placeholder in the same kind of string you found it in: its hidden
  text was written for that string's escaping rules.
- A new name you choose must not be one of the pseudonyms already in the tree.
- Anything new you write (names, strings, comments, files) is kept exactly as
  you write it, so write it the way it should read in the real code.
- Keep each file's line structure where you are not changing it.
"""


def husk_tree(src: Path | str, out: Path | str, state: Path | str | None = None, *,
              crumb_level: int = 1, protect: list[str] | tuple[str, ...] = (),
              spare: list[str] | tuple[str, ...] = (),
              keep_external_names: bool = False) -> HuskReport:
    """Husk every supported source file under `src` into `out`.

    Raises WorkspaceError, having written nothing, when a protected term
    survives or the directories overlap. Individual files that cannot be
    reversed exactly are left out and reported in `refused`."""
    src, out = Path(src).resolve(), Path(out).resolve()
    state = Path(state).resolve() if state else default_state(out)
    if not src.is_dir():
        raise WorkspaceError(f"{src} is not a directory")
    if _inside(out, src) or _inside(src, out):
        raise WorkspaceError("the husk directory and the source tree must not contain each other")
    if _inside(state, out):
        raise WorkspaceError("the state directory re-identifies the source; keep it outside the husk")
    if _inside(state, src) or _inside(src, state):
        raise WorkspaceError("the state directory and the source tree must not contain each other")
    for d in (out, state):
        if d.exists() and (not d.is_dir() or any(d.iterdir())):
            raise WorkspaceError(f"{d} already exists and is not empty")
    if not 0 <= crumb_level <= 3:
        raise WorkspaceError("crumb_level must be 0-3")
    try:
        terms = normalize_protected_terms(list(protect)) if protect else []
    except ValueError as e:
        raise WorkspaceError(str(e).replace("options.protected_terms", "protect")) from None

    sources: dict[str, tuple[str, str]] = {}          # rel -> (language, text)
    not_husked: Counter = Counter()
    for p in _walk(src):
        rel = p.relative_to(src).as_posix()
        language = LANGUAGES.get(p.suffix.lower())
        if language is None:
            not_husked[p.suffix.lower() or p.name] += 1
            continue
        text = _read(p) if p.stat().st_size <= _MAX_BYTES else None
        if text is None:
            not_husked[f"{p.suffix.lower()} (not UTF-8 or over {_MAX_BYTES // 1_000_000} MB)"] += 1
            continue
        sources[rel] = (language, text)

    modules: dict[Path, str | None] = {}
    owned: dict[str, dict[str, bool]] = {}
    imported: dict[str, Counter] = {}
    for rel, (language, text) in sources.items():
        owned[rel], imported[rel] = _spec_ownership(text, language, src / rel, src, modules)
    requested = frozenset(spare)
    if keep_external_names:
        requested |= external_names([(rel, lang, text, owned[rel])
                                     for rel, (lang, text) in sources.items()])
    spared = requested | _tree_spared({lang for lang, _ in sources.values()}, crumb_level)
    options = {"emit_map": True, "spare": sorted(spared)}

    fwd = _Forward(_Vocabulary(crumb_level))
    paths = _Paths(crumb_level, spared)
    identifiers: dict[str, str] = {}
    husks: dict[str, tuple[str, str]] = {}            # rel -> (language, husk text)
    refused: dict[str, str] = {}
    with _workspace_key() as key_id:
        for rel, (language, text) in sources.items():
            lexer = fpe._lexer_for({"language": language})
            specs = {spec: paths.path(spec) if own else None
                     for spec, own in owned[rel].items()}
            try:
                hidden = fwd.hide(text, lexer, specs, imported[rel])
                husk, meta = fpe.husk(hidden, crumb_level, {**options, "language": language})
            except ValueError as e:
                refused[rel] = str(e)
                continue
            clash = next((p for p, o in meta["reidentify_map"].items()
                          if identifiers.get(p, o) != o), None)
            if clash:
                refused[rel] = f"pseudonym {clash!r} already stands for another identifier"
                continue
            identifiers.update(meta["reidentify_map"])
            husks[rel] = (language, husk)
        husked_path = {rel: paths.path(rel) for rel in husks}
        husked_modules = sorted({paths.path(m) for m in modules.values() if m})

    maps = _Maps(identifiers, fwd.vocab.placeholders, fwd.imports, paths.words,
                 tuple(husked_modules))
    # The gate: a file ships only if its husk reverses to its source exactly.
    for rel in list(husks):
        language, husk = husks[rel]
        text = sources[rel][1]
        if husk.count("\n") != text.count("\n") or _restore(husk, language, maps) != text:
            refused[rel] = "the husk does not reverse to the source byte for byte"
            del husks[rel]
    seen: dict[str, str] = {}
    for rel in list(husks):
        folded = husked_path[rel].casefold()
        if folded in seen:
            refused[rel] = f"husked path collides with that of {seen[folded]}"
            del husks[rel]
        else:
            seen[folded] = rel

    if terms:
        hits: dict[str, list[str]] = {}
        for rel, (language, husk) in husks.items():
            low = _plain_view(husked_path[rel], husk, language, maps).casefold()
            for t in terms:
                if t.casefold() in low:
                    hits.setdefault(t, []).append(rel)
        if hits:
            raise WorkspaceError(
                "protected term survives in the husk, nothing written: "
                + "; ".join(f"{t!r} in {', '.join(v[:3])}{' ...' if len(v) > 3 else ''}"
                            for t, v in sorted(hits.items())))

    residue = _residue(husks, maps, fwd)
    files = {}
    for rel, (language, husk) in husks.items():
        _write(out / husked_path[rel], husk)
        _write(state / "pristine" / husked_path[rel], husk)
        files[husked_path[rel]] = {"source": rel, "language": language,
                                   "source_sha256": _sha(sources[rel][1])}
    sample = next(iter(identifiers), "Xq7kd_a")
    _write(out / NOTE_NAME, _NOTE.format(pseudonym=sample))
    manifest = {
        "format": FORMAT, "source_root": str(src), "crumb_level": crumb_level,
        "key_id": key_id, "files": files, "identifiers": identifiers,
        "placeholders": fwd.vocab.placeholders, "imports": fwd.imports,
        "path_words": paths.words, "modules": husked_modules,
        "refused": refused, "residue": residue,
    }
    _save_manifest(state, manifest)
    counts = {
        "identifiers": len(identifiers),
        "literal_lines": sum(1 for k in fwd.vocab.placeholders if not _is_comment_key(k)),
        "comment_lines": sum(1 for k in fwd.vocab.placeholders if _is_comment_key(k)),
        "in_repo_imports": len(fwd.imports),
        "path_words": len(paths.words),
        "spared_by_caller": len(requested),
    }
    return HuskReport(out, state, len(husks), refused, not_husked, key_id, residue, counts)


_COMMENT_CLASSES = ("CMT", "TODO", "FIXME", "HACK", "XXX", "BUG", "NOTE", "WARNING", "DEPRECATED")


def _is_comment_key(key: str) -> bool:
    return key[1:].split(":", 1)[0] in _COMMENT_CLASSES


def _save_manifest(state: Path, manifest: dict) -> None:
    state.mkdir(parents=True, exist_ok=True)
    os.chmod(state, 0o700)
    path = state / "manifest.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)


def _load_manifest(state: Path) -> dict:
    path = state / "manifest.json"
    if not path.is_file():
        raise WorkspaceError(f"no workspace state at {state}")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("format") != FORMAT:
        raise WorkspaceError(f"{path} is format {manifest.get('format')!r}, expected {FORMAT}")
    return manifest


# --------------------------------------------------------------------------
# land the edits


@dataclass
class Change:
    kind: str               # "modify" | "add" | "delete"
    path: str               # relative to the source root, real names
    husk_path: str
    old: str | None
    new: str | None
    language: str = ""
    husk_text: str | None = None    # the edited husk file this change was read from

    def diff(self) -> str:
        old = (self.old or "").splitlines()
        new = (self.new or "").splitlines()
        return "\n".join(difflib.unified_diff(
            old, new,
            "/dev/null" if self.kind == "add" else f"a/{self.path}",
            "/dev/null" if self.kind == "delete" else f"b/{self.path}",
            lineterm=""))


@dataclass
class LandReport:
    source_root: Path
    changes: list[Change]
    conflicts: dict[str, str]
    ignored: list[str]
    applied: bool = False
    deletes_held: int = 0
    # path -> why `land` will not read, write or delete there (see _target)
    refused: dict[str, str] = field(default_factory=dict)

    def diff(self) -> str:
        return "\n".join(d for c in self.changes if (d := c.diff()))


def _merge(source: str, pristine: str, edited: str, restored: str) -> str:
    """The source with exactly the edited lines replaced.

    `pristine` is line-aligned with `source` and `restored` with `edited`, so a
    line the editor did not touch is copied from the source and a line they did
    is taken from the restored text."""
    s, p = source.split("\n"), pristine.split("\n")
    e, r = edited.split("\n"), restored.split("\n")
    if len(s) != len(p) or len(e) != len(r):
        raise WorkspaceError("line alignment lost")
    out: list[str] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, p, e, autojunk=False).get_opcodes():
        out += s[i1:i2] if op == "equal" else r[j1:j2]
    return "\n".join(out)


def _target(root: Path, rel: str, *, skipped: bool = True) -> Path:
    """`root / rel`, or WorkspaceError saying why `land` will not touch it.

    The one gate for every path `land` reads, writes or deletes, whether the
    path came from the husk or from the state directory. `rel` must be a plain
    relative path; no directory on it may be a symbolic link, nor may the
    target itself be one, dangling or not; and what it resolves to must lie
    under the real path of `root`. With `skipped`, it must also keep out of the
    directories the husk step never reads (`_SKIP_DIRS`, dot-directories)."""
    pure = PurePosixPath(rel)
    if not pure.parts or pure.is_absolute() or ".." in pure.parts or "\0" in rel:
        raise WorkspaceError("not a path inside the tree")
    if ".git" in pure.parts:
        raise WorkspaceError("is inside .git")
    if skipped:
        for part in pure.parts[:-1]:
            if part in _SKIP_DIRS or part.startswith("."):
                raise WorkspaceError(f"is under {part}/, a directory the husk step skips")
    step = root
    for part in pure.parts:
        step = step / part
        if step.is_symlink():
            raise WorkspaceError(
                f"{step.relative_to(root).as_posix()} is a symbolic link; "
                "nothing is read or written through one")
    real_root, real = Path(os.path.realpath(root)), Path(os.path.realpath(step))
    if real_root not in real.parents:
        raise WorkspaceError("resolves outside the tree")
    return step


def _put(root: Path, rel: str, text: str, *, skipped: bool = True) -> None:
    """Write `text` at `root / rel`, through _target. The directories are made
    only after the path passes, it is checked again once they exist, and the
    file is opened so that a link put there in between is not followed."""
    path = _target(root, rel, skipped=skipped)
    path.parent.mkdir(parents=True, exist_ok=True)
    path = _target(root, rel, skipped=skipped)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o666)
    with os.fdopen(fd, "wb") as f:
        f.write(text.encode("utf-8"))


def land(out: Path | str, state: Path | str | None = None, into: Path | str | None = None, *,
         apply: bool = False, delete: bool = False) -> LandReport:
    """Carry the edits made to the husk at `out` back to the source tree.

    Without `apply` nothing is written. A file whose source changed after it
    was husked is a conflict and is left alone. With `apply`, the state is
    advanced so the husk can be edited and landed again."""
    out = Path(out).resolve()
    state = Path(state).resolve() if state else default_state(out)
    manifest = _load_manifest(state)
    root = Path(into).resolve() if into else Path(manifest["source_root"])
    for d in (out, state):
        if _inside(root, d) or _inside(d, root):
            raise WorkspaceError(f"the tree to land on and {d} must not contain each other")
    maps = _Maps(manifest["identifiers"], manifest["placeholders"], manifest["imports"],
                 manifest["path_words"], tuple(manifest.get("modules", ())))
    files: dict[str, dict] = manifest["files"]
    report = LandReport(root, [], {}, [])
    pristine_root = state / "pristine"

    def allowed(rel: str, at: Path = root) -> bool:
        """Whether `land` may touch this path; if not, the report says why."""
        try:
            _target(at, rel, skipped=at is root)
        except WorkspaceError as e:
            report.refused[rel] = str(e)
            return False
        return True

    present: set[str] = set()
    # Every directory of the husk is walked: a pseudonym may spell `build`.
    for p in _walk(out, skip=frozenset()):
        rel = p.relative_to(out).as_posix()
        if rel == NOTE_NAME:
            continue
        present.add(rel)        # there, whatever else is wrong with it: not a deletion
        language = LANGUAGES.get(p.suffix.lower())
        edited = _read(p) if language else None
        if edited is None:
            if rel in files:
                report.conflicts[files[rel]["source"]] = "the husk file is no longer UTF-8 text"
            else:
                report.ignored.append(rel)
            continue
        entry = files.get(rel)
        if entry is None:
            target = _restore_path(rel, maps)
            if not allowed(target):
                continue
            if (root / target).exists():
                report.conflicts[target] = "the husk adds this file, but it already exists"
                continue
            report.changes.append(Change("add", target, rel, None,
                                         _restore(edited, language, maps), language, edited))
            continue
        pristine = _read(pristine_root / rel)
        if edited == pristine:
            continue
        # The source path comes from the state directory: it is not trusted
        # to stay inside the tree either.
        if not allowed(entry["source"]):
            continue
        source = _read(root / entry["source"]) if (root / entry["source"]).is_file() else None
        if source is None or pristine is None or _sha(source) != entry["source_sha256"]:
            report.conflicts[entry["source"]] = "the source changed after it was husked"
            continue
        try:
            new = _merge(source, pristine, edited, _restore(edited, entry["language"], maps))
        except WorkspaceError as e:
            report.conflicts[entry["source"]] = str(e)
            continue
        if new != source:
            report.changes.append(Change("modify", entry["source"], rel, source, new,
                                         entry["language"], edited))

    for rel, entry in files.items():
        if rel in present:
            continue
        if not (allowed(entry["source"]) and allowed(rel, pristine_root)):
            continue
        source = _read(root / entry["source"]) if (root / entry["source"]).is_file() else None
        if source is None:
            continue
        if _sha(source) != entry["source_sha256"]:
            report.conflicts[entry["source"]] = "deleted in the husk, but the source changed"
            continue
        report.changes.append(Change("delete", entry["source"], rel, source, None))

    if not apply:
        return report
    try:
        for c in report.changes:
            if c.kind == "delete":
                if not delete:
                    report.deletes_held += 1
                    continue
                _target(root, c.path).unlink()
                _target(pristine_root, c.husk_path, skipped=False).unlink(missing_ok=True)
                del files[c.husk_path]
                continue
            _put(root, c.path, c.new)
            # The edited husk is the new pristine: it is line-aligned with what
            # was just written, so the next round of edits lands the same way.
            # Were this write to fail, the next land reports a conflict.
            _put(pristine_root, c.husk_path, c.husk_text, skipped=False)
            files[c.husk_path] = {"source": c.path, "language": c.language,
                                  "source_sha256": _sha(c.new)}
    finally:
        # Whatever was written is recorded, also when a later write fails.
        _save_manifest(state, manifest)
    report.applied = True
    return report
