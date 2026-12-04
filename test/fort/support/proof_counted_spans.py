#!/usr/bin/env python3
"""Generate counted span loop cases from the concrete ownership model."""

import argparse
import itertools
import json
from pathlib import Path
import sys


MODEL_REVISION = "39c430f6e23f7049417d466baf5776ae18df0dca"
INTEGERS = {"i8": 1, "i16": 2, "i32": 4, "i64": 8, "u8": 1, "u16": 2, "u32": 4, "u64": 8}


def concrete(m, width, lower, stale, count):
    """Execute the selected iterations of a call with a literal count."""
    local = m.Local
    slot = m.Slot
    layouts = (
        m.Layout("int", (m.Leaf((), m.Kind.SCALAR),), width=width),
        m.Layout(
            "array", tuple(m.Leaf((i,), m.Kind.SCALAR) for i in range(4)), element="int", length=4
        ),
        m.Layout("owner", (m.Leaf((), m.Kind.OWNER, "array", True),)),
        m.Layout("input", (m.Leaf((), m.Kind.SPAN, "int"),)),
        m.Layout("output", (m.Leaf((), m.Kind.SPAN, "int", True),)),
    )
    operations = [m.Store(local("view"), m.Span(local("source"), lower))]
    if stale:
        operations.append(m.Release(local("source")))
    for index in range(count):
        operations.append(
            m.Store(m.Index(local("destination"), index), m.Copy(m.Index(local("view"), index)))
        )
    helper = m.Function(
        "copy_prefix",
        (m.Block("entry", tuple(operations), m.Return(m.Literal(count))),),
        (slot("source", "owner" if stale else "input"), slot("destination", "output")),
        (slot("view", "input"),),
        "int",
    )
    operations = [
        m.Allocate(local("source")),
        m.Allocate(local("destination")),
        m.Store(m.Deref(local("source"), (0,)), m.Literal(11)),
        m.Store(m.Deref(local("source"), (2,)), m.Literal(22)),
        m.Store(m.Deref(local("source"), (3,)), m.Literal(33)),
        m.Store(local("output"), m.Span(local("destination"))),
    ]
    if not stale:
        operations.append(m.Store(local("input"), m.Span(local("source"))))
    operations.append(
        m.Call(
            "copy_prefix",
            (m.Move(local("source")) if stale else m.Copy(local("input")), m.Copy(local("output"))),
            local("count"),
        )
    )
    if not stale:
        operations.append(m.Release(local("source")))
    operations.append(m.Release(local("destination")))
    entry = m.Function(
        "main",
        (m.Block("entry", tuple(operations), m.Return(m.Copy(local("count")))),),
        locals=(
            slot("source", "owner"),
            slot("destination", "owner"),
            slot("input", "input"),
            slot("output", "output"),
            slot("count", "int"),
        ),
        result="int",
    )
    outcome = m.run(m.Program(layouts, (entry, helper)))
    if outcome.status is m.Status.VIOLATION:
        assert outcome.failure.category is m.Category.DANGLING, outcome
    else:
        assert outcome.status is m.Status.NORMAL, outcome
    return outcome.status is m.Status.VIOLATION


def source(name, lower, stale, count):
    parameter = f"{name} mut@ own mut" if stale else f"{name}@"
    slice_expr = f"source[{lower}..]" if lower else "source"
    lines = [
        f"fn copy_prefix({parameter} source, {name} mut@ destination, u64 count) u64 {{",
        f"    {name}@ view = {slice_expr};",
        "    if (count > view.len || count > destination.len) {",
    ]
    if stale:
        lines.append("        del(source);")
    lines.extend(("        return 0;", "    }"))
    if stale:
        lines.append("    del(source);")
    release = len(lines)
    lines.extend(("    u64 mut i = 0;", "    while (i < count) {"))
    read = len(lines) + 1
    lines.extend(
        (
            "        destination[i] = view[i];",
            "        i += 1;",
            "    }",
            "    return i;",
            "}",
            "fn main() i32 {",
            f"    {name} mut@ own source = new({name}, 4);",
            f"    {name} mut@ own destination = new({name}, 4);",
            "    source[0] = 11;",
            "    source[2] = 22;",
            "    source[3] = 33;",
        )
    )
    argument = "move(source)" if stale else "source"
    lines.append(f"    u64 copied = copy_prefix({argument}, destination, {count});")
    if not stale:
        lines.append("    del(source);")
    lines.extend((f"    assert(copied == {count});", "    del(destination);", "    return 0;", "}"))
    return lines, read, release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.model_dir))
    import ownership_model as m

    cases = list(itertools.product(INTEGERS, (0, 1), (False, True), (0, 3)))
    code = [
        "//! run",
        "//! flags: -I ../../src -I support",
        "//! stdout:",
        f"//| matched {len(cases)} concrete counted span cases",
        "/// Compares counted span loops with the concrete model at known call counts.",
        f"/// The model revision is {MODEL_REVISION}.",
        "/// Regenerate with `python3 test/fort/support/proof_counted_spans.py <model-dir> <file>`.",
        "import fort.proof.model;",
        "import proof_env;",
        "",
    ]
    rejected_count = 0
    for index, (name, lower, stale, count) in enumerate(cases):
        rejected = concrete(m, INTEGERS[name], lower, stale, count)
        rejected_count += rejected
        lines, read, release = source(name, lower, stale, count)
        code.extend((f"fn check_{index}() void {{", f"    string[{len(lines)}] lines = {{"))
        code.extend("        " + json.dumps(line) + "," for line in lines)
        code.extend(
            (
                "    };",
                '    string[2] names = {"main", "copy_prefix"};',
                "    proof_env.env mut* own context = proof_env.make(lines[..], names[..]);",
                "    defer proof_env.drop_made(move(context));",
                "    model.result verdict = proof_env.prove(context);",
            )
        )
        if rejected:
            code.extend(
                (
                    "    assert(verdict.outcome == model.outcome.violation);",
                    "    assert(verdict.reason == model.reason.released_source);",
                    f"    assert(verdict.at.line == {read} && verdict.related.line == {release});",
                )
            )
        else:
            code.extend(
                (
                    "    assert(verdict.outcome == model.outcome.proved);",
                    "    assert(verdict.reason == model.reason.none);",
                )
            )
        code.extend(("}", ""))
    code.append("fn main() i32 {")
    code.extend(f"    check_{index}();" for index in range(len(cases)))
    code.extend(
        (
            f'    println("matched {len(cases)} concrete counted span cases");',
            "    return 0;",
            "}",
            "",
        )
    )
    args.output.write_text("\n".join(code))
    print(f"{len(cases)} cases. {len(cases) - rejected_count} accept. {rejected_count} reject.")


if __name__ == "__main__":
    main()
