#!/usr/bin/env python3
"""Check 64 source identities after a narrowing cast and direct calls."""

import argparse
import itertools
import json
from pathlib import Path
import re
import sys

from proof_matrix import write_test
from proof_owner_actions import CASES, build


def narrow(source):
    """Keep storage at i32. Narrow the borrowed values and the helper reads to u16."""
    lines = []
    for line in source.splitlines():
        line = line.replace("i32*", "u16*")
        match = re.fullmatch(r"    u16\* view = (select|wrap)\((left), (left|right)\);", line)
        if match:
            call, first, second = match.groups()
            line = f"    u16* view = {call}(cast({first}, u16*), cast({second}, u16*));"
        line = line.replace("i32 value = *view;", "i32 value = cast(*view, i32);")
        lines.append(line)
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.model_dir))
    import ownership_model as model

    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    cases = itertools.product((False, True), ("first", "second"), (False, True), CASES)
    for index, (wrapped, formal, same, action) in enumerate(cases):
        source, allocation, read, release = build(model, wrapped, formal, same, CASES[action])
        path = args.output / f"cast_case_{index:02}.ft"
        path.write_text(narrow(source))
        rows.append(
            dict(
                source=path.name,
                allocation=allocation,
                read=read,
                release=release,
                wrapped=wrapped,
                action=action,
            )
        )
    (args.output / "outcomes.json").write_text(json.dumps(rows, indent=2) + "\n")
    write_test(args.output, rows, "proof_access_matrix", "cast access cases")
    rejected = sum(row["release"] is not None for row in rows)
    print(f"{len(rows)} concrete cases match. {len(rows) - rejected} accept. {rejected} reject.")


if __name__ == "__main__":
    main()
