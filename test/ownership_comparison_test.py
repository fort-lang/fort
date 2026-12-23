#!/usr/bin/env python3
"""Check static verdicts and interpreter events for the same generated programs.

The two seeds give a pointer and a span. For each seed change one statement in a
valid program to break O-store, O-end or O-use. Run the interpreter even when
the compiler rejects a program. Never run native code for these cases.
"""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import NamedTuple
import unittest


# The seed gives the owner type, the allocation and the view parameter type.
SEEDS = {
    "pointer": ("i32 mut* own", "new(i32)", "i32*"),
    "span": ("i32 mut@ own", "new(i32, 2)", "i32@"),
}
# Only refill and overwrite assign the binding. A del leaves it empty without an assignment.
CASES = {
    "refill": ("mut p", "del(p); p = {allocation}; del(p);"),
    "overwrite": ("mut p", "p = {allocation}; del(p);"),
    "release": ("p", "del(p);"),
    "leak": ("p", ""),
    "lend": ("p", "lend(p); del(p);"),
    "vacated": ("p", "del(p); lend(p);"),
}


def programs():
    for seed, (owner, allocation, view) in SEEDS.items():
        for case, (binding, body) in CASES.items():
            source = f"""fn lend({view} v) void {{}}
fn main() i32 {{
    {owner} {binding} = {allocation};
    {body.format(allocation=allocation)}
    return 0;
}}
"""
            yield (seed, case), source


class Result(NamedTuple):
    status: int
    errors: tuple
    events: tuple


# Derive the verdicts from D17.11, D17.20 and D17.21. The last case passes
# the vacated value to a function that never dereferences it. The interpreter
# records no event there. The read still requires a static diagnostic.
ACCEPT = Result(0, (), ())
EXPECTED = {
    "refill": ACCEPT,
    "overwrite": Result(1, ("4:7: error: overwriting owned value: cannot prove 'p' is empty here",),
                        ("fort: event overwrite in probe.main at 4:7",)),
    "release": ACCEPT,
    "leak": Result(1, ("5:5: error: leak: cannot prove 'p' is empty at this exit",),
                   ("fort: event leak in probe.main at 5:5",)),
    "lend": ACCEPT,
    "vacated": Result(1, ("4:18: error: use after move or del: 'p' can be vacated here",), ()),
}


def compare(results):
    expected = {(seed, case): want for seed in ("pointer", "span")
                for case, want in EXPECTED.items()}
    if expected.keys() != results.keys():
        raise AssertionError(f"missing {expected.keys() - results.keys()}, "
                             f"extra {results.keys() - expected.keys()}")
    for key, want in expected.items():
        if results[key] != want:
            raise AssertionError(f"{key} expected {want}, got {results[key]}")


class ComparisonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {}
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "probe.ft"
            command = [OPTIONS.fort, "--std-dir", OPTIONS.std_dir]
            for key, program in programs():
                source.write_text(program)
                check = subprocess.run(command + ["--check", source], timeout=60,
                                       capture_output=True, text=True)
                run = subprocess.run(command + ["--fir-run", "--fir-events", source],
                                     timeout=60, capture_output=True, text=True)
                if run.returncode or run.stdout or check.stdout or (
                    check.returncode == 0 and check.stderr
                ):
                    raise AssertionError(f"{key} unexpected output or status: {check} {run}")
                errors = tuple(line.split("probe.ft:", 1)[-1] for line in check.stderr.splitlines()
                               if ": error: " in line)
                cls.results[key] = Result(check.returncode, errors, tuple(run.stderr.splitlines()))

    def test_generated_programs(self):
        compare(self.results)
        verdicts = Counter(result.status for result in self.results.values())
        self.assertEqual(verdicts, {0: 6, 1: 6})
        events = Counter(event for result in self.results.values() for event in result.events)
        print(f"Seeds {sorted(SEEDS)}, programs {len(self.results)}, "
              f"accepted {verdicts[0]}, rejected {verdicts[1]}, events {dict(events)}")

    def test_missing_negative(self):
        changed = self.results.copy()
        del changed["pointer", "overwrite"]
        with self.assertRaisesRegex(AssertionError, "missing .*overwrite"):
            compare(changed)

    def test_rejected_positive(self):
        changed = self.results.copy()
        changed["span", "release"] = changed["span", "vacated"]
        with self.assertRaisesRegex(AssertionError, "release.*expected"):
            compare(changed)

    def test_missing_event(self):
        changed = self.results.copy()
        key = ("pointer", "leak")
        changed[key] = changed[key]._replace(events=())
        with self.assertRaisesRegex(AssertionError, "leak.*expected"):
            compare(changed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fort", required=True)
    parser.add_argument("--std-dir", required=True)
    OPTIONS, remaining = parser.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + remaining)
