#!/usr/bin/env python3
"""Generate small fort programs and verify their concrete ownership outcomes."""

import argparse
import itertools
import hashlib
import json
from pathlib import Path
import sys


def concrete(m, formal, actuals, wrapped, action):
    local = m.Local
    leaf = m.Leaf
    layouts = (
        m.Layout("int", (leaf((), m.Kind.SCALAR),)),
        m.Layout("owner", (leaf((), m.Kind.OWNER, "int", True),)),
        m.Layout("borrow", (leaf((), m.Kind.BORROW, "int"),)),
    )
    params = (m.Slot("first", "borrow"), m.Slot("second", "borrow"))
    select = m.Function("select", (m.Block("entry", (), m.Return(m.Copy(local(formal)))),),
                        parameters=params, result="borrow")
    wrapper = m.Function("wrap", (m.Block("entry", (
        m.Call("select", tuple(m.Copy(local(p.name)) for p in params), local("view")),
    ), m.Return(m.Copy(local("view")))),), parameters=params,
        locals=(m.Slot("view", "borrow"),), result="borrow")
    operations = [
        m.Allocate(local("left")), m.Allocate(local("right")),
        m.Store(m.Deref(local("left")), m.Literal(11)),
        m.Store(m.Deref(local("right")), m.Literal(22)),
        m.Call("wrap" if wrapped else "select", tuple(m.Lend(local(k)) for k in actuals),
               local("view")),
    ]
    left_owner = "left"
    if action == "move_left":
        operations.append(m.Store(local("moved"), m.Move(local("left"))))
        left_owner = "moved"
    elif action in {"replace_left", "replace_right"}:
        slot = action.removeprefix("replace_")
        operations.extend((m.Release(local(slot)), m.Allocate(local(slot)),
                           m.Store(m.Deref(local(slot)), m.Literal(33))))
    read = len(operations)
    operations.extend((m.Read(m.Deref(local("view"))), m.Release(local(left_owner)),
                       m.Release(local("right"))))
    entry = m.Function("main", (m.Block("entry", tuple(operations), m.Return()),),
                       locals=tuple(m.Slot(k, "owner") for k in ("left", "right", "moved")) +
                       (m.Slot("view", "borrow"),))
    return m.run(m.Program(layouts, (entry, select, wrapper) if wrapped else (entry, select))), read


def source(formal, actuals, wrapped, action):
    lines = [f"fn select(i32* first, i32* second) i32* {{ return {formal}; }}"]
    if wrapped:
        lines.append("fn wrap(i32* first, i32* second) i32* { return select(first, second); }")
    lines.extend((
        "fn main() i32 {",
        "    i32 mut* own mut left = new(i32);",
        "    i32 mut* own mut right = new(i32);",
        "    *left = 11;",
        "    *right = 22;",
        f"    i32* view = {'wrap' if wrapped else 'select'}({', '.join(actuals)});",
    ))
    release = None
    left_owner = "left"
    if action == "move_left":
        lines.append("    i32 mut* own moved = move(left);")
        left_owner = "moved"
    elif action in {"replace_left", "replace_right"}:
        slot = action.removeprefix("replace_")
        release = len(lines) + 1
        lines.extend((f"    del({slot});", f"    {slot} = new(i32);", f"    *{slot} = 33;"))
    read = len(lines) + 1
    lines.extend(("    i32 answer = *view;", f"    del({left_owner});", "    del(right);",
                  "    return answer;", "}", ""))
    return "\n".join(lines), read, release



def write_test(output, rows, suite, title):
    """Write a standalone fort test. The test has no interpreter dependency."""
    digest = hashlib.sha256((output / "outcomes.json").read_bytes()).hexdigest()
    code = [
        "//! run", "//! flags: -I ../../src -I support", "//! stdout:",
        f"//| matched {len(rows)} concrete {title}",
        "/// Checks generated source cases against the independently reviewed concrete model.",
        "/// The model revision is eef6e4019d136feda8db23ccbe713d91c570b51b.",
        f"/// Expected rows have SHA-256 {digest}.",
        f"/// Run `python3 test/fort/support/{suite}.py <model-dir> <output-dir>` to regenerate.",
        "/// Rejected programs only lower and undergo proof.",
        "/// This test never executes their bodies.",
        "import fort.proof.model;", "import proof_env;", "",
    ]
    for index, row in enumerate(rows):
        lines = (output / row["source"]).read_text().splitlines()
        code.extend((f"fn check_{index}() void {{", f"    string[{len(lines)}] lines = {{"))
        code.extend("        " + json.dumps(line) + "," for line in lines)
        names = ["main", "wrap", "select"] if row["wrapped"] else ["main", "select"]
        code.extend(("    };", f"    string[{len(names)}] names = {{" +
                     ", ".join(json.dumps(name) for name in names) + "};",
                     "    proof_env.env mut* own context = proof_env.make(lines[..], names[..]);",
                     "    defer proof_env.drop_made(move(context));",
                     "    model.result verdict = proof_env.prove(context);"))
        if row["release"] is None:
            allocation = row.get("allocation")
            if allocation is None:
                allocation = next(index + 1 for index, line in enumerate(lines)
                                  if f"{row['origin']} = new(i32)" in line)
            code.extend(("    assert(verdict.outcome == model.outcome.proved);",
                         f"    assert(verdict.source.line == {allocation});"))
        else:
            code.extend(("    assert(verdict.outcome == model.outcome.violation);",
                         "    assert(verdict.reason == model.reason.released_source);",
                         f"    assert(verdict.at.line == {row['read']});",
                         f"    assert(verdict.related.line == {row['release']});"))
        code.extend(("}", ""))
    code.append("fn main() i32 {")
    code.extend(f"    check_{index}();" for index in range(len(rows)))
    code.extend((f'    println("matched {len(rows)} concrete {title}");',
                 "    return 0;", "}", ""))
    (output / f"{suite}_test.ft").write_text("\n".join(code))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path, help="Directory that contains ownership_model.py")
    parser.add_argument("output", type=Path, help="Directory for generated programs and outcomes")
    args = parser.parse_args()
    sys.path.insert(0, str(args.model_dir))
    import ownership_model as model

    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for index, (wrapped, formal, same, action) in enumerate(itertools.product(
            (False, True), ("first", "second"), (False, True),
            ("keep", "move_left", "replace_left", "replace_right"))):
        actuals = ("left", "left" if same else "right")
        origin = actuals[0 if formal == "first" else 1]
        reject = action == f"replace_{origin}"
        result, concrete_read = concrete(model, formal, actuals, wrapped, action)
        if reject:
            assert result.status == model.Status.VIOLATION, result
            assert result.failure.category == model.Category.DANGLING, result
            assert result.failure.site == model.Site("main", "entry", concrete_read), result
        else:
            assert result.status == model.Status.NORMAL, result
            assert len(result.observations) == 1, result
            expected_value = 11 if origin == "left" else 22
            assert dict(result.observations[0].leaves) == {(): expected_value}, result
        program, read, release = source(formal, actuals, wrapped, action)
        name = f"call_case_{index:02}.ft"
        (args.output / name).write_text(program)
        rows.append(dict(source=name, verdict="reject" if reject else "accept", read=read,
                         release=release if reject else None, origin=origin, action=action,
                         wrapped=wrapped, same_actual=same, selected_formal=formal))
    (args.output / "outcomes.json").write_text(json.dumps(rows, indent=2) + "\n")
    write_test(args.output, rows, "proof_matrix", "verdicts")
    rejected = sum(row["verdict"] == "reject" for row in rows)
    print(f"{len(rows)} concrete outcomes match. {len(rows) - rejected} accept; {rejected} reject.")


if __name__ == "__main__":
    main()
