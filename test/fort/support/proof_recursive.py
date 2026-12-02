#!/usr/bin/env python3
"""Generate recursive borrow cases with the reviewed concrete interpreter."""

import hashlib
import itertools
import json
from pathlib import Path
import sys


def program(m, mutual, depth, released):
    leaf, local, slot = m.Leaf, m.Local, m.Slot
    layouts = (
        m.Layout("scalar", (leaf((), m.Kind.SCALAR),)),
        m.Layout("owner", (leaf((), m.Kind.OWNER, "scalar", True),)),
        m.Layout("view", (leaf((), m.Kind.BORROW, "scalar"),)),
    )
    params = (slot("more", "scalar"), slot("again", "scalar"),
              slot("first", "view"), slot("other", "view"))

    def choose(name, next_name):
        blocks = (
            m.Block("entry", (), m.Branch(local("more"), m.Edge("step"), m.Edge("base"))),
            m.Block("base", (), m.Return(m.Copy(local("first")))),
            m.Block("step", (m.Call(next_name, (m.Copy(local("again")), m.Literal(False),
                                                m.Copy(local("other")), m.Copy(local("first"))),
                                    local("result")),), m.Return(m.Copy(local("result")))),
        )
        return m.Function(name, blocks, params, (slot("result", "view"),), "view")

    left, right, view = local("left"), local("right"), local("view")
    ops = (m.Allocate(left), m.Allocate(right),
           m.Store(m.Deref(left), m.Literal(11)), m.Store(m.Deref(right), m.Literal(22)),
           m.Call("choose", (m.Literal(depth > 0), m.Literal(depth > 1),
                             m.Lend(left), m.Lend(right)), view),
           m.Release(local(released)), m.Read(m.Deref(view)),
           m.Release(left if released == "right" else right))
    entry = m.Function("main", (m.Block("entry", ops, m.Return()),),
                       locals=(slot("left", "owner"), slot("right", "owner"),
                               slot("view", "view")))
    functions = ((entry, choose("choose", "relay"), choose("relay", "choose")) if mutual
                 else (entry, choose("choose", "choose")))
    return m.Program(layouts, functions)


def source(mutual, depth, released):
    signature = "bool more, bool again, i32* first, i32* other"

    def choose(name, next_name):
        return (f"fn {name}({signature}) i32* {{\n"
                "    if (!more) { return first; }\n"
                f"    return {next_name}(again, false, other, first);\n"
                "}\n")

    prefix = choose("choose", "relay" if mutual else "choose")
    if mutual:
        prefix += choose("relay", "choose")
    more = "true" if depth > 0 else "false"
    again = "true" if depth > 1 else "false"
    kept = "left" if released == "right" else "right"
    return prefix + ("fn main() i32 {\n"
                     "    i32 mut* own left = new(i32);\n"
                     "    i32 mut* own right = new(i32);\n"
                     "    *left = 11;\n"
                     "    *right = 22;\n"
                     f"    i32* result = choose({more}, {again}, left, right);\n"
                     f"    del({released});\n"
                     "    i32 value = *result;\n"
                     f"    del({kept});\n"
                     "    return value;\n"
                     "}\n")


def write_test(output, rows):
    digest = hashlib.sha256((output / "outcomes.json").read_bytes()).hexdigest()
    code = [
        "//! run", "//! flags: -I ../../src -I support", "//! stdout:",
        "//| matched 12 recursive borrow verdicts",
        "/// Checks 12 measured sources against interpreter revision 2f5a2c56.",
        "/// Run `python3 test/fort/support/proof_recursive.py <model-dir> <output-dir>` to regenerate.",
        f"/// Expected rows have SHA-256 {digest}.",
        "/// Six accepted cases keep their source. Six rejected cases name the stale read and release.",
        "/// Rejected programs only lower and undergo proof.",
        "import fort.proof.model;", "import proof_env;", "",
    ]
    for index, row in enumerate(rows):
        lines = (output / row["source"]).read_text().splitlines()
        names = (["main", "choose", "relay"] if row["source"].startswith("mutual")
                 else ["main", "choose"])
        code.extend((f"fn check_{index}() void {{", f"    string[{len(lines)}] lines = {{"))
        code.extend("        " + json.dumps(line) + "," for line in lines)
        code.extend(("    };", f"    string[{len(names)}] names = {{" +
                     ", ".join(json.dumps(name) for name in names) + "};",
                     "    proof_env.env mut* own context = proof_env.make(lines[..], names[..]);",
                     "    defer proof_env.drop_made(move(context));",
                     "    model.result verdict = proof_env.prove(context);"))
        if row["native"] is None:
            code.extend(("    assert(verdict.outcome == model.outcome.violation);",
                         "    assert(verdict.reason == model.reason.released_source);",
                         f"    assert(verdict.at.line == {row['read']} && "
                         f"verdict.related.line == {row['release']});"))
        else:
            origin = next(i + 1 for i, line in enumerate(lines)
                          if f"own {row['origin']} = new" in line)
            code.extend(("    assert(verdict.outcome == model.outcome.proved);",
                         f"    assert(verdict.source.line == {origin});"))
        code.extend(("}", ""))
    code.append("fn main() i32 {")
    code.extend(f"    check_{i}();" for i in range(len(rows)))
    code.extend(('    println("matched 12 recursive borrow verdicts");', "    return 0;", "}", ""))
    (output / "proof_recursive_matrix_test.ft").write_text("\n".join(code))


def main():
    sys.path.insert(0, sys.argv[1])
    import ownership_model as m

    output = Path(sys.argv[2])
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for mutual, depth, released in itertools.product((False, True), range(3), ("left", "right")):
        name = f"{'mutual' if mutual else 'self'}_{depth}_{released}.ft"
        text = source(mutual, depth, released)
        result = m.run(program(m, mutual, depth, released))
        origin = "right" if depth == 1 else "left"
        expected = None if released == origin else (22 if origin == "right" else 11)
        if expected is None:
            assert result.status is m.Status.VIOLATION
            assert result.failure.category is m.Category.DANGLING
            assert result.failure.site == m.Site("main", "entry", 6)
        else:
            assert result.status is m.Status.NORMAL
            assert dict(result.observations[0].leaves) == {(): expected}
        (output / name).write_text(text)
        read = next(i + 1 for i, line in enumerate(text.splitlines())
                    if "i32 value = *result" in line)
        rows.append(dict(source=name, origin=origin, released=released, native=expected,
                         read=read, release=read - 1))
    (output / "outcomes.json").write_text(json.dumps(rows, indent=2) + "\n")
    write_test(output, rows)
    print("Matched six normal results and six stale reads.")


if __name__ == "__main__":
    main()
