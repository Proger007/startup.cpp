#!/usr/bin/env python3
"""Find the name of the vector table section in a GNU ld (or lld) linker script.

Prints the input section name, e.g. .isr_vector for KEEP(*(.isr_vector)): startup.cpp has to put
the vector table into a section with this name, otherwise the linker drops the table silently.
Only the Python standard library is used.
"""

import argparse
import re
import sys
from fnmatch import fnmatchcase
from pathlib import Path

# Can be the table even without KEEP(), other names need it if there is a choice.
KNOWN_NAMES = {".isr_vector", ".isr_vectors", ".vectors", ".vector_table", ".intvecs"}
VECTOR_LIKE = re.compile(r"vect|intvec|interrupt|(?<![a-z])isr(?![a-z])", re.IGNORECASE)
# A section for a copy of the table in RAM, e.g. .ram_vectors or .m_interrupts_ram
RAM_TABLE = re.compile(r"(?<![a-z])[sd]?ram(?![a-z])|ramvect|vectors?ram", re.IGNORECASE)

# The name goes to a compiler option and into a C++ string literal: nothing that needs escaping.
SAFE_NAME = re.compile(r"\.?[A-Za-z_][A-Za-z0-9_.-]{0,126}", re.ASCII)

# The linker compares file patterns with the whole path of an object file. For startup.cpp only the end of
# the path is known, the directories before it depend on the build.
OBJECT_NAMES = ("startup.cpp.o", "startup.cpp.obj")
OBJECT_DIRECTORY = "/startup/"

MAX_FILE_SIZE = 4 * 1024 * 1024
MAX_FILES = 100

TOKEN = re.compile(r"""
    (?P<comment>/\*.*?\*/) | (?P<unclosed>/\*)
  | (?P<line_comment>\#[^\n]*)
  | "(?P<string>[^"\n]*)"
  | (?P<punctuation>[(){};,=])
  | (?P<word>(?:(?!/\*)[^\s(){};,="\#])+)
""", re.VERBOSE | re.DOTALL)
# For ld a directive is a comment too: such a script must have been preprocessed. Only at the start of a line
DIRECTIVE = re.compile(r"#(include|define|undef|if|ifdef|ifndef|elif|else|endif)\b|#\s*include\s*[<\"]")


class ScriptError(Exception):
    """The linker script cannot be read, or the name cannot be determined."""


def warn(message):
    print(f"warning: {message}", file=sys.stderr)


class Script:
    """The tokens of the linker scripts with INCLUDE commands expanded."""

    def __init__(self, paths, library_dirs):
        self.search_dirs = [Path(), *library_dirs, *(path.parent for path in paths)]
        self.files = []  # every file read, in the order of reading
        self.tokens = []
        for path in paths:
            self._read(path, ())

    def _read(self, path, parents):
        try:
            if not path.exists():
                raise ScriptError(f"{path}: no such file")
            if not path.is_file():
                raise ScriptError(f"{path}: not a regular file")
            path = path.resolve()
            if path in parents:
                raise ScriptError(f"{path}: the file includes itself")
            if len(self.files) >= MAX_FILES:
                raise ScriptError(f"more than {MAX_FILES} INCLUDE commands")
            with path.open("rb") as file:
                data = file.read(MAX_FILE_SIZE + 1)
        except (OSError, RuntimeError, ValueError) as error:
            raise ScriptError(f"cannot read {path}: {error}") from error
        if len(data) > MAX_FILE_SIZE:
            raise ScriptError(f"{path}: the file is too big for a linker script")
        if b"\0" in data:
            raise ScriptError(f"{path}: not a text file")
        self.files.append(path)

        tokens = self._tokenize(path, data.decode("utf-8", errors="replace"))
        for token in tokens:
            if token == "INCLUDE":
                self._read(self._find(next(tokens, ""), path), (*parents, path))
            else:
                self.tokens.append(token)

    @staticmethod
    def _tokenize(path, text):
        for match in TOKEN.finditer(text):
            kind, token = match.lastgroup, match[match.lastgroup]
            if kind == "unclosed":
                raise ScriptError(f"{path}: a comment is not closed")
            starts_line = not text[text.rfind("\n", 0, match.start()) + 1:match.start()].strip()
            if kind == "line_comment" and starts_line and DIRECTIVE.match(token):
                raise ScriptError(f"{path}: the script needs the C preprocessor, pass the preprocessed file")
            if kind not in ("comment", "line_comment"):
                yield token

    def _find(self, name, source):
        if not name or name in "(){};,=":
            raise ScriptError(f"{source}: INCLUDE without a file name")
        for directory in self.search_dirs:
            if directory is None:
                raise ScriptError(f"{source}: cannot tell which file INCLUDE {name!r} reads: "
                                  "a library directory that is searched first is not known")
            if (directory / name).is_file():
                return directory / name
        raise ScriptError(f"{source}: cannot find the included file {name!r}, add its directory with -L")


def group_end(tokens, start):
    """Return the index after the parenthesis that closes the one at start."""
    depth = 0
    for index in range(start, len(tokens)):
        depth += {"(": 1, ")": -1}.get(tokens[index], 0)
        if depth == 0:
            return index + 1
    raise ScriptError("a parenthesis is not closed")


def is_startup_object(pattern):
    """Tell if a file pattern matches the object file of startup.cpp. None: it depends on the build."""
    if pattern == "*":
        return True
    if ":" in pattern[1:]:
        return False  # archive:file
    pattern = pattern.removeprefix(":")
    if "[" in pattern or "\\" in pattern:
        return None  # fnmatch of Python and of the linker are different here

    # True: the leading "*" takes any directories, the rest matches the known end of the path
    if pattern.startswith("*") and all(fnmatchcase(OBJECT_DIRECTORY + name, pattern) for name in OBJECT_NAMES):
        return True
    # False: no end of the pattern matches the file name, so no directories can help
    ends = [pattern[index:] for index in range(len(pattern))]
    return None if any(fnmatchcase(name, end) for name in OBJECT_NAMES for end in ends) else False


def is_not_excluded(patterns):
    """The same three values for the file patterns of EXCLUDE_FILE: True if startup.cpp is not excluded."""
    matches = [is_startup_object(pattern) for pattern in patterns if pattern != ","]
    return False if True in matches else None if None in matches else True


def all_of(*values):
    return False if False in values else None if None in values else True


def section_patterns(tokens):
    """Yield (name, can be used by startup.cpp) from a section list: '.a .b*', 'SORT(.a.*)', 'EXCLUDE_FILE(x.o) .a'."""
    index = 0
    allowed = True  # EXCLUDE_FILE inside of the list is for the next name only
    while index < len(tokens):
        if tokens[index] == "EXCLUDE_FILE" and tokens[index + 1:index + 2] == ["("]:
            end = group_end(tokens, index + 1)
            allowed = is_not_excluded(tokens[index + 2:end - 1])
            index = end
            continue
        if tokens[index] not in "()," and tokens[index + 1:index + 2] != ["("]:
            yield tokens[index], allowed
            allowed = True
        index += 1


def input_sections(tokens):
    """Yield (pattern, is inside of KEEP, usable) for the loaded input sections.

    usable is True if the section can come from startup.cpp, None if it depends on the build."""
    blocks = []  # for every open brace: True if its content is loaded to the target
    header = []  # the tokens before a brace
    in_assignment = False
    keep_end = 0
    allowed = True  # EXCLUDE_FILE before a file pattern is for its whole list
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if token == "{":
            not_loaded = {"NOLOAD", "COPY", "DSECT", "INFO", "/DISCARD/", "/DISCARD/:"}.intersection(header)
            blocks.append(not not_loaded and (not blocks or blocks[-1]))
        elif token == "}":
            if not blocks:
                raise ScriptError("unexpected '}'")
            blocks.pop()
        if token in "{};":
            header = []
            in_assignment = False
            allowed = True
            continue
        header.append(token)
        in_assignment = in_assignment or token == "="

        # SECTIONS { <output section> { <here> } }
        if len(blocks) < 2 or in_assignment or token in "()" or tokens[index:index + 1] != ["("]:
            continue
        end = group_end(tokens, index)
        if token == "KEEP":
            keep_end = end
        elif token == "EXCLUDE_FILE":
            allowed = is_not_excluded(tokens[index + 1:end - 1])
            index = end
        elif re.fullmatch(r"[A-Z][A-Z0-9_]*", token):
            index = end  # a function or a command: ASSERT(...), PROVIDE(...), LONG(...)
        else:
            for pattern, allowed_here in section_patterns(tokens[index + 1:end - 1]):
                usable = all_of(blocks[-1], is_startup_object(token), allowed, allowed_here)
                if usable is not False:
                    yield pattern, end <= keep_end, usable
            allowed = True
            index = end
    if blocks:
        raise ScriptError("a brace is not closed")


def concrete_names(sections):
    """Turn section patterns into names that match them.

    Return {name: is kept} and the same for the patterns that can hold the table, but give no reliable name."""
    groups = {}  # name without a trailing wildcard -> [(pattern, kept)]
    doubtful = {}
    for pattern, kept, usable in sections:
        if not VECTOR_LIKE.search(pattern) or RAM_TABLE.search(pattern):
            continue
        base = pattern.rstrip("*").rstrip(".") if pattern.endswith("*") else pattern
        if usable and SAFE_NAME.fullmatch(base):
            groups.setdefault(base, []).append((pattern, kept))
        else:
            doubtful[pattern] = doubtful.get(pattern, False) or kept

    names = {}
    for base, patterns in groups.items():
        # ".vectors.*" alone does not match ".vectors"
        name = base if any(fnmatchcase(base, pattern) for pattern, _ in patterns) else f"{base}.vector_table"
        names[name] = any(kept for pattern, kept in patterns if fnmatchcase(name, pattern))
    return names, {pattern: kept for pattern, kept in doubtful.items() if pattern not in names}


def find_section(tokens):
    names, doubtful = concrete_names(input_sections(tokens))
    if not names:
        found = f", these patterns cannot be used: {', '.join(map(repr, doubtful))}" if doubtful else ""
        raise ScriptError(f"no vector table section found{found}")
    # Everything inside of KEEP() can be the table. Do not prefer a common name: the wrong choice links
    # without an error, but the table is not where the core reads it.
    candidates = [name for name, kept in names.items() if kept or name in KNOWN_NAMES] or list(names)
    candidates += [pattern for pattern, kept in doubtful.items() if kept]
    if len(candidates) > 1:
        raise ScriptError(f"several sections can hold the vector table: {', '.join(candidates)}")
    name = candidates[0]
    if not names[name]:
        warn(f"{name} is not inside of KEEP(): the linker drops the vector table with --gc-sections")
    return name


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Print the name of the vector table section used in a linker script.",
        epilog="example: %(prog)s bsp/nrf54_xxaa.ld -L bsp")
    parser.add_argument("ldscript", type=Path, nargs="+",
                        help="linker script; several ones are read as one, like several -T options")
    parser.add_argument("-L", type=Path, action="append", default=[], metavar="DIR", dest="library_dirs",
                        help="where to look for INCLUDE files, can be repeated. "
                             "The current directory and the ones of the scripts are always used")
    parser.add_argument("--unknown-library-dir", action="append_const", const=None, dest="library_dirs",
                        help="stands for a -L directory that is not known, the order with -L matters. "
                             "It is an error if an INCLUDE file is not found before it")
    parser.add_argument("--dependencies", type=Path, metavar="FILE",
                        help="write the paths of all the scripts read to FILE, one per line")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        script = Script(args.ldscript, args.library_dirs)
        name = find_section(script.tokens)
        if args.dependencies:
            try:
                args.dependencies.write_text("".join(f"{path.as_posix()}\n" for path in dict.fromkeys(script.files)),
                                             encoding="utf-8")
            except OSError as error:
                raise ScriptError(f"cannot write {args.dependencies}: {error.strerror}") from error
    except ScriptError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
