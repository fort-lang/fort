#!/usr/bin/env python3
"""Generate typed span header cases from the reviewed concrete ownership model."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
import sys


MODEL_REVISION = "8feceeabe97a84c255c5cc67c0ecd57196fff689"
INTEGERS = {"i8": 1, "i16": 2, "i32": 4, "i64": 8, "u8": 1, "u16": 2, "u32": 4, "u64": 8}


def concrete(m, width, replace, stale, sliced, wrapped):
    """Keep header slots distinct from their arrays and execute the direct call first."""
    local = m.Local
    slot = m.Slot

    def function(name, operations=(), parameters=(), slots=(), result=None, end=None):
        return m.Function(
            name,
            (m.Block("entry", tuple(operations), end or m.Return()),),
            tuple(parameters),
            tuple(slots),
            result,
        )

    layouts = (
        m.Layout("int", (m.Leaf((), m.Kind.SCALAR),), width=width),
        m.Layout("one", (m.Leaf((0,), m.Kind.SCALAR),), element="int", length=1),
        m.Layout(
            "two", tuple(m.Leaf((i,), m.Kind.SCALAR) for i in range(2)), element="int", length=2
        ),
        m.Layout("left_owner", (m.Leaf((), m.Kind.OWNER, "one", True),)),
        m.Layout("right_owner", (m.Leaf((), m.Kind.OWNER, "two", True),)),
        m.Layout("span", (m.Leaf((), m.Kind.SPAN, "int"),)),
        m.Layout("span_ref", (m.Leaf((), m.Kind.BORROW, "span", True),)),
    )
    parameters = (slot("out", "span_ref"), slot("fresh", "span"))
    index = function(
        "index",
        (m.Store(m.Deref(local("out")), m.Copy(local("fresh"))),) if replace else (),
        parameters=parameters,
        result="int",
        end=m.Return(m.Literal(1 if replace else 0)),
    )
    wrapper = function(
        "wrap",
        (m.Call("index", (m.Copy(local("out")), m.Copy(local("fresh"))), local("result")),),
        parameters=parameters,
        slots=(slot("result", "int"),),
        result="int",
        end=m.Return(m.Copy(local("result"))),
    )
    operations = [
        m.Allocate(local("left")),
        m.Allocate(local("right")),
        m.Store(m.Deref(local("left"), (0,)), m.Literal(11)),
        m.Store(m.Deref(local("right"), (0,)), m.Literal(22)),
        m.Store(m.Deref(local("right"), (1,)), m.Literal(23)),
        m.Store(local("view"), m.Span(local("left"))),
        m.Store(local("fresh"), m.Span(local("right"))),
    ]
    if stale:
        operations.append(m.Release(local("left")))
    operations.append(
        m.Call(
            "wrap" if wrapped else "index",
            (m.Address(local("view")), m.Copy(local("fresh"))),
            local("index"),
        )
    )
    if sliced:
        operations.extend(
            (
                m.Store(local("tail"), m.Span(local("view"), local("index"))),
                m.Store(local("length"), m.Length(local("tail"))),
                m.Read(m.Index(local("tail"), 0)),
            )
        )
    else:
        operations.append(m.Read(m.Index(local("view"), local("index"))))
    if not stale:
        operations.append(m.Release(local("left")))
    operations.append(m.Release(local("right")))
    entry = function(
        "main",
        operations,
        slots=(
            slot("left", "left_owner"),
            slot("right", "right_owner"),
            slot("view", "span"),
            slot("fresh", "span"),
            slot("index", "int"),
            slot("tail", "span"),
            slot("length", "int"),
        ),
    )
    outcome = m.run(m.Program(layouts, (entry, wrapper, index) if wrapped else (entry, index)))
    assert outcome.status in (m.Status.NORMAL, m.Status.VIOLATION), outcome
    if outcome.failure:
        assert outcome.failure.category is m.Category.DANGLING, outcome
    return outcome


def source(name, replace, stale, sliced, wrapped):
    lines = [f"fn index({name}@ mut* out, {name}@ fresh) u64 {{"]
    if replace:
        lines.append("    *out = fresh;")
    lines.extend((f"    return {1 if replace else 0};", "}"))
    if wrapped:
        lines.append(
            f"fn wrap({name}@ mut* out, {name}@ fresh) u64 {{ return index(out, fresh); }}"
        )
    lines.extend(
        (
            "fn main() i32 {",
            f"    {name} mut@ own left = new({name}, 1);",
            f"    {name} mut@ own right = new({name}, 2);",
            "    left[0] = 11;",
            "    right[0] = 22;",
            "    right[1] = 23;",
            f"    {name}@ mut view = left;",
        )
    )
    release = None
    if stale:
        lines.append("    del(left);")
        release = len(lines)
    read = len(lines) + 1
    call = "wrap" if wrapped else "index"
    if sliced:
        lines.extend(
            (
                f"    {name}@ tail = view[{call}(&view, right)..];",
                f"    assert(tail.len == {1});",
                f"    {name} value = tail[0];",
            )
        )
    else:
        lines.append(f"    {name} value = view[{call}(&view, right)];")
    if not stale:
        lines.append("    del(left);")
    lines.extend(("    del(right);", "    return cast(value, i32);", "}"))
    return lines, read, release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.model_dir))
    import ownership_model as m

    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, replace, stale, sliced, wrapped in itertools.product(INTEGERS, *((False, True),) * 4):
        outcome = concrete(m, INTEGERS[name], replace, stale, sliced, wrapped)
        lines, read, release = source(name, replace, stale, sliced, wrapped)
        rejected = outcome.status is m.Status.VIOLATION
        allocation = None
        if not rejected:
            observed = dict(outcome.observations[-1].leaves)[()]
            assert observed in (11, 23), observed
            owner = "right" if observed == 23 else "left"
            allocation = next(i + 1 for i, line in enumerate(lines) if f"{owner} = new(" in line)
        rows.append(
            dict(
                allocation=allocation,
                lines=lines,
                names=["main", "wrap", "index"] if wrapped else ["main", "index"],
                rejected=rejected,
                read=read,
                release=release if rejected else None,
            )
        )
    data = json.dumps(rows, indent=2) + "\n"
    (args.output / "proof_span_cases.json").write_text(data)
    digest = hashlib.sha256(data.encode()).hexdigest()
    code = [
        "//! run",
        "//! flags: -I ../../src -I support",
        "//! stdout:",
        f"//| matched {len(rows)} concrete span header cases",
        "/// Checks typed header effects against the independent concrete model.",
        f"/// The model revision is {MODEL_REVISION}.",
        f"/// Expected rows have SHA-256 {digest}.",
        "/// Run `python3 test/fort/support/proof_spans.py <model-dir> <output-dir>` to regenerate.",
        "/// Rejected source bodies only lower and undergo proof.",
        "import fort.proof.model;",
        "import proof_env;",
        "",
    ]
    for index, row in enumerate(rows):
        code.extend((f"fn check_{index}() void {{", f"    string[{len(row['lines'])}] lines = {{"))
        code.extend("        " + json.dumps(line) + "," for line in row["lines"])
        code.extend(
            (
                "    };",
                f"    string[{len(row['names'])}] names = {{"
                + ", ".join(json.dumps(name) for name in row["names"])
                + "};",
                "    proof_env.env mut* own context = proof_env.make(lines[..], names[..]);",
                "    defer proof_env.drop_made(move(context));",
                "    model.result verdict = proof_env.prove(context);",
            )
        )
        if row["rejected"]:
            code.extend(
                (
                    "    assert(verdict.outcome == model.outcome.violation);",
                    "    assert(verdict.reason == model.reason.released_source);",
                    f"    assert(verdict.at.line == {row['read']});",
                    f"    assert(verdict.related.line == {row['release']});",
                )
            )
        else:
            code.extend(
                (
                    "    assert(verdict.outcome == model.outcome.proved);",
                    "    assert(verdict.reason == model.reason.none);",
                    f"    assert(verdict.source.line == {row['allocation']});",
                )
            )
        code.extend(("}", ""))
    code.append("fn main() i32 {")
    code.extend(f"    check_{i}();" for i in range(len(rows)))
    code.extend(
        (
            f'    println("matched {len(rows)} concrete span header cases");',
            "    return 0;",
            "}",
            "",
        )
    )
    (args.output / "proof_span_matrix_test.ft").write_text("\n".join(code))
    rejected = sum(row["rejected"] for row in rows)
    print(f"{len(rows)} cases: {len(rows) - rejected} accept, {rejected} reject.")


if __name__ == "__main__":
    main()
