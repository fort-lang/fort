#!/usr/bin/env python3
"""Check field replay mutations and concrete-result validation."""

import argparse
from dataclasses import replace
import hashlib
import itertools
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import proof_fields


def check_model_results(model_dir):
    assert (
        hashlib.sha256((model_dir / "ownership_model.py").read_bytes()).hexdigest()
        == proof_fields.MODEL_SHA256
    )
    sys.path.insert(0, str(model_dir))
    import ownership_model as model

    counts = {"status": 0, "value": 0, "site": 0}
    for same, reverse, wrapped, released in itertools.product(
        (False, True), (False, True), (False, True), (None, "left", "right")
    ):
        result, read = proof_fields.write_concrete(model, same, reverse, wrapped, released)
        origin = "right" if same and not reverse else "left"
        value = None if released == origin else (11 if origin == "left" else 22)
        proof_fields.validate_write_result(model, result, read, value)
        mutants = [("status", replace(result, status=model.Status.INVALID))]
        if value is None:
            failure = replace(result.failure, site=model.Site("main", "entry", read + 1))
            mutants.append(("site", replace(result, failure=failure)))
        else:
            observation = replace(result.observations[0], leaves=(((), value + 1),))
            mutants.append(("value", replace(result, observations=(observation,))))
        for name, mutant in mutants:
            try:
                proof_fields.validate_write_result(model, mutant, read, value)
            except AssertionError:
                counts[name] += 1
            else:
                raise AssertionError(f"validation accepted the {name} mutation")
    assert counts == {"status": 24, "value": 16, "site": 8}, counts
    print("model results: 24 status, 16 value, and 8 site mutations reject", flush=True)


def replace_once(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after)


def mutate(text, name):
    if name == "entry_read":
        text = replace_once(
            text,
            "    u32[field_summary.MAX_FIELDS] fields;",
            "    u32[field_summary.MAX_FIELDS] fields;\n"
            "    u32[field_summary.MAX_FIELDS] entry_fields;",
        )
        text = replace_once(
            text,
            "        *identity = flow->storage[source.object].fields[source.field];",
            "        *identity = flow->depth > 0 ?\n"
            "            flow->storage[source.object].entry_fields[source.field] :\n"
            "            flow->storage[source.object].fields[source.field];",
        )
        return replace_once(
            text,
            "    u32 before = flow->writes;",
            "    u32 mut object = 1;\n"
            "    while (object <= flow->issued) {\n"
            "        flow->storage[object].entry_fields = flow->storage[object].fields;\n"
            "        object += 1;\n"
            "    }\n"
            "    u32 before = flow->writes;",
        )
    before = "            objects[i + 1] = flow->objects[item.place.local];"
    if name == "split_equal":
        after = before + (
            "\n            if (i > 0 && objects[i + 1] == objects[1]) {\n"
            "                flow->issued += 1;\n"
            "                flow->storage[flow->issued] = flow->storage[objects[i + 1]];\n"
            "                objects[i + 1] = flow->issued;\n"
            "            }"
        )
    else:
        assert name == "merge_distinct"
        after = before + (
            "\n            if (i > 0) {\n"
            "                objects[i + 1] = objects[1];\n"
            "            }"
        )
    return replace_once(text, before, after)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fort", required=True, type=Path)
    parser.add_argument("--model-dir", type=Path)
    args = parser.parse_args()
    if args.model_dir is not None:
        check_model_results(args.model_dir.resolve())
    root = Path(__file__).resolve().parents[3]
    for name, suite in (
        ("entry_read", "reads"),
        ("split_equal", "writes"),
        ("merge_distinct", "writes"),
    ):
        with tempfile.TemporaryDirectory(prefix=f"fort-field-mutant-{name}-") as temporary:
            scratch = Path(temporary)
            shutil.copytree(root / "src", scratch / "src")
            target = scratch / "src/fort/proof/field/replay.ft"
            target.write_text(mutate(target.read_text(), name))
            binary = scratch / "test"
            built = subprocess.run(
                [
                    args.fort.resolve(),
                    "-I",
                    scratch / "src",
                    "-I",
                    root / "test/fort/support",
                    "-o",
                    binary,
                    root / f"test/fort/proof_field_{suite}_test.ft",
                ],
                cwd=scratch,
                capture_output=True,
                text=True,
            )
            assert built.returncode == 0, built.stderr
            (scratch / "run").mkdir()
            result = subprocess.run([binary], cwd=scratch / "run", capture_output=True, text=True)
            assert result.returncode != 0 and "assertion failed" in result.stderr, result
            print(f"{name}: test rejects the compiled mutation", flush=True)


if __name__ == "__main__":
    main()
