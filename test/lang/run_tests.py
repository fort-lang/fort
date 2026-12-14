#!/usr/bin/env python3
"""Run the fort language test corpus.

Every test is a `.ft` file whose expected behavior is encoded in `//!`
directives; a directory containing `main.ft` is one multi-file test. Each test
is compiled with `fort` from `test/lang` as the working directory, run in a
fresh temporary directory, and judged against its directives. `xfail.txt`
lists the tests the compiler cannot pass yet. A listed test that passes is an
XPASS and fails the run. `--lint` validates the directives without a compiler, and
`--verify-ir` runs the LLVM verifier over the module of every test that
compiles, and fails a module that holds `llvm.memcpy`. `--check-json` is a
mode of its own: it runs `fort --check --json`
over each fail test and compares JSON diagnostics with text diagnostics.
A test with an `index.json` file is
selected too, and its golden identifier index is held against the `"symbols"`
of a `--index` run. A fail test holds the compiler's whole stderr in a golden
file beside it, and `--bless` writes the goldens of the selected fail tests.
`--shard K/N` runs part K of N disjoint parts of the selected tests, so N runs
together run each selected test once.

Standard library only; Python 3.12.
"""

import argparse
import concurrent.futures
import dataclasses
import json
import os
import platform
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Keep corpus areas in their specified order.
AREAS = (
    "lexical constants operators casts mutability ownership declarations control switch "
    "defer functions structs enums arrays spans strings pointers globals builtins errors "
    "modes modules ffi stdlib"
).split()

KINDS = ("run", "fail")
RUN_ONLY = ("args", "link", "stdin", "stdout", "exit", "abort", "signal")
FAIL_ONLY = ("error", "error-any")
# Directives that take no text, the ones that take text, and the ones that
# can be repeated.
BLOCKS = ("stdin", "stdout")
WITH_TEXT = ("flags", "args", "link", "exit", "signal", "stderr", "error", "error-any")
REPEATABLE = ("link", "stderr", "error-any")
# A run directive of PER_OS can carry a target-OS suffix (`//! stdout-macos:`,
# `//! signal-macos: TRAP`). The suffix is a `$cfg(target_os)` value. The
# suffixed directive replaces the plain one when the harness runs for that OS.
TARGET_OSES = ("linux", "macos")
PER_OS = ("stdout", "exit", "abort", "signal", "stderr")
OUTCOMES = ("exit", "abort", "signal")
HEADER_MARKERS = ("//!", "//<", "//|")

XFAIL_NAME = "xfail.txt"
# `--cc` must be clang. The command line names its target.
DEFAULT_CC = "clang"
DEFAULT_TARGET = "x86_64-linux-gnu"
DEFAULT_OPT = "opt-18"
DEFAULT_QEMU_LD_PREFIX = "/usr/x86_64-linux-gnu"
# The Mac triple the compiler accepts (D14.1): a three-part version, ASCII digits only.
MACOS_TARGET_RE = re.compile(r"arm64-apple-macosx[0-9]+\.[0-9]+\.[0-9]+")
DEFAULT_TIMEOUT = 60.0
# qemu-user reports a fatal signal on the program's stderr ("qemu: uncaught
# target signal 6 (Abort) - core dumped"); native execution prints nothing.
QEMU_NOTICE_PREFIX = b"qemu: uncaught target signal"
MAX_EXIT = 255
# The signals `//! signal:` may name, by their POSIX name without the `SIG`
# prefix; `//! abort` is the older spelling of `signal: ABRT`. A number is not
# accepted because the set is fixed.
SIGNALS = {
    "ABRT": signal.SIGABRT,
    "BUS": signal.SIGBUS,
    "FPE": signal.SIGFPE,
    "ILL": signal.SIGILL,
    "SEGV": signal.SIGSEGV,
    "TRAP": signal.SIGTRAP,
}
VERDICTS = ("PASS", "FAIL", "XFAIL", "XPASS", "ERROR")

# The flag of a test that selects an output mode that does not combine with `--check`. The test
# run holds the status of that mode; check_command leaves the flag out, so the `--check` runs of
# `--check-json` hold the same diagnostics.
NOT_WITH_CHECK = ("--fir",)

# The `fort --check --json` document keys, the keys of a
# diagnostic and of a note, and the version this harness reads.
DOCUMENT_KEYS = ("version", "files", "diagnostics", "symbols")
DIAGNOSTIC_KEYS = ("file", "line", "col", "end_line", "end_col", "severity", "message", "notes")
NOTE_KEYS = ("file", "line", "col", "end_line", "end_col", "message")
# One identifier index record and its nested declaration range.
SYMBOL_KEYS = (
    "file",
    "line",
    "col",
    "end_line",
    "end_col",
    "name",
    "kind",
    "type",
    "is_decl",
    "decl",
)
RANGE_KEYS = ("file", "line", "col", "end_line", "end_col")
# Identifier index kinds use the same spelling as diagnostics.
SYMBOL_KINDS = (
    "module",
    "fn",
    "extern fn",
    "struct",
    "enum",
    "enum member",
    "field",
    "constant",
    "global",
    "local",
    "parameter",
    "builtin",
)
DOCUMENT_VERSION = 1
# The golden identifier index of a test: the "symbols" of its `--index` run,
# one record per line, beside its test.
INDEX_NAME = "index.json"
# The golden stderr of a fail test: `<stem>.stderr` beside a single-file test,
# GOLDEN_DIR_NAME in the directory of a directory test.
GOLDEN_SUFFIX = ".stderr"
GOLDEN_DIR_NAME = "expected.stderr"
# A golden spells the `--std-dir` prefix of a path as STD_MARK and the
# absolute path of the corpus root as ROOT_MARK, because both differ between
# machines. A module's identity is its real path, so a message about two
# names for one file quotes the root in full.
STD_MARK = b"<std>"
ROOT_MARK = b"<root>"

DIRECTIVE_RE = re.compile(r"^//! ([a-z][a-z-]*)(:(.*))?$")
ANNOTATION_RE = re.compile(r"^(.*?\S)\s*//! error:(.*)$")
DIAGNOSTIC_RE = re.compile(r"^(.+):(\d+):(\d+): error: (.*)$")
REPORT_RE = re.compile(r"^(.+):(\d+):(\d+): (error|note): (.*)$")

# A header line starts with its file path. Each line the compiler shows under
# it starts with a space, and the two patterns above read header lines only.
# No path of the corpus starts with a space, so the first byte decides.
RENDERED_PREFIX = " "

# The lexer reports a position because rejected bytes are not a token.
# Thus, lexer diagnostic ranges can be empty. These are the messages of `fail` and `fail_text`
# in bootstrap0/src/lexer.c, by the part of each that never
# varies. An unknown lexer message fails a fail test's range
# check. Add the message here or give the diagnostic a range.
# The message of bytes that are no UTF-8 text is of src/fort/lexer.ft only.
LEXICAL_MESSAGES = (
    "block comments are not supported",
    "'_' must stand between two digits",
    "is a reserved word",
    "decimal literal may not start with '0'",
    "float literals have no suffix",
    "is not a float literal",
    "integer literal too large",
    "integer literals have no suffix",
    "invalid digit ",
    "literal needs at least one digit",
    "unknown escape ",
    "'\\' followed by byte ",
    "'\\x' needs exactly two hex digits",
    "unterminated char literal",
    "char literal holds exactly one character",
    "non-ASCII byte in char literal",
    "control character in char literal",
    "unterminated string literal",
    "non-ASCII byte outside a string literal or comment",
    "invalid UTF-8 sequence at byte ",
    "unexpected character ",
    "unexpected byte ",
)
NUMBERED_RE = re.compile(r"^(\d{3})_([a-z0-9_]+)$")
NAME_RE = re.compile(r"^[a-z0-9_]+$")


# ---- data ---------------------------------------------------------------------


@dataclasses.dataclass
class Test:
    """One language test: a single `.ft` file or a directory with `main.ft`.

    Paths are relative to test/lang and use forward slashes.
    `path` names a multi-file directory. `entry` names the compiler input.
    """

    path: str
    entry: str
    expected_kind: str  # the kind the directory implies: run under run/ and programs/
    kind: str = ""  # the kind of the first line
    flags: list = dataclasses.field(default_factory=list)
    args: list = dataclasses.field(default_factory=list)
    links: list = dataclasses.field(default_factory=list)
    stdin: bytes = b""
    stdout: bytes = b""
    exit: int = 0
    abort: bool = False
    signal_name: str = ""  # a key of SIGNALS, or "" when the program must not die
    stderr: list = dataclasses.field(default_factory=list)
    errors: list = dataclasses.field(default_factory=list)  # (file, line, substring)
    error_any: list = dataclasses.field(default_factory=list)
    problems: list = dataclasses.field(default_factory=list)
    golden_index: bool = False  # an index.json file contains its golden index
    golden: bool = False  # a golden stderr file stands beside the test
    # The `-<os>` directives, by OS: a dict with keys among `stdout`, `exit`,
    # `abort`, `signal_name` and `stderr`. `select_target_os` applies one.
    variants: dict = dataclasses.field(default_factory=dict)

    @property
    def multi(self):
        return not self.path.endswith(".ft")

    @property
    def golden_path(self):
        """The path of the golden stderr of this test, relative to the corpus root."""
        if self.multi:
            return self.path + "/" + GOLDEN_DIR_NAME
        return self.path[: -len(".ft")] + GOLDEN_SUFFIX


@dataclasses.dataclass
class Proc:
    """The outcome of one child process."""

    argv: list
    returncode: int  # negative for a signal, as subprocess reports it
    stdout: bytes = b""
    stderr: bytes = b""
    timed_out: bool = False
    started: bool = True  # False when the executable could not be launched


@dataclasses.dataclass
class Diagnostic:
    """One text diagnostic or one diagnostic document record."""

    file: str
    line: int
    column: int
    message: str
    severity: str = "error"

    def text(self):
        """Return the text form of this diagnostic."""
        return "%s:%d:%d: %s: %s" % (self.file, self.line, self.column, self.severity, self.message)


@dataclasses.dataclass
class Result:
    test: Test
    verdict: str
    reason: str = ""
    procs: list = dataclasses.field(default_factory=list)
    workdir: str = ""

    def line(self):
        suffix = ": " + self.reason if self.reason else ""
        return "%s %s%s" % (self.verdict, self.test.path, suffix)


# ---- directives --------------------------------------------------------------


def parse_main(root, test, text):
    """Fill `test` from the directives of its entry file and validate them.

    The header is the leading run of `//!`, `//<` and `//|` lines; the rest of
    the file is scanned for `//! error:` annotations. Every problem is
    appended to `test.problems` as `<file>:<line>: <message>`.
    """
    lines = text.split("\n")
    header_end = 0
    while header_end < len(lines) and lines[header_end][:3] in HEADER_MARKERS:
        header_end += 1

    def problem(lineno, message):
        test.problems.append("%s:%d: %s" % (test.entry, lineno, message))

    if header_end == 0 or lines[0] not in ("//! run", "//! fail"):
        problem(1, "first line must be '//! run' or '//! fail'")
        return
    test.kind = lines[0][4:]
    if test.kind != test.expected_kind:
        problem(1, "'%s' test in a %s directory" % (test.kind, test.expected_kind))
    seen = {}  # directive name (suffix included) -> its line
    block = None  # the stdin: or stdout: directive the //< or //| lines belong to
    stdin_lines = []
    stdout_lines = {}  # "stdout" or "stdout-<os>" -> its //| lines
    for lineno in range(2, header_end + 1):
        line = lines[lineno - 1]
        marker = line[:3]
        if marker in ("//<", "//|"):
            if len(line) > 3 and line[3] != " ":
                problem(lineno, "'%s' must be followed by a space" % marker)
            elif marker == "//<" and block == "stdin":
                stdin_lines.append(line[4:])
            elif marker == "//|" and block in stdout_lines:
                stdout_lines[block].append(line[4:])
            else:
                problem(
                    lineno,
                    "'%s' line outside a '%s:' block"
                    % (marker, "stdin" if marker == "//<" else "stdout"),
                )
            continue
        block = None
        match = DIRECTIVE_RE.match(line)
        if not match:
            problem(lineno, "malformed directive '%s'" % line)
            continue
        name, has_colon, value = (
            match.group(1),
            match.group(2) is not None,
            (match.group(3) or "").strip(),
        )
        base, target = split_directive(name)
        if name in KINDS:
            problem(lineno, "'%s' is only allowed on the first line" % name)
        elif name == "error":
            problem(lineno, "'error' annotates a code line and cannot appear in the header")
        elif base in BLOCKS:
            if not has_colon or value:
                problem(lineno, "'%s:' takes no text on its line" % name)
            elif name in seen:
                problem(lineno, "duplicate '%s:' directive" % name)
            elif test.kind != "run":
                problem(lineno, "'%s' is only allowed in run tests" % name)
            else:
                seen[name] = lineno
                block = name
                if base == "stdout":
                    stdout_lines[name] = []
        elif base == "abort":
            if has_colon or value:
                problem(lineno, "'%s' takes no text" % name)
            elif name in seen:
                problem(lineno, "duplicate '%s' directive" % name)
            elif test.kind != "run":
                problem(lineno, "'%s' is only allowed in run tests" % name)
            else:
                seen[name] = lineno
                if target is None:
                    test.abort = True
                else:
                    test.variants.setdefault(target, {})["abort"] = True
        elif base in WITH_TEXT:
            if not has_colon or not value:
                problem(lineno, "'%s:' needs text" % name)
            elif base not in REPEATABLE and name in seen:
                problem(lineno, "duplicate '%s:' directive" % name)
            elif base in RUN_ONLY and test.kind != "run":
                problem(lineno, "'%s' is only allowed in run tests" % name)
            elif base in FAIL_ONLY and test.kind != "fail":
                problem(lineno, "'%s' is only allowed in fail tests" % name)
            else:
                seen[name] = lineno
                _apply_text_directive(root, test, base, value, problem, lineno, target)
        else:
            problem(lineno, "unknown directive '%s'" % name)
    # A run test states one outcome: a status, SIGABRT, or a named signal.
    # The `-<os>` directives state one outcome for each OS.
    for target in (None,) + TARGET_OSES:
        chosen = [_suffixed(name, target) for name in OUTCOMES if _suffixed(name, target) in seen]
        for index, first in enumerate(chosen):
            for second in chosen[index + 1 :]:
                problem(1, "'%s' and '%s' are mutually exclusive" % (first, second))
    # A `-<os>` directive refines a plain one: the plain one is the default of
    # every other OS, so a reader sees both outcomes in the header.
    for name, lineno in sorted(seen.items(), key=lambda item: item[1]):
        base, target = split_directive(name)
        if target is None:
            continue
        plain = OUTCOMES if base in OUTCOMES else (base,)
        if not any(other in seen for other in plain):
            problem(lineno, "'%s' needs a plain '%s' directive" % (name, "', '".join(plain)))
    test.stdin = b"".join(s.encode() + b"\n" for s in stdin_lines)
    for name, held in stdout_lines.items():
        text = b"".join(s.encode() + b"\n" for s in held)
        base, target = split_directive(name)
        if target is None:
            test.stdout = text
        else:
            test.variants.setdefault(target, {})["stdout"] = text
    parse_body(test, test.entry, lines[header_end:], header_end + 1)


def split_directive(name):
    """`(base, os)` of a directive name: `stdout-macos` is `("stdout", "macos")`.

    A name without a target suffix, `error-any` included, has os `None`.
    """
    base, dash, suffix = name.rpartition("-")
    if dash and suffix in TARGET_OSES and base in PER_OS:
        return base, suffix
    return name, None


def _suffixed(base, target):
    return base if target is None else "%s-%s" % (base, target)


def select_target_os(test, target):
    """The test with its `-<os>` directives applied for `target`.

    The plain directives stay in force where the OS states nothing. The
    outcome (`exit`, `abort` or `signal`) is replaced whole. The result is a
    copy, so a test object serves every OS.
    """
    chosen = test.variants.get(target)
    if not chosen:
        return test
    fields = {}
    if "stdout" in chosen:
        fields["stdout"] = chosen["stdout"]
    if "stderr" in chosen:
        fields["stderr"] = list(chosen["stderr"])
    if any(key in chosen for key in ("exit", "abort", "signal_name")):
        fields["exit"] = chosen.get("exit", 0)
        fields["abort"] = chosen.get("abort", False)
        fields["signal_name"] = chosen.get("signal_name", "")
    return dataclasses.replace(test, **fields)


def _apply_text_directive(root, test, name, value, problem, lineno, target=None):
    """Store a text directive; `target` names the OS of a `-<os>` form."""
    if name == "flags":
        test.flags = value.split()
    elif name == "args":
        test.args = value.split()
    elif name == "link":
        test.links.append(value)
        if not (root / value).is_file():
            problem(lineno, "link: file not found: %s" % value)
    elif name == "exit":
        if not value.isdigit() or int(value) > MAX_EXIT:
            problem(lineno, "exit: expected a status between 0 and %d" % MAX_EXIT)
        elif target is None:
            test.exit = int(value)
        else:
            test.variants.setdefault(target, {})["exit"] = int(value)
    elif name == "signal":
        # Accept only fixed POSIX names. Signal numbers are not portable
        # across the harness's native and qemu paths.
        if value not in SIGNALS:
            problem(lineno, "signal: expected one of %s" % ", ".join(sorted(SIGNALS)))
        elif target is None:
            test.signal_name = value
        else:
            test.variants.setdefault(target, {})["signal_name"] = value
    elif name == "stderr":
        if target is None:
            test.stderr.append(value)
        else:
            test.variants.setdefault(target, {}).setdefault("stderr", []).append(value)
    elif name == "error-any":
        test.error_any.append(value)


def parse_body(test, file, lines, first_lineno):
    """Collect the `//! error:` annotations from the code lines of `file`.

    `file` is relative to the corpus root. Sibling modules cannot contain directives.
    In the entry file, a later `//!` is a directive after the header.
    """
    sibling = file != test.entry

    def problem(lineno, message):
        test.problems.append("%s:%d: %s" % (file, lineno, message))

    for lineno, line in enumerate(lines, first_lineno):
        stripped = line.lstrip()
        if stripped[:3] == "//!":
            problem(
                lineno,
                "directives belong in main.ft only" if sibling else "directive after the header",
            )
        elif stripped[:3] in ("//|", "//<"):
            problem(lineno, "'%s' line outside the header" % stripped[:3])
        elif "//!" in line:
            match = ANNOTATION_RE.match(line)
            substring = match.group(2).strip() if match else ""
            if not match:
                problem(lineno, "only '//! error:' may follow code on a line")
            elif "//!" in substring:
                problem(lineno, "more than one annotation on the line")
            elif not substring:
                problem(lineno, "'error:' needs text")
            elif test.kind != "fail":
                problem(lineno, "'error' is only allowed in fail tests")
            else:
                test.errors.append((file, lineno, substring))


def load_test(root, test):
    """Parse the entry file and, for a multi-file test, every sibling `.ft`."""
    entry = root / test.entry
    parse_main(root, test, entry.read_text(encoding="utf-8", errors="replace"))
    if test.multi:
        for sibling in sorted((root / test.path).rglob("*.ft")):
            if sibling != entry:
                rel = sibling.relative_to(root).as_posix()
                text = sibling.read_text(encoding="utf-8", errors="replace")
                parse_body(test, rel, text.split("\n"), 1)
    if test.kind == "fail" and not test.errors and not test.error_any:
        test.problems.append("%s:1: fail test without an 'error' or 'error-any'" % test.entry)
    return test


# ---- discovery ---------------------------------------------------------------


def numbering_problems(where, names):
    """The gap and duplicate problems of the `NNN_`-prefixed `names`, from 001 up."""
    problems = []
    numbers = {}
    for name in names:
        match = NUMBERED_RE.match(name)
        if match:
            numbers.setdefault(int(match.group(1)), []).append(name)
    expected = 1
    for number in sorted(numbers):
        holders = numbers[number]
        if len(holders) > 1:
            problems.append("%s: duplicate number %03d: %s" % (where, number, ", ".join(holders)))
        if number != expected:
            problems.append(
                "%s: gap in numbering: expected %03d, found %03d" % (where, expected, number)
            )
        expected = number + 1
    return problems


def _discover_dir(root, directory, expected_kind, numbered, tests, problems):
    """Register the tests directly under `directory` (an area or programs/).

    Directory tests (`<name>/main.ft`) exist only under `modules`.
    """
    names = []
    goldens = []
    for entry in sorted(directory.iterdir()):
        rel = entry.relative_to(root).as_posix()
        if entry.is_file() and entry.suffix == GOLDEN_SUFFIX:
            goldens.append(entry)
        elif entry.is_dir():
            if directory.name != "modules":
                problems.append("%s: directory test outside modules" % rel)
            elif not (entry / "main.ft").is_file():
                problems.append("%s: directory without main.ft" % rel)
            elif not (NUMBERED_RE.match(entry.name) or NAME_RE.match(entry.name)):
                problems.append("%s: bad test name" % rel)
            else:
                names.append(entry.name)
                test = Test(rel, rel + "/main.ft", expected_kind)
                # The golden identifier index lives beside the test's
                # sources, so it is the one file there that is not fort.
                test.golden_index = (entry / INDEX_NAME).is_file()
                test.golden = (entry / GOLDEN_DIR_NAME).is_file()
                tests.append(test)
                for extra in sorted(entry.rglob("*")):
                    if not extra.is_file() or extra.suffix == ".ft":
                        continue
                    if extra.parent == entry and extra.name == INDEX_NAME:
                        problems.extend(golden_index_problems(root, extra))
                        continue
                    if extra.parent == entry and extra.name == GOLDEN_DIR_NAME:
                        continue
                    problems.append("%s: unexpected file" % extra.relative_to(root).as_posix())
        elif entry.suffix == ".ft":
            valid = NUMBERED_RE.match(entry.stem) if numbered else NAME_RE.match(entry.stem)
            if not valid:
                problems.append("%s: bad test name" % rel)
            else:
                names.append(entry.stem)
                test = Test(rel, rel, expected_kind)
                test.golden = entry.with_suffix(GOLDEN_SUFFIX).is_file()
                tests.append(test)
        else:
            problems.append("%s: unexpected file" % rel)
    for golden in goldens:
        if not golden.with_suffix(".ft").is_file():
            problems.append("%s: golden without a test" % golden.relative_to(root).as_posix())
    if numbered:
        problems.extend(numbering_problems(directory.relative_to(root).as_posix(), names))


def discover(root):
    """Return (tests, problems) for the corpus under `root`, tests in path order."""
    tests = []
    problems = []
    for top, expected_kind in (("run", "run"), ("fail", "fail")):
        top_dir = root / top
        if not top_dir.is_dir():
            continue
        for area_dir in sorted(top_dir.iterdir()):
            rel = area_dir.relative_to(root).as_posix()
            if not area_dir.is_dir():
                problems.append("%s: unexpected file" % rel)
            elif area_dir.name not in AREAS:
                problems.append("%s: unknown area '%s'" % (rel, area_dir.name))
            else:
                _discover_dir(root, area_dir, expected_kind, True, tests, problems)
    programs = root / "programs"
    if programs.is_dir():
        _discover_dir(root, programs, "run", False, tests, problems)
    _discover_module_tests(root, tests, problems)
    _report_misplaced_tests(root, problems)
    tests.sort(key=lambda t: t.path)
    return tests, problems


# The directories of a corpus whose contents `discover` walks by name.
WALKED_TOPS = ("run", "fail", "programs")
# The directory of a module corpus that holds shared code and no test.
SUPPORT_DIR = "support"


def _report_misplaced_tests(root, problems):
    """Report a `<x>_test.ft` in `support/`, which holds shared code only.

    `_discover_module_tests` takes each other `*_test.ft` outside `run`, `fail` and
    `programs`, so a test in support/ is the one that would run nowhere.
    """
    for entry in sorted((root / SUPPORT_DIR).rglob("*.ft")):
        if entry.stem.endswith("_test"):
            problems.append("%s: test in support/, which holds shared code only"
                            % entry.relative_to(root).as_posix())


def _discover_module_tests(root, tests, problems):
    """Register the `<x>_test.ft` files of `root` and its subdirectories as run tests.

    test/fort uses unnumbered programs that import compiler modules with `-I`.
    Each test takes the name of the module that it tests, and a nested module takes a
    nested test: `fir/flow_test.ft` tests `src/fort/fir/flow.ft`. The compiler runs in
    `root`, so a nested test spells its `-I` roots as a test at the root does.
    `run`, `fail`, `programs` and `support` hold no module test.
    These tests do not belong to the numbered language corpus areas.
    `test/lang` contains no module test.
    """
    for entry in sorted(root.rglob("*.ft")):
        parts = entry.relative_to(root).parts
        if len(parts) > 1 and parts[0] in WALKED_TOPS + (SUPPORT_DIR,):
            continue
        rel = entry.relative_to(root).as_posix()
        # A `.ft` outside those directories that is not a test is a typo
        # nothing would ever run, as `containers_tets.ft` would be. So it is a
        # problem rather than a file to skip.
        names = [part for part in parts[:-1]] + [entry.stem]
        if not all(NAME_RE.match(name) for name in names) or not entry.stem.endswith("_test"):
            problems.append("%s: bad test name" % rel)
            continue
        tests.append(Test(rel, rel, "run"))


def load_expectations(path):
    """The path prefixes listed in `path` (None: none); `#` comments and blanks skipped."""
    prefixes = []
    if path is None:
        return prefixes
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip()
            if line:
                prefixes.append(line)
    return prefixes


def listed(test, prefixes):
    return any(test.path.startswith(p) for p in prefixes)


def expectation_problems(label, prefixes, tests):
    """Every prefix of an expectation list must select at least one test."""
    return [
        "%s: '%s' matches no test" % (label, p)
        for p in prefixes
        if not any(listed(t, [p]) for t in tests)
    ]


def select(tests, filters):
    """Positional filters select the tests whose path contains any of them."""
    if not filters:
        return tests
    return [t for t in tests if any(f in t.path for f in filters)]


def exclude_exact(tests, paths):
    """Remove only tests whose complete corpus path occurs in `paths`."""
    return [test for test in tests if test.path not in paths]


def shard(tests, part, parts):
    """Part `part` of `parts`: the tests at positions part, part + parts, ... (from 1).

    The parts are disjoint and together hold each test once, so `parts` runs of
    `--shard` run the corpus once. Position order alternates neighbours with
    one prefix, such as `fir_lower_`, between the parts.
    """
    return tests[part - 1 :: parts]


def parse_shard(text):
    """Read `K/N` with 1 <= K <= N; argparse reports a ValueError as a usage error."""
    part, sep, parts = text.partition("/")
    if not sep or not part.isdigit() or not parts.isdigit():
        raise ValueError(text)
    part, parts = int(part), int(parts)
    if not 1 <= part <= parts:
        raise ValueError(text)
    return part, parts


# ---- judging --------------------------------------------------------------------------


def parse_diagnostics(stderr, root):
    """Return compiler error lines in order."""
    diagnostics = []
    for raw in stderr.decode("utf-8", errors="replace").split("\n"):
        if raw.startswith(RENDERED_PREFIX):
            continue
        match = DIAGNOSTIC_RE.match(raw)
        if match:
            file = _normalize_file(match.group(1), root)
            diagnostics.append(
                Diagnostic(file, int(match.group(2)), int(match.group(3)), match.group(4))
            )
    return diagnostics


def parse_reports(stderr, root):
    """Return each compiler error and note in order.

    A note belongs to the error before it, which is what the document nests
    so the two forms are compared as one sequence.
    """
    reports = []
    for raw in stderr.decode("utf-8", errors="replace").split("\n"):
        if raw.startswith(RENDERED_PREFIX):
            continue
        match = REPORT_RE.match(raw)
        if match:
            reports.append(
                Diagnostic(
                    _normalize_file(match.group(1), root),
                    int(match.group(2)),
                    int(match.group(3)),
                    match.group(5),
                    match.group(4),
                )
            )
    return reports


def _normalize_file(file, root):
    """Map an absolute diagnostic path back to the corpus root."""
    path = Path(file)
    if path.is_absolute():
        try:
            return path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return path.as_posix()
    return os.path.normpath(file).replace(os.sep, "/")


def _first_line(data, limit=200):
    text = data.decode("utf-8", errors="backslashreplace").strip()
    return text.split("\n", 1)[0][:limit]


def _describe_status(returncode):
    if returncode < 0:
        # Name the signal the way a `signal:` directive spells it, so the two
        # sides of a failure message can be compared by eye.
        for name, number in SIGNALS.items():
            if number == -returncode:
                return "SIG" + name
        return "signal %d" % -returncode
    return "exit %d" % returncode


def judge_compile(proc, expect_success):
    """Return (verdict, reason) for the compiler step, or (None, "") when it is as expected.

    Exit 0 and 1 are compiler results. Exit 2, a signal, or a timeout
    indicates a harness ERROR.
    """
    if proc.timed_out:
        return "ERROR", "compiler timed out"
    if not proc.started:
        return "ERROR", "compiler failed to start: " + _first_line(proc.stderr)
    if proc.returncode == 0:
        if expect_success:
            return None, ""
        return "FAIL", "compiled successfully, expected exit 1"
    if proc.returncode == 1:
        if not expect_success:
            return None, ""
        detail = _first_line(proc.stderr)
        return "FAIL", "compiler exited 1" + (": " + detail if detail else "")
    if proc.returncode < 0:
        return "ERROR", "compiler killed by signal %d" % -proc.returncode
    detail = _first_line(proc.stderr)
    return "ERROR", "compiler exited %d" % proc.returncode + (": " + detail if detail else "")


def _stderr_problems(expected, stderr):
    text = stderr.decode("utf-8", errors="replace")
    return ["stderr lacks '%s'" % s for s in expected if s not in text]


def drop_qemu_notice(stderr):
    """The program's stderr without the lines qemu-user adds when a signal kills it."""
    lines = stderr.split(b"\n")
    kept = [line for line in lines if not line.startswith(QEMU_NOTICE_PREFIX)]
    return b"\n".join(kept)


def _split_output(data):
    """The lines of `data`; an unterminated last line counts as a line."""
    parts = data.decode("utf-8", errors="backslashreplace").split("\n")
    return parts if parts[-1] else parts[:-1]


def _stdout_problems(expected, actual):
    """Describe the first difference between the expected and actual stdout (byte exact)."""
    if expected == actual:
        return []
    want = _split_output(expected)
    got = _split_output(actual)
    for i, (w, g) in enumerate(zip(want, got), 1):
        if w != g:
            return ["stdout line %d: expected %r, got %r" % (i, w, g)]
    if len(got) < len(want):
        return ["stdout ends after line %d, expected %r" % (len(got), want[len(got)])]
    if len(got) > len(want):
        return ["stdout line %d unexpected: %r" % (len(want) + 1, got[len(want)])]
    return ["stdout lacks the final newline"]


def normalize_stderr(stderr, std_dir, root=ROOT):
    """The compiler's stderr as a golden holds it.

    `<std-dir>/` becomes `<std>/` and `<corpus root>/` becomes `<root>/`.
    """
    if std_dir:
        stderr = stderr.replace((std_dir.rstrip("/") + "/").encode(), STD_MARK + b"/")
    resolved = str(Path(root).resolve()).rstrip("/") + "/"
    return stderr.replace(resolved.encode(), ROOT_MARK + b"/")


def golden_problems(test, stderr, root=ROOT):
    """Compare the normalized `stderr` of a fail test with its golden, byte for byte.

    A missing golden is a problem, so every fail test pins its whole stderr.
    A difference names the first line that differs and shows both spellings.
    """
    path = root / test.golden_path
    try:
        want = path.read_bytes()
    except FileNotFoundError:
        return ["no golden %s (--bless writes it)" % test.golden_path]
    except OSError as e:
        return ["golden %s cannot be read: %s" % (test.golden_path, e)]
    if want == stderr:
        return []
    want_lines = want.decode("utf-8", errors="backslashreplace").split("\n")
    got_lines = stderr.decode("utf-8", errors="backslashreplace").split("\n")
    for i in range(max(len(want_lines), len(got_lines))):
        wanted = want_lines[i] if i < len(want_lines) else None
        found = got_lines[i] if i < len(got_lines) else None
        if wanted != found:
            return [
                "stderr differs from %s at line %d: expected %r, got %r"
                % (test.golden_path, i + 1, wanted, found)
            ]
    return ["stderr differs from %s" % test.golden_path]


def write_golden(test, stderr, root=ROOT):
    """Write the normalized `stderr` of a fail test as its golden."""
    (root / test.golden_path).write_bytes(stderr)


def judge_fail(test, compile_proc, root=ROOT, std_dir=None):
    """Judge a fail test: exit 1 with only annotated diagnostics and the golden stderr."""
    verdict, reason = judge_compile(compile_proc, False)
    if verdict:
        return verdict, reason
    diagnostics = parse_diagnostics(compile_proc.stderr, root)
    if not diagnostics:
        return "FAIL", "compiler exited 1 without diagnostics"
    problems = []
    annotated = {(f, line) for f, line, _ in test.errors}
    for file, line, substring in test.errors:
        on_line = [d for d in diagnostics if d.file == file and d.line == line]
        if not on_line:
            problems.append("no diagnostic on %s:%d (expected '%s')" % (file, line, substring))
        elif not any(substring in d.message for d in on_line):
            problems.append(
                "diagnostic on %s:%d lacks '%s': %s" % (file, line, substring, on_line[0].message)
            )
    for substring in test.error_any:
        if not any(substring in d.message for d in diagnostics):
            problems.append("no diagnostic containing '%s'" % substring)
    for d in diagnostics:
        if (d.file, d.line) not in annotated and not any(s in d.message for s in test.error_any):
            problems.append("unannotated diagnostic %s:%d: %s" % (d.file, d.line, d.message))
    problems.extend(_stderr_problems(test.stderr, compile_proc.stderr))
    normalized = normalize_stderr(compile_proc.stderr, std_dir, root)
    problems.extend(golden_problems(test, normalized, root))
    if problems:
        return "FAIL", "; ".join(problems)
    return "PASS", ""


def judge_run(test, compile_proc, link_proc, run_proc):
    """Judge a run test through compile status, stdout, run status, and stderr.

    A harness link or launch failure is an ERROR. A program timeout is a FAIL.

    The harness drops the notice that qemu-user appends after a signal kills
    the program. It then looks for the `stderr:` substrings. Thus, an `abort`
    or `signal:` test sees the same stderr under qemu and natively.
    """
    verdict, reason = judge_compile(compile_proc, True)
    if verdict:
        return verdict, reason
    if link_proc is not None and link_proc.returncode != 0:
        if link_proc.timed_out:
            return "ERROR", "link timed out"
        return "ERROR", "link failed: %s" % _first_line(link_proc.stderr)
    if not run_proc.started:
        return "ERROR", "program failed to start: " + _first_line(run_proc.stderr)
    if run_proc.timed_out:
        return "FAIL", "program timed out"
    problems = _stdout_problems(test.stdout, run_proc.stdout)
    # `abort` is the spelling of `signal: ABRT`.
    wanted = "ABRT" if test.abort else test.signal_name
    if wanted:
        if run_proc.returncode != -SIGNALS[wanted]:
            problems.append(
                "expected SIG%s, got %s" % (wanted, _describe_status(run_proc.returncode))
            )
    elif run_proc.returncode != test.exit:
        problems.append(
            "expected exit %d, got %s" % (test.exit, _describe_status(run_proc.returncode))
        )
    problems.extend(_stderr_problems(test.stderr, drop_qemu_notice(run_proc.stderr)))
    if problems:
        return "FAIL", "; ".join(problems)
    return "PASS", ""


# ---- check document ---------------------------------------------------------


def source_lines(root, file, cache):
    """The lines of a file of the closure as byte strings, or None.

    Columns count bytes, so the file is read as bytes. A file
    ending in a newline yields a last, empty line, which is where the end of
    the file is.
    """
    if file not in cache:
        try:
            cache[file] = (root / file).read_bytes().split(b"\n")
        except OSError:
            cache[file] = None
    return cache[file]


def empty_range_is_allowed(record, lines):
    """Whether an empty range is a position the compiler has no extent for.

    Three cases qualify. An error can lack a file position and use 1:1.
    The position can be at file end. A lexical error can point at non-token bytes.
    """
    if (record["line"], record["col"]) == (1, 1):
        return True
    if record["line"] == len(lines) and record["col"] == len(lines[-1]) + 1:
        return True
    # A record of the index has no message and no other empty range: a name
    # token has bytes.
    return any(text in record.get("message", "") for text in LEXICAL_MESSAGES)


def range_problems(where, record, lines):
    """Return problems for one ordered, in-file, non-empty range.

    The start is inclusive and the end exclusive, so a column one past the last
    byte of its line is in range.
    """
    problems = []
    start = (record["line"], record["col"])
    end = (record["end_line"], record["end_col"])
    if end < start:
        problems.append("%s: range %d:%d-%d:%d ends before it starts" % ((where,) + start + end))
    for what, (line, col) in (("start", start), ("end", end)):
        if line < 1 or line > len(lines):
            problems.append("%s: %s line %d is outside the file" % (where, what, line))
        elif col < 1 or col > len(lines[line - 1]) + 1:
            problems.append("%s: %s column %d is outside line %d" % (where, what, col, line))
    if not problems and start == end and not empty_range_is_allowed(record, lines):
        problems.append("%s: empty range at %d:%d" % ((where,) + start))
    return problems


def _keys_problem(where, record, keys):
    if sorted(record) != sorted(keys):
        return ["%s: keys are %s, expected %s" % (where, sorted(record), sorted(keys))]
    return []


def _record_problems(where, record, keys, root, files, cache):
    """Return shape and range problems for one diagnostic or note."""
    problems = _keys_problem(where, record, keys)
    if problems:
        return problems
    return _range_problems(where, record, root, files, cache)


def render_index(symbols):
    """Render a golden `"symbols"` array with one record per line.

    The keys keep the document's order, so a golden file is a diff of the index
    and never of a formatter.
    """
    return "".join(json.dumps(record, separators=(", ", ": ")) + "\n" for record in symbols)


def golden_index_problems(root, path):
    """Return lint problems for a golden index file.

    The lint also compares each record with `render_index`. Thus, a manually
    respelled golden file fails here, not during the byte comparison.
    """
    where = path.relative_to(root).as_posix()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return ["%s: cannot be read: %s" % (where, e)]
    problems = []
    lines = text.splitlines()
    if not lines:
        problems.append("%s: no records" % where)
    for i, line in enumerate(lines, start=1):
        try:
            record = json.loads(line)
        except ValueError as e:
            problems.append("%s:%d: not one JSON record: %s" % (where, i, e))
            continue
        if not isinstance(record, dict):
            problems.append("%s:%d: not an object" % (where, i))
            continue
        found = _keys_problem("%s:%d" % (where, i), record, SYMBOL_KEYS)
        if found:
            problems.extend(found)
        elif record["kind"] not in SYMBOL_KINDS:
            problems.append("%s:%d: kind is %r" % (where, i, record["kind"]))
        elif render_index([record]) != line + "\n":
            problems.append("%s:%d: not spelled as the harness writes a record" % (where, i))
    return problems


def _range_problems(where, record, root, files, cache):
    """Return problems for one ordered range inside a closure file."""
    problems = []
    file = _normalize_file(record["file"], root)
    if file not in files:
        problems.append("%s: '%s' is not in \"files\"" % (where, file))
    lines = source_lines(root, file, cache)
    if lines is None:
        problems.append("%s: '%s' cannot be read" % (where, file))
    else:
        problems.extend(range_problems(where, record, lines))
    return problems


def symbol_problems(where, record, root, files, cache):
    """Return problems for one identifier index record.

    Check the shape, kind, type, range, and declaration.
    `"type"` is a string or null. `"decl"` is a closure range or null for a builtin.
    A declaration points to its own range. An `as` alias can point into another file.
    """
    problems = _keys_problem(where, record, SYMBOL_KEYS)
    if problems:
        return problems
    if record["kind"] not in SYMBOL_KINDS:
        problems.append("%s: kind is %r" % (where, record["kind"]))
    if not isinstance(record["is_decl"], bool):
        problems.append("%s: is_decl is %r" % (where, record["is_decl"]))
    if record["type"] is not None and not isinstance(record["type"], str):
        # The type is absent only when the declaration failed to check.
        problems.append("%s: type is %r" % (where, record["type"]))
    problems.extend(_range_problems(where, record, root, files, cache))
    decl = record["decl"]
    if decl is None:
        # No source declares a builtin, and everything else is declared
        # somewhere.
        if record["kind"] != "builtin":
            problems.append('%s: only a builtin has a null "decl"' % where)
        return problems
    found = _keys_problem("%s.decl" % where, decl, RANGE_KEYS)
    if found:
        return problems + found
    problems.extend(_range_problems("%s.decl" % where, decl, root, files, cache))
    same_range = [decl[k] for k in RANGE_KEYS] == [record[k] for k in RANGE_KEYS]
    elsewhere = _normalize_file(decl["file"], root) != _normalize_file(record["file"], root)
    if record["is_decl"] and not same_range and not elsewhere:
        # A declaration is its own "decl"; only an alias declares a name here
        # for something declared in another file.
        problems.append('%s: the declaration\'s "decl" is not its own range' % where)
    return problems


def document_problems(doc, root, cache, indexed=False):
    """Return shape, file, and range problems for one diagnostic document."""
    if not isinstance(doc, dict):
        return ["the document is not an object"]
    problems = _keys_problem("document", doc, DOCUMENT_KEYS)
    if problems:
        return problems
    if doc["version"] != DOCUMENT_VERSION:
        problems.append("version is %r, expected %d" % (doc["version"], DOCUMENT_VERSION))
    files = [_normalize_file(f, root) for f in doc["files"]]
    for file in files:
        if source_lines(root, file, cache) is None:
            problems.append("files: '%s' cannot be read" % file)
    if not indexed:
        # The index is filled by --index alone and is a member of every
        # document either way.
        if doc["symbols"] != []:
            problems.append("symbols is not empty: %r" % (doc["symbols"],))
    else:
        for i, record in enumerate(doc["symbols"]):
            problems.extend(symbol_problems("symbols[%d]" % i, record, root, files, cache))
    after_error = False
    for i, diagnostic in enumerate(doc["diagnostics"]):
        where = "diagnostics[%d]" % i
        found = _record_problems(where, diagnostic, DIAGNOSTIC_KEYS, root, files, cache)
        problems.extend(found)
        if found:
            continue
        if diagnostic["severity"] not in ("error", "note"):
            problems.append("%s: severity is %r" % (where, diagnostic["severity"]))
        if diagnostic["severity"] == "note" and after_error:
            # A note belongs to the error before it and is nested in its
            # "notes", never listed beside it.
            problems.append('%s: a note after an error must be nested in its "notes"' % where)
        after_error = after_error or diagnostic["severity"] == "error"
        for j, note in enumerate(diagnostic["notes"]):
            problems.extend(
                _record_problems("%s.notes[%d]" % (where, j), note, NOTE_KEYS, root, files, cache)
            )
    return problems


def _report_of(record, root, severity):
    return Diagnostic(
        _normalize_file(record["file"], root),
        record["line"],
        record["col"],
        record["message"],
        severity,
    )


def document_reports(doc, root):
    """Return document records in text-output order.

    Each diagnostic comes first and the notes nested in it follow, which is
    where the text form puts them.
    """
    reports = []
    for diagnostic in doc["diagnostics"]:
        reports.append(_report_of(diagnostic, root, diagnostic["severity"]))
        for note in diagnostic["notes"]:
            reports.append(_report_of(note, root, "note"))
    return reports


def sequence_problems(from_text, from_json):
    """Return sequence differences between text and document records.

    The document lists diagnostics in report order. The text form uses the
    same order. Thus, a reordered or duplicate record is a difference, not
    only a missing record.
    """
    problems = []
    for i, (text, document) in enumerate(zip(from_text, from_json)):
        if text != document:
            problems.append(
                "report %d is '%s' in the text form and '%s' in the document"
                % (i + 1, text.text(), document.text())
            )
            return problems
    for text in from_text[len(from_json) :]:
        problems.append("only in the text form: %s" % text.text())
    for document in from_json[len(from_text) :]:
        problems.append("only in the document: %s" % document.text())
    return problems


def _answer_problem(proc, label):
    """Return a verdict when `proc` is not compiler result 0 or 1."""
    if proc.timed_out:
        return "ERROR", "%s: compiler timed out" % label
    if not proc.started:
        return "ERROR", "%s: compiler failed to start: %s" % (label, _first_line(proc.stderr))
    if proc.returncode < 0:
        return "ERROR", "%s: compiler killed by signal %d" % (label, -proc.returncode)
    if proc.returncode > 1:
        detail = _first_line(proc.stderr)
        return "ERROR", "%s: compiler exited %d%s" % (
            label,
            proc.returncode,
            ": " + detail if detail else "",
        )
    return None, ""


def files_problems(test, files):
    """Return missing required entries from `"files"`.

    The list contains each file that the compiler read. It always contains the
    entry file. Each diagnostic also checks its named file. An unreached test
    module is correctly absent. For example, `fail/modules/003_late_import`
    rejects an import before it opens the sibling.
    """
    if test.entry in files:
        return []
    return ["files: the entry '%s' is missing" % test.entry]


def index_of_the_test(test, symbols):
    """Return symbol records for the test's own files.

    The index covers every module of the closure that was checked, and every
    closure holds `std.rt` and its imports. Thus, a run over any test
    answers with the whole standard library's records too. Those cannot stand
    in a golden: their file names are the `--std-dir` the run was given, which
    is a build directory and differs between machines. Therefore, the golden
    holds records for files under the test directory. The test examines those
    files. This function drops the library records.
    """
    prefix = test.path + "/"
    return [record for record in symbols if str(record.get("file", "")).startswith(prefix)]


def golden_index_diff(test, symbols, root):
    """Return the first difference from the test's golden index.

    The golden contains the run's `"symbols"` for the test files, one record
    per line. Thus, a mismatch names the line and shows both spellings.
    """
    path = root / test.path / INDEX_NAME
    try:
        want = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return ["%s: cannot be read: %s" % (INDEX_NAME, e)]
    got = render_index(index_of_the_test(test, symbols))
    if got == want:
        return []
    want_lines, got_lines = want.splitlines(), got.splitlines()
    for i in range(max(len(want_lines), len(got_lines))):
        wanted = want_lines[i] if i < len(want_lines) else "(no record)"
        found = got_lines[i] if i < len(got_lines) else "(no record)"
        if wanted != found:
            return ["%s:%d: expected %s, got %s" % (INDEX_NAME, i + 1, wanted, found)]
    return ["%s: differs from the index" % INDEX_NAME]


def judge_check_json(test, text_proc, json_proc, root=ROOT):
    """Judge one test's `--check --json` run against its own text form.

    The document must be the only stdout content and must have the required shape.
    Each range must lie inside its file. `"files"` must name each relevant file.
    Both runs must agree on status and ordered diagnostics.
    Exit 2 must leave stdout empty, so clients can distinguish a crash from a verdict.
    For `--index`, `"symbols"` must match the golden file byte for byte.
    """
    document_verdict, document_reason = _answer_problem(json_proc, "--json")
    if document_verdict and json_proc.stdout:
        # Exit 2 with a document on stdout is the one contract a client cannot
        # work around, so it is a failure and not an error.
        return "FAIL", "stdout is not empty after %s" % _describe_status(json_proc.returncode)
    for proc, label in ((text_proc, "text"), (json_proc, "--json")):
        verdict, reason = _answer_problem(proc, label)
        if verdict:
            return verdict, reason
    problems = []
    if json_proc.returncode != text_proc.returncode:
        problems.append(
            "--json exited %d, the text form %d" % (json_proc.returncode, text_proc.returncode)
        )
    if json_proc.stderr.strip():
        problems.append("--json wrote to stderr: " + _first_line(json_proc.stderr))
    try:
        doc = json.loads(json_proc.stdout.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        return "FAIL", "; ".join(problems + ["stdout is not one JSON document: %s" % e])
    problems.extend(document_problems(doc, root, {}, test.golden_index))
    if problems:
        return "FAIL", "; ".join(problems)
    problems.extend(files_problems(test, [_normalize_file(f, root) for f in doc["files"]]))
    problems.extend(
        sequence_problems(parse_reports(text_proc.stderr, root), document_reports(doc, root))
    )
    if test.golden_index:
        problems.extend(golden_index_diff(test, doc["symbols"], root))
    if problems:
        return "FAIL", "; ".join(problems)
    return "PASS", ""


def apply_expectations(verdict, reason, xfail, label=XFAIL_NAME):
    """Map a verdict through the expectation list: a listed failure is expected, a pass is not.

    ERROR is covered too: a listed test is one the compiler cannot handle yet,
    however it fails. `label` is the list in use, since a run can use another
    file with --xfail and an XPASS must name the file to edit.
    """
    if not xfail:
        return verdict, reason
    if verdict == "PASS":
        return "XPASS", "listed in %s but passed" % label
    return "XFAIL", reason


# ---- execution ----------------------------------------------------------------------


@dataclasses.dataclass
class Config:
    root: Path
    fort: str
    std_dir: str
    cc: str = DEFAULT_CC
    target: str = DEFAULT_TARGET
    opt: str = DEFAULT_OPT
    verify_ir: bool = False
    check_json: bool = False
    bless: bool = False
    runner: list = dataclasses.field(default_factory=list)
    timeout: float = DEFAULT_TIMEOUT
    keep: bool = False
    verbose: bool = False
    # the `--use` arguments and the `--cache-dir` of a library build (D9.11), or empty
    uses: list = dataclasses.field(default_factory=list)
    cache_dir: str = ""


def target_os(target):
    """The `$cfg(target_os)` value of a `--target` triple.

    A Mac triple with a three-part version is `macos`; every other string is
    `linux`, the default target.
    """
    return "macos" if MACOS_TARGET_RE.fullmatch(target) else "linux"


def child_env(workdir, target):
    env = dict(os.environ)
    env["TMPDIR"] = workdir
    env["LC_ALL"] = "C"
    if target_os(target) == "macos":
        env.pop("QEMU_LD_PREFIX", None)
    else:
        env.setdefault("QEMU_LD_PREFIX", DEFAULT_QEMU_LD_PREFIX)
    return env


def run_process(argv, cwd, env, timeout, stdin=b""):
    """Run `argv` in its own process group and capture it.

    A timeout kills the whole group, so a child of the program cannot keep
    the output pipes open, and is recorded in the result.
    """
    try:
        child = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except OSError as e:
        return Proc(argv, MAX_EXIT, b"", ("%s: %s" % (argv[0], e)).encode(), started=False)
    try:
        stdout, stderr = child.communicate(stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        stdout, stderr = child.communicate()
        return Proc(argv, -1, stdout, stderr, timed_out=True)
    return Proc(argv, child.returncode, stdout, stderr)


def library_options(config, cached):
    """The options of a library build: each `--use`, then `--cache-dir` when `cached`.

    A build with `--use` reads the used artifacts and ignores `--std-dir` (toolchain.md 1). Only
    a build that writes an object or an executable reads the cache, and `--check` names none.
    """
    argv = []
    for use in config.uses:
        argv.extend(["--use", use])
    if cached and config.uses and config.cache_dir:
        argv.extend(["--cache-dir", config.cache_dir])
    return argv


def library_use(arg):
    """`NAME=PATH` of `--use` with an absolute PATH, since each test runs in its own directory."""
    name, sep, path = arg.partition("=")
    if not sep or not name or not path:
        raise argparse.ArgumentTypeError("expected NAME=PATH, got '%s'" % arg)
    return "%s=%s" % (name, os.path.abspath(path))


def compile_command(config, test, output, compile_only=False, emit_ir=False):
    """Build a fort compile command.

    `-S` stops after the LLVM IR module.
    """
    argv = [config.fort, "--cc", config.cc, "--std-dir", config.std_dir]
    argv.extend(library_options(config, True))
    argv.extend(test.flags)
    if compile_only:
        argv.append("-c")
    if emit_ir:
        argv.append("-S")
    argv.extend(["-o", output, test.entry])
    return argv


def check_command(config, test, as_json, indexed=False):
    """Build a fort front-end check command.

    `--check` does not use `-o`, `-c`, `-S`, or `--cc`.
    `--json` writes one document to stdout. `--index` fills its identifier index.
    A flag of NOT_WITH_CHECK stays out.
    """
    argv = [config.fort, "--check", "--std-dir", config.std_dir]
    argv.extend(library_options(config, False))
    if as_json:
        argv.append("--json")
    if indexed:
        argv.append("--index")
    argv.extend(flag for flag in test.flags if flag not in NOT_WITH_CHECK)
    argv.append(test.entry)
    return argv


def link_command(config, test, prog, obj):
    """`<cc> --target=<triple> -o prog prog.o <link: files>` for a test with helpers.

    The object contains the whole program, including std.rt.
    Thus, the link takes no object beside the helpers.
    `--cc` is clang and names its target on the command line.
    The harness uses the same target triple as the compiler.
    Use `-O1` because the compiler builds the fort side at `-O1`.
    An `-O0` helper can hide an incorrect `zeroext` or `signext` on fort code.
    At `-O1`, the wrong extension reaches the arithmetic and the mirror reports it.
    """
    argv = [config.cc, "--target=" + config.target, "-O1", "-o", prog, obj]
    argv.extend(str(config.root / link) for link in test.links)
    return argv


def verify_command(config, module):
    """Build the opt command that verifies one module."""
    return [config.opt, "-passes=verify", "-disable-output", module]


def memcpy_lines(text):
    """Return each line of the module `text` that calls or declares `llvm.memcpy`.

    The emitter copies each aggregate with `llvm.memmove`, because the two ranges of a copy can
    overlap in part (D6.3, D19.3). A line that starts with `@` defines a global: the bytes of a
    string constant are no call, so such a line does not count. The search text has no `@`,
    because LLVM permits the name in quotes: `@"llvm.memcpy.p0.p0.i64"` is the same intrinsic.
    So each other line that holds the text `llvm.memcpy.` counts, also in a name of the program.
    """
    return [line for line in text.splitlines()
            if "llvm.memcpy." in line and not line.startswith("@")]


def verify_module(config, test, workdir, env, procs):
    """Emit the test's LLVM IR with `-S` and verify it (`--verify-ir`).

    Every emitted module must pass `opt -passes=verify`, and this harness is
    where that is checked. Return (verdict, reason), or (None, "")
    when the module verifies. A module the verifier rejects is the compiler's
    fault, hence a FAIL. A verifier launch failure, timeout, or signal is an ERROR.
    A module that the verifier accepts and that holds `llvm.memcpy` is a FAIL too (D19.3).
    """
    module = os.path.join(workdir, "prog.ll")
    argv = compile_command(config, test, module, emit_ir=True)
    emit = run_process(argv, config.root, env, config.timeout)
    procs.append(emit)
    verdict, reason = judge_compile(emit, True)
    if verdict:
        return verdict, "-S: " + reason
    proc = run_process(verify_command(config, module), workdir, env, config.timeout)
    procs.append(proc)
    if not proc.started:
        return "ERROR", "the IR verifier failed to start: " + _first_line(proc.stderr)
    if proc.timed_out:
        return "ERROR", "the IR verifier timed out"
    if proc.returncode < 0:
        return "ERROR", "the IR verifier was killed by signal %d" % -proc.returncode
    if proc.returncode != 0:
        return "FAIL", "the IR verifier rejected the module: " + _first_line(proc.stderr)
    with open(module, encoding="utf-8", errors="replace") as handle:
        copies = memcpy_lines(handle.read())
    if copies:
        return "FAIL", "the module holds llvm.memcpy %d times (D19.3): %s" % (
            len(copies), copies[0].strip())
    return None, ""


def execute_check_json(config, test):
    """Run one test twice under `--check`, once with `--json`, and compare.

    The two runs are the same mode with one option between them, so what they
    report must be the same. `judge_check_json` defines the comparison.
    """
    if test.problems:
        return Result(test, "ERROR", "invalid directives: " + test.problems[0])
    workdir = tempfile.mkdtemp(prefix="fort-check-json-")
    env = child_env(workdir, config.target)
    procs = []
    try:
        text = run_process(check_command(config, test, False), config.root, env, config.timeout)
        procs.append(text)
        argv = check_command(config, test, True, test.golden_index)
        document = run_process(argv, config.root, env, config.timeout)
        procs.append(document)
        verdict, reason = judge_check_json(test, text, document, config.root)
        return Result(test, verdict, reason, procs, workdir)
    finally:
        if not config.keep:
            shutil.rmtree(workdir, ignore_errors=True)


def execute(config, test):
    """Compile, link and run one test in a fresh temporary directory; return its Result.

    The compiler runs with the corpus root as its working directory and
    `TMPDIR` pointed at the temporary directory; the program runs inside it.
    """
    if config.check_json:
        return execute_check_json(config, test)
    if test.problems:
        return Result(test, "ERROR", "invalid directives: " + test.problems[0])
    test = select_target_os(test, target_os(config.target))
    workdir = tempfile.mkdtemp(prefix="fort-lang-")
    env = child_env(workdir, config.target)
    procs = []
    try:
        prog = os.path.join(workdir, "prog")
        if test.kind == "fail":
            proc = run_process(
                compile_command(config, test, prog), config.root, env, config.timeout
            )
            procs.append(proc)
            # A crash or a timeout is no verdict, so it writes no golden.
            if config.bless and judge_compile(proc, False)[0] != "ERROR":
                stderr = normalize_stderr(proc.stderr, config.std_dir, config.root)
                write_golden(test, stderr, config.root)
            verdict, reason = judge_fail(test, proc, config.root, config.std_dir)
            return Result(test, verdict, reason, procs, workdir)
        link_proc = None
        if test.links:
            obj = os.path.join(workdir, "prog.o")
            argv = compile_command(config, test, obj, compile_only=True)
            compile_proc = run_process(argv, config.root, env, config.timeout)
            procs.append(compile_proc)
            if compile_proc.returncode == 0:
                link_proc = run_process(
                    link_command(config, test, prog, obj), workdir, env, config.timeout
                )
                procs.append(link_proc)
        else:
            argv = compile_command(config, test, prog)
            compile_proc = run_process(argv, config.root, env, config.timeout)
            procs.append(compile_proc)
        linked = link_proc is None or link_proc.returncode == 0
        if config.verify_ir and compile_proc.returncode == 0 and linked:
            verdict, reason = verify_module(config, test, workdir, env, procs)
            if verdict:
                return Result(test, verdict, reason, procs, workdir)
        run_proc = None
        if compile_proc.returncode == 0 and linked:
            argv = config.runner + [prog] + test.args
            env["FORT_TEST_SOURCE_ROOT"] = str(ROOT.parent.parent)
            env["FORT_TEST_STD_DIR"] = config.std_dir
            run_proc = run_process(argv, workdir, env, config.timeout, test.stdin)
            procs.append(run_proc)
        verdict, reason = judge_run(test, compile_proc, link_proc, run_proc)
        return Result(test, verdict, reason, procs, workdir)
    finally:
        if not config.keep:
            shutil.rmtree(workdir, ignore_errors=True)


def describe(result):
    """The verbose report of a result: every command with its status and output."""
    lines = []
    for proc in result.procs:
        status = "timed out" if proc.timed_out else _describe_status(proc.returncode)
        lines.append("  $ %s  [%s]" % (" ".join(proc.argv), status))
        for label, data in (("stdout", proc.stdout), ("stderr", proc.stderr)):
            text = data.decode("utf-8", errors="backslashreplace")
            if text:
                lines.append("  %s:" % label)
                lines.extend("    " + t for t in text.rstrip("\n").split("\n"))
    if result.workdir and os.path.isdir(result.workdir):
        lines.append("  kept: %s" % result.workdir)
    return "\n".join(lines)


# ---- command line ---------------------------------------------------------------------


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "filters", nargs="*", help="run only the tests whose path contains a filter"
    )
    parser.add_argument(
        "--fort",
        default=os.environ.get(
            "FORT", str(ROOT.parent.parent / "build" / platform.system() / "debug" / "fort")
        ),
        help="the compiler (default: $FORT or build/<Host>/debug/fort)",
    )
    parser.add_argument(
        "--std-dir",
        default=os.environ.get("FORT_STD_DIR"),
        help="passed as --std-dir (default: $FORT_STD_DIR or std beside the compiler)",
    )
    parser.add_argument(
        "--cc", default=DEFAULT_CC, help="clang for --cc and link: (default: %(default)s)"
    )
    parser.add_argument(
        "--use",
        action="append",
        default=[],
        type=library_use,
        metavar="NAME=PATH",
        help="passed as --use to each compile and check command (D9.11); repeatable",
    )
    parser.add_argument(
        "--cache-dir",
        default="",
        help="passed as --cache-dir to each compile command with --use (D9.11)",
    )
    parser.add_argument(
        "--target", default=DEFAULT_TARGET, help="--target= of the link step (default: %(default)s)"
    )
    parser.add_argument(
        "--verify-ir",
        action="store_true",
        help="also emit each compiling test's IR with -S and verify it with opt",
    )
    parser.add_argument(
        "--check-json",
        action="store_true",
        help="instead of running the tests, hold the check document against the text form",
    )
    parser.add_argument(
        "--bless",
        action="store_true",
        help="write the golden stderr of each selected fail test from the compiler's output",
    )
    parser.add_argument("--opt", default=DEFAULT_OPT, help="LLVM opt (default: %(default)s)")
    parser.add_argument(
        "--runner", default="", help="command that runs the programs, e.g. qemu-x86_64"
    )
    parser.add_argument("-j", type=int, default=os.cpu_count() or 1, help="tests run in parallel")
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="seconds per step (default: %(default)s)",
    )
    parser.add_argument(
        "--xfail", default=None, help="expected-failure list (default: %s)" % XFAIL_NAME
    )
    parser.add_argument("--no-xfail", action="store_true", help="ignore the expected-failure list")
    parser.add_argument(
        "--exclude-exact",
        action="append",
        default=[],
        metavar="PATH",
        help="exclude one complete corpus path (repeatable)",
    )
    parser.add_argument(
        "--shard",
        type=parse_shard,
        metavar="K/N",
        help="run only part K of N parts of the selected tests (see shard())",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="show the commands and outputs of failures"
    )
    parser.add_argument("--keep", action="store_true", help="keep the temporary directories")
    parser.add_argument("--list", action="store_true", help="list the selected tests and exit")
    parser.add_argument("--lint", action="store_true", help="validate the directives and exit")
    parser.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def expectation_file(given, default):
    """The default list may be absent (no expectations); an explicit one must exist."""
    if given is None:
        return str(default) if default.is_file() else None
    if not os.path.exists(given):
        sys.exit("run_tests.py: error: no such file: %s" % given)
    return given


def load_corpus(root, args):
    """Discover and parse the corpus; return its tests, problems, and expected failures."""
    tests, problems = discover(root)
    for test in tests:
        load_test(root, test)
        problems.extend(test.problems)
        if test.golden and test.kind == "run":
            problems.append("%s: golden beside a %s test" % (test.golden_path, test.kind))
    xfail = []
    if not args.no_xfail:
        path = expectation_file(args.xfail, root / XFAIL_NAME)
        xfail = load_expectations(path)
        problems.extend(expectation_problems(args.xfail or XFAIL_NAME, xfail, tests))
    return tests, problems, xfail


def main(argv=None):
    args = parse_args(argv)
    if args.cache_dir and not args.use:
        sys.exit("run_tests.py: error: --cache-dir requires --use")
    root = Path(args.root).resolve()
    tests, problems, xfail = load_corpus(root, args)
    # The name an XPASS tells the reader to edit: the list actually in use.
    xfail_label = os.path.basename(args.xfail) if args.xfail else XFAIL_NAME
    selected = select(tests, args.filters)
    for path in args.exclude_exact:
        if not any(test.path == path for test in selected):
            problems.append("--exclude-exact: '%s' matches no selected test" % path)
    selected = exclude_exact(selected, args.exclude_exact)
    if args.bless and args.check_json:
        problems.append("--bless: the goldens belong to the test run, not to --check-json")
    if args.check_json:
        # The document is compared on the tests that have something to compare:
        # each fail test, which has diagnostics, and each test with a golden index.
        selected = [t for t in selected if t.kind == "fail" or t.golden_index]
    if args.shard:
        selected = shard(selected, *args.shard)
    if args.list:
        for test in selected:
            print(test.path)
        print("%d tests" % len(selected))
        return 0
    if problems:
        for p in problems:
            print("lint: " + p)
        print("run_tests.py: %d problems in %d tests" % (len(problems), len(tests)))
        return 1
    if args.lint:
        print("run_tests.py: %d tests, no problems" % len(tests))
        return 0
    if not selected:
        if args.check_json:
            print("run_tests.py: error: no document test matches %s" % " ".join(args.filters))
        else:
            print("run_tests.py: error: no test matches %s" % " ".join(args.filters))
        return 1
    if not (os.path.isfile(args.fort) and os.access(args.fort, os.X_OK)):
        sys.exit("run_tests.py: error: compiler not found: %s" % args.fort)
    fort = os.path.abspath(args.fort)
    std_dir = args.std_dir or os.path.join(os.path.dirname(fort), "std")
    config = Config(
        root=root,
        fort=fort,
        std_dir=os.path.abspath(std_dir),
        cc=args.cc,
        target=args.target,
        opt=args.opt,
        verify_ir=args.verify_ir,
        check_json=args.check_json,
        bless=args.bless,
        runner=args.runner.split(),
        timeout=args.timeout,
        keep=args.keep,
        verbose=args.verbose,
        uses=args.use,
        cache_dir=os.path.abspath(args.cache_dir) if args.cache_dir else "",
    )
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    counts = dict.fromkeys(VERDICTS, 0)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.j)) as pool:
        futures = [
            pool.submit(execute, config, test) for test in selected
        ]
        for test, future in zip(selected, futures):
            result = future.result()
            if not args.check_json:
                # The cross-check is about the two forms of one run, not about
                # whether the compiler can pass the test yet. So xfail.txt does
                # not apply to it.
                result.verdict, result.reason = apply_expectations(
                    result.verdict, result.reason, listed(test, xfail), xfail_label
                )
            counts[result.verdict] += 1
            print(result.line())
            if (config.verbose and result.verdict != "PASS") or (config.keep and result.workdir):
                print(describe(result))
            sys.stdout.flush()
    print(
        "run_tests.py: %d tests: %d passed, %d failed, %d xfail, %d xpass, %d errors"
        % (
            len(selected),
            counts["PASS"],
            counts["FAIL"],
            counts["XFAIL"],
            counts["XPASS"],
            counts["ERROR"],
        )
    )
    return 1 if counts["FAIL"] or counts["XPASS"] or counts["ERROR"] else 0


if __name__ == "__main__":
    sys.exit(main())
