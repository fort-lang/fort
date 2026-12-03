#!/usr/bin/env python3
"""Keep the saved loop field sources in the compiler fixture module."""

import argparse
import json
from pathlib import Path


def generate(rows):
    lines = [
        "/// Supplies seven saved sources from the reviewed ownership interpreter.",
        "import proof_env;",
        "",
    ]
    for index, row in enumerate(rows):
        source = row["source"]
        lines.extend(
            (
                f"fn case_{index}() proof_env.env mut* own {{",
                f"    string[{len(source)}] lines = {{",
            )
        )
        lines.extend(f"        {json.dumps(line)}," for line in source)
        lines.extend(
            (
                "    };",
                '    string[2] names = {"main", "publish"};',
                "    return proof_env.make(lines[..], names[..]);",
                "}",
                "",
            )
        )
    lines.extend(("fn make(u32 index) proof_env.env mut* own {", "    switch (index) {"))
    for index in range(len(rows)):
        lines.extend((f"    case {index}:", f"        return case_{index}();"))
    lines.extend(("    default:", '        panic("loop field case index");', "    }", "}", ""))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    data = json.loads((root / "proof_loop_field_cases.json").read_text())
    assert data["interpreter_revision"] == "2f5a2c56"
    assert data["fuel"] == 64 and len(data["cases"]) == 7
    generated = generate(data["cases"])
    target = root / "proof_loop_field_env.ft"
    if args.check:
        assert target.read_text() == generated, target
        print("Seven saved loop field sources match the compiler fixture module.")
    else:
        target.write_text(generated)


if __name__ == "__main__":
    main()
