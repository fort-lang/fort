#!/usr/bin/env python3
"""Compare ownership test obligations with the recorded inventory.

Run python3 test/ownership_inventory_test.py --list to print the current inventory.
Review the additions and deletions before you update test/ownership_inventory.txt.
The inventory records test inputs and expectations. The suites check the actual results.

Record complete dedicated suites, selected Python scripts and shared fort support modules.
Keep whole files for driver tests, heap measurements and selected library tests.
Follow the driver through support imports. These suites generate their own inputs.
Select mixed fort groups by symbols, ownership calls, enum members and embedded programs.
Include the runner and the callback when a group passes a test to a local function.
Follow local helpers and tables. Use the shared interpreter prelude as an input only.
Record both sides of FIR passes and the complete files of selected language tests.
An import records a dependency. It does not select all the cases in the importing suite.
Select run and programs entries by ownership code, subject, citation, storage check or oracle.
Select failures by subject, annotation or golden diagnostic. Record linked C inputs.
Run python3 test/ownership_inventory_probes.py to check the selection on changed inputs.
"""

import argparse
import ast
import difflib
import hashlib
from itertools import zip_longest
import json
from pathlib import Path
import re
import shlex
import sys

import fir_run_test as fir
import leak_sites_test as leak
import overwrite_oracle_test as overwrite
from fir import run_tests as fir_tests
from lang import run_tests as language


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "test/ownership_inventory.txt"


def stage_selection(records):
    """Use the harness filters on the indexed module and language tests."""
    indexed = {"fort": set(), "lang": set(overwrite.FIXED).union(overwrite.FORMER_SITES)}
    scripts = {"test/fir/run_tests.py"}
    for record in records:
        kind, path, *_ = record.split(maxsplit=2)
        if kind == "script":
            scripts.add(path)
        elif path.startswith("test/fort/"):
            indexed["fort"].add(path.removeprefix("test/fort/"))
        elif kind in ("language", "runtime", "event", "pinned"):
            indexed["lang"].add(path)
    suites = {}
    for name, paths in indexed.items():
        root = ROOT / "test" / name
        tests, _ = language.discover(root)
        suites[root] = [test for test in tests if test.path in paths]

    def selected(command):
        words = shlex.split(command)
        if scripts.intersection(words):
            return True
        if "test/lang/run_tests.py" not in words:
            return False
        args = language.parse_args(words[words.index("test/lang/run_tests.py") + 1 :])
        tests = suites.get((ROOT / args.root).resolve(), [])
        matches = language.select(tests, args.filters)
        return bool(language.exclude_exact(matches, args.exclude_exact))

    return selected


def mutations(records):
    runs_test = stage_selection(records)
    for path in sorted((ROOT / "tools/mutations").glob("*.json")):
        table = json.loads(path.read_text())
        selected = False
        for root in ("src", "test"):
            if any(s.startswith(root + "/fort/owner/") for s in table.get("sources", [])):
                selected = True
                for row in table["mutations"]:
                    yield f"{root} {path.name} {row['decision']}"
        # A stage can run an owner test even when the table changes no owner source.
        for stage in table.get("stages", []):
            if selected or runs_test(stage["command"]):
                yield f"stage {path.name} {stage['command']}"


# Follow imports through compiler and test support modules. A suite can use the prover through
# llvm_env and pass_env without a direct import of fort.owner.prover.
IMPORT = re.compile(r"^import ([\w.]+)(?: as \w+)?;", re.M)
REFERENCE = re.compile(
    r"--(?:leak-report|span-del-report|whole-store-report|emit-summaries|fir-events)"
    r"|overwriting owned value|use after move or del|leak: cannot prove|\bsummary\."
)


def digest(text):
    """Detect a change within a named test even when its verdict does not change."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# Use the same subjects for suites, groups and language programs. Match whole words
# so that e.g. "grown" cannot select a test of "own".
SUBJECT = re.compile(
    r"(?:^|[/_])(?:owners?|ownership|owning|owned|loan|slot_reuse"
    r"|move|del|drain|overwrite|regrow|release_only|invalid_release|shutdown|summar(?:y|ies)"
    r"|owns|moved|emptied|emptiable|emptiability|empty_of|empty_kind"
    r"|leaks?|live_view|live_bytes|an_own)(?:[/_.]|$)"
)
BORROW = re.compile(r"(?:^|_)borrow(?:s|ed|ing)?(?:[_.]|$)")
QUALIFIER = re.compile(r"(?:^|_)own(?:[_.]|$)")
OWNER_ENUM = re.compile(
    r"\bfir\.check_kind\.chk_overwrite\b"
    r"|\bruntime_sig\.rt_entry\.rt_(?:alloc|regrow|regrow_move|release)\b"
)
# Match operations in test programs. A move or del in the test harness itself is often
# just the cleanup of the test environment.
OPERATION = re.compile(
    r"\b(?:own|regrow)\b|\b(?:move|del)\(|\bmove _|check\(overwrite:|release-only"
    r"|summaries/ownership|fort-summaries|\b(?:alloc<|calloc\(|free\()"
    r"|\b(?:rt|sys)\.(?:args(?:_\w+)?|shutdown)\b"
)
LITERAL = re.compile(r'"(?:[^"\\\n]|\\.)*"')
CONSTANT = re.compile(r"^\w+(?:\.\w+)?(?:\[\w+\])? ([A-Z]\w*)\s*=\s*.*?;$", re.M | re.S)


def code_only(body):
    return re.sub(r"//.*", "", LITERAL.sub("", body))


def ownership_api(body):
    # Match qualified names such as fir.rvalue_owns and fir.operand_moves.
    # Bare move and del often just release the environment of an unrelated test.
    code = code_only(body)
    if OWNER_ENUM.search(code):
        return True
    for member in re.findall(r"\.(\w+)\(", code):
        if member == "operand_moves" or QUALIFIER.search(member) or SUBJECT.search(member):
            return True
    return False


def group_calls(name, text, dedicated, runtime_groups):
    # Removing a call from main or from an intermediate group can leave the helper
    # and the expected output intact. Count repeated calls within each caller.
    functions = dict(re.findall(r"^fn (\w+)\((.*?^\})", text, re.M | re.S))
    constants = {match[1]: match[0] for match in CONSTANT.finditer(text)}
    selected = set(runtime_groups)
    for fn, body in functions.items():
        if (
            dedicated
            or SUBJECT.search(fn)
            or QUALIFIER.search(fn.replace("its_own", "").replace("their_own", ""))
            or REFERENCE.search(body)
            or ownership_api(body)
        ):
            selected.add(fn)
        elif BORROW.search(fn) and OPERATION.search(body):
            # Arithmetic can also borrow. Require evidence of a storage operation.
            selected.add(fn)
        elif any(OPERATION.search(value) for value in LITERAL.findall(body)):
            selected.add(fn)
        elif any(
            OPERATION.search(constants[key])
            for key in references(body, constants)
            if not (runtime_groups and key == "PRELUDE")
        ):
            # A shared interpreter prelude does not select an arithmetic group.
            # Record it below when a selected group uses it.
            selected.add(fn)

    if not dedicated and selected:
        # Select direct callers of helpers that return a value. Do this before following
        # shared setup and cleanup functions. Keep main as the list of activations.
        helpers = {
            fn: body
            for fn, body in functions.items()
            if fn in selected
            and not re.search(r"\)\s*(?:void|noreturn)\s*$", body.partition("{")[0])
        }
        for caller, body in functions.items():
            if caller != "main" and caller not in selected and references(body, helpers):
                selected.add(caller)

    activated = set()
    runners = set()
    for caller, body in functions.items():
        calls = {}
        for target, args in re.findall(r"^ +([\w.]+)\((.*?)\);$", body, re.M | re.S):
            # An argument can name a case. Keep the runner as well as the case:
            # the runner can build a module before it invokes the callback.
            callbacks = re.findall(r"(?:^|,)\s*(\w+)\s*(?=,|$)", code_only(args))
            for callback in callbacks:
                if callback in selected:
                    yield f"callback {name} {caller} {target} {callback} {digest(args)}"
                    if target in functions:
                        runners.add(target)
            if target.endswith(".run") and args in functions:
                target = args
            if target in selected:
                calls.setdefault(target, []).append(joined(args))
        for target, arguments in calls.items():
            activated.add(target)
            check = digest(functions[target] + repr(arguments))
            yield f"activate {name} {caller} {target} calls {len(arguments)} {check}"

    if not dedicated:
        # A group can pass its test programs and expected results through local helpers.
        # Record the definitions it uses. Keep unrelated groups out of the inventory.
        definitions = {**functions, **constants}
        pending = selected.intersection(functions) | runners
        seen = set()
        while pending:
            key = pending.pop()
            seen.add(key)
            value = definitions[key]
            if key not in activated:
                yield f"group-input {name} {key} {digest(value)}"
            pending.update(references(value, definitions) - seen)


def references(body, definitions):
    # A quoted program can use the same names as the test module.
    code = code_only(body)
    return definitions.keys() & set(re.findall(r"(?<![.\w])(?:[A-Z]\w*|\w+(?=\())", code))


def module_directives(path, owner):
    root = ROOT / "test/fort"
    rel = path.relative_to(root).as_posix()
    test = language.load_test(root, language.Test(rel, rel, "run"))
    outcome = "panic" if test.abort else "run"
    if owner:
        yield f"owner {path.relative_to(ROOT)} {outcome}"
    if test.abort:
        yield f"panic {path.name} stderr {test.stderr} stdout {test.stdout!r}"
        return
    # The cell, judgement and typed failure records already preserve those lines.
    if not owner or path.name in ("cells_test.ft", "judgement_test.ft"):
        return
    for line in test.stdout.decode().splitlines():
        if line.startswith(("typed: failure:", "typed:    ")):
            continue
        if path.name == "count_test.ft" and line.startswith("-- "):
            break  # The rest of the output is example source.
        if line:
            yield f"oracle {path.name} {line}"


def module_tests():
    support = ROOT / "test/fort/support"
    modules = {p.stem: IMPORT.findall(p.read_text()) for p in support.glob("*.ft")}
    support_names = set(modules)
    inputs = set()
    # Follow driver calls through support modules in either test tree.
    drivers = {"fort.driver"}
    while True:
        more = {key for key, imports in modules.items() if drivers.intersection(imports)}
        if more <= drivers:
            break
        drivers.update(more)
    source = ROOT / "src"
    for path in source.rglob("*.ft"):
        module = ".".join(path.relative_to(source).with_suffix("").parts)
        modules[module] = IMPORT.findall(path.read_text())
    dependencies = {
        "generator",
        "disposition",
        "judgement",
        "fort.fir.interpreter",
        "fort.fir.release",
        "fort.fir.shadow",
    }
    while True:
        more = {
            name
            for name, imports in modules.items()
            if any(i.startswith("fort.owner.") or i in dependencies for i in imports)
        }
        if more <= dependencies:
            break
        dependencies.update(more)

    for directory in ("fort", "library", "lsp"):
        for path in (ROOT / "test" / directory).rglob("*.ft"):
            relative = path.relative_to(ROOT)
            name = relative.as_posix()
            text = path.read_text()
            owner = name.startswith("test/fort/owner/")
            imports = IMPORT.findall(text)
            direct = any(module.startswith("fort.owner.") for module in imports)
            runtime = path.stem.startswith(("heap_", "interpreter_", "shadow_")) or (
                name.startswith("test/fort/fir/runtime_")
            )
            rule = directory == "fort" and (
                SUBJECT.search(path.stem)
                or QUALIFIER.search(path.stem)
                or path.stem.startswith(("check_drop_", "check_range_"))
                or (name.startswith("test/fort/fir") and "release_" in path.stem)
                or (
                    "//! abort" in text
                    and (
                        direct
                        or ownership_api(text)
                        or any(OPERATION.search(v) for v in LITERAL.findall(text))
                    )
                )
            )
            runtime_groups = set()
            if owner:
                # Include groups that take a test environment or a tally.
                main = text.partition("\nfn main(")[2].partition("\n}")[0]
                for case, args in re.findall(r"^    ([\w.]+)\(([\w&, ]*)\);$", main, re.M):
                    suffix = f"({args})" if args else ""
                    yield f"case {path.name} {case}{suffix}"
            elif path.parent == support and path.stem in dependencies:
                inputs.add(path.stem)
            elif runtime:
                yield f"runtime {name}"
                for row in runtime_cases(path.name, text):
                    runtime_groups.add(row.split(maxsplit=3)[2])
                    yield row
            elif rule or path.stem == "fir_lower_defer_test":
                yield f"rule {name}"
            if not owner and not runtime and path.parent != support and REFERENCE.search(text):
                yield f"diagnostics {name}"
            dedicated = owner or rule or (runtime and not path.stem.startswith("interpreter_"))
            if dedicated:
                yield f"suite {name} {digest(text)}"
                if directory == "fort":
                    yield from module_directives(path, owner)
            driver = bool(drivers.intersection(imports))
            measure = "heap" in imports
            test_suite = path.stem.endswith("_test") and (directory == "fort" or driver or measure)
            if test_suite or (direct and path.parent != support):
                groups = list(group_calls(name, text, dedicated, runtime_groups))
                yield from groups
                if groups or dedicated or driver or measure:
                    inputs.update(support_names.intersection(imports))
                    if not dedicated and (driver or measure or "library" in relative.parts):
                        yield f"driver-source {name} {digest(text)}"
            for module in imports:
                if module.startswith("fort.owner.") or module in dependencies:
                    yield f"import {name} {module}"

    # Follow the support imports of each selected suite, including a support
    # module that supplies types or data and imports no owner code of its own.
    while True:
        more = {item for key in inputs for item in modules[key] if item in support_names}
        if more <= inputs:
            break
        inputs.update(more)
    for key in inputs:
        path = support / f"{key}.ft"
        name = path.relative_to(ROOT)
        yield f"support {name}"
        yield f"support-source {name} {digest(path.read_text())}"


def joined(text):
    return " ".join(line.strip() for line in text.strip().splitlines())


def runtime_cases(name, text):
    # In both mixed interpreter suites, connect calls to embedded source or FIR.
    mixed = name in ("interpreter_test.ft", "interpreter_source_test.ft")
    owned = set()
    if mixed:
        functions = re.findall(r'^    "fn ([\w.]+)\((.*?)^    "}",', text, re.M | re.S)
        owned = {fn for fn, code in functions if OPERATION.search(code)}
    for group, body in re.findall(r"^fn (\w+)\(.*?\{\n(.*?)^\}", text, re.M | re.S):
        if name.startswith("heap_"):
            for check in re.findall(r"^ +assert\((.*?)\);$", body, re.M | re.S):
                yield f"heap {name} {group} {joined(check)}"
            continue
        # Resolve local argument and result tables within their function. An expected
        # return or fault alone also checks that no event appears in the output.
        arrays = {
            key: joined(value)
            for key, value in re.findall(
                r"^ +(?:string|u64)\[\d+\] (\w+) = \{(.*?)\};$", body, re.M | re.S
            )
        }
        calls = (
            r"^ +((?:run_env\.expect(?:_line)?|expect_text|gives(?:_plain)?"
            r"|aborts|reports(?:_for)?|refuses|boundary)\(.*?\));$"
        )
        for call in re.findall(calls, body, re.M | re.S):
            program = "run_env.run_program(" in call
            if mixed and group != "heap" and not program:
                function = re.search(r'"([\w.]+)"', call)
                if not function or function[1] not in owned:
                    continue
            if '"' not in call and not program and not call.startswith("boundary("):
                continue
            values = [
                f"{key}={arrays[key]}" for key in re.findall(r"(\w+)\[\.\.", call) if key in arrays
            ]
            yield " ".join([f"runtime-case {name} {group}", joined(call), *values])
        if group == "neighbours":
            # The test constructs the expected event and byte inside three loops.
            parts = [
                line.strip()
                for line in body.splitlines()
                if line.strip().startswith(("for (", "if (", "strbuf."))
            ]
            for index, part in enumerate(parts):
                yield f"runtime-loop {name} {group} {index:02} {part}"


def strings(text, table):
    """Read the string literals from one table of expected results."""
    body = text.partition(f" {table} = {{")[2].partition("};")[0]
    return re.findall(r'"([^"\n]*)"', body)


def prover_cases(name, text):
    # A table of verdicts follows the order of a name table or of the functions in FIR.
    # Keep empty results. They require the prover to issue no report.
    tables = dict(re.findall(r"^string\[\d+\] (\w+) = \{(.*?)\};$", text, re.M | re.S))
    for table, body in tables.items():
        if table != "VERDICTS" and not table.endswith(("_VERDICTS", "_USES")):
            continue
        group = table.rpartition("_")[0] or "CASES"
        if group + "_NAMES" in tables:
            functions = strings(text, group + "_NAMES")
        else:
            functions = re.findall(r'^    "fn ([\w.]+)\(', tables.get(group, ""), re.M)
        verdicts = re.findall(r'"([^"\n]*)"', body)
        for function, verdict in zip_longest(functions, verdicts):
            yield f"prover {name} {table} {function} {verdict!r}"
    if "FORM_NAMES" in tables:
        inner = text.partition(" FORM_INNER = {")[2].partition("};")[0]
        for function, count in zip_longest(strings(text, "FORM_NAMES"), re.findall(r"\d+", inner)):
            yield f"inner {name} {function} {count}"


def hand_cases(text):
    # The last gate names run only in FORCED. The other gate names also run as hand cases.
    count = re.search(r"^u64 GATE_ITEMS = (\d+);", text, re.M)
    gate = strings(text, "GATE_NAMES")[: int(count[1]) if count else 0]
    body = text.partition(" FIR_CASES = {")[2].partition("\n};")[0]
    functions = re.findall(r'^    "fn ([\w.]+)\(', body, re.M)
    for group, names in (("ITEM", strings(text, "ITEM_NAMES")), ("GATE", gate), ("FIR", functions)):
        for index, name in enumerate(names):
            yield f"hand {group} {index:02} {name}"
    # Seeded batches reuse item numbers. Keep the order of the failures in the output.
    pattern = (
        r"^//\| (.+?: item \d+) fails the gate: (.+)\n"
        r"//\| \1: (error events .+)$"
    )
    for index, (key, event, verdict) in enumerate(re.findall(pattern, text, re.M)):
        yield f"gate-failure {index:03} {key} {event} | {verdict}"


def report_cases(name, text):
    # Each suite compares a stream of diagnostics. One function can give several notes.
    for table in re.findall(r"^string\[\d+\] (\w+) = \{", text, re.M):
        if table.endswith("_NAMES") and name.startswith("report_"):
            kind = "report-function"
        elif name in ("prover_aggregate_test.ft", "prover_whole_test.ft"):
            if not table.endswith("REPORTED"):
                continue
            kind = "report-line"
        elif table.endswith(("REPORTS", "_LINES", "_LIMIT_UNDER", "_LIMIT_OVER")):
            kind = "report-line"
        else:
            continue
        for index, value in enumerate(strings(text, table)):
            yield f"{kind} {name} {table} {index:02} {value}"


def oracle_cases(name, text):
    if name == "release_test.ft":
        for function in strings(text, "PROVED"):
            yield f"release {function} proved"
        lines = strings(text, "UNPROVED_LINES")
        functions = strings(text, "UNPROVED")
        for function, error, note in zip_longest(functions, lines[::2], lines[1::2]):
            yield f"release {function} unproved {error} {note}"
    elif name == "judgement_test.ft":
        body = text.partition(" HAND = {")[2].partition("\n};")[0]
        # join() ends a case at a line that contains just a closing brace.
        # A helper before that case can close on the same line as its last statement.
        for index, case in enumerate(body.split('\n    "}",')[:-1]):
            functions = re.findall(r'^    "fn (\w+)\(', case, re.M)
            yield f"judgement-function {index:02} {' '.join(functions)}"
        for index, line in enumerate(re.findall(r"^//\| (.*)$", text, re.M)):
            yield f"judgement {index:03} {line}"
    elif name == "oracle_test.ft":
        yield from hand_cases(text)
        for row in re.findall(r"^    forced\{([^}]+)\},", text, re.M):
            yield f"forced {row}"
    elif name == "forms_test.ft":
        for row in re.findall(r"^    known\{(.*?)\},", text, re.M | re.S):
            yield "known-form " + joined(row)
    elif name.startswith("part_"):
        pattern = r"^//\| typed: failure: (.+)\n//\| typed: +(.+)$"
        for key, verdict in re.findall(pattern, text, re.M):
            yield f"typed-failure {name} {key} | {verdict}"
    elif name == "cells_test.ft":
        count = None
        for line in text.splitlines():
            if line in ("//| no operation", "//| one operation"):
                count = int(line == "//| one operation")
            elif line.startswith("//| ") and ": functions " in line:
                yield f"cell {count} {line[4:]}"
    elif name == "whole_oracle_test.ft":
        # Each FIR function has one verdict sequence. A source function can have several
        # callers that reach different stores. Keep the caller with each verdict sequence.
        functions = re.findall(r'^    "fn (main\.\w+)\(', text, re.M)
        verdicts = strings(text, "TEXT_VERDICTS")
        for function, verdict in zip_longest(functions, verdicts):
            yield f"whole text {function} {verdict}"
        cases = strings(text, "SOURCE_CASES")
        for function, caller, verdict in zip_longest(cases[::3], cases[1::3], cases[2::3]):
            yield f"whole source {function} {caller} {verdict}"
    elif name in ("prover_regrow_test.ft", "prover_vacate_test.ft"):
        # holds_from checks one function and runs another. Each call names a result table.
        for line in text.splitlines():
            if re.match(r'^    holds(?:_from)?\(e, m, t, "', line):
                functions = re.findall(r'"(main\.\w+)"', line)
                table = line.split(", ")[-1].partition("[")[0]
                yield f"probe {name} {' '.join(functions)} {' | '.join(strings(text, table))}"
    elif name.startswith("prover_") or "_VERDICTS = {" in text:
        yield from prover_cases(name, text)
    if name in (
        "report_test.ft",
        "report_use_test.ft",
        "prover_aggregate_test.ft",
        "prover_whole_test.ft",
    ):
        yield from report_cases(name, text)


def generated():
    # The generator uses named hand cases as seeds. Keep their order within each family.
    owner = ROOT / "test/fort/owner"
    oracle_path = owner / "oracle_test.ft"
    oracle = oracle_path.read_text() if oracle_path.exists() else ""
    for group in ("HAND", "EXIT", "DEL", "USE", "AGG"):
        names = oracle.partition(f" {group}_NAMES = {{")[2].partition("};")[0]
        for index, name in enumerate(re.findall(r'"(\w+)"', names)):
            yield f"seed {group} {index:02} {name}"
    for path in owner.rglob("*.ft"):
        text = path.read_text()
        yield from oracle_cases(path.name, text)


# A type name alone need not identify a test of transfer or release. Check the
# diagnostic headers too. An annotation can be as short as "own".
OWNER_ERROR = re.compile(
    r"cannot prove|release-only|use after move or del|overwriting owned value"
    r"|owning (?:operand|temporary|value)|requires 'move'|'(?:del|regrow|move|own)'"
    r"|an own (?:marks|appears|never|precedes)"
    r"|inside new an own follows a '\*'"
    r"|'std\.rt\.args_init' belongs to the"
    r"|'std\.(?:rt\.(?:free|release)|heap\.(?:drop|is_start))' is a boundary"
    r"|(?:hides|adds) the (?:function )?pointer .*\bown\b"
)


def ownership_program(path):
    # A test can observe a moved value without naming the rule. A declaration
    # at module scope can also replace a builtin with a local function.
    source = code_only(path.read_text())
    shadows = set(re.findall(r"^fn (\w+)\(", source, re.M))
    if re.search(r"\bown\b|\b(?:rt|sys)\.args\b|\brt\.alloc\s*\(", source):
        return True
    if re.search(r"\bfn\s+main\s*\(\s*string\s*@\s*\w+\s*\)", source):
        return True
    calls = set(re.findall(r"(?<![.\w])(\w+)\s*\(", source))
    return bool((calls - shadows) & {"move", "del", "regrow", "new"})


def language_cases(lang, runtime):
    tests, _ = language.discover(lang)
    linked = set()
    for test in tests:
        files = list((lang / test.path).rglob("*.ft")) if test.multi else [lang / test.entry]
        owner = SUBJECT.search(test.path) or BORROW.search(test.path)
        if test.expected_kind == "fail":
            owner = owner or QUALIFIER.search(test.path)
        if "_shadowed_by_" in test.path:
            owner = False
        if test.expected_kind == "run":
            owner = (
                owner
                or any(path.relative_to(lang).as_posix() in runtime for path in files)
                or any(ownership_program(path) for path in files)
                or test.path in overwrite.FIXED
                or test.path in fir.EVENT_TABLE
                or test.path in fir.PINNED_DIFFERENCES
                or test.path == "run/modules/drop"
            )
            if not owner:
                continue
        # The diagnostic can be in a sibling module. Use the same line numbers and flag
        # parsing as the language harness.
        language.load_test(lang, test)
        reports = []
        expected = None
        if test.kind == "fail":
            golden = lang / test.golden_path
            if golden.is_file():
                expected = golden.read_bytes()
                reports = language.parse_reports(expected, lang)
        errors = [message for _, _, message in test.errors] + test.error_any
        errors.extend(report.message for report in reports)
        if not owner and not any(OWNER_ERROR.search(message) for message in errors):
            continue
        yield f"language {test.path} //! {test.kind}"
        for path in files:
            yield f"program {path.relative_to(lang)} {digest(path.read_text(errors='replace'))}"
        linked.update(test.links)
        if test.args or test.stdin or test.links:
            yield f"inputs {test.path} args {test.args} stdin {test.stdin!r} links {test.links}"
        if test.kind == "run":
            end = "abort" if test.abort else test.signal_name or f"exit {test.exit}"
            yield f"run {test.path} {end} stdout {test.stdout!r}"
            if test.stderr:
                yield f"stderr {test.path} {test.stderr}"
            for target, variant in sorted(test.variants.items()):
                yield f"variant {test.path} {target} {variant}"
        # The harness compares the rendering too, including the source line and caret.
        if expected is not None:
            yield f"golden-file {test.golden_path} {hashlib.sha256(expected).hexdigest()[:16]}"
        for index, report in enumerate(reports):
            yield f"golden {test.path} {index:02} {report.text()}"
        if test.flags:
            yield f"flags {test.path} {test.flags}"
        for file, line, message in test.errors:
            yield f"error {file}:{line} {message}"
        for message in test.error_any:
            yield f"error-any {test.path} {message}"
    for link in linked:
        if (lang / link).is_file():
            yield f"linked-source {link} {digest((lang / link).read_text())}"


def corpus_checks():
    lang = ROOT / "test/lang"
    runtime = set()
    for path in (*lang.glob("run/**/*.ft"), *lang.glob("programs/**/*.ft")):
        text = path.read_text()
        if (
            "D10.9" in text
            or "dead" in path.name
            or "invalid_release" in path.name
            or REFERENCE.search(text)
            or re.search(r"\bD17\.(?:9|10|11|20|21)\b", text)
            or re.search(r"\b(?:shutdown|live_bytes)\(|\bargs_store\b", text)
        ):
            directives = [
                line[4:] for line in text.splitlines() if line.startswith(("//! ", "//| "))
            ]
            rel = path.relative_to(lang).as_posix()
            runtime.add(rel)
            yield f"runtime {rel} {' | '.join(directives)}"
    yield from language_cases(lang, runtime)
    for mode in overwrite.MODES:
        label = " ".join(mode) or "checked"
        for path in overwrite.FIXED:
            yield f"overwrite {label} accept {path}"
        for path, sites in overwrite.FORMER_SITES.items():
            leaks = overwrite.LEAK_SITES.get(path, [])
            yield f"overwrite {label} reject {path} {sites} {leaks}"
    yield from fir_cases()
    yield from interpreter_events()
    yield from other_checks()


def overwrite_checks(lines):
    function = ""
    for line in lines:
        if line.startswith("fn "):
            function = line.split("(")[0][3:]
        if line.strip().startswith("check(overwrite:"):
            yield f"{function} {line.strip()}"


def fir_cases():
    # Look at both the input and the expected FIR for each pass.
    for test in fir_tests.discover(ROOT / "test/fir", []):
        family, _, rel = test.rel.partition("/")
        output = (test.expect or "").splitlines()
        events = [line for line in output if line.startswith("event ")]
        source = "\n".join(test.lines)
        if not events and not OPERATION.search(source):
            continue
        passes = [
            line[4:] for line in test.lines[: test.header_end] if line.startswith("//! pass:")
        ]
        if family == "verify":
            verdict = "accept"
            if test.panic is not None:
                verdict = "panic " + test.panic
            elif test.errors:
                verdict = f"errors {test.errors}"
            yield f"verify {rel} {passes} {verdict} {digest(source)}"
            continue

        yield f"fir-source {test.rel} {digest(source)}"
        if family == "run":
            inputs = [
                line.removeprefix("pass: run ") for line in passes if line.startswith("pass: run ")
            ]
            ends = [line for line in output if not line.startswith("event ")]
            yield f"fir-run {rel} {inputs} expect {ends} events {len(events)}"
            for index, line in enumerate(output):
                if line.startswith("event "):
                    yield f"fir-event {rel} {index} {line}"
            continue
        if family != "build_mode":
            yield f"fir-pass {test.rel} {passes} expect {digest(test.expect or '')}"
            continue
        inputs = list(overwrite_checks(test.lines[test.header_end :]))
        expected = list(overwrite_checks((test.expect or "").splitlines()))
        yield f"build-mode {rel} {passes} input {len(inputs)} expect {len(expected)}"
        for side, checks in (("input", inputs), ("expect", expected)):
            for index, check in enumerate(checks):
                yield f"overwrite-check {rel} {side} {index} {check}"


def interpreter_events():
    for path, (_, events) in fir.EVENT_TABLE.items():
        for index, event in enumerate(events):
            yield f"event {path} {index} {event}"
    for path, (_, interpreter, native) in fir.PINNED_DIFFERENCES.items():
        yield f"pinned {path} interpreter {interpreter}"
        yield f"pinned {path} native {native}"


SCRIPT = re.compile(
    r"owner/typed|typed_pins|fir_run_test|leak_sites_test|overwrite_oracle"
    r"|--leak-report|--fir-events|overwriting owned value|summaries/ownership"
    r"|run_tests\.discover\(LANG\)|ownership_proof|regrow|fort-summaries"
    r"""|["']summaries["']\s*/\s*["']ownership["']""",
    re.I,
)


def script_checks(path):
    # In mixed scripts keep the individual references and the test methods that use
    # them. Removing one proof directory must change the record even if another stays.
    text = path.read_text()
    if not SCRIPT.search(text):
        return
    name = path.relative_to(ROOT)
    yield f"script {name}"
    # A control can be a class field, an inline assertion or a call from main.
    # The complete file protects controls that the readable rows cannot express.
    yield f"script-source {name} {digest(text)}"
    lines = text.splitlines()
    tree = ast.parse(text)
    checks = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for line in lines[node.lineno - 1 : node.end_lineno]:
                if SCRIPT.search(line):
                    yield f"script-reference {name} {line.strip()}"
        if isinstance(node, ast.FunctionDef) and node.name.startswith(("test_", "check_")):
            body = "\n".join(lines[node.lineno - 1 : node.end_lineno])
            if SCRIPT.search(body) or SUBJECT.search(node.name):
                checks.add(node.name)
                yield f"script-case {name} {node.name} {digest(body)}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            target = node.func
            if isinstance(target, (ast.Name, ast.Attribute)):
                called = target.id if isinstance(target, ast.Name) else target.attr
                if called in checks:
                    yield f"script-call {name} {called}"


def other_checks():
    for _, target in leak.TARGETS:
        yield f"leak-sites {target} control {sorted(leak.CONTROL_SITES)} sites {leak.EXPECTED}"
    for path in (ROOT / "test/fort/support").glob("*.ft"):
        yield f"leak-import {path.name}"
    library = ROOT / "test/library"
    for path in (library / "programs").glob("*.ft"):
        yield f"leak-library {path.relative_to(library)} flags []"
    for entry, sources in leak.LIBRARY_ENTRIES:
        flags = ["-I", "src"] if sources else []
        if (library / entry).is_file():
            yield f"leak-library {entry} flags {flags}"
    for directory in ("test", "tools"):
        for path in (ROOT / directory).rglob("*.py"):
            if path.stem.startswith("ownership_inventory_"):
                continue
            yield from script_checks(path)


def fixtures():
    # Both README files specify the future static verdict. Never execute a rejected fixture.
    directory = ROOT / "test/ownership_proof"
    verdicts = {}
    for readme in directory.glob("*/README.md"):
        text = readme.read_text()
        section = text.partition("## Expected accepted output\n")[2].partition("\n## ")[0]
        rule = re.search(
            r"All accepted programs exit (\d+)\. Each output ends with a newline\.", section
        )
        if rule:
            blocks = re.findall(r"^`(\w+\.ft)`:\n\n```\n(.*?)^```$", section, re.M | re.S)
            for source, output in blocks:
                rel = (readme.parent / source).relative_to(directory)
                yield f"fixture-run {rel} exit {rule[1]} stdout {output!r}"
        for line in text.splitlines():
            if line.startswith("| `") and ".ft` |" in line:
                _, source, verdict, anchor, _ = line.split("|")
                path = readme.parent / source.strip(" `")
                if readme.parent.name == "regrow":
                    verdicts[path] = (
                        "reject"
                        if anchor.strip() == "Compile only"
                        else f"accept exit {anchor.strip()}"
                    )
                elif verdict.strip() in ("accept", "reject"):
                    verdicts[path] = verdict.strip() + " " + anchor.strip()
    for path in directory.rglob("*.ft"):
        rel = path.relative_to(directory)
        verdict = verdicts.get(path, "missing verdict")
        text = path.read_text()
        yield f"fixture {rel} {verdict}"
        yield f"fixture-source {rel} {digest(text)}"
        if path.parent.name == "programs" and verdict.startswith("reject "):
            pattern = r"reject line (\d+): `([^`]+)`; `([^`]+)`"
            anchor = re.fullmatch(pattern, verdict)
            markers = [
                (n, line) for n, line in enumerate(text.splitlines(), 1) if "// reject:" in line
            ]
            if anchor and len(markers) == 1:
                number, expression, label = anchor.groups()
                n, line = markers[0]
                code, _, marker = line.partition("// reject:")
                if n == int(number) and expression in code and marker.strip() == label:
                    yield f"reject {rel}:{n} {expression} {label}"
                    continue
            yield f"invalid rejection anchor {rel} {markers}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="print the current inventory")
    args = parser.parse_args()
    modules = sorted(module_tests())
    corpus = sorted(corpus_checks())
    rows = modules + sorted(mutations(modules + corpus)) + sorted(generated()) + corpus
    rows.extend(sorted(fixtures()))
    if args.list:
        print("\n".join(rows))
        return 0
    expected = BASELINE.read_text().splitlines()
    if expected != rows:
        for line in difflib.unified_diff(expected, rows, BASELINE.name, "checkout", lineterm=""):
            print(line)
        return 1
    print(f"Ownership inventory matches {len(rows)} records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
